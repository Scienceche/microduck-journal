#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""run17q(备用, 2026-12-14): run17m 的 增益 + 延迟 随机化 之上, 再加 关节速度观测噪声 随机化。

什么时候用: 队列3 的噪声维结果(Q3)显示 run17k/run17m 的候选在"速度观测噪声 σ2.5"下链摔 >5% 或静站抖动明显大于在役件。
依据(12-14 调试记录 §8.2/§8.3): 真机静站抖动的幅度对速度观测噪声敏感, σ≈2.5 rad/s 才对上真机 std;
  训练噪声只有 ±0.25 rad/s(均匀); 在役策略对速度噪声的等效增益 0.027–0.049 rad/(rad/s), 14 路叠加后不可忽略。
  run17n(只做噪声、σ∈U(1,8)·τ∈U(0.03,0.25), 没有增益/延迟随机化)在 kp×2 下比在役件还差 → 噪声维必须和增益/延迟维一起做, 且范围收敛。
变量(每 env 每回合独立采, 回合内不变):
  ① 舵机位置环增益 ∈ U(0.8, 3.0) × kp_fw            —— MICRODUCK_KP_RANGE (同 run17m)
  ② 指令延迟 ∈ 整数 U{3..12} 物理步(15-60ms)          —— MICRODUCK_ACT_DELAY (同 run17m)
  ③ actor 关节速度观测噪声 AR(1): σ ∈ U(0.25, 4.0) rad/s, τ ∈ U(0.005, 0.15) s, 每 env×维采一次
     (范围要把验收的两个噪声条件包进去: 白噪声 σ2.5、有色 σ4·τ150ms; 12-14 05:55 由 3.0/0.1 放宽)
                                                      —— MICRODUCK_JV_NOISE (τ=5ms 即白噪声; critic 不加噪)
其余与 run16/run17m 相同。校验: decel_fall/verify_jv_noise.py on/off。
启动后守则 §5 自检: 三行开关([mdp] run17k/run17m/run17n) + load-run + WARM START; 核对 params/env.yaml。
"""
import os
import subprocess
import sys
from pathlib import Path

RL = Path(r"E:\duck_work\microduck_rl")
LOG = Path(r"E:\duck_work\train_run17q.log")
ITERS = os.environ.get("RUN17Q_ITERS", "3000")
V = dict(
    MICRODUCK_KP_RANGE=os.environ.get("RUN17Q_KP_RANGE", "0.8,3.0"),
    MICRODUCK_ACT_DELAY=os.environ.get("RUN17Q_ACT_DELAY", "3,12"),
    MICRODUCK_JV_NOISE=os.environ.get("RUN17Q_JV_NOISE", "0.25,4.0,0.005,0.15"),
)
cmd = [
    str(RL / ".venv/Scripts/python.exe"),
    "-m", "mjlab_microduck.train_cli",
    "Mjlab-StandUp-Flat-Backlash-MicroDuck",
    "--env.scene.num-envs", "2048",
    "--agent.resume", "True",
    "--agent.load-run", "2026-12-01_00-18-11_microduck_stand",   # run16 自己的目录
    "--agent.load-checkpoint", "model_750.pt",                   # = 在役 stand 槽 38342156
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
print("[run17q] 增益+延迟+速度观测噪声 鲁棒化微调: " + " ".join(cmd[1:]), flush=True)
print("[run17q] 变量: %s ; 热启动 run16@750" % V, flush=True)
with open(LOG, "w", encoding="utf-8") as log:
    proc = subprocess.run(cmd, cwd=str(RL), env=env, stdout=log, stderr=subprocess.STDOUT)
print(f"[run17q] EXIT={proc.returncode}", flush=True)
sys.exit(proc.returncode)
