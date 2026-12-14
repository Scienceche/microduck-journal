#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""patch_journal_sec8.py 小修 (2026-12-14 14:25): §8.18 (5) 候选横向表的"预测跳变"一列 —— 没算过的存点被兜底成了在役件的数 (0.38 / 0.22),
r17s_750 / 1000 / 1250 因此显示成在役件的值。改成: 只有"在役件"这一行取 handover_step.json 里的 "deployed(在役)", 其它存点取不到就写"—"。可重复执行。"""
import py_compile
import shutil
import sys
from datetime import datetime
from pathlib import Path

P = Path(r"E:\duck_work\decel_fall\patch_journal_sec8.py")
OLD = '        st = step.get(label) or step.get("deployed(在役)") or {}\n'
NEW = ('        st = step.get("deployed(在役)" if stem == "deployed" else label) or {}'
       '   # 2026-12-14 14:25: 只有在役件映射到 "deployed(在役)"; 别的存点没算过就写"—", 不能兜底成在役件的数\n')


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    s = P.read_text(encoding="utf-8")
    if OLD not in s:
        assert NEW in s, "锚点找不到"
        print("已打过, 不重复")
        return
    assert s.count(OLD) == 1, s.count(OLD)
    bak = P.with_name(P.name + ".bak-steptable-" + datetime.now().strftime("%Y%m%d-%H%M%S"))
    shutil.copy2(P, bak)
    P.write_text(s.replace(OLD, NEW), encoding="utf-8")
    py_compile.compile(str(P), doraise=True)
    assert P.read_text(encoding="utf-8").count(NEW) == 1
    print("已打补丁: %s (备份 %s)" % (P, bak.name))


if __name__ == "__main__":
    main()
