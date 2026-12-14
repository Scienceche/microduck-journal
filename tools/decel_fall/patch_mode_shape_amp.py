# -*- coding: utf-8 -*-
"""补丁(2026-12-14): real_mode_shape.py 的幅值估计多乘了 sqrt(2) —— Hann 窗下纯正弦 A·sin 的 |X_bin| = A·sum(w)/2,
所以 A = 2|X|/sum(w)。已发生: L髋目标 6.1Hz 幅值读成 0.208, 实为 0.147。改完后 B/C 段用的是比值, 不受影响。"""
from pathlib import Path
p = Path(r"E:\duck_work\decel_fall\real_mode_shape.py")
s = p.read_text(encoding="utf-8")
bak = p.with_suffix(".py.bak-ampfix")
if not bak.exists():
    bak.write_text(s, encoding="utf-8")
old = "    return np.fft.rfft(x)[BIN] / w.sum() * 2 * np.sqrt(2)      # 正弦幅值估计\n"
new = "    return np.fft.rfft(x)[BIN] / w.sum() * 2                    # 正弦幅值估计: Hann 窗下 |X|=A·sum(w)/2 (2026-12-14 去掉多余的 sqrt(2))\n"
assert s.count(old) == 1
s = s.replace(old, new)
p.write_text(s, encoding="utf-8")
print("patched")
