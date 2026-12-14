#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""打印一次真机 walk→stand 交接前后的逐帧原始记录 (只读, 2026-12-14): 策略槽位/倾角/线序目标与关节角/电压/帧间隔。

用法: python show_fall_event.py <事件名前缀> [前 N 帧] [后 M 帧]
线序: [0..4]=左腿(偏航,侧摆,俯仰,膝,踝) [5..8]=颈头 [9]=嘴 [10..13]=右腿(偏航,侧摆,俯仰,膝); 黑匣子只存前 14 (右踝缺)
"""
import glob
import gzip
import json
import sys

RAW = r"E:\duck_work\decel_fall\raw"
ev = sys.argv[1]
pre = int(sys.argv[2]) if len(sys.argv) > 2 else 8
post = int(sys.argv[3]) if len(sys.argv) > 3 else 16
ps = glob.glob(RAW + "\ev_*" + ev + "*.json.gz")
assert len(ps) == 1, ps
fs = json.loads(gzip.open(ps[0], "rb").read().decode("utf-8"))["frames"]
idx = [i for i in range(1, len(fs)) if fs[i].get("policy") == "stand" and fs[i - 1].get("policy") == "walk"]
print("事件", ps[0].split("ev_")[-1], "帧数", len(fs), "walk→stand 交接帧:", idx[:12])
i0 = idx[0]
print("帧  槽位     间隔s   倾角°  V_min | 目标(线序): L髋俯 L膝  L踝  R髋俯 R膝 | 关节角:      L髋俯  L膝  L踝  R髋俯 R膝 | |Δtg|腿")
prev = None
for i in range(max(0, i0 - pre), min(len(fs), i0 + post)):
    f = fs[i]
    tg = f.get("tg") or []
    q = f.get("q") or []
    dt = (f["wall"] - fs[i - 1]["wall"]) if f.get("wall") and fs[i - 1].get("wall") else float("nan")
    legs = [2, 3, 4, 12, 13]
    tgl = [tg[k] - h for k, h in zip(legs, [-0.0873, -0.4579, 0.453, 0.0873, 0.4579])] if len(tg) >= 14 else [float("nan")] * 5
    ql = [q[k] for k in legs] if len(q) >= 14 else [float("nan")] * 5
    d = sum(abs(tgl[k] - prev[k]) for k in range(5)) / 5 if prev is not None and len(tg) >= 14 else float("nan")
    print("%3d %-7s %6.3f %6.1f %5.2f |   %6.2f %6.2f %6.2f %6.2f %6.2f |        %6.2f %6.2f %6.2f %6.2f %6.2f | %.3f%s" % (
        i - i0, f.get("policy"), dt, f.get("tilt") if f.get("tilt") is not None else float("nan"), f.get("V_min") or float("nan"),
        *tgl, *ql, d, "  <-- 交接" if i == i0 else ""))
    if len(tg) >= 14:
        prev = tgl
