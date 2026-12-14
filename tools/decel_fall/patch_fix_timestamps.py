#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""把几个脚本头里"跑到真实时钟前面"的时间戳改成实际时间 (2026-12-14 10:40)。可重复执行。

依据 (备份文件名里的时间 = 打补丁的真实时间):
  loop_probe.py.bak-leak-20261214-102404          → 探针泄漏补丁 10:24 (脚本里写的是 10:30)
  bak/noise_leak_20261214-102500                  → 作废噪声维 10:25 (脚本里写的是 10:35)
  queue4_eval.py.bak-remeasure-20261214-102531    → ORDER 重排 10:25 (脚本里写的是 10:38)
  queue4_eval.py.bak-getup-20261214-102654        → 起身补丁 10:26 (脚本里写的是 10:45)
  openloop_why_flip.py / openloop_noise.py / handover_step.py 是 10:30 / 10:34 / 10:36 写的 (头里写 10:35 / 10:50 / 10:55)
只改注释和文档串, 不动任何逻辑。queue4_eval.py 正被队列进程使用: Python 已把源码读进内存, 改注释不影响运行中的进程,
行数也不变。每处替换都断言出现次数。
"""
import py_compile
import sys
from pathlib import Path

DF = Path(r"E:\duck_work\decel_fall")
EDITS = [  # (文件, 旧串, 新串, 期望出现次数)
    ("patch_loop_probe_leak.py", "2026-12-14 10:30", "2026-12-14 10:24", 3),
    ("loop_probe.py", "2026-12-14 10:30", "2026-12-14 10:24", 2),
    ("invalidate_noise_rows.py", "2026-12-14 10:35", "2026-12-14 10:25", 1),
    ("patch_queue4_remeasure.py", "2026-12-14 10:38", "2026-12-14 10:25", 2),
    ("queue4_eval.py", "2026-12-14 10:38", "2026-12-14 10:25", 1),
    ("patch_queue4_getup_r17s.py", "2026-12-14 10:45", "2026-12-14 10:26", 2),
    ("queue4_eval.py", "2026-12-14 10:45", "2026-12-14 10:26", 1),
    ("openloop_why_flip.py", "2026-12-14 10:35", "2026-12-14 10:30", 1),
    ("openloop_noise.py", "2026-12-14 10:50", "2026-12-14 10:34", 1),
    ("handover_step.py", "2026-12-14 10:55", "2026-12-14 10:36", 1),
]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    texts = {}
    for name, old, new, want in EDITS:
        s = texts.get(name)
        if s is None:
            s = texts[name] = (DF / name).read_text(encoding="utf-8")
        if old not in s and new in s:
            print("已改过: %-28s %s" % (name, new))
            continue
        assert s.count(old) == want, "%s: %r 应恰好 %d 次, 实际 %d" % (name, old, want, s.count(old))
        texts[name] = s.replace(old, new)
    for name, s in texts.items():
        p = DF / name
        before = p.read_text(encoding="utf-8").count("\n")
        if s != p.read_text(encoding="utf-8"):
            p.write_text(s, encoding="utf-8")
            py_compile.compile(str(p), doraise=True)
            t = p.read_text(encoding="utf-8")                      # 回读核对
            assert t.count("\n") == before, name
            for _, old, _, _ in (e for e in EDITS if e[0] == name):
                assert old not in t, (name, old)
            print("已改: %-28s 行数不变 (%d)" % (name, before))


if __name__ == "__main__":
    main()
