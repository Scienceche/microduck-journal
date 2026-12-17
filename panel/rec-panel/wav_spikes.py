#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""看声道里的大尖峰是什么 (2026-12-18 01:10): 列出每声道最大的几处 |样本|, 以及它持续多宽 (高于半峰值的样本数)、此刻另一声道的电平。

为什么要看: 用户对 J2 说话时, 右声道 (J9) RMS 比左低 10 dB, 峰值却一样高 —— 要分清 J9 上是
(a) 漏过去的说话声 (宽的包络、与左相关), (b) 隔离的 1~3 个样本的毛刺 (电气/接触), (c) 几毫秒的爆点 (机械/气流)。
48 kHz 下 1 ms = 48 个样本。
用法: python wav_spikes.py <wav> [top=8]"""
import sys
import wave

import numpy as np


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    top = int(sys.argv[2]) if len(sys.argv) > 2 else 8
    w = wave.open(sys.argv[1], "rb")
    sr, ch, n = w.getframerate(), w.getnchannels(), w.getnframes()
    x = np.frombuffer(w.readframes(n), dtype="<i2").reshape(-1, ch).astype(np.float64)
    w.close()
    for c in (0, 1):
        o = 1 - c
        s, t = x[:, c], x[:, o]
        a = np.abs(s)
        order = np.argsort(a)[::-1]
        picked = []
        for i in order:
            if all(abs(i - j) > int(sr * 0.05) for j in picked):
                picked.append(int(i))
            if len(picked) >= top:
                break
        print("声道%d (%s): |样本|>8000 的有 %d 个 (%.3f%%), >16000 的 %d 个; 另一声道同时刻 |样本|>8000 的有 %d 个" % (
            c + 1, "左 J2" if c == 0 else "右 J9", int(np.sum(a > 8000)), 100.0 * np.sum(a > 8000) / len(a), int(np.sum(a > 16000)),
            int(np.sum(np.abs(t) > 8000))))
        for i in picked:
            thr = a[i] * 0.5
            l = i
            while l > 0 and a[l - 1] > thr:
                l -= 1
            r = i
            while r < len(a) - 1 and a[r + 1] > thr:
                r += 1
            lo, hi = max(0, i - 240), min(len(a), i + 241)
            print("   %6.3f s  值 %7.0f  半峰宽 %4d 样本 (%5.2f ms)  ±5ms 内: 本声道 RMS %6.0f / 另一声道 RMS %6.0f" % (
                i / sr, s[i], r - l + 1, (r - l + 1) / sr * 1000.0, float(np.sqrt(np.mean(s[lo:hi] ** 2))), float(np.sqrt(np.mean(t[lo:hi] ** 2)))))


if __name__ == "__main__":
    main()
