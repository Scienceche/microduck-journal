#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""run17s 补丁 (2026-12-14 09:05): 训练环境加"松杆交接态"起始分布 + 动作变化率惩罚可固定。可重复执行。

为什么 (证据链: decel_fall/handover_openloop_cand.py, 调试记录 2026-12-14 §8.13):
  真机上摔的松杆都发生在"躯干前倾 + 迈步中"时把鸭子交给 stand 槽; 把在役 stand 网络喂这些真机输入, 它逐帧翻转,
  所有重训候选 (run17k/m/n/q/r) 也翻转 4-8/8。训练里从没给过它这种起点 —— 站立桶是"直立 + 零速"或"后向推"
  (standing_back_vel_prob), 仿真 walk 又走得慢。所以: ① 重置时按概率把 env 放进"前倾 + 迈步中 + 带前向速度 + 带着 walk 上一拍动作"的状态;
  ② 动作变化率惩罚不再等课程爬坡, 从第 0 拍就压住翻转。
改动:
  mdp.py                       新增 set_handover_state() (放在 set_recorded_state 之后、set_random_ground_state 之前)
  microduck_standup_env_cfg.py ① 挂事件 (MICRODUCK_HANDOVER_PROB>0 才启用) ② MICRODUCK_ACTION_RATE_FIXED 把斜坡换成常数
