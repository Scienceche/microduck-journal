#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""探针 (2026-12-22): 看 mocap_compare --dump 出来的 npz 的末尾几个时间格, 查比对图末尾速度曲线翘起来的原因。
用法: E:\duck_work\aruco_venv\Scripts\python.exe decel_fall\mocap_dump_tail.py <dump.npz> [秒数, 默认 1.0]"""
import sys
from pathlib import Path

import numpy as np


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    d = np.load(sys.argv[1])
    span = float(sys.argv[2]) if len(sys.argv) > 2 else 1.0
    t = d["t"]
    sel = t >= t[-1] - span
    print("时间格 %d 个, %.3f–%.3f s; 末尾 %.1f s 的步长: 中位 %.4f, 最小 %.4f, 最大 %.4f" % (len(t), t[0], t[-1], span, np.median(np.diff(t[sel])), np.diff(t).min(), np.diff(t).max()))
    print("   t      里程计 x      y      v_odom    动捕 x      y      v_mocap")
    for i in np.where(sel)[0]:
        print("%7.3f   %8.4f  %8.4f   %6.3f    %8.4f  %8.4f   %6.3f" % (t[i], d["odom_xy"][i, 0], d["odom_xy"][i, 1], d["v_odom"][i], d["mocap_xy"][i, 0], d["mocap_xy"][i, 1], d["v_mocap"][i]))
    return 0


if __name__ == "__main__":
    main()
