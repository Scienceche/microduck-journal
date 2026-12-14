#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""run17u 新终止条件的干跑验证 (2026-12-14 18:09, GPU 约 2.5 GB): "交接态起步的 env, 复位后 2 s 内倾角 >30° 即终止" 是不是按设计工作。

查四件事 (每一条都有数):
  ① 挂上了没有: 环境的终止管理器里有 handover_lurch 这一项; 不设 MICRODUCK_HANDOVER_LURCH_DEG 时没有。
  ② 触发率对不对: 从交接态起步的 env 里, 头 1.2 s 内被它终止的比例, 应当 ≈ 同一策略在同一批起点上"交接后最大倾角 >30°"的比例
     (handover_tilt_trace_base.log: r17t_750 ≈ 49%, 在役 ≈ 10–14%, run17s_1499 ≈ 5–6%)。
  ③ 不误伤: 每次触发时该 env 的交接标记必须为真, 且不可能是复位后第一拍 (交接态倾角 ≤ 11°; 第一拍就触发 = 旧标记没清干净, 起身回合被误杀)。
  ④ 旧标记清掉了: 交接概率 0.25 时, 跑一段之后"带着交接标记"的 env 数 ≈ 交接态起步且还没被终止的 env 数, 不会越积越多。
做法: 与训练同一套环境变量 (MICRODUCK_HANDOVER_PROB / STATES / LURCH_*), 终止条件保留 (不像评测那样弹掉), 用现成的 ONNX 当策略。
用法: python verify_handover_lurch.py [--nets cand/r17t_750.onnx,deployed,cand/r17s_1499.onnx] [--prob 1.0] [--deg 30] [--n 256] [--steps 60]
"""
import argparse
import os
import sys
import time
from pathlib import Path

DF = Path(r"E:\duck_work\decel_fall")
for p in (r"E:\duck_work\bam", r"E:\duck_work\microduck_rl\src", r"E:\duck_work\microduck_rl\scripts", str(DF)):
    if p not in sys.path:
        sys.path.insert(0, p)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--nets", default="cand/r17t_750.onnx,deployed,cand/r17s_1499.onnx")
    ap.add_argument("--prob", default="1.0")
    ap.add_argument("--deg", default="30")
    ap.add_argument("--n", type=int, default=256)
    ap.add_argument("--steps", type=int, default=60)
    ap.add_argument("--no-lurch", action="store_true", help="不设 LURCH 变量建一次环境, 确认终止项不存在")
    args = ap.parse_args()
    os.environ.update({
        "MICRODUCK_HANDOVER_PROB": args.prob, "MICRODUCK_HANDOVER_STATES": r"E:\duck_work\handover_states.json",
        "MICRODUCK_HANDOVER_RATE": "30", "MICRODUCK_ACTION_RATE_FIXED": "-0.6",
    })
    if not args.no_lurch:
        os.environ["MICRODUCK_HANDOVER_LURCH_DEG"] = args.deg
        os.environ["MICRODUCK_HANDOVER_LURCH_WINDOW"] = "2.0"
    import numpy as np  # noqa: E402
    import torch  # noqa: E402
    import mjlab_microduck.tasks  # noqa: F401,E402
    from mjlab.envs.manager_based_rl_env import ManagerBasedRlEnv  # noqa: E402
    from mjlab_microduck.tasks import make_microduck_standup_env_cfg  # noqa: E402
    from mjlab_microduck.tasks.backlash import make_backlash_variant  # noqa: E402
    from mjlab_microduck.robot.microduck_constants import MICRODUCK_BACKLASH_ROBOT_CFG  # noqa: E402
    from mjlab_microduck.tasks import mdp as microduck_mdp  # noqa: E402  (tasks 包不导出 microduck_mdp 这个名字)
    import decel_gate as dg  # noqa: E402
    import decel_handover_gate as hg  # noqa: E402
    # 注意: 不要 import verify_handover_reset —— 它导入时会 setdefault MICRODUCK_JV_NOISE=1.0,8.0,… (大噪声条件), 这里要的是标称条件。

    dev = "cuda:0"

    def term_names(mgr):
        at = getattr(mgr, "active_terms", None)
        if isinstance(at, dict):
            return [n for v in at.values() for n in (v if isinstance(v, (list, tuple)) else list(v))]
        return [n for n in (at[0] if isinstance(at, list) and at and isinstance(at[0], (list, tuple)) else list(at or []))]

    def build(n, seed=0):
        cfg = make_backlash_variant(make_microduck_standup_env_cfg(), MICRODUCK_BACKLASH_ROBOT_CFG)
        cfg.scene.num_envs = n
        cfg.seed = seed
        cfg.episode_length_s = 1e5
        cfg.terminations.pop("time_out", None)          # 只弹超时; handover_lurch / nan_state 等都留着
        env = ManagerBasedRlEnv(cfg=cfg, device=dev)
        env.common_step_counter = 10 ** 9
        return env

    fired = dict(n=0, steps=[], bad_flag=0, at_first_step=0, envs=set())

    def counting(env, **kw):
        out = orig(env, **kw)
        f = out.nonzero().flatten()
        if f.numel():
            st = env.__dict__.get("_handover_action") or {}
            fired["n"] += int(f.numel())
            fired["steps"].extend(env.episode_length_buf[f].tolist())
            fired["bad_flag"] += int((~st["mask"][f]).sum()) if "mask" in st else int(f.numel())
            fired["at_first_step"] += int((env.episode_length_buf[f] <= 1).sum())
            fired["envs"].update(f.tolist())
        return out

    if args.no_lurch:
        env = build(16)
        names = term_names(env.termination_manager)
        assert "handover_lurch" not in names, names
        print("① 不设 LURCH 变量: 终止项 = %s (没有 handover_lurch) ✓" % names)
        return 0
    orig = microduck_mdp.handover_lurch
    microduck_mdp.handover_lurch = counting
    env = build(args.n)
    names = term_names(env.termination_manager)
    assert "handover_lurch" in names, names
    print("① 设了 LURCH 变量: 终止项 = %s ✓  (prob=%s, deg=%s)" % (names, args.prob, args.deg))
    robot = env.scene["robot"]
    servo_idx = [i for i, nm in enumerate(robot.joint_names) if not nm.startswith("passive_")]
    home = robot.data.default_joint_pos[0, servo_idx].detach().float()
    st = None                                              # _handover_action 是 set_handover_state 第一次被调用 (复位) 时才建的
    for item in args.nets.split(","):
        path = str(hg.STAND) if item == "deployed" else str((DF / item).resolve())
        stem = "deployed" if item == "deployed" else Path(item).stem
        net = hg.Net(dg.DualOnnxMLP(path, dev), home, home, dev)
        torch.manual_seed(0)
        fired.update(n=0, steps=[], bad_flag=0, at_first_step=0, envs=set())
        env.reset()
        st = env._handover_action
        flag0 = st["mask"].clone()
        assert int(flag0.sum()) > 0, "复位后没有任何 env 带交接标记"
        obs = env.observation_manager.compute(update_history=True)
        masks_hist = []
        for t in range(args.steps):
            obs, *_ = env.step(net.act(obs["actor"]))      # 这个版本的 mjlab step() 返回不止 4 个值 (其它脚本也都用 *_ 接)
            masks_hist.append(int(st["mask"].sum()))
        nh = int(flag0.sum())
        first_ep = int((flag0[torch.tensor(sorted(fired["envs"]), dtype=torch.long)]).sum()) if fired["envs"] else 0
        print("② %-10s 复位后带交接标记 %d/%d; 头 %d 步 (1.2 s) 内被 handover_lurch 终止 %d 次, 涉及 %d 个 env → 交接态起步的触发率 %.1f%%"
              % (stem, nh, args.n, args.steps, fired["n"], len(fired["envs"]), 100.0 * first_ep / nh))
        print("③ 触发时标记为假的 %d 次 (应 0); 复位后第一拍就触发的 %d 次 (应 0); 触发发生在复位后第 %s 步 (min / 中位 / max)"
              % (fired["bad_flag"], fired["at_first_step"],
                 ("%d / %d / %d" % (min(fired["steps"]), int(np.median(fired["steps"])), max(fired["steps"]))) if fired["steps"] else "—"))
        print("④ 跑的过程中带交接标记的 env 数: 开头 %d → 末尾 %d (min %d, max %d)" % (
            masks_hist[0], masks_hist[-1], min(masks_hist), max(masks_hist)))
        assert fired["bad_flag"] == 0 and fired["at_first_step"] == 0, "误伤: 终止了不是交接态起步的 env"
    print("[verify] 全部通过")
    return 0


if __name__ == "__main__":
    t0 = time.time()
    rc = main()
    print("[verify] 用时 %.0fs" % (time.time() - t0))
    sys.exit(rc)
