#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""原始采样的直流/摆幅随时间 (2026-12-18 00:40): 每 0.25 s 一行, 每声道 均值(直流) / 最小 / 最大 / 去均值后的 RMS / 削顶样本数。

为什么要看: 录音台写盘前已按块去掉直流, 看不到 ADC 输入端的真实直流。要分清“风扇态”里的直流 11750 是稳态直流还是慢漂移,
以及离满量程还剩多少余量 (峰值已到 32767 = 削顶)。
用法: python wav_raw_env.py <wav> [step=0.25]"""
import sys
import wave

import numpy as np


def db(x):
    return -99.0 if x <= 0 else 20.0 * np.log10(x / 32767.0)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    step = float(sys.argv[2]) if len(sys.argv) > 2 else 0.25
    w = wave.open(sys.argv[1], "rb")
    sr, ch, n = w.getframerate(), w.getnchannels(), w.getnframes()
    x = np.frombuffer(w.readframes(n), dtype="<i2").reshape(-1, ch).astype(np.float64)
    w.close()
    k = int(sr * step)
    print("每行 %.2f s:  声道N | 直流(均值)   最小    最大   交流RMS(dBFS)  削顶数" % step)
    for i in range(0, len(x) - k + 1, k):
        row = "%5.2f s " % (i / sr)
        for c in range(ch):
            s = x[i:i + k, c]
            m = float(np.mean(s))
            ac = float(np.sqrt(np.mean((s - m) ** 2)))
            row += " | L%d %7.0f %7.0f %7.0f %7.0f(%5.1f) %5d " % (c + 1, m, s.min(), s.max(), ac, db(ac), int(np.sum(np.abs(s) >= 32767)))
        print(row)


if __name__ == "__main__":
    main()
