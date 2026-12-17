#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""去掉直流后的频谱 (2026-12-18 00:35): 每声道 直流 / 交流 RMS / 前 6 个谱峰, 以及左右交流分量的相关系数。

为什么要看: 接通 J2/J9 时录到“-8 dBFS 的底噪”, 其实是直流 11785 + 交流约 -20 dBFS (wav_env.py 的 RMS 含直流)。
要分清这个交流是工频哼声 (50/100 Hz)、舵机/开关电源的固定频率干扰, 还是宽带噪声。
用法: python wav_spec.py <wav>"""
import sys
import wave

import numpy as np


def db(x):
    return -99.0 if x <= 0 else 20.0 * np.log10(x / 32767.0)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    w = wave.open(sys.argv[1], "rb")
    sr, ch, n = w.getframerate(), w.getnchannels(), w.getnframes()
    x = np.frombuffer(w.readframes(n), dtype="<i2").reshape(-1, ch).astype(np.float64)
    w.close()
    acs = []
    for c in range(ch):
        col = x[:, c]
        dc = float(np.mean(col))
        ac = col - dc
        acs.append(ac)
        print("声道%d: 直流 %8.1f   交流 RMS %8.1f (%6.1f dBFS)   交流峰值 %6.0f" % (c + 1, dc, np.sqrt(np.mean(ac ** 2)), db(np.sqrt(np.mean(ac ** 2))), np.max(np.abs(ac))))
        win = np.hanning(len(ac))
        sp = np.abs(np.fft.rfft(ac * win))
        f = np.fft.rfftfreq(len(ac), 1.0 / sr)
        band = [(0, 100), (100, 300), (300, 1000), (1000, 3000), (3000, 8000), (8000, 24000)]
        tot = float(np.sum(sp ** 2)) or 1.0
        print("   频带能量占比: " + "  ".join("%d-%d Hz %.0f%%" % (a, b, 100.0 * np.sum(sp[(f >= a) & (f < b)] ** 2) / tot) for a, b in band))
        idx = np.argsort(sp)[::-1]
        peaks = []
        for i in idx:
            if f[i] < 20:
                continue
            if all(abs(f[i] - p[0]) > 15.0 for p in peaks):
                peaks.append((float(f[i]), float(sp[i])))
            if len(peaks) >= 6:
                break
        ref = max(p[1] for p in peaks)
        print("   谱峰: " + "  ".join("%.0f Hz(%.0f dB)" % (p[0], 20.0 * np.log10(p[1] / ref)) for p in peaks))
    if ch == 2 and np.sqrt(np.mean(acs[0] ** 2)) > 0 and np.sqrt(np.mean(acs[1] ** 2)) > 0:
        print("左右交流分量相关系数: %.5f" % float(np.corrcoef(acs[0], acs[1])[0, 1]))


if __name__ == "__main__":
    main()
