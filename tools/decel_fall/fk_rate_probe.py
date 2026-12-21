#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""探针 (2026-12-21; 只读): fk_frames.npz 里的帧间隔分布 —— 事件文件重叠区有没有“同一拍两份时间戳略有出入”的重复帧。
为什么: 12-19 自动窗口 251 帧只跨 1.2 s (50 Hz 应是 5 s)。sht.load 只按 wall 四舍五入到 0.1 ms 去重, 两份重叠缓冲里
      同一拍的 wall 若差几毫秒就都会留下 —— 里程计按帧积分会把位移算两遍, 动图也会快放。
用法: python decel_fall\fk_rate_probe.py <fk_输出目录> [...]"""
import sys
from pathlib import Path

import numpy as np


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    for d in sys.argv[1:]:
        z = np.load(Path(d) / "fk_frames.npz", allow_pickle=False)
        w = z["wall"].astype(np.float64)
        q = z["q15"]
        dt = np.diff(w)
        print(Path(d).name, "帧 %d, 时间戳严格递增 %s, 最小间隔 %.4f s" % (len(w), bool((dt > 0).all()), dt.min()))
        for lo, hi in ((0, 0.005), (0.005, 0.015), (0.015, 0.03), (0.03, 0.06), (0.06, 0.5), (0.5, 1e9)):
            m = (dt >= lo) & (dt < hi)
            print("   间隔 [%6.3f, %6.3f) s: %6d 帧 (%4.1f%%)" % (lo, hi, m.sum(), 100 * m.mean()))
        near = dt < 0.015
        if near.any():
            i = np.where(near)[0]
            same = np.abs(q[i + 1] - q[i]).max(axis=1)
            print("   间隔 <15 ms 的相邻帧: 关节角最大差 中位 %.4f rad, p90 %.4f rad (≈0 = 同一拍重复)" % (np.median(same), np.percentile(same, 90)))
            j = i[0]
            print("   例: wall %.4f → %.4f (Δ %.4f s), 策略 %s → %s" % (w[j], w[j + 1], dt[j], z["policy"][j], z["policy"][j + 1]))
            # 全程平均帧率 (只看 <60 ms 的间隔)
            fast = dt[dt < 0.06]
            print("   连续段内的等效帧率: 中位 1/dt = %.1f Hz" % (1 / np.median(fast)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
