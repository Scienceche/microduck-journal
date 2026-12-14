#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""打印一次真机「减速摔」的 walk→stand 交接前后逐帧原始记录 (只读, 2026-12-14)。

选帧口径与 real_state_replay.load_handovers 相同: 交接后 20 帧内 tilt>45° 且期间没切技能。
用法: python show_fall_handover.py <事件名前缀> [前 N 帧=12] [后 M 帧=22] [第几次减速摔=1]
目标/关节角均为线序 [L髋偏航, L髋侧摆, L髋俯仰, L膝, L踝 | 颈头4 | 嘴 | R髋偏航, R髋侧摆, R髋俯仰, R膝]。
目标已减去各自槽位的 HOME (walk: -0.0873/-0.4579/0.453; stand: -0.0873/-0.3350/0.3315) = 网络原始输出量级。
"""
import glob
import gzip
import json
import sys

RAW = "E:/duck_work/decel_fall/raw"
HOME_W = [0, -0.0873, -0.4579, -0.0049, 0.453, 0.3491, 0.3491, 0, 0, 0, 0.0873, 0.4579, 0.0049, -0.453]
HOME_S = [0, -0.0873, -0.3350, -0.0049, 0.3315, 0.3491, 0.3491, 0, 0, 0, 0.0873, 0.3350, 0.0049, -0.3315]
SKILLS = ("roulad", "kick", "ground", "sit", "pick", "spin", "swizzle", "crouch")
ev = sys.argv[1]
pre = int(sys.argv[2]) if len(sys.argv) > 2 else 12
post = int(sys.argv[3]) if len(sys.argv) > 3 else 22
want = int(sys.argv[4]) if len(sys.argv) > 4 else 1
ps = glob.glob(RAW + "/ev_*" + ev + "*.json.gz")
assert len(ps) == 1, ps
fs = json.loads(gzip.open(ps[0], "rb").read().decode("utf-8"))["frames"]
hits = []
for i in range(1, len(fs) - 25):
    if fs[i].get("policy") != "stand" or fs[i - 1].get("policy") != "walk":
        continue
    fell = False
    for k in range(20):
        f = fs[i + k]
        if any(s in str(f.get("policy") or "") for s in SKILLS):
            break
        if f["tilt"] is not None and f["tilt"] > 45:
            fell = True
            break
    if fell:
        hits.append(i)
print("事件", ps[0].split("ev_")[-1], "帧数", len(fs), "减速摔交接帧:", hits)
i0 = hits[want - 1]
cols = [2, 3, 4, 12, 13]
print("帧  槽位     间隔s  倾角°  V_min | 网络原始输出(目标-HOME): L髋俯  L膝   L踝  R髋俯  R膝 | 关节角(绝对): L髋俯  L膝   L踝  R髋俯  R膝 | |Δtg|")
prev = None
for i in range(max(0, i0 - pre), min(len(fs), i0 + post)):
    f = fs[i]
    pol = str(f.get("policy"))
    tg = f.get("tg") or []
    q = f.get("q") or []
    home = HOME_S if pol.startswith("stand") else HOME_W
    dt = (f["wall"] - fs[i - 1]["wall"]) if f.get("wall") and fs[i - 1].get("wall") else float("nan")
    tgl = [tg[k] - home[k] for k in cols] if len(tg) >= 14 else [float("nan")] * 5
    ql = [q[k] for k in cols] if len(q) >= 14 else [float("nan")] * 5
    d = sum(abs(tgl[k] - prev[k]) for k in range(5)) / 5 if prev is not None and len(tg) >= 14 else float("nan")
    print("%3d %-8s %5.3f %6.1f %5.2f |                          %6.2f %6.2f %6.2f %6.2f %6.2f |                %6.2f %6.2f %6.2f %6.2f %6.2f | %.3f%s" % (
        i - i0, pol[:8], dt, f.get("tilt") if f.get("tilt") is not None else float("nan"), f.get("V_min") or float("nan"),
        *tgl, *ql, d, "  <-- 交接" if i == i0 else ""))
    if len(tg) >= 14:
        prev = tgl
