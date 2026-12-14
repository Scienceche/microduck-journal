# -*- coding: utf-8 -*-
"""补丁(2026-12-14): obs_ablation.py 的位置差分写错了轴 —— O 是 [拍, env, 维], 差分应沿 axis=0(时间), 原来写成 axis=1(env)。"""
from pathlib import Path
p = Path(r"E:\duck_work\decel_fall\obs_ablation.py")
s = p.read_text(encoding="utf-8")
old = "    dQ = np.diff(O[:, :, 6:20], axis=1) / 0.02                  # [T-1, n, 14]\n"
new = "    dQ = np.diff(O[:, :, 6:20], axis=0) / 0.02                  # [T-1, n, 14] 沿时间轴(axis=0); axis=1 是 env\n"
assert s.count(old) == 1
s = s.replace(old, new)
p.write_text(s, encoding="utf-8")
print("patched")
