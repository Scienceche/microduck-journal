#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""分析 坐下起来不利索1.json: 分段(按 policy 字段), 倾角轨迹, 腿部关节起坐轨迹,
目标跟踪滞后, 关节速度峰值, 起身尝试次数(膝关节屈伸周期)。"""
import json
import math
from pathlib import Path

FP = Path(r"C:\duck_work\shadow_period\fall_recs\坐下起来不利索1.json")
d = json.loads(FP.read_text(encoding="utf-8"))
samples = d.get("samples") if isinstance(d, dict) else d
n = len(samples)
t0 = samples[0]["t"]
print("帧数=%d 时长=%.1fs" % (n, samples[-1]["t"] - t0))

IDS = {20: "L_yaw", 21: "L_roll", 22: "L_pitch", 23: "L_knee", 24: "L_ank",
       30: "neck", 31: "h_pitch", 32: "h_yaw", 33: "h_roll", 34: "mouth",
       10: "R_yaw", 11: "R_roll", 12: "R_pitch", 13: "R_knee", 14: "R_ank"}
JID = {v: k for k, v in IDS.items()}


def col(name, s):
    ids = s["joint_ids"]
    if name in JID and JID[name] in ids:
        i = ids.index(JID[name])
        return i
    return None


def get(name, field, s):
    i = col(name, s)
    if i is None:
        return None
    arr = s.get(field) or []
    return arr[i] if i < len(arr) else None


# ---- 1. policy 分段 ----
segs = []
cur = None
for s in samples:
    p = str(s.get("policy"))
    if cur is None or cur[0] != p:
        cur = [p, s["t"], s["t"]]
        segs.append(cur)
    else:
        cur[2] = s["t"]
print("\n[policy 分段]")
for p, a, b in segs:
    print("  %-14s %.2fs ~ %.2fs  (%.2fs)" % (p, a - t0, b - t0, b - a))

# ---- 2. 倾角轨迹(每秒采样) ----
print("\n[倾角/膝关节 轨迹] (t, tilt°, L_knee, R_knee, L_pitch, fallen)")
step = max(1, n // 40)
for i in range(0, n, step):
    s = samples[i]
    g = s.get("gravity") or [0, 0, -1]
    gz = -max(-1.0, min(1.0, g[2]))
    tilt = math.degrees(math.acos(gz)) if abs(gz) <= 1 else 0.0
    print("  t=%5.1f  tilt=%5.1f°  Lknee=%+.2f Rknee=%+.2f  Lpitch=%+.2f  fallen=%s pol=%s" % (
        s["t"] - t0, tilt,
        get("L_knee", "joints", s) or 0, get("R_knee", "joints", s) or 0,
        get("L_pitch", "joints", s) or 0, s.get("fallen"), s.get("policy")))

# ---- 3. 起身阶段细看: 找膝关节从屈到伸的区间 ----
knee = [(s["t"] - t0, (get("L_knee", "joints", s) or 0) + (get("R_knee", "joints", s) or 0)) for s in samples]
if knee:
    kmin_t = min(knee, key=lambda x: x[1])[0]
    print("\n膝关节合计最小(坐得最深)时刻: t=%.1fs" % kmin_t)

# ---- 4. 目标跟踪滞后与速度峰值(全程) ----
print("\n[目标-实测偏差 |err| 与速度峰值]")
for nm in ("L_pitch", "L_knee", "L_ank", "R_pitch", "R_knee", "R_ank", "neck"):
    errs, vps = [], []
    for s in samples:
        j = get(nm, "joints", s)
        tg = get(nm, "targets", s)
        v = get(nm, "velocities", s)
        if j is not None and tg is not None:
            errs.append(abs(tg - j))
        if v is not None:
            vps.append(abs(v))
    if errs:
        print("  %-7s |err| 均值 %.2f 最大 %.2f rad | 角速峰值 %.1f rad/s" % (
            nm, sum(errs) / len(errs), max(errs), max(vps) if vps else -1))

# ---- 5. 屈伸周期计数(起身尝试次数) ----
flex = []
thresh = -0.9
inside = False
for tt, k in knee:
    if k < thresh and not inside:
        inside = True
        flex.append([tt, tt])
    elif k >= thresh and inside:
        inside = False
        flex[-1][1] = tt
if inside:
    flex[-1][1] = knee[-1][0]
print("\n[膝关节合计 < %.1f rad 的屈曲段(起身尝试)]" % thresh)
for a, b in flex:
    print("  %.1fs ~ %.1fs (%.1fs)" % (a, b, b - a))
