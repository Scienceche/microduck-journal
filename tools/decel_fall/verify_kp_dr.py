#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""验证(2026-12-14 run17k): 起身线训练任务里的舵机增益随机化真的按设计生效。

口径: 与 mjlab/scripts/train.py 同一条路径 —— load_env_cfg(任务名, play=False) + ManagerBasedRlEnv。
检查项(on 模式):
  ① reset 事件里有 randomize_motor_gains, 且它是"每 env 一个标量"的那个函数
  ② env.reset() 后 kp_scale: 落在 [kmin,kmax] 内, 均值≈中点, 标准差≈范围/√12 (均匀分布), 十分位近似等距
     —— 若是原"14 关节取均值"的函数, 标准差会被压成范围/13 的窄带
  ③ 实际喂给 BAM 的 kp = 基准 kp × kp_scale (逐步检查)
  ④ 重置不累积: 跑若干步后重置一半 env, 它们的 kp_scale 仍在范围内且分布不变
  ⑤ kd_scale 保持 1.0 (不改电气阻尼)
off 模式: 没有该事件, kp_scale 全 1 (原行为)。
用法: python verify_kp_dr.py on|off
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
KMIN, KMAX = 0.8, 3.0
if MODE == "on":
    os.environ["MICRODUCK_KP_RANGE"] = "%g,%g" % (KMIN, KMAX)     # 与 launch_run17k.py 相同
    os.environ["MICRODUCK_STUCK_STATES"] = r"E:\duck_work\stuck_states_run16.json"
    os.environ["MICRODUCK_STUCK_PROB"] = "0.30"
else:
    os.environ.pop("MICRODUCK_KP_RANGE", None)

import mjlab_microduck.tasks  # noqa: E402,F401
from mjlab.envs import ManagerBasedRlEnv  # noqa: E402
from mjlab.tasks.registry import load_env_cfg  # noqa: E402
from mjlab_microduck.tasks import actuator_gain_dr  # noqa: E402
from mjlab_microduck.tasks import microduck_standup_env_cfg as sc  # noqa: E402

print("=" * 78)
print("verify_kp_dr mode=%s 任务=%s (训练器同路径)" % (MODE, TASK))
print("模块开关: ENABLE_KP_RANDOMIZATION=%s KP_RANDOMIZATION_RANGE=%s" % (
    sc.ENABLE_KP_RANDOMIZATION, sc.KP_RANDOMIZATION_RANGE))
if MODE == "on":
    assert sc.ENABLE_KP_RANDOMIZATION and sc.KP_RANDOMIZATION_RANGE == (KMIN, KMAX)
else:
    assert not sc.ENABLE_KP_RANDOMIZATION and sc.KP_RANDOMIZATION_RANGE == (0.85, 1.15)

cfg = load_env_cfg(TASK)
N = 1024
cfg.scene.num_envs = N
cfg.seed = 0
env = ManagerBasedRlEnv(cfg=cfg, device="cuda:0")
em = env.event_manager
names = list(em._mode_term_names["reset"]) if hasattr(em, "_mode_term_names") else None
if names is None:   # 字段名因版本而异, 退回到遍历 cfg
    names = [k for k, v in cfg.events.items() if getattr(v, "mode", None) == "reset"]
print("reset 事件:", names)
acts = [a for a in env.scene["robot"].actuators if getattr(a, "kp_scale", None) is not None]
assert acts, "没找到带 kp_scale 的执行器"
act = acts[0]
has_ev = "randomize_motor_gains" in cfg.events
if MODE == "on":
    assert has_ev, "on 模式下应有 randomize_motor_gains 事件"
    func = cfg.events["randomize_motor_gains"].func
    assert func is actuator_gain_dr.randomize_kp_scalar_per_env, func
    assert cfg.events["randomize_motor_gains"].params["kp_range"] == (KMIN, KMAX), cfg.events["randomize_motor_gains"].params
    print("① randomize_motor_gains: func=%s kp_range=%s kd_range=%s mode=%s ✓" % (
        func.__name__, cfg.events["randomize_motor_gains"].params["kp_range"],
        cfg.events["randomize_motor_gains"].params["kd_range"], cfg.events["randomize_motor_gains"].mode))
else:
    assert not has_ev, "off 模式下不应有该事件"
    print("① 无 randomize_motor_gains 事件 ✓ (原行为)")

env.reset()
kp = act.kp_scale.flatten()
kd = act.kd_scale.flatten()
print("② env.reset() 后 kp_scale: min %.3f max %.3f mean %.3f std %.3f (均匀分布应 ≈ %.3f; 原'14关节取均值'会 ≈ %.3f) 十分位 %s" % (
    float(kp.min()), float(kp.max()), float(kp.mean()), float(kp.std()), (KMAX - KMIN) / 12 ** 0.5,
    (KMAX - KMIN) / 12 ** 0.5 / 14 ** 0.5, [round(float(x), 2) for x in kp.quantile(torch.linspace(0.1, 0.9, 9, device=kp.device))]))
if MODE == "on":
    assert float(kp.min()) >= KMIN - 1e-5 and float(kp.max()) <= KMAX + 1e-5
    assert abs(float(kp.mean()) - (KMIN + KMAX) / 2) < 0.06, float(kp.mean())
    assert abs(float(kp.std()) - (KMAX - KMIN) / 12 ** 0.5) < 0.06, float(kp.std())
    q = kp.quantile(torch.linspace(0.1, 0.9, 9, device=kp.device)).cpu().numpy()
    assert abs(float(q[0]) - (KMIN + 0.1 * (KMAX - KMIN))) < 0.12 and abs(float(q[8]) - (KMIN + 0.9 * (KMAX - KMIN))) < 0.12, q
else:
    assert bool((kp == 1.0).all())
assert bool((kd == 1.0).all()), "kd_scale 应保持 1.0"
print("⑤ kd_scale 全为 1.0 ✓")

base_kp = float(act._base_kp)
az = torch.zeros(N, env.action_manager.total_action_dim, device=env.device)
for _ in range(20):
    env.step(az)
eff = act._bam_model.actuator.kp.flatten()
ratio = eff / base_kp
err = float((ratio - act.kp_scale.flatten()).abs().max())
print("③ 实际 kp / 基准 kp(%.3f) 与 kp_scale 的最大差: %.2e (≈0 → 仿真舵机确实按随机后的增益跑)" % (base_kp, err))
assert err < 1e-4, err
if MODE == "on":
    before = act.kp_scale.flatten().clone()
    ids = torch.arange(0, N, 2, device=env.device)
    env.reset(env_ids=ids)
    after = act.kp_scale.flatten()
    mask = torch.zeros(N, dtype=torch.bool, device=env.device)
    mask[ids] = True
    changed = float((after[mask] - before[mask]).abs().gt(1e-6).float().mean())
    same = float((after[~mask] - before[~mask]).abs().max())
    print("④ 重置一半 env 后: 这些 env 的 kp_scale 重采比例 %.0f%%, 未重置 env 最大变化 %.1e, 仍在范围 [%0.2f, %0.2f] ✓" % (
        changed * 100, same, float(after.min()), float(after.max())))
    assert changed > 0.95 and same < 1e-6
    assert float(after.min()) >= KMIN - 1e-5 and float(after.max()) <= KMAX + 1e-5
print("全部检查通过 ✓  mode=%s" % MODE)
