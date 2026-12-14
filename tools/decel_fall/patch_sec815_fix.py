#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""补丁 (2026-12-14 09:28): 改正 §8.15 / README 里三个我凭印象写的时间 (核对文件时间戳后)。
  - run17r 停在 831 迭代的时刻: 09:14 前后 → 09:17 (train_run17r.log 最后写入 09:17:38; 当时是先跑完 verify 四轮 09:14–09:16 才停的它)
  - 交接电池结果文件名前缀修好的时刻: 09:30 → 09:23
  - 小节标题的时间段 08:55–09:40 → 08:55–09:30 (写这段时实际是 09:25)
可重复执行。守则 §1。
"""
import py_compile
import shutil
import sys
from datetime import datetime
from pathlib import Path

P = Path(r"E:\duck_work\decel_fall\patch_journal_sec8.py")
EDITS = [
    ("### 8.15 08:55–09:40：", "### 8.15 08:55–09:30："),
    ("**run17q 停在 1233 迭代（08:54；存点 250/500/750/1000 保留），run17r 停在 831 迭代（09:14 前后；", "**run17q 停在 1233 迭代（08:54；存点 250/500/750/1000 保留），run17r 停在 831 迭代（09:17；"),
    ("09:30 已改，只影响 r17q_750 这一个存点的三条记录。", "09:23 已改，只影响 r17q_750 这一个存点的三条记录。"),
    ("run17r（09:14，831 迭代；r17r_250 环路门链摔 66.7% 未过）", "run17r（09:17，831 迭代；r17r_250 环路门链摔 66.7% 未过）"),
]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    s = P.read_text(encoding="utf-8")
    todo = [(o, n) for o, n in EDITS if o in s]
    if not todo:
        print("已打过, 不重复")
        return
    assert len(todo) == len(EDITS), "有的锚点找不到 (部分已改?): %d/%d" % (len(todo), len(EDITS))
    bak = P.with_name(P.name + ".bak-sec815fix-" + datetime.now().strftime("%Y%m%d-%H%M%S"))
    shutil.copy2(P, bak)
    for o, n in todo:
        assert s.count(o) == 1, (o[:30], s.count(o))
        s = s.replace(o, n)
    P.write_text(s, encoding="utf-8")
    py_compile.compile(str(P), doraise=True)
    t = P.read_text(encoding="utf-8")
    assert all(n in t and o not in t for o, n in EDITS)
    print("已打补丁: %s (备份 %s)" % (P, bak.name))


if __name__ == "__main__":
    main()
