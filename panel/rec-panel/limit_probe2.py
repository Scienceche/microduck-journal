#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""探针 (2026-12-25, 只读): 把限幅器单独拿出来看 —— 重新跑一遍所选声道的 enhance_mono 拿到归一化前的信号 y,
再算 z = y·gain、limit(z), 逐 10 ms 打印: z 的峰值 (超过 −1 dBFS 的才要压)、限幅器增益 (dB)、原始信号里那 10 ms 是不是语音帧。
用法: python limit_probe2.py <raw.wav> [t0 t1]"""
import sys

import numpy as np

sys.path.insert(0, ".")
import voice_enh as ve  # noqa: E402

FULL = ve.FULL


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    sr, x = ve.read_wav(sys.argv[1])
    t0 = float(sys.argv[2]) if len(sys.argv) > 2 else 0.0
    t1 = float(sys.argv[3]) if len(sys.argv) > 3 else len(x) / sr
    kb = ve.band_bins(sr)
    cand = []
    for c in range(x.shape[1]):
        v = x[:, c].astype(np.float64)
        X = ve.stft(v, kb)
        db = ve._sel_db(X, sr, ve.SEL_BAND)
        cand.append((np.percentile(db, 90) - np.percentile(db, 10), v, db, X))
    b = int(np.argmax([c[0] for c in cand]))
    v, db, X = cand[b][1], cand[b][2], cand[b][3]
    p10, p90 = np.percentile(db, [10, 90])
    spk = db >= p10 + 0.6 * (p90 - p10)                                   # 和 accept_probe 同一口径的“说话帧”
    out, y, info = ve.enhance_mono(v, sr, X0=X)
    gain = 10 ** (info["gain_db"] / 20)
    z = y * gain
    lim, ldt = ve.limit(z, sr)
    gs = np.where(np.abs(z) > 1.0, np.abs(lim) / np.maximum(np.abs(z), 1e-12), np.nan)
    print("%s 用 %s  增益 %+.1f dB (上限 %+.0f)  限幅器最大压低 %.1f dB" % (sys.argv[1].split("/")[-1], "J2" if b == 0 else "J9", info["gain_db"], info["cap_db"], ldt))
    step = int(0.01 * sr)
    print("    t      z峰值   限幅器增益  本格说话帧占比")
    n_over = 0
    for s in range(int(t0 * sr), min(int(t1 * sr), len(z)), step):
        e = min(s + step, len(z))
        g = gs[s:e]
        gmin = np.nanmin(g) if np.isfinite(g).any() else 1.0
        pz = 20 * np.log10(np.abs(z[s:e]).max() / FULL + 1e-12)
        f0 = s // ve.HOP
        k0, k1 = max(0, f0 - 2), min(len(spk), (e // ve.HOP) + 1)
        frac = spk[k0:k1].mean() if k1 > k0 else 0.0
        if pz > -1.0:
            n_over += 1
        if 20 * np.log10(max(gmin, 1e-9)) < -0.5 or pz > -3.0:
            print("%7.2f  %7.1f  %+8.1f dB   %4.0f%%" % (s / sr, pz, 20 * np.log10(max(gmin, 1e-9)), 100 * frac))
    tot = (np.abs(z) > FULL * 10 ** (-1 / 20)).sum()
    print("归一化后超过 −1 dBFS 的样本: %d 个 (%.3f%%), 分布在 %d 个 10 ms 格里; 硬削边界 (0.97 满幅) 上的样本: %d" % (
        tot, 100.0 * tot / len(z), n_over, int((np.abs(lim) >= 0.97 * FULL).sum())))
    return 0


if __name__ == "__main__":
    sys.exit(main())
