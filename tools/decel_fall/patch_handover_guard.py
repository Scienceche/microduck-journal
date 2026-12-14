#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""补丁 (2026-12-14 08:19): handover_feats.py 过滤后没有交接事件时明说并返回 (上一版补丁漏了这条, --from 选到空集合会 IndexError)。"""
import py_compile
import shutil
import sys
from datetime import datetime
from pathlib import Path

P = Path(r"E:\duck_work\decel_fall\handover_feats.py")


def main():
    s = P.read_text(encoding="utf-8")
    if "没有 walk -> stand 交接事件" in s:
        print("已打过, 不重复")
        return
    bak = P.with_name(P.name + ".bak-guard-" + datetime.now().strftime("%Y%m%d-%H%M%S"))
    shutil.copy2(P, bak)
    old = '''    keys = [k for k in rows[0] if k not in ("ev", "cls")]\n'''
    new = ('''    if not rows:                                           # 过滤后一次交接都没有: 明说, 不要 IndexError\n'''
           '''        print("没有 walk -> stand 交接事件 (事件 %d 个, 自 %s)" % (n_files, args.since or "最早"))\n'''
           '''        return\n''') + old
    assert s.count(old) == 1, s.count(old)
    s = s.replace(old, new)
    P.write_text(s, encoding="utf-8")
    py_compile.compile(str(P), doraise=True)
    c = P.read_text(encoding="utf-8")
    assert "没有 walk -> stand 交接事件" in c and c.count("if not rows:") == 1
    print("已打补丁: %s (备份 %s)" % (P, bak.name))


if __name__ == "__main__":
    sys.exit(main())
