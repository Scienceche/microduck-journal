#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""真机交接姿态 + 注入观测噪声 的开环测试 (2026-12-14 10:34, 只读, CPU)。不经过仿真, 也不用交接之后的记录。

为什么要它: handover_openloop_cand.py 的"9 帧抖动"在真机摔的交接上, 喂的是上代 (在役) 网络自己翻出来的腿轨迹
  (openloop_why_flip.py: 关节角冻在交接帧 → 在役件 8/8 → 3/8; 全冻住 → 0/8, 抖动 0.06)。那个口径量的是"对一条已经坏掉的轨迹的反应",
  没法区分候选。这里把状态冻在交接那一拍 (关节角、重力 = 真机记录), 之后每帧只给关节速度 / 陀螺观测叠加新噪声,
  上一拍动作自滚 —— 量的是"把观测噪声放大成目标抖动"的程度。
噪声: 关节速度 AR(1), σ (rad/s) × τ (s); 陀螺 x/y 两轴 AR(1), σ (°/s)。帧距 0.06 s (黑匣子 ≈ 3 个策略拍记一帧), ρ = exp(-0.06/τ)。
校准 (判据先校准): 在役件在真机上摔的交接抖动 ≈0.93、没摔 ≈0.16–0.20 (handover_openloop.py)。先看有没有哪一档噪声能让
  在役件同时复现这两个数; 复现不了, 这个测试就说明不了真机, 结论里照实写。
输出 openloop_noise.json; 用法: python openloop_noise.py [模型名逗号分隔] (默认 deployed(在役),r17s_500)
"""
import json
import sys
import time
from pathlib import Path

import numpy as np

DF = Path(r"E:\duck_work\decel_fall")
sys.path.insert(0, str(DF))
import handover_openloop_cand as hoc  # noqa: E402

FRAME_DT = 0.06
REPS = 8                                   # 每次交接每档噪声重复几个种子 (抖动是随机量, 单次方差不小)
# (σ_qd rad/s, τ_qd s, σ_gyro °/s, τ_gyro s)
GRID = [(0.0, 0.15, 0.0, 0.15), (0.5, 0.15, 15.0, 0.15), (1.0, 0.15, 15.0, 0.15), (2.0, 0.15, 30.0, 0.15), (4.0, 0.15, 60.0, 0.15),
        (1.0, 0.005, 15.0, 0.005), (2.0, 0.005, 30.0, 0.005), (1.0, 0.15, 0.0, 0.15), (0.0, 0.15, 30.0, 0.15), (8.0, 0.15, 60.0, 0.15)]


def ar1(rng, n, sigma, tau):
    if sigma <= 0:
        return np.zeros(n)
    rho = np.exp(-FRAME_DT / tau)
    e = rng.normal(0.0, sigma, n)
    x = np.zeros(n)
    x[0] = e[0]
    for k in range(1, n):
        x[k] = rho * x[k - 1] + np.sqrt(1.0 - rho * rho) * e[k]
    return x


def obs(qt, g, qd_t, om, last):
    o = np.zeros(61)
    o[0:3], o[3:6], o[6:20], o[20:34], o[34:48] = om, g, qt, qd_t, last
    return o


def base_obs(h):
    """交接帧 (第 0 帧) 的观测与它的三个可扰动分量 (训练序关节角、重力、训练序关节速度、陀螺)。"""
    fs, i = h["fs"], h["i"]
    o = hoc.obs_at(fs, i, h["last0"])
    return o, o[6:20].copy(), o[3:6].copy(), o[20:34].copy(), o[0:3].copy()


def run(net, hs, sq, tq, sg, tg, seed=0, drop_meas=False):
    rng = np.random.default_rng(seed)
    out = []
    for h in hs:
        _, qt, g, qd0, om0 = base_obs(h)
        if drop_meas:                      # 交接帧的差商速度本身含真机噪声: 这一口径把它也去掉, 只留注入的噪声
            qd0, om0 = np.zeros(14), np.zeros(3)
        A = np.zeros((hoc.K, 14))
        nq = ar1(rng, hoc.K, 1.0, tq)[:, None] * rng.normal(0.0, sq, (1, 14))
        ng = ar1(rng, hoc.K, 1.0, tg)[:, None] * rng.normal(0.0, sg, (1, 3))
        ng[:, 2] = 0.0
        A[0] = net(obs(qt, g, qd0, om0, h["last0"])[None, :])[0]
        for k in range(1, hoc.K):
            om = om0 + np.radians(ng[k])
            A[k] = net(obs(qt, g, qd0 + nq[k], om, A[k - 1])[None, :])[0]
        out.append(dict(chat=float(np.abs(np.diff(A, axis=0))[:, hoc.LEGT].mean()), cls=h["cls"]))
    return out


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    names = (sys.argv[1].split(",") if len(sys.argv) > 1 else ["deployed(在役)", "r17s_500"])
    hs = hoc.handovers()
    paths = {p.stem: p for p in sorted(hoc.CAND.glob("r17*.onnx"))}
    res = {}
    print("交接 %d 次 (摔 %d / 没摔 %d); 每档噪声 %d 个种子; 抖动 > %.1f 记翻转" % (
        len(hs), sum(h["cls"] == "减速摔" for h in hs), sum(h["cls"] == "没摔" for h in hs), REPS, hoc.FLIP))
    print("在役件真机记录的抖动: 摔 0.93 / 没摔 0.16–0.20")
    for name in names:
        path = hoc.DEPLOYED if name.startswith("deployed") else paths[name]
        net = hoc.Net(path)
        t0 = time.time()
        res[name] = {}
        print("\n===== %s" % name)
        print("%-34s | %-24s | %-24s" % ("噪声 (σ_qd, τ_qd | σ_gyro, τ_gyro)", "摔: 抖动中位 / 翻转", "没摔: 抖动中位 / 翻转"))
        for sq, tq, sg, tg in GRID:
            r = []
            for s in range(REPS):
                r += run(net, hs, sq, tq, sg, tg, seed=s)
            cf = [x["chat"] for x in r if x["cls"] == "减速摔"]
            cn = [x["chat"] for x in r if x["cls"] == "没摔"]
            key = "qd %.1frad/s τ%.3f | gyro %.0f°/s τ%.3f" % (sq, tq, sg, tg)
            res[name][key] = dict(fall_chat=float(np.median(cf)), fall_flip=int(sum(x > hoc.FLIP for x in cf)), fall_n=len(cf),
                                  nofall_chat=float(np.median(cn)), nofall_flip=int(sum(x > hoc.FLIP for x in cn)), nofall_n=len(cn))
            print("%-34s | %5.2f  %3d/%-3d          | %5.2f  %3d/%-4d" % (
                key, np.median(cf), sum(x > hoc.FLIP for x in cf), len(cf), np.median(cn), sum(x > hoc.FLIP for x in cn), len(cn)))
        print("  (用时 %.0f s)" % (time.time() - t0))
    (DF / "openloop_noise.json").write_text(json.dumps(dict(
        timestamp=time.strftime("%Y-%m-%d %H:%M:%S"), flip_threshold=hoc.FLIP, frame_dt=FRAME_DT, reps=REPS, grid=GRID,
        note="状态冻在交接帧, 之后每帧只给关节速度/陀螺观测叠加 AR(1) 噪声, 上一拍动作自滚; 不用交接之后的记录, 不经过仿真",
        models=res), ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
