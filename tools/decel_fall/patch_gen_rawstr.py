#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""patch_journal_sec8.py 小修 (2026-12-14 11:38): 两处普通字符串里的 Windows 路径 (decel_fall\q4.log) 触发 SyntaxWarning: invalid escape sequence '\q'
—— 改成 raw 字符串。文字不变 (Python 里 "\q" 本来也保持原样), 只是去掉警告, 免得以后的 Python 版本把它升级成错误。可重复执行。
做法: 逐行找"以 4 个空格 + 双引号开头、含 decel_fall\q4.log (单个反斜杠)"的行, 双引号前加 r。应恰好 2 行。"""
import py_compile
import shutil
import sys
import warnings
from datetime import datetime
from pathlib import Path

P = Path(r"E:\duck_work\decel_fall\patch_journal_sec8.py")
BS = chr(92)
NEEDLE = "decel_fall" + BS + "q4.log"


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    lines = P.read_text(encoding="utf-8").split("\n")
    hit = [i for i, l in enumerate(lines) if l.startswith('    "') and NEEDLE in l and (BS + BS) not in l]
    if not hit:
        print("已打过, 不重复")
        return
    assert len(hit) == 2, "应恰好 2 行, 实际 %d" % len(hit)
    for i in hit:
        lines[i] = "    r" + lines[i][4:]
    bak = P.with_name(P.name + ".bak-rawstr-" + datetime.now().strftime("%Y%m%d-%H%M%S"))
    shutil.copy2(P, bak)
    P.write_text("\n".join(lines), encoding="utf-8")
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        py_compile.compile(str(P), doraise=True)          # 任何 SyntaxWarning 都算失败
    t = P.read_text(encoding="utf-8")
    assert len(t.split("\n")) == len(lines) and t.count("    r\"" + "（进度 `" + NEEDLE) == 2
    print("已打补丁: %s (备份 %s); 改了第 %s 行; 编译无警告" % (P, bak.name, [i + 1 for i in hit]))


if __name__ == "__main__":
    main()
