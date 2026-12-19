#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""头的摆动有没有传到机身 (IMU): 陀螺 / 重力在头抖频率上的分量、与 head_yaw 运动的相关和先后、量化台阶 (2026-12-20; 只读, CPU)。
为什么: 放大图 (stand_head_plot.py --zoom) 里陀螺 z / 重力 y 像是跟着头的节奏在跳, 而且重力 y 看着像方波。要分清三件事 ——
  (a) 真的: 头这个质量左右甩, 反作用把机身带着微幅偏航, IMU 看到了 → 环路经“头 → 机身 → IMU → 策略 → 头”物理闭合;
  (b) 量化: 重力 / 陀螺是很粗的台阶, 在两个相邻台阶间来回翻 → 看着像方波, 幅度其实只有一个量化步;
  (c) 无关: 两者各抖各的, 只是频率都落在同一个频带里。
做法: 对每个静站段 (stand_head_twitch.standing_stretches, --min-sec 同前): 以 head_yaw 指令的主频 fp 为中心 ±0.6 Hz,
      积分各通道的方差份额 → 等效正弦幅度; 逐段算 head_yaw 的舵机速度 / 位置 / 指令 与 陀螺 z / 重力 y / 倾角 的互相关
      (滞后 −8…8 帧, 取 |r| 最大处; L>0 = 后者落后前者), 再跨段平均 r(L); 列出重力 x/y、陀螺 z 在段内取到的不同值个数与台阶。
