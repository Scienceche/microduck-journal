#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""训练任务补丁 run17u (2026-12-14 18:07): "松杆交接态起步的 env, 复位后 2 s 内躯干倾角 > 30° 就终止"。可重复执行; 不设环境变量时行为与以前完全相同。

为什么 (证据链: 调试记录 2026-12-14 §8.20; decel_fall/real_tilt_after.txt, handover_tilt_trace_base.log, handover_lurch_pose_base.log):
  - 真机 104 次松杆里, 交接后躯干倾角超过 30° 的 13 次全部摔了, 没有一次救回来; 没摔的 91 次最大倾角都 ≤ 28°。
  - 仿真判摔要"倾角 >45° 持续 0.5 s"。"迈一大步、躯干栽过 45°、零点几秒内拉回来"因此算没摔 —— 在役件 10% 的交接这么干 (≈ 真机摔率 8–12%),
    带增益 / 延迟随机化训出来的 r17q / run17t 一脉是 22–48% (仿真判摔率 0–1.6%)。奖励函数里没有一项专门罚它: 站立类奖励在栽的那十几拍归零,
    比真摔一次 (之后几秒都没奖励) 便宜一个数量级 → 策略学会用"栽一下"代替"站稳"。
  - 做法: 把"栽一下"在训练里当成摔 —— 交接态起步的 env 2 s 内倾角 >30° 直接终止 (与真机一致)。只动交接态起步的 env, 起身训练不受影响。
改三处:
  ① mdp.set_handover_state: 这一批要重置的 env 先清交接标记。原来只在采到交接态时才清 (函数结尾), 这批一个都没采到就提前返回,
     上一回合从交接态起步的 env 带着旧标记进新回合 → 会被新终止条件误伤 (也会把旧的上一拍动作写回去)。
  ② mdp.handover_lurch: 新终止函数。
  ③ env cfg: MICRODUCK_HANDOVER_LURCH_DEG=<度> (可选 MICRODUCK_HANDOVER_LURCH_WINDOW=<秒, 默认 2>) 且交接态重置开着时才挂上;
     启动时打印 "[mdp] run17u: handover_lurch termination active ..." (守则 §5 的启动证据)。
评测脚本建环境时都不设这个变量 → 不受影响 (它们本来也会把终止条件弹掉)。训练日志里每次迭代会多一行 Episode_Termination/handover_lurch = 栽一下的比例。
"""
import py_compile
import shutil
import sys
from datetime import datetime
from pathlib import Path

RL = Path(r"E:\duck_work\microduck_rl\src\mjlab_microduck\tasks")
MDP = RL / "mdp.py"
CFG = RL / "microduck_standup_env_cfg.py"

# ---- ① set_handover_state: 先清标记 ----
A1_OLD = ('    envs started at N(0, 2) root velocities. Caught by the verify script, 2026-12-14.\n'
          '    """\n'
          '    if env_ids is None or len(env_ids) == 0 or prob <= 0.0:\n'
          '        return\n'
          '    dev = env.device\n'
          '    env_ids = env_ids.to(dev, dtype=torch.long)\n')
A1_NEW = A1_OLD + (
    '    # 2026-12-14 run17u: 先把"这一批要重置的 env"的交接标记清掉。原来只在采到交接态时才清 (函数结尾), 这批一个都没采到时\n'
    '    # 提前返回, 上一回合从交接态起步的 env 会带着旧标记进入新回合 —— handover_lurch 终止条件会把它当成交接态处理。\n'
    '    _st0 = env.__dict__.get("_handover_action")\n'
    '    if _st0:\n'
    '        _st0["mask"][env_ids] = False\n')

# ---- ② 新终止函数 (插在 set_random_ground_state 之前) ----
A2_OLD = 'def set_random_ground_state(\n    env: ManagerBasedRlEnv,\n    env_ids: torch.Tensor,\n    asset_cfg: SceneEntityCfg = _DEFAULT_ASSET_CFG,\n    face_down_prob: float = 0.4,\n'
A2_NEW = '''def handover_lurch(
    env: ManagerBasedRlEnv,
    tilt_deg: float = 30.0,
    window_s: float = 2.0,
    asset_cfg: SceneEntityCfg = _DEFAULT_ASSET_CFG,
) -> torch.Tensor:
    """Terminate HANDOVER-reset envs whose trunk tilt exceeds `tilt_deg` within `window_s` of the reset (run17u, 2026-12-14).

    Why: on the real robot a release that pitched the trunk past 30 deg never came back (13 of 13
    recorded releases, decel_fall/real_tilt_after.py), but in this env the stumble-and-catch move —
    one long step with the trunk past 45 deg for a few tenths of a second — scores as "not fallen"
    (the eval's fall metric needs 45 deg sustained 0.5 s). Policies trained with gain / delay
    randomisation (r17q, run17t) learned exactly that move: 22-48% of handovers lurch past 45 deg
    at a 0-1.6% "fall" rate. Treat the lurch as the fall it is on the robot.

    Only envs whose CURRENT episode started from set_handover_state are affected (the mask that
    event keeps on env._handover_action); ground / standing resets are untouched, so get-up
    training is not interfered with. Wired only when MICRODUCK_HANDOVER_LURCH_DEG is set.
    """
    st = env.__dict__.get("_handover_action")
    if not st:
        return torch.zeros(env.num_envs, dtype=torch.bool, device=env.device)
    asset: Entity = env.scene[asset_cfg.name]
    g = asset.data.projected_gravity_b
    tilt = torch.rad2deg(torch.acos((-g[:, 2]).clamp(-1.0, 1.0)))
    age = env.episode_length_buf * env.step_dt
    return st["mask"] & (age <= window_s) & (tilt > tilt_deg)


''' + A2_OLD

