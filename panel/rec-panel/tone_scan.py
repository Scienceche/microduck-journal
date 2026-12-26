#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""探针 (2026-12-25, 只读): 底噪里的单音普查。
   做法: 找出“没说话的帧” → 只在**连续**的安静段里开窗 (不把不连续的帧拼起来 —— 拼接会让相位跳变, 把单音摊成一片, 第一版自检就是这么错的),
   Blackman-Harris 窗 (旁瓣 −92 dB, 强线旁边不会冒出假线) 平均成谱 → 找出高出本地底噪 (约 600 Hz 宽的中位包络) ≥ 阈值的线,
   给出: 精确频率 (外差法, 整段录音上估)、单音功率 dBFS、前半 / 后半各自的电平 (稳不稳)、和候选时钟的关系。
   --selftest: 先用合成信号校准 (白噪声 −56 dBFS + 4 条已知单音 + 类说话的带通噪声 burst, 把安静帧打散), 判据过了再用到真录音。
用法: python tone_scan.py <wav> [--chan 0,1] [--nper 4096] [--prom 6] [--top 30]
      python tone_scan.py --selftest"""
import sys

import numpy as np
import scipy.io.wavfile as wf
import scipy.signal as sg

FULL = 32768.0


def frame_db(x, sr, ms=20.0):
    n = int(sr * ms / 1000.0)
    m = len(x) // n
    f = x[:m * n].reshape(m, n).astype(np.float64)
    return 10.0 * np.log10(np.mean(f * f, axis=1) + 1e-12), n


def runs(mask):
    out, i, n = [], 0, len(mask)
    while i < n:
        if mask[i]:
            j = i
            while j + 1 < n and mask[j + 1]:
                j += 1
            out.append((i, j + 1))
            i = j + 1
        else:
            i += 1
    return out


def noise_psd(v, sr, nper, frac=0.15):
    """连续安静段内开窗平均的 PSD (码²/Hz)。安静段都不够长就把窗缩一半再试。"""
    fd, fn = frame_db(v, sr)
    p10, p90 = np.percentile(fd, [10, 90])
    quiet = fd <= p10 + (p90 - p10) * frac
    while True:
        win = sg.windows.blackmanharris(nper, sym=False)
        acc, cnt, half = np.zeros(nper // 2 + 1), [], 0
        for i, j in runs(quiet):
            s, e, half = i * fn, j * fn, half + (j - i) * fn / 2
            for s0 in range(s, e - nper + 1, nper // 2):
                seg = v[s0:s0 + nper]
                acc += np.abs(np.fft.rfft((seg - seg.mean()) * win)) ** 2
                cnt.append((s0 + nper / 2) < half)
        if len(cnt) >= 8 or nper <= 1024:          # 安静段可能全在后半 (先说话后安静), 不要求两半都有
            break
        nper //= 2
    assert len(cnt) >= 4, "安静段太短, 连 4 片窗都开不出来"
    # 单边谱要乘 2 (直流 / 奈奎斯特格除外) —— 第一版自检里谱上电平恒比外差法低 3 dB, 就是漏了这个 2
    P = 2.0 * acc / len(cnt) / (sr * (win ** 2).sum())
    P[0] /= 2.0
    if nper % 2 == 0:
        P[-1] /= 2.0
    return np.fft.rfftfreq(nper, 1.0 / sr), P, np.array(cnt), quiet.sum() * fn / sr, nper, quiet, fn


def scan(v, sr, f, P, halves, prom_min, top):
    df = f[1] - f[0]
    spec = 10 * np.log10(P + 1e-30)
    base = sg.medfilt(spec, int(round(600.0 / df)) | 1)
    pk, pr = sg.find_peaks(spec - base, prominence=prom_min, distance=max(3, int(round(60.0 / df))))
    order = np.argsort(pr["prominences"])[::-1]
    rows = []
    for i in order[:top]:
        w = slice(max(0, pk[i] - 4), pk[i] + 5)
        power = float(np.sum(np.maximum(P[w] - 10 ** (base[w] / 10), 0)) * df)
        hz = refine_freq(v, sr, float(f[pk[i]]), *halves[2])
        lv = [heterodyne_level(v, sr, hz, sel, halves[3]) for sel in halves[0]]
        rows.append((hz, 10 * np.log10(power / FULL ** 2), float(pr["prominences"][i]), float(spec[pk[i]] - base[pk[i]]), lv))
    return rows, df


def heterodyne(v, sr, f0, fn):
    n = (len(v) // fn) * fn
    t = np.arange(n) / sr
    z = v[:n] * np.exp(-2j * np.pi * f0 * t)
    w = sg.windows.hann(fn, sym=False)
    z = z.reshape(-1, fn) * w
    return z.sum(axis=1), w.sum()


def refine_freq(v, sr, f0, quiet, fn):
    """外差法: 相邻两帧 (都安静且相邻) 的复幅度相位差 → 频率偏差, 迭代两遍。"""
    f = float(f0)
    for _ in range(2):
        A, _ = heterodyne(v, sr, f, fn)
        ok = quiet[1:] & quiet[:-1]
        d = np.angle(A[1:] * np.conj(A[:-1]))[ok]
        wt = (np.abs(A[1:] * np.conj(A[:-1])))[ok]
        if not len(d) or wt.sum() <= 0:
            return f
        f += float(np.sum(wt * d) / wt.sum()) / (2 * np.pi * fn / sr)
    return f


def heterodyne_level(v, sr, f0, sel, fn):
    A, ws = heterodyne(v, sr, f0, fn)
    m = (np.arange(len(A)) < len(A) // 2) if sel == "前半" else (np.arange(len(A)) >= len(A) // 2)
    a2 = 2.0 * np.median(np.abs(A[m]) ** 2) / ws ** 2
    return 10 * np.log10(a2 / FULL ** 2 + 1e-30)


def relate(hz, sr):
    rel = []
    for nm, b in (("50", 50.0), ("46.875", 46.875), ("100", 100.0), ("1500", 1500.0), ("60", 60.0)):
        k = hz / b
        if abs(k - round(k)) < 0.01 and round(k) >= 1:
            rel.append("%s×%d" % (nm, round(k)))
    if hz > 1000:
        kk = sr / hz
        if abs(kk - round(kk)) < 0.02:
            rel.append("48k/%d" % round(kk))
    return " ".join(rel)


def selftest():
    sr = 48000
    rng = np.random.default_rng(1)
    t = np.arange(sr * 24) / sr
    x = rng.normal(0, 10 ** (-56 / 20) * FULL, t.size)                       # 白噪声, 总电平 −56 dBFS
    truth = {2109.375: -28.0, 1500.0: -37.0, 50.0: -29.0, 6000.0: -39.0}
    for hz, lv in truth.items():
        x += 10 ** (lv / 20) * FULL * np.sqrt(2) * np.sin(2 * np.pi * hz * t + 0.3)      # 幅度 = RMS×√2 → 该线 RMS 正是 lv dBFS
    # 类说话: 300–3400 Hz 带通噪声 burst, −20 dBFS, 占约六成时间 (把安静帧打散)
    sos = sg.butter(4, [300, 3400], btype="bandpass", fs=sr, output="sos")
    spk = sg.sosfilt(sos, rng.normal(0, 1, t.size))
    spk = 10 ** (-20 / 20) * FULL * spk / np.sqrt(np.mean(spk ** 2))
    on = np.zeros(t.size, dtype=bool)
    s = 0.3
    while s < 23:
        e = s + rng.uniform(0.3, 2.0)
        on[int(s * sr):int(e * sr)] = True
        s = e + rng.uniform(0.15, 1.5)
    x[on] += spk[on]
    x = np.round(x).astype(np.int16).astype(np.float64)
    f, P, halves, secs, nper, quiet, fn = noise_psd(x, sr, 4096)
    rows, df = scan(x, sr, f, P, (["前半", "后半"], None, (quiet, fn), fn), 6.0, 30)
    print("自检: 白噪声 −56 dBFS + 4 条已知单音 + 类说话 burst; 安静帧 %.1f s, nper=%d (%.1f Hz 一格)" % (secs, nper, df))
    bad = 0
    for hz, lv in truth.items():
        hit = min(rows, key=lambda r: abs(r[0] - hz)) if rows else (0, -200)
        ok = abs(hit[0] - hz) <= 0.6 and abs(hit[1] - lv) <= 1.0 and abs(hit[4][0] - lv) <= 1.0 and abs(hit[4][1] - lv) <= 1.0
        bad += not ok
        print("  %9.3f Hz  真 %.1f dBFS → 读到 %10.3f Hz  谱 %.1f  外差前半 %.1f / 后半 %.1f dBFS (高出本地 %.1f dB)  %s" % (hz, lv, hit[0], hit[1], hit[4][0], hit[4][1], hit[3], "OK" if ok else "FAIL"))
    extra = [r for r in rows if all(abs(r[0] - hz) > 40 for hz in truth)]
    print("  白噪声 / 说话 burst 里误报 (≥ 6 dB) 的线: %d 条, 最响 %.1f dBFS %s" % (len(extra), max([r[1] for r in extra] + [-200]), [(round(r[0], 1), round(r[1], 1)) for r in extra[:8]]))
    assert bad == 0, "判据没校准: 已知单音读不回来"
    print("  判据校准通过")
    return 0


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    a = sys.argv[1:]
    if "--selftest" in a:
        return selftest()
    sr, x = wf.read(a[0])
    chans = [int(c) for c in (a[a.index("--chan") + 1].split(",") if "--chan" in a else ["0", "1"])]
    nper = int(a[a.index("--nper") + 1]) if "--nper" in a else 4096
    prom_min = float(a[a.index("--prom") + 1]) if "--prom" in a else 6.0
    top = int(a[a.index("--top") + 1]) if "--top" in a else 30
    name = a[0].split("/")[-1].split("\\")[-1]
    print("== %s (%.1f s)  列出高出本地底噪 ≥ %.0f dB 的线 (按突出程度排序)" % (name, len(x) / sr, prom_min))
    for c in chans:
        v = x[:, c].astype(np.float64)
        f, P, cnt, secs, nper, quiet, fn = noise_psd(v, sr, nper)
        rows, df = scan(v, sr, f, P, (["前半", "后半"], None, (quiet, fn), fn), prom_min, top)
        tot = 10 * np.log10(sg.welch(v, sr, nperseg=4096)[1].sum() * (sr / 4096) / FULL ** 2)
        print("  声道 %s: 安静帧 %.1f s (开窗 %d 片: 前半 %d / 后半 %d), %.1f Hz 一格; 整段底噪总电平约 %.1f dBFS" % (
            "L·J2" if c == 0 else "R·J9", secs, len(cnt), int(cnt.sum()), int(len(cnt) - cnt.sum()), df, tot))
        print("     %-11s %-8s %-7s  %-16s  %s" % ("Hz", "dBFS", "高出dB", "前半/后半 dBFS", "关系"))
        for hz, tdb, prom, hi, lv in rows:
            print("     %-11.3f %-8.1f %-7.1f  %-7.1f / %-7.1f  %s" % (hz, tdb, hi, lv[0], lv[1], relate(hz, sr)))
        print("     → %d 条线合计 %.1f dBFS" % (len(rows), 10 * np.log10(sum(10 ** (r[1] / 10) for r in rows) + 1e-30)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
