#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""噪声模型再校准(2026-12-14 run17n 训练启动后立即做): 真机 stand 槽静站抖动的多阶自相关。

起因: 冒烟测试里"有色 σ=4 τ=150ms"模型下, 在役策略的仿真静站抖动幅度≈真机 2 倍、
      一阶相关 +0.1~0.17 (真机 +0.38~0.49) —— 能复现"摔", 但形态对不上真机。
      训练配方的 τ 上限 0.25s 是否够, 取决于真机噪声到底多"慢"。

真机侧(黑匣子 tg, 20Hz, stand 槽安静站立段): std(Δa), 自相关 ρ1..ρ6 (0~300ms), 关节角 q 的 std。
仿真侧(同一在役 ONNX, 同一 env): 扫噪声模型, 输出同口径统计量, 找与真机最接近的模型。
  白噪声 σ ∈ {2,3,4};  AR(1) σ ∈ {1,2,3,4,6} × τ ∈ {0.1,0.15,0.25,0.4,0.6,1.0}
只读, 不改任何文件。结论用于判断 run17n 的随机化区间是否覆盖真机噪声。
"""
import gzip
import json
import sys
from pathlib import Path

import numpy as np
import torch

RAW = Path(r"E:\duck_work\decel_fall\raw")
RL = Path(r"E:\duck_work\microduck_rl")
sys.path.insert(0, r"E:\duck_work\bam")
sys.path.insert(0, str(RL / "src"))
sys.path.insert(0, str(RL / "scripts"))

LEG_BB = [(2, "L髋俯仰"), (3, "L膝"), (4, "L踝"), (12, "R髋俯仰"), (13, "R膝")]   # 黑匣子 wire 序下标
HOME_S = {2: -0.335, 3: -0.0049, 4: 0.3315, 12: 0.335, 13: 0.0049}
NAMES = [n for _, n in LEG_BB]
LAGS = 6


def acf(x, lags):
    """单段序列 x[T,K] → rho[l, K] (l=1..lags), 用全局均值。"""
    x = x - x.mean(0, keepdims=True)
    v = (x * x).mean(0)
    out = []
    for l in range(1, lags + 1):
        out.append((x[:-l] * x[l:]).mean(0) / np.maximum(v, 1e-12))
    return np.stack(out)            # [lags, K]


# ── 真机 ────────────────────────────────────────────────────────────────────
segs, qsegs, tilts = [], [], []
for p in sorted(RAW.glob("ev_*.json.gz")):
    d = json.loads(gzip.open(p, "rb").read().decode("utf-8"))
    cur_pol, since, run, qrun = None, 999, [], []
    for f in d["frames"]:
        tg, q, pol = f.get("tg") or [], f.get("q") or [], f.get("policy")
        since = 0 if pol != cur_pol else since + 1
        cur_pol = pol
        ok = (len(tg) == 14 and len(q) == 14 and isinstance(pol, str) and pol == "stand"
              and since >= 10 and f["tilt"] < 10)
        if ok:
            run.append([tg[k] - HOME_S[k] for k, _ in LEG_BB])
            qrun.append([q[k] for k, _ in LEG_BB])
            tilts.append(f["tilt"])
        elif run:
            if len(run) >= 30:
                segs.append(np.array(run)); qsegs.append(np.array(qrun))
            run, qrun = [], []
    if len(run) >= 30:
        segs.append(np.array(run)); qsegs.append(np.array(qrun))
A = segs                                           # 列表, 每段长度不同 [T_i, K]
real_d = np.array([np.diff(s, axis=0).std(0) for s in A]).mean(0)
real_rho = np.array([acf(s, LAGS) for s in A]).mean(0)          # [LAGS, K]
real_q = np.array([s.std(0) for s in qsegs]).mean(0)
print("=" * 100)
print("① 真机 stand 槽安静站立: %d 段 (每段≥30 帧@20Hz), 共 %d 帧; 段内倾角中位 %.1f°"
      % (len(A), sum(len(s) for s in A), float(np.median(tilts))))
print("   %-8s std(Δa)   " % "" + "  ".join("ρ%d(%dms)" % (l, 50 * l) for l in range(1, LAGS + 1)) + "   q的std(rad)")
for k, n in enumerate(NAMES):
    print("   %-8s %.3f      " % (n, real_d[k]) + "  ".join("%+6.2f  " % real_rho[l, k] for l in range(LAGS)) + "   %.4f" % real_q[k])

# ── 仿真 ────────────────────────────────────────────────────────────────────
import decel_capture_gate as cg  # noqa: E402
import decel_gate as dg  # noqa: E402
import decel_handover_gate as hg  # noqa: E402

DEV = "cuda:0"
N, T = 96, 300
torch.manual_seed(0)
_, home_stand, _ = hg.contract_home(hg.STAND_SHA)
env = cg.vb.build_env(N, DEV, 0)
bench = cg.vb.Bench(env)
servo_idx = [i for i, nm in enumerate(bench.robot.joint_names) if not nm.startswith("passive_")]
home_env = bench.robot.data.default_joint_pos[0, servo_idx].detach().float().cpu()
assert torch.allclose(home_env, home_stand, atol=1e-5)
SIM_COLS = [2, 3, 4, 11, 12]                          # 仿真动作序里的同名列
ids = torch.arange(N, device=DEV)
zero3, body = torch.zeros(N, 3, device=DEV), torch.zeros(N, 6, device=DEV)


def sim_stats(jv, tau):
    torch.manual_seed(1)
    net = cg.WrappedNet(hg.Net(dg.DualOnnxMLP(str(hg.STAND), DEV), home_stand, home_env, DEV), N)
    cg.OPT.update(jv=jv, av=0.0, alpha=None, carry=True, ou_tau=tau, prop=0.0)
    env.reset()
    bench.set_commands(zero3, body)
    obs = bench.refresh_obs()
    acts, qs, tl = [], [], []
    for _ in range(T):
        a = net.act(obs["actor"], ids)
        acts.append(a.clone())
        obs, *_ = env.step(a)
        bench.set_commands(zero3, body)
        qs.append(bench.robot.data.joint_pos[:, servo_idx].clone())
        tl.append(bench.state()["tilt"].clone())
    Aa = torch.stack(acts)[50:].cpu().numpy()[:, :, SIM_COLS]        # [T', N, 5]
    Qall = torch.stack(qs)[50:]                                   # [T', N, 14]
    Qq = (Qall[:, :, SIM_COLS] - home_env.to(DEV)[None, None, SIM_COLS]).cpu().numpy()
    i20 = np.round(np.arange(0, Aa.shape[0] / 50, 0.05) * 50).astype(int)
    i20 = i20[i20 < Aa.shape[0]]
    per = np.array([acf(Aa[i20][:, e], LAGS) for e in range(N)]).mean(0)   # [LAGS, 5]
    d = np.array([np.diff(Aa[i20][:, e], axis=0).std(0) for e in range(N)]).mean(0)
    qs_ = np.array([Qq[i20][:, e].std(0) for e in range(N)]).mean(0)
    t = torch.stack(tl)[50:]
    return d, per, qs_, float(t.median()), float(t.flatten().quantile(0.9))


models = [("白", 0.0, 0.0)] + [("白", s, 0.0) for s in (2.0, 3.0, 4.0)] + \
         [("AR", s, t) for t in (0.1, 0.15, 0.25, 0.4, 0.6, 1.0) for s in (1.0, 2.0, 3.0, 4.0, 6.0)]
print("=" * 100)
print("② 仿真同一在役 ONNX, 静站, 噪声只加在关节速度观测上 (每模型 %d env × 5s)" % N)
print("   %-14s std(Δa) 髋/膝/踝/R髋/R膝   | ρ1..ρ3 (L髋俯仰)  | q的std 髋/膝/踝   | 倾角 p50/p90 | 与真机偏差"
      % "噪声模型")
rows = []
for kind, s, t in models:
    d, rho, q, t50, t90 = sim_stats(s, t)
    # 偏差 = 五关节 std(Δa) 相对误差的 RMS + 五关节 ρ1,ρ2 绝对误差均值
    e_amp = float(np.sqrt(np.mean(((d - real_d) / real_d) ** 2)))
    e_rho = float(np.mean(np.abs(rho[:2] - real_rho[:2])))
    e_q = float(np.sqrt(np.mean(((q - real_q) / real_q) ** 2)))
    rows.append((kind, s, t, d, rho, q, e_amp, e_rho, e_q))
    print("   %-14s %s | %+5.2f %+5.2f %+5.2f | %s | %4.1f/%4.1f | 幅度%4.2f ρ%4.2f q%5.2f"
          % ("%s σ%g%s" % (kind, s, "" if t == 0 else " τ%g" % t),
             "/".join("%.2f" % x for x in d[:3]),
             rho[0, 0], rho[1, 0], rho[2, 0],
             "/".join("%.3f" % x for x in q[:3]), t50, t90, e_amp, e_rho, e_q))

print("=" * 100)
best = sorted(rows, key=lambda r: r[6] ** 2 + (2.0 * r[7]) ** 2)[:6]
print("③ 综合最接近真机的 6 个模型 (幅度相对误差 RMS + 2×ρ1ρ2 绝对误差):")
for kind, s, t, d, rho, q, e_amp, e_rho, e_q in best:
    print("   %s σ%g τ%g: std(Δa) %s | ρ1..ρ6(L髋) %s | q std %s | 幅度%4.2f ρ%4.2f q%5.2f"
          % (kind, s, t, "/".join("%.2f" % x for x in d), " ".join("%+.2f" % x for x in rho[:, 0]),
             "/".join("%.3f" % x for x in q), e_amp, e_rho, e_q))
json.dump(dict(real=dict(dstd=real_d.tolist(), rho=real_rho.tolist(), q_std=real_q.tolist(), n_segs=len(A)),
               names=NAMES,
               sim=[dict(kind=r[0], sigma=r[1], tau=r[2], dstd=r[3].tolist(), rho=r[4].tolist(),
                         q_std=r[5].tolist(), err_amp=r[6], err_rho=r[7], err_q=r[8]) for r in rows]),
          open(Path(r"E:\duck_work\decel_fall\acf_calib.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("已写 decel_fall/acf_calib.json")
