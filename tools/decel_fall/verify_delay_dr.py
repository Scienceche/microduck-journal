#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""验证(2026-12-14 run17m): 起身线训练任务里的"执行器指令延迟 每 env 常数"随机化真的按设计生效。

口径: 与 mjlab/scripts/train.py 同一条路径 —— load_env_cfg(任务名, play=False) + ManagerBasedRlEnv。
on 模式同时设 MICRODUCK_KP_RANGE 与 MICRODUCK_ACT_DELAY (= run17m 的启动环境), 顺带复核 kp 随机化仍在。
检查项:
  U  DelayBuffer 机理单元测试: hold_prob=1.0 时延迟只由 set_lags 决定, compute() 返回 L 步前的指令
  ① reset 事件里有 randomize_actuator_delay, 且 lag_range 正确
  ② 执行器 cfg: delay_min/max_lag = (3,12), delay_hold_prob=1.0; 且模块级常量 MICRODUCK_STANDUP_ROBOT_CFG 没被就地改
  ③ env.reset() 后每个 env 的延迟落在 {3..12}, 近似均匀
  ④ 回合内延迟不变(跑若干步后逐 env 相同)
  ⑤ 只重置一半 env: 这些 env 重采, 其余不变
  ⑥ 功能检查(最要紧): 给每拍不同的目标, 录下执行器实际收到的(已延迟)目标,
     推出的"第几物理步切到新目标" == 该 env 的延迟步数(逐 env 相等)
  ⑦ kp 随机化(on 模式)仍在: kp_scale 在 [0.8,3.0]
