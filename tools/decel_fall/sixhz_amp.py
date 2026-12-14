# -*- coding: utf-8 -*-
"""只读(CPU): stand 槽静站的 6Hz 振荡 —— 幅度随 电压/时间 怎么变 (2026-12-14, 修正 sixhz_onset.py 的重复计数)。
黑匣子的多个事件文件带有互相重叠的环形缓冲窗口, 同一段静站会在几个事件里重复出现 → 先按时间戳去重。
输出: 逐块(30 帧=1.8s) 时间 / 目标抖动 std / 6Hz 占比 / 最低电压 / 倾角, 以及按电压分箱的幅度中位。"""
import gzip
import json
import time
from pathlib import Path

import numpy as np

RAW = Path(r"E:\duck_work\decel_fall\raw")
LEG = [2, 3, 4, 12, 13]
HOME_S = {2: -0.335, 3: -0.0049, 4: 0.3315, 12: 0.335, 13: 0.0049}
L, DT = 30, 0.06
f = np.fft.rfftfreq(L, DT)
band = (f >= 5.0) & (f <= 7.2)

blocks = {}
for p in sorted(RAW.glob("ev_*.json.gz")):
    fs = json.loads(gzip.open(p, "rb").read().decode("utf-8"))["frames"]
    cur, since, run = None, 999, []
    for fr in fs:
        tg, pol = fr.get("tg") or [], fr.get("policy")
        since = 0 if pol != cur else since + 1
        cur = pol
        ok = len(tg) == 14 and pol == "stand" and since >= 10 and fr["tilt"] is not None and fr["tilt"] < 10 and fr.get("wall")
        if ok:
            run.append([fr["wall"], [tg[k] - HOME_S[k] for k in LEG], fr["tilt"], fr.get("V_min")])
        else:
            if len(run) >= L:
                for st in range(0, len(run) - L + 1, L):
                    blk = run[st:st + L]
                    blocks.setdefault(round(blk[0][0], 1), blk)          # 同一时间戳只留一份
            run = []
    if len(run) >= L:
        for st in range(0, len(run) - L + 1, L):
            blk = run[st:st + L]
            blocks.setdefault(round(blk[0][0], 1), blk)
rows = []
for w, blk in sorted(blocks.items()):
    t = np.array([b[0] for b in blk]); t -= t[0]
    A = np.array([b[1] for b in blk])
    A = np.stack([np.interp(np.arange(L) * DT, t, A[:, k]) for k in range(5)], 1)
    a0 = A[:, 0] - A[:, 0].mean()
    P = np.abs(np.fft.rfft(a0 * np.hanning(L))) ** 2
    rows.append(dict(t=w, std=float(A.std(0).mean()), sd=float(np.abs(np.diff(A, axis=0)).std(0).mean()),
                     share=float(P[band].sum() / max(P[1:].sum(), 1e-30)), p6=float(P[band].sum()),
                     vmin=min((b[3] for b in blk if b[3] is not None), default=np.nan), tilt=float(np.mean([b[2] for b in blk]))))
print("去重后 stand 静站块: %d 个 (各 1.8s)" % len(rows))
print("%-10s %8s %8s %7s %6s %6s" % ("时刻", "目标std", "std(Δa)", "6Hz占比", "V_min", "倾角"))
for r in rows:
    print("%-10s %8.3f %8.3f %7.2f %6.2f %6.1f" % (time.strftime("%H:%M:%S", time.localtime(r["t"])), r["std"], r["sd"], r["share"], r["vmin"], r["tilt"]))
v = np.array([r["vmin"] for r in rows]); sd = np.array([r["sd"] for r in rows]); sh = np.array([r["share"] for r in rows])
print("-" * 60)
for lo, hi in ((7.4, 9.0), (7.1, 7.4), (6.8, 7.1), (5.0, 6.8)):
    m = (v >= lo) & (v < hi)
    if m.any():
        print("V_min ∈ [%.1f, %.1f): %2d 块 | std(Δa) 中位 %.3f (范围 %.3f–%.3f) | 6Hz 占比中位 %.2f" % (
            lo, hi, int(m.sum()), float(np.median(sd[m])), float(sd[m].min()), float(sd[m].max()), float(np.median(sh[m]))))
c = np.corrcoef(v, sd)[0, 1]
print("电压 与 目标抖动 std(Δa) 的相关系数: %.2f" % c)
