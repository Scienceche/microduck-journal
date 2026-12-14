#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""handover_real.py 小修 7 (2026-12-14 23:58): 结局窗口"为什么停"按停止原因分成互斥的五类。
小修 6 里 cut_by_gap 的条件写掉了"相邻帧间隔 > 0.2 s"这一项, 结果 112 次里 91 次被标成"记录断开" (今晚 19 次里 18 次), 那一行不能看。
现在: ended = 记录结束 / 技能 / 下一次交接 / 记录断开 (断点落在 1.4 s 之前) / 记满, 三个 cut_by_* 标记由 ended 导出。
 (小修 6 的落盘复核断言写错了 —— 补丁其实已经写进文件, 这里一并把复核做对。) 可重复执行。"""
import py_compile
import shutil
import sys
from datetime import datetime
from pathlib import Path

P = Path(r"E:\duck_work\decel_fall\handover_real.py")
OLD_1 = '''                 cut_by_skill=bool(e < n and is_skill(e)),
                 cut_by_gap=bool(e < n and not is_skill(e) and not (h_next is not None and e == h_next)),
                 cut_by_next=bool(h_next is not None and e == h_next and not is_skill(e)),
'''
NEW_1 = '''                 ended=("记录结束" if e >= n else "技能" if is_skill(e) else "下一次交接" if h_next == e
                        else "记录断开" if fs[e]["wall"] - fs[e - 1]["wall"] > GAP and fs[e - 1]["wall"] - fs[h]["wall"] < 1.4
                        else "记满"),
'''
OLD_2 = '''        r["full"] = r["win_s"] >= 1.4
'''
NEW_2 = '''        r["full"] = r["win_s"] >= 1.4
        r["cut_by_skill"] = r["ended"] == "技能"
        r["cut_by_next"] = r["ended"] == "下一次交接"
        r["cut_by_gap"] = r["ended"] == "记录断开"
'''
OLD_3 = '''    print("  分类核对: 记满 %d, 记录断开 %d, 被下一次交接截断 %d, 技能截断 %d (总数 %d; 记满的里面可能有同时带'记录断开'标记的)" % (
        len(full), len(cutg), len(cutn), len(cuts), N))
'''
NEW_3 = '''    print("  分类核对: %s (总数 %d; 按停止原因互斥)" % (
        ", ".join("%s %d" % (k, sum(1 for r in rows if r["ended"] == k)) for k in ("记满", "记录断开", "下一次交接", "技能", "记录结束")), N))
'''
EDITS = [(OLD_1, NEW_1), (OLD_2, NEW_2), (OLD_3, NEW_3)]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    s = P.read_text(encoding="utf-8")
    if 'r["ended"] == "技能"' in s:
        print("已打过, 不重复")
        return
    for old, new in EDITS:
        assert s.count(old) == 1, "锚点应恰好 1 次 (%.50r), 实际 %d 次 —— 未做任何修改" % (old, s.count(old))
    bak = P.with_name(P.name + ".bak-fix7-" + datetime.now().strftime("%Y%m%d-%H%M%S"))
    shutil.copy2(P, bak)
    for old, new in EDITS:
        s = s.replace(old, new)
    P.write_text(s, encoding="utf-8")
    py_compile.compile(str(P), doraise=True)
    t = P.read_text(encoding="utf-8")
    assert t.count('r["ended"] == "技能"') == 1 and t.count("cut_by_skill") >= 5 and "技能开始处截断的" in t
    print("已打补丁: %s (备份 %s)" % (P.name, bak.name))


if __name__ == "__main__":
    main()