# ---- ③ env cfg: 环境变量开关 ----
A3_OLD = ('        print("[mdp] run17s: set_handover_state active, prob=%g states=%s v=[%g,%g] lean<=%g deg pitch_rate=[%g,%g] roll_rate<=%g deg/s qd_std=%g" % (\n'
          '            _handover_prob, _ev.get("MICRODUCK_HANDOVER_STATES", ""), _hv[0], _hv[1], _hl, _hrmin, _hr, _hrroll, _hq))\n')
A3_NEW = A3_OLD + (
    '        # 2026-12-14 run17u: 交接态起步的 env 在复位后 window 秒内躯干倾角超过 tilt_deg 就终止 ("栽一下 = 摔")。\n'
    '        # 依据: 真机 104 次松杆里交接后倾角超过 30° 的 13 次全摔、无一救回 (decel_fall/real_tilt_after.py); 仿真判摔要 45° 持续 0.5 s,\n'
    '        # "迈一大步、躯干栽过 45° 再拉回来"因此算没摔 —— r17q / run17t 一脉 22–48% 的交接是这么"没摔"的 (handover_lurch_pose.py)。\n'
    '        # 不设 MICRODUCK_HANDOVER_LURCH_DEG 时完全不生效 (评测脚本建的环境都不设)。\n'
    '        _lurch = os.environ.get("MICRODUCK_HANDOVER_LURCH_DEG", "")\n'
    '        if _lurch:\n'
    '            _lw = float(os.environ.get("MICRODUCK_HANDOVER_LURCH_WINDOW", "2.0"))\n'
    '            cfg.terminations["handover_lurch"] = TerminationTermCfg(\n'
    '                func=microduck_mdp.handover_lurch,\n'
    '                time_out=False,\n'
    '                params={"tilt_deg": float(_lurch), "window_s": _lw},\n'
    '            )\n'
    '            print("[mdp] run17u: handover_lurch termination active: handover-reset envs terminate when trunk tilt > %g deg within %g s of reset"\n'
    '                  % (float(_lurch), _lw))\n')


def patch(p, edits):
    s = p.read_text(encoding="utf-8")
    for old, new in edits:
        # 2026-12-14 18:10: 新串 = 旧串 + 插入, 所以打完之后旧串仍在; 必须先看新串 —— 只看旧串会把它判成没打过 (已发生: 第二次运行重复插入)
        if new in s:
            continue
        assert old in s, "%s: 锚点找不到: %r" % (p.name, old[:60])
    todo = [(o, n) for o, n in edits if n not in s and o in s]
    if not todo:
        print("已打过, 不重复: %s" % p.name)
        return
    for old, new in todo:
        assert s.count(old) == 1, (p.name, old[:40], s.count(old))
        s = s.replace(old, new)
    for _o, n in edits:
        assert s.count(n) == 1, (p.name, "新串应恰好一次", s.count(n))
    bak = p.with_name(p.name + ".bak-run17u-" + datetime.now().strftime("%Y%m%d-%H%M%S"))
    shutil.copy2(p, bak)
    p.write_text(s, encoding="utf-8")
    py_compile.compile(str(p), doraise=True)
    t = p.read_text(encoding="utf-8")
    for _o, n in edits:
        assert t.count(n) == 1
    print("已打补丁: %s (备份 %s; %d 处)" % (p, bak.name, len(todo)))


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    patch(MDP, [(A1_OLD, A1_NEW), (A2_OLD, A2_NEW)])
    patch(CFG, [(A3_OLD, A3_NEW)])
    m, c = MDP.read_text(encoding="utf-8"), CFG.read_text(encoding="utf-8")
    assert m.index("def set_handover_state(") < m.index("def handover_lurch(") < m.index("def set_random_ground_state(")
    assert m.count('_st0["mask"][env_ids] = False') == 1 and m.index('_st0["mask"][env_ids] = False') < m.index("take = torch.rand(len(env_ids), device=dev) < prob", m.index("def set_handover_state("))
    assert c.index("set_handover_state active") < c.index('cfg.terminations["handover_lurch"] = TerminationTermCfg(') < c.index('print("[mdp] run17u: handover_lurch termination active')
    print("回读核对通过")


if __name__ == "__main__":
    main()
