#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""黑匣子 → 全身 3D 姿态 + 机身高度序列 (Step 1; 2026-12-21 写; 只读, CPU)。

做什么: 每个黑匣子帧 (50 Hz) 用 q15 (15 个关节角) + d.quat (trunk→world, [w,x,y,z], 固件已做安装校正) 在 stand 任务的
      MJCF (robot_groundcontact.xml) 上做正运动学, 得到 16 个 body 在世界系里的 3D 位置、两只脚的最低点、以及“机身高度” h。

口径 (必须记住):
  • 位置是**运动学重建, 不是直测**。IMU 只给朝向, 不给位置。做法是: 把 trunk 原点放在 (0,0,0)、按 IMU 朝向旋转,
    找所有碰撞网格里最低的那个点, 平移使它落在 z=0 —— 即假设“最低触点正好踩在水平地面上”。
  • 所以 h 的含义是“trunk_base 原点离支撑面的高度”。**腾空时会低估** (把腾空当成贴地), 地面不水平时有偏差。
    支撑点落在哪由 support 字段给出 (脚 / 头 / 躯干), 不在脚上时 h 不该当“站立高度”用。
  • 世界系 = 重力对齐 + IMU 的 yaw (IMU 自己的北向, 没有磁力计, 慢漂)。水平位置 (x, y) 本脚本不给 —— 那是 Step 2 里程计的事。
  • 关节序: wire 15 → 模型 14 = 去掉嘴 (idx 9); 零位 / 符号与模型一致 (fk_probe.py ①)。
  • 对标: STAND_Z = 0.115 是训练里“量出来的站立躯干高度” (trunk_base 原点), 这里静站段的 h 应当在它附近。

自检 (启动时做一次, 不过就报错停下): 网格顶点约定 —— MuJoCo ≥2.3 会把网格重定心到质心 (mesh_pos/mesh_quat 记录回原坐标系的
      变换), 顶点到底在哪个系里不能靠记忆。做法 (fk_probe2.py): 模型里临时加一块地板, 用 MuJoCo 自己的 mj_geomDistance 量
      每个碰撞网格到地板的距离, 必须等于“顶点直接在 geom 系”算出的最低点高度 (实测吻合到 1e-16; 另一种约定差到 6 cm)。
      (第一版用 mj_ray 从下往上打射线, 射线会先撞到别的部件, 误报 5.6 cm —— 不要再用射线法。)

输出 (--out 目录):
  fk_frames.npz    逐帧数组: wall, h, roll/pitch/yaw (单位: 度, 与 CSV 一致; 2026-12-21 23:59 之前生成的是弧度), R, pos_bodies[T,16,3] (世界系, 地面 z=0), foot_low[T,2,3] (世界系),
                   foot_low_body[T,2,3] (trunk 系, 里程计用), support_body, q15, quat, V_min, fallen, policy, tilt_fk, tilt_rec …
  fk_frames.csv    逐帧表 (wall, 策略, h, 姿态角, 两脚最低点, 支撑 body, 电压)
  fk_meta.json     模型路径与 sha256、body 名、关节映射、口径说明、时间戳、源文件、静站对标结果
  fk_stand_check.txt  静站段高度统计 vs STAND_Z

用法:
  python decel_fall\bb_fk_replay.py <黑匣子目录或 *.json.gz ...> --out <目录> [--model robot_groundcontact.xml]
         [--min-sec 15] [--from "MM-DD HH:MM:SS"] [--to "MM-DD HH:MM:SS"]
