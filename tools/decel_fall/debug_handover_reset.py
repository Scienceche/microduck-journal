#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""run17s 环境排障 (2026-12-14 09:05, GPU 约 2 GB, N=128): set_handover_state 写进去的速度, 在 reset() 的哪一步变了?

verify_handover_reset.py 的现象: prob=1 时前向速度 p50 0.77 / p95 3 m/s (写的是 0.1–0.5), 一半 env 速度 ≤0.05;
  上一拍动作全 0。已知: reset 顺序是 事件 → 各管理器 reset (action_manager.reset 把 _action 清 0) → write_data_to_sim → forward → sense → 观测。
做法: 给每个 reset 事件、action_manager.reset、write_data_to_sim、sim.forward、sim.sense 套一层记录器, 每一步后读 sim.data.qvel/qpos,
  用位姿把世界系速度转到机体系, 与 robot.data.root_link_lin_vel_b 比。只读 (不改训练仓库文件)。
"""
import sys
from pathlib import Path

PROB = "1.0"
N = 128
import os  # noqa: E402

os.environ["MICRODUCK_HANDOVER_PROB"] = PROB
os.environ["MICRODUCK_HANDOVER_STATES"] = r"E:\duck_work\handover_states.json"
os.environ.setdefault("MICRODUCK_STUCK_STATES", r"E:\duck_work\stuck_states_run16.json")
os.environ.setdefault("MICRODUCK_STUCK_PROB", "0.30")
os.environ.setdefault("MICRODUCK_ACTION_RATE_FIXED", "-0.6")
os.environ.setdefault("MICRODUCK_JV_NOISE", "1.0,8.0,0.005,0.25")
RL = Path(r"E:\duck_work\microduck_rl")
for p in (r"E:\duck_work\bam", str(RL / "src"), str(RL / "scripts"), str(Path(__file__).parent)):
    if p not in sys.path:
        sys.path.insert(0, p)
import torch  # noqa: E402
import mjlab_microduck.tasks  # noqa: F401,E402
from mjlab.envs.manager_based_rl_env import ManagerBasedRlEnv  # noqa: E402
from mjlab.utils.lab_api.math import quat_apply_inverse  # noqa: E402
from mjlab_microduck.tasks import make_microduck_standup_env_cfg  # noqa: E402
from mjlab_microduck.tasks.backlash import make_backlash_variant  # noqa: E402
from mjlab_microduck.robot.microduck_constants import MICRODUCK_BACKLASH_ROBOT_CFG  # noqa: E402


def pct(x):
    q = torch.quantile(x.float().reshape(-1), torch.tensor([0.0, 0.05, 0.5, 0.95, 1.0], device=x.device)).tolist()
    return "min %6.2f p5 %6.2f p50 %6.2f p95 %6.2f max %6.2f" % tuple(q)


def snap(env):
    q = env.sim.data.qpos[:, 3:7]
    v = env.sim.data.qvel[:, 0:3]
    return quat_apply_inverse(q, v)[:, 0].clone()


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    dev = "cuda:0"
    cfg = make_backlash_variant(make_microduck_standup_env_cfg(), MICRODUCK_BACKLASH_ROBOT_CFG)
    cfg.scene.num_envs = N
    cfg.seed = 0
    cfg.episode_length_s = 1e5
    for k in ("fallen_too_long", "time_out", "fell_over"):
        cfg.terminations.pop(k, None)
    env = ManagerBasedRlEnv(cfg=cfg, device=dev)
    env.common_step_counter = 10 ** 9
    robot = env.scene["robot"]
    em = env.event_manager
    log = []

    def wrap_term(name, cfg_term):
        orig = cfg_term.func

        def wrapped(env_, env_ids=None, **kw):
            out = orig(env_, env_ids, **kw)
            if env_ids is not None:
                log.append((name, len(env_ids), snap(env_)))
            return out
        cfg_term.func = wrapped

    # mjlab 的 EventManager: _mode_term_cfgs[mode] 是该模式下的 cfg 列表, apply() 逐个取 term_cfg.func 调用
    names = list(em._mode_term_names["reset"])
    terms = list(em._mode_term_cfgs["reset"])
    assert len(names) == len(terms) and "set_handover_state" in names, names
    for name, t in zip(names, terms):
        wrap_term(name, t)

    def wrap(obj, meth, label):
        orig = getattr(obj, meth)

        def wrapped(*a, **k):
            out = orig(*a, **k)
            log.append((label, 0, snap(env)))
            return out
        setattr(obj, meth, wrapped)

    wrap(env.action_manager, "reset", "action_manager.reset")
    wrap(env.observation_manager, "reset", "observation_manager.reset")
    wrap(env.scene, "write_data_to_sim", "scene.write_data_to_sim")
    wrap(env.sim, "forward", "sim.forward")
    wrap(env.sim, "sense", "sim.sense")

    env.reset()
    print("reset 期间记录到的步骤数: %d" % len(log), flush=True)
    prev = None
    for name, n, s in log:
        tag = "" if prev is None or torch.allclose(prev, s) else "   <— 速度变了"
        print("  %-34s ids=%4d  机体系前向速度  %s%s" % (name, n, pct(s), tag), flush=True)
        prev = s
    vrd = robot.data.root_link_lin_vel_b[:, 0]
    vsim = snap(env)
    print("reset 之后: robot.data.root_link_lin_vel_b[:,0]  %s" % pct(vrd), flush=True)
    print("reset 之后: 由 sim qpos/qvel 自己算的          %s" % pct(vsim), flush=True)
    print("两者最大差 %.4f" % (vrd - vsim).abs().max().item(), flush=True)
    w = env.sim.data.qvel[:, 3:6].norm(dim=1)
    print("根角速度模长 %s" % pct(w), flush=True)
    qd = env.sim.data.qvel[:, 7:]
    print("关节速度 (sim) std %.2f  max|qd| %.2f" % (qd.std().item(), qd.abs().max().item()), flush=True)
    # 速度与朝向的夹角: 写入的是沿机体系 x 的速度, 所以应当 ≈ |v|
    q = env.sim.data.qpos[:, 3:7]
    v = env.sim.data.qvel[:, 0:3]
    speed = v.norm(dim=1)
    cosang = (v * quat_apply_inverse(q, torch.zeros_like(v)).sum(1).unsqueeze(1))  # 占位, 不用
    heading = torch.stack([torch.ones(N, device=dev), torch.zeros(N, device=dev), torch.zeros(N, device=dev)], dim=1)
    from mjlab.utils.lab_api.math import quat_apply
    hx = quat_apply(q, heading)
    cosang = (v * hx).sum(1) / speed.clamp(min=1e-9)
    print("|v| %s" % pct(speed), flush=True)
    print("cos(速度, 机体系 x) %s" % pct(cosang), flush=True)
    # 谁的速度大: 看它们 z 高度和脚是否触地
    z = env.sim.data.qpos[:, 2] - env.scene.env_origins[:, 2]
    big = speed > 0.6
    print("速度 >0.6 的 env: %d 个; 它们的 z %s" % (int(big.sum()), pct(z[big]) if bool(big.any()) else "-"), flush=True)
    small = speed <= 0.05
    print("速度 ≤0.05 的 env: %d 个; 它们的 z %s" % (int(small.sum()), pct(z[small]) if bool(small.any()) else "-"), flush=True)
    # ---- 上一拍动作 (2026-12-14 09:25 第二版补丁后) ----
    am = env.action_manager
    la = am._action
    legs = [2, 3, 4, 11, 12]
    print("动作缓冲区 (reset 之后) 腿部最大 |a|: %s; 非零占比 %.0f%%" % (
        pct(la[:, legs].abs().amax(1)), 100 * (la.abs().amax(1) > 1e-3).float().mean().item()), flush=True)
    print("prev_action == action: %s; prev_prev == action: %s" % (
        torch.equal(am.prev_action, la), torch.equal(am.prev_prev_action, la)), flush=True)
    o = env.observation_manager.compute(update_history=True)["actor"]
    print("观测 last_action == 动作缓冲区: %s (最大差 %.2e)" % (torch.allclose(o[:, 34:48], la), (o[:, 34:48] - la).abs().max().item()), flush=True)
    snames = list(robot.site_names)
    fids = [snames.index("left_foot"), snames.index("right_foot")]
    feet = robot.data.site_pos_w[:, fids, 2] - env.scene.env_origins[:, 2].unsqueeze(1)
    print("两脚 site 离地: 最低的脚 %s; 两脚高差 %s" % (pct(feet.min(1).values), pct(feet[:, 0] - feet[:, 1])), flush=True)
    om_b = quat_apply_inverse(env.sim.data.qpos[:, 3:7], env.sim.data.qvel[:, 3:6])
    print("机体系角速度 (°/s): 俯仰 %s" % pct(torch.rad2deg(om_b[:, 1])), flush=True)
    print("机体系角速度 (°/s): 横滚 %s" % pct(torch.rad2deg(om_b[:, 0])), flush=True)


if __name__ == "__main__":
    main()