用法: python decel_fall\stand_head_imu_loop.py <黑匣子目录> [--min-sec 15]
注意: 这里用的是不延后的舵机回报速度 (黑匣子 d.v 当拍值); 策略吃的是延后一拍的那份 (stand_obs_replay.build)。"""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import stand_head_twitch as sht  # noqa: E402
import stand_obs_replay as sor  # noqa: E402

DEG = 180.0 / np.pi
HY = 7                       # head_yaw: 策略序 = wire 序 (嘴在 9, 不影响 7)
LAGS = range(-8, 9)


def band(x, fp, half=0.6):
    """x 在 [fp−half, fp+half] 内的方差份额, 以及该频带分量的等效正弦峰值 sqrt(2 × 份额 × 总方差)。"""
    r = sht.spectrum(x)
    if r is None or not np.isfinite(fp):
        return 0.0, 0.0
    f, p = r
    m = (f >= fp - half) & (f <= fp + half)
    if not m.any():
        return 0.0, 0.0
    v = float(p[m].sum() * (f[1] - f[0]))
    # sht.spectrum 归一到“总方差 = 1”, 所以 v 是份额 (0–1); 等效正弦幅度要乘回该信号自己的方差
    # (12-20 第一版忘了乘, 打出“σ 0.009 的信号幅度 0.91”这种不可能的数)
    return v, float(np.sqrt(2.0 * v * float(np.var(x))))


def xcorr(x, y):
    """r(L) = corr(x[t], y[t+L]); L>0 = y 落后 x。"""
    out = {}
    for L in LAGS:
        if L >= 0:
            a, b = x[:len(x) - L], y[L:]
        else:
            a, b = x[-L:], y[:len(y) + L]
        out[L] = float(np.corrcoef(a, b)[0, 1]) if a.std() > 0 and b.std() > 0 else float("nan")
    return out


def steps(x):
    u = np.unique(np.round(np.asarray(x, dtype=np.float64), 7))
    d = np.diff(u)
    d = d[d > 0]
    if not len(d):
        return len(u), float("nan"), float("nan"), float("nan")
    return len(u), float(np.median(d)), float(d.min()), float(d.max())


def best(rx):
    k = max(LAGS, key=lambda L: abs(rx[L]) if np.isfinite(rx[L]) else -1.0)
    return k, rx[k]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    src = args[0]
    n_files, n_frames, fs = sht.load([src])
    sts = sht.standing_stretches(fs)
    index = {round(f["wall"], 4): i for i, f in enumerate(fs)}
    data = []
    for s in sts:
        i0 = index[round(s[0]["wall"], 4)]
        if i0 == 0:
            continue
        data.append((s, sor.build(s, fs[i0 - 1])))
    tot = sum(len(s) for s, _ in data) * 0.02
    print("文件 %d 个, 去重后 %d 帧; 静站段 ≥%g s 的 %d 段, 共 %.1f s" % (n_files, n_frames, sht.min_sec(), len(data), tot))
    print()
    print("① 各通道在头抖频率上的分量   (fp = head_yaw 指令的主频; 份额 = fp±0.6 Hz 内的方差 / 总方差; 幅度 = 等效正弦峰值)")
    print("  %-22s %8s %8s %9s %9s %9s" % ("通道", "总σ", "份额", "幅度", "", ""))
    units = {"陀螺 x": "rad/s", "陀螺 y": "rad/s", "陀螺 z": "rad/s", "重力 x": "g", "重力 y": "g", "倾角": "°"}
    pooled = {}                                   # 跨段平均的 r(L)
    for n, (s, B) in enumerate(data):
        import time
        vf = np.array([sor.vfac(f.get("V_min")) for f in s])
        cmd = B["act"][:, HY] / vf
        pos = B["pos"][:, HY]
        vel = np.array([f["d"]["v"] for f in s], dtype=np.float64)[:, HY]      # 当拍舵机速度
        acc = np.gradient(vel) / B["dt"]
        r0 = sht.spectrum(cmd)
        fp = sht.peak(*r0)[0] if r0 is not None else float("nan")
        g = {"陀螺 x": B["gyro"][:, 0], "陀螺 y": B["gyro"][:, 1], "陀螺 z": B["gyro"][:, 2],
             "重力 x": B["grav"][:, 0], "重力 y": B["grav"][:, 1],
             "倾角": np.array([f["tilt"] for f in s], dtype=np.float64)}
        print("  段 %d  %s  %.0f s  最低电压 %s  |  head_yaw 指令主频 %.2f Hz  指令 σ %.3f° (带内 %.0f%%)  位置 σ %.3f° (带内 %.0f%%)" % (
            n + 1, time.strftime("%m-%d %H:%M:%S", time.localtime(s[0]["wall"])), len(s) * 0.02,
            ("%.2f" % min(f.get("V_min") or 9 for f in s)), fp,
            cmd.std() * DEG, 100 * band(cmd, fp)[0], pos.std() * DEG, 100 * band(pos, fp)[0]))
        for k, x in g.items():
            v, a = band(x, fp)
            extra = ""
            if k.startswith("陀螺") and np.isfinite(fp) and fp > 0:
                extra = "→ 对应角度幅度 %.3f°" % (a / (2 * np.pi * fp) * DEG)
            print("      %-8s σ %9.5f  带内 %5.1f%%  幅度 %9.5f %-5s %s" % (k, x.std(), 100 * v, a, units[k], extra))
        pairs = [("头速度", vel), ("头位置", pos), ("头指令", cmd), ("头加速度", acc)]
        for pn, x in pairs:
            for gn in ("陀螺 z", "重力 y", "倾角"):
                key = (pn, gn)
                pooled.setdefault(key, []).append(xcorr(x, g[gn]))
        print("      量化台阶 (段内不同值个数 / 台阶中位 / 最小 / 最大):  " + "   ".join(
            "%s %d / %s / %s / %s" % ((k,) + steps(g[k])) for k in ("重力 x", "重力 y", "陀螺 z")))
    print()
    print("② 互相关 r(L) 跨段平均   (行 = 头的信号 × IMU 通道; 列 = 滞后 L 帧, 50 Hz; L>0 = IMU 通道落后头)")
    print("  %-16s" % "" + "".join("%+3d" % L for L in LAGS) + "   |  |r| 最大")
    for (pn, gn), lst in pooled.items():
        A = np.array([[r[L] for L in LAGS] for r in lst])
        with np.errstate(invalid="ignore"):
            m = np.nanmean(A, axis=0)
        rx = {L: float(m[i]) for i, L in enumerate(LAGS)}
        k, v = best(rx)
        print("  %-16s" % (pn + " × " + gn) + "".join("%+.2f" % rx[L] for L in LAGS) + "   |  L=%+d  r=%+.2f" % (k, v))
    return 0


if __name__ == "__main__":
    sys.exit(main())
