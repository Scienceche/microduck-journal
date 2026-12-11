#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""分析 12-10/11 验收窗口的黑匣子事件: 每次倒地的姿态、挣脱时长、头贴地段。"""
import glob
import gzip
import json
from pathlib import Path

FILES = sorted(glob.glob(r"C:\duck_work\shadow_period\fall_recs\accept_1210\*.gz"))

evs = []
for f in FILES:
    d = json.loads(gzip.open(f).read())
    m = d.get("meta") or {}
    name = Path(f).name
    suffix = name.split("_", 2)[2].rsplit(".", 1)[0]  # e.g. 599_fall
    ftype = suffix.split("_", 1)[1] if "_" in suffix else "?"
    trig = m.get("t_trigger_wall", 0)
    evs.append((trig, ftype, m, d.get("frames") or []))

evs.sort()
print("共 %d 个事件(按触发时间排序)\n" % len(evs))

# 倒地段: type=fall 且触发倾角>40° 视为真倒地; <15° 视为检测器抖动
for trig, ftype, m, frames in evs:
    tilt = m.get("tilt_trigger", m.get("tilt", -1))
    vmin = m.get("V_min", m.get("V_min_trigger"))
    extra = ""
    if frames:
        # 帧里找头贴地(g_x>0.5)占比与末帧倾角
        gxs = [(fr.get("gx") or 0) for fr in frames]
        head_stuck_pct = 100 * sum(1 for x in gxs if x > 0.5) // max(len(gxs), 1)
        t_end = frames[-1].get("wall", trig)
        dur = t_end - (frames[0].get("wall", trig) if frames else trig)
        extra = " 帧窗=%.1fs 头贴地占比=%d%%" % (dur, head_stuck_pct)
    print("%s %-10s tilt=%3.0f V_min=%s%s" % (
        "_" .join(Path(str(trig)).name for _ in [0]) if False else "%.0f" % trig,
        ftype, tilt or -1, vmin if vmin is not None else "-", extra))

print("\n(时间戳为 epoch 秒; 两相邻事件差即为该状态持续时间)")