"""
import argparse
import csv
import hashlib
import json
import sys
import time
from pathlib import Path

import mujoco
import numpy as np
from scipy.spatial import ConvexHull

sys.path.insert(0, str(Path(__file__).resolve().parent))
import stand_head_twitch as sht  # noqa: E402
import stand_obs_replay as sor  # noqa: E402

STAND_Z = 0.115
MODEL_DEFAULT = Path(r"E:\duck_work\microduck_rl\src\mjlab_microduck\robot\microduck\robot_groundcontact.xml")
P = sor.P                                   # wire 15 → 模型 14 (去嘴 idx 9)
FOOT_GEOMS = ("left_foot_collision", "right_foot_collision")
FOOT_BODIES = ("ankle_left", "ankle_right")


def quat_to_R(q):
    """[w,x,y,z] (trunk→world) → 3×3。模长离 1 太远 (IMU 没就绪 / 全零) 返回 None。"""
    q = np.asarray(q, dtype=np.float64)
    if q.shape != (4,) or not np.all(np.isfinite(q)):
        return None
    n = float(q.dot(q))
    if n < 0.8 or n > 1.2:
        return None
    w, x, y, z = q
    s = 2.0 / n
    return np.array([[1 - s * (y * y + z * z), s * (x * y - w * z), s * (x * z + w * y)],
                     [s * (x * y + w * z), 1 - s * (x * x + z * z), s * (y * z - w * x)],
                     [s * (x * z - w * y), s * (y * z + w * x), 1 - s * (x * x + y * y)]])


def euler_zyx(R):
    """R = Rz(yaw)·Ry(pitch)·Rx(roll)。本机体轴 x 前 / y 左 / z 上: pitch>0 = 头端朝下, roll>0 = 右侧朝下。"""
    pitch = float(np.arctan2(-R[2, 0], np.hypot(R[2, 1], R[2, 2])))
    roll = float(np.arctan2(R[2, 1], R[2, 2]))
    yaw = float(np.arctan2(R[1, 0], R[0, 0]))
    return roll, pitch, yaw


def parse_t(s, year):
    """"HH:MM:SS" 或 "MM-DD HH:MM:SS" (可带小数秒) → epoch (本机时区)。"""
    for fmt in ("%m-%d %H:%M:%S.%f", "%H:%M:%S.%f", "%m-%d %H:%M:%S", "%H:%M:%S"):
        try:
            return time.mktime(time.strptime("%d %s" % (year, s), "%Y " + fmt))
        except ValueError:
            pass
    raise SystemExit("时间格式不对: %r (要 'MM-DD HH:MM:SS' 或 'HH:MM:SS')" % s)


class Skeleton:
    """MJCF 上的正运动学 + 最低触点。只依赖 qpos[3:7] (trunk 朝向) 和 qpos[7:] (14 个关节), trunk 平移恒为 0。"""

    def __init__(self, xml):
        self.path = Path(xml)
        self.sha = hashlib.sha256(self.path.read_bytes()).hexdigest()
        # 经 MjSpec 加载, 顺手加一块只用于自检的地板 (contype/conaffinity = 0, 不参与任何碰撞)
        spec = mujoco.MjSpec.from_file(str(self.path.resolve()))
        floor = spec.worldbody.add_geom()
        floor.name = "fk_probe_floor"
        floor.type = mujoco.mjtGeom.mjGEOM_BOX
        floor.size = [2.0, 2.0, 0.05]
        floor.pos = [0.0, 0.0, -0.05]
        floor.contype = 0
        floor.conaffinity = 0
        self.m = spec.compile()
        self.d = mujoco.MjData(self.m)
        self.gfloor = mujoco.mj_name2id(self.m, mujoco.mjtObj.mjOBJ_GEOM, "fk_probe_floor")
        m = self.m
        self.body_names = [mujoco.mj_id2name(m, mujoco.mjtObj.mjOBJ_BODY, i) or ("body%d" % i) for i in range(m.nbody)]
        self.body_parent = [int(m.body_parentid[i]) for i in range(m.nbody)]
        # 碰撞网格 geom: contype / conaffinity 任一非 0, 且类型是 mesh
        self.cg = [g for g in range(m.ngeom) if (m.geom_contype[g] | m.geom_conaffinity[g])
                   and m.geom_type[g] == mujoco.mjtGeom.mjGEOM_MESH and m.geom_dataid[g] >= 0]
        self.cname = []
        self.cbody = []
        self.hull = []                              # 每个 geom 的凸包顶点 (世界系最低点只可能落在凸包顶点上)
        for g in self.cg:
            mi = int(m.geom_dataid[g])
            v = np.array(m.mesh_vert[m.mesh_vertadr[mi]: m.mesh_vertadr[mi] + m.mesh_vertnum[mi]], dtype=np.float64)
            self.hull.append(v[ConvexHull(v).vertices] if len(v) > 4 else v)
            gname = mujoco.mj_id2name(m, mujoco.mjtObj.mjOBJ_GEOM, g) or "(无名)"
            mname = mujoco.mj_id2name(m, mujoco.mjtObj.mjOBJ_MESH, mi) or ""
            self.cname.append("%s/%s" % (gname, mname))
            self.cbody.append(int(m.geom_bodyid[g]))
        self.cbody_name = [self.body_names[b] for b in self.cbody]
        gname = lambda g: mujoco.mj_id2name(m, mujoco.mjtObj.mjOBJ_GEOM, g) or ""  # noqa: E731
        self.foot_g = [next(g for g in self.cg if gname(g) == n) for n in FOOT_GEOMS]
        self.sites = {mujoco.mj_id2name(m, mujoco.mjtObj.mjOBJ_SITE, s): s for s in range(m.nsite)}
        self.qpos0_joints = np.array(m.qpos0[7:], dtype=np.float64)
        self.boxes = self.local_boxes()
        self.visual_boxes = self.local_boxes(visual=True)

    def local_boxes(self, visual=False):
        """body → 碰撞包围盒 (在该 body 自己的系里)。
        visual=False: 只取碰撞网格 —— 算最低触点 / 机身高度用这个 (fk_meta.json 的 boxes)。
        visual=True: 取该 body 上全部网格 (含不参与碰撞的外壳) —— 画骨架图用这个 (fk_meta.json 的 visual_boxes)。
        两者不能混: 躯干的碰撞网格 (power_support / np_f970) 是藏在机身外壳里的薄板, 前后只有 2 cm;
        拿它当躯干画出来是个又高又窄的实心盒, 和真机 (外壳前后约 6 cm) 对不上 —— 2026-12-21 用
        fk_render_check.py 把盒子叠到 MuJoCo 真实网格上才看出来。"""
        m, d = self.m, self.d
        d.qpos[:] = m.qpos0
        mujoco.mj_kinematics(m, d)
        cache = {}
        acc = {}
        for g in range(m.ngeom):
            if m.geom_type[g] != mujoco.mjtGeom.mjGEOM_MESH or m.geom_dataid[g] < 0:
                continue
            if not visual and g not in self.cg:
                continue
            b = int(m.geom_bodyid[g])
            if b == 0:
                continue
            mi = int(m.geom_dataid[g])
            if mi not in cache:
                v = np.array(m.mesh_vert[m.mesh_vertadr[mi]: m.mesh_vertadr[mi] + m.mesh_vertnum[mi]], dtype=np.float64)
                cache[mi] = v[ConvexHull(v).vertices] if len(v) > 4 else v     # 凸包顶点的 AABB = 全部顶点的 AABB
            Rg = d.geom_xmat[g].reshape(3, 3)
            loc = (cache[mi] @ Rg.T + d.geom_xpos[g] - d.xpos[b]) @ d.xmat[b].reshape(3, 3)   # = Rb^T·(世界 − body 原点)
            lo, hi = loc.min(axis=0), loc.max(axis=0)
            if b in acc:
                lo, hi = np.minimum(acc[b][0], lo), np.maximum(acc[b][1], hi)
            acc[b] = (lo, hi)
        return {self.body_names[b]: dict(center=((lo + hi) / 2).tolist(), half=((hi - lo) / 2).tolist()) for b, (lo, hi) in acc.items()}

    def validate(self, pose):
        """顶点约定自检 (fk_probe2.py 的判法): 在给定姿态下, 每个“顶点直接在 geom 系”算出的最低点高度, 必须等于
        MuJoCo 自己用 mj_geomDistance 量出的“该网格到地板”的距离。第一版用 mj_ray 从下往上打, 射线会先撞到别的部件,
        误报 5.6 cm —— 不要再用射线法。"""
        m, d = self.m, self.d
        d.qpos[:] = m.qpos0
        d.qpos[0:3] = [0.0, 0.0, 0.3]
        d.qpos[3:7] = [0.93, 0.12, -0.2, 0.27]
        d.qpos[7:] = pose
        mujoco.mj_kinematics(m, d)
        worst = 0.0
        for k, g in enumerate(self.cg):
            Rg = d.geom_xmat[g].reshape(3, 3)
            zmine = float((self.hull[k] @ Rg[2]).min() + d.geom_xpos[g][2])
            worst = max(worst, abs(zmine - float(mujoco.mj_geomDistance(m, d, self.gfloor, g, 1.0, None))))
        return worst

    def step(self, q14, quat):
        """返回 dict: R, 各 body 位置 (trunk 在原点), 各脚最低点 (trunk 系), 全机最低点及其 geom 序号。"""
        m, d = self.m, self.d
        R = quat_to_R(quat)
        if R is None:
            return None
        d.qpos[0:3] = 0.0
        # mujoco 四元数是 [w,x,y,z], 与固件一致
        d.qpos[3:7] = np.asarray(quat, dtype=np.float64)
        d.qpos[7:] = q14
        mujoco.mj_kinematics(m, d)
        zmin, kmin, pmin = 1e9, -1, None
        for k, g in enumerate(self.cg):
            Rg = d.geom_xmat[g].reshape(3, 3)
            wz = self.hull[k] @ Rg[2]
            i = int(np.argmin(wz))
            if float(wz[i]) + d.geom_xpos[g][2] < zmin:
                zmin = float(wz[i]) + d.geom_xpos[g][2]
                kmin = k
                pmin = self.hull[k][i] @ Rg.T + d.geom_xpos[g]
        foot = []
        for g in self.foot_g:
            k = self.cg.index(g)
            Rg = d.geom_xmat[g].reshape(3, 3)
            wz = self.hull[k] @ Rg[2]
            foot.append(self.hull[k][int(np.argmin(wz))] @ Rg.T + d.geom_xpos[g])
        return dict(R=R, xpos=d.xpos.copy(), xmat=d.xmat.reshape(m.nbody, 3, 3).copy(), low=pmin, kmin=kmin,
                    foot=np.array(foot), site={n: d.site_xpos[s].copy() for n, s in self.sites.items()})


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="黑匣子 → 全身 3D 姿态 + 机身高度序列 (运动学重建)")
    ap.add_argument("src", nargs="+")
    ap.add_argument("--out", required=True)
    ap.add_argument("--model", default=str(MODEL_DEFAULT))
    ap.add_argument("--min-sec", type=float, default=15.0, help="静站段最短时长 (对标 STAND_Z 用)")
    ap.add_argument("--from", dest="t_from", default=None, help='只处理这个时刻起, "MM-DD HH:MM:SS"')
    ap.add_argument("--to", dest="t_to", default=None)
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    sk = Skeleton(args.model)
    worst = sk.validate(sor.HOME15[P])
    print("模型 %s  sha256 %s…  body %d  碰撞网格 %d  顶点约定自检最大误差 %.2e m" % (
        sk.path.name, sk.sha[:12], len(sk.body_names), len(sk.cg), worst))
    assert worst < 1e-9, "网格顶点坐标约定自检没过 (误差 %.3e m): 不能用“顶点直接在 geom 系”这个约定" % worst

    n_files, n_frames, fs = sht.load(args.src)
    if not fs:
        raise SystemExit("没有读到帧")
    year = time.localtime(fs[0]["wall"]).tm_year
    if args.t_from:
        t0 = parse_t(args.t_from, year)
        fs = [f for f in fs if f["wall"] >= t0]
    if args.t_to:
        t1 = parse_t(args.t_to, year)
        fs = [f for f in fs if f["wall"] <= t1]
    T = len(fs)
    nb = len(sk.body_names)
    wall = np.array([f["wall"] for f in fs], dtype=np.float64)
    h = np.full(T, np.nan)
    roll = np.full(T, np.nan)
    pitch = np.full(T, np.nan)
    yaw = np.full(T, np.nan)
    tilt_fk = np.full(T, np.nan)
    tilt_rec = np.array([f.get("tilt") if f.get("tilt") is not None else np.nan for f in fs], dtype=np.float64)
    R = np.full((T, 3, 3), np.nan)
    rot = np.full((T, nb, 3, 3), np.nan, dtype=np.float32)
    pos = np.full((T, nb, 3), np.nan)
    foot = np.full((T, 2, 3), np.nan)            # 世界系 (地面 z=0)
    foot_b = np.full((T, 2, 3), np.nan)          # trunk 系
    lowp = np.full((T, 3), np.nan)               # 全机最低点, 世界系
    mouth = np.full((T, 3), np.nan)              # 嘴尖 (mouth_tip site), 世界系; 画骨架图用
    support = np.full(T, -1, dtype=np.int32)     # 支撑 body 序号
    supgeom = np.full(T, -1, dtype=np.int32)
    q15 = np.array([f["q15"] for f in fs], dtype=np.float64)
    quat = np.full((T, 4), np.nan)
    vmin = np.array([f.get("V_min") if f.get("V_min") is not None else np.nan for f in fs], dtype=np.float64)
    fallen = np.array([bool(f.get("fallen")) for f in fs])
    policy = np.array([str(f.get("policy")) for f in fs])
    bad = 0
    t_start = time.time()
    for i, f in enumerate(fs):
        d = f.get("d") if isinstance(f.get("d"), dict) else None
        qt = d.get("quat") if d else None
        r = sk.step(q15[i][P], qt) if qt is not None else None
        if r is None:
            bad += 1
            continue
        quat[i] = qt
        R[i] = r["R"]
        rot[i] = r["xmat"]
        h[i] = -r["low"][2]
        pos[i] = r["xpos"]
        pos[i][:, 2] += h[i]
        foot_b[i] = r["foot"]
        foot[i] = r["foot"]
        foot[i][:, 2] += h[i]
        lowp[i] = r["low"] + [0, 0, h[i]]
        mouth[i] = r["site"]["mouth_tip"] + [0, 0, h[i]]
        supgeom[i] = sk.cg[r["kmin"]]
        support[i] = sk.cbody[r["kmin"]]
        roll[i], pitch[i], yaw[i] = np.degrees(euler_zyx(r["R"]))      # npz 与 CSV 统一存度 (2026-12-21 之前 npz 存弧度, 里程计把它又转了一次 → 朝向算反)
        tilt_fk[i] = np.degrees(np.arccos(np.clip(r["R"][2, 2], -1.0, 1.0)))
    dt = time.time() - t_start
    ok = np.isfinite(h)
    print("帧 %d (文件 %d 个; 四元数无效 %d 帧), FK 用时 %.1f s; 源 %s" % (T, n_files, bad, dt, Path(args.src[0]).name))
    print("机身高度 h: 中位 %.4f  p2–p98 %.4f…%.4f  最小 %.4f  最大 %.4f m" % (
        np.nanmedian(h), *np.nanpercentile(h, [2, 98]), np.nanmin(h), np.nanmax(h)))
    sup_names = {}
    for b in np.unique(support[ok]):
        sup_names[sk.body_names[b]] = int(np.sum(support == b))
    print("支撑 body 分布:", ", ".join("%s %d" % (k, v) for k, v in sorted(sup_names.items(), key=lambda kv: -kv[1])))
    a = tilt_fk[ok] - tilt_rec[ok]
    print("倾角自检: FK 躯干倾角 − 黑匣子 tilt, 均值 %+.3f°  p2–p98 %+.3f…%+.3f°  (应当接近 0)" % (
        np.nanmean(a), *np.nanpercentile(a, [2, 98])))

    # 静站对标
    sts = sht.standing_stretches(fs, min_len=args.min_sec)
    lines = ["静站段 (stand / 摇杆 0 / 倾角<10°, ≥%g s) 机身高度 h 对标 STAND_Z = %.3f m" % (args.min_sec, STAND_Z),
             "h = trunk_base 原点离支撑面的高度, 运动学重建 (最低触点贴地), 不是直测", ""]
    allh = []
    for k, s in enumerate(sts):
        idx = np.array([i for i, f in enumerate(fs) if s[0]["wall"] <= f["wall"] <= s[-1]["wall"]])
        idx = idx[np.isfinite(h[idx])]
        if not len(idx):
            continue
        allh.append(h[idx])
        supp = sorted({sk.body_names[b] for b in support[idx]})
        lines.append("  段 %d  %s  %5.1f s  最低电压 %s | h 中位 %.4f  均值 %.4f  p2–p98 %.4f…%.4f  σ %.4f m | 中位 − STAND_Z = %+.1f mm | 支撑 %s" % (
            k + 1, time.strftime("%m-%d %H:%M:%S", time.localtime(s[0]["wall"])), len(s) * 0.02,
            ("%.2f" % np.nanmin(vmin[idx])) if np.isfinite(vmin[idx]).any() else "—",
            np.median(h[idx]), h[idx].mean(), *np.percentile(h[idx], [2, 98]), h[idx].std(),
            1000 * (np.median(h[idx]) - STAND_Z), "/".join(supp)))
    if allh:
        a = np.concatenate(allh)
        lines.append("  合计: 中位 %.4f  p2–p98 %.4f…%.4f m  →  中位 − STAND_Z = %+.1f mm" % (
            np.median(a), *np.percentile(a, [2, 98]), 1000 * (np.median(a) - STAND_Z)))
    else:
        lines.append("  (没有 ≥%g s 的静站段)" % args.min_sec)
    txt = "\n".join(lines)
    print(txt)
    (out / "fk_stand_check.txt").write_text(txt + "\n", encoding="utf-8")

    meta = dict(
        created=time.strftime("%Y-%m-%d %H:%M:%S"), model=str(sk.path), model_sha256=sk.sha,
        joint_order_wire=[sht.NAMES[i] for i in range(15)], joint_order_model=[sht.NAMES[i] for i in P],
        body_names=sk.body_names, body_parent=sk.body_parent, contact_geoms=sk.cname, contact_geom_body=sk.cbody_name,
        boxes=sk.boxes, visual_boxes=sk.visual_boxes,
        frames=T, source_files=n_files, quat_invalid=bad, fk_seconds=round(dt, 2),
        src=[str(Path(p)) for p in args.src], window=dict(frm=args.t_from, to=args.t_to),
        stance_check=txt, stand_z=STAND_Z, angle_unit="deg",
        caveats=[
            "位置是运动学重建 (q15 + IMU 朝向 + MJCF), 不是直测; 平移由“最低触点落在 z=0”确定",
            "腾空时 h 被低估 (当成贴地); 地面不水平时有偏差; 支撑点不在脚上时 (support 字段) h 不是站立高度",
            "世界系 = 重力对齐 + IMU yaw (无磁力计, 慢漂); 水平位置不在此文件里 (Step 2 里程计)",
            "角度约定: pitch>0 = 头端朝下, roll>0 = 右侧朝下; npz 与 CSV 里 roll/pitch/yaw 的单位都是度 (2026-12-21 23:59 之前生成的 npz 是弧度)",
        ])
    np.savez_compressed(out / "fk_frames.npz", wall=wall, h=h, roll=roll, pitch=pitch, yaw=yaw, R=R, rot_bodies=rot, pos_bodies=pos,
                        foot_low=foot, foot_low_body=foot_b, lowest=lowp, mouth=mouth, support_body=support, support_geom=supgeom,
                        q15=q15, quat=quat, V_min=vmin, fallen=fallen, policy=policy, tilt_fk=tilt_fk, tilt_rec=tilt_rec,
                        meta=np.array(json.dumps(meta, ensure_ascii=False)))
    with open(out / "fk_frames.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["wall", "time", "policy", "h_m", "roll_deg", "pitch_deg", "yaw_deg", "tilt_fk_deg", "tilt_rec_deg",
                    "footL_x", "footL_y", "footL_z", "footR_x", "footR_y", "footR_z", "support", "V_min", "fallen"])
        for i in range(T):
            w.writerow(["%.3f" % wall[i], time.strftime("%H:%M:%S", time.localtime(wall[i])) + (".%02d" % (int(wall[i] * 100) % 100)),
                        policy[i], "%.5f" % h[i], "%.3f" % roll[i], "%.3f" % pitch[i], "%.3f" % yaw[i],
                        "%.3f" % tilt_fk[i], "%.2f" % tilt_rec[i]] +
                       ["%.5f" % v for v in foot[i, 0]] + ["%.5f" % v for v in foot[i, 1]] +
                       [sk.body_names[support[i]] if support[i] >= 0 else "-", "%.2f" % vmin[i], int(fallen[i])])
    (out / "fk_meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    print("已写出: %s  (fk_frames.npz / .csv / fk_meta.json / fk_stand_check.txt)" % out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
