#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""run17n: stand 策略对"关节速度观测有色噪声"的鲁棒化微调(2026-12-14, 用户"要": 停 run17a、改模型、重训)。

配方完全复刻 run16(卡头微调, 即在役 stand 槽 38342156 的出身) —— 唯一变量:
  actor 关节速度观测噪声: 白噪声 ±0.25 rad/s(std 0.14) → AR(1) 有色噪声
      σ∈U(1,8) rad/s × τ∈U(0.03,0.25)s, 每 env×维度采一次后固定 (tasks/colored_noise.py)。
为什么是这个变量(证据链: 调试记录 2026-12-14 §6.5-6.7):
  - 真机 stand 槽静站时策略目标抖动 std(Δa)=0.28-0.30, 同一 ONNX 仿真干净观测只有 0.03;
  - 有色噪声 σ≈4·τ=150ms 是目前唯一能在仿真里复现真机松杆前栽的输入扰动
    (decel_capture_gate.py: stand 槽接手摔 31-44%; 同方差白噪声仅 6-9%; 无噪声 0-3%);
  - 真机 σ/τ 未实测(鸭子离线) → 区间随机化对冲; 实测后若有出入再收窄配方重训。
其余与 run16 逐项相同: 任务 Mjlab-StandUp-Flat-Backlash-MicroDuck(828g, 全可训 MLP),
  2048 envs, resume 自 run16@750(= 在役 stand 槽), MICRODUCK_STUCK_STATES 卡头池 30%,
  MICRODUCK_WARM_START=1(课程从 0 重走), WANDB offline。每 250 存点。
迭代数 3000(不是 run16 的 1200): 课程重走后推力 500 iter 才开始、1000 iter 才到满量程
  ±0.3 m/s —— "带前向速度+带噪声"的状态要到后半程才被充分练到; 3000 让 ground_state_mix
  走到终档(2500)。~2.9 s/iter(run16 实测) → 约 2.5 小时。

验收(不以奖励为准, 行为评测): decel_capture_gate.py 候选口径(有色噪声接手包线) 逐存点评,
  + 静站抖动同口径对比 + eval_getup/acceptance_pipeline 回归。不上机, 上机由用户决定。

启动后守则 §5 自检: grep 日志找 噪声开关行 + load-run 路径 + WARM START + set_recorded_state + 迭代进度。
"""
import os
import subprocess
import sys
from pathlib import Path

RL = Path(r"E:\duck_work\microduck_rl")
LOG = Path(r"E:\duck_work\train_run17n.log")
ITERS = os.environ.get("RUN17N_ITERS", "3000")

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
    # train.exe 的 uv trampoline 烤死了 C 盘路径(12-12 迁移遗产), 改 python -m;
    # venv 未安装本包与 bam, 用 PYTHONPATH 补齐(与 run17a 同法)。
    "PYTHONPATH": r"E:\duck_work\microduck_rl\src;E:\duck_work\bam",
    "MICRODUCK_JV_NOISE": "1.0,8.0,0.03,0.25",   # ← 唯一变量: σmin,σmax(rad/s),τmin,τmax(s)
    "MICRODUCK_STUCK_STATES": r"E:\duck_work\stuck_states_run16.json",
    "MICRODUCK_STUCK_PROB": "0.30",
    "MICRODUCK_WARM_START": "1",
    "WANDB_MODE": "offline",
    "PYTHONUTF8": "1",
}

print("[run17n] 有色噪声鲁棒化微调: " + " ".join(cmd[1:]), flush=True)
print("[run17n] 唯一变量: actor 关节速度观测噪声 → AR(1) σ∈[1,8] rad/s × τ∈[0.03,0.25] s; 热启动 run16@750", flush=True)
with open(LOG, "w", encoding="utf-8") as log:
    proc = subprocess.run(cmd, cwd=str(RL), env=env, stdout=log,
                          stderr=subprocess.STDOUT)
print(f"[run17n] EXIT={proc.returncode}", flush=True)
sys.exit(proc.returncode)
