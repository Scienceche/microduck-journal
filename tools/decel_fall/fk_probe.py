#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""FK 重建前的三个约定探针 (2026-12-21 写; 只读, CPU)。
  ① 模型默认关节角 qpos0 与在役包 HOME15 是否同一套零位/符号 (是 → q15 可直接当模型关节角);
  ② 碰撞网格顶点的坐标约定: MuJoCo ≥2.3 把网格顶点重定心到质心 (mesh_pos/mesh_quat 记录回原坐标系的变换),
     geom 世界系到底是“原网格系”还是“重定心系”要实测 —— 判据: 顶点云的 AABB 半边长应等于 m.geom_size, 且中心应对得上;
  ③ 用真实静站帧 (关节角均值 + 四元数均值) 做 FK, 看“最低触地点贴地”时的 trunk 高度离 STAND_Z=0.115 多远。
用法: python decel_fall\fk_probe.py <robot_groundcontact.xml> <黑匣子目录>"""
import sys
from pathlib import Path

import mujoco
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import stand_head_twitch as sht  # noqa: E402
import stand_obs_replay as sor  # noqa: E402

np.set_printoptions(precision=4, suppress=True, linewidth=160)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    m = mujoco.MjModel.from_xml_path(str(Path(sys.argv[1]).resolve()))
    d = mujoco.MjData(m)

    def jn(j):
        return mujoco.mj_id2name(m, mujoco.mjtObj.mjOBJ_JOINT, j)

    print("① 模型 qpos0 (关节部分) 对 在役包 HOME15 (去嘴):")
    q0 = m.qpos0[7:]
    home = sor.HOME15[sor.P]
    for i, j in enumerate(range(1, m.njnt)):
        flag = "" if abs(q0[i] - home[i]) < 1e-3 else "   ← 不一致"
        print("   %-18s qpos0 %+.4f  HOME %+.4f%s" % (jn(j), q0[i], home[i], flag))
    print("   最大差 %.4f rad" % np.abs(q0 - home).max())

    # ② 顶点约定
    d.qpos[:] = m.qpos0
    mujoco.mj_kinematics(m, d)
    print()
    print("② 碰撞网格顶点约定 (qpos0):")
    for g in range(m.ngeom):
        if not (m.geom_contype[g] | m.geom_conaffinity[g]):
            continue
        mi = m.geom_dataid[g]
        if m.geom_type[g] != mujoco.mjtGeom.mjGEOM_MESH or mi < 0:
            continue
        v = m.mesh_vert[m.mesh_vertadr[mi]: m.mesh_vertadr[mi] + m.mesh_vertnum[mi]]
        R = d.geom_xmat[g].reshape(3, 3)
        raw = v @ R.T + d.geom_xpos[g]                                   # 约定 B: 顶点直接在 geom 系
        mp, mq = m.mesh_pos[mi], m.mesh_quat[mi]
        rm = np.zeros(9)
        mujoco.mju_quat2Mat(rm, mq)
        v2 = v @ rm.reshape(3, 3).T + mp
        cen = v2 @ R.T + d.geom_xpos[g]                                   # 约定 A: 先回原网格系
        for tag, P in (("B 直接", raw), ("A 过 mesh_pos", cen)):
            half = (P.max(axis=0) - P.min(axis=0)) / 2
            print("   geom %-22s 网格 %-28s %-12s AABB半边长 %s  对 geom_size %s  偏差 %.4f  中心-geom_xpos %s" % (
                mujoco.mj_id2name(m, mujoco.mjtObj.mjOBJ_GEOM, g) or "(无名)",
                mujoco.mj_id2name(m, mujoco.mjtObj.mjOBJ_MESH, mi) or "", tag, half, m.geom_size[g],
                np.abs(half - m.geom_size[g]).max(), (P.max(axis=0) + P.min(axis=0)) / 2 - d.geom_xpos[g]))
        print("      mesh_pos %s  顶点数 %d" % (mp, len(v)))
    print("   约定判读: 哪一种的“AABB 半边长 = geom_size、偏差 ≈ 0”就是对的")

    # ③ 真实静站帧
    n_files, n_frames, fs = sht.load([sys.argv[2]])
    sts = [s for s in sht.standing_stretches(fs) if len(s) >= 750]
    print()
    print("③ 真实静站 (≥15 s) %d 段, 每段用关节角均值 + 平均四元数做 FK:" % len(sts))
    coll = [g for g in range(m.ngeom) if (m.geom_contype[g] | m.geom_conaffinity[g]) and m.geom_type[g] == mujoco.mjtGeom.mjGEOM_MESH]
    verts = []
    for g in coll:
        mi = m.geom_dataid[g]
        verts.append(m.mesh_vert[m.mesh_vertadr[mi]: m.mesh_vertadr[mi] + m.mesh_vertnum[mi]])
    import time
    for s in sts:
        Q = np.array([f["q15"] for f in s], dtype=np.float64)
        quat = np.array([f["d"]["quat"] for f in s], dtype=np.float64)
        qm = Q.mean(axis=0)
        qav = quat.mean(axis=0)
        qav /= np.linalg.norm(qav)
        d.qpos[:] = m.qpos0
        d.qpos[0:3] = 0
        d.qpos[3:7] = qav
        d.qpos[7:] = qm[sor.P]
        mujoco.mj_kinematics(m, d)
        zmin = 1e9
        gmin = -1
        for g, v in zip(coll, verts):
            z = float((v @ d.geom_xmat[g].reshape(3, 3).T + d.geom_xpos[g])[:, 2].min())
            if z < zmin:
                zmin, gmin = z, g
        trunk_tilt = np.degrees(np.arccos(np.clip(d.xmat[1].reshape(3, 3)[2, 2], -1, 1)))
        print("   %s  %.0f s  最低电压 %s | trunk 高度 (最低触点贴地) %.4f m  (STAND_Z 0.115, 差 %+.1f mm)  最低触点 geom=%s body=%s  trunk 倾角 %.1f°  记录倾角均值 %.1f°" % (
            time.strftime("%m-%d %H:%M:%S", time.localtime(s[0]["wall"])), len(s) * 0.02,
            "%.2f" % min(f.get("V_min") or 9 for f in s), -zmin, 1000 * (-zmin - 0.115),
            mujoco.mj_id2name(m, mujoco.mjtObj.mjOBJ_GEOM, gmin),
            mujoco.mj_id2name(m, mujoco.mjtObj.mjOBJ_BODY, int(m.geom_bodyid[gmin])), trunk_tilt,
            float(np.mean([f["tilt"] for f in s]))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
