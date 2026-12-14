#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""run17k: stand 策略对"舵机位置环增益"的鲁棒化微调(2026-12-14, 用户"要": 停 run17a、改模型、重训)。

配方 = run16(卡头微调, 在役 stand 槽 38342156 的出身) + 唯一变量:
  仿真舵机位置环增益每 env 每回合在 [0.8, 3.0] × kp_fw 上均匀采(原训练 kp DR 是关的)。
      开关: MICRODUCK_KP_RANGE="kmin,kmax" → tasks/microduck_standup_env_cfg.py 顶部,
      采样函数: tasks/actuator_gain_dr.py::randomize_kp_scalar_per_env(每 env 一个标量; kd 不动)。
为什么是这个变量(证据链: decel_fall/loop_probe.py + 调试记录 2026-12-14 第七节):
  - 真机高速松杆摔倒不是"初始状态/电压/外源噪声"造成的: 11 次真减速摔的交接状态在仿真里回放不摔;
  - 摔前 stand 槽的输出在交接第一帧起就 ±0.4-1rad 正负交替翻转(采样间隔实测 60ms), 即闭环自激;
  - 同一个在役 ONNX, 只把仿真舵机增益调高: ×1.0/×1.6 静站目标抖动 0.03、交接链摔 0%;
    ×2.0 → 抖动 0.10-0.17 ≈ 真机静站(0.15-0.21), 链摔 10-12.5%; ×3.2 → 抖动 0.67-0.94 ≈ 真机
       减速摔(中位 0.85), 链摔 36-44% —— 阈值型失稳。
  - 策略是高增益位置反馈(踝 ∂a/∂q≈-3.2), 训练 BAM(kp_fw=5.0, 社区辨识、本机未标定)里稳定裕度够,
    真机等效增益未实测(鸭子离线), 按静站抖动推断 ≈2-2.5× 模型 → 区间随机化对冲到 3×。
其余与 run16 逐项相同: 任务 Mjlab-StandUp-Flat-Backlash-MicroDuck, 2048 envs, resume 自 run16@750,
  卡头池 30%, MICRODUCK_WARM_START=1(课程从 0 重走: 推力 500 iter 起、1000 到满量程,
  ground_state_mix 2500 到终档) → 迭代数 3000。关掉 run17n 的观测噪声变量(单变量实验)。
    关节速度观测噪声保持 run16 原样(白 ±0.25), 即不设 MICRODUCK_JV_NOISE。
每 250 存点。~3 s/iter(单训练) → 约 2.5 小时; 与别的任务共卡时更慢。

验收(行为评测, 不以奖励为准):
  ① decel_fall/loop_probe.py --onnx <存点> "base,kp ×2.0,kp ×3.2":
       静站抖动 ≤ 真机静站水平, 且 kp×1/×2/×3.2 下交接链摔 ≈0(在役件: 0 / 10-12.5% / 36-44%);
  ② decel_capture_gate.py(接手包线) + real_state_replay.py(11 次真摔状态回放)不劣于在役件;
  ③ eval_getup.py / acceptance_pipeline.py 起身回归不劣化(verdict.json 为准)。
不上机, 上机由用户决定。

启动后守则 §5 自检: grep 日志找 kp 随机化开关行 + load-run 路径 + WARM START + set_recorded_state + 迭代进度;
  并核对该 run 目录 params/env.yaml 里 randomize_motor_gains 的 kp_range。
"""
import os
import subprocess
import sys
from pathlib import Path

RL = Path(r"E:\duck_work\microduck_rl")
LOG = Path(r"E:\duck_work\train_run17k.log")
ITERS = os.environ.get("RUN17K_ITERS", "3000")
KP_RANGE = os.environ.get("RUN17K_KP_RANGE", "0.8,3.0")     # 相对 kp_fw 的倍率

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
    # venv 未安装本包与 bam, 用 PYTHONPATH 补齐(与 run17a/17n 同法)。
    "PYTHONPATH": r"E:\duck_work\microduck_rl\src;E:\duck_work\bam",
    "MICRODUCK_KP_RANGE": KP_RANGE,             # ← 唯一变量: kmin,kmax (× kp_fw)
    "MICRODUCK_STUCK_STATES": r"E:\duck_work\stuck_states_run16.json",
    "MICRODUCK_STUCK_PROB": "0.30",
    "MICRODUCK_WARM_START": "1",
    "WANDB_MODE": "offline",
    "PYTHONUTF8": "1",
}
env.pop("MICRODUCK_JV_NOISE", None)             # 单变量: run17n 的观测噪声不带进来

print("[run17k] 舵机增益鲁棒化微调: " + " ".join(cmd[1:]), flush=True)
print("[run17k] 唯一变量: 仿真舵机 kp 每 env ∈ U%s × kp_fw; 热启动 run16@750" % (tuple(KP_RANGE.split(",")),), flush=True)
with open(LOG, "w", encoding="utf-8") as log:
    proc = subprocess.run(cmd, cwd=str(RL), env=env, stdout=log,
                          stderr=subprocess.STDOUT)
print(f"[run17k] EXIT={proc.returncode}", flush=True)
sys.exit(proc.returncode)
