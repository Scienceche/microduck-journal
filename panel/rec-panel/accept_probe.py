#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""探针 (2026-12-25, 只读): 用户验收录音的细查。
  ① 说话帧上的平均谱: 原始 vs 降噪版 (换回归一化前), 看降噪版在说话段里还剩什么 —— 窄带残线 (高出本地中位包络 ≥ 10 dB 的);
  ② 2 kHz 单音在“安静帧 / 说话帧”各自的电平 (原始 / 降噪版), 看单音是不是时有时无 (时有时无的单音在说话段里去不掉);
  ③ 说话帧里残留噪声的估计: 降噪版在明显是噪声的频段 (7.5–10 kHz, 已被带限切掉 = 0) 不行, 改看
     原始与降噪版在同一说话帧上的功率差 (被压掉的量)。
用法: python accept_probe.py <raw.wav> <clean.wav> [gain_db]   (gain_db = 录音台报告里的增益, 不给按 24 算)"""
import sys
import wave

import numpy as np

sys.path.insert(0, ".")
import voice_enh as ve  # noqa: E402

NFFT, HOP, SR = ve.NFFT, ve.HOP, 48000
GAIN_DB = 24.0                                                   # 不给参数时按这个算 (12-25 02:10 那版三段都顶在 +24 上限)


def load(path):
    with wave.open(path, "rb") as w:
        n = w.getnframes()
        a = np.frombuffer(w.readframes(n), dtype="<i2").reshape(-1, w.getnchannels())
    return a


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    raw, cl = load(sys.argv[1]), load(sys.argv[2])
    name = sys.argv[1].split("/")[-1].split("\\")[-1]
    # 用哪个声道: 降噪版和哪个声道的相关性高 (J9=1, J2=0)
    c = cl[:, 0].astype(np.float64)
    ch = int(np.argmax([abs(np.corrcoef(raw[2000:len(c) - 2000:7, k], c[2000:len(c) - 2000:7]))[0, 1] if len(c) > 14000 else 0 for k in (0, 1)]))
    v = raw[:, ch].astype(np.float64)
    Xr = ve.stft(v)
    Xc = ve.stft(c)
    f = np.fft.rfftfreq(NFFT, 1.0 / SR)
    dbr = ve._sel_db(Xr, SR, ve.SEL_BAND)
    p10, p90 = np.percentile(dbr, [10, 90])
    quiet, speech = dbr <= p10 + 0.15 * (p90 - p10), dbr >= p10 + 0.6 * (p90 - p10)
    band = f <= 7300
    fb = f[band]
    # 归一化增益: 用两边的比值估 (说话帧全带功率比的平方根)
    g = 10 ** ((float(sys.argv[3]) if len(sys.argv) > 3 else GAIN_DB) / 20)   # 归一化增益 (降噪版文件里已经乘进去了)
    print("== %s  声道 %s  安静帧 %.1f s / 说话帧 %.1f s  (归一化增益约 %+.1f dB)" % (
        name, "J2" if ch == 0 else "J9", quiet.sum() * HOP / SR, speech.sum() * HOP / SR, 20 * np.log10(g)))
    Pr = (np.abs(Xr[speech][:, band]) ** 2).mean(axis=0)
    Pc = (np.abs(Xc[speech][:, band]) ** 2).mean(axis=0) / (g * g)          # 除回去 = 归一化前的电平
    qr = (np.abs(Xr[quiet][:, band]) ** 2).mean(axis=0) if quiet.sum() >= 4 else None
    qc = (np.abs(Xc[quiet][:, band]) ** 2).mean(axis=0) / (g * g) if quiet.sum() >= 4 else None
    db = lambda p: 10 * np.log10(p / (NFFT ** 2 * 0.375 * ve.FULL ** 2) + 1e-30)
    print("   说话帧全带 (到 7.3 kHz) 功率 (降噪版换回归一化前): 原始 %.1f → 降噪 %.1f dBFS (说话段里总共只少 %.1f dB)" % (
        db(Pr.sum()), db(Pc.sum()), db(Pr.sum()) - db(Pc.sum())))
    # ① 降噪版说话帧谱里的窄带残线
    s_db, r_db = db(Pc), db(Pr)
    med = np.array([np.median(s_db[max(0, i - 30): i + 31]) for i in range(len(s_db))])
    pk = [i for i in range(2, len(s_db) - 2) if s_db[i] - med[i] >= 10 and s_db[i] >= s_db[i - 1] and s_db[i] >= s_db[i + 1]]
    lines = sorted([(round(float(s_db[i] - med[i]), 1), round(float(fb[i]), 1), round(float(s_db[i]), 1)) for i in pk], reverse=True)[:8]
    print("   降噪版说话帧谱里高出本地包络 ≥ 10 dB 的线 (高出dB, Hz, dBFS): %s" % lines)
    # 分频段: 说话段里压掉多少
    for lo, hi in ((100, 300), (300, 1000), (1000, 3000), (3000, 6000)):
        s = (fb >= lo) & (fb < hi)
        print("     %4d–%4d Hz: 原始 %6.1f  降噪 %6.1f dBFS  (差 %5.1f dB)" % (lo, hi, db(Pr[s].sum()), db(Pc[s].sum()), db(Pr[s].sum()) - db(Pc[s].sum())))
    # ② 单音: 原始安静帧谱里最响的线
    if qr is not None:
        q_db = db(qr)
        qmed = np.array([np.median(q_db[max(0, i - 30): i + 31]) for i in range(len(q_db))])
        qpk = sorted([(round(float(q_db[i] - qmed[i]), 1), i) for i in range(2, len(q_db) - 2) if q_db[i] - qmed[i] >= 6 and q_db[i] >= q_db[i - 1] and q_db[i] >= q_db[i + 1]], reverse=True)[:6]
        print("   原始安静帧谱里的线 (高出dB, Hz, dBFS): %s" % [(p, round(float(fb[i]), 1), round(float(q_db[i]), 1)) for p, i in qpk])
        for p, i in qpk[:3]:
            w = slice(max(0, i - 1), i + 2)
            print("     %7.1f Hz 这一格 ±1: 安静帧 原始 %.1f → 降噪 %.1f | 说话帧 原始 %.1f → 降噪 %.1f  dBFS" % (
                fb[i], db(qr[w].sum()), db(qc[w].sum()), db(Pr[w].sum()), db(Pc[w].sum())))
    # 逐 0.5 s: 原始里 2 kHz 附近最强线的电平 (看单音是不是一直在)
    k = (fb >= 1900) & (fb <= 2200)
    t0 = np.arange(Xr.shape[0]) * HOP / SR
    out, out2 = [], []
    k2 = (fb >= 44) & (fb <= 53)
    for a in np.arange(0, t0[-1], 0.5):
        m = (t0 >= a) & (t0 < a + 0.5)
        if m.sum() < 4:
            continue
        pwr = (np.abs(Xr[m][:, band]) ** 2).mean(axis=0)
        sg = "S" if speech[m].mean() > 0.5 else "-"
        out.append("%4.1fs:%s%.0f" % (a, sg, db(pwr[k].max())))
        out2.append("%s%.0f" % (sg, db(pwr[k2].max())))
    print("   原始 1.9–2.2 kHz 最强一格的逐 0.5 s 电平 (dBFS/格; S=这半秒大半是说话帧): " + " ".join(out))
    print("   同法看 50 Hz 附近 (47–52 Hz) 最强一格: " + " ".join(out2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
