#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""release_real.py 补丁 v3c (2026-12-14 23:45): 修 v3b 加的 --rows 逐次表 —— 格式串 12 个 %s 只给了 11 个参数
(表头有"交接倾角"一列, 参数里漏了 fwd0), 第一次跑就 TypeError。只动那一个 print。可重复执行。"""
import py_compile
import shutil
import sys
from datetime import datetime
from pathlib import Path

P = Path(r"E:\duck_work\decel_fall\release_real.py")
OLD = '''                r["t_release"], f("pre_cmd", 5, 2), f("hold_s", 8, 2), f("amp_first", 7, 2), f("step_mean", 5, 2), f("max_tilt_1p5", 13, 1),
                f("t_down", 9, 2), b("down_end"), f("until_cmd_s", 10, 1), b("fell_before_cmd"), f("t_fall", 6, 1)))
'''
NEW = '''                r["t_release"], f("pre_cmd", 5, 2), f("hold_s", 8, 2), f("amp_first", 7, 2), f("step_mean", 5, 2), f("fwd0", 5, 1),
                f("max_tilt_1p5", 13, 1), f("t_down", 9, 2), b("down_end"), f("until_cmd_s", 10, 1), b("fell_before_cmd"), f("t_fall", 6, 1)))
'''


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    s = P.read_text(encoding="utf-8")
    if 'f("fwd0", 5, 1)' in s:
        print("已打过, 不重复")
        return
    assert s.count(OLD) == 1, "锚点应恰好 1 次, 实际 %d 次 —— 未做任何修改" % s.count(OLD)
    bak = P.with_name(P.name + ".bak-v3c-" + datetime.now().strftime("%Y%m%d-%H%M%S"))
    shutil.copy2(P, bak)
    P.write_text(s.replace(OLD, NEW), encoding="utf-8")
    py_compile.compile(str(P), doraise=True)
    t = P.read_text(encoding="utf-8")
    assert t.count('f("fwd0", 5, 1)') == 1
    print("已打补丁: %s (备份 %s)" % (P.name, bak.name))


if __name__ == "__main__":
    main()
