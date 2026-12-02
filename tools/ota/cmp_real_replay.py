#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""对比修复后的真实回放结果(run15@2000 vs run16@750), 重点看每段起身耗时。"""
import json
from pathlib import Path

r15 = json.loads(Path(r"C:\duck_work\replay_run15_2000_real.json").read_text(encoding="utf-8"))
r16 = json.loads(Path(r"C:\duck_work\replay_run16_750_real.json").read_text(encoding="utf-8"))

print("%-30s %-10s %8s %8s %8s" % ("来源", "姿态", "run15(s)", "run16(s)", "差值"))
print("-" * 70)
for a, b in zip(r15["falls"], r16["falls"]):
    assert a["src"] == b["src"]
    t15, t16 = a["rise_s"], b["rise_s"]
    d = (t16 - t15) if (t15 is not None and t16 is not None) else 0.0
    print("%-30s %-10s %8s %8s %+8.2f" % (
        a["src"][:30], a["posture"], str(t15), str(t16), d))

def avg(falls, pred):
    xs = [f["rise_s"] for f in falls if pred(f) and f["rise_s"] is not None]
    return (sum(xs) / len(xs), max(xs), len(xs)) if xs else (0, 0, 0)

for label, pred in [
    ("全部 30 段", lambda f: True),
    ("11-26 四姿态 (19 段)", lambda f: "摔倒" not in f["src"]),
    ("12-01 趴着卡头 (6 段)", lambda f: "头贴地" in f["src"]),
    ("12-03 仰面偏左死锁 (5 段)", lambda f: "卡住状态" in f["src"]),
]:
    m15, x15, n = avg(r15["falls"], pred)
    m16, x16, _ = avg(r16["falls"], pred)
    print("\n[%s] (n=%d): run15 均值 %.2fs (最大 %.2fs) | run16 均值 %.2fs (最大 %.2fs)" % (
        label, n, m15, x15, m16, x16))
