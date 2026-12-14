#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""诊断 (2026-12-14 23:22): patch_release_real_v2.py 的"回中识别"锚点在文件里数到 0 次 —— 逐行找出是哪一行对不上。只读。"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, r"E:\duck_work\decel_fall")
import patch_release_real_v2 as pp  # noqa: E402

s = pp.P.read_bytes()
print("文件字节 %d, CRLF %d 个, LF %d 个" % (len(s), s.count(bytes([13, 10])), s.count(bytes([10]))))
t = s.decode("utf-8")
for ln in pp.OLD3.split("\n"):
    n_raw = t.count(ln)
    n_uni = t.replace("\r\n", "\n").count(ln)
    print("%d / %d  %r" % (n_raw, n_uni, ln[:100]))
lines = t.replace("\r\n", "\n").split("\n")
for k, ln in enumerate(lines):
    if 'p, p1 = str(fs[i].get("policy"))' in ln:
        for j in range(k, k + 12):
            print("%4d %r" % (j + 1, lines[j][:110]))
        break
