#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""噪声辨识: 给仿真的关节速度观测注入白噪声, 看多强能让 stand 槽的动作抖动对上真机(2026-12-14)。

真机 stand 槽静站时 髋/膝 的 std(Δa)=0.28/0.30, 仿真同一 ONNX 只有 0.11/0.03
(compare_chatter.py) → 真机多出来的抖动来自输入被网络放大。最可疑的是关节速度观测。
本脚本扫噪声强度, 输出同口径统计量, 用于挑出"等效真机噪声级"; 该噪声级再喂给
decel_capture_gate 看接手包线掉多少。
观测布局: [0:3] 角速度, [20:34] 关节速度。
"""
import sys
from pathlib import Path

import numpy as np
import torch

RL = Path(r"E:\duck_work\microduck_rl")
sys.path.insert(0, r"E:\duck_work\bam")
sys.path.insert(0, str(RL / "src"))
sys.path.insert(0, str(RL / "scripts"))
import decel_gate as dg  # noqa: E402
import decel_handover_gate as hg  # noqa: E402

vb = hg.vb
dev = "cuda:0"
torch.manual_seed(0)
_, home_walk, _ = hg.contract_home("f8015443d9b8bec36f9073f4ea46631d69d77405a1c98f88a473fff160c6459b")
_, home_stand, _ = hg.contract_home(hg.STAND_SHA)
N, T = 64, 200
env = vb.build_env(N, dev, 0)
bench = vb.Bench(env)
servo_idx = [i for i, n in enumerate(bench.robot.joint_names) if not n.startswith("passive_")]
home_env = bench.robot.data.default_joint_pos[0, servo_idx].detach().float().cpu()
net = hg.Net(dg.DualOnnxMLP(str(hg.STAND), dev), home_stand, home_env, dev)
zero3 = torch.zeros(N, 3, device=dev)
body = torch.zeros(N, 6, device=dev)
LEG_COLS = [2, 3, 4, 11, 12]
NAMES = ["L髋俯仰", "L膝", "L踝", "R髋俯仰", "R膝"]
REAL = {"L髋俯仰": (0.266, 0.282, 0.38), "L膝": (0.309, 0.302, 0.45), "L踝": (0.160, 0.205, 0.16),
        "R髋俯仰": (0.247, 0.251, 0.42), "R膝": (0.299, 0.282, 0.49)}


def stats(x):
    out = []
    for k in range(x.shape[1]):
        a = x[:, k]
        rho = float(np.corrcoef(a[:-1], a[1:])[0, 1]) if a.std() > 1e-9 else float("nan")
        out.append((float(a.std()), float(np.diff(a).std()), rho))
    return out


print("每行 = 64 env 各 3.2s 静站, 20Hz 重采样口径。真机: " + ", ".join(
    "%s std %.2f Δ %.2f ρ1 %+.2f" % (k, *v) for k, v in REAL.items()))
for jv, av in [(0.0, 0.0), (0.5, 0.05), (1.0, 0.1), (2.0, 0.2), (4.0, 0.4), (8.0, 0.8)]:
    env.reset()
    bench.set_commands(zero3, body)
    obs = bench.refresh_obs()
    acts = []
    for t in range(T):
        o = obs["actor"].clone()
        if jv > 0:
            o[:, 0:3] += torch.randn(N, 3, device=dev) * av
            o[:, 20:34] += torch.randn(N, 14, device=dev) * jv
        a = net.act(o)
        acts.append(a.clone())
        obs, *_ = env.step(a)
        bench.set_commands(zero3, body)
    A = torch.stack(acts)[40:].cpu().numpy()  # [T', N, 14]
    # 每个 env 当一段, 汇总所有段的统计均值(与真机同法)
    st = np.array([stats(A[:, e, :][:, LEG_COLS]) for e in range(N)]).mean(0)
    idx20 = np.round(np.arange(0, A.shape[0] / 50, 0.05) * 50).astype(int)
    idx20 = idx20[idx20 < A.shape[0]]
    st20 = np.array([stats(A[idx20][:, e, :][:, LEG_COLS]) for e in range(N)]).mean(0)
    tilt = bench.state()["tilt"].median().item()
    print("关节速噪 σ=%.1f rad/s (角速噪 %.2f): 50Hz | 20Hz   (末态倾角p50 %.1f°)" % (jv, av, tilt))
    for k, name in enumerate(NAMES):
        print("     %-7s std %.3f Δ %.3f ρ1 %+.2f | std %.3f Δ %.3f ρ1 %+.2f"
              % (name, st[k][0], st[k][1], st[k][2], st20[k][0], st20[k][1], st20[k][2]))
