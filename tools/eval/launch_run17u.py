#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""run17u (2026-12-14 18:16): 从"站稳不栽"的 run17s_1499 出发, 加上 run17t 的增益 / 延迟 / 噪声随机化, 再加一条新规则:
交接态起步的 env 复位后 2 s 内躯干倾角 > 30° 就终止 ("栽一下 = 摔")。

为什么 (证据链: 调试记录 2026-12-14 §8.20; decel_fall/real_tilt_after.txt, handover_tilt_trace_base.log, handover_lurch_pose_base.log, handover_tilt_trace_screen_*.log):
  - 真机 104 次松杆里, 交接后倾角超过 30° 的 13 次全摔、无一救回; 没摔的 91 次最大倾角 ≤ 28°。
  - 仿真判摔要 45° 持续 0.5 s, "迈一大步、躯干栽过 45°、零点几秒拉回来"算没摔。在役件这么"没摔"的占 10% (≈ 真机摔率),
    带增益 / 延迟随机化训出来的 r17q / run17t 一脉是 22–48% —— 它们的低摔率是靠"栽一下"换的, 上机大概率更容易摔。
  - run17s 一脉不这么干 (4–6%), 但没有增益 / 延迟裕度 (实测范围内 kp×2 / 延迟 6–12 链摔 6–12.5%)。
所以: 从不栽的那一脉出发, 把裕度练进去; 新规则堵住"用栽一下换不摔"这条路 (干跑: decel_fall/verify_handover_lurch.py —— r17t_750 触发 46.9%,
在役 27%, run17s 3.1%; 不误伤; 不设开关变量时终止项不存在)。
配方 = run17t 的 ①②③④⑤ 原样 + ⑥:
  ① 舵机位置环增益 ∈ U(0.8, 3.0) × kp_fw        —— MICRODUCK_KP_RANGE
  ② 指令延迟 ∈ 整数 U{3..12} 物理步               —— MICRODUCK_ACT_DELAY
  ③ actor 关节速度观测噪声 AR(1): σ ∈ U(0.25, 4.0) rad/s, τ ∈ U(0.005, 0.15) s —— MICRODUCK_JV_NOISE
  ④ MICRODUCK_HANDOVER_PROB=0.25 (真机池 70% / 参数化 30%)
  ⑤ MICRODUCK_ACTION_RATE_FIXED=-0.6
  ⑥ MICRODUCK_HANDOVER_LURCH_DEG=30, MICRODUCK_HANDOVER_LURCH_WINDOW=2.0 (新; 任务代码补丁 decel_fall/patch_run17u_env.py)
热启动 run17s_1499 (run17s 目录 2026-12-14_09-20-28 的 model_1499.pt)。1500 迭代、每 250 存点。
验收 (只认行为; 离线数字只是"上机资格"):
  主指标 = 交接后"栽一下"的比例 (交接态起步 1.5 s 内最大倾角 >30° / >45°, handover_tilt_trace.py, 无额外噪声 + 有色 σ4 + 白噪声 σ2.5 三种),
    目标 ≤ run17s (4–6%) 且在三种噪声下都不明显变差; 其次 实测范围内环路 4 变体链摔 ≤5% / 接手 ≤10% (run17s 做不到的那一项)、起身标称档 ≥70%。
启动后守则 §5 自检 (grep train_run17u.log): "[mdp] run17k: actuator kp randomization ON (per-env scalar), range=(0.8, 3.0) (kd unchanged)" /
  "[mdp] run17m: actuator command-delay randomization ON (per-env constant), range=(3, 12) steps" /
  "[mdp] run17n: actor joint_vel obs noise" (sigma U(0.25,4.0), tau U(0.005,0.15)) / "[mdp] run17s: set_handover_state active" /
  "[mdp] run17s: action_rate_l2 weight fixed at -0.6" / "[mdp] run17u: handover_lurch termination active" 六行;
  load-run 是 run17s 的目录 + WARM START; 每次迭代的 Episode_Termination/handover_lurch = 训练里"栽一下"的比例 (只做监测)。
"""
import os
import subprocess
import sys
from pathlib import Path

RL = Path(r"E:\duck_work\microduck_rl")
LOG = Path(r"E:\duck_work\train_run17u.log")
ITERS = os.environ.get("RUN17U_ITERS", "1500")
V = dict(
    MICRODUCK_JV_NOISE=os.environ.get("RUN17U_JV_NOISE", "0.25,4.0,0.005,0.15"),
    MICRODUCK_KP_RANGE=os.environ.get("RUN17U_KP_RANGE", "0.8,3.0"),
    MICRODUCK_ACT_DELAY=os.environ.get("RUN17U_ACT_DELAY", "3,12"),
    MICRODUCK_HANDOVER_PROB=os.environ.get("RUN17U_HANDOVER_PROB", "0.25"),
    MICRODUCK_HANDOVER_STATES=os.environ.get("RUN17U_HANDOVER_STATES", r"E:\duck_work\handover_states.json"),
    MICRODUCK_HANDOVER_RATE=os.environ.get("RUN17U_HANDOVER_RATE", "30"),
    MICRODUCK_ACTION_RATE_FIXED=os.environ.get("RUN17U_ACTION_RATE_FIXED", "-0.6"),
    MICRODUCK_HANDOVER_LURCH_DEG=os.environ.get("RUN17U_LURCH_DEG", "30"),
    MICRODUCK_HANDOVER_LURCH_WINDOW=os.environ.get("RUN17U_LURCH_WINDOW", "2.0"),
)
cmd = [
    str(RL / ".venv/Scripts/python.exe"),
    "-m", "mjlab_microduck.train_cli",
    "Mjlab-StandUp-Flat-Backlash-MicroDuck",
    "--env.scene.num-envs", "2048",
    "--agent.resume", "True",
    "--agent.load-run", "2026-12-14_09-20-28_microduck_stand",    # run17s 自己的目录 (09:20 那一训)
    "--agent.load-checkpoint", "model_1499.pt",                    # = run17s_1499: 交接后"栽一下"4–6% (唯一不靠栽的一脉)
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
print("[run17u] run17s_1499 热启动 + 增益/延迟/噪声随机化 + 交接态重置池 + 动作变化率惩罚固定 + 栽一下即终止: " + " ".join(cmd[1:]), flush=True)
print("[run17u] 变量: %s" % V, flush=True)
import time  # noqa: E402

LOGS = RL / "logs/rsl_rl/microduck_stand"
before = {p.name for p in LOGS.iterdir()}
with open(LOG, "w", encoding="utf-8") as log:
    proc = subprocess.Popen(cmd, cwd=str(RL), env=env, stdout=log, stderr=subprocess.STDOUT)
    name, t0 = None, time.time()
    while time.time() - t0 < 600 and proc.poll() is None:       # 训练一建目录就记下来 (队列 / 评测按 run17u_dir.txt 找存点)
        new = sorted(n for n in set(p.name for p in LOGS.iterdir()) - before if (LOGS / n / "params").is_dir())
        if new:
            name = new[-1]
            break
        time.sleep(5)
    Path(r"E:\duck_work\run17u_dir.txt").write_text(name or "", encoding="utf-8")
    print("[run17u] run 目录: %s" % name, flush=True)
    rc = proc.wait()
print("[run17u] EXIT=%d" % rc, flush=True)
sys.exit(rc)
