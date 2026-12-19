#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""静站时各关节的微抖: 实际位置 q 与策略指令 tg 各自的幅度 / 主频率 (2026-12-20 写; 只读, CPU)。

为什么: 用户问“运动模式下站着的时候头一直左右微抖, 是不是观测数据没滤波”。要分清两件事 ——
  (a) 策略给的指令 tg 本身在抖 (策略对带噪观测的高增益反应)  →  才轮得到“观测 / 滤波”这条线;
  (b) 指令 tg 是稳的, 实际位置 q 在抖                   →  舵机 / 机械侧, 与观测滤波无关。
做法: 扫若干黑匣子目录 (ev_*.json.gz, 50 Hz), 按 wall 去重, 取 “策略 = stand、摇杆 = 0、倾角 < 10°、未摔” 的连续段 (≥ 2 s),
  逐关节量: q / tg 的标准差、峰峰值 (p2–p98)、主频率及其方差占比、q 与 tg 的相关和滞后; 再把各段功率谱平均。
用法: python decel_fall\stand_head_twitch.py <目录或 *.json.gz>...   结果只打印。
关节序 = 黑匣子 wire 序 (handover_qd_stats.NAMES + 右踝): q14/tg14 缺第 15 维时用 q15/tg15。
"""
import glob
import gzip
import json
import math
import sys
from pathlib import Path

import numpy as np

NAMES = ["L_hip_yaw", "L_hip_roll", "L_hip_pitch", "L_knee", "L_ankle", "neck_pitch", "head_pitch", "head_yaw", "head_roll",
         "jaw", "R_hip_yaw", "R_hip_roll", "R_hip_pitch", "R_knee", "R_ankle"]
HEAD = [5, 6, 7, 8, 9]
LEG = [0, 1, 2, 3, 4, 10, 11, 12, 13, 14]
FS = 50.0
TICK = 0.0015          # HD1910 编码器一格 ≈ 0.088°


def cmd_mag(f):
    d = f.get("d")
    c = d.get("cmd") if isinstance(d, dict) else None
    return math.sqrt(sum(x * x for x in c)) if c else 0.0


def load(paths):
    files = []
    for p in paths:
        if Path(p).is_dir():
            files += sorted(glob.glob(str(Path(p) / "**" / "*.json.gz"), recursive=True))
        else:
            files += sorted(glob.glob(p))
    seen, n_files, n_frames = {}, 0, 0
    for fn in files:
        try:
            j = json.loads(gzip.open(fn, "rb").read().decode("utf-8"))
        except Exception:
            continue
        fr = j.get("frames") if isinstance(j, dict) else None
        if not fr:
            continue
        n_files += 1
        for f in fr:
            w = f.get("wall")
            if w is None or f.get("q15") is None or f.get("tg15") is None:
                continue
            n_frames += 1
            seen.setdefault(round(w, 4), f)            # 事件之间有重叠, 同一拍只留一份
    n_files = len(files)
    fs = [seen[k] for k in sorted(seen)]
    return n_files, n_frames, fs


def min_sec():
    """--min-sec N: 只取不短于 N 秒的静站段 (默认 2)。短段里混着起身 / 挣扎 / 卸力瘫倒的瞬间 (策略标签仍是 stand、倾角也小),
    会把统计整个带偏 —— 12-20 就这么错过一次; 要“真静站”用 --min-sec 15。"""
    return float(sys.argv[sys.argv.index("--min-sec") + 1]) if "--min-sec" in sys.argv else 2.0


def standing_stretches(fs, min_len=None, max_gap=0.12):
    min_len = min_sec() if min_len is None else min_len
    out, cur = [], []
    for f in fs:
        ok = (str(f.get("policy")) == "stand" and f.get("fallen") in (False, None)
              and (f.get("tilt") is not None and abs(f["tilt"]) < 10.0) and cmd_mag(f) < 0.01)
        if ok:
            if cur and f["wall"] - cur[-1]["wall"] > max_gap:
                out.append(cur)
                cur = []
            cur.append(f)
        elif cur:
            out.append(cur)
            cur = []
    if cur:
        out.append(cur)
    return [s for s in out if s[-1]["wall"] - s[0]["wall"] >= min_len]


def spectrum(x):
    """去均值 + Hann 的单边功率谱密度; 积分 = 1 (各频率的方差占比 / Hz)。"""
    x = np.asarray(x, dtype=np.float64)
    if len(x) < 50 or np.std(x) <= 0:
        return None
    x = x - x.mean()
    w = np.hanning(len(x))
    X = np.fft.rfft(x * w)
    p = (np.abs(X) ** 2) / (w ** 2).sum()            # 各频点的方差
    df = FS / len(x)
    return np.fft.rfftfreq(len(x), 1.0 / FS), p / p.sum() / df


def peak(freqs, p, lo=0.5, hi=24.0):
    m = (freqs >= lo) & (freqs <= hi)
    if not m.any():
        return float("nan"), float("nan")
    i = int(np.argmax(p[m]))
    fp = float(freqs[m][i])
    band = (freqs >= fp - 0.6) & (freqs <= fp + 0.6)
    return fp, float(p[band].sum() * (freqs[1] - freqs[0]))


def lag_best(q, tg, max_lag=8):
    """tg 与 q 的互相关在哪个滞后 (帧) 最大: 正数 = q 落后于 tg。"""
    a = np.asarray(tg) - np.mean(tg)
    b = np.asarray(q) - np.mean(q)
    if np.std(a) == 0 or np.std(b) == 0:
        return 0, float("nan")
    best, bl = -2.0, 0
    for L in range(-max_lag, max_lag + 1):
        if L >= 0:
            x, y = a[:len(a) - L], b[L:]
        else:
            x, y = a[-L:], b[:len(b) + L]
        if len(x) < 20 or np.std(x) == 0 or np.std(y) == 0:
            continue              # 常数切片: corrcoef 会出 nan 并报 RuntimeWarning (-W error 下抛异常, 12-20 踩到)
        c = float(np.corrcoef(x, y)[0, 1])
        if c > best:
            best, bl = c, L
    return bl, best


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    n_files, n_frames, fs = load(sys.argv[1:])
    sts = standing_stretches(fs)
    tot = sum(s[-1]["wall"] - s[0]["wall"] for s in sts)
    print("文件 %d 个, 去重后 %d 帧; 静站段 (stand / 无推杆 / 倾角<10°) ≥2 s 的有 %d 段, 共 %.1f s" % (n_files, n_frames, len(sts), tot))
    if not sts:
        return 0
    import time
    for k, s in enumerate(sts):
        v = [f.get("V_min") for f in s if f.get("V_min") is not None]
        print("  段 %d  %s  %5.1f s  倾角均值 %4.1f°  最低电压 %s" % (
            k + 1, time.strftime("%m-%d %H:%M:%S", time.localtime(s[0]["wall"])), s[-1]["wall"] - s[0]["wall"],
            float(np.mean([f["tilt"] for f in s])), ("%.2f" % min(v)) if v else "—"))

    Q = {s_i: [] for s_i in range(15)}
    T = {s_i: [] for s_i in range(15)}
    rows = []
    for s in sts:
        q = np.array([f["q15"] for f in s], dtype=np.float64)
        tg = np.array([f["tg15"] for f in s], dtype=np.float64)
        q = q[:, :15]
        tg = tg[:, :15]
        for j in range(15):
            x, y = q[:, j], tg[:, j]
            if np.std(x) == 0 and np.std(y) == 0:
                continue
            r1, r2 = spectrum(x), spectrum(y)          # 该关节在这段里完全不动时是 None
            if r1 is None and r2 is None:
                continue
            fq, pq = r1 if r1 is not None else (None, None)
            ft, pt = r2 if r2 is not None else (None, None)
            fqp, sqp = peak(fq, pq) if pq is not None else (float("nan"), float("nan"))
            ftp, stp = peak(ft, pt) if pt is not None else (float("nan"), float("nan"))
            L, c = lag_best(x, y)
            rows.append((j, np.std(x), np.percentile(x, 98) - np.percentile(x, 2),
                         float("nan") if ft is None else np.std(y),
                         float("nan") if ft is None else np.percentile(y, 98) - np.percentile(y, 2),
                         fqp, sqp, ftp, stp, L, c))
            if pq is not None:
                Q[j].append(pq)
            if pt is not None:
                T[j].append(pt)
    R = np.array(rows, dtype=np.float64)
    with np.errstate(invalid="ignore"):
        M = np.nanmean(R, axis=0)                    # 某些关节在某些段里完全不动 (谱为 nan), 按“动过的段”平均
        MED = np.nanmedian(R, axis=0)
    print()
    print("逐关节 (所有静站段; 幅度单位: rad / 度 / 编码器格; 主频率 = 0.5–24 Hz 内功率最大的点, 占比 = 该点 ±0.6 Hz 内的方差份额; 滞后正数 = 位置落后于指令)")
    print("  %-13s %7s %7s %6s | %7s %7s %6s | %-17s | %-17s | 滞后  相关" % ("关节", "q σ", "q 峰峰", "q格", "tg σ", "tg 峰峰", "tg格", "q 主频/占比", "tg 主频/占比"))
    order = HEAD + LEG
    for j in order:
        r = R[R[:, 0] == j]
        if not len(r) or not np.isfinite(r[:, 1:5]).any():
            continue                                   # 这个关节在所有段里都没动 (谱全是 nan)
        with np.errstate(invalid="ignore"):
            import warnings
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", RuntimeWarning)
                m = np.nanmean(r, axis=0)
                r = np.where(np.isfinite(r), r, np.nan)
        print("  %-13s %7.4f %7.2f° %6.1f | %7.4f %7.2f° %6.1f | %5.1f Hz / %3.0f%% | %5.1f Hz / %3.0f%% | %+3.0f 帧 %+.2f%s" % (
            NAMES[j], m[1], math.degrees(m[2]), m[2] / TICK, m[3], math.degrees(m[4]), m[4] / TICK,
            m[5], 100 * m[6], m[7], 100 * m[8], m[9], m[10], "  ← 头" if j in HEAD else ""))
    # 快抖: 去掉 0.5 s 滑动平均后的标准差 (肉眼看到的“微抖”是这部分; 慢漂移 / 换姿势不算)
    print()
    print("快抖幅度 (去掉 0.5 s 滑动平均后; 各段中位数): σ 与 峰峰 (p2–p98)")
    print("  %-13s %9s %9s %7s | %9s %9s %7s | 快抖/总方差  q   tg" % ("关节", "q σ", "q 峰峰", "q 格", "tg σ", "tg 峰峰", "tg 格"))
    fast = []
    for s in sts:
        q = np.array([f["q15"] for f in s], dtype=np.float64)[:, :15]
        tg = np.array([f["tg15"] for f in s], dtype=np.float64)[:, :15]
        k = 25                                            # 0.5 s
        def hp(a):
            out = np.empty_like(a)
            for j in range(a.shape[1]):
                ker = np.ones(k) / k
                pad = np.pad(a[:, j], (k // 2, k - 1 - k // 2), mode="edge")
                out[:, j] = a[:, j] - np.convolve(pad, ker, mode="valid")
            return out
        qf, tf = hp(q), hp(tg)
        fast.append(np.concatenate([qf.std(axis=0), np.percentile(qf, 98, axis=0) - np.percentile(qf, 2, axis=0),
                                    tf.std(axis=0), np.percentile(tf, 98, axis=0) - np.percentile(tf, 2, axis=0)]))
    F = np.median(np.array(fast), axis=0)
    for j in order:
        print("  %-13s %9.4f %8.2f° %7.1f | %9.4f %8.2f° %7.1f | %5.0f%%  %5.0f%%%s" % (
            NAMES[j], F[j], math.degrees(F[15 + j]), F[15 + j] / TICK, F[30 + j], math.degrees(F[45 + j]), F[45 + j] / TICK,
            100 * F[j] ** 2 / max(MED[1], 1e-12) ** 2, 100 * F[30 + j] ** 2 / max(MED[3], 1e-12) ** 2,
            "  ← 头" if j in HEAD else ""))

    # 合并功率谱: 每段先按固定频带边界积分出占比 (各段的频率间隔不同, 不能先插值再求和), 再跨段平均
    print()
    print("合并功率谱 —— 每个频带占该关节总方差的百分比 (各段分别积分后平均; 0–0.5 Hz 基本是慢漂移 / 姿势游走)")
    bands = [(0.0, 0.5), (0.5, 1.5), (1.5, 3), (3, 5), (5, 7), (7, 10), (10, 15), (15, 25)]
    edges = np.array([b[0] for b in bands] + [bands[-1][1]])

    def band_fracs(f, p):
        c = np.concatenate([[0.0], np.cumsum((p[1:] + p[:-1]) / 2 * np.diff(f))])
        c = c / c[-1]
        at = np.interp(edges, f, c)
        return np.diff(at)

    BF = {"q": {j: [] for j in range(15)}, "tg": {j: [] for j in range(15)}}
    for s in sts:
        q = np.array([f["q15"] for f in s], dtype=np.float64)[:, :15]
        tg = np.array([f["tg15"] for f in s], dtype=np.float64)[:, :15]
        for j in range(15):
            r1, r2 = spectrum(q[:, j]), spectrum(tg[:, j])
            if r1 is not None:
                BF["q"][j].append(band_fracs(*r1))
            if r2 is not None:
                BF["tg"][j].append(band_fracs(*r2))
    print("  %-13s %-8s" % ("关节", "信号") + "".join("%7s" % ("%g–%g" % b) for b in bands))
    for j in order:
        for name in ("q", "tg"):
            if not BF[name][j]:
                continue
            print("  %-13s %-8s" % (NAMES[j], name) + "".join("%6.0f%%" % (100 * c) for c in np.mean(BF[name][j], axis=0)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
