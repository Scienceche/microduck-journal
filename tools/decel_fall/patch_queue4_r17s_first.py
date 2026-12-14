#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""队列4 补丁 (2026-12-14 09:55): run17s 的存点中途落盘时马上先评, 不等到下一轮。可重复执行。
为什么: 队列一轮要把 ORDER 扫完才回头, run17s 每 25 分钟出一个存点, 落在轮子中间的存点要等好几个小时才轮到 (r17s_250 就是这样, 靠手动重启才插上队)。
改法: 主循环每一步先看 pending_r17s() —— 盘上已有、还没评完的 run17s 存点里最早的一个 —— 有就先评它; 存点"写出后 60 s 大小不变"的等待抽成 wait_stable()。
守则 §1: 落盘执行; 锚点 assert 恰好 1 次; 备份; py_compile; 打完 grep 复核。
"""
import py_compile
import shutil
import sys
from datetime import datetime
from pathlib import Path

P = Path(r"E:\duck_work\decel_fall\queue4_eval.py")

WAIT_OLD = '''def wait_ckpt(run, it, timeout_s=3 * 3600):
'''
WAIT_NEW = '''def wait_stable(ck):
    """存点刚写出时大小还会变: 等到 60 s 不变 (最多等 150 s)。"""
    last = (-1, -1.0)
    for _ in range(30):
        if not ck.is_file():
            return
        sz, mt = ck.stat().st_size, ck.stat().st_mtime
        if sz == last[0] and time.time() - mt > 60:
            return
        last = (sz, mt)
        time.sleep(5)


def pending_r17s():
    """盘上已有、还没评完的 run17s 存点里最早的一个; 没有就 None。
    2026-12-14 09:55: run17s 是主线, 主循环每一步都先看它 —— 否则落在两轮之间的存点要等好几个小时才轮到。"""
    for it in (250, 500, 750, 1000, 1250, 1500):
        stem = "r17s_%d" % it
        if noise_done(stem) and verdict_of(stem).get("probe", {}).get("complete"):
            continue
        if (RUNS["r17s"] / ("model_%d.pt" % it)).is_file():
            return stem, it
    return None


def wait_ckpt(run, it, timeout_s=3 * 3600):
'''

LOOP_OLD = '''        for run, it in ORDER:
            stem = "r17%s_%d" % (run[-1], it)
'''
LOOP_NEW = '''        for run, it in ORDER:
            first = pending_r17s()
            if first and first != ("r17%s_%d" % (run[-1], it), it):
                log("run17s 有还没评的存点 → 先评 %s" % first[0])
                wait_stable(RUNS["r17s"] / ("model_%d.pt" % first[1]))
                evaluate(first[0], "r17s", first[1])
            stem = "r17%s_%d" % (run[-1], it)
'''

INLINE_OLD = '''            # 存点刚写出时大小还会变: 等到 60s 不变
            last = (-1, -1.0)
            for _ in range(30):
                sz, mt = ck.stat().st_size, ck.stat().st_mtime
                if sz == last[0] and time.time() - mt > 60:
                    break
                last = (sz, mt)
                time.sleep(5)
            evaluate(stem, run, it)
'''
INLINE_NEW = '''            wait_stable(ck)
            evaluate(stem, run, it)
'''


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    s = P.read_text(encoding="utf-8")
    if "def pending_r17s():" in s:
        print("已打过, 不重复")
        return
    for old, new in ((WAIT_OLD, WAIT_NEW), (LOOP_OLD, LOOP_NEW), (INLINE_OLD, INLINE_NEW)):
        assert s.count(old) == 1, "锚点应恰好 1 次: %r (%d)" % (old[:50], s.count(old))
        s = s.replace(old, new)
    bak = P.with_name(P.name + ".bak-r17sfirst-" + datetime.now().strftime("%Y%m%d-%H%M%S"))
    shutil.copy2(P, bak)
    P.write_text(s, encoding="utf-8")
    py_compile.compile(str(P), doraise=True)
    t = P.read_text(encoding="utf-8")
    for k in ("def pending_r17s():", "def wait_stable(ck):", "first = pending_r17s()", "wait_stable(ck)", "evaluate(first[0], \"r17s\", first[1])"):
        assert k in t, k
    print("已打补丁: %s (备份 %s)" % (P, bak.name))


if __name__ == "__main__":
    main()
