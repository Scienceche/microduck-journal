#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""ADC 原始采样的直流 / 交流统计 (2026-12-18 00:45, 在鸭子上跑, 只用 numpy): 每个文件丢掉第 1 s (接通过程), 每声道 直流 / 交流 RMS / 削顶数 / 最值。

为什么要看: 直流偏置吃掉正向余量 (换电池前用户那条录音正向只剩 0.4 dB)。要分清直流是“随 PGA 增益缩放的输入级失调”
(降 PGA 就能压下去) 还是“PGA 之后的固定失调”; 再试 codec 数字高通位能不能把它消掉。
用法: python3 adc_stats.py <wav> [<wav> ...]"""
import sys
import wave

import numpy as np


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    print("%-22s | %-44s | %-44s" % ("文件", "左: 直流    交流RMS   最小    最大  削顶", "右: 直流    交流RMS   最小    最大  削顶"))
    for fn in sys.argv[1:]:
        w = wave.open(fn, "rb")
        sr, ch, n = w.getframerate(), w.getnchannels(), w.getnframes()
        x = np.frombuffer(w.readframes(n), dtype="<i2").reshape(-1, ch).astype(np.float64)[sr:]
        w.close()
        assert ch == 2 and len(x) > 0, fn
        cells = []
        for c in range(2):
            s = x[:, c]
            cells.append("%6.0f %9.0f %7.0f %7.0f %5d" % (s.mean(), np.sqrt(np.mean((s - s.mean()) ** 2)), s.min(), s.max(), int(np.sum(np.abs(s) >= 32767))))
        print("%-22s | %s | %s" % (fn.rsplit("/", 1)[-1], cells[0], cells[1]), flush=True)


if __name__ == "__main__":
    main()