off 模式: 无该事件, cfg 为原值 (3,6)/hold 0.0, 延迟仍由采样器每步在 [3,6] 重采(原行为)。
用法: python verify_delay_dr.py on|off
"""
import dataclasses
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
LO, HI = 3, 12
if MODE == "on":
    os.environ["MICRODUCK_KP_RANGE"] = "0.8,3.0"            # 与 launch_run17m.py 相同
    os.environ["MICRODUCK_ACT_DELAY"] = "%d,%d" % (LO, HI)
    os.environ["MICRODUCK_STUCK_STATES"] = r"E:\duck_work\stuck_states_run16.json"
    os.environ["MICRODUCK_STUCK_PROB"] = "0.30"
else:
    os.environ.pop("MICRODUCK_KP_RANGE", None)
    os.environ.pop("MICRODUCK_ACT_DELAY", None)

import mjlab_microduck.tasks  # noqa: E402,F401
from mjlab.envs import ManagerBasedRlEnv  # noqa: E402
from mjlab.tasks.registry import load_env_cfg  # noqa: E402
from mjlab.utils.buffers.delay_buffer import DelayBuffer  # noqa: E402
from mjlab_microduck.tasks import actuator_gain_dr  # noqa: E402
from mjlab_microduck.tasks import microduck_standup_env_cfg as sc  # noqa: E402

print("=" * 78)
print("verify_delay_dr mode=%s 任务=%s (训练器同路径)" % (MODE, TASK))
print("模块常量: ACT_DELAY_RANGE=%s ENABLE_KP_RANDOMIZATION=%s KP_RANDOMIZATION_RANGE=%s" % (
    sc.ACT_DELAY_RANGE, sc.ENABLE_KP_RANDOMIZATION, sc.KP_RANDOMIZATION_RANGE))

# ── U: DelayBuffer 机理 ───────────────────────────────────────────────────────
buf = DelayBuffer(min_lag=LO, max_lag=HI, batch_size=4, hold_prob=1.0, update_period=0)
buf.reset()
lags0 = torch.tensor([3, 5, 9, 12])
buf.set_lags(lags0)
outs = []
for t in range(40):
    buf.append(torch.full((4, 1), float(t)))
    outs.append(buf.compute().clone())
    assert torch.equal(buf.current_lags, lags0), "hold_prob=1.0 时延迟不该变"
O = torch.stack(outs).flatten(1)                                   # [T, 4]
exp = torch.stack([torch.tensor([max(t - int(l), 0) for l in lags0]) for t in range(40)]).float()
assert torch.equal(O, exp), (O[:16], exp[:16])
print("U  DelayBuffer: hold_prob=1.0 + set_lags → 40 步内延迟不变, 输出 = L 步前的指令(逐值相等) ✓")

# ── 建环境 ────────────────────────────────────────────────────────────────────
cfg = load_env_cfg(TASK)
N = 1024
cfg.scene.num_envs = N
cfg.seed = 0
env = ManagerBasedRlEnv(cfg=cfg, device="cuda:0")
names = list(env.event_manager._mode_term_names["reset"]) if hasattr(env.event_manager, "_mode_term_names") else \
    [k for k, v in cfg.events.items() if getattr(v, "mode", None) == "reset"]
print("reset 事件:", names)
acts = [a for a in env.scene["robot"].actuators if getattr(a, "_delay_buffer", None) is not None]
assert acts, "没找到带延迟缓冲的执行器"
act = acts[0]
b = act._delay_buffer
c = act.cfg
has_ev = "randomize_actuator_delay" in cfg.events
if MODE == "on":
    assert has_ev, "on 模式下应有 randomize_actuator_delay 事件"
    ev = cfg.events["randomize_actuator_delay"]
    assert ev.func is actuator_gain_dr.randomize_delay_per_env and ev.params["lag_range"] == (LO, HI), ev.params
    assert names.index("randomize_actuator_delay") > names.index("reset_base"), "必须排在 reset_base 之后"
    print("① randomize_actuator_delay: func=%s lag_range=%s mode=%s, 排在 reset_base 之后 ✓" % (
        ev.func.__name__, ev.params["lag_range"], ev.mode))
    assert (c.delay_min_lag, c.delay_max_lag, c.delay_hold_prob) == (LO, HI, 1.0), (c.delay_min_lag, c.delay_max_lag, c.delay_hold_prob)
    const_act = sc.MICRODUCK_STANDUP_ROBOT_CFG.articulation.actuators[0]
    assert (const_act.delay_min_lag, const_act.delay_max_lag, const_act.delay_hold_prob) == (3, 6, 0.0), "模块级常量被就地改了!"
    print("② 执行器 cfg: delay %d-%d 步, hold_prob %.1f ✓ ; 模块级常量仍是 %d-%d/hold %.1f (未被就地改) ✓" % (
        c.delay_min_lag, c.delay_max_lag, c.delay_hold_prob,
        const_act.delay_min_lag, const_act.delay_max_lag, const_act.delay_hold_prob))
else:
    assert not has_ev, "off 模式下不应有该事件"
    assert (c.delay_min_lag, c.delay_max_lag, c.delay_hold_prob) == (3, 6, 0.0)
    print("① 无 randomize_actuator_delay 事件 ✓ ② 执行器 cfg 为原值 3-6 步/hold 0.0 ✓")

# 录执行器实际收到的(已延迟)目标: 包一层 apply_delay。
REC = []
# 给下发目标加 1e-4·k 的小偏置(k = 物理子步序号), 让每个子步的目标都可区分 —— 仅为验证, 幅度 ≤0.002 rad。
K_EPS = [0]


def _spy(cmd, _orig=act.apply_delay):
    K_EPS[0] += 1
    c2 = dataclasses.replace(cmd, position_target=cmd.position_target + 1e-4 * K_EPS[0])
    out = _orig(c2)
    REC.append((c2.position_target.clone(), out.position_target.clone(), b.current_lags.clone()))
    return out


act.apply_delay = _spy

env.reset()
lag = b.current_lags.clone()
if MODE == "on":
    cnt = torch.bincount(lag - LO, minlength=HI - LO + 1).float()
    exp_c = N / (HI - LO + 1)
    print("③ env.reset() 后延迟: min %d max %d 均值 %.2f; 各档计数 %s (均匀应各≈%.0f)" % (
        int(lag.min()), int(lag.max()), float(lag.float().mean()), [int(x) for x in cnt], exp_c))
    assert int(lag.min()) == LO and int(lag.max()) == HI
    assert bool((cnt >= 0.5 * exp_c).all() and (cnt <= 1.5 * exp_c).all()), cnt
else:
    assert int(lag.min()) >= 3 and int(lag.max()) <= 6, "off: 采样器重采的延迟应在 3-6"

# ── ⑥: 每个子步目标都不同 → 执行器收到的目标 == 该 env 延迟 L 步前下发的目标(逐子步、逐 env 相等) ──
az = env.action_manager._action.clone()
DEC = int(cfg.decimation)
print("   拍长 %d 物理子步, 物理步长 %.4fs → 策略 %.0f Hz (cfg.decimation / cfg.sim.mujoco.timestep)" % (
    DEC, cfg.sim.mujoco.timestep, 1.0 / (DEC * cfg.sim.mujoco.timestep)))
env.reset()                         # 清历史, 重采延迟(on)
lag = b.current_lags.clone()
REC.clear()
K_EPS[0] = 0
dones_any = torch.zeros(N, dtype=torch.bool, device=env.device)
for t in range(4):
    dn = env.step(torch.full_like(az, 0.01 * t))[2]
    dones_any |= dn.bool()
S = len(REC)
assert S == 4 * DEC, (S, DEC)
iss = torch.stack([r[0] for r in REC])     # [S, N, J] 下发的目标
out = torch.stack([r[1] for r in REC])     # [S, N, J] 执行器实际收到的
assert bool((iss[1:] != iss[:-1]).any(-1).all()), "每个子步的下发目标应不同"
if MODE == "on":
    idx = torch.arange(S, device=env.device)[:, None] - lag[None, :]                         # [S, N]
    expect = torch.where((idx >= 0)[..., None],
                         iss.gather(0, idx.clamp_min(0)[..., None].expand(-1, -1, iss.shape[-1])),
                         out[0][None])        # s < L: 收到的是 reset 后回填整段历史的那一帧(记录窗口之前下发) = out[0]
    match = (out == expect).all(-1).all(0)            # [N]
    ok = match | dones_any
    if not bool(ok.all()) and os.environ.get("VERIFY_DEBUG"):
        # 反推: 对最后一个子步 s=S-1, 找 j 使 iss[j]==out[S-1] → 推出延迟 S-1-j
        last = out[S - 1]                                                   # [N, J]
        inf = torch.full((N,), -1, dtype=torch.long, device=env.device)
        for j in range(S):
            hit = (iss[j] == last).all(-1) & (inf < 0)
            inf[hit] = S - 1 - j
        for s in (0, 1, DEC - 1, DEC, S - 1):
            inf_s = torch.full((N,), -1, dtype=torch.long, device=env.device)
            for j in range(s + 1):
                hit = (iss[j] == out[s]).all(-1) & (inf_s < 0)
                inf_s[hit] = s - j
            print("   [debug] 子步 %d: 反推延迟分布 %s" % (s, torch.bincount((inf_s + 1).clamp_min(0), minlength=S + 2).tolist()))
        print("   [debug] 设定延迟 lag[:8] = %s | 末子步反推 inf[:8] = %s" % (lag[:8].tolist(), inf[:8].tolist()))
        e = 0
        print("   [debug] env0: lag=%d iss[:,0,0]=%s" % (int(lag[0]), [round(float(x), 5) for x in iss[:, 0, 0]]))
        print("   [debug] env0: out[:,0,0]=%s" % [round(float(x), 5) for x in out[:, 0, 0]])
        print("   [debug] 形状 iss %s out %s ; act=%s ; MRO=%s" % (tuple(iss.shape), tuple(out.shape), type(act).__name__, [c.__name__ for c in type(act).__mro__]))
        print("   [debug] b.current_lags[:8] = %s  b.min_lag=%d b.max_lag=%d hold=%g" % (b.current_lags[:8].tolist(), b.min_lag, b.max_lag, b.hold_prob))
        print("   [debug] 每子步 out 是否等于当前 iss(零延迟): %s" % [(bool((out[s] == iss[s]).all(-1).float().mean() > 0.5)) for s in range(S)])
    assert bool(ok.all()), "执行器收到的目标 != L 步前下发的目标: 不符 %d/%d" % (int((~ok).sum()), N)
    print("⑥ 功能: 4 拍共 %d 个物理子步, 执行器实际收到的目标 == 该 env 延迟 L 步前下发的目标, 逐子步逐 env 相等 (期间终止的 %d 个 env 已排除) ✓" % (
        S, int(dones_any.sum())))
else:
    lgt = torch.stack([r[2] for r in REC])        # [S, N] 每个子步的延迟
    chg = float((lgt[1:] != lgt[:-1]).float().mean())
    assert int(lgt.min()) >= 3 and int(lgt.max()) <= 6 and chg > 0.6, (int(lgt.min()), int(lgt.max()), chg)
    print("⑥(off) 原行为: 延迟每个物理子步由采样器在 [3,6] 重采, 相邻子步变化比例 %.0f%% (4 档均匀应≈75%%), 无每 env 常数 ✓" % (chg * 100))

REC.clear()
for t in range(4, 14):
    dn = env.step(torch.full_like(az, 0.01 * t))[2]
    dones_any |= dn.bool()
lag2 = b.current_lags.clone()
if MODE == "on":
    keep = ~dones_any
    assert torch.equal(lag2[keep], lag[keep]), "回合内延迟变了: 最大变化 %d" % int((lag2[keep] - lag[keep]).abs().max())
    print("④ 再跑 10 拍后, 未终止的 %d 个 env 延迟逐个不变 ✓" % int(keep.sum()))
    before = b.current_lags.clone()
    ids = torch.arange(0, N, 2, device=env.device)
    env.reset(env_ids=ids)
    after = b.current_lags.clone()
    mask = torch.zeros(N, dtype=torch.bool, device=env.device)
    mask[ids] = True
    changed = float((after[mask] != before[mask]).float().mean())
    same = int((after[~mask] != before[~mask]).sum())
    print("⑤ 只重置一半 env: 这些 env 延迟重采比例 %.0f%%, 未重置 env 变化 %d 个, 仍在 [%d, %d] ✓" % (
        changed * 100, same, int(after.min()), int(after.max())))
    assert changed > 0.85 and same == 0
    assert int(after.min()) >= LO and int(after.max()) <= HI
    kps = [a.kp_scale.flatten() for a in env.scene["robot"].actuators if getattr(a, "kp_scale", None) is not None]
    assert kps and float(kps[0].min()) >= 0.8 - 1e-5 and float(kps[0].max()) <= 3.0 + 1e-5
    print("⑦ kp 随机化仍在: kp_scale ∈ [%.2f, %.2f] ✓" % (float(kps[0].min()), float(kps[0].max())))
else:
    print("④(off) 原行为: 跑 10 拍后延迟由采样器重采, 范围 [%d, %d]" % (int(lag2.min()), int(lag2.max())))
print("全部检查通过 ✓  mode=%s" % MODE)
