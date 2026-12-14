#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""第二批时间戳改正 (2026-12-14 11:25): 又有几个脚本头里的时间写到了真实时钟前面 1–2 分钟。可重复执行。
依据 (备份文件名 / 备份目录里的时间 = 打补丁的真实时间):
  queue4_eval.py.bak-r17t-20261214-110820            → run17t 纳入队列 11:08 (脚本里原写 11:10, 11:09 已改)
  queue4_eval.py.bak-getupnom-20261214-111941        → 起身只量标称档 11:19 (脚本里写的是 11:21)
  stand_slot_verdict.py.bak-getupcache-20261214-112144 → 起身结果缓存 11:21 (脚本里写的是 11:23)
只改注释和文档串, 不动逻辑。queue4_eval.py / stand_slot_verdict.py 正被队列进程使用: Python 已把源码读进内存, 改注释不影响运行中的进程, 行数也不变。
"""
import py_compile
import sys
from pathlib import Path

DF = Path(r"E:\duck_work\decel_fall")
EDITS = [  # (文件, 旧串, 新串, 期望出现次数)
    ("patch_queue4_getup_nominal.py", "2026-12-14 11:21", "2026-12-14 11:19", 2),
    ("queue4_eval.py", "2026-12-14 11:21", "2026-12-14 11:19", 1),
    ("patch_verdict_getup_cache.py", "2026-12-14 11:23", "2026-12-14 11:21", 2),
    ("stand_slot_verdict.py", "2026-12-14 11:23", "2026-12-14 11:21", 1),
    # 上一批: 顺手核对已改 (出现次数应为 0)
    ("patch_queue4_getup_nominal.py", "model_750_lag12.json", "model_750_kp2_lag12.json", 1),
]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    texts = {}
    for name, old, new, want in EDITS:
        s = texts.get(name)
        if s is None:
            s = texts[name] = (DF / name).read_text(encoding="utf-8")
        if old not in s and new in s:
            print("已改过: %-32s %s" % (name, new))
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
            print("已改: %-32s 行数不变 (%d)" % (name, before))


if __name__ == "__main__":
    main()
