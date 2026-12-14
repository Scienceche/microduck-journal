#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""最小复现 (2026-12-14 21:04): Path.is_file() 与 os.path.isfile() 对 E:\duck_work\run17u_dir.txt 的结果是否不同; import queue5_eval 前后是否不同。"""
import os
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
S = r"E:\duck_work\run17u_dir.txt"
for tag in ("import 前",):
    p = Path(S)
    print(tag, "Path.is_file:", p.is_file(), "| os.path.isfile:", os.path.isfile(S))
    try:
        print("   os.stat size:", os.stat(S).st_size)
    except OSError as e:
        print("   os.stat 异常:", repr(e))
    try:
        print("   Path.stat size:", p.stat().st_size)
    except OSError as e:
        print("   Path.stat 异常:", repr(e))
sys.path.insert(0, r"E:\duck_work\decel_fall")
import queue5_eval as q5  # noqa: E402

p2 = q5.DW / "run17u_dir.txt"
print("import 后 q5.DW repr:", repr(str(q5.DW)), "bytes:", str(q5.DW).encode())
print("import 后 Path.is_file:", p2.is_file(), "| os.path.isfile:", os.path.isfile(str(p2)))
print("cwd:", os.getcwd())
print("同目录其它文件 run17t_dir.txt:", (q5.DW / "run17t_dir.txt").is_file(), (Path(r"E:\duck_work") / "run17t_dir.txt").is_file())
