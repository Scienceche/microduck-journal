#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""修正 patch_sec89.py 留下的转义残留 (2026-12-14): README 待做行里 r"" 原始字符串中的 \\" 会把反斜杠原样写进 README。
把 patch_journal_sec8.py 里的 滑杆\\"停稳再交\\" 改成中文引号, 再重跑刷新 README。可重复执行。"""
import py_compile
import shutil
import sys
from datetime import datetime
from pathlib import Path

P = Path(r"E:\duck_work\decel_fall\patch_journal_sec8.py")
s = P.read_text(encoding="utf-8")
bad = '松杆\\"停稳再交\\"'
if bad in s:
    assert s.count(bad) == 1, s.count(bad)
    shutil.copy2(P, P.with_name(P.name + ".bak-quote-" + datetime.now().strftime("%Y%m%d-%H%M%S")))
    s = s.replace(bad, "松杆“停稳再交”")
    P.write_text(s, encoding="utf-8")
    py_compile.compile(str(P), doraise=True)
    assert '松杆“停稳再交”' in P.read_text(encoding="utf-8")
    print("已修正")
else:
    assert "松杆“停稳再交”" in s, "找不到锚点"
    print("已修正过, 不重复")
