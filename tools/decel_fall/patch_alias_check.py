# -*- coding: utf-8 -*-
"""补丁(2026-12-14): onnx_alias_check.py 的测量窗改成整周期数, 消除相位泄漏。"""
from pathlib import Path
p = Path(r"E:\duck_work\decel_fall\onnx_alias_check.py")
s = p.read_text(encoding="utf-8")
bak = p.with_suffix(".py.bak-integer-cycles")
if not bak.exists():
    bak.write_text(s, encoding="utf-8")
old1 = 'FREQS = [3.0, 6.1, 10.6, 16.0, 20.0, 22.8, 24.0]\n'
new1 = ('# 测量窗 600 拍 = 12s → 频率取 m/12 (f·T 为整数), 避免非整周期泄漏污染相位(已发生: 6.1Hz 相位读成 -31°, 实为 -175°)\n'
        'FREQS = [3.0, 73 / 12, 127 / 12, 16.0, 20.0, 273 / 12, 24.0]\n')
assert s.count(old1) == 1
s = s.replace(old1, new1)
old2 = '    for f in (6.1, 22.8):\n        qf = fund(A_AMP * np.sin(2 * np.pi * f * tt), f, tt)\n        print("   %.1fHz" % f)\n'
new2 = '    for f in (73 / 12, 273 / 12):\n        qf = fund(A_AMP * np.sin(2 * np.pi * f * tt), f, tt)\n        print("   %.2fHz" % f)\n'
assert s.count(old2) == 1
s = s.replace(old2, new2)
old3 = '    for f in (6.1, 10.6, 22.8):\n'
new3 = '    for f in (73 / 12, 127 / 12, 273 / 12):\n'
assert s.count(old3) == 1
s = s.replace(old3, new3)
old4 = '        print("   %4.1fHz : " % f + " | ".join("%s %.2f∠%+.0f°" % (jn, abs(fund(O[:, c], f, tt) / qf)'
new4 = '        print("   %5.2fHz : " % f + " | ".join("%s %.2f∠%+.0f°" % (jn, abs(fund(O[:, c], f, tt) / qf)'
assert s.count(old4) == 1
s = s.replace(old4, new4)
old5 = '    qf = fund(A_AMP * np.sin(2 * np.pi * 6.1 * tt), 6.1, tt)\n'
assert s.count(old5) == 1
s = s.replace(old5, "")
p.write_text(s, encoding="utf-8")
print("patched")
