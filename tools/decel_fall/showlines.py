#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""按行号或正则列出文本文件的行, 每行截到 maxchars 个字符 (2026-12-20 写)。
为什么: README 的表格行很长, 用 `cut -c` 截断会把中文切坏, 整段输出变乱码 (AGENTS.md 已记过一次事故)。
用法:
  python decel_fall\showlines.py <文件> --lines 11,30-36 [--max 200]
  python decel_fall\showlines.py <文件> --grep <正则> [--max 200]
       (加 --context N: 命中行前后各 N 行也打印)"""
import re
import sys
from pathlib import Path


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    a = sys.argv[1:]
    path = Path(a[0])
    text = path.read_text(encoding="utf-8")
    lines = text.replace("\r\n", "\n").split("\n")
    mx = int(a[a.index("--max") + 1]) if "--max" in a else 200
    want = set()
    if "--lines" in a:
        for part in a[a.index("--lines") + 1].split(","):
            if "-" in part:
                lo, hi = part.split("-")
                want.update(range(int(lo), int(hi) + 1))
            else:
                want.add(int(part))
    if "--grep" in a:
        pat = re.compile(a[a.index("--grep") + 1])
        ctx = int(a[a.index("--context") + 1]) if "--context" in a else 0
        for i, l in enumerate(lines, 1):
            if pat.search(l):
                want.update(range(i - ctx, i + ctx + 1))
    for i in sorted(want):
        if 1 <= i <= len(lines):
            l = lines[i - 1]
            print("%4d %s" % (i, l[:mx] + (" …(+%d 字)" % (len(l) - mx) if len(l) > mx else "")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
