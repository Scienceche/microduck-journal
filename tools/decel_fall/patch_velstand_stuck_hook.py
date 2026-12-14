#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""骤停战役 Phase 2 — 把 run16 的 set_recorded_state 钩子移植进 velstand env cfg
(2026-12-13)。走路的策略是 VelStand(P2.9.3 双专家), 骤停摔发生在它手上;
原钩子只在 standup cfg(microduck_standup_env_cfg.py:747-762)。

插桩位置: random_prone_init 事件块之后(事件按 dict 序执行, 本事件只覆写子集)。
不设 MICRODUCK_STUCK_STATES 环境变量时零影响(与 standup 侧同一门控)。
守则纪律: 备份 → assert 锚点唯一 → 替换 → grep 复核。
"""
import shutil
import time
from pathlib import Path

CFG = Path(r"E:\duck_work\microduck_rl\src\mjlab_microduck\tasks\microduck_velstand_env_cfg.py")

raw = CFG.read_bytes().decode("utf-8")
assert "set_recorded_state" not in raw, "钩子已存在, 拒绝重复打"

ANCHOR = """    # Topple pushes (docstring): the velocity env's push_robot (±0.3 m/s) trains"""
assert raw.count(ANCHOR) == 1, "锚点不唯一: %d" % raw.count(ANCHOR)

NEW = '''    # 2026-12-13 骤停惯性摔战役: run16 的录制状态钩子移植到 velstand(走路策略侧)。
    # 池文件由 MICRODUCK_STUCK_STATES 指定; 不设=零影响。z 带 0.09-0.13 比走路的
    # 半躬 mid-gait 略宽(真摔状态 tilt 8-30°, 沉降介于站/桥之间)。
    import os as _os
    from pathlib import Path as _Path
    _stuck_states = _os.environ.get("MICRODUCK_STUCK_STATES", "")
    if _stuck_states and _Path(_stuck_states).is_file():
        cfg.events["set_recorded_state"] = EventTermCfg(
            func=microduck_mdp.set_recorded_state,
            mode="reset",
            params={
                "states_file": _stuck_states,
                "prob": float(_os.environ.get("MICRODUCK_STUCK_PROB", "0.30")),
                "z_min": 0.09,
                "z_max": 0.13,
                "joint_noise_std": 0.03,
            },
        )
        print("[mdp] decel: set_recorded_state active in velstand, pool=%s prob=%s" % (
            _stuck_states, _os.environ.get("MICRODUCK_STUCK_PROB", "0.30")))

'''

out = raw.replace(ANCHOR, NEW + ANCHOR)

ts = time.strftime("%Y%m%d-%H%M%S")
bak = str(CFG) + ".bak-velstandhook-" + ts
shutil.copy2(CFG, bak)
CFG.write_bytes(out.encode("utf-8"))

# ── 落盘复核(grep 原文件) ─────────────────────────────────────────────────
back = CFG.read_bytes().decode("utf-8")
assert back.count("set_recorded_state") == 3  # 注释1 + events 赋值1 + print 行1
assert 'cfg.events["set_recorded_state"]' in back
assert back.count(ANCHOR) == 1
print("OK 钩子已移植, 备份:", bak)
