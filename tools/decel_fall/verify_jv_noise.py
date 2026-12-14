#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""验证(2026-12-14 run17n): 起身线训练任务里的关节速度有色观测噪声真的按设计生效。

口径: 与 mjlab/scripts/train.py 同一条路径构建 —— load_env_cfg(任务名, play=False) +
ManagerBasedRlEnv —— 不走任何旁路。检查项:
  ① actor 组 joint_vel 的噪声对象类型与参数 (on: Ar1NoiseCfg / off: 原白噪声 ±0.25)
  ② 实测噪声统计量: 策略看到的 joint_vel 槽 减 上一拍干净速度 = x_{t-1}
       - x 的 std / 采到的 σ ≈ 1        (稳态方差正确)
       - x 的一阶自相关 ≈ 采到的 ρ       (时间结构正确; 带符号误差在 3 倍标准误内)
       - AR(1) 新息 std ≈ sqrt(1-ρ²)·σ   (递推确实在跑)
       - 噪声内部状态 x_t == (下一拍观测 - 本拍干净速度)  (延迟一拍后才喂策略)
     重置拍剔除: 重置时延迟缓冲被清空, 观测不再是"上一拍值+噪声", 这些样本不算。
  ③ 每控制拍只加一次: 同一拍内重复取观测, 结果逐位相同 (缓存), 状态只推进一次
  ④ critic 组的 joint_vel 不带该噪声 (critic 看真值)
