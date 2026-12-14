#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""真机交接状态回放 (2026-12-14): 把黑匣子里每一次 walk→stand 交接那一刻的真机状态搬进仿真,
用在役 stand 策略往下跑, 看仿真能否复现"哪些交接摔、哪些不摔"。

为什么要做: 仿真干净条件下(直立站姿+前向速度)怎么都不摔, 但真机 164 次交接里有一批摔了, 且摔前
  stand 槽输出正负交替自激。此前的仿真起点都是"我设想的", 这次用真机实测的起点:
    关节角 q (14 关节, 黑匣子 wire 序; 右踝被 [:14] 截掉 → 用镜像估计, 另跑一档"右踝=HOME"对照)
    关节速度 = 相邻两帧 q 差分 / 实测帧间隔(≈60ms), 再乘 velscale (差分低估峰值, 用 1/2/3 档包住)
    上一拍动作 = walk 网络最后一拍的原始输出 (tg - walk-HOME; robotd 各网络共用这个原始值)
    躯干倾角方向 = 黑匣子重力分量 (gx, gy); 前向速度未知 → v_fwd 两档
    倾斜姿态按重力向量还原, 高度取站立值。
真机结局分类:
    减速摔 = 交接后 1s 内 tilt>45°, 且期间没有切入任何技能(翻跟头/踢/拾取/起坐)
    技能   = 摔前切入了技能 (不属于本问题)
    没摔   = 1s 内没摔
