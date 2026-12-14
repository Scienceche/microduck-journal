#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""run17s 环境补丁第二版 (2026-12-14 09:20): 修 set_handover_state 的两处错 + 按真机实测定速度分布。在 patch_run17s_env.py 之后执行。可重复执行。

第一版自检没过 (decel_fall/verify_handover_reset.py 输出 + debug_handover_reset.py 逐步记录), 原因:
  ① qvel 槽位算错: 这个模型每个舵机关节后面跟一个 passive_*backlash 铰链 (1自由度), 根是自由关节 —— qpos 占 7、qvel 占 6,
     所以第 j 个铰链的 qvel 槽 = qpos 槽 - 1; 第一版写成 -7, 把 N(0,2) rad/s 的关节速度盖到了根的 6 个速度槽上
     (交接态 env 一出生根速度就是 ±2 m/s 乱数; 之前那份"在役策略从交接态出发摔 42%"的基线因此作废)。
  ② 上一拍动作被冲掉: mjlab 的 reset() 先跑 reset 事件, 之后 action_manager.reset() 把 _action/_prev_action 清 0
     (ManagerBasedRlEnv._reset_idx) —— 事件里直接写没用。改成: 事件把动作存到 env 上, 给 action_manager.reset 套一层,
     清 0 之后再把交接动作写回去 (观测 last_action 读的就是 _action)。
按真机实测定的分布 (判据先校准; handover_qd_stats.py / handover_rate_stats.py / handover_pool_calib.py):
  ③ 关节速度: 真机交接那一拍腿部约 1 rad/s rms (差商估, 噪声底 rms 0.93) → 池里每条带实测值, 乘 U(0.8,1.25); 参数化的 N(0,1)。
  ④ 根角速度: 摔的 8 次前倾变化率中位 +17°/s (没摔 -5°/s) → 池里带实测值; 参数化的俯仰 U(-25,30)、横滚 ±30 °/s。
  ⑤ 出生高度: 每条姿态"最低的脚正好触地"的根高 (正运动学算, 0.111–0.119 m), ±3 mm。
  ⑥ 根线速度: 走线指令上限 0.4 m/s → U(0.05, 0.60) m/s (第一版 0.10–0.50)。
