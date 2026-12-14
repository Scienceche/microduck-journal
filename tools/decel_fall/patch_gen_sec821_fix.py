#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""patch_journal_sec8.py 小修 (2026-12-14 23:50): §8.21 加的 README「电源」行那一步不满足"可重复执行" ——
新文字以旧文字 ("充电器 8.07V 假满电疑问待查") 开头, 生成器第二遍跑时又接了一遍 (两遍之间 README 第 23 行不同, cmp 抓到)。
改成带标记的守卫 (行里已有 "§8.21 (4)" 就不再接)。已经接重的 README 用生成器修不了, 另行从第一遍之后的副本还原。可重复执行。"""
import py_compile
import shutil
import sys
from datetime import datetime
from pathlib import Path

G = Path(r"E:\duck_work\decel_fall\patch_journal_sec8.py")
OLD_HEAD = '''replace_sub(
    "| 电源 |",
    "充电器 8.07V 假满电疑问待查",
    "充电器 8.07V 假满电疑问待查；**12-14 深夜（§8.21 (4)）：这块电池空载仪表盘口径 7.95 V，站起并开策略 7.56 V，几分钟后 7.39 → 7.25 V（最低舵机 6.8 V）；"
    "23:14:20–23:15:00 整机断电、日志无任何关机记录 —— 上机前先充满（建议仪表盘 ≥ 8.2 V），< 7.8 V 不开工**")
'''
NEW_HEAD = '''_i = [i for i, l in enumerate(lines) if l.startswith("| 电源 |")]
assert len(_i) == 1, "README 锚点不唯一/找不到: | 电源 |"
if "§8.21 (4)" not in lines[_i[0]]:      # 新文字以旧文字开头, 用 replace_sub 重跑会再接一遍 (23:48 cmp 抓到) → 用标记守住
    lines[_i[0]] = lines[_i[0]].replace(
        "充电器 8.07V 假满电疑问待查",
        "充电器 8.07V 假满电疑问待查；**12-14 深夜（§8.21 (4)）：这块电池空载仪表盘口径 7.95 V，站起并开策略 7.56 V，几分钟后 7.39 → 7.25 V（最低舵机 6.8 V）；"
        "23:14:20–23:15:00 整机断电、日志无任何关机记录 —— 上机前先充满（建议仪表盘 ≥ 8.2 V），< 7.8 V 不开工**")
'''


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    s = G.read_text(encoding="utf-8")
    if 'if "§8.21 (4)" not in lines[_i[0]]:' in s:
        print("已打过, 不重复")
        return
    assert s.count(OLD_HEAD) == 1, "锚点应恰好 1 次, 实际 %d 次 —— 未做任何修改" % s.count(OLD_HEAD)
    bak = G.with_name(G.name + ".bak-sec821fix-" + datetime.now().strftime("%Y%m%d-%H%M%S"))
    shutil.copy2(G, bak)
    G.write_text(s.replace(OLD_HEAD, NEW_HEAD), encoding="utf-8")
    py_compile.compile(str(G), doraise=True)
    t = G.read_text(encoding="utf-8")
    assert t.count('if "§8.21 (4)" not in lines[_i[0]]:') == 1 and t.count('"| 电源 |",\n    "充电器 8.07V') == 0
    print("已打补丁: %s (备份 %s)" % (G.name, bak.name))


if __name__ == "__main__":
    main()
