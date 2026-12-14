#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""patch_journal_sec8.py 小修 (2026-12-14 23:52): §8.21 (5) 里腿速分档的 Fisher 双侧 p 写成 "≈ 0.03", 手算应是 0.035
(2×2 表 [2, 2; 0, 15]: P = C(17,2)/C(19,4) = 136/3876 = 0.0351, 另一侧 P(X=1)=0.351 不小于它, 双侧就是 0.035)。改成 0.035。可重复执行。"""
import py_compile
import shutil
import sys
from datetime import datetime
from pathlib import Path

G = Path(r"E:\duck_work\decel_fall\patch_journal_sec8.py")
OLD = "Fisher 双侧 p ≈ 0.03；n 小，只当佐证"
NEW = "Fisher 双侧 p ≈ 0.035；n 小，只当佐证"


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    s = G.read_text(encoding="utf-8")
    if NEW in s:
        print("已打过, 不重复")
        return
    assert s.count(OLD) == 1, "锚点应恰好 1 次, 实际 %d 次 —— 未做任何修改" % s.count(OLD)
    bak = G.with_name(G.name + ".bak-pfix-" + datetime.now().strftime("%Y%m%d-%H%M%S"))
    shutil.copy2(G, bak)
    G.write_text(s.replace(OLD, NEW), encoding="utf-8")
    py_compile.compile(str(G), doraise=True)
    assert G.read_text(encoding="utf-8").count(NEW) == 1
    print("已打补丁: %s (备份 %s)" % (G.name, bak.name))


if __name__ == "__main__":
    main()