不设这些环境变量时, 两个文件的行为与打补丁前完全相同 (其它在训的线不受影响)。
守则 §1: 落盘执行; 锚点 assert 恰好 1 次; 改前已备份 (*.bak-run17s-20261214-085442); py_compile; 打完 grep 复核。
"""
import py_compile
import sys
from pathlib import Path

T = Path(r"E:\duck_work\microduck_rl\src\mjlab_microduck\tasks")


def patch(path, marker, edits):
    s = path.read_text(encoding="utf-8")
    if marker in s:
        print("已打过, 不重复:", path.name)
        return False
    for old, new in edits:
        assert s.count(old) == 1, "%s: 锚点应恰好 1 次: %r (%d)" % (path.name, old[:50], s.count(old))
        s = s.replace(old, new)
    path.write_text(s, encoding="utf-8")
    py_compile.compile(str(path), doraise=True)
    print("已打补丁: %s (%d 处)" % (path.name, len(edits)))
    return True


MDP_FN = r'''_HANDOVER_STATE_POOL = {}


def set_handover_state(
    env: ManagerBasedRlEnv,
    env_ids: torch.Tensor,
    prob: float = 0.20,
    states_file: str = "",
    real_frac: float = 0.7,
    v_fwd_min: float = 0.10,
    v_fwd_max: float = 0.50,
    lean_fwd_max_deg: float = 10.0,
    lean_lat_max_deg: float = 4.0,
    pitch_rate_max_deg: float = 15.0,
    qd_std: float = 2.0,
    last_leg_max: float = 0.7,
    joint_noise_std: float = 0.05,
    z_min: float = 0.11,
    z_max: float = 0.12,
    asset_cfg: SceneEntityCfg = _DEFAULT_ASSET_CFG,
):
    """Reset a subset of envs into a WALK → STAND handover state (2026-12-14, run17s).

    Why: on the real robot the stick releases that ended in a fall were the ones
    where the stick was centred while the trunk was already leaning forward (3° or
    more in 6 of the 8 recorded falls) with the legs mid-stride, and the standing
    network then flip-flops its output every tick — on those exact recorded inputs,
    in the open loop (decel_fall/handover_openloop_cand.py; every retrained
    candidate so far does the same). This env never hands the policy such a start:
    the standing bucket is upright at zero velocity or with a backward shove, and
    the sim's own walk is slow. So "take over while leaning and rolling forward"
    was never trained.

    Wired AFTER set_ground_state / set_recorded_state (event order = dict order);
    overwrites only the sampled subset. Each sampled env is spawned at standing
    height with:
      joints + trunk lean   — drawn from a recorded real handover pool when one is
                              given (states_file: JSON list of {"gravity": [gx,gy,gz],
                              "joints": [14 rad], "last": [14 rad]}; yaw randomised);
                              the rest are HOME + noise with a sampled forward lean;
      root linear velocity  — forward, U(v_fwd_min, v_fwd_max) m/s along the heading;
      root angular velocity — body pitch rate, tipping forward, U(-5°, max)/s;
      joint velocities      — N(0, qd_std), clipped at 3 sigma;
      previous action       — the pool's walk action (scaled U(0.7, 1.3)), or random
                              leg actions up to last_leg_max: the observation's
                              last_action is exactly what, on the robot, the standing
                              network inherits from walk.
    Velocities are randomised rather than recorded: the blackbox that captured the
    falls has no velocity channel (20 Hz joint positions only).
    """
    if env_ids is None or len(env_ids) == 0 or prob <= 0.0:
        return
    dev = env.device
    env_ids = env_ids.to(dev, dtype=torch.long)
    take = torch.rand(len(env_ids), device=dev) < prob
    ids = env_ids[take]
    n = len(ids)
    if n == 0:
        return
    asset: Entity = env.scene[asset_cfg.name]
    servo_ids = _servo_joint_ids(env, asset)
    cols = torch.tensor([7 + j for j in servo_ids], device=dev, dtype=torch.long)
    vcols = cols - 7                      # qvel: the free joint owns 0:6, hinges follow
    ns = len(servo_ids)

    # ---- recorded pool, loaded once per process ----
    global _HANDOVER_STATE_POOL
    pool = None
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
    use_real = torch.zeros(n, dtype=torch.bool, device=dev)
    idx = None
    if pool is not None:
        use_real = torch.rand(n, device=dev) < real_frac
        nr = int(use_real.sum().item())
        idx = torch.randint(pool[0].shape[0], (nr,), device=dev)
    nr = int(use_real.sum().item())
    npar = n - nr

    # ---- gravity in the trunk frame: gx > 0 is a forward lean ----
    g = torch.zeros(n, 3, device=dev)
    if pool is not None and nr > 0:
        g[use_real] = pool[0][idx]
    if npar > 0:
        lean_fwd_max = math.radians(lean_fwd_max_deg)
        lean_lat_max = math.radians(lean_lat_max_deg)
        fwd = torch.where(
            torch.rand(npar, device=dev) < 0.7,
            torch.rand(npar, device=dev) * lean_fwd_max,
            -torch.rand(npar, device=dev) * math.radians(2.0),
        )
        lat = (torch.rand(npar, device=dev) * 2 - 1) * lean_lat_max
        gp = torch.stack([fwd.sin(), lat.sin(), torch.zeros(npar, device=dev)], dim=1)
        gp[:, 2] = -torch.sqrt((1.0 - fwd.sin() ** 2 - lat.sin() ** 2).clamp(min=0.05))
        g[~use_real] = gp

    # ---- orientation: the minimal rotation R with Rᵀ·[0,0,-1] = g, then a random yaw ----
    ang = torch.acos(torch.clamp(-g[:, 2], -1.0, 1.0))
    axis = torch.cross(g, torch.stack([g.new_zeros(n), g.new_zeros(n), g.new_full((n,), -1.0)], dim=1), dim=1)
    s = axis.norm(dim=1)
    q = torch.zeros(n, 4, device=dev)
    q[:, 0] = torch.cos(ang * 0.5)
    ok = s >= 1e-9
    q[ok, 1:] = (axis[ok] / s[ok].unsqueeze(1)) * torch.sin(ang[ok] * 0.5).unsqueeze(1)
    yaw = torch.rand(n, device=dev) * 2 * math.pi - math.pi
    qy = torch.stack([torch.cos(yaw * 0.5), torch.zeros(n, device=dev), torch.zeros(n, device=dev), torch.sin(yaw * 0.5)], dim=1)
    w1, x1, y1, z1 = q[:, 0], q[:, 1], q[:, 2], q[:, 3]
    w2, x2, y2, z2 = qy[:, 0], qy[:, 1], qy[:, 2], qy[:, 3]
    q = torch.stack([w1 * w2 - x1 * x2 - y1 * y2 - z1 * z2,
                     w1 * x2 + x1 * w2 + y1 * z2 - z1 * y2,
                     w1 * y2 - x1 * z2 + y1 * w2 + z1 * x2,
                     w1 * z2 + x1 * y2 - y1 * x2 + z1 * w2], dim=1)
    q = q / q.norm(dim=1, keepdim=True).clamp(min=1e-9)

    # ---- joints and the fed-back previous action ----
    home = asset.data.default_joint_pos[0, servo_ids].to(torch.float32)
    jt = home.unsqueeze(0) + torch.randn(n, ns, device=dev) * joint_noise_std
    act = torch.zeros(n, ns, device=dev)
    leg = torch.tensor([0, 1, 2, 3, 4, 9, 10, 11, 12, 13], device=dev, dtype=torch.long)
    if pool is not None and nr > 0:
        jt[use_real] = pool[1][idx] + torch.randn(nr, pool[1].shape[1], device=dev) * joint_noise_std
        act[use_real] = pool[2][idx] * (0.7 + 0.6 * torch.rand(nr, 1, device=dev))
    if npar > 0:
        rnd = (torch.rand(npar, len(leg), device=dev) * 2 - 1) * last_leg_max
        a_par = act[~use_real].clone()
        a_par[:, leg] = rnd
        act[~use_real] = a_par
    lim = getattr(asset.data, "soft_joint_pos_limits", None)
    if lim is not None:
        lim = lim[0, servo_ids].to(torch.float32)
        jt = torch.maximum(torch.minimum(jt, lim[:, 1] - 0.02), lim[:, 0] + 0.02)
    else:
        jt = torch.clamp(jt, -1.5, 1.5)

    # ---- root pose and velocity ----
    z = torch.rand(n, device=dev) * (z_max - z_min) + z_min
    env.sim.data.qpos[ids, 2] = z + _env_origin_z(env, ids)
    env.sim.data.qpos[ids, 3:7] = q
    one = torch.stack([torch.ones(n, device=dev), torch.zeros(n, device=dev), torch.zeros(n, device=dev)], dim=1)
    fwd_w = quat_apply(q, one)                       # heading = body x̂ in world
    fwd_xy = fwd_w[:, :2] / fwd_w[:, :2].norm(dim=1, keepdim=True).clamp(min=1e-6)
    v = torch.rand(n, device=dev) * (v_fwd_max - v_fwd_min) + v_fwd_min
    env.sim.data.qvel[ids, 0:2] = fwd_xy * v.unsqueeze(1)
    env.sim.data.qvel[ids, 2] = 0.0
    rate = torch.deg2rad(torch.rand(n, device=dev) * (pitch_rate_max_deg + 5.0) - 5.0)
    om_b = torch.stack([torch.zeros(n, device=dev), rate, torch.zeros(n, device=dev)], dim=1)
    env.sim.data.qvel[ids, 3:6] = quat_apply(q, om_b)    # body pitch rate → world
    qd = (torch.randn(n, ns, device=dev) * qd_std).clamp(-3 * qd_std, 3 * qd_std)
    env.sim.data.qvel[ids.unsqueeze(1), vcols.unsqueeze(0)] = qd
    env.sim.data.qpos[ids.unsqueeze(1), cols.unsqueeze(0)] = jt
    # The observation's last_action is the action manager's buffer — the same slot
    # walk's raw output occupies on the robot at the instant of the handover.
    env.action_manager._action[ids] = act.to(env.action_manager._action.dtype)


'''

CFG_EVENT = r'''    # 2026-12-14 run17s: "松杆交接态"起始分布 (证据链: decel_fall/handover_openloop_cand.py, 调试记录 §8.13)。
    # 真机上摔的松杆都发生在"躯干前倾 + 迈步中"时交接; 站立网络对这种输入逐帧翻转, 而训练里从没给过它这种起点
    # (站立桶是直立零速或后向推)。MICRODUCK_HANDOVER_PROB=<0..1> 才启用; MICRODUCK_HANDOVER_STATES 指向真机交接状态池
    # (make_handover_states.py: 真机松杆那一拍的 关节角 + 重力 + walk 上一拍动作)。
    # 挂在 set_ground_state / set_recorded_state 之后 (事件按 dict 顺序执行, 只覆写采样子集)。不设时完全不生效。
    _handover_prob = float(os.environ.get("MICRODUCK_HANDOVER_PROB", "0") or 0)
    if _handover_prob > 0:
        _ev = os.environ
        _hv = (float(_ev.get("MICRODUCK_HANDOVER_VMIN", "0.10")), float(_ev.get("MICRODUCK_HANDOVER_VMAX", "0.50")))
        _hl = float(_ev.get("MICRODUCK_HANDOVER_LEAN", "10"))
        _hr = float(_ev.get("MICRODUCK_HANDOVER_RATE", "15"))
        _hq = float(_ev.get("MICRODUCK_HANDOVER_QDSTD", "2.0"))
        cfg.events["set_handover_state"] = EventTermCfg(
            func=microduck_mdp.set_handover_state,
            mode="reset",
            params={
                "prob": _handover_prob,
                "states_file": _ev.get("MICRODUCK_HANDOVER_STATES", ""),
                "real_frac": float(_ev.get("MICRODUCK_HANDOVER_REAL_FRAC", "0.7")),
                "v_fwd_min": _hv[0],
                "v_fwd_max": _hv[1],
                "lean_fwd_max_deg": _hl,
                "pitch_rate_max_deg": _hr,
                "qd_std": _hq,
                "last_leg_max": float(_ev.get("MICRODUCK_HANDOVER_LAST", "0.7")),
            },
        )
        print("[mdp] run17s: set_handover_state active, prob=%g states=%s v=[%g,%g] lean<=%g deg rate<=%g deg/s qd_std=%g" % (
            _handover_prob, _ev.get("MICRODUCK_HANDOVER_STATES", ""), _hv[0], _hv[1], _hl, _hr, _hq))
'''

CFG_RATE = r'''    # 2026-12-14 run17s: 动作变化率惩罚从第 0 拍就压住 (证据链同上: 翻转 = 逐拍大幅变号)。
    # MICRODUCK_ACTION_RATE_FIXED="-0.6": 把上面的 -0.1→-1.0 斜坡换成常数; 不设则与以前完全相同。
    _arf = os.environ.get("MICRODUCK_ACTION_RATE_FIXED", "")
    if _arf:
        _w = float(_arf)
        cfg.curriculum["action_rate_weight"].params["weight_stages"] = [{"step": 0, "weight": _w}]
        cfg.rewards["action_rate_l2"].weight = _w
        print("[mdp] run17s: action_rate_l2 weight fixed at %g from step 0 (curriculum ramp replaced)" % _w)
'''


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    patch(T / "mdp.py", "def set_handover_state(",
          [("\n\ndef set_random_ground_state(\n", "\n\n" + MDP_FN + "def set_random_ground_state(\n")])
    stuck_end = '        _stuck_states, os.environ.get("MICRODUCK_STUCK_PROB", "0.30")))\n'
    rate_end = '                {"step": 1500 * 24,  "weight": -1.0},\n            ],\n        },\n    )\n'
    patch(T / "microduck_standup_env_cfg.py", "MICRODUCK_HANDOVER_PROB",
          [(stuck_end, stuck_end + CFG_EVENT),
           (rate_end, rate_end + CFG_RATE)])
    for name, keys in (("mdp.py", ("def set_handover_state(", "_HANDOVER_STATE_POOL", "env.action_manager._action[ids]")),
                       ("microduck_standup_env_cfg.py", ("MICRODUCK_HANDOVER_PROB", "MICRODUCK_ACTION_RATE_FIXED", "[mdp] run17s: set_handover_state active"))):
        t = (T / name).read_text(encoding="utf-8")
        for k in keys:
            assert k in t, (name, k)
        print("复核通过: %s" % name)


if __name__ == "__main__":
    main()
