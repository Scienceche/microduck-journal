#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""只读探针(2026-12-14): 走线仿真环境的动作/观测约定, 供"robotd 切换链仿真复现"做 HOME 重映射。

要回答: env 的 target = offset + scale*a 里 offset/scale 是多少(逐关节)? obs 里 joint_pos 的
偏置用哪个 HOME? 与部署契约 runtime_home_rad / trained_action_scale 是否一致?
不修改任何文件。"""
import json
import sys
from dataclasses import asdict
from pathlib import Path

RL = Path(r"E:\duck_work\microduck_rl")
sys.path.insert(0, r"E:\duck_work\bam")
sys.path.insert(0, str(RL / "src"))
sys.path.insert(0, str(RL / "scripts"))

import numpy as np  # noqa: E402
import mjlab_microduck.tasks  # noqa: E402,F401
import velstand_bench as vb  # noqa: E402

env = vb.build_env(2, "cpu", 0)
env.reset()
robot = env.scene["robot"]
names = list(robot.joint_names)
print("JOINT_NAMES", names)
idx = [i for i, n in enumerate(names) if not n.startswith("passive_")]
print("SERVO_IDX", idx)

am = env.action_manager
print("ACTION_TERMS", am.active_terms)


def dump_tensor(v):
    v = np.asarray(v.detach().cpu() if hasattr(v, "detach") else v)
    if v.dtype.kind not in "fiu":
        return "dtype=%s %s" % (v.dtype, str(v)[:200])
    v = v.reshape(-1)
    return "len=%d %s" % (len(v), np.round(v, 4).tolist())


term = am.get_term("joint_pos")
print("ACTION_CFG", {k: str(v)[:200] for k, v in asdict(term.cfg).items()})
for attr in sorted(a for a in dir(term) if not a.startswith("__")):
    if attr.startswith("_") or attr in ("scale", "offset"):
        try:
            v = getattr(term, attr)
        except Exception as e:  # noqa: BLE001
            continue
        if hasattr(v, "shape") or isinstance(v, (list, tuple)):
            print("  term.%s: %s" % (attr, dump_tensor(v)))

# 经验法: reset 后关节正好在 default_joint_pos 上 → obs 里为 0 的槽位就是相对量槽位
obs = vb.Bench(env).refresh_obs()["actor"][0].detach().cpu().numpy()
print("OBS_AT_RESET", [(i, round(float(x), 4)) for i, x in enumerate(obs)])
om = env.observation_manager
try:
    print("OBS_GROUPS", dict(om.active_terms))
except Exception as e:  # noqa: BLE001
    print("OBS_GROUPS_ERR", repr(e)[:200], [a for a in dir(om) if not a.startswith("__")])
for name in ("joint_pos", "joint_vel", "base_ang_vel", "projected_gravity", "actions", "twist", "head_pose", "body_pose"):
    try:
        t = om.get_term("actor", name) if "actor" in (om.active_terms if hasattr(om, "active_terms") else {}) else om.get_term(name)
        print("OBS_TERM", name, {k: str(v)[:200] for k, v in asdict(t.cfg).items() if k in ("func", "params", "noise", "history_length", "flatten")})
        for attr in sorted(a for a in dir(t) if a.startswith("_") and not a.startswith("__")):
            try:
                v = getattr(t, attr)
            except Exception:  # noqa: BLE001
                continue
            if hasattr(v, "shape") or isinstance(v, (list, tuple)):
                print("  %s: %s" % (attr, dump_tensor(v)))
    except Exception as e:  # noqa: BLE001
        print("OBS_TERM_ERR", name, repr(e)[:160])

dj = np.asarray(robot.data.default_joint_pos.detach().cpu() if hasattr(robot.data.default_joint_pos, "detach")
                else robot.data.default_joint_pos).reshape(-1)
print("DEFAULT_JOINT_POS(伺服序)", [round(float(dj[i]), 4) for i in idx])

print("CONTRACT_FIELDS")
M = Path(r"E:\duck_work\pkg_build\models")
for tag, d in (("stand", "38342156636d037d3a6023debea4f0f5e12884ab587fa5c33757014464be0cba"),
               ("walk", "f8015443d9b8bec36f9073f4ea46631d69d77405a1c98f88a473fff160c6459b")):
    c = json.loads((M / d / "deployment-contract.json").read_text(encoding="utf-8"))
    for k in ("trained_action_scale", "action_mapping", "actions", "previous_action_observation", "hardware_command"):
        print(" ", tag, k, "=", json.dumps(c.get(k), ensure_ascii=False)[:400])
    # 训练快照里机器人 init_state.joint_pos = 该网络训练时的 HOME(偏置/动作基准)
    try:
        snap = c["training_snapshot"]["full"]
        init = snap["env"]["scene"]["entities"]["robot"]["init_state"]["joint_pos"]
        print(" ", tag, "训练HOME(快照 init_state.joint_pos) =", json.dumps(init)[:420])
    except Exception as e:  # noqa: BLE001
        print(" ", tag, "训练HOME读取失败", repr(e)[:160], "顶层键:", list((c.get("training_snapshot") or {}).keys()))
