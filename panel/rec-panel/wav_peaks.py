#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""谱峰的精确频率 (2026-12-18 00:50): 对去直流后的整段信号做 FFT, 列出前 N 个峰的频率 (24 s 数据约 0.05 Hz 分辨率)。

为什么要看: 风扇态的谱峰里有 50/100/150/200 Hz —— 要确认是电网 50 Hz 的整倍数 (工频哼声: 接线/屏蔽/靠近市电设备的问题),
还是别的周期源 (电机/舵机 PWM 的基频及其谐波)。
用法: python wav_peaks.py <wav> [N=14]"""
import sys
import wave

import numpy as np


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ntop = int(sys.argv[2]) if len(sys.argv) > 2 else 14
    w = wave.open(sys.argv[1], "rb")
    sr, ch, n = w.getframerate(), w.getnchannels(), w.getnframes()
    x = np.frombuffer(w.readframes(n), dtype="<i2").reshape(-1, ch).astype(np.float64)
    w.close()
    x = x[int(sr * 2.5):]                      # 丢掉开头 2.5 s 的接通过程 (有削顶)
    for c in range(ch):
        s = x[:, c] - x[:, c].mean()
        p = np.abs(np.fft.rfft(s * np.hanning(len(s)))) ** 2
        f = np.fft.rfftfreq(len(s), 1.0 / sr)
        band = float(np.sum(p)) or 1.0
        idx = np.argsort(p)[::-1]
        peaks = []
        for i in idx:
            if f[i] < 20 or all(abs(f[i] - q[0]) > 3.0 for q in peaks):
                peaks.append((float(f[i]), 100.0 * p[i] / band))
            if len(peaks) >= ntop:
                break
        mains = sum(float(np.sum(p[(f > k - 1.0) & (f < k + 1.0)])) for k in (50, 100, 150, 200)) / band
        print("声道%d: 前 %d 个峰 (频率, 单窗格功率/全带): %s" % (c + 1, ntop, "  ".join("%.2f Hz(%.2f%%)" % q for q in peaks)))
        print("   50/100/150/200 Hz 各 ±1 Hz 合计占全带功率 %.1f%%" % (100.0 * mains))


if __name__ == "__main__":
    main()
