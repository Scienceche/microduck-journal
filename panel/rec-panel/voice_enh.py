#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""voice_enh.py — 鸭子录音台的录音降噪 (2026-12-25 新写; 只用 numpy + 标准库, 鸭子上没有 scipy)。

为什么要有它 (12-25 实测, 见 microduck-journal/docs/调试记录-2026-12-25-录音杂音*):
  · 拆掉风扇后底噪仍有 −40 dBFS (说话 −20 dBFS, 信噪比约 21 dB); J2 (左) 比 J9 (右) 还吵 3–14 dB,
    舵机带电时 J2 上有成串的单向尖脉冲; 另有一条 2 kHz 左右的稳态单音 (−52 dBFS) 和约 50 Hz 的哼声。
  · 录音台原来按 100 ms 块“减掉本块均值”去直流: ADC 的直流随信号功率变 (偶次失真), 块内漂移留着、块边界跳变,
    每段录音开头 0.3 s 是“噗 + 锯齿嗡”。回放走的喇叭又是左声道 (最吵的 J2)。

处理链 (全部在 numpy 里, 录完离线跑一遍):
  1. 选声道: 两个咪头各算“说话帧电平 − 安静帧电平”(200–4000 Hz), 取信噪比高的那路;
  2. 去尖脉冲: 二阶差分超出本 5 ms 块中位数 6 倍、且连续 ≤ 3 个样本的点, 线性插值 (更长的 run 是语音爆破音, 不动);
  3. STFT (1024 点 / 256 步进, 汉宁窗); 4. 带限: 55 Hz 以下和 7.2 kHz 以上切掉 (语言用不上, 噪声大半在这两头);
  5. 稳态单音: 只在“安静帧”的平均谱里找高出本地 8 dB 的窄峰, 逐条挖陷波 (语音谐波在安静帧里没有, 不会误伤);
  6. 噪声谱: 按帧能量判语音 (前后各看 ≥0.75 s), 只用非语音帧估; 增益: log-MMSE (Ephraim-Malah, 判决引导先验信噪比);
  7. 停顿软门: 没说话时压到 −40 dB, 起振 15 ms / 释放 250 ms / 保持 300 ms;
  8. 归一化: 99.99% 幅值到 −1 dBFS; 最多放大 24 dB (只有底噪时) / 36 dB (有说话时); 个别超出的峰用限幅器平滑压掉。
接口:  enhance_stereo(sr, x) -> (y_int16 单声道, report)       x: int16 (N, 2) 或 (N,)
       命令行: python voice_enh.py <in.wav> <out.wav> [--report r.json]   (输出单声道, 16 bit, 同采样率)
