#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""run17a: 骤停惯性摔微调(2026-12-13 深夜, 用户拍板"现在开训")。

打法完全复刻 run16(卡头微调)——唯一变量: 初始状态分布混入 30% 真摔池
(MICRODUCK_STUCK_STATES=decel_states.json, 48 态, 17 起真机骤停摔)。
奖励/课程/物理全部与部署 walk 线(P2.9.x)相同。热启动自 p293_mass828/model_0.pt
(= 在役 f8015443 的可加载 checkpoint, 双专家复合体), 短程 1200 iter, 每 250 存点。

⚠️ 已知风险(记录在案, 若停滞这就是下一个单一变量):
  velstand 训练里 walk 锚教师管 tilt<25° 帧, 而池子 tilt 8-30° 大半在锚点辖区,
  锚点(run8 线)教的就是"松杆会摔"的行为。若 decel_gate 验收无改善,
  run17a' 的变量 = 锚带(把 pool 帧让给 PPO 区)。

vin 扩段(6.2)不在本 run——需鸭子侧 BAM 低压标定, 归 run17b。

启动后守则 §5 自检: grep 日志找 load-run 路径 + set_recorded_state active + 迭代进度。
"""
import os
import subprocess
import sys
from pathlib import Path

RL = Path(r"E:\duck_work\microduck_rl")
LOG = Path(r"E:\duck_work\train_run17a.log")

cmd = [
    str(RL / ".venv/Scripts/python.exe"),
    "-m", "mjlab_microduck.train_cli",
    "Mjlab-VelStand-Rough-Backlash-MicroDuck",
    "--env.scene.num-envs", "2048",
    "--agent.resume", "True",
    "--agent.load-run", "p293_recrit",  # p293 手术体 critic 空壳会炸; 修复体= p293 actor + nov12 critic
    "--agent.load-checkpoint", "model_0.pt",
    "--agent.max-iterations", "1200",
]
env = {
    **os.environ,
    # train.exe 的 uv trampoline 烤死了 C 盘路径(12-12 迁移遗产), 改 python -m;
    # venv 未安装本包与 bam, 用 PYTHONPATH 补齐(与 decel_gate.py 同法)。
    "PYTHONPATH": r"E:\duck_work\microduck_rl\src;E:\duck_work\bam",
    "MICRODUCK_STUCK_STATES": r"E:\duck_work\decel_fall\decel_states.json",
    "MICRODUCK_STUCK_PROB": "0.30",
    "MICRODUCK_WARM_START": "1",
    "WANDB_MODE": "offline",
}

print("[run17a] 骤停池微调: " + " ".join(cmd[1:]), flush=True)
print("[run17a] 唯一变量: 30%% 初始状态 = 真摔池(48 态); 热启动 p293(在役 walk 线)", flush=True)
with open(LOG, "w", encoding="utf-8") as log:
    proc = subprocess.run(cmd, cwd=str(RL), env=env, stdout=log,
                          stderr=subprocess.STDOUT)
print(f"[run17a] EXIT={proc.returncode}", flush=True)
sys.exit(proc.returncode)
