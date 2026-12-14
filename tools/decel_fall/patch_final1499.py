#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""队列4 + 日志生成脚本 补丁 (2026-12-14 12:25): 训练跑满 1500 迭代时最后的存点名是 model_1499.pt (迭代号 0..1499), 不是 model_1500.pt。可重复执行。

为什么: run17s 12:24 跑完, 最后一个存点是 model_1499.pt (run16 跑满 1200 迭代时最后是 model_1199.pt, 同一规矩)。
  队列的 ORDER / pending_r17s 和日志的横向表里我写的是 1500 —— 队列会一直等一个不会出现的文件 (直到 14 小时 DEADLINE), 最后一个存点也没人评。
改法: 队列里三处、日志生成脚本里四处 1500 → 1499; 队列里补一行注释说明。
守则 §1: 落盘执行; 锚点 assert; 备份; py_compile; 回读核对 (只查存点名元组里不再有 1500)。打完要重启队列才生效 (探针按变体断点续跑)。
(前两版栽在"已打过"的判断和一条写得太宽的断言上; 这一版按"新串已在即跳过"逐条判断。)
"""
import py_compile
import shutil
import sys
from datetime import datetime
from pathlib import Path

DF = Path(r"E:\duck_work\decel_fall")
BS = chr(92)
Q = DF / "queue4_eval.py"
G = DF / "patch_journal_sec8.py"
NOTE = "# 2026-12-14 12:25: 训练跑满 1500 迭代时最后的存点名是 model_1499.pt (迭代号 0..1499; run16 跑满时是 model_1199.pt), 所以这里到 1499 为止。\n"
NOTE_OLD = NOTE.replace("12:25", "12:27")                      # 第一版写进去的那行 (时间写快了 2 分钟)
ORDER_NEW = 'ORDER = [("r17s", 250), ("r17s", 500), ("r17s", 750), ("r17s", 1000), ("r17s", 1250), ("r17s", 1499)] + ' + BS + '\n'
Q_EDITS = [
    ('("r17s", 1250), ("r17s", 1500)] + ' + BS + '\n', '("r17s", 1250), ("r17s", 1499)] + ' + BS + '\n'),
    ('for it in (250, 500, 750, 1000, 1250, 1500)] if RUNS["r17t"].is_dir() else []) + [',
     'for it in (250, 500, 750, 1000, 1250, 1499)] if RUNS["r17t"].is_dir() else []) + ['),
    ('        for it in (250, 500, 750, 1000, 1250, 1500):\n            stem = "%s_%d" % (run, it)',
     '        for it in (250, 500, 750, 1000, 1250, 1499):\n            stem = "%s_%d" % (run, it)'),
]
G_EDITS = [
    ('("r17s_1500", "r17s_1500")', '("r17s_1499", "r17s_1499")'),                    # loop_x_table 的列
    ('("r17t_1500", "r17t_1500")', '("r17t_1499", "r17t_1499")'),
    ('("r17s_1500", "交接态重置池·从 r17n@500")', '("r17s_1499", "交接态重置池·从 r17n@500")'),   # §8.7 老候选表 cand_table() 的行
    ('for it in (250, 500, 750, 1000, 1250, 1500)', 'for it in (250, 500, 750, 1000, 1250, 1499)'),   # cand_summary_table: r17s / r17t 两行
]
Q_FORBID = ['("r17s", 1500)', '(250, 500, 750, 1000, 1250, 1500)']
G_FORBID = ['"r17s_1500"', '"r17t_1500"', '(250, 500, 750, 1000, 1250, 1500)']


def patch(p, edits, forbid):
    s0 = p.read_text(encoding="utf-8")
    s = s0
    n = 0
    for old, new in edits:
        if old not in s:
            assert new in s, "%s: 旧串不在、新串也不在: %r" % (p.name, old[:50])
            continue
        s = s.replace(old, new)
        n += 1
    if p is Q:                                                   # 注释行: 有旧版就改时间; 都没有就插在 ORDER 行前
        if NOTE_OLD in s:
            s = s.replace(NOTE_OLD, NOTE)
            n += 1
        elif NOTE not in s:
            assert s.count(ORDER_NEW) == 1
            s = s.replace(ORDER_NEW, NOTE + ORDER_NEW)
            n += 1
        assert NOTE in s and s.index(NOTE) < s.index(ORDER_NEW)
    for x in forbid:
        assert x not in s, "%s: 仍含 %r" % (p.name, x)
    if s == s0:
        print("已打过, 不重复: %s" % p.name)
        return
    bak = p.with_name(p.name + ".bak-final1499-" + datetime.now().strftime("%Y%m%d-%H%M%S"))
    shutil.copy2(p, bak)
    p.write_text(s, encoding="utf-8")
    py_compile.compile(str(p), doraise=True)
    t = p.read_text(encoding="utf-8")                            # 回读核对
    assert t == s and not any(x in t for x in forbid)
    print("已打补丁: %s (备份 %s; %d 处)" % (p, bak.name, n))


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    patch(Q, Q_EDITS, Q_FORBID)
    patch(G, G_EDITS, G_FORBID)
    t = Q.read_text(encoding="utf-8")
    print("queue4_eval.py 里的 1499 行:")
    for i, ln in enumerate(t.split("\n")):
        if "1499" in ln:
            print("   %d: %s" % (i + 1, ln.strip()[:140]))


if __name__ == "__main__":
    main()
