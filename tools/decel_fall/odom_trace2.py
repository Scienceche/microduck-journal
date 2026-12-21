#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""诊断 (2026-12-21; 只读): 支撑腿的关节角和踝位置逐帧看 —— 躯干相对支撑脚到底有没有前移。
为什么: odom_trace.py 显示单脚支撑期里程计前进增量只有 ±1–2 mm/帧 (指令 0.17 m/s 应有 3.4 mm/帧)。
      如果支撑腿的髋 / 膝 / 踝在支撑期几乎不变, 说明躯干相对支撑脚确实没动 (脚在跟着身子滑, 或者根本没在走);
      如果关节角在大幅伸展而踝相对位置不变, 那才是里程计算错了。
用法: python decel_fall\odom_trace2.py <fk_输出目录> --t0 "MM-DD HH:MM:SS" --dur 1.2"""
import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("dir")
    ap.add_argument("--t0", required=True)
    ap.add_argument("--dur", type=float, default=1.2)
    a = ap.parse_args()
    z = np.load(Path(a.dir) / "fk_frames.npz", allow_pickle=False)
    meta = json.loads(str(z["meta"]))
    names = meta["body_names"]
    it, il, ir = names.index("trunk_base"), names.index("ankle_left"), names.index("ankle_right")
    wall = z["wall"].astype(np.float64)
    year = time.localtime(float(wall[0])).tm_year
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import bb_fk_replay as fkr  # noqa: E402
    t0 = fkr.parse_t(a.t0, year)          # 支持小数秒
    k = np.where((wall >= t0) & (wall <= t0 + a.dur))[0]
    pos = z["pos_bodies"].astype(np.float64)
    q = np.degrees(z["q15"])
    print("  时间     策略   | 左腿 髋俯仰  膝   踝 | 右腿 髋俯仰  膝   踝 | 左踝相对躯干 x  y | 右踝相对躯干 x  y (mm, 世界水平轴) | yaw")
    for j in k:
        al = pos[j, il] - pos[j, it]
        ar = pos[j, ir] - pos[j, it]
        print("  %s %-6s | %+7.1f %+6.1f %+6.1f | %+7.1f %+6.1f %+6.1f | %+7.1f %+6.1f | %+7.1f %+6.1f | %+6.1f" % (
            time.strftime("%H:%M:%S", time.localtime(wall[j])) + (".%02d" % int(round(wall[j] * 100) % 100)), z["policy"][j],
            q[j, 2], q[j, 3], q[j, 4], q[j, 12], q[j, 13], q[j, 14], 1000 * al[0], 1000 * al[1], 1000 * ar[0], 1000 * ar[1], z["yaw"][j]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
