#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""给 analyze_v5.py 造一份合成事件做冒烟测试 (2026-12-14): 真机还没录到 v4/v5 数据, 先用已知答案的假数据验证脚本不崩、数量级对。
合成: 50 Hz, 前 6 s walk (2 Hz 步态), 后 6 s stand; 静站时腿以 6 Hz 抖 0.03 rad, 速度观测 = 真实速度(延迟 1 拍) + 白噪声 σ2.5,
      stand 槽目标 = 8 Hz ±0.2 交替 + 噪声; 陀螺 = 6 Hz 倾角振荡的角速度; 另造 1 次会摔的交接。
用法: python make_v5_synth.py <输出目录>   然后 python analyze_v5.py <输出目录>
"""
import gzip
import json
import sys
import time
from pathlib import Path

import numpy as np

out = Path(sys.argv[1])
out.mkdir(parents=True, exist_ok=True)
rng = np.random.default_rng(7)
DT = 0.02
HOME = np.array([0, -0.0873, -0.3350, -0.0049, 0.3315, 0.3491, 0.3491, 0, 0, 0, 0.0873, 0.3350, 0.0049, -0.3315, 0.0])
t0 = 1700000000.0


def build(fall: bool):
    frames = []
    q_prev, v_true_prev = None, None
    for i in range(600):
        t = i * DT
        walk = i < 300
        if walk:
            q = HOME.copy()
            q[3] += 0.5 * np.sin(2 * np.pi * 2.0 * t)          # 左膝步态
            q[12] += 0.5 * np.sin(2 * np.pi * 2.0 * t + np.pi)  # 右膝反相
            tilt = 1.9 + 3.0 * np.sin(2 * np.pi * 2.0 * t)
            eff = [0.3, 0.0, 0.0]
        else:
            q = HOME.copy()
            q[LEG_ALL] += 0.03 * np.sin(2 * np.pi * 6.0 * t)
            tilt = 1.9 + 0.5 * np.sin(2 * np.pi * 6.0 * t)
            eff = [0.0, 0.0, 0.0]
            if fall and i >= 310:
                tilt = 1.9 + (i - 310) * 4.0
        qd = q - q_prev if q_prev is not None else np.zeros(15)
        v_true = qd / DT
        v_obs = (v_true_prev if v_true_prev is not None else v_true) + rng.normal(0, 2.5, 15)   # 延迟 1 拍 + 白噪声
        if walk:
            tg = q + rng.normal(0, 0.02, 15)
        else:
            s = np.where(i % 2 == 0, 0.2, -0.2)               # 25 Hz 交替 (50 Hz 采样下可分辨)
            tg = q + s + rng.normal(0, 0.02, 15)
        th = np.deg2rad(tilt)
        frames.append(dict(wall=t0 + t, policy="walk" if walk else "stand", phase="run", tilt=tilt,
                           gx=float(np.sin(th)), gy=0.0, V_min=7.2, q=q[:14].round(4).tolist(), tg=tg[:14].round(4).tolist(),
                           q15=q.round(4).tolist(), tg15=tg.round(4).tolist(),
                           d=dict(v=v_obs.round(4).tolist(), cur=[100] * 15,
                                  gyro=[0.0, float(0.329 * np.cos(2 * np.pi * 6.0 * t) if not walk else 0.658 * np.cos(2 * np.pi * 2.0 * t)), 0.0],
                                  quat=[1, 0, 0, 0], cmd=eff, eff=eff,
                                  loop=dict(hz=50.0, missed=0, elapsed_ms_max=9.5, ticks=1000 + i, last_tick_age_ms=1, target_hz=50))))
        q_prev, v_true_prev = q, v_true
    return frames


LEG_ALL = [2, 3, 4, 11, 12, 13, 14]
for name, fall in (("ev_20261214-080000_000_fall", True), ("ev_20261214-080100_000_recover", False)):
    p = out / (name + ".json.gz")
    with gzip.open(p, "wt", encoding="utf-8") as f:
        json.dump(dict(frames=build(fall), trigger=dict(kind="fall" if fall else "recover")), f)
    print("已写", p)
