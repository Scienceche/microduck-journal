#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""run17m: stand 策略对"舵机位置环增益 × 执行器指令延迟"的鲁棒化微调(2026-12-14, 用户"要": 停 run17a、改模型、重训)。

配方 = run16(卡头微调, 在役 stand 槽 38342156 的出身) + 两个随机化变量(每 env 每回合独立采, 回合内不变):
  ① 仿真舵机位置环增益 ∈ U(0.8, 3.0) × kp_fw       —— MICRODUCK_KP_RANGE (同 run17k)
  ② 仿真执行器指令延迟 ∈ 整数 U{3..12} 物理步(15-60ms) —— MICRODUCK_ACT_DELAY (每 env 常数; 原训练是
     "所有 env 每物理步在 [3,6] 重采"的抖动型)
为什么是这两个(证据链: decel_fall/loop_probe.py + 调试记录 2026-12-14 第七节), 同一个在役 stand 策略:
  - 舵机增益 ×1.0/×1.6: 静站目标抖动 0.03、交接链摔 0%;  ×2.0: 抖动 0.10-0.17 ≈ 真机静站(0.15-0.21)、链摔 10-12.5%;
    ×3.2: 抖动 0.67-0.94 ≈ 真机减速摔(中位 0.85)、链摔 36-44% —— 阈值型失稳。
  - 指令延迟 0-1 步: 无变化;  6-12 步(30-60ms): 抖动 0.08-0.11、链摔 8-21%、接手摔 21-40% —— 第二条通路。
  - 速度观测延迟/尺度、位置观测延迟、电压: 无此效果。
  真机等效增益、指令延迟、策略环路频率(loop.hz)都没实测(鸭子离线) → 两维同时做区间随机化对冲。
实现与校验: tasks/actuator_gain_dr.py, tasks/microduck_standup_env_cfg.py(两个开关), tasks/backlash.py(齿隙机器人 cfg
  套用延迟设置); decel_fall/verify_kp_dr.py、verify_delay_dr.py(on/off 全过; on 模式环境与本启动器相同)。
其余与 run16 相同: 任务 Mjlab-StandUp-Flat-Backlash-MicroDuck, 2048 envs, resume 自 run16@750, 卡头池 30%,
  MICRODUCK_WARM_START=1(课程从 0 重走) → 迭代数 3000。关节速度观测噪声保持 run16 原样(不带 run17n 的变量)。
每 250 存点。与 run17k(只随机化增益)并跑作对照。

验收(行为评测, 不以奖励为准):
  ① decel_fall/loop_probe.py --onnx <存点> "base,kp ×2.0,kp ×3.2,常数 12,×2.0 + 延迟常数,×3.2 + 延迟常数":
       各变体静站抖动 ≤ 真机静站水平, 交接链摔 ≈0;
  ② decel_capture_gate.py(接手包线) + real_state_replay.py --kp 2 --lag 12 (11 次真摔状态回放) 不劣于在役件;
  ③ eval_getup.py 起身回归: 增益×1 与 ×2 下各批次成功率不劣化。
不上机, 上机由用户决定。

启动后守则 §5 自检: grep 日志找两个随机化开关行 + load-run 路径 + WARM START + set_recorded_state + 迭代进度;
  并核对该 run 目录 params/env.yaml 里 randomize_motor_gains.kp_range / randomize_actuator_delay.lag_range / 执行器 delay 字段。
"""
import os
import subprocess
import sys
from pathlib import Path

RL = Path(r"E:\duck_work\microduck_rl")
LOG = Path(r"E:\duck_work\train_run17m.log")
ITERS = os.environ.get("RUN17M_ITERS", "3000")
KP_RANGE = os.environ.get("RUN17M_KP_RANGE", "0.8,3.0")       # 相对 kp_fw 的倍率
ACT_DELAY = os.environ.get("RUN17M_ACT_DELAY", "3,12")        # 物理步(5ms/步)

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
    # venv 未安装本包与 bam, 用 PYTHONPATH 补齐(与 run17a/17k/17n 同法)。
    "PYTHONPATH": r"E:\duck_work\microduck_rl\src;E:\duck_work\bam",
    "MICRODUCK_KP_RANGE": KP_RANGE,             # ← 变量 ①: kmin,kmax (× kp_fw)
    "MICRODUCK_ACT_DELAY": ACT_DELAY,           # ← 变量 ②: lo,hi 物理步, 每 env 常数
    "MICRODUCK_STUCK_STATES": r"E:\duck_work\stuck_states_run16.json",
    "MICRODUCK_STUCK_PROB": "0.30",
    "MICRODUCK_WARM_START": "1",
    "WANDB_MODE": "offline",
    "PYTHONUTF8": "1",
}
env.pop("MICRODUCK_JV_NOISE", None)             # 不带 run17n 的观测噪声变量

print("[run17m] 增益×延迟鲁棒化微调: " + " ".join(cmd[1:]), flush=True)
print("[run17m] 变量: 舵机 kp 每 env ∈ U%s × kp_fw; 指令延迟每 env ∈ U{%s} 步; 热启动 run16@750" % (
    tuple(KP_RANGE.split(",")), ACT_DELAY), flush=True)
with open(LOG, "w", encoding="utf-8") as log:
    proc = subprocess.run(cmd, cwd=str(RL), env=env, stdout=log,
                          stderr=subprocess.STDOUT)
print(f"[run17m] EXIT={proc.returncode}", flush=True)
sys.exit(proc.returncode)
