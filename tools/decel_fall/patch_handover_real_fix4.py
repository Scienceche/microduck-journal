#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""handover_real.py 小修 4 (2026-12-14 23:32): 离上一次"算数的"交接不到 1.5 s 的交接不另算一次。
为什么: 摔的过程中用户会去推杆 (stand → walk → 又回中 → stand), 每一下都满足"推过杆 + 推了 ≥ 0.3 s"的条件 —— 历史数据里
摔的那几次被数成了 19 次"记录断开截断"的交接 (已知是 8 次摔 / 13 次栽)。同一次摔只算第一次交接。可重复执行。"""
import py_compile
import shutil
import sys
from datetime import datetime
from pathlib import Path

P = Path(r"E:\duck_work\decel_fall\handover_real.py")
OLD_A = '''    rows, last_h = [], -1
    excl = dict(chatter=0, down=0, repeat=0)
'''
NEW_A = '''    rows, last_h, last_c = [], -1, -1
    excl = dict(chatter=0, down=0, repeat=0, overlap=0)
'''
OLD_B = '''        if k <= last_h:
            excl["repeat"] += 1
            continue                                    # 上次交接之后没重新推杆 → 同一次松杆的反复切换
'''
NEW_B = '''        if k <= last_h:
            excl["repeat"] += 1
            continue                                    # 上次交接之后没重新推杆 → 同一次松杆的反复切换
        if last_c >= 0 and fs[h]["wall"] - fs[last_c]["wall"] < 1.5:
            excl["overlap"] += 1
            last_h = h
            continue                                    # 离上一次算数的交接不到 1.5 s (摔的过程中又被推杆 / 切换) → 同一次
'''
OLD_C = '''        rows.append(r)

    def lur(r):
'''
NEW_C = '''        rows.append(r)
        last_c = h

    def lur(r):
'''
OLD_D = '''    print("交接 %d 次 (不算: 带边来回 %d 次, 交接时已栽 / 倒着 %d 次, 同一次松杆里的反复切换 %d 次)" % (N, excl["chatter"], excl["down"], excl["repeat"]))
'''
NEW_D = '''    print("交接 %d 次 (不算: 带边来回 %d 次, 交接时已栽 / 倒着 %d 次, 同一次松杆里的反复切换 %d 次, 离上一次算数的交接不到 1.5 s 的 %d 次)" % (
        N, excl["chatter"], excl["down"], excl["repeat"], excl["overlap"]))
'''
EDITS = [(OLD_A, NEW_A), (OLD_B, NEW_B), (OLD_C, NEW_C), (OLD_D, NEW_D)]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    s = P.read_text(encoding="utf-8")
    if "excl[\"overlap\"]" in s:
        print("已打过, 不重复")
        return
    for old, new in EDITS:
        assert s.count(old) == 1, "锚点应恰好 1 次 (%.40r), 实际 %d 次 —— 未做任何修改" % (old, s.count(old))
    bak = P.with_name(P.name + ".bak-fix4-" + datetime.now().strftime("%Y%m%d-%H%M%S"))
    shutil.copy2(P, bak)
    for old, new in EDITS:
        s = s.replace(old, new)
    P.write_text(s, encoding="utf-8")
    py_compile.compile(str(P), doraise=True)
    t = P.read_text(encoding="utf-8")
    assert t.count("excl[\"overlap\"]") == 2 and t.count("last_c = h") == 1
    print("已打补丁: %s (备份 %s)" % (P.name, bak.name))


if __name__ == "__main__":
    main()
