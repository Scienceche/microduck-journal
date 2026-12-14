# -*- coding: utf-8 -*-
"""只读(CPU): 真机静站 6Hz 处 舵机对目标的响应 (2026-12-14)。
目标 a(tg) 是策略输出, 关节角 q 是舵机跟踪结果。在 6.1Hz 频点上算跨段平均的 互谱/自谱:
   增益 |H| = sqrt(Pqq/Paa), 相位 lag = -angle(A* · Q), 相干 γ²。→ 真机舵机+腿在这个频率的传递函数的一个点。
只用活数据(剔除卡住的旧帧)。信号: 左髋俯仰 / 左踝 / 左膝。"""
import gzip
import json
from pathlib import Path

import numpy as np

RAW = Path(r"E:\duck_work\decel_fall\raw")
HOME_S = {2: -0.335, 3: -0.0049, 4: 0.3315, 12: 0.335, 13: 0.0049}
L, DT = 30, 0.06
f = np.fft.rfftfreq(L, DT)
JOINTS = [("L髋俯仰", 2), ("L膝", 3), ("L踝", 4), ("R髋俯仰", 12), ("R膝", 13)]
segs = []
for p in sorted(RAW.glob("ev_*.json.gz")):
    fs = json.loads(gzip.open(p, "rb").read().decode("utf-8"))["frames"]
    cur, since, run = None, 999, []
    for fr in fs:
        tg, q, pol = fr.get("tg") or [], fr.get("q") or [], fr.get("policy")
        since = 0 if pol != cur else since + 1
        cur = pol
        ok = len(tg) == 14 and len(q) == 14 and pol == "stand" and since >= 10 and fr["tilt"] is not None and fr["tilt"] < 10 and fr.get("wall")
        if ok:
            run.append([fr["wall"], tg, q])
        else:
            if len(run) >= L:
                segs.append(run)
            run = []
    if len(run) >= L:
        segs.append(run)
# 去重(同一时刻只留一份) + 剔旧帧
seen, use = set(), []
for run in segs:
    key = round(run[0][0], 1)
    if key in seen:
        continue
    seen.add(key)
    a0 = np.array([r[1][2] - HOME_S[2] for r in run[:L]])
    q0 = np.array([r[2][2] for r in run[:L]])
    if a0.std() >= 0.01 or q0.std() >= 0.003:
        use.append(run[:L])
print("活数据静站段: %d (去重并剔除旧帧后)" % len(use))
acc = {n: [] for n, _ in JOINTS}
for run in use:
    t = np.array([r[0] for r in run]); t -= t[0]
    g = np.arange(L) * DT
    for n, k in JOINTS:
        a = np.interp(g, t, [r[1][k] - HOME_S[k] for r in run]); q = np.interp(g, t, [r[2][k] for r in run])
        a -= a.mean(); q -= q.mean()
        w = np.hanning(L)
        A = np.fft.rfft(a * w); Q = np.fft.rfft(q * w)
        acc[n].append((A, Q))
print("各频点: 增益 |H|=sqrt(Pqq/Paa), 相位(度, q 滞后 a 为正), 相干 γ² ;  跨段平均")
for n, _ in JOINTS:
    A = np.array([x[0] for x in acc[n]]); Q = np.array([x[1] for x in acc[n]])
    Paa = (np.abs(A) ** 2).mean(0); Pqq = (np.abs(Q) ** 2).mean(0); Paq = (np.conj(A) * Q).mean(0)
    coh = np.abs(Paq) ** 2 / np.maximum(Paa * Pqq, 1e-30)
    H = Paq / np.maximum(Paa, 1e-30)
    print("  %-7s " % n + " | ".join("%4.1fHz |H|%.2f φ%+4.0f° γ%.2f" % (f[i], abs(H[i]), -np.degrees(np.angle(H[i])), coh[i])
                                      for i in (5, 7, 9, 10, 11, 12, 13, 14, 15)))