自检:  python voice_enh.py --selftest   (合成信号: 已知单音 / 已知信噪比 / 已知尖脉冲, 判据先校准再用到真录音)"""
import json
import sys
import wave

import numpy as np

NFFT = 1024
HOP = 256
FULL = 32768.0
BAND = (55.0, 110.0, 6200.0, 7200.0)        # 低切: 55→110 Hz 升起; 高切: 6200→7200 Hz 落下
SEL_BAND = (200.0, 4000.0)                  # 选声道 / 算信噪比用的频带
G_FLOOR = 10 ** (-18 / 20)                  # 增益下限 (说话帧里最多压 18 dB)
G_FLOOR_NS = 10 ** (-45 / 20)               # 非语音帧的增益下限 (最多压 45 dB)
PAUSE_GAIN = 10 ** (-40 / 20)
TONE_PROM = 6.5                             # 单音在安静帧平均谱里高出本地包络多少 dB 才挖 (12-25 校准: J9 上 2062.5 Hz 是 7.7–8.1 dB)
GAIN_CAP_DB = 24.0                          # 增益上限 (只有底噪的录音: 放太大只会放大残余脉冲噪声)
GAIN_CAP_SPEECH_DB = 36.0                   # 有说话时的增益上限
SPEAK_SNR_DB = 6.0                          # “有说话”: 200–4000 Hz 帧电平 p90−p10 ≥ 6 dB (12-25 手头录音: 只有底噪 1.8–5.3, 有说话 ≥ 6.2)


def _win(n):
    return 0.5 - 0.5 * np.cos(2.0 * np.pi * np.arange(n) / n)          # 周期汉宁窗


def stft(x, nbin=None):
    """STFT → (帧数, nbin) 复数谱。分块算 (每块 1024 帧): 120 s 录音 (22500 帧) 不会一次占几百 MB。
    nbin 默认全部 513 格; 调用方只要带内的格时传 band_bins(sr)。"""
    assert len(x) > NFFT * 2, "录音太短 (< %d 个样本)" % (NFFT * 2)
    nbin = NFFT // 2 + 1 if nbin is None else nbin
    pad = NFFT // 2
    xp = np.concatenate([x[pad:0:-1], x, x[-2:-2 - pad:-1]])
    m = (len(xp) - NFFT) // HOP + 1
    sw = np.lib.stride_tricks.sliding_window_view(xp, NFFT)[: m * HOP : HOP]
    out = np.empty((m, nbin), dtype=np.complex128)
    w = _win(NFFT)
    for s in range(0, m, 1024):
        out[s : s + 1024] = np.fft.rfft(sw[s : s + 1024] * w, axis=1)[:, :nbin]
    return out


def istft(X, n):
    pad = NFFT // 2
    total = (X.shape[0] - 1) * HOP + NFFT
    y = np.zeros(total)
    wsum = np.zeros(total)
    w = _win(NFFT)
    w2 = w * w
    if X.shape[1] < NFFT // 2 + 1:                 # 只算了带内 (KB) 的格: 其余格本来就是 0, 补零
        full = np.zeros((X.shape[0], NFFT // 2 + 1), dtype=X.dtype)
        full[:, : X.shape[1]] = X
        X = full
    fr = np.fft.irfft(X, NFFT, axis=1) * w
    for i in range(X.shape[0]):
        s = i * HOP
        y[s : s + NFFT] += fr[i]
        wsum[s : s + NFFT] += w2
    y /= np.maximum(wsum, 1e-3)
    return y[pad : pad + n]


def _expint_table():
    """E1(v) = ∫_v^∞ e^{-t}/t dt 的查表 (log v 等距), 供 log-MMSE 用; v ≤ 1 用级数, v > 1 用 64 点 Gauss-Laguerre。"""
    lv = np.linspace(-8, 3, 2201)
    v = 10.0 ** lv
    out = np.empty_like(v)
    s = v <= 1.0
    vs = v[s]
    out[s] = -0.5772156649015329 - np.log(vs) + vs * (1 - vs * (1 / 4 - vs * (1 / 18 - vs * (1 / 96 - vs / 600))))
    gx, gw = np.polynomial.laguerre.laggauss(64)
    vl = v[~s]
    out[~s] = np.exp(-vl) * (gw[None, :] / (gx[None, :] + vl[:, None])).sum(axis=1)
    return lv, out


_LV, _E1 = _expint_table()
_V, _H = 10.0 ** _LV, np.exp(0.5 * _E1)         # 同一张表直接按 v 查 exp(0.5·E1(v)) (log-MMSE 循环里用, 省掉每帧的 log10 / exp)


def exp1(v):
    return np.interp(np.log10(np.maximum(v, 1e-8)), _LV, _E1, left=_E1[0], right=0.0)


def _run_median_db(db, half):
    pad = np.pad(db, half, mode="edge")
    return np.median(np.lib.stride_tricks.sliding_window_view(pad, 2 * half + 1), axis=1)


def declick(x, k=7.0, max_run=3, allow=None, allow_strict=None, k_strict=14.0):
    """孤立尖脉冲 → 线性插值。allow = 允许修的样本掩模 (None = 全部); 只在 allow 为真的地方修;
    allow_strict = 只在更严的门限 k_strict 下才修的样本 (语音帧)。返回 (新信号, 修掉的样本数)。"""
    n = len(x)
    e = np.zeros(n)
    e[1:-1] = x[1:-1] - 0.5 * (x[:-2] + x[2:])
    B = 480                                                   # 10 ms 块
    m = n // B
    ae = np.abs(e)
    bad = np.zeros(n, dtype=bool)
    if m:
        med = np.median(ae[: m * B].reshape(m, B), axis=1)
        bad[: m * B] = ae[: m * B] > np.repeat(np.maximum(k * med, 1e-9), B)
    if n - m * B > 30:
        bad[m * B :] = ae[m * B :] > k * max(float(np.median(ae[m * B :])), 1e-9)
    bad[:2] = bad[-2:] = False
    if allow is not None:
        bad &= allow
    if allow_strict is not None:
        thr_s = np.maximum(k_strict * med, 1e-9) if m else None
        if m:
            bad[: m * B] |= allow_strict[: m * B] & (ae[: m * B] > np.repeat(thr_s, B))
    y = x.copy()
    fixed = 0
    # 逐段 run: 长度 ≤ max_run 的才修 (修 run 本身并向两侧各扩 2 个样本)
    d = np.diff(np.concatenate([[0], bad.astype(np.int8), [0]]))
    starts, ends = np.nonzero(d == 1)[0], np.nonzero(d == -1)[0]
    okr = (ends - starts) <= max_run
    rs, re_ = np.maximum(starts[okr] - 2, 0), np.minimum(ends[okr] + 2, n)
    rl = re_ - rs
    if rl.size:
        rep = np.repeat(rs, rl) + np.arange(int(rl.sum())) - np.repeat(np.cumsum(rl) - rl, rl)     # 一次拼出全部修复下标
        keep = np.ones(n, dtype=bool)
        keep[rep] = False
        y[rep] = np.interp(rep, np.nonzero(keep)[0], x[keep])
        fixed = int(len(rep))
    return y, fixed


def quiet_mask(S_band_db, frac=0.15):
    """安静帧: 带内电平最低的那一档 (p10 + frac×(p90−p10) 以下)。"""
    p10, p90 = np.percentile(S_band_db, [10, 90])
    return S_band_db <= p10 + frac * (p90 - p10), p10, p90


def tone_notches(X, q, sr):
    """安静帧平均谱里的窄峰 → (频率列表, 频域陷波掩模)。"""
    K = X.shape[1]
    f = np.fft.rfftfreq(NFFT, 1.0 / sr)[:K]                 # X 可能只有带内的 KB 格
    if q.sum() < 8:                                         # 没有安静帧: 不找 (全段平均谱里有语音谐波, 会误伤)
        return [], np.ones(X.shape[1])
    P = (np.abs(X[q]) ** 2).mean(axis=0)
    db = 10 * np.log10(P + 1e-30)
    prom = db - _run_median_db(db, 30)                     # ±30 格 ≈ ±1.4 kHz 的本地包络
    inner = prom[1:-1]
    pk = np.nonzero((inner > TONE_PROM) & (inner >= prom[:-2]) & (inner >= prom[2:]))[0] + 1
    mask = np.ones(K)
    tones = []
    for i in pk:
        f0 = f[i]
        if f0 < BAND[0] + 30 or f0 > BAND[3] - 60:
            continue
        df = np.abs(f - f0)
        g = np.where(df <= 60.0, 0.0, np.where(df >= 130.0, 1.0, 0.5 - 0.5 * np.cos(np.pi * (df - 60.0) / 70.0)))
        mask = np.minimum(mask, g)
        tones.append(round(float(f0), 1))
    return tones, mask


def _block_min(es, L):
    """滑动最小值: 每个位置取“本块前缀 + 上一整块”里的最小 (窗口在 L 与 2L 之间)。"""
    M = len(es)
    nb = -(-M // L)
    pad = np.concatenate([es, np.full(nb * L - M, np.inf)])
    blk = pad.reshape(nb, L)
    bmin = blk.min(axis=1)
    pre = np.minimum.accumulate(blk, axis=1)
    prev = np.concatenate([[np.inf], bmin[:-1]])
    out = np.minimum(pre, prev[:, None]).ravel()[:M]
    return out


def noise_psd(S, sr, floor_db=1.0, speech_db=4.0):
    """按帧能量判语音 (门限 = 前后各 ≥0.75 s 窗口内平滑能量的最小值 + 偏置 + speech_db), 噪声谱只在非语音帧上估:
    前后各 ±0.75 s 的方窗平均; 这段里没有非语音帧就用整段的非语音帧平均。返回 (λ 噪声谱 M×K, 语音帧占比)。"""
    M, K = S.shape
    hop = HOP / sr
    L = max(8, int(round(0.75 / hop)))
    fb = np.fft.rfftfreq(NFFT, 1.0 / sr)[:K]
    sb = (fb >= SEL_BAND[0]) & (fb <= SEL_BAND[1])
    e = 10 * np.log10(S[:, sb].sum(axis=1) + 1e-30)                             # 只看 200–4000 Hz: J2 的脉冲噪声是宽带的
    es = np.median(np.lib.stride_tricks.sliding_window_view(np.pad(e, 4, mode="edge"), 9), axis=1)
    # 局部最小值 (前后各 ≥0.75 s) 和全段第 5 百分位取小: 这一段里没有安静帧时, 局部最小值就是语音电平,
    # 退回全段底噪 + 6 dB —— 宁可这一段少压, 不能把语音当噪声压掉 (12-25 真录音 232950 就发生过)。
    fl = np.minimum(np.minimum(_block_min(es, L), _block_min(es[::-1], L)[::-1]), np.percentile(es, 5) + 6.0) + floor_db
    speech = es > fl + speech_db
    speech = np.convolve(speech.astype(float), np.ones(7), mode="same") > 0          # 前后各扩 3 帧 (16 ms)
    speech = np.maximum.accumulate(np.where(speech, np.arange(M), -10 ** 9)) >= np.arange(M) - 20        # 语音后挂 20 帧 (≈107 ms)
    noise = ~speech
    w = _win(2 * L + 1)
    glob = S[noise].mean(axis=0) if noise.sum() >= 10 else S.min(axis=0)
    margin = es - fl                                                 # 每帧高出噪声底多少 dB (给增益下限做过渡)
    if noise.sum() == 0:
        return np.tile(glob, (M, 1)), speech, margin
    # 沿时间做 ±L 帧的方窗平均, 用累加和。累加和沿“最后一维”才算得快: 鸭子上 (2103,513) 沿第 0 轴 116 ms,
    # 转置成 (513,2103) 沿最后一维 8.5 ms (12-25 实测) —— 所以把时间轴放到最后一维再累加, 结果转回来。
    idx = np.arange(M)
    lo, hi = np.maximum(idx - L, 0), np.minimum(idx + L + 1, M)
    def box(a):
        """(M,K) → 每帧前后各 L 帧内沿时间求和 (M,K)。"""
        at = np.zeros((K, M + 1))
        np.copyto(at[:, 1:], a.T)
        c = np.cumsum(at, axis=1)
        return (c[:, hi] - c[:, lo]).T
    num = box(S * noise[:, None])
    cn = np.cumsum(np.concatenate([[0.0], noise]))                       # 窗内非语音帧数 (每格相同)
    den = (cn[hi] - cn[lo])[:, None]
    lam = np.where(den > 0.05 * (2 * L + 1), num / np.maximum(den, 1e-12), glob[None, :])
    # 第二遍: 非语音帧里比整段噪声谱高 7 dB 以上的 (帧, 格) 不计入 (残留的弱语音 / 脉冲)
    keep = noise[:, None] & (S < 5.0 * glob[None, :])
    num2 = box(S * keep)
    den2 = box(keep)
    with np.errstate(divide="ignore", invalid="ignore"):
        lam2 = np.where(den2 > 0.05 * (2 * L + 1), num2 / np.maximum(den2, 1e-12), lam)
    return np.ascontiguousarray(lam2), speech, margin


def mmse(X, S, lam, speech, margin):
    """判决引导先验信噪比的 log-MMSE 增益 (Ephraim-Malah)。S = |X|²。返回增强后的 STFT。
    递推只在 ξ 上: ξ[l] = a[l]·G[l−1]²·γ[l−1] + (1−a[l])·max(γ[l]−1, 0); 其余 (γ, a·γ_prev, 下限, 额外衰减)
    整段一次算好, 循环里每帧只剩十来次数组运算 (鸭子上一次 numpy 小运算约 10 µs, 12-25 实测)。"""
    M, K = S.shape
    u = np.clip((margin - 3.0) / 7.0, 0.0, 1.0)        # 0 = 明显是噪声 (≤3 dB), 1 = 明显是语音 (≥10 dB)
    a_dd = 0.90 + 0.08 * u                            # 语音帧平滑 (0.98); 噪声帧快掉 (0.90, τ≈27 ms)
    floor = 10 ** ((-45.0 + 27.0 * u) / 20)           # 增益下限 −45 dB … −18 dB
    extra = (10 ** (-30.0 / 20)) ** np.clip((8.0 - margin) / 5.0, 0.0, 1.0)      # 明显是噪声的帧额外衰减 (≤3 dB → −30 dB, ≥8 dB → 0)
    onset = speech & ~np.concatenate([[False], speech[:-1]])      # 语音起始帧
    gam = np.maximum(S / np.maximum(lam, 1e-20), 1e-6)
    gam_prev = np.concatenate([np.ones((1, K)), gam[:-1]])       # 第 0 帧的“前一帧”后验 = 1
    gam_prev[onset] = gam[onset]                                 # 起音: 先验信噪比从后验起步, 不衰减句头
    ag = a_dd[:, None] * gam_prev
    c = (1.0 - a_dd)[:, None] * np.maximum(gam - 1.0, 0.0)
    Xe = X * extra[:, None]
    G2 = np.ones(K)                                              # G_prev² (第 0 帧的前一帧增益 = 1)
    Y = np.empty_like(X)
    for l in range(M):
        if onset[l]:
            G2 = np.ones(K)
        xi = ag[l] * G2 + c[l]
        np.minimum(np.maximum(xi, 1e-4, out=xi), 1e3, out=xi)
        G = xi / (1.0 + xi)
        G *= np.interp(gam[l] * G, _V, _H, left=_H[0], right=1.0)     # exp(0.5·E1(v)) 查表
        np.maximum(G, floor[l], out=G)
        G2 = G * G
        Y[l] = Xe[l] * G
    return Y


def limit(y, sr, thr_db=-1.0, block=48, att_ms=3.0, rel_ms=80.0):
    """峰值限幅器: 归一化之后还有样本超过 thr_db 时, 用一条平滑的增益曲线压下来, 不硬削。
    每 block 个样本 (1 ms) 一格: 本格需要的增益 need = min(1, 门限 / 本格峰值)。增益曲线分两遍递推 (每秒 1000 格的 Python 循环):
      倒着走 a[i] = min(need[i], a[i+1] + (1−a[i+1])·att) —— 峰值之前增益按时间常数 att_ms 斜着降下来 (预看靠倒着递推实现), 到峰值那格正好够;
      正着走 g[i] = min(a[i], g[i−1] + (1−g[i−1])·rec) —— 峰值之后按 rel_ms 回升。
    两遍都带 min, 所以每格的增益都不超过这格的需要; 格边界取相邻两格的小值再线性过渡 → 整格内都不会过载。
    返回 (处理后的信号, 最大压低 dB)。"""
    n = len(y)
    m = max(2, -(-n // block))
    pk = np.abs(np.concatenate([y, np.zeros(m * block - n)])).reshape(m, block).max(axis=1)
    need = np.minimum(1.0, FULL * 10 ** (thr_db / 20) / np.maximum(pk, 1e-12))
    if need.min() >= 0.9999:                                                  # 没有要压的: 原样返回
        return y, 0.0
    att = 1.0 - np.exp(-block / (sr / 1000.0) / att_ms)
    rec = 1.0 - np.exp(-block / (sr / 1000.0) / rel_ms)
    a = np.empty(m)
    cur = 1.0
    for i in range(m - 1, -1, -1):
        cur = need[i] if need[i] < cur + (1.0 - cur) * att else cur + (1.0 - cur) * att
        a[i] = cur
    g = np.empty(m)
    cur = 1.0
    for i in range(m):
        cur = a[i] if a[i] < cur + (1.0 - cur) * rec else cur + (1.0 - cur) * rec
        g[i] = cur
    gb = np.minimum(g[:-1], g[1:])
    gs = np.interp(np.arange(n), np.arange(1, m) * block, gb, left=g[0], right=g[-1])
    return y * gs, float(-20 * np.log10(g.min()))


def band_mask(sr):
    f = np.fft.rfftfreq(NFFT, 1.0 / sr)
    lo = np.clip((f - BAND[0]) / (BAND[1] - BAND[0]), 0.0, 1.0)
    lo = 0.5 - 0.5 * np.cos(np.pi * lo)
    hi = np.clip((BAND[3] - f) / (BAND[3] - BAND[2]), 0.0, 1.0)
    hi = 0.5 - 0.5 * np.cos(np.pi * hi)
    return lo * hi, f


def band_bins(sr):
    """带限之后还有内容的格数 (到 7.2 kHz 为止)。再往上的格带限掩模是 0, 选声道以外的处理都不用算它们
    (鸭子上 FFT 和逐帧循环的花费都按格数走: 48 kHz 时 513 格 → 154 格)。"""
    bm, _ = band_mask(sr)
    return int(np.nonzero(bm > 0)[0][-1]) + 1


def soft_gate(y, sr):
    """没说话 → −40 dB。返回 (门控后的信号, 说话帧占比 0–1)。"""
    B = int(sr * 0.01)
    m = len(y) // B
    if m < 20:
        return y, 1.0
    p = np.mean(y[: m * B].reshape(m, B) ** 2, axis=1)
    db = 10 * np.log10(p + 1e-24)
    floor = np.percentile(db, 10)
    active = np.zeros(m, dtype=bool)
    on = False
    hold = 0
    for i in range(m):
        lvl = db[i] - floor
        if on:
            if lvl < 8.0:
                hold += 1
                if hold > 30:                               # 300 ms 保持
                    on = False
            else:
                hold = 0
        elif lvl > 14.0:
            on = True
            hold = 0
        active[i] = on
    if active.mean() > 0.92:                                # 几乎一直有声音 (或整段都是底噪): 不门控, 交给降噪
        return y, float(active.mean())
    tgt = np.where(active, 1.0, PAUSE_GAIN)
    k_s, k_l = 2, 25
    short = np.convolve(tgt, np.ones(k_s) / k_s, mode="same")
    long_ = np.convolve(tgt, np.ones(k_l) / k_l, mode="same")
    g = np.maximum(short, long_)
    gs = np.interp(np.arange(len(y)), (np.arange(m) + 0.5) * B, g)          # 块中心之间线性过渡
    return y * gs, float(active.mean())


def _sel_db(X, sr, sel):
    f = np.fft.rfftfreq(NFFT, 1.0 / sr)[: X.shape[1]]     # X 可能只有带内的 KB 格
    b = (f >= sel[0]) & (f <= sel[1])
    # 带内帧功率 (dBFS): Parseval + 单边 ×2 + 汉宁窗功率 0.375
    return 10 * np.log10(2.0 * (np.abs(X[:, b]) ** 2).sum(axis=1) / (NFFT ** 2 * 0.375 * FULL ** 2) + 1e-24)


def enhance_mono(x, sr, X0=None):
    """单声道 float (码) → (增强后的 float, info dict)。X0 = 调用方已经算好的这段信号的 STFT (省一次 FFT)。"""
    if X0 is None:
        X0 = stft(x)
    kb = band_bins(sr)
    X0 = np.ascontiguousarray(X0[:, :kb])                             # 带限之后只有带内的格有内容, 后面全按 KB 格算
    bm0 = band_mask(sr)[0][:kb]
    _, spk0, _ = noise_psd(np.abs(X0 * bm0[None, :]) ** 2, sr)         # 第一遍: 只为拿“哪些帧有语音”
    allow = np.zeros(len(x), dtype=bool)
    for l in np.nonzero(spk0)[0]:                                     # 语音帧覆盖的样本 (帧长 1024, 以帧起点计)
        s = l * HOP - NFFT // 2
        allow[max(0, s) : min(len(x), s + NFFT)] = True
    x, clicks = declick(x, allow=~allow, allow_strict=allow)            # 非语音帧正常修; 语音帧只修特别离谱的
    X = stft(x, kb)
    bmask = band_mask(sr)[0][:kb]
    db = _sel_db(X, sr, SEL_BAND)
    q, p10, p90 = quiet_mask(db)
    tones, tmask = tone_notches(X, q, sr)
    Xm = X * bmask[None, :] * tmask[None, :]
    S = np.abs(Xm) ** 2
    lam, speech, margin = noise_psd(S, sr)
    speech_frac = float(speech.mean())
    Y = mmse(Xm, S, lam, speech, margin)
    y = istft(Y, len(x))
    y, speech_frac = soft_gate(y, sr)
    peak = float(np.percentile(np.abs(y), 99.99))
    # 增益上限分两种 (12-25 用户验收录音: 说话只有 −35 dBFS, 三段都顶在 +24 dB, 降噪版峰值只剩 −5…−7 dBFS;
    # 只有底噪的录音放太大只会放大残余脉冲噪声 —— 所以按“有没有说话”分开)。
    cap_db = GAIN_CAP_SPEECH_DB if p90 - p10 >= SPEAK_SNR_DB else GAIN_CAP_DB
    gain = min(10 ** (-1 / 20) * FULL / max(peak, 1e-9), 10 ** (cap_db / 20))  # 99.99% 幅值 → −1 dBFS
    out, ldt = limit(y * gain, sr)                                            # 个别超过 −1 dBFS 的峰平滑压掉
    info = {"clicks_fixed": clicks, "tones": tones, "gain_db": round(20 * np.log10(gain), 1), "speech_frac": round(speech_frac, 2),
               "sel_p10_p90": (round(float(p10), 1), round(float(p90), 1)), "cap_db": cap_db, "limit_db": round(ldt, 1)}
    info["noise_before_dbfs"] = round(float(p10), 1)
    return np.clip(out, -0.97 * FULL, 0.97 * FULL), y, info              # 归一化后的 + 归一化前的 (算前后对比用)


def enhance_stereo(sr, x):
    """int16 (N,2) 或 (N,) → (y int16 单声道, report)。report 里的 dB 都是 dBFS。"""
    x = np.asarray(x)
    if x.ndim == 1:
        x = x[:, None]
    names = ["J2", "J9"] if x.shape[1] == 2 else ["ch%d" % i for i in range(x.shape[1])]
    ch = []
    kb = band_bins(sr)
    for c in range(x.shape[1]):
        v = x[:, c].astype(np.float64)
        X = stft(v, kb)
        db = _sel_db(X, sr, SEL_BAND)
        p10, p90 = np.percentile(db, [10, 90])
        ch.append((p90 - p10, v, db, p10, p90, X))
    best = int(np.argmax([c[0] for c in ch]))
    snr_b = [round(float(c[0]), 1) for c in ch]
    v, db, p10, p90 = ch[best][1], ch[best][2], ch[best][3], ch[best][4]
    y, y0, info = enhance_mono(v, sr, X0=ch[best][5])                  # 选中的那路 STFT 直接复用, 不再算一遍
    # 前后对比: 安静帧上的 RMS, 说话帧上的 RMS (同一套帧, 取原始信号定的安静 / 说话帧)
    Yd = _sel_db(stft(y0, kb), sr, SEL_BAND)
    q = db <= p10 + 0.15 * (p90 - p10)
    spk = db >= p90
    # 帧级 dB 换算成同一帧长的功率再平均
    noise_b = 10 * np.log10(np.mean(10 ** (db[q] / 10))) if q.any() else float("nan")
    noise_a = 10 * np.log10(np.mean(10 ** (Yd[q] / 10))) if q.any() else float("nan")
    speech_b = 10 * np.log10(np.mean(10 ** (db[spk] / 10))) if spk.any() else float("nan")
    speech_a = 10 * np.log10(np.mean(10 ** (Yd[spk] / 10))) if spk.any() else float("nan")
    rep = {"ch": names[best], "snr_before_db": snr_b[best], "snr_by_ch": dict(zip(names, snr_b)),
           "snr_after_db": round(speech_a - noise_a, 1) if q.any() and spk.any() else None,
           "noise_before_dbfs": round(noise_b, 1) if q.any() else None, "noise_after_dbfs": round(noise_a, 1) if q.any() else None,
           "speech_before_dbfs": round(speech_b, 1) if spk.any() else None,
           "noise_drop_db": round(noise_b - noise_a, 1) if q.any() else None,
           "speech_change_db": round(speech_a - speech_b, 1) if spk.any() else None, "peak_before_dbfs": round(20 * np.log10(np.abs(v).max() / FULL), 1),
           "peak_after_dbfs": round(20 * np.log10(np.abs(y).max() / FULL), 1)}
    rep.update(info)
    return np.clip(np.round(y), -32768, 32767).astype(np.int16), rep


def read_wav(path):
    with wave.open(path, "rb") as w:
        assert w.getsampwidth() == 2, "只支持 16 bit"
        sr, n = w.getframerate(), w.getnframes()
        a = np.frombuffer(w.readframes(n), dtype="<i2").reshape(-1, w.getnchannels())
    return sr, a


def write_wav(path, sr, y, stereo=True):
    with wave.open(path, "wb") as w:
        w.setnchannels(2 if stereo else 1)
        w.setsampwidth(2)
        w.setframerate(sr)
        if stereo:
            y = np.repeat(np.asarray(y, dtype="<i2")[:, None], 2, axis=1)
        w.writeframes(np.ascontiguousarray(y).tobytes())


def selftest():
    sr = 48000
    rng = np.random.default_rng(7)
    # 1) E1 查表
    for v, ref in ((1.0, 0.219383934395520), (0.5, 0.559773594776160), (5.0, 0.001148295594275), (0.01, 4.037929576525)):
        got = float(exp1(np.array([v]))[0])
        assert abs(got - ref) < 1e-3 * ref, ("E1", v, got, ref)
    print("  E1 查表 OK")
    # 2) STFT 往返
    x = rng.normal(0, 1000, sr * 3)
    y = istft(stft(x), len(x))
    assert np.max(np.abs(y[200:-200] - x[200:-200])) < 1e-6, "STFT 往返"
    print("  STFT 往返 OK (最大误差 %.2e)" % np.max(np.abs(y[200:-200] - x[200:-200])))
    # 3) 去尖脉冲: (a) 纯白噪声里数误修; (b) 插 200 个单样本尖峰 + 一段“爆破音” (连续 60 个样本的跳变, 不能被动)
    base = rng.normal(0, 150, sr * 4)
    _, false_fixed = declick(base)
    x = base.copy()
    idx = rng.choice(np.arange(1000, len(x) - 1000), 200, replace=False)
    x[idx] -= 1200.0
    s0 = sr * 2
    x[s0 : s0 + 60] += np.linspace(1500, 0, 60)
    y, fixed = declick(x)
    hit = np.mean(np.abs(y[idx] - base[idx]) < 400)             # 修回值应≈原来的白噪声样本
    blast = np.max(np.abs(y[s0 + 3 : s0 + 57] - x[s0 + 3 : s0 + 57]))
    print("  去尖脉冲: 200 个尖峰修回 %.0f%%, 爆破音段改动最大 %.2g 码, 共修 %d 个样本; 纯白噪声 4 s 里误修 %d 个 = %.1f 个/秒" % (
        hit * 100, blast, fixed, false_fixed, false_fixed / 4.0))
    assert hit > 0.9, ("尖脉冲没修干净", hit)
    assert blast < 1.0, ("爆破音被动了", blast)
    assert false_fixed / 4.0 <= 8.0, ("白噪声里误修太多", false_fixed)
    print("  去尖脉冲 OK")
    # 4) 降噪: 宽带白噪声 + 两条稳态单音 (2055 Hz / 50 Hz, −52 dBFS), “元音” (谐波串, 有声段 RMS −18 dBFS), 两档信噪比
    for noise_db, snr in ((-44.0, 26), (-33.0, 15)):
        t = np.arange(sr * 6) / sr
        clean = np.zeros_like(t)
        form = [(120, 1.0), (240, 0.7), (360, 0.45), (480, 0.3), (600, 0.5), (720, 0.3), (840, 0.25), (960, 0.2), (1080, 0.18), (1200, 0.14),
                (1440, 0.1), (1680, 0.08), (1920, 0.06), (2400, 0.05), (3000, 0.04)]
        for hz, a in form:
            clean += a * np.sin(2 * np.pi * hz * t + hz)
        env = np.zeros_like(t)
        for a, b in ((0.8, 1.8), (2.4, 3.6), (4.2, 5.2)):
            ia, ib = int(a * sr), int(b * sr)
            env[ia:ib] = np.hanning(ib - ia)
        clean *= env
        act = env > 0.5
        clean *= FULL * 10 ** (-18 / 20) / np.sqrt(np.mean(clean[act] ** 2))        # 有声段 RMS = −18 dBFS
        noise = rng.normal(0, 1, t.size)
        noise = 10 ** (noise_db / 20) * FULL * noise / np.sqrt(np.mean(noise ** 2))
        noise += np.sin(2 * np.pi * 2055.0 * t) * FULL * 10 ** (-52 / 20) * np.sqrt(2)
        noise += np.sin(2 * np.pi * 50.0 * t) * FULL * 10 ** (-52 / 20) * np.sqrt(2)
        x = clean + noise
        y, _, info = enhance_mono(x, sr)
        qm = np.zeros_like(env, dtype=bool)                                           # 停顿段 (避开有声段和它两侧的过渡)
        for a, b in ((0.0, 0.7), (2.25, 2.4), (4.05, 4.2), (5.6, 6.0)):
            qm[int(a * sr) : int(b * sr)] = True
        sm = env > 0.9
        n_b = 10 * np.log10(np.mean(x[qm] ** 2) + 1e-30)
        n_a = 10 * np.log10(np.mean(y[qm] ** 2) + 1e-30) - info["gain_db"]          # 换算回归一化之前
        g = np.sqrt(np.sum(y[sm] ** 2) / np.sum(clean[sm] ** 2))
        seg = 10 * np.log10(np.sum((clean[sm] * g) ** 2) / max(np.sum((y[sm] - clean[sm] * g) ** 2), 1e-30))
        print("  降噪 (信噪比 %d dB): 停顿中段输入 %.1f → 输出 %.1f dBFS (压低 %.1f dB); 语音段相对干净信号段信噪比 %.1f dB; 单音检出 %s; 增益 %+.1f dB" % (
            snr, n_b - 20 * np.log10(FULL), n_a - 20 * np.log10(FULL), n_b - n_a, seg, info["tones"], info["gain_db"]))
        assert n_b - n_a >= 25.0, ("停顿压得不够 (判据 ≥ 25 dB)", n_b - n_a)
        assert seg >= (14.0 if snr >= 26 else 8.0), ("语音段失真过大 (判据: 26 dB 档 ≥ 14 dB, 15 dB 档 ≥ 8 dB)", seg)
        if snr >= 26:
            assert any(abs(tn - 2055.0) < 50 for tn in info["tones"]), ("2055 Hz 单音没检出来", info["tones"])
    # 5) 限幅器: −26 dBFS 的正弦里插一个 5 ms 冲击 (峰值比门限高 14 dB) —— 输出峰值不超过门限; 冲击前增益是斜着降下来的 (不是台阶),
    #    冲击后 0.5 s 内回到 1。信号按满幅给 (u 版自检按 ±1 给, 限幅器按满幅 32768 算门限, 结果什么都没压 —— 测试错)。
    t = np.arange(sr * 2) / sr
    s = FULL * 0.05 * np.sin(2 * np.pi * 300.0 * t)
    b = int(1.0 * sr)
    s[b:b + 240] += FULL * 0.5 * np.sin(2 * np.pi * 3000.0 * t[:240])
    lim, ldt = limit(s, sr, thr_db=-20.0)
    pk_max = 20 * np.log10(np.abs(lim).max() / FULL)
    at = np.abs(lim[int(0.5 * sr):int(0.9 * sr)]).max() / np.abs(s[int(0.5 * sr):int(0.9 * sr)]).max()
    e0, e1 = b + int(0.5 * sr), b + int(0.6 * sr)                          # 只看冲击后 0.5–0.6 s 这一段 (取到末尾的话量到的是已恢复的地方)
    after = np.abs(lim[e0:e1]).max() / np.abs(s[e0:e1]).max()
    # 每 1 ms 一格的增益 (输出 / 输入 的峰值比), 看 0.97–1.03 s
    prof = np.array([np.abs(lim[i:i + 48]).max() / max(np.abs(s[i:i + 48]).max(), 1e-12) for i in range(int(0.97 * sr), int(1.03 * sr), 48)])
    rmin = float((prof[1:] / np.maximum(prof[:-1], 1e-12))[prof[:-1] > 0.3].min())      # 增益还在 0.3 以上时相邻两格的比值
    print("  限幅器: 冲击前增益 %.4f, 最大压低 %.1f dB, 输出峰值 %.1f dBFS (门限 −20), 冲击后 0.5 s 增益 %.4f, 相邻格最小比值 %.2f" % (at, ldt, pk_max, after, rmin))
    print("  增益曲线 (每 1 ms): " + " ".join("%.3f" % v for v in prof[::3]))
    assert pk_max <= -19.9, ("限幅器没压住", pk_max)
    assert ldt >= 14.0, ("限幅器没压到", ldt)
    assert at > 0.999 and after > 0.995, ("限幅器动了不该动的地方", at, after)
    assert 0.38 <= rmin <= 0.95, ("增益曲线不是斜坡 (台阶或没动)", rmin)
    assert limit(FULL * 0.5 * np.sin(2 * np.pi * 300.0 * t), sr)[1] == 0.0, "没超门限时不该动"
    print("  限幅器 OK")
    print("  判据校准通过")
    return 0


def main():
    a = sys.argv[1:]
    if "--selftest" in a:
        return selftest()
    sr, x = read_wav(a[0])
    y, rep = enhance_stereo(sr, x)
    write_wav(a[1], sr, y, stereo=True)
    txt = json.dumps(rep, ensure_ascii=False)
    if "--report" in a:
        with open(a[a.index("--report") + 1], "w", encoding="utf-8", newline="\n") as fp:
            fp.write(txt)
    print(txt)
    return 0


if __name__ == "__main__":
    sys.exit(main())
