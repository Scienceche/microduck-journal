#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""核对 2 (2026-12-14 23:45; 只读): 历史黑匣子的每一个 fall 事件, 触发前 1.5 s 内 handover_real 有没有一次松杆交接。
目的: 确认"19 次"没漏 —— 漏的话会出现在"有 fall 事件、但 1.5 s 内没有交接"的那一批里, 再用 hoc 的表去对。"""
import gzip
import json
import sys
import time
from pathlib import Path

DF = Path(r"E:\duck_work\decel_fall")
sys.path.insert(0, str(DF))
sys.stdout.reconfigure(encoding="utf-8")

rows = json.loads((DF / "handover_real_legacy.json").read_text(encoding="utf-8"))["rows"]
falls = []
for p in sorted((DF / "raw").glob("ev_*_fall.json.gz")):
    j = json.loads(gzip.open(p, "rb").read().decode("utf-8"))
    fs = j.get("frames") or []
    t = (j.get("meta") or {}).get("t_trigger_wall") or (fs[-1]["wall"] if fs else None)
    falls.append((t or 0, p.name, len(fs), j.get("meta", {}).get("tilt_trigger"), j.get("meta", {}).get("phase_trigger")))
falls.sort()
hms = lambda t: time.strftime("%H:%M:%S", time.localtime(t))  # noqa: E731
n_with = 0
for t, name, nf, tt, ph in falls:
    before = [r for r in rows if 0 <= t - r["wall"] <= 1.5]
    near = [r for r in rows if -1.5 < t - r["wall"] <= 0]
    if before:
        n_with += 1
    print("%s  触发倾角 %-5s  环形缓冲 %3d 帧  | 1.5 s 内的松杆交接: %s%s" % (
        name[3:18], tt, nf, ", ".join("%s(最大倾角 %.0f°, %s)" % (r["t_handover"], r["max_tilt"] or -1, "记满" if r["full"] else "记录断开") for r in before) or "无",
        ("  | 触发后 %.1f s 才交接" % (-min(t - r["wall"] for r in near))) if near else ""))
print("\nfall 事件 %d 个; 触发前 1.5 s 内有松杆交接的 %d 个" % (len(falls), n_with))
