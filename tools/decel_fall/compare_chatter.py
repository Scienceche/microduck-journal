#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""动作抖动: 真机(黑匣子 tg) vs 仿真(同一 ONNX 逐拍输出) 对比(2026-12-14, 只读)。

真机黑匣子显示 stand 槽"安静站立"时目标仍逐帧大幅翻转。本脚本回答:
这个抖动是网络固有的(仿真里也有), 还是真机特有(观测噪声被网络放大)?
统计量(每关节): 动作标准差 std(a), 一阶差分标准差 std(Δa), 一阶自相关 ρ1(越负=越接近逐拍交替)。
  真机: 20Hz 采样的 tg - HOME_stand; 取 stand 槽安静站立段(tilt<10°, 切入≥0.5s, 连续≥20帧)
        与 walk 槽行走段(tilt<15°, 连续≥20帧)。
  仿真: 同一 ONNX 在 env 里逐控制拍(50Hz)的输出, 再按时间就近重采样到 20Hz 与真机同口径。
关节(14 槽内可解读的腿部): 2 L髋俯仰, 3 L膝, 4 L踝, 12 R髋俯仰, 13 R膝。
"""
import gzip
import json
import sys
from pathlib import Path

import numpy as np

RAW = Path(__file__).parent / "raw"
LEG = [(2, "L髋俯仰"), (3, "L膝"), (4, "L踝"), (12, "R髋俯仰"), (13, "R膝")]
HOME_S = {2: -0.335, 3: -0.0049, 4: 0.3315, 12: 0.335, 13: 0.0049}
HZ = 20


def stats(series):
    """series: [T, K] → 每列 (std, std_diff, rho1)。"""
    out = []
    x = np.asarray(series, dtype=float)
    for k in range(x.shape[1]):
        a = x[:, k]
        d = np.diff(a)
        rho = float(np.corrcoef(a[:-1], a[1:])[0, 1]) if a.std() > 1e-9 and len(a) > 3 else float("nan")
        out.append((float(a.std()), float(d.std()), rho))
    return out


# ── 真机 ───────────────────────────────────────────────────────────────────
stand_runs, walk_runs = [], []
for p in sorted(RAW.glob("ev_*.json.gz")):
    d = json.loads(gzip.open(p, "rb").read().decode("utf-8"))
    fs = d["frames"]
    cur_pol, since_switch, run, run_pol = None, 999, [], None   # run_pol = 段内策略(修复归类 bug)
    for f in fs:
        tg = f.get("tg") or []
        pol = f.get("policy")
        since_switch = 0 if pol != cur_pol else since_switch + 1
        cur_pol = pol
        ok = (len(tg) == 14 and isinstance(pol, str)
              and ((pol == "stand" and since_switch >= 10 and f["tilt"] < 10)
                   or (pol == "walk" and since_switch >= 10 and f["tilt"] < 15)))
        if ok:
            run.append([tg[k] - HOME_S.get(k, 0.0) for k, _ in LEG])
            run_pol = pol   # 2026-12-14: 归属按"段内"的策略, 不是"段结束那一帧"的策略
        elif run:
            if len(run) >= 20:
                (stand_runs if run_pol == "stand" else walk_runs).append(run)
            run = []
    if len(run) >= 20:
        (stand_runs if run_pol == "stand" else walk_runs).append(run)


def agg(runs, tag):
    if not runs:
        print("  %s: 无数据" % tag)
        return
    st = np.array([stats(r) for r in runs])  # [R, K, 3]
    print("  %s: %d 段 / %d 帧(20Hz)" % (tag, len(runs), sum(len(r) for r in runs)))
    for k, (_, name) in enumerate(LEG):
        print("     %-7s std(a) %.3f   std(Δa) %.3f   ρ1 %+.2f" % (name, st[:, k, 0].mean(), st[:, k, 1].mean(), np.nanmean(st[:, k, 2])))


print("=" * 84)
print("① 真机(黑匣子 tg, 20Hz)")
agg(stand_runs, "stand 槽 安静站立")
agg(walk_runs, "walk 槽 行走")

# ── 仿真 ───────────────────────────────────────────────────────────────────
RL = Path(r"E:\duck_work\microduck_rl")
sys.path.insert(0, r"E:\duck_work\bam")
sys.path.insert(0, str(RL / "src"))
sys.path.insert(0, str(RL / "scripts"))
import torch  # noqa: E402
import decel_gate as dg  # noqa: E402
import decel_handover_gate as hg  # noqa: E402

vb = hg.vb
dev = "cuda:0"
torch.manual_seed(0)
_, home_walk, _ = hg.contract_home("f8015443d9b8bec36f9073f4ea46631d69d77405a1c98f88a473fff160c6459b")
_, home_stand, _ = hg.contract_home(hg.STAND_SHA)
N, T = 32, 200  # 4 s @50Hz
env = vb.build_env(N, dev, 0)
bench = vb.Bench(env)
servo_idx = [i for i, n in enumerate(bench.robot.joint_names) if not n.startswith("passive_")]
home_env = bench.robot.data.default_joint_pos[0, servo_idx].detach().float().cpu()
nets = {
    "stand槽(仿真) 静站": (hg.Net(dg.DualOnnxMLP(str(hg.STAND), dev), home_stand, home_env, dev), 0.0),
    "walk复合体(仿真,A0口径) 行走vx0.3": (hg.Net(dg.DualOnnxMLP(str(hg.COMP), dev), home_env, home_env, dev), 0.3),
}
print("=" * 84)
print("② 仿真(同一 ONNX, 50Hz 逐拍; 括号内=重采样到 20Hz 同口径)")
for tag, (net, vx) in nets.items():
    env.reset()
    twist = torch.zeros(N, 3, device=dev)
    twist[:, 0] = vx
    body = torch.zeros(N, 6, device=dev)
    bench.set_commands(twist, body)
    obs = bench.refresh_obs()
    acts = []
    for t in range(T):
        a = net.act(obs["actor"])
        acts.append(a[:, :].clone())
        obs, *_ = env.step(a)
        bench.set_commands(twist, body)
    A = torch.stack(acts)[40:]  # 丢前 0.8s 瞬态
    leg_cols = [2, 3, 4, 11, 12]  # 仿真动作序 = 训练 14 关节序: L髋俯仰2, L膝3, L踝4, R髋俯仰11, R膝12
    A = A[:, :, leg_cols].cpu().numpy()
    idx20 = np.round(np.arange(0, A.shape[0] / 50, 0.05) * 50).astype(int)
    idx20 = idx20[idx20 < A.shape[0]]
    s50, s20 = stats(A), stats(A[idx20])
    print("  %s:" % tag)
    for k, (_, name) in enumerate(LEG):
        print("     %-7s std(a) %.3f (%.3f)   std(Δa) %.3f (%.3f)   ρ1 %+.2f (%+.2f)"
              % (name, s50[k][0], s20[k][0], s50[k][1], s20[k][1], s50[k][2], s20[k][2]))
