#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""只读(CPU): 在役 stand ONNX + last_action 反馈 = 离散递归系统, 它自己的极点在哪 (2026-12-14)。

为什么: 真机静站目标在 6.1Hz 有 0.21rad 振荡, 但 ONNX 在原点线性化后, 对已记录观测(关节角/倾角)的预测只有 0.05-0.1rad,
      相位也对不上(相干 0.26-0.74)。要查策略内部: a_t = f(obs_t, a_{t-1}) 对 a_{t-1} 的雅可比 J 的特征值 λ。
      |λ| 接近 1 的复极点 → 策略自身在 f = 50·arg(λ)/2π Hz 附近谐振, 与舵机增益无关。
做法: 在若干工作点数值求 J(14×14): ① 原点(静站工作点, 上一拍动作 0) ② 从真机黑匣子取真实静站帧的观测
      (q/倾角用实测, 指令 0, 上一拍动作 = 实测目标 − home, 陀螺/关节速度取 0) 逐帧算, 统计谱半径。
"""
import gzip
import json
import sys
from pathlib import Path

import numpy as np
import torch

RAW = Path(r"E:\duck_work\decel_fall\raw")
RL = Path(r"E:\duck_work\microduck_rl")
sys.path.insert(0, r"E:\duck_work\bam")
sys.path.insert(0, str(RL / "src"))
sys.path.insert(0, str(RL / "scripts"))
import decel_gate as dg  # noqa: E402
import decel_handover_gate as hg  # noqa: E402

W2C = [0, 1, 2, 3, 4, 5, 6, 7, 8, None, 9, 10, 11, 12]
HOME_C = np.array([0.0, -0.0873, -0.3350, -0.0049, 0.3315, 0.3491, 0.3491, 0.0, 0.0, 0.0, 0.0873, 0.3350, 0.0049, -0.3315])
NAMES = ["L髋偏航", "L髋侧倾", "L髋俯仰", "L膝", "L踝", "颈", "头俯仰", "头偏航", "头侧倾", "R髋偏航", "R髋侧倾", "R髋俯仰", "R膝", "R踝"]


def jac(fn, x, idx, eps=1e-3):
    """x: [61]. 对 x[idx] 的雅可比 [14, len(idx)]."""
    idx = list(idx)
    N = 2 * len(idx)
    X = np.tile(x, (N, 1))
    for k, i in enumerate(idx):
        X[2 * k, i] += eps
        X[2 * k + 1, i] -= eps
    with torch.no_grad():
        Y = fn(torch.tensor(X, dtype=torch.float32)).numpy()
    return (Y[0::2] - Y[1::2]) / (2 * eps)


def report(tag, J):
    ev = np.linalg.eigvals(J)
    order = np.argsort(-np.abs(ev))
    print("   %s  谱半径 %.3f" % (tag, np.abs(ev).max()))
    for j in order[:6]:
        if ev[j].imag < -1e-9:
            continue
        f = abs(np.degrees(np.angle(ev[j]))) / 360.0 * 50.0
        print("      |λ|=%.3f  arg=%+6.1f°  → %5.2f Hz   衰减/拍 %.3f" % (abs(ev[j]), np.degrees(np.angle(ev[j])), f, abs(ev[j])))


def main():
    fn = dg.DualOnnxMLP(str(hg.STAND), "cpu")
    x0 = np.zeros(61)
    x0[5] = -1.0
    J0 = jac(fn, x0, range(34, 48))
    report("① 原点(静站工作点, 上一拍动作=0)", J0)
    r = np.abs(J0).max(axis=1)
    print("      各输出对上一拍动作的行范数(max): " + " ".join("%s %.2f" % (NAMES[i], r[i]) for i in range(14)))

    # ② 真机静站帧
    rows = []
    for p in sorted(RAW.glob("ev_*.json.gz")):
        fs = json.loads(gzip.open(p, "rb").read().decode("utf-8"))["frames"]
        for fr in fs:
            tg, q = fr.get("tg") or [], fr.get("q") or []
            if len(tg) != 14 or len(q) != 14 or fr.get("policy") != "stand" or fr.get("tilt") is None or fr["tilt"] >= 10:
                continue
            rows.append(fr)
    print("\n② 真机静站帧 %d 个: 逐帧算 J(上一拍动作), 按上一拍动作幅度分桶" % len(rows))
    rng = np.random.default_rng(0)
    sel = rng.choice(len(rows), size=min(400, len(rows)), replace=False)
    out = []
    for i in sel:
        fr = rows[i]
        x = np.zeros(61)
        x[5] = -1.0
        x[3:5] = (fr["gx"], fr["gy"])
        for k, c in enumerate(W2C):
            if c is not None:
                x[6 + c] = fr["q"][k] - HOME_C[c]
                x[34 + c] = fr["tg"][k] - HOME_C[c]
        J = jac(fn, x, range(34, 48))
        out.append((np.linalg.eigvals(J), np.linalg.norm(x[34:48])))
    out.sort(key=lambda t: t[1])
    n = len(out)
    for name, part in (("上一拍动作范数 最小 1/4", out[: n // 4]), ("中间 1/2", out[n // 4: 3 * n // 4]), ("最大 1/4", out[3 * n // 4:])):
        rho = np.array([np.abs(e).max() for e, _ in part])
        nrm = np.array([a for _, a in part])
        # 主导极点的频率分布(取每帧谱半径最大的那个极点)
        fr_ = []
        for e, _ in part:
            j = int(np.abs(e).argmax())
            fr_.append(abs(np.degrees(np.angle(e[j]))) / 360.0 * 50.0)
        fr_ = np.array(fr_)
        print("   %-16s |a|均值 %.2f   谱半径 中位 %.3f 最大 %.3f   主导极点频率 中位 %.1f Hz (p10 %.1f / p90 %.1f)" % (
            name, nrm.mean(), np.median(rho), rho.max(), np.median(fr_), np.percentile(fr_, 10), np.percentile(fr_, 90)))
    print("   (对照: 舵机在 6Hz 的 |H|≈0.16 → 关节角反馈回路里 策略增益×0.16; last_action 回路没有这个衰减)")


if __name__ == "__main__":
    main()
