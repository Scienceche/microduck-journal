#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""run17v (2026-12-14 18:18): 与 run17u 同一个起点、同一条新规则, 只把增益 / 延迟随机化收窄到"真机实测范围 + 一点余量"。
在 run17u 之后跑 (同一张卡, 串行)。

与 run17u 的差别 (只这一处):
  舵机增益 ∈ U(0.8, 2.0) × kp_fw (run17u: 0.8–3.0)        —— 实测真机等效增益 ≲ 1.6×
  指令延迟 ∈ 整数 U{3..8} 物理步 (run17u: 3..12)           —— 实测真机等效延迟 ≲ 6 步
为什么: 全量筛选 (decel_fall/lurch_table.txt) 里, "交接后栽一下"的比例与"训练时有没有增益 / 延迟随机化"强相关 ——
  没有的 r17n_500 / run17s / 在役件是 10% / 3.5–9% / 10%, 有的 r17k / r17m / r17q / r17r / run17t 全是 24–52% (无额外噪声)。
  推测: 延迟 / 增益变化大时"站稳"做不到那么准, 策略就转去学"迈一大步接住"。随机化范围超出真机实际会出现的范围, 是在拿主要行为换用不上的裕度。
  所以 v 用收窄的范围再训一遍, 与 u 对比: 哪个"栽一下"更少、实测范围内环路 4 变体更稳。
其余 (= run17u): 热启动 run17s_1499; 关节速度观测噪声 AR(1) σ ∈ U(0.25, 4.0) rad/s, τ ∈ U(0.005, 0.15) s;
  MICRODUCK_HANDOVER_PROB=0.25; MICRODUCK_ACTION_RATE_FIXED=-0.6; MICRODUCK_HANDOVER_LURCH_DEG=30 / WINDOW=2.0 (栽一下 = 摔); 1500 迭代。
启动后守则 §5 自检 (grep train_run17v.log): "[mdp] run17k: actuator kp randomization ON (per-env scalar), range=(0.8, 2.0) (kd unchanged)" /
  "[mdp] run17m: actuator command-delay randomization ON (per-env constant), range=(3, 8) steps" /
  "[mdp] run17n: actor joint_vel obs noise" / "[mdp] run17s: set_handover_state active" / "[mdp] run17s: action_rate_l2 weight fixed at -0.6" /
  "[mdp] run17u: handover_lurch termination active"; load-run 是 run17s 的目录 + WARM START。
"""
import os
import subprocess
import sys
import time
from pathlib import Path

RL = Path(r"E:\duck_work\microduck_rl")
LOG = Path(r"E:\duck_work\train_run17v.log")
ITERS = os.environ.get("RUN17V_ITERS", "1500")
V = dict(
    MICRODUCK_JV_NOISE=os.environ.get("RUN17V_JV_NOISE", "0.25,4.0,0.005,0.15"),
    MICRODUCK_KP_RANGE=os.environ.get("RUN17V_KP_RANGE", "0.8,2.0"),
    MICRODUCK_ACT_DELAY=os.environ.get("RUN17V_ACT_DELAY", "3,8"),
    MICRODUCK_HANDOVER_PROB=os.environ.get("RUN17V_HANDOVER_PROB", "0.25"),
    MICRODUCK_HANDOVER_STATES=os.environ.get("RUN17V_HANDOVER_STATES", r"E:\duck_work\handover_states.json"),
    MICRODUCK_HANDOVER_RATE=os.environ.get("RUN17V_HANDOVER_RATE", "30"),
    MICRODUCK_ACTION_RATE_FIXED=os.environ.get("RUN17V_ACTION_RATE_FIXED", "-0.6"),
    MICRODUCK_HANDOVER_LURCH_DEG=os.environ.get("RUN17V_LURCH_DEG", "30"),
    MICRODUCK_HANDOVER_LURCH_WINDOW=os.environ.get("RUN17V_LURCH_WINDOW", "2.0"),
)
cmd = [
    str(RL / ".venv/Scripts/python.exe"),
    "-m", "mjlab_microduck.train_cli",
    "Mjlab-StandUp-Flat-Backlash-MicroDuck",
    "--env.scene.num-envs", "2048",
    "--agent.resume", "True",
    "--agent.load-run", "2026-12-14_09-20-28_microduck_stand",    # run17s 自己的目录 (09:20 那一训)
    "--agent.load-checkpoint", "model_1499.pt",                    # = run17s_1499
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
print("[run17v] run17s_1499 热启动 + 收窄的增益/延迟随机化 + 噪声随机化 + 交接态重置池 + 动作变化率惩罚固定 + 栽一下即终止: " + " ".join(cmd[1:]), flush=True)
print("[run17v] 变量: %s" % V, flush=True)
LOGS = RL / "logs/rsl_rl/microduck_stand"
before = {p.name for p in LOGS.iterdir()}
with open(LOG, "w", encoding="utf-8") as log:
    proc = subprocess.Popen(cmd, cwd=str(RL), env=env, stdout=log, stderr=subprocess.STDOUT)
    name, t0 = None, time.time()
    while time.time() - t0 < 600 and proc.poll() is None:       # 训练一建目录就记下来 (队列 / 评测按 run17v_dir.txt 找存点)
        new = sorted(n for n in set(p.name for p in LOGS.iterdir()) - before if (LOGS / n / "params").is_dir())
        if new:
            name = new[-1]
            break
        time.sleep(5)
    Path(r"E:\duck_work\run17v_dir.txt").write_text(name or "", encoding="utf-8")
    print("[run17v] run 目录: %s" % name, flush=True)
    rc = proc.wait()
print("[run17v] EXIT=%d" % rc, flush=True)
sys.exit(rc)
