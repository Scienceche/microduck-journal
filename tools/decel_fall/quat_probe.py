#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""探针 (2026-12-21; 只读): 黑匣子 quat 的量化 —— 12-15 的 yaw 一帧 +3.1° 一帧 −3.1° 地跳, 看原始四元数分量是不是存得太粗。
【12-22 更正】上面这个前提是错的: 当时 npz 里 yaw 存的是弧度 (CSV 才是度), “±3.1” 是 ±π 处的卷绕, 不是 3.1° 的量化台阶
      (角度单位事故, 见 patch_units_1221.py; npz 从 12-21 23:59 起改存度, 本脚本现在按度读)。
      本探针对 blackbox_1215 的输出: 四元数分量 1.6–2.3 万个不同值, yaw 相邻间隔中位 0.009°, 帧间 yaw 变化中位 0.277°、
      符号翻转率 0.35 (白噪声交替才接近 1) —— 没有粗量化。
为什么: 腿部里程计把“脚的世界位置 = 躯干朝向 × 关节角”逐帧相减; yaw 一帧跳 6°, 离躯干轴 60 mm 的脚就凭空挪 6.5 mm,
      每帧增量 ±3–6 mm 地交替 (odom_feet.py 里看到的), 全是姿态噪声不是位移。
用法: python decel_fall\quat_probe.py <fk 目录> [--t0 "MM-DD HH:MM:SS" --n 16]"""
import argparse
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bb_fk_replay as fkr  # noqa: E402


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("dir")
    ap.add_argument("--t0", default=None)
    ap.add_argument("--n", type=int, default=16)
    a = ap.parse_args()
    z = np.load(Path(a.dir) / "fk_frames.npz", allow_pickle=False)
    q = z["quat"].astype(np.float64)
    yaw = z["yaw"].astype(np.float64)
    wall = z["wall"].astype(np.float64)
    for c, nm in enumerate("wxyz"):
        u = np.unique(q[:, c])
        print("quat[%s]: %d 个不同值, 最小间隔 %.4f, 范围 %+.3f … %+.3f" % (nm, len(u), float(np.diff(u).min()) if len(u) > 1 else 0.0, u[0], u[-1]))
    u = np.unique(np.round(yaw[np.isfinite(yaw)], 4))
    d = np.diff(u)
    print("yaw: %d 个不同值, |yaw|<20° 内相邻间隔的中位 %.3f°, 最大 %.3f°; 最常见的 6 个值: %s" % (
        len(u), float(np.median(d[(np.abs(u[:-1]) < 20)])) if (np.abs(u[:-1]) < 20).any() else 0.0, float(d.max()), np.round(u[np.argsort(np.histogram(yaw[np.isfinite(yaw)], bins=u).counts if False else np.ones(1))][:0], 2)))
    dy = np.diff(yaw[np.isfinite(yaw)])
    print("帧间 yaw 变化: |Δ| > 2° 的占 %.1f%%, 中位 |Δ| %.3f°, 一阶差分的符号翻转率 %.2f (白噪声交替 → 接近 1)" % (
        100 * (np.abs(dy) > 2).mean(), float(np.median(np.abs(dy))), float((np.sign(dy[1:]) != np.sign(dy[:-1])).mean())))
    dp = np.diff(z["pitch"][np.isfinite(z["pitch"])].astype(np.float64))
    print("帧间 pitch 变化: |Δ| > 1° 的占 %.1f%%, 中位 |Δ| %.3f°" % (100 * (np.abs(dp) > 1).mean(), float(np.median(np.abs(dp)))))
    up = np.unique(np.round(z["roll"][np.isfinite(z["roll"])].astype(np.float64), 3))
    print("roll 不同值 %d 个" % len(up))
    if a.t0:
        k = np.where(wall >= fkr.parse_t(a.t0, time.localtime(float(wall[0])).tm_year))[0][: a.n]
        print("  时间      wall 偏移(ms)  qw     qx     qy     qz   | roll   pitch   yaw")
        for j in k:
            print("  %s  %+7.1f      %+.4f %+.4f %+.4f %+.4f | %+6.2f %+6.2f %+6.2f" % (
                time.strftime("%H:%M:%S", time.localtime(wall[j])) + (".%03d" % int(round(wall[j] * 1000) % 1000)), 1000 * (wall[j] - wall[k[0]] - 0.04 * list(k).index(j)),
                q[j, 0], q[j, 1], q[j, 2], q[j, 3], z["roll"][j], z["pitch"][j], yaw[j]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
