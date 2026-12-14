#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""队列4 补丁 (2026-12-14 09:56): 给"run17s 存点马上先评"加一道闸 —— 同一个存点在本次进程里最多插队重试 2 次。
为什么: 探针若因显存不足等原因一直评不完, pending_r17s() 每一步都会返回它, 队列会把这个存点反复重试而不再往后走。可重复执行。
"""
import py_compile
import shutil
import sys
from datetime import datetime
from pathlib import Path

P = Path(r"E:\duck_work\decel_fall\queue4_eval.py")
EDITS = [
    ('''def pending_r17s():
''', '''PRE_TRIED = {}        # 本次进程里各 run17s 存点插队重试的次数 (上限 PRE_TRIES): 探针一直评不完时不能把队列卡死


def pending_r17s():
'''),
    ('''            if first and first != ("r17%s_%d" % (run[-1], it), it):
                log("run17s 有还没评的存点 → 先评 %s" % first[0])
''', '''            if first and first != ("r17%s_%d" % (run[-1], it), it) and PRE_TRIED.get(first[0], 0) < PRE_TRIES:
                PRE_TRIED[first[0]] = PRE_TRIED.get(first[0], 0) + 1
                log("run17s 有还没评的存点 → 先评 %s (第 %d 次插队)" % (first[0], PRE_TRIED[first[0]]))
'''),
    ('''ENV = {**os.environ, "PYTHONPATH": r"E:\\duck_work\\microduck_rl\\src;E:\\duck_work\\bam", "PYTHONUTF8": "1"}
''', '''ENV = {**os.environ, "PYTHONPATH": r"E:\\duck_work\\microduck_rl\\src;E:\\duck_work\\bam", "PYTHONUTF8": "1"}
PRE_TRIES = 2         # run17s 存点插队重试上限 (2026-12-14 09:56)
'''),
]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    s = P.read_text(encoding="utf-8")
    if "PRE_TRIES" in s:
        print("已打过, 不重复")
        return
    for old, new in EDITS:
        assert s.count(old) == 1, "锚点应恰好 1 次: %r (%d)" % (old[:50], s.count(old))
        s = s.replace(old, new)
    bak = P.with_name(P.name + ".bak-guard-" + datetime.now().strftime("%Y%m%d-%H%M%S"))
    shutil.copy2(P, bak)
    P.write_text(s, encoding="utf-8")
    py_compile.compile(str(P), doraise=True)
    t = P.read_text(encoding="utf-8")
    assert t.count("PRE_TRIES") == 3 and "PRE_TRIED.get(first[0], 0) < PRE_TRIES" in t
    print("已打补丁: %s (备份 %s)" % (P, bak.name))


if __name__ == "__main__":
    main()
