#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""再缩小一步 (2026-12-14 21:05): 打印 run 与拼接后路径的 repr —— diag_queue5 里 is_file=False, diag_path_vs_os 里同样的式子 True, 只能是某个字符串里藏着看不见的东西。"""
import sys
from pathlib import Path

sys.path.insert(0, r"E:\duck_work\decel_fall")
sys.stdout.reconfigure(encoding="utf-8")
import queue5_eval as q5  # noqa: E402

print("RUNS repr:", repr(q5.RUNS))
print("DW repr:", repr(str(q5.DW)))
for run in q5.RUNS:
    joined = "%s_dir.txt" % run
    p = q5.DW / joined
    p2 = q5.DW / "run17u_dir.txt"
    print("run=%r joined=%r p=%r p.is_file=%s | 硬编码 p2=%r is_file=%s" % (run, joined, str(p), p.is_file(), str(p2), p2.is_file()))
    print("  joined 的字节:", joined.encode())
