#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""run17s (2026-12-14 09:30): 让 stand 网络自己接得住"松杆交接"—— 交接态重置池 + 动作变化率惩罚从第 0 拍就压住。

为什么 (证据链: 调试记录 2026-12-14 §8.13 / §8.15; decel_fall/handover_openloop_cand.py, verify_handover_reset.py):
  - 真机上摔的松杆都是"躯干前倾 (≥3°) + 迈步中"时交给 stand 槽; 在役 stand 网络对这些真机输入逐帧翻转 (开环 8/8)。
  - 从在役权重 / r17n_500 出发、靠加扰动 (增益 / 延迟 / 噪声) 重训的 k/m/n/q/r 五条线, 250 存点在真机输入上照样翻转 4–8/8;
    仿真环路门也没过 (r17r_250 链摔 66.7%)。→ 改扰动不改"网络对前倾交接输入的反应"。
  - 训练里从没给过这种起点: 站立桶是"直立 + 零速"或后向推。本线把它加进重置分布, 并从一开始就罚动作逐帧翻转。
配方 (相对 r17n_500 热启动, 环境变量都在 microduck_standup_env_cfg.py / mdp.py 里, 不设就不生效):
  ① MICRODUCK_HANDOVER_PROB=0.25  每次重置 25% 的 env 放进"松杆交接态" (set_handover_state):
       70% 用真机池 E:\\duck_work\\handover_states.json (104 次真机松杆那一拍的 关节角 + 重力 + walk 上一拍动作 + 差商估的关节速度 /
       倾角变化率 + 触地高度; 摔的 8 次重复 3 遍 = 120 条), 30% 参数化 (HOME+噪声, 前倾 U(0,10°) 或后仰 ≤2°, 侧倾 ±4°);
       根线速度 U(0.05, 0.6) m/s; 上一拍动作 = walk 最后一拍 (经 action_manager.reset 的包装写回)。
       (第一次启动 09:18 的日志里参数化俯仰角速度上限是 15 °/s —— cfg 里沿用了旧环境变量的默认值; 已改成 30 并在下面显式给出。)
  ② MICRODUCK_ACTION_RATE_FIXED=-0.6  action_rate_l2 权重从第 0 拍起固定 -0.6 (原课程 -0.1 → -1.0 @1500 迭代)。
  ③ MICRODUCK_JV_NOISE=1.0,8.0,0.005,0.25  关节速度观测有色噪声 (= run17n/r 的范围, 保持噪声鲁棒性不掉回去)。
  不加增益 / 延迟随机化 (MICRODUCK_KP_RANGE / MICRODUCK_ACT_DELAY 不设, 并从环境里剔除)。
验收 (奖励曲线只做健康监测; 判定以行为为准):
  - 真机输入门: handover_openloop_cand.py 在 8 次真机摔的交接输入上翻转 ≤ 1/8 (在役件 8/8);
  - 交接电池: verify_handover_reset.py VERIFY_HO_ONNX=<候选> 从交接态出发 1.5 s 的摔率 / 翻转率
    (在役件基线 256 env: 训练噪声 摔 13.3% 翻转 61%; 有色 σ4·τ0.15 摔 8.2% 翻转 55%; 无额外噪声 摔 2.0% 翻转 48%);
  - 仿真环路门 / 回放 / 起身 (队列4, stand_slot_verdict.py) 照旧。
启动后守则 §5 自检 (grep train_run17s.log): "[mdp] run17s: set_handover_state active" / "action_rate_l2 weight fixed at -0.6" /
  "[mdp] run17n: actor joint_vel obs noise" 三行; load-run 是 run17n 的目录 + WARM START; 没有 run17k/run17m 行; params/env.yaml。
"""
import os
import subprocess
import sys
from pathlib import Path

RL = Path(r"E:\duck_work\microduck_rl")
LOG = Path(r"E:\duck_work\train_run17s.log")
ITERS = os.environ.get("RUN17S_ITERS", "1500")
V = dict(
    MICRODUCK_JV_NOISE=os.environ.get("RUN17S_JV_NOISE", "1.0,8.0,0.005,0.25"),
    MICRODUCK_HANDOVER_PROB=os.environ.get("RUN17S_HANDOVER_PROB", "0.25"),
    MICRODUCK_HANDOVER_STATES=os.environ.get("RUN17S_HANDOVER_STATES", r"E:\duck_work\handover_states.json"),
    MICRODUCK_HANDOVER_RATE=os.environ.get("RUN17S_HANDOVER_RATE", "30"),       # 参数化样本的俯仰角速度上限 °/s (第一次启动时是默认的 15, 已改)
    MICRODUCK_ACTION_RATE_FIXED=os.environ.get("RUN17S_ACTION_RATE_FIXED", "-0.6"),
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
env = {k: v for k, v in os.environ.items() if k not in ("MICRODUCK_KP_RANGE", "MICRODUCK_ACT_DELAY")}   # 本线不做增益 / 延迟随机化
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
print("[run17s] r17n@500 热启动 + 交接态重置池 + 动作变化率惩罚固定: " + " ".join(cmd[1:]), flush=True)
print("[run17s] 变量: %s" % V, flush=True)
with open(LOG, "w", encoding="utf-8") as log:
    proc = subprocess.run(cmd, cwd=str(RL), env=env, stdout=log, stderr=subprocess.STDOUT)
print("[run17s] EXIT=%d" % proc.returncode, flush=True)
sys.exit(proc.returncode)
