#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""队列4 补丁 (2026-12-14 10:25): 噪声维作废重测 —— ORDER 里加回队列3 评过的旧存点 (它们的噪声维行同样是被泄漏的延迟污染的), 去掉从没评过、
也不打算再评的 run17m 750–1500 (每个都要整跑 13 变体, 占卡近一小时, 价值低)。可重复执行。
顺序: run17s 各存点 (插队逻辑会让它最先) → r17q_750 / r17r_500 (只差噪声维 / 1 行环路 + 噪声维) → 旧存点只补噪声维 → r17q_1000 / r17r_750 (整跑)。
"""
import py_compile
import shutil
import sys
from datetime import datetime
from pathlib import Path

P = Path(r"E:\duck_work\decel_fall\queue4_eval.py")
OLD = '''ORDER = [("r17s", 250), ("r17s", 500), ("r17s", 750), ("r17s", 1000), ("r17s", 1250), ("r17s", 1500),
         ("r17q", 750), ("r17r", 500), ("r17q", 1000), ("r17r", 750), ("r17m", 750), ("r17m", 1000), ("r17m", 1250), ("r17m", 1500)]
'''
NEW = '''# 2026-12-14 10:25: 环路探针的指令延迟覆盖曾泄漏给同一进程里后面的变体 (patch_loop_probe_leak.py), 所有候选的噪声维行已作废
# (invalidate_noise_rows.py) —— 这里把队列3 评过的旧存点也排进来补测噪声维; run17m 750–1500 从没评过, 不再排 (整跑 13 变体太占卡)。
ORDER = [("r17s", 250), ("r17s", 500), ("r17s", 750), ("r17s", 1000), ("r17s", 1250), ("r17s", 1500),
         ("r17q", 750), ("r17r", 500),
         ("r17k", 250), ("r17m", 250), ("r17m", 500), ("r17q", 250), ("r17q", 500), ("r17r", 250),
         ("r17q", 1000), ("r17r", 750)]
'''


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    s = P.read_text(encoding="utf-8")
    if "噪声维行已作废" in s:
        print("已打过, 不重复")
        return
    assert s.count(OLD) == 1, s.count(OLD)
    bak = P.with_name(P.name + ".bak-remeasure-" + datetime.now().strftime("%Y%m%d-%H%M%S"))
    shutil.copy2(P, bak)
    P.write_text(s.replace(OLD, NEW), encoding="utf-8")
    py_compile.compile(str(P), doraise=True)
    t = P.read_text(encoding="utf-8")
    assert '("r17k", 250), ("r17m", 250)' in t and '("r17m", 750)' not in t
    print("已打补丁: %s (备份 %s)" % (P, bak.name))


if __name__ == "__main__":
    main()
