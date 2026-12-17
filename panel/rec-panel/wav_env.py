#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""录音分析 (2026-12-17 深夜, 替代有 bug 的 mic_check.py): 每声道总电平 + 按时间的包络, 用来看“哪段时间、哪个咪头有声”。

用法: python wav_env.py <wav> [--step 0.5]
输出: 每声道 峰值 / RMS / dBFS; 然后每 step 秒一行: 左右声道的 RMS(dBFS), 并用条形画出 (每格 3 dB, -90 起画)。
判读: 全零 = 通路没通; 只有底噪 (-75 dBFS 上下) = 没收到声音; 人声应到 -40 ~ -10 dBFS。"""
import sys
import wave

import numpy as np


def db(x):
    return -99.0 if x <= 0 else 20.0 * np.log10(x / 32767.0)


def bar(d):
    n = 0 if d <= -90 else int(min(30, max(0, (d + 90) / 3.0)))
    return "#" * n


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    fn = sys.argv[1]
    step = float(sys.argv[sys.argv.index("--step") + 1]) if "--step" in sys.argv else 0.5
    w = wave.open(fn, "rb")
    sr, ch, n = w.getframerate(), w.getnchannels(), w.getnframes()
    x = np.frombuffer(w.readframes(n), dtype="<i2").reshape(-1, ch).astype(np.float64)
    w.close()
    print("%s: %.1f s, %d Hz, %d 声道" % (fn.replace(chr(92), "/").split("/")[-1], n / float(sr), sr, ch))
    names = ["左 · J2", "右 · J9"] if ch == 2 else ["声道%d" % (i + 1) for i in range(ch)]
    for c in range(ch):
        col = x[:, c]
        print("  %-8s 峰值 %5d (%5.1f dBFS)   RMS %7.1f (%5.1f dBFS)   直流 %6.1f" % (
            names[c], np.max(np.abs(col)), db(np.max(np.abs(col))), np.sqrt(np.mean(col ** 2)), db(np.sqrt(np.mean(col ** 2))), np.mean(col)))
    k = int(sr * step)
    print("  包络 (每行 %.1f s):" % step)
    for i in range(0, len(x), k):
        seg = x[i:i + k]
        r = [db(np.sqrt(np.mean(seg[:, c] ** 2))) if len(seg) else -99 for c in range(ch)]
        p = [int(np.max(np.abs(seg[:, c]))) if len(seg) else 0 for c in range(ch)]
        print("  %5.1f s  " % (i / float(sr)) + "  ".join("%-7s %6.1f %s" % (names[c][:2], r[c], bar(r[c])) for c in range(ch))
              + "   峰 " + "/".join(str(v) for v in p))


if __name__ == "__main__":
    main()
