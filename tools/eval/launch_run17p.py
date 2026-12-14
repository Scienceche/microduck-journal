#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""run17p(备用, 2026-12-14): run17m 的 增益+延迟 随机化 之上, 再加 阻尼维度(反电动势阻尼 kd + 干摩擦预算)。

什么时候用: decel_fall/servo_freq_probe.py(仿真舵机通路 vs 真机 6.1Hz 实测点 |H|≈0.16 滞后≈160°)指向
  "真机等效阻尼比模型低"时。探针里在役策略对 kd ×0.25 很敏感(注入测试里 42% 的 env 倾角>30°), 而原训练
  kd DR 是关的、摩擦 DR 只有 ±10% —— 策略没见过低阻尼舵机。
变量(每 env 每回合独立采, 回合内不变):
  ① 舵机位置环增益 ∈ U(0.8, 3.0) × kp_fw          —— MICRODUCK_KP_RANGE (同 run17k/17m)
  ② 指令延迟 ∈ 整数 U{3..12} 物理步(15-60ms)        —— MICRODUCK_ACT_DELAY (同 run17m)
  ③ 反电动势(电气)阻尼 ∈ U(0.25, 1.0) × 模型值      —— MICRODUCK_KD_RANGE (原训练: 1.0)
  ④ 干摩擦预算 ∈ U(0.25, 1.1) × 模型值              —— MICRODUCK_FRICTION_RANGE (原训练: U(0.9,1.1))
其余与 run16 相同(见 launch_run17m.py)。校验: decel_fall/verify_damping_dr.py on/off。
启动后守则 §5 自检: 四个开关行 + load-run + WARM START; 核对 params/env.yaml 的 kp_range/kd_range/scale_range/lag_range。
"""
import os
import subprocess
import sys
from pathlib import Path

RL = Path(r"E:\duck_work\microduck_rl")
LOG = Path(r"E:\duck_work\train_run17p.log")
ITERS = os.environ.get("RUN17P_ITERS", "3000")
V = dict(
    MICRODUCK_KP_RANGE=os.environ.get("RUN17P_KP_RANGE", "0.8,3.0"),
    MICRODUCK_ACT_DELAY=os.environ.get("RUN17P_ACT_DELAY", "3,12"),
    MICRODUCK_KD_RANGE=os.environ.get("RUN17P_KD_RANGE", "0.25,1.0"),
    MICRODUCK_FRICTION_RANGE=os.environ.get("RUN17P_FRICTION_RANGE", "0.25,1.1"),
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
env.pop("MICRODUCK_JV_NOISE", None)

print("[run17p] 增益+延迟+阻尼 鲁棒化微调: " + " ".join(cmd[1:]), flush=True)
print("[run17p] 变量: %s ; 热启动 run16@750" % V, flush=True)
with open(LOG, "w", encoding="utf-8") as log:
    proc = subprocess.run(cmd, cwd=str(RL), env=env, stdout=log, stderr=subprocess.STDOUT)
print(f"[run17p] EXIT={proc.returncode}", flush=True)
sys.exit(proc.returncode)
