#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""只读(CPU): 各观测通道对策略输出抖动的真实贡献 (2026-12-14)。接 sim_obs_decomp.py / obs_ablation.py(第一版口径有误)。

口径说明(已发生的第一版错误): spec_obs/*.npz 存的是 env 的观测, 速度噪声是在 WrappedNet.act() 里加的, 没存进来;
      所以"ONNX(obs) 与存下的动作"之差 = 噪声的作用, 不是重放误差。消融一律以无噪声输出 R0 = ONNX(obs) 为参照。
做法(96 env × 240 拍):
  ① R0 与实测动作 A 的差 = 速度观测噪声(σ=2.5)对输出的总作用
  ② 消融: 相对 R0, 把某通道置零后输出变化多少
  ③ 注入回归: 给速度槽加合成白噪声 N(0,1), 输出变化 Δ 对 N 做最小二乘 → 速度噪声→输出的等效静态增益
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

NAMES = ["L髋偏航", "L髋侧倾", "L髋俯仰", "L膝", "L踝", "颈", "头俯仰", "头偏航", "头侧倾", "R髋偏航", "R髋侧倾", "R髋俯仰", "R膝", "R踝"]
LEGS = (2, 3, 4, 11, 12)


def act(fn, X):
    out = []
    with torch.no_grad():
        for i in range(0, X.shape[0], 8192):
            out.append(fn(torch.tensor(X[i:i + 8192], dtype=torch.float32)).numpy())
    return np.concatenate(out)


def main():
    name = sys.argv[1] if len(sys.argv) > 1 else "base"
    sigma = float(sys.argv[2]) if len(sys.argv) > 2 else 2.5
    d = np.load(Path(r"E:\duck_work\decel_fall\spec_obs") / (name + ".npz"))
    OBS, ACT = d["obs"].astype(np.float64), d["act"].astype(np.float64)
    O, A = OBS[60:], ACT[60:]
    T, n, _ = O.shape
    X0, A0 = O.reshape(-1, 61), A.reshape(-1, 14)
    fn = dg.DualOnnxMLP(str(hg.STAND), "cpu")
    R0 = act(fn, X0)

    def sd(M):
        return " ".join("%.3f" % M[:, k].std() for k in LEGS)

    print("变体 %s (速度观测噪声 σ=%g 是在 act() 里加的, npz 里是未加噪的观测)  形状 %s" % (name, sigma, O.shape))
    print("① 实测动作 A std(5 腿关节)      : %s" % sd(A0))
    print("   无噪声输出 R0=ONNX(obs) std  : %s" % sd(R0))
    print("   A − R0 std (=噪声对输出的作用): %s" % sd(A0 - R0))
    dQ = np.diff(O[:, :, 6:20], axis=0) / 0.02                  # [T-1, n, 14] 沿时间轴(axis=0); axis=1 是 env
    c = [float(np.corrcoef(O[:-1, :, 20 + k].reshape(-1), dQ[:, :, k].reshape(-1))[0, 1]) for k in range(14)]
    print("   速度观测 std %s | 与位置差分的相关 %s" % (" ".join("%.2f" % v for v in O[:, :, 20:34].reshape(-1, 14).std(0)), " ".join("%.2f" % v for v in c)))
    print("   关节位置 std %s" % " ".join("%.3f" % v for v in O[:, :, 6:20].reshape(-1, 14).std(0)))
    print("   陀螺 std %s | 重力 std %s" % (np.round(O[:, :, 0:3].reshape(-1, 3).std(0), 3), np.round(O[:, :, 3:6].reshape(-1, 3).std(0), 4)))

    print("② 消融(参照 R0; 数值 = 输出变化 std, 括号 = R0 自身 std):")
    print("      %-22s %s   (%s)" % ("参照 R0 自身 std", sd(R0), ""))

    def abl(sl, val=0.0, cols=None):
        X = X0.copy()
        if cols is None:
            X[:, sl] = val
        else:
            for cc in cols:
                X[:, sl.start + cc] = val
        return act(fn, X)

    for tag, B in (("速度观测置零", abl(slice(20, 34))), ("陀螺置零", abl(slice(0, 3))), ("重力置零", abl(slice(3, 6))),
                   ("腿关节位置置零(5)", abl(slice(6, 20), cols=LEGS)), ("颈+头位置置零(4)", abl(slice(6, 20), cols=(5, 6, 7, 8))),
                   ("髋偏航/侧倾置零(4)", abl(slice(6, 20), cols=(0, 1, 9, 10)))):
        print("      %-22s %s" % (tag, sd(B - R0)))

    print("③ 注入回归: 速度槽加合成白噪声 N(0,1) → Δ = ONNX(obs+N) − R0, 对 N 做最小二乘")
    rng = np.random.default_rng(0)
    N = rng.standard_normal((X0.shape[0] // 4, 14))
    Xn = np.repeat(X0[::4], 1, axis=0).copy()
    Xn[:, 20:34] += N
    D = act(fn, Xn) - R0[::4]
    G, *_ = np.linalg.lstsq(N, D, rcond=None)
    for k in LEGS:
        pred = N @ G[:, k]
        r2 = 1 - ((D[:, k] - pred) ** 2).sum() / (D[:, k] ** 2).sum()
        eff = np.sqrt((G[:, k] ** 2).sum())                 # 每通道单位白噪声 → 输出 std
        print("      → %-6s 等效增益范数 %.4f rad/(rad/s)  → σ=%g 时输出 std %.3f  (实测 A−R0 std %.3f)  线性拟合 R² %.2f  自通道 %+.4f" % (
            NAMES[k], eff, sigma, eff * sigma, (A0 - R0)[:, k].std(), r2, G[LEGS.index(k), k]))
    print("   各通道增益范数(全 14 关节): " + " ".join("%s %.4f" % (NAMES[i], np.sqrt((G[:, i] ** 2).sum())) for i in range(14)))
    print("   → 可部署侧对策的依据: 若 A−R0 std 接近 σ×增益范数, 则真机目标抖动主要来自 速度观测噪声 × 这组小增益。")


if __name__ == "__main__":
    main()
