#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""左右声道逐段对照 (2026-12-18 00:50): 每 0.5 s 一行 —— 左(J2)/右(J9) 去直流 RMS (dBFS)、左-右差、相关系数; 末尾给小结。

为什么要看: 用户按“不说话 / 晃 J2 端子 / 晃 J9 端子 / 对 J2 说话 / 对 J9 说话”的顺序录了一条 34 s, 要逐段判断
哪一路在掉底、哪一路在暴增、说话时是不是对应那一路变大。相关系数接近 1 且电平几乎相等 = 两路听到的是同一个声源
(风扇), 不是只有一边在响。
用法: python wav_pairs.py <wav> [step=0.5]"""
import sys
import wave

import numpy as np


def db(v):
    return -99.0 if v <= 0 else 20.0 * np.log10(v / 32767.0)


def bar(d):
    n = max(0, min(30, int(round(d + 80))))
    return "#" * n


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    step = float(sys.argv[2]) if len(sys.argv) > 2 else 0.5
    w = wave.open(sys.argv[1], "rb")
    sr, ch, n = w.getframerate(), w.getnchannels(), w.getnframes()
    x = np.frombuffer(w.readframes(n), dtype="<i2").reshape(-1, ch).astype(np.float64)
    w.close()
    assert ch == 2, "要立体声"
    k = int(sr * step)
    rows = []
    for i in range(0, len(x) - k + 1, k):
        l, r = x[i:i + k, 0], x[i:i + k, 1]
        l = l - l.mean()
        r = r - r.mean()
        rl, rr = float(np.sqrt(np.mean(l ** 2))), float(np.sqrt(np.mean(r ** 2)))
        c = float(np.corrcoef(l, r)[0, 1]) if rl > 0 and rr > 0 else float("nan")
        rows.append((i / sr, rl, rr, db(rl) - db(rr) if rl > 0 and rr > 0 else float("nan"), c, int(np.abs(l).max()), int(np.abs(r).max())))
    print("  起点    左J2 dBFS            右J9 dBFS          左-右   相关   峰 左/右")
    for t, rl, rr, d, c, pl, pr in rows:
        print("%6.1f s  %6.1f %-30s %6.1f %-30s %+6.1f  %5.2f  %5d/%-5d" % (t, db(rl), bar(db(rl)), db(rr), bar(db(rr)), d, c, pl, pr))
    al = np.array([db(r[1]) for r in rows])
    ar = np.array([db(r[2]) for r in rows])
    print("小结 (%d 段): 左 第10/50/90 百分位 %.1f / %.1f / %.1f dBFS; 右 %.1f / %.1f / %.1f dBFS; 左-右差 范围 %+.1f…%+.1f dB; 相关系数最小 %.2f" % (
        len(rows), np.percentile(al, 10), np.percentile(al, 50), np.percentile(al, 90),
        np.percentile(ar, 10), np.percentile(ar, 50), np.percentile(ar, 90),
        min(r[3] for r in rows if r[3] == r[3]), max(r[3] for r in rows if r[3] == r[3]), min(r[4] for r in rows if r[4] == r[4])))


if __name__ == "__main__":
    main()
