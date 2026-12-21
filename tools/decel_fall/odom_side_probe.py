#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""探针 (2026-12-21; 只读): 左右脚到底在哪一侧 —— 把踝位置转回躯干系看 y 的符号, 并看髋侧摆 (hip roll) 关节角。
为什么: odom_trace2.py 打出来的“左踝相对躯干 y”是负的 (世界轴), 右踝是正的 —— 左脚跑到了右边。要么是髋侧摆真的摆过去了,
      要么是 wire 线序的左右和模型左右是反的。这决定里程计里“哪只是左脚”, 必须弄清。
用法: python decel_fall\odom_side_probe.py <fk_输出目录> --t0 "MM-DD HH:MM:SS" [--n 5]"""
import argparse
import json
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
    ap.add_argument("--t0", required=True)
    ap.add_argument("--n", type=int, default=5)
    a = ap.parse_args()
    z = np.load(Path(a.dir) / "fk_frames.npz", allow_pickle=False)
    meta = json.loads(str(z["meta"]))
    names = meta["body_names"]
    it, il, ir = names.index("trunk_base"), names.index("ankle_left"), names.index("ankle_right")
    wall = z["wall"].astype(np.float64)
    t0 = fkr.parse_t(a.t0, time.localtime(float(wall[0])).tm_year)
    k = np.where(wall >= t0)[0][: a.n]
    print("wire 线序: 0–4 = 左腿 (髋偏航, 髋侧摆, 髋俯仰, 膝, 踝), 10–14 = 右腿; 模型: +y = 左 (left_foot site 在 y=+50 mm)")
    for j in k:
        R = np.asarray(z["R"][j], dtype=np.float64)
        pos = z["pos_bodies"][j].astype(np.float64)
        bl = R.T @ (pos[il] - pos[it])
        br = R.T @ (pos[ir] - pos[it])
        q = np.degrees(z["q15"][j])
        print("  %s 策略 %-6s | 躯干系 左踝 x %+6.1f y %+6.1f z %+6.1f | 右踝 x %+6.1f y %+6.1f z %+6.1f | 关节角 髋偏航 L %+6.1f R %+6.1f  髋侧摆 L %+6.1f R %+6.1f | roll %+.1f pitch %+.1f yaw %+.1f" % (
            time.strftime("%H:%M:%S", time.localtime(wall[j])), z["policy"][j], 1000 * bl[0], 1000 * bl[1], 1000 * bl[2], 1000 * br[0], 1000 * br[1], 1000 * br[2],
            q[0], q[10], q[1], q[11], z["roll"][j], z["pitch"][j], z["yaw"][j]))
    # 全程统计: 站着 (h > 0.10) 的帧里, 左踝在躯干系 y<0 的占比
    ok = np.isfinite(z["h"]) & (z["h"] > 0.10)
    idx = np.where(ok)[0][:: max(1, int(ok.sum()) // 4000)]
    neg = 0
    for j in idx:
        R = np.asarray(z["R"][j], dtype=np.float64)
        pos = z["pos_bodies"][j].astype(np.float64)
        if (R.T @ (pos[il] - pos[it]))[1] < 0:
            neg += 1
    print("全程 (h>10 cm 的 %d 帧抽样): 左踝在躯干系 y<0 (跑到右边) 的占 %.1f%%" % (len(idx), 100.0 * neg / max(1, len(idx))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
