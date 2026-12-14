#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""策略本身的频率响应 (2026-12-14, 只读, CPU): 把 stand ONNX 当离散系统(50Hz)激励, 量它对关节角的反馈增益 P(f) = a(f)/q(f)。

为什么要量: 真机静站数据在 6.1Hz(自激频点)给出 P = A/Q ≈ 左髋 6.25∠超前162° | 左膝 8.3∠159° | 左踝 5.6∠147°
  (servo_resp_real.py: 1/H)。同一只 ONNX 在仿真里应有同样的 P(f) —— 若对得上, 说明策略在真机上的动态行为与 ONNX 一致,
  真机与仿真的差别就只在"舵机+腿"这一侧(增益/延迟/阻尼), 策略本身没有被部署过程改变。
  若对不上(例如 ONNX 在 6Hz 只有 |P|≈1.5), 说明真机的振荡不是"位置反馈"单独解释得了的, 分析口径要重查。
做法: 关节 j 的位置观测 = A·sin(2πft) (A=0.02 rad), 速度观测 = 其导数(按训练口径延迟 1 拍), 上一拍动作 = 上一拍输出,
      其余观测取静站工作点(角速度 0, 重力 (0,0,-1), 指令 0)。跑 8s 取后 6s 的基波复幅。
      也给出"速度观测置零"的版本, 看速度反馈贡献多少。
用法: python policy_freq_resp.py [onnx …]   (不给 = 在役部署包)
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

JOINTS = [("L髋俯仰", 2), ("L膝", 3), ("L踝", 4), ("R髋俯仰", 11), ("R膝", 12)]
FREQS = [2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0]
REAL61 = {"L髋俯仰": (6.25, 162), "L膝": (8.3, 159), "L踝": (5.6, 147), "R髋俯仰": (6.7, 155), "R膝": (7.7, 170)}
DT, A_AMP, T_SETTLE, T_MEAS = 0.02, 0.02, 200, 300


def resp(fn, with_vel=True):
    nJ, nF = len(JOINTS), len(FREQS)
    N = nJ * nF
    jid = torch.arange(N) // nF
    fid = torch.arange(N) % nF
    f = torch.tensor(FREQS)[fid].numpy()
    x0 = torch.zeros(N, 61)
    x0[:, 5] = -1.0
    last = torch.zeros(N, 14)
    out = []
    with torch.no_grad():
        for t in range(T_SETTLE + T_MEAS):
            s = A_AMP * np.sin(2 * np.pi * f * t * DT)
            v = A_AMP * 2 * np.pi * f * np.cos(2 * np.pi * f * (t - 1) * DT)      # 速度观测 = 导数, 延迟 1 拍(训练口径)
            x = x0.clone()
            for k, (_, c) in enumerate(JOINTS):
                m = jid == k
                x[m, 6 + c] = torch.tensor(s[m], dtype=torch.float32)
                if with_vel:
                    x[m, 20 + c] = torch.tensor(v[m], dtype=torch.float32)
            x[:, 34:48] = last
            last = fn(x)
            out.append(last.clone())
    O = torch.stack(out)[T_SETTLE:].numpy()        # [T, N, 14]
    T = O.shape[0]
    tt = np.arange(T) * DT
    res = {}
    for k, (jn, c) in enumerate(JOINTS):
        res[jn] = {}
        for fi, f0 in enumerate(FREQS):
            y = O[:, k * nF + fi, c]
            ref = np.exp(-1j * 2 * np.pi * f0 * tt)
            yf = 2 * (y * ref).mean()                   # 基波复幅 (激励恰为整周期数: 6s × 1Hz 整数倍)
            qf = 2 * (A_AMP * np.sin(2 * np.pi * f0 * tt) * ref).mean()
            P = yf / qf
            res[jn][f0] = (abs(P), np.degrees(np.angle(P)))
    return res


def main():
    paths = sys.argv[1:] or [str(hg.STAND)]
    print("真机 6.1Hz 实测 P = A/Q: " + " | ".join("%s |P|%.2f 超前%.0f°" % (k, v[0], v[1]) for k, v in REAL61.items()))
    for p in paths:
        fn = dg.DualOnnxMLP(str(Path(p).resolve()), "cpu")
        for wv in (True, False):
            r = resp(fn, wv)
            print("== %s  (%s) ==" % (Path(p).stem[:28], "位置+速度观测一起动" if wv else "只动位置观测, 速度观测置零"))
            for jn, _ in JOINTS:
                print("   %-7s " % jn + " | ".join("%gHz |P|%.2f 超前%+4.0f°" % (f0, r[jn][f0][0], r[jn][f0][1]) for f0 in FREQS))


if __name__ == "__main__":
    main()
