#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""run16 卡头微调补丁(干净版, 2026-12-01): mdp.py 加 set_recorded_state + env cfg 挂接。

  1. mdp.py 新增 set_recorded_state(env, env_ids, states_file, prob, z_min, z_max,
     joint_noise_std): 以 prob 概率把 reset 的 env 覆写为录制状态(重力->四元数 wxyz,
     随机 yaw, z 小带, 关节=同帧录制值+噪声)。写法沿用 set_random_ground_state 的
     qpos 槽位与 _servo_joint_ids 关节写法。挂在 set_ground_state 之后, 只覆写子集。
  2. microduck_standup_env_cfg.py: set_ground_state 挂接后, 若设了环境变量
     MICRODUCK_STUCK_STATES(状态池文件路径), 则挂上该事件; 不设=零改动。
每处替换 assert 命中, 写完读回复核。两个文件均为 LF。
"""
from pathlib import Path

MDP = Path(r"C:\duck_work\microduck_rl\src\mjlab_microduck\tasks\mdp.py")
CFG = Path(r"C:\duck_work\microduck_rl\src\mjlab_microduck\tasks\microduck_standup_env_cfg.py")

# ================================================================ mdp.py
# 该文件实测整文件 CRLF(7795/7795) —— 读入统一按 LF 处理, 落盘时还原原风格。
raw = MDP.read_bytes().decode("utf-8")
NL_M = "\r\n" if "\r\n" in raw[:2000] else "\n"
src = raw.replace("\r\n", "\n")
orig = src

ANCHOR = "def set_random_ground_state(\n    env: ManagerBasedRlEnv,"
assert src.count(ANCHOR) == 1, "set_random_ground_state 锚点不唯一"

NEW_FN = '''def set_recorded_state(
    env: ManagerBasedRlEnv,
    env_ids: torch.Tensor,
    states_file: str = "",
    prob: float = 0.30,
    z_min: float = 0.08,
    z_max: float = 0.14,
    joint_noise_std: float = 0.03,
    asset_cfg: SceneEntityCfg = _DEFAULT_ASSET_CFG,
):
    """Reset a random subset of envs into RECORDED real-robot states (2026-12-01, run16).

    Fine-tuning fix for the "head-stuck" failure mode: the real duck, with the
    trunk pitched ~50° forward and the head pressed to the floor, battled its
    way out for up to 9+ s (new policy) or indefinitely (old policy). Those
    half-bowed states are NOT among the discrete set_ground_state buckets
    (face-down/face-up/sit/stand/bridge) — the policy only ever PASSED THROUGH
    them mid-rise, so escaping them was never directly trained. This event
    samples reset starts from recorded frames of the real robot in exactly
    those states (25Hz recorder: servo joints + trunk-frame gravity), making
    "escape from head-down" a trained skill instead of a lucky pass-through.

    states_file: JSON list of {"gravity": [gx,gy,gz], "joints": [14 rad in
    training servo order]}. Trunk quaternion = the minimal rotation R with
    R^T·[0,0,-1] = gravity (yaw is unconstrained by gravity → random yaw, like
    every other bucket). Recorded root height is unknown, so spawn in a small
    z band just above the ground (bridge-bucket style) and let it settle.

    MUST be wired AFTER set_ground_state (event order = dict order): this event
    overwrites only the sampled subset; the rest keep their bucket states.
    """
    if env_ids is None or len(env_ids) == 0 or not states_file or prob <= 0.0:
        return
    env_ids = env_ids.to(env.device, dtype=torch.int)
    num = len(env_ids)

    # ---- load the pool once per process; gravity and joints stay ROW-ALIGNED ----
    global _RECORDED_STATE_POOL
    if "_RECORDED_STATE_POOL" not in globals():
        _RECORDED_STATE_POOL = {}
    if states_file not in _RECORDED_STATE_POOL:
        import json as _json
        entries = _json.loads(Path(states_file).read_text(encoding="utf-8"))
        g = torch.tensor([e["gravity"] for e in entries],
                         dtype=torch.float32, device=env.device)
        j = torch.tensor([e["joints"] for e in entries],
                         dtype=torch.float32, device=env.device)
        g = g / g.norm(dim=1, keepdim=True).clamp(min=1e-9)
        _RECORDED_STATE_POOL[states_file] = (g, j)
    pool_g, pool_j = _RECORDED_STATE_POOL[states_file]
    n_pool = pool_g.shape[0]
    if n_pool == 0:
        return

    # ---- which envs get a recorded state ----
    take = torch.rand(num, device=env.device) < prob
    ids = env_ids[take]
    if len(ids) == 0:
        return
    n = len(ids)

    # ---- ONE index draw: gravity and joints come from the SAME frame ----
    idx = torch.randint(n_pool, (n,), device=env.device)
    g = pool_g[idx]                                                  # (n,3) unit

    # minimal rotation R with R^T·v = g, v=[0,0,-1]: g·v = -g_z
    ang = torch.acos(torch.clamp(-g[:, 2], -1.0, 1.0))
    axis = torch.cross(g, torch.stack([g.new_zeros(n),
                                       g.new_zeros(n),
                                       g.new_full((n,), -1.0)], dim=1), dim=1)
    s = axis.norm(dim=1)
    q = torch.zeros(n, 4, device=env.device)
    q[:, 0] = torch.cos(ang * 0.5)
    ok = s >= 1e-9
    q[ok, 1:] = (axis[ok] / s[ok].unsqueeze(1)) * torch.sin(ang[ok] * 0.5).unsqueeze(1)
    # degenerate: upright (identity already) or fully inverted (180° about x)
    inv = (~ok) & (g[:, 2] > 0)
    if inv.any():
        q[inv, 0] = 0.0
        q[inv, 1] = 1.0

    # random yaw, world-frame pre-multiply: q' = q_yaw ⊗ q
    yaw = torch.rand(n, device=env.device) * 2 * np.pi - np.pi
    qy = torch.stack([torch.cos(yaw * 0.5), yaw * 0.0, yaw * 0.0,
                      torch.sin(yaw * 0.5)], dim=1)
    w1, x1, y1, z1 = q[:, 0], q[:, 1], q[:, 2], q[:, 3]
    w2, x2, y2, z2 = qy[:, 0], qy[:, 1], qy[:, 2], qy[:, 3]
    q = torch.stack([w1 * w2 - x1 * x2 - y1 * y2 - z1 * z2,
                     w1 * x2 + x1 * w2 + y1 * z2 - z1 * y2,
                     w1 * y2 - x1 * z2 + y1 * w2 + z1 * x2,
                     w1 * z2 + x1 * y2 - y1 * x2 + z1 * w2], dim=1)

    # ---- write root pose (same qpos slots as set_random_ground_state) ----
    z = torch.rand(n, device=env.device) * (z_max - z_min) + z_min
    env.sim.data.qpos[ids, 2] = z + _env_origin_z(env, ids)
    env.sim.data.qpos[ids, 3:7] = q
    env.sim.data.qvel[ids, :6] = 0.0

    # ---- joints: same-frame recorded values + optional noise (servo joints only;
    #      passive_* backlash hinges must stay at 0) ----
    asset: Entity = env.scene[asset_cfg.name]
    servo_ids = _servo_joint_ids(env, asset)
    jt = pool_j[idx]
    if joint_noise_std > 0.0:
        jt = jt + torch.randn_like(jt) * joint_noise_std
    cols = torch.tensor([7 + j for j in servo_ids], device=env.device, dtype=torch.long)
    env.sim.data.qpos[ids.unsqueeze(1), cols.unsqueeze(0)] = jt


def set_random_ground_state(
    env: ManagerBasedRlEnv,'''

src = src.replace(ANCHOR, NEW_FN, 1)
assert src != orig
chk = src
assert chk.count("def set_recorded_state(") == 1
assert chk.count("ONE index draw") == 1
out = src.replace("\n", NL_M) if NL_M == "\r\n" else src
MDP.write_bytes(out.encode("utf-8"))
print("mdp.py ✓ set_recorded_state 已插入(%d 行) 源文件 %d -> %d 行" % (
    NEW_FN.count("\n"), orig.count("\n"), chk.count("\n")))

# ================================================================ env cfg
# env cfg 同样按原风格处理(读 LF 化, 落盘还原)
raw_cfg = CFG.read_bytes().decode("utf-8")
NL_C = "\r\n" if "\r\n" in raw_cfg[:2000] else "\n"
src = raw_cfg.replace("\r\n", "\n")
orig = src

# 挂接点: set_ground_state 的 EventTermCfg 赋值块之后。找它的收尾——
# 用 "prone_z_min" 参数行往下的第一处同级闭合做锚点太脆; 改用更稳的:
# 在文件里 set_ground_state 挂接块之后的第一个 "    cfg.events[" 行之前插入。
import re
m = re.search(r'( *cfg\.events\["set_ground_state"\] = EventTermCfg\((?:[^()]|\([^()]*\))*\)\n(?:    [^\n]*\n)*?)', src)
assert m, "找不到 set_ground_state 挂接块"
block_end = m.end()

HOOK = '''    # 2026-12-01 run16 卡头微调: 若指了录制状态池, 把真实卡头状态混入初始分布。
    # 挂在 set_ground_state 之后(事件按 dict 顺序执行, 本事件只覆写采样子集)。
    # 不设 MICRODUCK_STUCK_STATES 时这段完全不存在, 正常训练零影响。
    _stuck_states = os.environ.get("MICRODUCK_STUCK_STATES", "")
    if _stuck_states and Path(_stuck_states).is_file():
        cfg.events["set_recorded_state"] = EventTermCfg(
            func=microduck_mdp.set_recorded_state,
            mode="reset",
            params={
                "states_file": _stuck_states,
                "prob": float(os.environ.get("MICRODUCK_STUCK_PROB", "0.30")),
                "z_min": 0.08,
                "z_max": 0.14,          # 半躬撑地带(与桥式桶同思路: 出生自沉降)
                "joint_noise_std": 0.03,
            },
        )
        print("[mdp] run16: set_recorded_state active, pool=%s prob=%s" % (
            _stuck_states, os.environ.get("MICRODUCK_STUCK_PROB", "0.30")))

'''
src = src[:block_end] + HOOK + src[block_end:]
assert src != orig
chk = src
assert chk.count('cfg.events["set_recorded_state"]') == 1
assert chk.count("MICRODUCK_STUCK_STATES") >= 2
# 确认 os/Path 已在文件头引入(该文件应已有; 没有就补)
head = chk[:3000]
if "import os" not in head:
    src = src.replace("import torch", "import os\nimport torch", 1)
    assert src.count("\nimport os\n") >= 1
if "from pathlib import Path" not in head:
    src = src.replace("import os", "import os\nfrom pathlib import Path", 1)
out = src.replace("\n", NL_C) if NL_C == "\r\n" else src
CFG.write_bytes(out.encode("utf-8"))
chk = CFG.read_bytes().decode("utf-8")
assert "set_recorded_state active" in chk
print("microduck_standup_env_cfg.py ✓ 挂接完成(环境变量开关)")
