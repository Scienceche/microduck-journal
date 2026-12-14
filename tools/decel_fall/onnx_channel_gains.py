#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ONNX 各观测通道的频率响应 (2026-12-14, 只读, CPU): 在役 stand 策略对 关节位置/速度、机体角速度、重力方向 的复增益。

背景: policy_freq_resp.py 量得 ONNX 对单关节位置在 6Hz 的反馈只有 ≈1.1(髋)/1.2(膝)/2.6(踝), 而真机自激频点上
      实测 a/q ≈ 6.25/8.3/5.6 —— 差 5-7 倍。说明真机 6Hz 振荡不是位置反馈单独解释得了的, 要看别的通道。
做法: 每条输入通道单独加正弦(其它取静站工作点), 上一拍动作照常反馈, 量各腿关节输出的基波复幅 → 复增益矩阵。
      速度/角速度通道的输入本身就是"速度"(与位置相差 90°), 其增益可与位置通道增益相加成 a = Kq·q + Kw·(jω q) 的形式对照。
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
CH = [(n, 6 + c, 0.02) for n, c in JOINTS] + [(n + "速度", 20 + c, 0.02 * 2 * np.pi * 6.0) for n, c in JOINTS] + \
    [("角速度x", 0, 0.02), ("角速度y", 1, 0.02), ("角速度z", 2, 0.02), ("重力gx", 3, 0.003), ("重力gy", 4, 0.003)]
F0, DT, AMP_SCALE = 6.0, 0.02, 1.0
T_SETTLE, T_MEAS = 200, 250


def main():
    paths = sys.argv[1:] or [str(hg.STAND)]
    fn = dg.DualOnnxMLP(str(Path(paths[0]).resolve()), "cpu")
    N = len(CH)
    x0 = torch.zeros(N, 61)
    x0[:, 5] = -1.0
    last = torch.zeros(N, 14)
    amps = torch.tensor([a for _, _, a in CH], dtype=torch.float32)
    out = []
    with torch.no_grad():
        for t in range(T_SETTLE + T_MEAS):
            s = amps * np.sin(2 * np.pi * F0 * t * DT)
            x = x0.clone()
            for k, (_, idx, _) in enumerate(CH):
                x[k, idx] = s[k]
            x[:, 34:48] = last
            last = fn(x)
            out.append(last.clone())
    O = torch.stack(out)[T_SETTLE:].numpy()
    T = O.shape[0]
    tt = np.arange(T) * DT
    ref = np.exp(-1j * 2 * np.pi * F0 * tt)
    G = np.zeros((len(JOINTS), N), dtype=complex)
    for k in range(N):
        amp = float(amps[k])
        xf = 2 * (amp * np.sin(2 * np.pi * F0 * tt) * ref).mean()
        for i, (_, c) in enumerate(JOINTS):
            G[i, k] = 2 * (O[:, k, c] * ref).mean() / xf
    print("在役 stand ONNX 在 %.0fHz 的复增益 a_i / x_k (模, 相位°; 上一拍动作照常反馈):" % F0)
    print("   %-10s" % "输入通道→" + "".join("%14s" % n for n, _ in JOINTS))
    for k, (n, idx, amp) in enumerate(CH):
        print("   %-10s" % n + "".join("%14s" % ("%.2f∠%+4.0f" % (abs(G[i, k]), np.degrees(np.angle(G[i, k])))) for i in range(len(JOINTS))))
    print("\n折算成 a/q (q = Q·cos ωt → 速度 = jω·q):")
    w = 2 * np.pi * F0
    for i, (ni, ci) in enumerate(JOINTS):
        kq = [k for k, (n, _, _) in enumerate(CH) if n == ni][0]
        kv = [k for k, (n, _, _) in enumerate(CH) if n == ni + "速度"][0]
        Kq = G[i, kq]                 # 只动位置观测
        Kv = G[i, kv] * (1j * w)      # 只动速度观测, 折算到 a/q
        S = Kq + Kv
        print("   %-7s: 位置通道 %.2f∠%+.0f°  +  速度通道 %.2f∠%+.0f°  =  线性相加 %.2f∠%+.0f°   (policy_freq_resp 实测两者一起动 ≈1.1∠-175°)" % (
            ni, abs(Kq), np.degrees(np.angle(Kq)), abs(Kv), np.degrees(np.angle(Kv)), abs(S), np.degrees(np.angle(S))))
    print("\n同一形式下真机 6.1Hz 实测 a/q: L髋 6.25∠162° = %.2f%+.2fj | L膝 8.3∠159° = %.2f%+.2fj | L踝 5.6∠147° = %.2f%+.2fj" % (
        6.25 * np.cos(np.radians(162)), 6.25 * np.sin(np.radians(162)), 8.3 * np.cos(np.radians(159)), 8.3 * np.sin(np.radians(159)),
        5.6 * np.cos(np.radians(147)), 5.6 * np.sin(np.radians(147))))


if __name__ == "__main__":
    main()
