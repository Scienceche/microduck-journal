#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""patch_journal_sec8.py 小修 (2026-12-14 11:40): README「🔄 在训」行里队列流程的描述跟上 11:19 的改动 —— 起身只量标称档、run17t 也优先。可重复执行。"""
import py_compile
import shutil
import sys
from datetime import datetime
from pathlib import Path

P = Path(r"E:\duck_work\decel_fall\patch_journal_sec8.py")
EDITS = [("→ 13 变体探针 → 起身两档；run17s 优先；", "→ 13 变体探针 → 起身（标称档）；run17s / run17t 优先；", 1)]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    s = P.read_text(encoding="utf-8")
    if all(old not in s for old, _new, _n in EDITS):
        print("已打过, 不重复")
        return
    for old, new, n in EDITS:
        assert s.count(old) == n, "%r 应恰好 %d 次, 实际 %d" % (old[:30], n, s.count(old))
        s = s.replace(old, new)
    bak = P.with_name(P.name + ".bak-readmetweak-" + datetime.now().strftime("%Y%m%d-%H%M%S"))
    shutil.copy2(P, bak)
    P.write_text(s, encoding="utf-8")
    py_compile.compile(str(P), doraise=True)
    assert all(new in P.read_text(encoding="utf-8") for _old, new, _n in EDITS)
    print("已打补丁: %s (备份 %s)" % (P, bak.name))


if __name__ == "__main__":
    main()
