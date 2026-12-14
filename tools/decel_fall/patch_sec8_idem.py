# -*- coding: utf-8 -*-
"""补丁(2026-12-14): patch_journal_sec8.py 重跑时 README「待做」行的锚点已被首跑改掉 → 断言失败。
锚点改用替换前后都在的前缀 "  - 待做：① "，使脚本可重复执行(README 首跑结果未受影响: 断言在写盘之前)。"""
from pathlib import Path
p = Path(r"E:\duck_work\decel_fall\patch_journal_sec8.py")
s = p.read_text(encoding="utf-8")
old = 'replace_line(\n    "  - 待做：① 评 run17k/run17m 存点",\n'
new = 'replace_line(\n    "  - 待做：① ",\n'
assert s.count(old) == 1
s = s.replace(old, new)
p.write_text(s, encoding="utf-8")
print("patched")
