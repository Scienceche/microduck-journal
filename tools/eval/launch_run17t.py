#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""run17t (2026-12-14 11:05): run17q_750 热启动 + run17s 的交接态重置池 —— 把"耐舵机增益 / 延迟"和"接得住松杆交接"叠到一个 stand 网络里。

为什么 (证据链: 调试记录 2026-12-14 §8.17; decel_fall/show_loop_table.txt, handover_step.json, q4.log):
  - 环路探针的延迟泄漏修掉之后, r17q_750 在每一个环路变体上都比在役件稳 (kp×3.2 链摔 8.3% 对 43.8%; 延迟 12 步 43.8% 对 62.5%,
    接手 14.6% 对 91.7%), 实测范围内的三个变体 (标称 / kp×2 / 执行器延迟 6–12) 目前只有它全过; 交接电池 摔 0.4–0.8%。
    但它没练过交接: 预测的切换跳变 0.31 (在役件 0.38, r17s 0.26), 交接电池翻转 57–65% (与在役件同量级)。
  - run17s (交接态重置池) 的预测跳变最小、电池翻转最低 (22–32%), 但没有增益 / 延迟随机化 (kp×3.2 45.8%, 延迟 12 步 56.2%)。
配方 = run17q 的三维随机化 (保持, 每 env 每回合独立采) + run17s 的两条:
  ① 舵机位置环增益 ∈ U(0.8, 3.0) × kp_fw        —— MICRODUCK_KP_RANGE      (同 run17q)
  ② 指令延迟 ∈ 整数 U{3..12} 物理步 (15–60 ms)   —— MICRODUCK_ACT_DELAY    (同 run17q)
  ③ actor 关节速度观测噪声 AR(1): σ ∈ U(0.25, 4.0) rad/s, τ ∈ U(0.005, 0.15) s —— MICRODUCK_JV_NOISE (同 run17q)
  ④ MICRODUCK_HANDOVER_PROB=0.25  每次重置 25% 的 env 从"松杆交接态"出发 (set_handover_state; 真机池 70% / 参数化 30%)
  ⑤ MICRODUCK_ACTION_RATE_FIXED=-0.6  action_rate_l2 从第 0 拍起固定 -0.6
  热启动 r17q_750 (run17q 目录 2026-12-14_06-08-19 的 model_750.pt)。1500 迭代、每 250 存点。
验收 (只认行为; 奖励只做健康监测; 全部是"上机资格", 真机行为评测才是裁判 —— §8.17 (5)):
  起身两档 ≥ 70%; 实测范围内的 4 个环路变体 (标称 / kp×2 / 执行器延迟 6–12 / 白噪声 σ2.5) 链摔 ≤ 5% / 接手 ≤ 10%;
  交接电池、预测跳变 (handover_step.py) 不低于 r17q_750。队列 4 自动评 (r17t 存点插队)。
启动后守则 §5 自检 (grep train_run17t.log): "[mdp] run17k: kp range=(0.8, 3.0)" / "[mdp] run17m: delay range=(3, 12) steps" /
  "[mdp] run17n: actor joint_vel obs noise" (sigma U(0.25,4.0), tau U(0.005,0.15)) / "[mdp] run17s: set_handover_state active" /
  "[mdp] run17s: action_rate_l2 weight fixed at -0.6" 五行; load-run 是 run17q 的目录 + WARM START; params/env.yaml 逐项核对。
"""
import os
import subprocess
import sys
from pathlib import Path

RL = Path(r"E:\duck_work\microduck_rl")
LOG = Path(r"E:\duck_work\train_run17t.log")
ITERS = os.environ.get("RUN17T_ITERS", "1500")
V = dict(
    MICRODUCK_JV_NOISE=os.environ.get("RUN17T_JV_NOISE", "0.25,4.0,0.005,0.15"),
    MICRODUCK_KP_RANGE=os.environ.get("RUN17T_KP_RANGE", "0.8,3.0"),
    MICRODUCK_ACT_DELAY=os.environ.get("RUN17T_ACT_DELAY", "3,12"),
    MICRODUCK_HANDOVER_PROB=os.environ.get("RUN17T_HANDOVER_PROB", "0.25"),
    MICRODUCK_HANDOVER_STATES=os.environ.get("RUN17T_HANDOVER_STATES", r"E:\duck_work\handover_states.json"),
    MICRODUCK_HANDOVER_RATE=os.environ.get("RUN17T_HANDOVER_RATE", "30"),
    MICRODUCK_ACTION_RATE_FIXED=os.environ.get("RUN17T_ACTION_RATE_FIXED", "-0.6"),
)
cmd = [
    str(RL / ".venv/Scripts/python.exe"),
    "-m", "mjlab_microduck.train_cli",
    "Mjlab-StandUp-Flat-Backlash-MicroDuck",
    "--env.scene.num-envs", "2048",
    "--agent.resume", "True",
    "--agent.load-run", "2026-12-14_06-08-19_microduck_stand",    # run17q 自己的目录 (06:08 那一训)
    "--agent.load-checkpoint", "model_750.pt",                    # = r17q_750: 实测范围内环路变体全过
    "--agent.max-iterations", ITERS,
]
env = dict(os.environ)
env.update({
    "PYTHONPATH": r"E:\duck_work\microduck_rl\src;E:\duck_work\bam",
    **V,
    "MICRODUCK_STUCK_STATES": r"E:\duck_work\stuck_states_run16.json",
    "MICRODUCK_STUCK_PROB": "0.30",
    "MICRODUCK_WARM_START": "1",
    "WANDB_MODE": "offline",
    "PYTHONUTF8": "1",
})
assert Path(V["MICRODUCK_HANDOVER_STATES"]).is_file(), V["MICRODUCK_HANDOVER_STATES"]
assert Path(RL / ".venv/Scripts/python.exe").is_file()
print("[run17t] r17q_750 热启动 + 增益/延迟/噪声随机化 + 交接态重置池 + 动作变化率惩罚固定: " + " ".join(cmd[1:]), flush=True)
print("[run17t] 变量: %s" % V, flush=True)
with open(LOG, "w", encoding="utf-8") as log:
    proc = subprocess.run(cmd, cwd=str(RL), env=env, stdout=log, stderr=subprocess.STDOUT)
print("[run17t] EXIT=%d" % proc.returncode, flush=True)
sys.exit(proc.returncode)
