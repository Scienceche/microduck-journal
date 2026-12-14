#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ONNX 反馈增益 vs 频率 (2026-12-14, 只读, CPU): 检验"黑匣子 60ms 采样混叠"假设。

背景: 真机静站在黑匣子(60ms 采样, 奈奎斯特 8.33Hz)里看到 6.1Hz 振荡, 该频点实测 目标/关节角 ≈ 6.25(髋)/8.3(膝)/5.6(踝)。
      ONNX 在 6Hz 对位置+速度观测一起动的增益只有 ≈1.1 —— 对不上。
      60ms 采样把 f 与 |f − k·16.67Hz| 混在一起: 6.1Hz 的像也可能来自 10.6Hz 或 22.8Hz(后者接近策略环路奈奎斯特 25Hz)。
做法: 把 ONNX 当 50Hz 离散系统, 关节位置观测给正弦、速度观测给其导数(延迟 1 拍), 上一拍动作照常反馈,
      量每个频点的 a/q。也量"全部 5 个腿关节同相一起动"时的 a_i/q(多通道相加的上限参考)。
"""
import sys
from pathlib import Path

import numpy as np
import torch

RL = Path(r"E:\duck_work\microduck_rl")
sys.path.insert(0, r"E:\duck_work\bam")
sys.path.insert(0, str(RL / "src"))
sys.path.insert(0, str(RL / "scripts"))
import decel_gate as dg  # noqa: E402
import decel_handover_gate as hg  # noqa: E402

# 契约序(obs 下标 6+c): 0 L髋偏航 1 L髋侧倾 2 L髋俯仰 3 L膝 4 L踝 5 颈 6 头俯仰 7 头偏航 8 头侧倾 9 R髋偏航 10 R髋侧倾 11 R髋俯仰 12 R膝 13 R踝
JOINTS = [("L髋俯仰", 2), ("L膝", 3), ("L踝", 4), ("R髋俯仰", 11), ("R膝", 12)]
ALL = ["L髋偏航", "L髋侧倾", "L髋俯仰", "L膝", "L踝", "颈", "头俯仰", "头偏航", "头侧倾", "R髋偏航", "R髋侧倾", "R髋俯仰", "R膝", "R踝"]
# 测量窗 600 拍 = 12s → 频率取 m/12 (f·T 为整数), 避免非整周期泄漏污染相位(已发生: 6.1Hz 相位读成 -31°, 实为 -175°)
FREQS = [3.0, 73 / 12, 127 / 12, 16.0, 20.0, 273 / 12, 24.0]
DT, A_AMP, T_SETTLE, T_MEAS = 0.02, 0.02, 200, 600


def run(fn, cols, f, with_vel=True):
    """cols: 参与运动的关节列表(契约序)。返回 [T, N, 14] 输出。"""
    N = 8
    x0 = torch.zeros(N, 61)
    x0[:, 5] = -1.0
    last = torch.zeros(N, 14)
    out = []
    with torch.no_grad():
        for t in range(T_SETTLE + T_MEAS):
            s = A_AMP * np.sin(2 * np.pi * f * t * DT)
            v = A_AMP * 2 * np.pi * f * np.cos(2 * np.pi * f * (t - 1) * DT)
            x = x0.clone()
            for c in cols:
                x[:, 6 + c] = torch.tensor(s, dtype=torch.float32)
                if with_vel:
                    x[:, 20 + c] = torch.tensor(v, dtype=torch.float32)
            x[:, 34:48] = last
            last = fn(x)
            out.append(last.clone())
    return torch.stack(out)[T_SETTLE:].numpy()[:, 0, :]


def fund(y, f, tt):
    ref = np.exp(-1j * 2 * np.pi * f * tt)
    return 2 * (y * ref).mean()


def main():
    paths = sys.argv[1:] or [str(hg.STAND)]
    fn = dg.DualOnnxMLP(str(Path(paths[0]).resolve()), "cpu")
    tt = np.arange(T_MEAS) * DT
    print("单关节激励(位置+速度观测一起动), 各输出 a_i / q_j :")
    for f in FREQS:
        qf = fund(A_AMP * np.sin(2 * np.pi * f * tt), f, tt)
        line = []
        for jn, c in JOINTS:
            O = run(fn, [c], f)
            y = fund(O[:, c], f, tt)
            line.append("%s %.2f∠%+.0f°" % (jn, abs(y / qf), np.degrees(np.angle(y / qf))))
        print("   %4.1fHz : " % f + " | ".join(line))
    print("\n同一输出对全部 14 个位置通道的增益(模):")
    for f in (73 / 12, 273 / 12):
        qf = fund(A_AMP * np.sin(2 * np.pi * f * tt), f, tt)
        print("   %.2fHz" % f)
        for jn, c in JOINTS:
            mags = []
            for k in range(14):
                O = run(fn, [k], f)
                y = fund(O[:, c], f, tt)
                mags.append("%s %.2f" % (ALL[k], abs(y / qf)))
            print("      → %-6s: " % jn + " | ".join(mags))
    print("\n五个腿关节同相一起动(位置+速度), a_i/q:")
    for f in (73 / 12, 127 / 12, 273 / 12):
        qf = fund(A_AMP * np.sin(2 * np.pi * f * tt), f, tt)
        O = run(fn, [c for _, c in JOINTS], f)
        print("   %5.2fHz : " % f + " | ".join("%s %.2f∠%+.0f°" % (jn, abs(fund(O[:, c], f, tt) / qf), np.degrees(np.angle(fund(O[:, c], f, tt) / qf)))
                                               for jn, c in JOINTS))


if __name__ == "__main__":
    main()
