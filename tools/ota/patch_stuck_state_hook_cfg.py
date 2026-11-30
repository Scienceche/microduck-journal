#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""run16 补丁·续: 只挂接 env cfg(2026-12-01)。

前一脚本已完成 mdp.py(set_recorded_state 函数), 在 env cfg 的 import 检查处断言失败
(该文件没有 `import torch` 可锚, 首个 import 是 `import math`)。本脚本只做 cfg 部分,
幂等: 已挂接则跳过。锚点用真实存在的 `import math`。
"""
import re
from pathlib import Path

CFG = Path(r"C:\duck_work\microduck_rl\src\mjlab_microduck\tasks\microduck_standup_env_cfg.py")
raw = CFG.read_bytes().decode("utf-8")
NL = "\r\n" if "\r\n" in raw[:2000] else "\n"
src = raw.replace("\r\n", "\n")
orig = src

if 'cfg.events["set_recorded_state"]' in src:
    print("已挂接过, 跳过(幂等)")
    raise SystemExit(0)

m = re.search(r'( *cfg\.events\["set_ground_state"\] = EventTermCfg\((?:[^()]|\([^()]*\))*\)\n(?:    [^\n]*\n)*?)', src)
assert m, "找不到 set_ground_state 挂接块"
block_end = m.end()

HOOK = '''    # 2026-12-01 run16 卡头微调: 若指了录制状态池, 把真实卡头状态混入初始分布。
    # 挂在 set_ground_state 之后(事件按 dict 顺序执行, 本事件只覆写采样子集)。
    # 不设 MICRODUCK_STUCK_STATES 时这段完全不生效, 正常训练零影响。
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

# import 保障: 该文件头是 `import math\nfrom copy import deepcopy`(实测), 在最前补 os/Path
if not re.search(r"^import os$", src, re.M):
    src = src.replace("import math\n", "import math\nimport os\nfrom pathlib import Path\n", 1)
    assert re.search(r"^import os$", src, re.M), "os 导入没插上"

assert src != orig
out = src.replace("\n", NL) if NL == "\r\n" else src
CFG.write_bytes(out.encode("utf-8"))
chk = CFG.read_bytes().decode("utf-8")
assert chk.count('cfg.events["set_recorded_state"]') == 1
assert chk.count("MICRODUCK_STUCK_STATES") >= 2
print("microduck_standup_env_cfg.py ✓ 挂接完成(幂等版)")
