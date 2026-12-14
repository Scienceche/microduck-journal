# -*- coding: utf-8 -*-
"""只读: 按 UTF-8 打印 README 的指定行 (控制台是 GBK, 直接 grep 会乱码)。用法: python readme_lines.py <行号>[,行号...]"""
import sys
from pathlib import Path
R = Path(r"E:\c1349\复刻microduck\microduck-journal\README.md")
ls = R.read_text(encoding="utf-8").split("\n")
out = []
for a in sys.argv[1:]:
    for i in (int(x) for x in a.split("-")):
        out.append("%d: %s" % (i, ls[i - 1]))
Path(r"E:\duck_work\decel_fall\readme_lines.out.txt").write_text("\n".join(out), encoding="utf-8")
print("ok", len(out))
