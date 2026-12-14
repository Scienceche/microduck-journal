#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""真机交接那一拍的躯干倾角变化率 (2026-12-14, 只读, CPU): 给 set_handover_state 的根角速度范围定数 (判据先校准)。

前倾 = asin(gx), 侧倾 = asin(gy) (机体系重力); 中心差商 (前后各一帧, 约 0.12 s)。重力方向的变化率 ≈ 躯干角速度在
没有线加速度时的值 (真机交接那一拍在减速, 会有平加速度混入, 所以只当量级看)。只打印。
"""
import sys

import numpy as np

import handover_openloop_cand as hoc


def lean(f):
    return np.degrees(np.arcsin(np.clip(f["gx"], -1, 1))), np.degrees(np.arcsin(np.clip(f["gy"], -1, 1)))


def q(x, p):
    return float(np.quantile(x, p)) if len(x) else float("nan")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    hs = hoc.handovers()
    R, Rf, Rn, L, C = [], [], [], [], []
    for h in hs:
        fs, i = h["fs"], h["i"]
        if not (1 <= i < len(fs) - 1):
            continue
        dt = fs[i + 1]["wall"] - fs[i - 1]["wall"]
        if not (0.03 <= dt <= 0.25):
            continue
        a, b = lean(fs[i - 1]), lean(fs[i + 1])
        rate = ((b[0] - a[0]) / dt, (b[1] - a[1]) / dt)
        R.append(rate[0])
        L.append(rate[1])
        (Rf if h["cls"] == "减速摔" else Rn).append(rate[0])
        # 噪声底: 交接后 ≥1.5 s 的安静站立帧
        j = i + int(round(1.5 / 0.05))
        while j + 1 < len(fs) - 1 and j < i + 400:
            f = fs[j]
            if str(f.get("policy")) == "stand" and f.get("fallen") in (False, None) and hoc.ok(f):
                a, b = lean(fs[j - 1]), lean(fs[j + 1])
                C.append((b[0] - a[0]) / (fs[j + 1]["wall"] - fs[j - 1]["wall"]))
            j += 5
    R, L, C = map(np.array, (R, L, C))
    print("交接 %d 次: 前倾变化率 p5 %.1f p25 %.1f p50 %.1f p75 %.1f p95 %.1f °/s (min %.1f max %.1f)" % (
        len(R), q(R, .05), q(R, .25), q(R, .5), q(R, .75), q(R, .95), R.min(), R.max()))
    print("             侧倾变化率 p5 %.1f p25 %.1f p50 %.1f p75 %.1f p95 %.1f °/s (min %.1f max %.1f)" % (
        q(L, .05), q(L, .25), q(L, .5), q(L, .75), q(L, .95), L.min(), L.max()))
    print("  摔 (n=%d) 前倾变化率 p25 %.1f p50 %.1f p75 %.1f;  没摔 (n=%d) p25 %.1f p50 %.1f p75 %.1f" % (
        len(Rf), q(Rf, .25), q(Rf, .5), q(Rf, .75), len(Rn), q(Rn, .25), q(Rn, .5), q(Rn, .75)))
    print("噪声底 (安静站立帧 %d 个) 前倾变化率 p5 %.1f p50 %.1f p95 %.1f °/s, rms %.2f" % (
        len(C), q(C, .05), q(C, .5), q(C, .95), np.sqrt((C ** 2).mean())))

    # 稳健版: rms 被个别跳变帧 (换事件 / dt 很小) 拉爆, 用中位绝对偏差看主体散布
    def rsig(x):
        x = x[np.abs(x) < 150]
        return 1.4826 * np.median(np.abs(x - np.median(x))), len(x)
    s_h, n_h = rsig(R)
    s_c, n_c = rsig(C)
    s_l, _ = rsig(L)
    print("稳健 σ (1.4826·MAD, 去掉 |x|≥150 的跳变帧): 交接帧前倾变化率 %.1f °/s (n=%d); 安静站立 %.1f °/s (n=%d); 交接帧侧倾变化率 %.1f °/s" % (
        s_h, n_h, s_c, n_c, s_l))
    print("→ 交接帧前倾变化率的散布里, 噪声底约占 %.0f%%; 摔的那组中位 +17.2 °/s 是噪声底的 %.1f 倍" % (
        100 * min(1.0, s_c / max(s_h, 1e-6)), 17.2 / max(s_c, 1e-6)))


if __name__ == "__main__":
    main()
