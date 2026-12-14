#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""验证(2026-12-14 run17p 备用): 起身线训练任务里的"阻尼维度"随机化(反电动势阻尼 kd + 干摩擦预算)真的按设计生效。

口径: 与 mjlab/scripts/train.py 同一条路径 —— load_env_cfg(任务名, play=False) + ManagerBasedRlEnv。
on 模式的环境变量 = launch_run17p.py 的全套(增益 + 延迟 + kd + 摩擦), 顺带复核前两项仍在。
检查项(on):
  ① reset 事件: randomize_motor_gains(kp_range/kd_range 正确)、randomize_joint_friction(scale_range 正确)、randomize_actuator_delay
  ② env.reset() 后 kd_scale ∈ [kd_lo, kd_hi] 且近似均匀(min/max/均值); friction_scale ∈ [f_lo, f_hi] 近似均匀
  ③ 重置一半 env: 这两项都重采(非累积), 未重置的不变
  ④ kp_scale / 延迟 仍在各自范围
off 模式: kd_range=(1,1) → kd_scale 全 1; friction_scale ∈ [0.9,1.1](原 ±10% DR)
用法: python verify_damping_dr.py on|off
"""
import os
import sys
from pathlib import Path

RL = Path(r"E:\duck_work\microduck_rl")
sys.path.insert(0, r"E:\duck_work\bam")
sys.path.insert(0, str(RL / "src"))

import torch  # noqa: E402

MODE = sys.argv[1] if len(sys.argv) > 1 else "on"
assert MODE in ("on", "off")
TASK = "Mjlab-StandUp-Flat-Backlash-MicroDuck"
KP = (0.8, 3.0)
KD = (0.25, 1.0)
FR = (0.25, 1.1)
LG = (3, 12)
if MODE == "on":
    os.environ["MICRODUCK_KP_RANGE"] = "%g,%g" % KP
    os.environ["MICRODUCK_KD_RANGE"] = "%g,%g" % KD
    os.environ["MICRODUCK_FRICTION_RANGE"] = "%g,%g" % FR
    os.environ["MICRODUCK_ACT_DELAY"] = "%d,%d" % LG
    os.environ["MICRODUCK_STUCK_STATES"] = r"E:\duck_work\stuck_states_run16.json"
    os.environ["MICRODUCK_STUCK_PROB"] = "0.30"
else:
    for k in ("MICRODUCK_KP_RANGE", "MICRODUCK_KD_RANGE", "MICRODUCK_FRICTION_RANGE", "MICRODUCK_ACT_DELAY"):
        os.environ.pop(k, None)

import mjlab_microduck.tasks  # noqa: E402,F401
from mjlab.envs import ManagerBasedRlEnv  # noqa: E402
from mjlab.tasks.registry import load_env_cfg  # noqa: E402
from mjlab_microduck.tasks import microduck_standup_env_cfg as sc  # noqa: E402

print("=" * 78)
print("verify_damping_dr mode=%s 任务=%s (训练器同路径)" % (MODE, TASK))
print("模块常量: ENABLE_KD=%s KD_RANGE=%s FRICTION_RANGE=%s KP=%s ACT_DELAY=%s" % (
    sc.ENABLE_KD_RANDOMIZATION, sc.KD_RANDOMIZATION_RANGE, sc.JOINT_FRICTION_RANDOMIZATION_RANGE,
    sc.KP_RANDOMIZATION_RANGE, sc.ACT_DELAY_RANGE))
cfg = load_env_cfg(TASK)
N = 512
cfg.scene.num_envs = N
cfg.seed = 0
mg = cfg.events["randomize_motor_gains"].params
jf = cfg.events["randomize_joint_friction"].params
print("① randomize_motor_gains: kp_range=%s kd_range=%s | randomize_joint_friction: scale_range=%s | 有延迟事件=%s" % (
    mg["kp_range"], mg["kd_range"], jf["scale_range"], "randomize_actuator_delay" in cfg.events))
if MODE == "on":
    assert mg["kp_range"] == KP and mg["kd_range"] == KD and jf["scale_range"] == FR and "randomize_actuator_delay" in cfg.events
else:
    assert mg.get("kd_range") in (None, (1.0, 1.0)) and jf["scale_range"] == (0.9, 1.1) and "randomize_actuator_delay" not in cfg.events
env = ManagerBasedRlEnv(cfg=cfg, device="cuda:0")
act = [a for a in env.scene["robot"].actuators if getattr(a, "kp_scale", None) is not None][0]


def stat(name, x, lo, hi):
    x = x.flatten()
    print("   %-14s min %.3f max %.3f mean %.3f (均匀应 ≈ %.3f)" % (name, float(x.min()), float(x.max()), float(x.mean()), (lo + hi) / 2))
    assert float(x.min()) >= lo - 1e-5 and float(x.max()) <= hi + 1e-5
    if hi - lo > 0.3:
        assert abs(float(x.mean()) - (lo + hi) / 2) < 0.15 * (hi - lo), float(x.mean())
    return x.clone()


env.reset()
print("② env.reset() 后:")
kd0 = stat("kd_scale", act.kd_scale, KD[0] if MODE == "on" else 1.0, KD[1] if MODE == "on" else 1.0)
fr0 = stat("friction_scale", act.friction_scale, FR[0] if MODE == "on" else 0.9, FR[1] if MODE == "on" else 1.1)
kp0 = stat("kp_scale", act.kp_scale, KP[0] if MODE == "on" else 1.0, KP[1] if MODE == "on" else 1.0)
ids = torch.arange(0, N, 2, device=env.device)
env.reset(env_ids=ids)
mask = torch.zeros(N, dtype=torch.bool, device=env.device)
mask[ids] = True
for name, a, b in (("kd_scale", kd0, act.kd_scale.flatten()), ("friction_scale", fr0, act.friction_scale.flatten())):
    same = int((b[~mask] - a[~mask]).abs().gt(1e-6).sum())
    chg = float((b[mask] - a[mask]).abs().gt(1e-6).float().mean()) if MODE == "on" else float("nan")
    print("③ %-14s 重置一半 env: 重采比例 %s, 未重置 env 变化 %d 个" % (name, ("%.0f%%" % (chg * 100)) if chg == chg else "n/a", same))
    assert same == 0
    if MODE == "on":
        assert chg > 0.9
if MODE == "on":
    lag = act._delay_buffer.current_lags
    assert int(lag.min()) >= LG[0] and int(lag.max()) <= LG[1]
    print("④ 延迟仍在 [%d, %d] ✓ ; kp_scale ∈ [%.2f, %.2f] ✓" % (int(lag.min()), int(lag.max()), float(kp0.min()), float(kp0.max())))
print("全部检查通过 ✓  mode=%s" % MODE)
