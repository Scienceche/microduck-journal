#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""核对 3 (2026-12-14 23:50; 只读): 历史黑匣子里"有 fall 事件、但 handover_real 在触发前 1.5 s 内没找到松杆交接"的那些,
把触发前 5 s 内所有 walk→stand 切换逐个列出来, 并标出 handover_real 是因为哪条规则没算它。目的: 确认 19 次这个数没漏。"""
import gzip
import json
import sys
import time
from pathlib import Path

DF = Path(r"E:\duck_work\decel_fall")
sys.path.insert(0, str(DF))
sys.stdout.reconfigure(encoding="utf-8")
import handover_real as hr  # noqa: E402

fs = hr.load([DF / "raw"])
n = len(fs)
drv = [str(f.get("policy")) == "walk" for f in fs]
hms = lambda t: time.strftime("%H:%M:%S", time.localtime(t)) + ".%02d" % int((t % 1) * 100)  # noqa: E731
falls = []
for p in sorted((DF / "raw").glob("ev_*_fall.json.gz")):
    j = json.loads(gzip.open(p, "rb").read().decode("utf-8"))
    fr = j.get("frames") or []
    falls.append(((j.get("meta") or {}).get("t_trigger_wall") or fr[-1]["wall"], p.name))
falls.sort()
rows = json.loads((DF / "handover_real_legacy.json").read_text(encoding="utf-8"))["rows"]
for t, name in falls:
    if any(0 <= t - r["wall"] <= 1.5 for r in rows):
        continue
    print("\n%s  触发倾角 → fall 事件" % name[3:18])
    for h in range(1, n - 1):
        if str(fs[h].get("policy")) != "stand" or str(fs[h - 1].get("policy")) != "walk":
            continue
        dt = t - fs[h]["wall"]
        if not (-0.2 <= dt <= 5.0):
            continue
        k = h - 1
        while k >= 0 and not drv[k]:
            k -= 1
        gap_ok = k >= 0 and fs[h]["wall"] - fs[k]["wall"] <= 0.2 * (h - k) + 0.5
        s0 = k
        while s0 > 0 and drv[s0 - 1] and fs[s0]["wall"] - fs[s0 - 1]["wall"] <= hr.GAP:
            s0 -= 1
        push = (fs[k]["wall"] - fs[s0]["wall"]) if k >= 0 else -1
        # 切换之后 1.5 s 的倾角
        tl = [x.get("tilt") for x in fs[h:h + 30] if x["wall"] - fs[h]["wall"] <= 1.5 and x.get("tilt") is not None]
        print("   切换 %s (触发前 %.2f s)  倾角 %.0f°  之前最近一段 walk %.1f s  %s  之后最大倾角 %s  记录到切换后 %.2f s" % (
            hms(fs[h]["wall"]), dt, fs[h].get("tilt") or -1, push, "" if gap_ok else "(与推杆之间记录断开)",
            ("%.0f°" % max(tl)) if tl else "—", (fs[h + 30 - 1]["wall"] - fs[h]["wall"]) if h + 30 <= n else 0.0))
