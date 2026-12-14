#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""只读诊断 (2026-12-14 21:03): 队列 5 起了 2.5 小时没出任何结果 (q5.log 只有"等待中"), 查它为什么没找到 run17u 的存点。
直接 import queue5_eval, 逐个调它自己的函数 (run_dir / ckpt_path / training_over), 再看 light() 应该写的日志文件在不在。"""
import sys
from pathlib import Path

sys.path.insert(0, r"E:\duck_work\decel_fall")
sys.stdout.reconfigure(encoding="utf-8")
import queue5_eval as q5  # noqa: E402

print("DW =", q5.DW, " 存在:", q5.DW.is_dir())
print("LOGS =", q5.LOGS, " 存在:", q5.LOGS.is_dir())
for run in q5.RUNS:
    p = q5.DW / ("%s_dir.txt" % run)
    print("%s_dir.txt: is_file=%s bytes=%s 内容=%r" % (run, p.is_file(), p.stat().st_size if p.is_file() else -1,
                                                        p.read_text(encoding="utf-8") if p.is_file() else ""))
    rd = q5.run_dir(run)
    print("  run_dir(%s) = %r  is_dir=%s" % (run, rd, bool(rd and rd.is_dir())))
    for it in q5.ITERS:
        ck = q5.ckpt_path(run, it)
        print("    model_%-4d pt: %s" % (it, bool(ck and ck.is_file())))
print("training_over() =", q5.training_over())
print("q5_table.json 存在:", q5.TABLE.is_file())
for f in sorted(q5.VD.glob("q5_r17u_*")):
    print("  verdicts/%s  %d B" % (f.name, f.stat().st_size))