用法: python verify_jv_noise.py on|off     (两种模式各起一个进程)
"""
import os
import sys
from pathlib import Path

RL = Path(r"E:\duck_work\microduck_rl")
sys.path.insert(0, r"E:\duck_work\bam")
sys.path.insert(0, str(RL / "src"))

import numpy as np  # noqa: E402
import torch  # noqa: E402

MODE = sys.argv[1] if len(sys.argv) > 1 else "on"
assert MODE in ("on", "off")
TASK = "Mjlab-StandUp-Flat-Backlash-MicroDuck"
# 与 launch_run17n.py 完全相同的环境变量(变量在 load_env_cfg 时才被读)
# 2026-12-14: 范围可配置 —— run17q 用 VERIFY_JV_SPEC="0.25,3.0,0.005,0.1" VERIFY_JV_WITH_GAIN_DELAY=1
SPEC = os.environ.get("VERIFY_JV_SPEC", "1.0,8.0,0.03,0.25")
SIG_RANGE = tuple(float(v) for v in SPEC.split(",")[:2])
TAU_RANGE = tuple(float(v) for v in SPEC.split(",")[2:4])
WITH_GAIN_DELAY = os.environ.get("VERIFY_JV_WITH_GAIN_DELAY", "") == "1"
if MODE == "on":
    os.environ["MICRODUCK_JV_NOISE"] = SPEC
    if WITH_GAIN_DELAY:                       # run17q: 三个随机化同时开, 复核互不干扰
        os.environ["MICRODUCK_KP_RANGE"] = "0.8,3.0"
        os.environ["MICRODUCK_ACT_DELAY"] = "3,12"
    os.environ["MICRODUCK_STUCK_STATES"] = r"E:\duck_work\stuck_states_run16.json"
    os.environ["MICRODUCK_STUCK_PROB"] = "0.30"
else:
    for _k in ("MICRODUCK_JV_NOISE", "MICRODUCK_KP_RANGE", "MICRODUCK_ACT_DELAY"):
        os.environ.pop(_k, None)

import mjlab_microduck.tasks  # noqa: E402,F401  注册任务
from mjlab.envs import ManagerBasedRlEnv  # noqa: E402
from mjlab.tasks.registry import load_env_cfg  # noqa: E402
from mjlab.utils.noise.noise_cfg import UniformNoiseCfg  # noqa: E402

from mjlab_microduck.tasks.colored_noise import Ar1NoiseCfg  # noqa: E402

print("=" * 78)
print("verify_jv_noise mode=%s  任务=%s  (训练器同路径: load_env_cfg(play=False)+ManagerBasedRlEnv)" % (MODE, TASK))
cfg = load_env_cfg(TASK)
N, T = 256, 1500
cfg.scene.num_envs = N
cfg.seed = 0
env = ManagerBasedRlEnv(cfg=cfg, device="cuda:0")
om = env.observation_manager
names = om._group_obs_term_names["actor"]
dims = om._group_obs_term_dim["actor"]
k = names.index("joint_vel")
OFF = int(sum(d[0] for d in dims[:k]))
W = int(dims[k][0])
term = om._group_obs_term_cfgs["actor"][k]
noise = term.noise
print("actor 观测项:", list(zip(names, [int(d[0]) for d in dims])))
print("joint_vel 槽 = actor[%d:%d], 维度 %d" % (OFF, OFF + W, W))

if MODE == "on":
    assert isinstance(noise, Ar1NoiseCfg), type(noise)
    assert tuple(noise.sigma_range) == SIG_RANGE and tuple(noise.tau_range) == TAU_RANGE, (noise.sigma_range, noise.tau_range)
    assert noise.dt == 0.02
else:
    assert isinstance(noise, UniformNoiseCfg), type(noise)
    assert (noise.n_min, noise.n_max) == (-0.25, 0.25), (noise.n_min, noise.n_max)
print("① actor.joint_vel.noise =", type(noise).__name__,
      ("σ∈%s rad/s τ∈%s s dt=%g" % (noise.sigma_range, noise.tau_range, noise.dt)) if MODE == "on"
      else ("uniform[%g,%g]" % (noise.n_min, noise.n_max)))
print("   延迟: min_lag=%d max_lag=%d update_period=%d ; 截断=%s ; 缩放=%s"
      % (term.delay_min_lag, term.delay_max_lag, term.delay_update_period, term.clip, term.scale))
assert (term.delay_min_lag, term.delay_max_lag) == (1, 1), "关节速度观测应延迟 1 拍(与 robotd delay_velocity 一致)"
assert term.clip is None, "观测项不应截断, 否则大噪声会被削"

kc = om._group_obs_term_names["critic"].index("joint_vel")
cn = om._group_obs_term_cfgs["critic"][kc].noise
assert not isinstance(cn, Ar1NoiseCfg), "critic 不应带该噪声"
print("④ critic.joint_vel.noise =", type(cn).__name__, "(不带 AR(1) 有色噪声 ✓)")

env.reset()
act = torch.zeros(N, env.action_manager.total_action_dim, device=env.device)
dt = float(env.step_dt)
assert abs(dt - 0.02) < 1e-9, dt

R, C, Xs, RESET = [], [], [], []   # 残差序列、干净速度、噪声内部状态、本拍是否重置
c_prev = term.func(env, **term.params).clone()
for t in range(T):
    if t == 7:  # ③ 同一拍重复取观测 (rsl_rl 包装器 get_observations() 走的就是 observation_manager.compute())
        st1 = noise._state["cuda:0"]["x"].clone() if MODE == "on" else None
        o1 = om.compute()
        o2 = om.compute()
        assert torch.equal(o1["actor"], o2["actor"]), "同一拍内重复取观测不一致 → 噪声被重复施加?"
        assert torch.equal(o1["actor"], env.obs_buf["actor"]), "compute() 与 env.step 返回的观测不一致"
        if MODE == "on":
            assert torch.equal(st1, noise._state["cuda:0"]["x"]), "重复取观测推进了噪声状态"
        print("③ 同一拍内两次 observation_manager.compute() 逐位相同 ✓ (噪声状态未推进 ✓)")
    obs, rew, term_d, trunc, extras = env.step(act)
    rst = term_d.reshape(N, -1).any(-1) | trunc.reshape(N, -1).any(-1)
    o = obs["actor"][:, OFF:OFF + W].clone()
    c = term.func(env, **term.params).clone()
    R.append(o - c_prev)      # 策略本拍看到的 = 上一拍干净速度 + x_{t-1} (未重置的 env)
    C.append(c.clone())
    RESET.append(rst.clone())
    c_prev = c
    if MODE == "on":
        Xs.append(noise._state["cuda:0"]["x"].clone())
R = torch.stack(R).cpu().numpy()            # [T, N, W]
C = torch.stack(C).cpu().numpy()
RESET = torch.stack(RESET).cpu().numpy()    # [T, N]
RESET[0] = True                             # 第 0 拍紧随 env.reset(), 延迟缓冲刚清空, 不计入
print("实测: %d 步 (%.1fs), %d env × %d 维; 零动作下 |干净速度| 中位数 %.3f rad/s, 逐拍变化 |Δc| 中位数 %.4f rad/s; 重置拍占比 %.1f%%"
      % (T, T * dt, N, W, float(np.median(np.abs(C))), float(np.median(np.abs(np.diff(C, axis=0)))),
         float(RESET.mean() * 100)))

if MODE == "on":
    st = noise._state["cuda:0"]
    sig, rho = st["sigma"].cpu().numpy(), st["rho"].cpu().numpy()
    r = R
    # 相邻两拍都未重置的 (t, t+1) 对才进入统计
    ok1 = ~RESET                                   # 单拍有效 [T, N]
    ok2 = ok1[:-1] & ok1[1:]                       # 相邻对有效 [T-1, N]
    print("   采到的参数: σ 中位 %.2f (范围 %.2f–%.2f) rad/s;  τ 中位 %.3f s (ρ 中位 %.3f, 范围 %.2f–%.2f)"
          % (np.median(sig), sig.min(), sig.max(), np.median(-dt / np.log(rho)), np.median(rho), rho.min(), rho.max()))
    # ②a 稳态 std / σ (逐 env×维度)
    m1 = ok1[..., None].astype(np.float64)
    n1 = m1.sum(0)
    mu = (r * m1).sum(0) / n1
    var = (((r - mu[None]) ** 2) * m1).sum(0) / (n1 - 1)
    ratio = np.sqrt(var) / sig
    z = r[ok1] / np.broadcast_to(sig[None], r.shape)[ok1]
    print("②a std(x)/σ:  中位 %.3f  p5–p95 %.3f–%.3f  (慢噪声有效样本少, 单项离散属正常);  按 σ 归一后合并 std %.4f (应≈1)"
          % (np.median(ratio), *np.percentile(ratio, [5, 95]), float(z.std())))
    assert abs(float(z.std()) - 1.0) < 0.03, float(z.std())
    # ②b 一阶自相关: E[x_t·x_{t+1}]/σ² = ρ
    m2 = ok2[..., None].astype(np.float64)
    ac = ((r[:-1] * r[1:]) * m2).sum(0) / (m2.sum(0) * sig ** 2)
    err = ac - rho
    print("②b 自相关 E[x_t·x_{t+1}]/σ² - ρ:")
    for name, sel in (("ρ<0.6 快噪声", rho < 0.6), ("ρ≥0.6 慢噪声", rho >= 0.6), ("全部", np.ones_like(rho, bool))):
        e = err[sel]
        se = float(e.std() / np.sqrt(e.size))
        print("     %-12s n=%5d  均值 %+.4f (标准误 %.4f)  绝对值中位 %.3f  → %s"
              % (name, e.size, float(e.mean()), se, float(np.median(np.abs(e))),
                 "✓ 3σ 内" if abs(float(e.mean())) < 3 * se else "✗ 超 3σ"))
        assert abs(float(e.mean())) < 3 * se, (name, float(e.mean()), se)
    # ②c AR(1) 新息 std
    innov = r[1:] - rho[None] * r[:-1]
    n2 = m2.sum(0)
    mi = (innov * m2).sum(0) / n2
    iv = (((innov - mi[None]) ** 2) * m2).sum(0) / np.maximum(n2 - 1, 1)
    ir = np.sqrt(iv) / (np.sqrt(1 - rho ** 2) * sig)
    print("②c AR(1) 新息 std / sqrt(1-ρ²)σ:  中位 %.3f  p5–p95 %.3f–%.3f  (≈1 → 每拍确实按 AR(1) 推进一次; 若重复施加/独立采样会明显偏离)"
          % (np.median(ir), *np.percentile(ir, [5, 95])))
    assert abs(float(np.median(ir)) - 1.0) < 0.03, float(np.median(ir))
    # ②d 延迟对齐: 噪声内部状态 x_t(本拍 compute 之后) == 下一拍观测 - 本拍干净速度
    X = torch.stack(Xs[:-1]).cpu().numpy()   # x_0..x_{T-2}
    d = np.abs(X - R[1:])[ok2]                 # 只看下一拍未重置的 env
    dw = np.abs(X - R[:-1])[ok2]               # 对照: 错位对齐(本拍观测用的是 x_{t-1})
    print("②d |x_t(内部状态) - (obs_{t+1} - c_t)|:  中位 %.2e  p99 %.2e  (≈0 → 噪声延迟一拍后才喂给策略)"
          % (float(np.median(d)), float(np.percentile(d, 99))))
    print("   对照 错位对齐 |x_t - (obs_t - c_{t-1})| 中位: %.3f  (应明显 > 0, 说明上面的对齐检验有分辨力)" % float(np.median(dw)))
    assert float(np.percentile(d, 99)) < 2e-2, float(np.percentile(d, 99))
    assert float(np.median(dw)) > 0.2, float(np.median(dw))
else:
    r = R[~RESET]
    print("② off 模式实测噪声 std: %.4f (均匀 ±0.25 的理论 std = %.4f)" % (float(r.std()), 0.25 / np.sqrt(3)))
    assert abs(float(r.std()) - 0.25 / np.sqrt(3)) < 0.01

if MODE == "on" and WITH_GAIN_DELAY:
    act0 = [a for a in env.scene["robot"].actuators if getattr(a, "kp_scale", None) is not None][0]
    lag = act0._delay_buffer.current_lags
    k = act0.kp_scale.flatten()
    print("⑤ 增益/延迟仍在: kp_scale ∈ [%.2f, %.2f] (应 [0.8, 3.0]) | 延迟 ∈ [%d, %d] (应 [3, 12])" % (
        float(k.min()), float(k.max()), int(lag.min()), int(lag.max())))
    assert float(k.min()) >= 0.8 - 1e-5 and float(k.max()) <= 3.0 + 1e-5 and int(lag.min()) >= 3 and int(lag.max()) <= 12
print("全部检查通过 ✓  mode=%s" % MODE)
