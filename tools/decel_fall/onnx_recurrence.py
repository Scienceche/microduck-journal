#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""只读(CPU): 策略自身递归 a_t = ONNX(…, a_{t-1}) 在真机工作点上的行为 (2026-12-14)。接 onnx_poles.py。

onnx_poles.py: 原点谱半径 0.44, 但真机静站帧上有一部分帧的谱半径 > 1(最大 1.27)。
本脚本:
  ① 谱半径 > 1 的帧占比; 这些帧的上一拍动作长什么样(哪些关节大)
  ② 冻结其它观测, 只跑递归 200 拍: 收敛 / 有界振荡 / 发散 的比例, 振荡频率
  ③ 单变量扫描: 哪个输入把谱半径推过 1 (逐个关节的 上一拍动作 / 关节位置, −1..1 rad)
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
FN = None


def act(X):
    with torch.no_grad():
        return FN(torch.tensor(np.asarray(X), dtype=torch.float32)).numpy()


def rho_batch(X, eps=1e-3):
    """X: [B, 61] → 各点 J(上一拍动作) 的谱半径 (逐点算, 28 次前向/点 太慢 → 向量化: 一次前向 28·B)."""
    X = np.asarray(X)
    B = X.shape[0]
    idx = list(range(34, 48))
    Y = np.empty((B, 14, 14))
    big = np.repeat(X, 28, axis=0)
    for k, i in enumerate(idx):
        big[k * 2::28, i] += eps
        big[k * 2 + 1::28, i] -= eps
    O = act(big).reshape(B, 28, 14) if False else None
    # big 的排列: 每个点连续 28 行
    O = act(big).reshape(B, 28, 14)
    for k in range(14):
        Y[:, :, k] = (O[:, 2 * k, :] - O[:, 2 * k + 1, :]) / (2 * eps)
    return np.array([max(abs(np.linalg.eigvals(J))) for J in Y]), Y


def obs_of(fr):
    x = np.zeros(61)
    x[5] = -1.0
    if fr is not None:
        x[3:5] = (fr["gx"], fr["gy"])
        for k, c in enumerate(W2C):
            if c is not None:
                x[6 + c] = fr["q"][k] - HOME_C[c]
                x[34 + c] = fr["tg"][k] - HOME_C[c]
    return x