判定同门禁: 摔 = tilt>45° 持续 ≥0.5s。另记交接后 0.5s 的目标抖动 std(Δa) (与真机同口径按 60ms 取样)。
用法: python real_state_replay.py [--onnx 候选.onnx] [--v-fwd 0.3,0.5] [--vel-scale 1,2,3] [--r-ankle mirror|home]
"""
import argparse
import gzip
import json
import sys
from pathlib import Path

import numpy as np
import torch

RL = Path(r"E:\duck_work\microduck_rl")
sys.path.insert(0, r"E:\duck_work\bam")
sys.path.insert(0, str(RL / "src"))
sys.path.insert(0, str(RL / "scripts"))
import decel_capture_gate as cg  # noqa: E402
import decel_gate as dg  # noqa: E402
import decel_handover_gate as hg  # noqa: E402

vb = cg.vb
RAW = Path(r"E:\duck_work\decel_fall\raw")
OUT = Path(r"E:\duck_work\decel_fall")
DEV = "cuda:0"
HOME_S = np.array([0, -0.0873, -0.3350, -0.0049, 0.3315, 0.3491, 0.3491, 0, 0, 0, 0.0873, 0.3350, 0.0049, -0.3315])
HOME_W = np.array([0, -0.0873, -0.4579, -0.0049, 0.453, 0.3491, 0.3491, 0, 0, 0, 0.0873, 0.4579, 0.0049, -0.453])
# 2026-12-14 08:55 更正: HOME_* 是训练序, 黑匣子 q/tg 是 wire 序 (嘴在 9, 右踝被截掉)。按 wire 槽取对应的训练序 HOME:
#   wire 0..8 = 训练序 0..8; wire 9 = 嘴 (不用); wire 10..13 = 右髋偏航/侧摆/俯仰/右膝 = 训练序 9..12。
HOME_W_WIRE = HOME_W[[0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 9, 10, 11, 12]]
HOME_S_WIRE = HOME_S[[0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 9, 10, 11, 12]]
SKILLS = ("roulad", "kick", "ground", "sit", "pick", "spin", "swizzle", "crouch")
# 黑匣子 wire 序 → 训练序: [0..4]=左腿, [5..8]=颈头, [9]=嘴(丢), [10..13]=右髋偏航/侧摆/俯仰/右膝, 右踝缺
BB2TR = {0: 0, 1: 1, 2: 2, 3: 3, 4: 4, 5: 5, 6: 6, 7: 7, 8: 8, 10: 9, 11: 10, 12: 11, 13: 12}
LEG = [2, 3, 4, 11, 12, 13]


def load_handovers():
    hs, cache = [], {}
    for p in sorted(RAW.glob("ev_*.json.gz")):
        fs = json.loads(gzip.open(p, "rb").read().decode("utf-8"))["frames"]
        for i in range(1, len(fs) - 25):
            if fs[i].get("policy") != "stand" or fs[i - 1].get("policy") != "walk":
                continue
            q, tg = fs[i].get("q") or [], fs[i - 1].get("tg") or []
            if len(q) != 14 or len(tg) != 14 or fs[i]["tilt"] is None or fs[i].get("gx") is None:
                continue
            dt = (fs[i]["wall"] - fs[i - 1]["wall"]) if fs[i].get("wall") and fs[i - 1].get("wall") else 0.06
            dt = dt if 0.03 < dt < 0.2 else 0.06
            qd = (np.array(q) - np.array(fs[i - 1]["q"])) / dt if len(fs[i - 1].get("q") or []) == 14 else np.zeros(14)
            fell, skill, t_fall = False, False, None
            for k in range(20):
                f = fs[i + k]
                pol = str(f.get("policy") or "")
                if any(s in pol for s in SKILLS):
                    skill = True
                    break
                if f["tilt"] is not None and f["tilt"] > 45:
                    fell, t_fall = True, k * dt
                    break
            cls = "技能" if skill else ("减速摔" if fell else "没摔")
            # 交接后 0.5s 的目标抖动(真机, 同 60ms 口径)
            acts = [np.array(fs[i + k]["tg"]) - HOME_S_WIRE for k in range(9)
                    if i + k < len(fs) and len(fs[i + k].get("tg") or []) == 14 and not any(s in str(fs[i + k].get("policy") or "") for s in SKILLS)]
            d = float(np.mean(np.abs(np.diff(np.array(acts), axis=0))[:, LEG])) if len(acts) > 2 else float("nan")
            hs.append(dict(ev=p.name, i=i, cls=cls, q=np.array(q), qd=qd, a_raw=np.array(tg) - HOME_W_WIRE, dt=dt,
                           tilt=fs[i]["tilt"], gx=fs[i]["gx"], gy=fs[i]["gy"], vmin=fs[i]["V_min"],
                           tilt_prev=fs[i - 1]["tilt"] if fs[i - 1].get("tilt") is not None else None, dt_frame=dt,
                           real_fell=fell, real_t_fall=t_fall, real_dpost=d))
    return hs


class NoisyNet(hg.Net):
    """hg.Net + 关节速度观测噪声 (2026-12-14): 只加在 actor 观测的速度槽 [20:34], 口径同
    decel_capture_gate.WrappedNet —— ou_tau=0 白噪声, ou_tau>0 为 AR(1) 有色 (dt=20ms)。
    真机速度观测噪声没实测 (黑匣子没记速度); 这里用来问: 真机减速摔的交接状态 + σ2.5 噪声,
    仿真能不能复现真机的"摔的摔、没摔的不摔"。"""

    def __init__(self, fn, home_net, home_env, dev, jv, ou_tau):
        super().__init__(fn, home_net, home_env, dev)
        self.jv, self.ou_tau, self.ou = float(jv), float(ou_tau), None

    def act(self, obs, zero_last=False):
        o = obs.clone()
        if self.jv > 0:
            if self.ou is None:
                self.ou = torch.zeros_like(o[:, 20:34])
            if self.ou_tau > 0:
                rho = float(torch.exp(torch.tensor(-0.02 / self.ou_tau)))
                self.ou = rho * self.ou + float((1 - rho * rho) ** 0.5) * self.jv * torch.randn_like(self.ou)
                o[:, 20:34] += self.ou
            else:
                o[:, 20:34] += torch.randn_like(o[:, 20:34]) * self.jv
        return super().act(o, zero_last)


def quat_from_gravity(gb):
    """机体系重力向量 gb[N,3] → 四元数 (w,x,y,z)[N,4], 使 R·gb = (0,0,-1)。"""
    g = gb / np.linalg.norm(gb, axis=1, keepdims=True)
    d = np.array([0.0, 0.0, -1.0])
    axis = np.cross(g, d)
    ang = np.arccos(np.clip(g @ d, -1, 1))
    n = np.linalg.norm(axis, axis=1, keepdims=True)
    axis = np.where(n > 1e-8, axis / np.maximum(n, 1e-8), np.array([1.0, 0, 0]))
    s = np.sin(ang / 2)[:, None]
    return np.concatenate([np.cos(ang / 2)[:, None], axis * s], 1)


def quat_rot(q, v):
    w, xyz = q[:, :1], q[:, 1:]
    t = 2 * np.cross(xyz, v)
    return v + w * t + np.cross(xyz, t)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--onnx", default=None)
    ap.add_argument("--v-fwd", default="0.3,0.5")
    ap.add_argument("--vel-scale", default="1,2,3")
    ap.add_argument("--r-ankle", default="mirror", choices=["mirror", "home"])
    ap.add_argument("--tag", default="replay")
    ap.add_argument("--kp", type=float, default=None, help="仿真舵机 kp 倍率(默认不改)")
    ap.add_argument("--lag", default=None, help="仿真执行器指令延迟(物理步) 'lo,hi'; 相等即常数。默认不改")
    ap.add_argument("--jv", type=float, default=0.0, help="关节速度观测噪声 std(rad/s); 0=不加(默认, 与以前相同)")
    ap.add_argument("--ou-tau", type=float, default=0.0, help="速度观测噪声 AR(1) 相关时间(s); 0=白噪声")
    ap.add_argument("--seed", type=int, default=0, help="噪声随机种子")
    ap.add_argument("--last-scale", type=float, default=1.0, help="交接第一帧上一拍动作的整体倍率 (默认 1 = 真机原值)")
    ap.add_argument("--gyro-scale", type=float, default=0.0, help="根俯仰角速度 = 此倍率 × 真机倾角变化率 (rad/s); 0 = 不改")
    a = ap.parse_args()
    assert a.jv >= 0 and a.ou_tau >= 0, (a.jv, a.ou_tau)
    torch.manual_seed(a.seed)
    over = ""
    if a.jv > 0:
        over += "_jv%g%s_s%d" % (a.jv, ("_ou%g" % a.ou_tau) if a.ou_tau > 0 else "", a.seed)
    if a.last_scale != 1.0:
        assert a.last_scale > 0, a.last_scale
        over += "_last%g" % a.last_scale
        print("上一拍动作整体 ×%g" % a.last_scale, flush=True)
        print("速度观测噪声: σ=%g rad/s, τ=%g s, seed=%d (只加在 actor 观测速度槽)" % (a.jv, a.ou_tau, a.seed), flush=True)
    if a.kp is not None or a.lag:
        import loop_probe as lp   # 只为复用它的 build_env_over(kp / 指令延迟覆盖); 它会把 vb.build_env 换成带覆盖的版本
        al = tuple(int(v) for v in a.lag.split(",")) if a.lag else None
        if al and len(al) == 1:
            al = (al[0], al[0])                     # 只给一个数 = 常数延迟
        lp.CUR.update(kp=a.kp, act_lag=al, jv_lag=None, q_lag=None)
        over += "_kp%s_lag%s" % (a.kp, (al[0] if al and al[0] == al[1] else "%d-%d" % al) if al else "orig")
        print("仿真执行器覆盖: kp ×%s, 指令延迟 %s 物理步 (5ms/步)" % (a.kp, al), flush=True)
    hs = load_handovers()
    cls_n = {c: sum(1 for h in hs if h["cls"] == c) for c in ("减速摔", "技能", "没摔")}
    print("真机交接 %d 次: %s" % (len(hs), cls_n), flush=True)
    for c in ("减速摔", "技能", "没摔"):
        d = [h["real_dpost"] for h in hs if h["cls"] == c and h["real_dpost"] == h["real_dpost"]]
        print("   %-4s 真机交接后0.5s |Δa| 中位 %.2f (n=%d)" % (c, float(np.median(d)) if d else float("nan"), len(d)), flush=True)

    vfs = [float(v) for v in a.v_fwd.split(",")]
    vss = [float(v) for v in a.vel_scale.split(",")]
    combos = [(v, s) for v in vfs for s in vss]
    H = len(hs)
    N = H * len(combos)
    env = vb.build_env(N, DEV, 0)
    bench = vb.Bench(env)
    robot = bench.robot
    servo_idx = [i for i, nm in enumerate(robot.joint_names) if not nm.startswith("passive_")]
    home_env = robot.data.default_joint_pos[0, servo_idx].detach().float().cpu()
    _, home_stand, _ = hg.contract_home(hg.STAND_SHA)
    assert torch.allclose(home_env, home_stand, atol=1e-5)
    _fn = dg.DualOnnxMLP(a.onnx or str(hg.STAND), DEV)
    net = (NoisyNet(_fn, home_stand, home_env, DEV, a.jv, a.ou_tau) if a.jv > 0
           else hg.Net(_fn, home_stand, home_env, DEV))   # 原生: 观测原样进, 输出原样出; --jv>0 时速度观测槽加噪
    cg.OPT.update(jv=0.0, av=0.0, alpha=None, carry=True, ou_tau=0.0, prop=0.0)
    nJ = len(robot.joint_names)
    rep = np.tile(np.arange(H), len(combos))
    qpos = np.zeros((N, nJ)); qvel = np.zeros((N, nJ))
    last = np.zeros((N, 14))
    for n in range(N):
        h = hs[rep[n]]
        q14 = np.zeros(14); qd14 = np.zeros(14); a14 = np.zeros(14)
        for b, t in BB2TR.items():
            q14[t], qd14[t], a14[t] = h["q"][b], h["qd"][b], h["a_raw"][b]
        q14[13] = -h["q"][4] if a.r_ankle == "mirror" else HOME_S[13]
        qd14[13] = -h["qd"][4] if a.r_ankle == "mirror" else 0.0
        a14[13] = -h["a_raw"][4] if a.r_ankle == "mirror" else 0.0
        qpos[n, servo_idx] = q14
        qvel[n, servo_idx] = qd14 * combos[n // H][1]
        last[n] = a14 * a.last_scale
    gb = np.stack([np.array([hs[r]["gx"], hs[r]["gy"], 0.0]) for r in rep])
    gb[:, 2] = -np.sqrt(np.clip(1.0 - gb[:, 0] ** 2 - gb[:, 1] ** 2, 0.05, 1.0))
    quat = quat_from_gravity(gb)
    v_fwd = np.array([combos[n // H][0] for n in range(N)])
    vw = quat_rot(quat, np.stack([v_fwd, np.zeros(N), np.zeros(N)], 1))
    root = np.zeros((N, 13))
    orig = bench.env.scene.env_origins.cpu().numpy()
    root[:, :3] = orig + np.array([0, 0, 0.115])
    root[:, 3:7] = quat
    root[:, 7:10] = vw
    if a.gyro_scale != 0.0:                       # 俯仰角速度: 倾角增大(前俯) = 绕机体 +y 正转
        n_set = 0
        for n in range(N):
            h = hs[rep[n]]
            if h["tilt"] is not None and h.get("tilt_prev") is not None and h.get("dt_frame"):
                root[n, 11] = a.gyro_scale * np.deg2rad(h["tilt"] - h["tilt_prev"]) / h["dt_frame"]
                n_set += 1
        assert n_set == N, ("倾角变化率缺失", n_set, N)
        over += "_gyro%g" % a.gyro_scale
        print("根俯仰角速度 = %g × 真机倾角变化率 (中位 %.2f rad/s)" % (a.gyro_scale, float(np.median(np.abs(root[:, 11])))), flush=True)
    env.reset()
    robot.write_joint_state_to_sim(torch.tensor(qpos, dtype=torch.float32, device=DEV), torch.tensor(qvel, dtype=torch.float32, device=DEV))
    robot.write_root_state_to_sim(torch.tensor(root, dtype=torch.float32, device=DEV))
    zero3, body = torch.zeros(N, 3, device=DEV), torch.zeros(N, 6, device=DEV)
    bench.set_commands(zero3, body)
    obs = bench.refresh_obs()
    env.action_manager._action[:] = torch.tensor(last, dtype=torch.float32, device=DEV)   # 上一拍动作 = walk 原始输出(真机口径)
    obs = env.observation_manager.compute(update_history=True)

    T = 75                                   # 1.5s
    tilts, acts = [], []
    for t in range(T):
        act = net.act(obs["actor"])
        acts.append(act.clone())
        obs, *_ = env.step(act)
        bench.set_commands(zero3, body)
        tilts.append(bench.state()["tilt"].clone())
    tl = torch.stack(tilts)                  # [T, N]
    A = torch.stack(acts).cpu().numpy()      # [T, N, 14]
    fell = torch.zeros(N, dtype=torch.bool, device=DEV)
    for t in range(24, T):                   # ≥0.5s 窗口
        fell |= (tl[t - 24:t + 1] > 45).all(0)
    A60 = A[::3]                             # 60ms 取样
    dpost = np.abs(np.diff(A60[:9], axis=0))[:, :, LEG].mean(axis=(0, 2))   # 交接后 ~0.5s
    maxtilt = tl.max(0).values.cpu().numpy()
    maxabs = np.abs(A60[:9])[:, :, LEG].max(axis=(0, 2))

    print("=" * 100)
    print("仿真回放 (每档 = %d 次真机交接)  候选=%s  右踝=%s  仿真覆盖=%s" % (
        H, a.onnx or "在役部署包", a.r_ankle, over or "无"), flush=True)
    print("  %5s %4s | %-26s | %-26s | %-26s" % ("v_fwd", "v×", "减速摔的真机交接 → 仿真", "技能前交接(不该摔) → 仿真", "没摔的真机交接 → 仿真"))
    table = []
    for ci, (v, s) in enumerate(combos):
        sl = slice(ci * H, (ci + 1) * H)
        out = []
        for c in ("减速摔", "技能", "没摔"):
            m = np.array([hs[r]["cls"] == c for r in rep[sl]])
            f = float(fell[sl].cpu().numpy()[m].mean() * 100) if m.any() else float("nan")
            mt = float(np.median(maxtilt[sl][m])) if m.any() else float("nan")
            dp = float(np.median(dpost[sl][m])) if m.any() else float("nan")
            out.append("摔 %5.1f%% 倾角p50 %5.1f° Δa %.2f" % (f, mt, dp))
            table.append(dict(v=v, s=s, cls=c, fell_pct=round(f, 1), maxtilt_p50=round(mt, 1), dpost=round(dp, 2), n=int(m.sum())))
        print("  %5.2f %4.1f | %s | %s | %s" % (v, s, *out), flush=True)
    # 逐次对照: 真机减速摔的交接, 在各档里摔不摔
    print("-" * 100)
    print("真机减速摔的交接逐次 (仿真摔档数 / 总档数):")
    for k, h in enumerate(hs):
        if h["cls"] != "减速摔":
            continue
        idx = [ci * H + k for ci in range(len(combos))]
        print("   %s 倾角%.1f° Vmin%.2f 真机到摔%.2fs 真机Δa%.2f | 仿真最大倾角 %s" % (
            h["ev"][3:22], h["tilt"], h["vmin"], h["real_t_fall"] or -1, h["real_dpost"],
            " ".join("%4.0f" % x for x in maxtilt[idx])))
    (OUT / ("%s_%s%s_summary.json" % (a.tag, Path(a.onnx).stem[:24] if a.onnx else "deployed", over))).write_text(json.dumps(dict(
        onnx=a.onnx or "deployed", r_ankle=a.r_ankle, combos=combos, table=table, n_handovers=H, cls_n=cls_n,
        sim_override=dict(kp=a.kp, act_lag=(tuple(int(v) for v in a.lag.split(",")) if a.lag else None),
                          jv_noise=a.jv, ou_tau=a.ou_tau, seed=a.seed, last_scale=a.last_scale, gyro_scale=a.gyro_scale),
        timestamp=__import__("time").strftime("%Y-%m-%d %H:%M:%S")), ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
