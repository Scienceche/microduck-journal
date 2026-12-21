#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""诊断 (2026-12-21; 只读): 里程计逐帧打印一段 —— 两脚离地高度、触地、共同支撑、位移增量 (世界系 / 机体系)、yaw。
为什么: odom_diag.py 显示直线行走 (指令 vx 0.1–0.2 m/s) 时里程计前进速度 ≈ 0, 要逐帧看支撑脚判定和增量到底什么样。
用法: python decel_fall\odom_trace.py <odom 输出目录> --t0 "MM-DD HH:MM:SS" --dur 1.5 [--every 1]"""
import argparse
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bb_odom as od  # noqa: E402


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("dir")
    ap.add_argument("--t0", required=True)
    ap.add_argument("--dur", type=float, default=1.5)
    ap.add_argument("--every", type=int, default=1)
    a = ap.parse_args()
    z = np.load(Path(a.dir) / "odom.npz", allow_pickle=False)
    wall, t, step, flag, ncom, zrel, touch, eff, yaw, policy, h = (z[k] for k in ("wall", "t_reg", "step", "flag", "ncom", "zrel", "touch", "eff", "yaw_un", "policy", "h"))
    year = time.localtime(float(wall[0])).tm_year
    try:
        t0 = od.fkr.parse_t(a.t0, year)
    except SystemExit:
        t0 = None
    if t0 is None:      # 没给日期: 当成当天
        t0 = od.fkr.parse_t(time.strftime("%m-%d ", time.localtime(float(wall[0]))) + a.t0, year)
    k = np.where((wall >= t0) & (wall <= t0 + a.dur))[0][:: a.every]
    print("  时间      策略    左离地 右离地  触地LR 共  增量x  增量y  (mm)  前向   侧向  | 指令 vx   wz | IMU yaw°  标记")
    for j in k:
        hd = yaw[j]
        fx = step[j, 0] * np.cos(hd) + step[j, 1] * np.sin(hd)
        fy = -step[j, 0] * np.sin(hd) + step[j, 1] * np.cos(hd)
        print("  %s %-7s %6.1f %6.1f   %d%d    %d  %+6.1f %+6.1f        %+6.1f %+6.1f | %+5.2f %+5.2f | %+7.1f  %s" % (
            time.strftime("%H:%M:%S", time.localtime(wall[j])) + (".%02d" % int(round(wall[j] * 100) % 100)), policy[j],
            1000 * zrel[j, 0], 1000 * zrel[j, 1], touch[j, 0], touch[j, 1], ncom[j], 1000 * step[j, 0], 1000 * step[j, 1], 1000 * fx, 1000 * fy,
            eff[j, 0], eff[j, 2], np.degrees(hd), "|".join(n for n, b in od.FLAG_NAMES if flag[j] & b and n not in ("SUP2", "SUP1")) or ("双" if ncom[j] == 2 else ("单" if ncom[j] == 1 else ""))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