守则 §1: 落盘执行; 锚点 assert 恰好 1 次; 改前备份; py_compile; 打完 grep 复核。
"""
import py_compile
import shutil
import sys
from datetime import datetime
from pathlib import Path

T = Path(r"E:\duck_work\microduck_rl\src\mjlab_microduck\tasks")
TAG = "run17s2"


def patch(path, marker, edits):
    s = path.read_text(encoding="utf-8")
    if marker in s:
        print("已打过, 不重复:", path.name)
        return False
    for old, new in edits:
        assert s.count(old) == 1, "%s: 锚点应恰好 1 次: %r (%d)" % (path.name, old[:60], s.count(old))
        s = s.replace(old, new)
    bak = path.with_name(path.name + ".bak-%s-%s" % (TAG, datetime.now().strftime("%Y%m%d-%H%M%S")))
    shutil.copy2(path, bak)
    path.write_text(s, encoding="utf-8")
    py_compile.compile(str(path), doraise=True)
    print("已打补丁: %s (%d 处; 备份 %s)" % (path.name, len(edits), bak.name))
    return True


MDP_EDITS = [
    # ---- 1. 默认值 ----
    ('''    v_fwd_min: float = 0.10,
    v_fwd_max: float = 0.50,
''', '''    v_fwd_min: float = 0.05,
    v_fwd_max: float = 0.60,
'''),
    ('''    pitch_rate_max_deg: float = 15.0,
''', '''    pitch_rate_min_deg: float = -25.0,
    pitch_rate_max_deg: float = 30.0,
    roll_rate_max_deg: float = 30.0,
'''),
    ('''    qd_std: float = 2.0,
''', '''    qd_std: float = 1.0,
'''),
    # ---- 2. 文档 ----
    ('''      root linear velocity  — forward, U(v_fwd_min, v_fwd_max) m/s along the heading;
      root angular velocity — body pitch rate, tipping forward, U(-5°, max)/s;
      joint velocities      — N(0, qd_std), clipped at 3 sigma;
      previous action       — the pool's walk action (scaled U(0.7, 1.3)), or random
                              leg actions up to last_leg_max: the observation's
                              last_action is exactly what, on the robot, the standing
                              network inherits from walk.
    Velocities are randomised rather than recorded: the blackbox that captured the
    falls has no velocity channel (20 Hz joint positions only).
''', '''      root linear velocity  — forward, U(v_fwd_min, v_fwd_max) m/s along the heading
                              (the walk command tops out at 0.4 m/s);
      root angular velocity — pool entries: the recorded trunk lean rates (central
                              difference of asin(gx), asin(gy) over the neighbouring
                              20 Hz frames), scaled U(0.8, 1.25); otherwise pitch
                              U(pitch_rate_min_deg, pitch_rate_max_deg), roll ±roll_
                              rate_max_deg (all °/s; +pitch = tipping further forward,
                              roll = -d(asin gy)/dt because gy > 0 is a lean to -y);
      joint velocities      — pool entries: the recorded estimate (legs ≈ 1 rad/s rms),
                              scaled U(0.8, 1.25); otherwise N(0, qd_std), clipped at 3 sigma;
      spawn height          — pool entries with a "z": the root height at which the
                              lower foot just touches the ground (forward kinematics),
                              ±3 mm; otherwise U(z_min, z_max).
    The pool file carries the estimates (make_handover_states.py, handover_pool_calib.py):
    the blackbox that captured the falls has no velocity channel, so they are central
    differences of 20 Hz joint positions — fine as a distribution, not as ground truth.
    The root linear speed is the one thing that is simply randomised.

    Previous action: mjlab's reset() runs the reset events first and THEN
    ManagerBasedRlEnv._reset_idx calls action_manager.reset(), which zeroes
    _action/_prev_action — so the handover action is stashed on the env and written
    back from a wrapper around action_manager.reset (decel_fall/debug_handover_reset.py).

    qvel slot of a hinge = its qpos slot minus one (the free joint takes 7 qpos but
    6 qvel; every passive_* joint here is a 1-dof hinge). The first version used
    col - 7 and wrote the joint velocities over the root's own 6 slots: the handover
    envs started at N(0, 2) root velocities. Caught by the verify script, 2026-12-14.
'''),
    # ---- 3. 池: 带上 qd / 倾角变化率 / 高度; 文件改了要重读 ----
    ('''    pool = None
    if states_file:
        if states_file not in _HANDOVER_STATE_POOL:
            import json as _json
            from pathlib import Path as _Path     # mdp.py module level has no Path import
            entries = _json.loads(_Path(states_file).read_text(encoding="utf-8"))
            g = torch.tensor([e["gravity"] for e in entries], dtype=torch.float32, device=dev)
            g = g / g.norm(dim=1, keepdim=True).clamp(min=1e-9)
            j = torch.tensor([e["joints"] for e in entries], dtype=torch.float32, device=dev)
            a = torch.tensor([e["last"] for e in entries], dtype=torch.float32, device=dev)
            _HANDOVER_STATE_POOL[states_file] = (g, j, a)
        pool = _HANDOVER_STATE_POOL[states_file]
''', '''    pool = None
    if states_file:
        import os as _os
        key = "%s|%d" % (states_file, int(_os.path.getmtime(states_file)))   # file regenerated → reload
        if key not in _HANDOVER_STATE_POOL:
            import json as _json
            from pathlib import Path as _Path     # mdp.py module level has no Path import
            entries = _json.loads(_Path(states_file).read_text(encoding="utf-8"))
            g = torch.tensor([e["gravity"] for e in entries], dtype=torch.float32, device=dev)
            g = g / g.norm(dim=1, keepdim=True).clamp(min=1e-9)
            j = torch.tensor([e["joints"] for e in entries], dtype=torch.float32, device=dev)
            a = torch.tensor([e["last"] for e in entries], dtype=torch.float32, device=dev)
            d = (torch.tensor([e["qd"] for e in entries], dtype=torch.float32, device=dev)
                 if all("qd" in e for e in entries) else torch.zeros_like(a))
            r = (torch.tensor([[e["rate_fwd"], e["rate_lat"]] for e in entries], dtype=torch.float32, device=dev)
                 if all("rate_fwd" in e for e in entries) else torch.zeros(len(entries), 2, device=dev))
            z = (torch.tensor([e["z"] for e in entries], dtype=torch.float32, device=dev)
                 if all("z" in e for e in entries) else torch.full((len(entries),), float("nan"), device=dev))
            _HANDOVER_STATE_POOL[key] = (g, j, a, d, r, z)
        pool = _HANDOVER_STATE_POOL[key]
'''),
    # ---- 4. 去掉重复的 nr ----
    ('''        idx = torch.randint(pool[0].shape[0], (nr,), device=dev)
    nr = int(use_real.sum().item())
''', '''        idx = torch.randint(pool[0].shape[0], (nr,), device=dev)
'''),
    # ---- 5. 根位姿和速度 ----
    ('''    z = torch.rand(n, device=dev) * (z_max - z_min) + z_min
''', '''    z = torch.rand(n, device=dev) * (z_max - z_min) + z_min
    if pool is not None and nr > 0 and bool(torch.isfinite(pool[5]).all()):
        # recorded pose: the root height at which the lower foot just touches the ground
        z[use_real] = pool[5][idx] + (torch.rand(nr, device=dev) * 2 - 1) * 0.003
'''),
    ('''    rate = torch.deg2rad(torch.rand(n, device=dev) * (pitch_rate_max_deg + 5.0) - 5.0)
    om_b = torch.stack([torch.zeros(n, device=dev), rate, torch.zeros(n, device=dev)], dim=1)
    env.sim.data.qvel[ids, 3:6] = quat_apply(q, om_b)    # body pitch rate → world
    qd = (torch.randn(n, ns, device=dev) * qd_std).clamp(-3 * qd_std, 3 * qd_std)
''', '''    rate = torch.deg2rad(torch.rand(n, device=dev) * (pitch_rate_max_deg - pitch_rate_min_deg) + pitch_rate_min_deg)
    roll = torch.deg2rad((torch.rand(n, device=dev) * 2 - 1) * roll_rate_max_deg)
    qd = (torch.randn(n, ns, device=dev) * qd_std).clamp(-3 * qd_std, 3 * qd_std)
    if pool is not None and nr > 0:
        sc = 0.8 + 0.45 * torch.rand(nr, 1, device=dev)
        rate[use_real] = torch.deg2rad(pool[4][idx, 0] * sc[:, 0])
        roll[use_real] = -torch.deg2rad(pool[4][idx, 1] * sc[:, 0])
        qd[use_real] = pool[3][idx] * sc
    om_b = torch.stack([roll, rate, torch.zeros(n, device=dev)], dim=1)
    env.sim.data.qvel[ids, 3:6] = quat_apply(q, om_b)    # body rates → world
'''),
    # ---- 6. qvel 槽位 ----
    ('''    vcols = cols - 7                      # qvel: the free joint owns 0:6, hinges follow
''', '''    vcols = cols - 1                      # qvel: free joint = 7 qpos / 6 qvel → hinge slot = qpos slot - 1
    _nv, _nq = env.sim.data.qvel.shape[1], env.sim.data.qpos.shape[1]
    assert _nv == _nq - 1 and _nv == 6 + len(asset.joint_names), (
        "qvel layout changed (non-hinge joints?): nv=%d nq=%d" % (_nv, _nq))
'''),
    # ---- 7. 上一拍动作: 钩住 action_manager.reset ----
    ('''    # The observation's last_action is the action manager's buffer — the same slot
    # walk's raw output occupies on the robot at the instant of the handover.
    env.action_manager._action[ids] = act.to(env.action_manager._action.dtype)
''', '''    # The observation's last_action is the action manager's buffer — the same slot
    # walk's raw output occupies on the robot at the instant of the handover. But
    # reset() zeroes that buffer AFTER the reset events, so stash and write back from
    # a wrapper around action_manager.reset (see docstring).
    am = env.action_manager
    assert am._action.shape[1] == ns, (tuple(am._action.shape), ns)
    st = env.__dict__.setdefault("_handover_action", {})
    if not st:
        st["act"] = torch.zeros_like(am._action)
        st["mask"] = torch.zeros(env.num_envs, dtype=torch.bool, device=dev)

        def _reset_with_handover(env_ids=None, _orig=am.reset, _am=am, _st=st):
            out = _orig(env_ids=env_ids)
            m = _st["mask"]
            _am._action[m] = _st["act"][m]
            _am._prev_action[m] = _st["act"][m]
            _am._prev_prev_action[m] = _st["act"][m]
            return out

        am.reset = _reset_with_handover
    st["mask"][env_ids] = False           # their buffers are about to be zeroed anyway
    st["mask"][ids] = True
    st["act"][ids] = act.to(st["act"].dtype)
'''),
]

CFG_EDITS = [
    ('''        _hr = float(_ev.get("MICRODUCK_HANDOVER_RATE", "15"))
''', '''        _hr = float(_ev.get("MICRODUCK_HANDOVER_RATE", "30"))     # 2026-12-14: 15 → 30 (真机交接帧前倾变化率 p95 = +30 °/s)
'''),
    ('''        _hv = (float(_ev.get("MICRODUCK_HANDOVER_VMIN", "0.10")), float(_ev.get("MICRODUCK_HANDOVER_VMAX", "0.50")))
''', '''        _hv = (float(_ev.get("MICRODUCK_HANDOVER_VMIN", "0.05")), float(_ev.get("MICRODUCK_HANDOVER_VMAX", "0.60")))
'''),
    ('''        _hq = float(_ev.get("MICRODUCK_HANDOVER_QDSTD", "2.0"))
''', '''        _hq = float(_ev.get("MICRODUCK_HANDOVER_QDSTD", "1.0"))
        _hrmin = float(_ev.get("MICRODUCK_HANDOVER_RMIN", "-25"))
        _hrroll = float(_ev.get("MICRODUCK_HANDOVER_RROLL", "30"))
'''),
    ('''                "pitch_rate_max_deg": _hr,
''', '''                "pitch_rate_max_deg": _hr,
                "pitch_rate_min_deg": _hrmin,
                "roll_rate_max_deg": _hrroll,
'''),
    ('''        print("[mdp] run17s: set_handover_state active, prob=%g states=%s v=[%g,%g] lean<=%g deg rate<=%g deg/s qd_std=%g" % (
            _handover_prob, _ev.get("MICRODUCK_HANDOVER_STATES", ""), _hv[0], _hv[1], _hl, _hr, _hq))
''', '''        print("[mdp] run17s: set_handover_state active, prob=%g states=%s v=[%g,%g] lean<=%g deg pitch_rate=[%g,%g] roll_rate<=%g deg/s qd_std=%g" % (
            _handover_prob, _ev.get("MICRODUCK_HANDOVER_STATES", ""), _hv[0], _hv[1], _hl, _hrmin, _hr, _hrroll, _hq))
'''),
]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    patch(T / "mdp.py", "am.reset = _reset_with_handover", MDP_EDITS)
    patch(T / "microduck_standup_env_cfg.py", "MICRODUCK_HANDOVER_RMIN", CFG_EDITS)
    for name, keys in (("mdp.py", ("am.reset = _reset_with_handover", "vcols = cols - 1", "_HANDOVER_STATE_POOL[key] = (g, j, a, d, r, z)",
                                   "st[\"mask\"][ids] = True")),
                       ("microduck_standup_env_cfg.py", ("MICRODUCK_HANDOVER_RMIN", "MICRODUCK_HANDOVER_RROLL", '"0.05"', "pitch_rate_min_deg"))):
        t = (T / name).read_text(encoding="utf-8")
        for k in keys:
            assert k in t, (name, k)
        print("复核通过: %s" % name)


if __name__ == "__main__":
    main()
