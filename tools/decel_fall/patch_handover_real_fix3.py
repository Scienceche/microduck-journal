#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""handover_real.py 小修 3 (2026-12-14 23:35): 汇总里补一行"记录在 1.4 s 内断开的那批"的最大倾角 / >30° 数。
为什么: 历史黑匣子的 fall 事件只存触发前的环形缓冲, 触发后的帧在 recover / stuck 事件里且有 10 s 冷却 —— 摔的那几次交接后面正好缺记录,
被"记满 1.4 s"的筛子筛掉了, 历史数据只显示 2 次栽 (已知是 8 次摔)。不补这一行, 历史对照就是错的。可重复执行。"""
import py_compile
import shutil
import sys
from datetime import datetime
from pathlib import Path

P = Path(r"E:\duck_work\decel_fall\handover_real.py")
OLD = '''    line("全部", full)
    line("其中干净的", clean)
    line("其中又推了杆", rep)
'''
NEW = '''    line("全部", full)
    line("其中干净的", clean)
    line("其中又推了杆", rep)
    cutg = [r for r in rows if not r["full"]]
    if cutg:
        line("记录断开截断的", cutg)
'''
OLD2 = '''excluded="带边来回 (这一推 < 0.3 s) / 交接时已栽或倒着 (倾角 > 30°) / 上次交接后没重新推杆的反复切换",
'''
NEW2 = '''excluded="带边来回 (这一推 < 0.3 s) / 交接时已栽或倒着 (倾角 > 30°) / 上次交接后没重新推杆的反复切换; 记录断开截断的那批单列",
'''


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    s = P.read_text(encoding="utf-8")
    if 'line("记录断开截断的", cutg)' in s:
        print("已打过, 不重复")
        return
    for old in (OLD, OLD2):
        assert s.count(old) == 1, "锚点应恰好 1 次, 实际 %d 次 —— 未做任何修改" % s.count(old)
    bak = P.with_name(P.name + ".bak-fix3-" + datetime.now().strftime("%Y%m%d-%H%M%S"))
    shutil.copy2(P, bak)
    P.write_text(s.replace(OLD, NEW).replace(OLD2, NEW2), encoding="utf-8")
    py_compile.compile(str(P), doraise=True)
    t = P.read_text(encoding="utf-8")
    assert t.count('line("记录断开截断的", cutg)') == 1
    print("已打补丁: %s (备份 %s)" % (P.name, bak.name))


if __name__ == "__main__":
    main()
