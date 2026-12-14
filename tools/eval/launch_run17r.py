#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""run17r (2026-12-14 07:35): 从"已经不怕噪声"的 r17n_500 出发, 再加 增益 + 延迟 随机化, 噪声随机化保持打开。

为什么另开一条 (证据链: 调试记录 2026-12-14 §8.5 / §8.9):
  - 三维随机化 run17q 的 250 存点在"速度观测噪声 σ2.5 + 标称舵机"下交接链摔 45.8/50.0% (在役件 0%);
    r17k_250 62.5/72.9%、r17m_250 47.9/52.1% —— 从在役权重出发、噪声范围只到 σ4 的几条线, 250 迭代都怕噪声。
  - 只做噪声随机化的 r17n_500 (σ∈U(1,8)·τ∈U(0.03,0.25)) 在同样条件下 链摔 0/0%、接手 0%、静站抖动 0.04-0.06,
    kp×1.3 下 0/2.1% —— 是目前唯一在最接近真机的条件下站得住的候选; 但它没有增益/延迟裕度
    (kp×2.0 链摔 27.1/10.4%、延迟常数 12 步 87.5/79.2%)。
  → 把两者接起来: 热启动 r17n@500 (噪声鲁棒性已经在权重里), 训练中噪声随机化继续开着 (不掉回去),
    同时加入 run17m 的增益 / 延迟随机化, 让裕度长出来。
变量 (每 env 每回合独立采, 回合内不变):
  ① 舵机位置环增益 ∈ U(0.8, 3.0) × kp_fw            —— MICRODUCK_KP_RANGE   (同 run17m/run17q)
  ② 指令延迟 ∈ 整数 U{3..12} 物理步 (15-60ms)        —— MICRODUCK_ACT_DELAY  (同 run17m/run17q)
  ③ actor 关节速度观测噪声 AR(1): σ ∈ U(1.0, 8.0) rad/s, τ ∈ U(0.005, 0.25) s
     (= run17n 的范围, τ 下限 0.03 → 0.005 把白噪声也包进去; critic 不加噪) —— MICRODUCK_JV_NOISE
GPU: 与 run17q 共卡; 本线占的是 run17m (对照, 存点 250/500/750/1000/1250/1500 保留) 腾出的位置。
校验: decel_fall/verify_jv_noise.py on/off
      (VERIFY_JV_SPEC="1.0,8.0,0.005,0.25" VERIFY_JV_WITH_GAIN_DELAY=1)。
启动后守则 §5 自检: 三行开关([mdp] run17k/run17m/run17n) + load-run 路径是 run17n 的目录 + WARM START; 核对 params/env.yaml。
"""
import os
import subprocess
import sys
from pathlib import Path

RL = Path(r"E:\duck_work\microduck_rl")
LOG = Path(r"E:\duck_work\train_run17r.log")
ITERS = os.environ.get("RUN17R_ITERS", "3000")
V = dict(
    MICRODUCK_KP_RANGE=os.environ.get("RUN17R_KP_RANGE", "0.8,3.0"),
    MICRODUCK_ACT_DELAY=os.environ.get("RUN17R_ACT_DELAY", "3,12"),
    MICRODUCK_JV_NOISE=os.environ.get("RUN17R_JV_NOISE", "1.0,8.0,0.005,0.25"),
)
cmd = [
    str(RL / ".venv/Scripts/python.exe"),
    "-m", "mjlab_microduck.train_cli",
    "Mjlab-StandUp-Flat-Backlash-MicroDuck",
    "--env.scene.num-envs", "2048",
    "--agent.resume", "True",
    "--agent.load-run", "2026-12-14_02-18-07_microduck_stand",   # run17n 自己的目录 (02:18 那一训)
    "--agent.load-checkpoint", "model_500.pt",                   # = r17n_500: 噪声维 σ2.5 链摔 0/0%
    "--agent.max-iterations", ITERS,
]
env = {
    **os.environ,
    "PYTHONPATH": r"E:\duck_work\microduck_rl\src;E:\duck_work\bam",
    **V,
    "MICRODUCK_STUCK_STATES": r"E:\duck_work\stuck_states_run16.json",
    "MICRODUCK_STUCK_PROB": "0.30",
    "MICRODUCK_WARM_START": "1",
    "WANDB_MODE": "offline",
    "PYTHONUTF8": "1",
}
print("[run17r] r17n@500 热启动 + 增益/延迟/速度观测噪声 三维随机化: " + " ".join(cmd[1:]), flush=True)
print("[run17r] 变量: %s ; 热启动 run17n@500" % V, flush=True)
with open(LOG, "w", encoding="utf-8") as log:
    proc = subprocess.run(cmd, cwd=str(RL), env=env, stdout=log, stderr=subprocess.STDOUT)
print(f"[run17r] EXIT={proc.returncode}", flush=True)
sys.exit(proc.returncode)
