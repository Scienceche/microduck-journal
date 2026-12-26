#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""探针 (2026-12-25, 只读): 底噪“是什么性质” —— 对每个录音的没说话段量:
   ① 分频段电平; ② 左右两个咪头 (J2/J9, 相距几厘米) 噪声的相干性: 声学来的噪声低频相干、几 kHz 以上掉下去,
      两个声道各自的电路噪声处处不相干, 共电源 / 共地耦合的电路噪声到高频都相干; ③ 噪声包络的调制谱 (有没有 50/100 Hz 这类嗡嗡);
   ④ 峭度 (高斯白噪 ≈ 0; 咔哒 / 脉冲 > 0); ⑤ 稳定单音 (调用 tone_scan 的已校准函数)。
用法: python noise_char.py <wav> [<wav> ...]"""
import sys

import numpy as np
import scipy.io.wavfile as wf
import scipy.signal as sg

import tone_scan as ts

BANDS = [(20, 100), (100, 300), (300, 1000), (1000, 3000), (3000, 6000), (6000, 10000), (10000, 16000), (16000, 22000)]


def bp(x, sr, lo, hi):
    sos = sg.cheby2(4, 60, [lo, hi], btype="bandpass", fs=sr, output="sos")     # 阻带 60 dB, 再 filtfilt 加倍
    return sg.sosfiltfilt(sos, x)


def coh_band(l, r, sr, lo, hi):
    f, C = sg.coherence(l, r, fs=sr, nperseg=2048)
    s = (f >= lo) & (f <= hi)
    return float(np.mean(C[s])) if s.any() else float("nan")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    for path in sys.argv[1:]:
        sr, x = wf.read(path)
        name = path.split("/")[-1].split("\\")[-1]
        print("== %s (%.1f s)" % (name, len(x) / sr))
        L, R = x[:, 0].astype(np.float64), x[:, 1].astype(np.float64)
        for c, v in ((0, L), (1, R)):
            fd, fn = ts.frame_db(v, sr)
            p10, p90 = np.percentile(fd, [10, 90])
            quiet = fd <= p10 + (p90 - p10) * 0.15
            seg = np.concatenate([v[i * fn:(i + 1) * fn] for i in np.nonzero(quiet)[0]])
            lv = {b: round(10 * np.log10(np.mean(bp(seg, sr, lo, hi) ** 2) / 32768.0 ** 2), 1) for b, lo, hi in [(f"{lo//1000}k-{hi//1000}k" if lo >= 1000 else f"{lo}-{hi}", lo, hi) for lo, hi in BANDS]}
            try:
                f, P, cnt, secs, nper, q, _ = ts.noise_psd(v, sr, 4096)
            except AssertionError:                       # 整段都是底噪的文件: 安静帧挑不出连续段 → 用整段
                f, P, cnt, secs, nper, q, _ = ts.noise_psd(v, sr, 4096, frac=1e9)
            rows, df = ts.scan(v, sr, f, P, (["前半", "后半"], None, (q, fn), fn), 6.0, 12)
            k = float(((seg - seg.mean()) ** 4).mean() / (seg.var() ** 2) - 3.0)
            # 调制谱: 1–4 kHz 带通噪声的包络, 取最安静段里最长的一段
            mods = []
            env = np.array([])
            if len(seg) >= sr // 2:
                env = np.abs(sg.hilbert(bp(seg, sr, 1000, 4000)))          # 拼接的安静帧 (拼接处的不连续在包络上只是一些小刺, 主调制线仍在)
                env = env - env.mean()
            if env.size:
                fe, Pe = sg.welch(env, sr, nperseg=min(2048, len(env) // 2))
                base = sg.medfilt(10 * np.log10(Pe + 1e-30), 51)
                pk, pr = sg.find_peaks(10 * np.log10(Pe + 1e-30) - base, prominence=6.0)
                mods = sorted([(round(float(fe[k2]), 1), round(float(p), 1)) for k2, p in zip(pk, pr["prominences"]) if fe[k2] < 1500], key=lambda t: -t[1])[:6]
            print("  %s 安静帧 %.1f s  总电平 %.1f dBFS  峭度 %.2f" % ("L·J2" if c == 0 else "R·J9", secs, 10 * np.log10(np.mean(seg ** 2) / 32768.0 ** 2), k))
            print("      分频段 dBFS: %s" % lv)
            print("      稳定单音 (Hz, dBFS, 前半/后半): %s" % [(round(r[0], 2), round(r[1], 1), round(r[4][0], 1), round(r[4][1], 1)) for r in rows])
            print("      噪声包络的调制线 (Hz, 高出dB): %s" % mods)
        # 左右相干 (取两个声道都安静的帧里最长的一段)
        fdL, fn = ts.frame_db(L, sr)
        fdR, _ = ts.frame_db(R, sr)
        q = (fdL <= np.percentile(fdL, 10) + 2) & (fdR <= np.percentile(fdR, 10) + 2)
        rr = ts.runs(q)
        i, j = max(rr, key=lambda t: t[1] - t[0])
        a, b = L[i * fn:j * fn], R[i * fn:j * fn]
        print("  左右相干 (最长共同安静段 %.2f s): %s" % ((j - i) * fn / sr, {f"{lo//1000}k-{hi//1000}k" if lo >= 1000 else f"{lo}-{hi}": round(coh_band(a, b, sr, lo, hi), 2) for lo, hi in [(100, 300), (300, 1000), (1000, 3000), (3000, 6000), (6000, 10000), (10000, 16000)]}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
