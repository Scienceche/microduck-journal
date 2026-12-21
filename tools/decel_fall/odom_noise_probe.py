#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""探针 (2026-12-21; 只读): 静站时每帧都在抖什么 —— 关节角、IMU 欧拉角、脚踝位置、合并步长, 两场对比。
为什么: 第三版里程计的噪声底 12-20 是 0.08 mm/帧, 12-15 是 0.53 mm/帧 (6.5 倍)。要知道多出来的是关节读数抖、IMU 抖, 还是别的。
用法: python decel_fall\odom_noise_probe.py <fk 目录> <odom 目录>"""
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bb_odom as od  # noqa: E402


def mad(x):
    x = np.asarray(x, dtype=np.float64)
    x = x[np.isfinite(x)]
    return float(np.median(np.abs(np.diff(x, axis=0)), axis=0).mean()) if len(x) > 2 else float("nan")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    fk, om = Path(sys.argv[1]), Path(sys.argv[2])
    z = np.load(fk / "fk_frames.npz", allow_pickle=False)
    o = np.load(om / "odom.npz", allow_pickle=False)
    names = json.loads(str(z["meta"]))["body_names"]
    ow = o["wall"].astype(np.float64)
    wall = z["wall"].astype(np.float64)
    pick = np.clip(np.searchsorted(ow, wall), 0, len(ow) - 1)
    hit = np.abs(ow[np.minimum(pick, len(ow) - 1)] - wall) < 2e-3
    eff = np.full((len(wall), 3), np.nan)
    eff[hit] = o["eff"][pick[hit]]
    ncom = np.zeros(len(wall), dtype=np.int64)
    ncom[hit] = o["ncom"][pick[hit]]
    step = np.full((len(wall), 2), np.nan)
    step[hit] = o["step"][pick[hit]]
    calm = (z["policy"] == "stand") & (np.nan_to_num(np.abs(eff).max(axis=1), nan=9.0) < 0.01) & (ncom == 2) & hit
    k = np.where(calm)[0]
    k = k[np.diff(wall)[k - 1] < 0.05]                       # 只看相邻两帧都安静的
    k = k[(k - 1) >= 0]
    k = k[calm[k - 1]]
    q = np.degrees(z["q15"][k].astype(np.float64))
    an = np.stack([z["pos_bodies"][k, names.index("ankle_left"), :2].astype(np.float64), z["pos_bodies"][k, names.index("ankle_right"), :2].astype(np.float64)], axis=1) * 1000
    st = step[k] * 1000
    print("%s: 安静静站相邻帧 %d 对" % (fk.name, len(k)))
    print("  每帧变化的中位绝对值: 关节角 (度) 各关节 %s" % np.round([mad(q[:, j]) for j in range(15)], 3))
    print("  关节角 (度) 平均 %.3f | roll %.4f pitch %.4f yaw %.4f (度) | 踝位置 L (%.3f, %.3f) R (%.3f, %.3f) mm | 合并步长 (%.3f, %.3f) mm" % (
        float(np.mean([mad(q[:, j]) for j in range(15)])), mad(z["roll"][k]), mad(z["pitch"][k]), mad(z["yaw"][k]), mad(an[:, 0, 0]), mad(an[:, 0, 1]), mad(an[:, 1, 0]), mad(an[:, 1, 1]), mad(st[:, 0]), mad(st[:, 1])))
    gyro = None
    return 0


if __name__ == "__main__":
    sys.exit(main())
