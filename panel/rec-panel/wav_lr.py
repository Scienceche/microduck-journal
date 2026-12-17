#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""左右声道是不是同一个信号 (2026-12-17 深夜): 算 L、R 的相关系数, 以及差信号 (L-R) 相对 L 的电平。

为什么要算: 用户 15.5 s 的录音里左右声道每个 0.5 s 的电平都只差 0.1-0.4 dB、峰值差 1% ——
两个装在不同位置的咪头不会这样。若差信号比 L 低 40 dB 以上 = 两个声道录到的是同一个源 (codec 默认把板载 MEMS 同时送进左右 ADC),
J2 / J9 的外接咪头基本没有贡献。只看有声的段落 (RMS 高于底噪 20 dB 以上)。
用法: python wav_lr.py <wav>"""
import sys
import wave

import numpy as np


def db(x):
    return -99.0 if x <= 0 else 20.0 * np.log10(x)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    w = wave.open(sys.argv[1], "rb")
    sr, ch, n = w.getframerate(), w.getnchannels(), w.getnframes()
    x = np.frombuffer(w.readframes(n), dtype="<i2").reshape(-1, ch).astype(np.float64)
    w.close()
    assert ch == 2, "要立体声"
    l, r = x[:, 0], x[:, 1]
    k = int(sr * 0.25)
    floor = np.percentile([np.sqrt(np.mean(x[i:i + k, 0] ** 2)) for i in range(0, len(x) - k, k)], 20)
    print("底噪 (RMS 第 20 百分位): %.1f  (%.1f dBFS)" % (floor, db(floor / 32767.0)))
    rows = []
    for i in range(0, len(x) - k, k):
        a, b = l[i:i + k], r[i:i + k]
        ra, rb = np.sqrt(np.mean(a ** 2)), np.sqrt(np.mean(b ** 2))
        if ra < floor * 10:
            continue
        c = float(np.corrcoef(a, b)[0, 1]) if ra > 0 and rb > 0 else float("nan")
        # 最小二乘缩放后的残差: 去掉"只是一个固定比例"的可能
        g = float(np.dot(a, b) / max(1e-12, np.dot(b, b)))
        res = np.sqrt(np.mean((a - g * b) ** 2))
        rows.append((i / float(sr), ra, rb, db(ra / rb), c, db(res / ra), g))
    print("有声的 0.25 s 段落: %d 段" % len(rows))
    print("  起点     RMS左   RMS右   左/右 dB   相关系数   (L-g·R)/L dB    g")
    for t, ra, rb, d, c, dr, g in rows[:40]:
        print("  %5.2f s  %7.0f  %7.0f   %+6.2f     %.5f      %6.1f        %.4f" % (t, ra, rb, d, c, dr, g))
    if rows:
        print("小结: 相关系数最小 %.5f; 去掉固定比例后的残差最大 %.1f dB (相对左声道)" % (
            min(r[4] for r in rows), max(r[5] for r in rows)))


if __name__ == "__main__":
    main()
