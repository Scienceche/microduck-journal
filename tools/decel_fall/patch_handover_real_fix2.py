#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""handover_real.py 小修 2 (2026-12-14 23:30): 第二版重写时 step 那一行多打了一个右括号 (SyntaxError)。只动那一行。可重复执行。"""
import py_compile
import shutil
import sys
from datetime import datetime
from pathlib import Path

P = Path(r"E:\duck_work\decel_fall\handover_real.py")
OLD = '''        step = np.abs(hoc.w2t(np.array(fs[h]["tg"], dtype=float) - np.array(fs[h - 1]["tg"], dtype=float)))[LEG])
'''
NEW = '''        step = np.abs(hoc.w2t(np.array(fs[h]["tg"], dtype=float) - np.array(fs[h - 1]["tg"], dtype=float))[LEG])
'''


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    s = P.read_text(encoding="utf-8")
    if NEW in s:
        print("已打过, 不重复")
        return
    assert s.count(OLD) == 1, "锚点应恰好 1 次, 实际 %d 次 —— 未做任何修改" % s.count(OLD)
    bak = P.with_name(P.name + ".bak-fix2-" + datetime.now().strftime("%Y%m%d-%H%M%S"))
    shutil.copy2(P, bak)
    P.write_text(s.replace(OLD, NEW), encoding="utf-8")
    py_compile.compile(str(P), doraise=True)
    assert P.read_text(encoding="utf-8").count(NEW) == 1
    print("已打补丁: %s (备份 %s)" % (P.name, bak.name))


if __name__ == "__main__":
    main()
