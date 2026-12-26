#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""评测 (2026-12-25, 只读): 用 voice_enh 处理一批真录音, 写出 *.clean.wav 和前后对比图, 打印指标。
指标口径 (与合成自检同一套):
  · 安静帧 / 说话帧: 按**原始信号**的 200–4000 Hz 帧电平分 (p10 + 15%×(p90−p10) 以下 = 安静, ≥ p90 = 说话), 前后用同一套帧;
  · 底噪 = 安静帧上全带 RMS (dBFS); 说话电平 = 说话帧上全带 RMS; 信噪比 = 两者之差;
  · 语音段相对失真 = 说话帧上 (处理后 / 处理前, 电平对齐后) 的段信噪比 —— 越高越像原声 (只有参考意义: 原声里本来有噪声)。
用法: python enh_eval.py <wav>... [--outdir 目录]"""
import json
import sys
from pathlib import Path

import numpy as np

import voice_enh as ve


def frame_rms_db(x, sr, n=960):
    m = len(x) // n
    return 10 * np.log10(np.mean(x[: m * n].reshape(m, n).astype(np.float64) ** 2, axis=1) + 1e-30) - 20 * np.log10(ve.FULL), n


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    a = sys.argv[1:]
    out, files, i = Path("."), [], 0
    while i < len(a):
        if a[i] == "--outdir":
            out = Path(a[i + 1])
            i += 2
        else:
            files.append(a[i])
            i += 1
    out.mkdir(parents=True, exist_ok=True)
    rows = []
    for f in files:
        sr, x = ve.read_wav(f)
        name = Path(f).stem
        y, rep = ve.enhance_stereo(sr, x)
        ve.write_wav(str(out / (name + ".clean.wav")), sr, y, stereo=True)
        ch = 0 if rep["ch"] == "J2" else 1
        v = x[:, ch].astype(np.float64)
        SKIP = int(0.6 * sr)                                                 # 老录音开头 0.6 s 是直流漂移垃圾, 不计入“说话帧”
        d0, n = frame_rms_db(v, sr)
        valid = np.arange(len(d0)) * n >= SKIP
        yf = np.asarray(y, dtype=np.float64) * 10 ** (-rep["gain_db"] / 20)        # 换回归一化前的电平, 和原始比
        d1, _ = frame_rms_db(yf, sr)
        p10, p90 = np.percentile(d0[valid], [10, 90])
        q, s = valid & (d0 <= p10 + 0.15 * (p90 - p10)), valid & (d0 >= p90)
        nb, na = 10 * np.log10(np.mean(10 ** (d0[q] / 10))), 10 * np.log10(np.mean(10 ** (d1[q] / 10)))
        sb, sa = 10 * np.log10(np.mean(10 ** (d0[s] / 10))), 10 * np.log10(np.mean(10 ** (d1[s] / 10)))
        g = 10 ** ((sb - sa) / 20)
        seg = sb - 10 * np.log10(np.mean((v[: len(d1) * n].reshape(-1, n)[s] - yf[: len(d1) * n].reshape(-1, n)[s] * g) ** 2) / ve.FULL ** 2) if s.any() else float("nan")   # 处理后 (电平对齐) 对原始的段信噪比; 含被压掉的噪声, 只作参考
        r = {"file": name, "sec": round(len(x) / sr, 1), "ch": rep["ch"], "snr_by_ch": rep["snr_by_ch"], "noise_before": round(nb, 1), "noise_after": round(na, 1),
             "noise_drop": round(nb - na, 1), "speech_before": round(sb, 1), "speech_change": round(sa - sb, 1),
             "snr_before": round(sb - nb, 1), "snr_after": round(sa - na, 1), "seg_db": round(float(seg), 1), "tones": rep["tones"], "clicks": rep["clicks_fixed"],
             "gain_db": rep["gain_db"], "peak_before": rep["peak_before_dbfs"], "peak_after": rep["peak_after_dbfs"]}
        rows.append(r)
        print("%-16s %5.1fs 用 %-2s | 底噪 %6.1f → %6.1f dBFS (压低 %5.1f) | 说话 %6.1f → %6.1f | 信噪比 %5.1f → %5.1f dB | 语音段相对原声 %5.1f dB | 单音 %s | 去尖脉冲 %d | 增益 %+5.1f dB" % (
            name, r["sec"], r["ch"], nb, na, nb - na, sb, sa, sb - nb, sa - na, seg, rep["tones"], rep["clicks_fixed"], rep["gain_db"]))
        # 前后对比图: 频谱图 (原始所选声道 / 处理后归一化前) + 20 ms 帧电平
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        import scipy.signal as sg
        plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
        plt.rcParams["axes.unicode_minus"] = False
        fig, ax = plt.subplots(3, 1, figsize=(16, 10))
        yo = np.asarray(y, dtype=np.float64)
        for k, (sig, ttl) in enumerate(((v, "原始 (%s)" % rep["ch"]), (yo, "处理后 (已归一化)"))):
            fr, tt, S = sg.spectrogram(sig, sr, nperseg=1024, noverlap=768)
            ax[k].pcolormesh(tt, fr, 10 * np.log10(S / ve.FULL ** 2 + 1e-18), shading="auto", vmin=-125, vmax=-35, cmap="magma")
            ax[k].set_ylim(0, 8000)
            ax[k].set_title(ttl)
        t0 = np.arange(len(d0)) * n / sr
        ax[2].plot(t0, d0, lw=0.6, label="原始 20 ms 帧电平")
        ax[2].plot(np.arange(len(d1)) * n / sr, d1 + rep["gain_db"], lw=0.6, label="处理后 (归一化后)")
        ax[2].set_ylim(max(-110, min(d1.min() + rep["gain_db"], -60) - 3), 0)
        ax[2].grid(alpha=0.3)
        ax[2].legend(loc="lower right")
        ax[2].set_xlabel("s")
        fig.suptitle(name)
        fig.tight_layout()
        fig.savefig(str(out / (name + ".png")), dpi=80)
        plt.close(fig)
    (out / "eval.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
