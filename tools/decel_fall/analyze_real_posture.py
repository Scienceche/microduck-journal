#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""真机两槽位的实际站姿(2026-12-14, 只读)。

问题: 仿真重映射假设"walk 槽用契约 HOME(-0.4579/0.453, 蹲), stand 槽用 STAND3
(-0.335/0.3315, 直)"。用黑匣子里真机的关节角直接验证:
  - 行走帧(policy=walk, tilt<15°) 的髋俯仰/踝中位数
  - 站立帧(policy=stand 且已持续≥1.5s, tilt<10°) 的中位数
两套契约只在 髋俯仰/踝 上相差 ~0.12 rad, 其余关节相同 → 看这四个关节即可分辨。
q 序(14): [左腿5, 颈头4, 右腿5] = l_hy, l_hr, l_hp, l_knee, l_ankle, n_pitch, h_pitch, h_yaw, h_roll,
          r_hy, r_hr, r_hp, r_knee, r_ankle
"""
import gzip
import json
import statistics as st
from pathlib import Path

RAW = Path(__file__).parent / "raw"
JOINTS = {2: "左髋俯仰", 4: "左踝", 11: "右髋俯仰", 13: "右踝", 3: "左膝", 12: "右膝"}
HOME_W = {2: -0.4579, 4: 0.453, 11: 0.4579, 13: -0.453}
HOME_S = {2: -0.335, 4: 0.3315, 11: 0.335, 13: -0.3315}
HZ = 20

walk, stand = [], []
n_ev = 0
for p in sorted(RAW.glob("ev_*.json.gz")):
    d = json.loads(gzip.open(p, "rb").read().decode("utf-8"))
    fs = d["frames"]
    n_ev += 1
    run_pol, run_len = None, 0
    for i, f in enumerate(fs):
        pol = f.get("policy")
        q = f.get("q") or []
        if len(q) != 14:
            continue
        if pol == run_pol:
            run_len += 1
        else:
            run_pol, run_len = pol, 1
        if pol == "walk" and f["tilt"] < 15:
            walk.append(q)
        # stand 槽且已持续 ≥1.5s(30 帧) = 真站稳了
        if pol == "stand" and run_len >= 30 and f["tilt"] < 10:
            stand.append(q)

print("事件数 %d; 行走帧 %d; 站稳帧 %d" % (n_ev, len(walk), len(stand)))
print("%-8s %10s %10s | %9s %9s   判读" % ("关节", "行走中位", "站稳中位", "契约walk", "STAND3"))
for i, name in JOINTS.items():
    mw = st.median(x[i] for x in walk) if walk else float("nan")
    ms = st.median(x[i] for x in stand) if stand else float("nan")
    note = ""
    if i in HOME_W:
        dw_s = abs(ms - HOME_S[i])
        dw_w = abs(ms - HOME_W[i])
        note = "站稳 closer to %s (Δ=%+.3f)" % ("STAND3" if dw_s < dw_w else "walk契约", ms - HOME_S[i] if dw_s < dw_w else ms - HOME_W[i])
    print("%-8s %10.3f %10.3f | %9.4f %9.4f   %s" % (name, mw, ms, HOME_W.get(i, float("nan")), HOME_S.get(i, float("nan")), note))