def main():
    global FN
    FN = dg.DualOnnxMLP(str(hg.STAND), "cpu")
    rows = []
    seen = set()
    for p in sorted(RAW.glob("ev_*.json.gz")):
        fs = json.loads(gzip.open(p, "rb").read().decode("utf-8"))["frames"]
        for fr in fs:
            tg, q = fr.get("tg") or [], fr.get("q") or []
            if len(tg) != 14 or len(q) != 14 or fr.get("policy") != "stand" or fr.get("tilt") is None or fr["tilt"] >= 10:
                continue
            key = round(fr["wall"], 2)
            if key in seen:
                continue
            seen.add(key)
            rows.append(fr)
    X = np.stack([obs_of(fr) for fr in rows])
    r, _ = rho_batch(X[::4])
    r = np.maximum(r, r)                 # 保持
    print("真机静站帧(去重) %d, 抽样 %d" % (len(rows), len(r)))
    print("① 谱半径: 中位 %.3f  p90 %.3f  p99 %.3f  最大 %.3f   >1.0 占 %.1f%%   >0.9 占 %.1f%%" % (
        np.median(r), np.percentile(r, 90), np.percentile(r, 99), r.max(), 100 * (r > 1).mean(), 100 * (r > 0.9).mean()))
    Xs = X[::4]
    hi = r > 0.9
    if hi.any():
        a_hi = Xs[hi][:, 34:48]
        a_lo = Xs[~hi][:, 34:48]
        print("   谱半径>0.9 的帧: 上一拍动作 各关节 rms → " + " ".join("%s %.2f" % (NAMES[i], np.sqrt((a_hi[:, i] ** 2).mean())) for i in range(14)))
        print("   谱半径≤0.9 的帧: 上一拍动作 各关节 rms → " + " ".join("%s %.2f" % (NAMES[i], np.sqrt((a_lo[:, i] ** 2).mean())) for i in range(14))
              if (~hi).any() else "")
        print("   谱半径与 |a| 的相关: %.2f" % np.corrcoef(r, np.linalg.norm(Xs[:, 34:48], axis=1))[0, 1])

    print("\n② 冻结其它观测, 只跑递归 200 拍(从实测上一拍动作出发):")
    rng = np.random.default_rng(1)
    pick = rng.choice(len(Xs), size=min(600, len(Xs)), replace=False)
    kinds = {"收敛(|a|<0.05)": 0, "有界(0.05≤末段rms<0.3)": 0, "大振幅(≥0.3)": 0, "发散(>10)": 0}
    freqs = []
    per = {"收敛(|a|<0.05)": [], "有界(0.05≤末段rms<0.3)": [], "大振幅(≥0.3)": [], "发散(>10)": []}
    for i in pick:
        x = Xs[i].copy()
        a = x[34:48].copy()
        traj = []
        for t in range(200):
            x[34:48] = a
            a = act(x[None, :])[0]
            traj.append(a.copy())
        T = np.array(traj)
        tail = T[150:]
        rmsv = float(np.sqrt((tail ** 2).mean()))
        if not np.isfinite(rmsv) or rmsv > 10:
            k = "发散(>10)"
        elif rmsv < 0.05:
            k = "收敛(|a|<0.05)"
        elif rmsv < 0.3:
            k = "有界(0.05≤末段rms<0.3)"
        else:
            k = "大振幅(≥0.3)"
        kinds[k] += 1
        per[k].append((r[i], float(np.linalg.norm(Xs[i, 34:48])), T))
        if k in ("有界(0.05≤末段rms<0.3)", "大振幅(≥0.3)"):
            sp = np.abs(np.fft.rfft(T[100:, 2] - T[100:, 2].mean()))
            if sp.sum() > 0:
                freqs.append(np.fft.rfftfreq(100, 0.02)[int(sp.argmax())])
    for k, v in kinds.items():
        rr = [p[0] for p in per[k]]
        aa = [p[1] for p in per[k]]
        print("   %-22s %4d 帧 (%.0f%%)  起始谱半径 中位 %.2f  起始|a| 中位 %.2f" % (
            k, v, 100 * v / len(pick), np.median(rr) if rr else float("nan"), np.median(aa) if aa else float("nan")))
    if freqs:
        fr = np.array(freqs)
        print("   非收敛样本的主频(L髋俯仰 输出): 中位 %.1f Hz  p10 %.1f  p90 %.1f  (n=%d)" % (np.median(fr), np.percentile(fr, 10), np.percentile(fr, 90), len(fr)))
        u, c = np.unique(np.round(fr, 1), return_counts=True)
        print("   频率直方: " + " | ".join("%.1fHz×%d" % (a, b) for a, b in zip(u, c)))

    print("\n③ 单变量扫描(其余观测取静站工作点): 把谱半径推过 1 的输入")
    base = np.zeros(61)
    base[5] = -1.0
    grid = np.linspace(-1.0, 1.0, 81)
    print("   上一拍动作 a_j:")
    for j in range(14):
        Xg = np.tile(base, (len(grid), 1))
        Xg[:, 34 + j] = grid
        rg, _ = rho_batch(Xg)
        bad = grid[rg > 1.0]
        print("      %-7s 谱半径 max %.2f (在 a=%+.2f)%s" % (NAMES[j], rg.max(), grid[int(rg.argmax())],
                                                           ("  >1 的区间: %s" % " ".join("%+.2f" % v for v in bad[:: max(1, len(bad) // 6)])) if len(bad) else ""))
    print("   关节位置 obs q_j − home:")
    for j in range(14):
        Xg = np.tile(base, (len(grid), 1))
        Xg[:, 6 + j] = grid * 0.5
        rg, _ = rho_batch(Xg)
        bad = grid[rg > 1.0] * 0.5
        print("      %-7s 谱半径 max %.2f (在 q=%+.2f)%s" % (NAMES[j], rg.max(), grid[int(rg.argmax())] * 0.5,
                                                           ("  >1 的区间: %s" % " ".join("%+.2f" % v for v in bad[:: max(1, len(bad) // 6)])) if len(bad) else ""))


if __name__ == "__main__":
    main()
