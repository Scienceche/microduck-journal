#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""只读(CPU): 6.1Hz 线的 相位一致性 混叠判别 (2026-12-14)。

黑匣子 60ms 采样: 6.11Hz 的像可能来自 6.11 / 10.56 / 22.78Hz。上一版(real_mode_shape.py E)用整段单频拟合,
窗长 3.6s+ 上频率稍漂就散焦(R² 全是 0.06), 分辨不了。
这里: 每个长连续段内滑窗(30 帧, 步长 15 帧), 用真实 wall 时间戳做最小二乘正弦投影得复幅 X_b;
      按 2πf·(窗起点时刻) 展开相位 φ_b。真频(且时间戳是真实采样时刻) → φ_b 在段内保持一致(圆方差小);
      混叠候选 → 相位随时间戳抖动散开。若三个候选都一致或都不一致 → 本方法无能为力(时间戳只是传输抖动时也会这样)。
"""
import gzip
import json
from pathlib import Path

import numpy as np

RAW = Path(r"E:\duck_work\decel_fall\raw")
HOME2 = -0.3350
L, S = 30, 15
CAND = {"6.11Hz": 6.111, "6.25Hz": 6.25, "10.56Hz": 10.556, "22.78Hz": 22.778}


def frames():
    out = []
    for p in sorted(RAW.glob("ev_*.json.gz")):
        fs = json.loads(gzip.open(p, "rb").read().decode("utf-8"))["frames"]
        cur, since = None, 999
        for fr in fs:
            tg, q, pol = fr.get("tg") or [], fr.get("q") or [], fr.get("policy")
            since = 0 if pol != cur else since + 1
            cur = pol
            ok = (len(tg) == 14 and len(q) == 14 and pol == "stand" and since >= 10 and fr["tilt"] is not None and fr["tilt"] < 10 and fr.get("wall"))
            out.append((fr["wall"], (tg[2] - HOME2, q[2], tg[12] - 0.3350, tg[4] - 0.3315), ok))
    return out


def main():
    fr = frames()
    # 切成连续活段(相邻帧 30-200ms)
    runs, cur = [], []
    for wall, vals, ok in fr:
        if cur and not (ok and 0.03 < wall - cur[-1][0] < 0.2):
            runs.append(cur)
            cur = []
        if ok:
            cur.append((wall, vals))
    if cur:
        runs.append(cur)
    runs = [r for r in runs if len(r) >= 90]            # ≥5.4s, 至少 5 个窗
    # 去重(同一时刻重复记录的旧帧: wall 相同只留一份)
    ded = []
    for r in runs:
        seen, rr = set(), []
        for w_, v in r:
            if round(w_, 3) in seen:
                continue
            seen.add(round(w_, 3))
            rr.append((w_, v))
        if len(rr) >= 90:
            ded.append(rr)
    runs = ded
    print("长连续活段(≥90 帧): %d 段, 共 %d 帧" % (len(runs), sum(len(r) for r in runs)))
    if not runs:
        return
    gaps = np.concatenate([np.diff([x[0] for x in r]) for r in runs])
    print("帧间隔 ms: 中位 %.1f  p5 %.1f p95 %.1f  标准差 %.1f" % (1000 * np.median(gaps), 1000 * np.percentile(gaps, 5), 1000 * np.percentile(gaps, 95), 1000 * gaps.std()))
    sig_names = ["tg·L髋俯仰", "q·L髋俯仰", "tg·R髋俯仰", "tg·L踝"]
    print("\n各候选频率: 段内展开相位的 圆集中度 R(1=完全一致, 0=均匀散开) 与 窗间幅值变异系数; 括号内=用名义均匀 60ms 栅格的对照")
    for si, sn in enumerate(sig_names):
        print("  %s" % sn)
        for mode in ("真实时间戳", "均匀60ms栅格"):
            line = []
            for fn_, f in CAND.items():
                Rs, amps = [], []
                for r in runs:
                    t = np.array([x[0] for x in r])
                    t -= t[0]
                    y = np.array([x[1][si] for x in r])
                    if mode != "真实时间戳":
                        t = np.arange(len(t)) * 0.06
                    ph, am = [], []
                    for s0 in range(0, len(t) - L + 1, S):
                        tt, yy = t[s0:s0 + L], y[s0:s0 + L]
                        if mode == "真实时间戳" and (np.diff(tt).max() > 0.2):
                            continue
                        yy = yy - yy.mean()
                        w = np.hanning(L)
                        M = np.stack([np.ones(L), np.cos(2 * np.pi * f * tt), np.sin(2 * np.pi * f * tt)], 1) * w[:, None]
                        c, *_ = np.linalg.lstsq(M, yy * w, rcond=None)
                        X = c[1] - 1j * c[2]                        # y ≈ c1·cos + c2·sin = Re(X e^{jθ})
                        ph.append(np.angle(X))
                        am.append(abs(X))
                    if len(ph) >= 4:
                        Rs.append(abs(np.mean(np.exp(1j * np.array(ph)))))
                        amps.append(np.mean(am))
                line.append("%s R=%.2f 幅%.3f" % (fn_, np.mean(Rs), np.mean(amps)))
            print("     %-10s " % mode + " | ".join(line))


if __name__ == "__main__":
    main()
