# -*- coding: utf-8 -*-
"""只读(CPU): 真机黑匣子里 ≈6Hz 成分的两个追问 (2026-12-14)。
① 它是 stand 策略特有的, 还是走线(walk 槽)行驶时也有?  → 有则更像"舵机/机械环节"的振荡, 两个策略都骑在它上面
② 它的幅度随什么变: 事件时间先后、电压、倾角、静站持续时间?
口径同 spec_probe.py: 每段取前 L=30 帧(60ms), Hann 窗周期图, 跨段平均; 5-7.2Hz 带功率占比。"""
import gzip
import json
from pathlib import Path

import numpy as np

RAW = Path(r"E:\duck_work\decel_fall\raw")
LEG = [2, 3, 4, 12, 13]
HOME_S = {2: -0.335, 3: -0.0049, 4: 0.3315, 12: 0.335, 13: 0.0049}
L, DT = 30, 0.06


def segs_of(pol, min_since, max_tilt, need_cmd=None):
    out = []
    for p in sorted(RAW.glob("ev_*.json.gz")):
        d = json.loads(gzip.open(p, "rb").read().decode("utf-8"))
        cur, since, run = None, 999, []
        for fr in d["frames"]:
            tg, q, cp = fr.get("tg") or [], fr.get("q") or [], fr.get("policy")
            since = 0 if cp != cur else since + 1
            cur = cp
            ok = (len(tg) == 14 and len(q) == 14 and cp == pol and since >= min_since and fr["tilt"] is not None
                  and fr["tilt"] < max_tilt and fr.get("wall") is not None)
            if ok:
                run.append([fr["wall"], fr["tilt"], fr.get("V_min"), [tg[k] - HOME_S[k] for k in LEG], [q[k] for k in LEG]])
            else:
                if len(run) >= L:
                    out.append((p.name, run))
                run = []
        if len(run) >= L:
            out.append((p.name, run))
    return out


def spec(x):
    x = np.asarray(x, float)
    x = x - x.mean(0, keepdims=True)
    w = np.hanning(len(x))[:, None]
    return np.abs(np.fft.rfft(x * w, axis=0)) ** 2          # [F, K] 逐关节


f = np.fft.rfftfreq(L, DT)
band = (f >= 5.0) & (f <= 7.2)
print("频率档(Hz):", " ".join("%.1f" % x for x in f[1:]))
for label, pol, since, tmax in (("stand 槽静站", "stand", 10, 10), ("walk 槽行驶", "walk", 15, 30)):
    S = segs_of(pol, since, tmax)
    Pa, Pq = [], []
    rows = []
    for name, run in S:
        for st in range(0, len(run) - L + 1, L):            # 长段按 30 帧切块
            blk = run[st:st + L]
            t = np.array([b[0] for b in blk]); t -= t[0]
            A = np.array([b[3] for b in blk]); Q = np.array([b[4] for b in blk])
            A = np.stack([np.interp(np.arange(L) * DT, t, A[:, k]) for k in range(5)], 1)
            Q = np.stack([np.interp(np.arange(L) * DT, t, Q[:, k]) for k in range(5)], 1)
            pa, pq = spec(A), spec(Q)
            Pa.append(pa); Pq.append(pq)
            rows.append(dict(ev=name[3:18], wall=blk[0][0], tilt=float(np.mean([b[1] for b in blk])), vmin=min(b[2] for b in blk if b[2] is not None) if any(b[2] is not None for b in blk) else None,
                             p6=float(pa[band, 0].sum())))
    Pa, Pq = np.array(Pa), np.array(Pq)
    pm = Pa.mean(0); qm = Pq.mean(0)
    print("=" * 110)
    print("%s: %d 段/块 (事件 %d 个)" % (label, len(Pa), len({r["ev"] for r in rows})))
    names = ["L髋俯仰", "L膝", "L踝", "R髋俯仰", "R膝"]
    for k, n in enumerate(names):
        pk = int(np.argmax(pm[1:, k]) + 1)
        print("   目标 %-7s 峰 %5.2fHz 显著度 %5.1f | 5-7.2Hz 带占比 %.2f | 1.1-3.9Hz(步态带) 占比 %.2f | 关节角 峰 %5.2fHz 5-7.2Hz 占比 %.2f" % (
            n, f[pk], pm[pk, k] / max(np.median(pm[1:, k]), 1e-30), pm[band, k].sum() / pm[1:, k].sum(),
            pm[(f >= 1.1) & (f <= 3.9), k].sum() / pm[1:, k].sum(),
            f[int(np.argmax(qm[1:, k]) + 1)], qm[band, k].sum() / qm[1:, k].sum()))
    # 逐块: 6Hz 带功率(左髋目标) 随 时间/电压/倾角
    b6 = np.array([r["p6"] for r in rows]); walls = np.array([r["wall"] for r in rows])
    v = np.array([r["vmin"] if r["vmin"] is not None else np.nan for r in rows]); tl = np.array([r["tilt"] for r in rows])
    order = np.argsort(walls)
    q4 = np.quantile(b6, [0.25, 0.5, 0.75])
    print("   6Hz 带功率(左髋目标) 四分位: %.2e / %.2e / %.2e ; 有多少块其峰在 5-7.2Hz: %.0f%%" % (
        q4[0], q4[1], q4[2], 100 * np.mean([int(np.argmax(Pa[i][1:, 2]) + 1) in np.where(band)[0] for i in range(len(Pa))])))
    print("   按时间先后(旧→新) 四等分的 6Hz 带功率中位:", " ".join("%.2e" % np.median(b6[o]) for o in np.array_split(order, 4)))
    ok = ~np.isnan(v)
    if ok.sum() > 8:
        lo, hi = v[ok] <= np.nanmedian(v[ok]), v[ok] > np.nanmedian(v[ok])
        print("   电压低半 (≤%.2fV) 中位 %.2e | 电压高半 中位 %.2e" % (np.nanmedian(v[ok]), np.median(b6[ok][lo]), np.median(b6[ok][hi])))
    lo, hi = tl <= np.median(tl), tl > np.median(tl)
    print("   倾角小半 中位 %.2e | 倾角大半 中位 %.2e" % (np.median(b6[lo]), np.median(b6[hi])))
    c = np.corrcoef(np.log(b6 + 1e-12), tl)[0, 1]
    print("   log(6Hz 功率) 与 倾角 的相关系数 %.2f" % c)
