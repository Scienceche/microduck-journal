# -*- coding: utf-8 -*-
"""核对(2026-12-14): eval_getup.py 的口径下(play=True 的 Rough-Backlash 任务), 增益/延迟环境变量是否真的生效。
stand_slot_verdict.py getup 的 kp2_lag12 条件依赖这一点 —— 若 play 模式把事件裁掉, 该条件会悄悄等于 nominal。"""
import os
import sys
from pathlib import Path
RL = Path(r"E:\duck_work\microduck_rl")
sys.path.insert(0, r"E:\duck_work\bam")
sys.path.insert(0, str(RL / "src"))
import torch  # noqa: E402
MODE = sys.argv[1]
if MODE == "elev":
    os.environ["MICRODUCK_KP_RANGE"] = "2,2"
    os.environ["MICRODUCK_ACT_DELAY"] = "12,12"
import mjlab_microduck.tasks  # noqa: E402,F401
from mjlab.envs import ManagerBasedRlEnv  # noqa: E402
from mjlab.tasks.registry import load_env_cfg  # noqa: E402
TASK = "Mjlab-StandUp-Rough-Backlash-MicroDuck"       # 与 eval_getup.py 相同
cfg = load_env_cfg(TASK, play=True)
cfg.scene.num_envs = 64
cfg.curriculum = {}                                   # 与 eval_getup.py 相同
names = [k for k, v in cfg.events.items() if getattr(v, "mode", None) == "reset"]
has_kp = "randomize_motor_gains" in cfg.events
has_lag = "randomize_actuator_delay" in cfg.events
ac = cfg.scene.entities["robot"].articulation.actuators[0]
print("mode=%s | reset 事件含 randomize_motor_gains=%s randomize_actuator_delay=%s | 执行器 cfg delay %s-%s hold %s" % (
    MODE, has_kp, has_lag, ac.delay_min_lag, ac.delay_max_lag, ac.delay_hold_prob))
if MODE == "elev":
    assert has_kp and cfg.events["randomize_motor_gains"].params["kp_range"] == (2.0, 2.0), cfg.events.get("randomize_motor_gains")
    assert has_lag and cfg.events["randomize_actuator_delay"].params["lag_range"] == (12, 12)
    assert (ac.delay_min_lag, ac.delay_max_lag, ac.delay_hold_prob) == (12, 12, 1.0)
else:
    assert not has_kp and not has_lag
    assert (ac.delay_min_lag, ac.delay_max_lag, ac.delay_hold_prob) == (3, 6, 0.0)
env = ManagerBasedRlEnv(cfg=cfg, device="cuda:0")
env.reset()
acts = env.scene["robot"].actuators
kp = acts[0].kp_scale.flatten()
lag = acts[0]._delay_buffer.current_lags
print("   env.reset() 后: kp_scale ∈ [%.3f, %.3f], 延迟 ∈ [%d, %d] 步" % (float(kp.min()), float(kp.max()), int(lag.min()), int(lag.max())))
if MODE == "elev":
    assert bool((kp == 2.0).all()) and bool((lag == 12).all())
else:
    assert bool((kp == 1.0).all())
print("   ✓ 与预期一致 mode=%s" % MODE)
