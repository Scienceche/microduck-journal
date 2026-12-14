#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""只读(CPU): 真机静站 6.1Hz 振荡的 全通道振型 + ONNX 增益对照 (2026-12-14)。

为什么: ONNX 对单关节位置的反馈增益只有 ≈1(踝 2.6), 而真机实测 目标/关节角 ≈ 6.25(髋)/8.3(膝)/5.6(踝)。
      之前只看了 5 个腿关节。颈部/头部的位置通道增益大得多(22.75Hz: 颈→踝 10.1, 颈→其它腿 4.5-5.0),
      真机头部目标抖动 std 0.24rad、头几乎全程跟随。要看 6.1Hz 上到底是哪些通道在动、ONNX 能不能解释实测目标。
做法:
  A 各通道(tg/q 13 个 + gx/gy)在 6.11Hz 频点的幅值与功率占比(活数据块 L=30 帧, Hann)
  B 振型: 以 L髋目标为参考, 各通道的 幅比/相位/相干
  C ONNX 预测: 在候选真频 f ∈ {6.08, 10.58, 22.75}Hz 算增益矩阵 G_f (14 关节位置+速度, gx, gy → 5 个腿输出),
    用实测 q/gx/gy 复幅 预测 a_pred = G_f·x, 与实测 a 比 (模比/相位差/相干), 并按通道组拆开贡献。
    (60ms 采样的混叠只改频率标签; 线性关系 a=G·x 对全部通道同时取共轭仍成立)
  E 混叠判别: 用真实 wall 时间戳(帧间隔 ±6ms 抖动)做最小二乘正弦拟合, 比较 6.1/10.6/22.8Hz 的解释率
线序(duck-ipc-proto JOINT_NAMES, 黑匣子存前 14): L腿5 | 颈5 头6 头偏航7 头侧倾8 嘴9 | R髋偏航10 R髋侧倾11 R髋俯仰12 R膝13 [R踝14 未录]
契约序(obs): L腿5 | 颈 头 头偏航 头侧倾 | R髋偏航 R髋侧倾 R髋俯仰 R膝 R踝   (无嘴)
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

WIRE = ["L髋偏航", "L髋侧倾", "L髋俯仰", "L膝", "L踝", "颈", "头俯仰", "头偏航", "头侧倾", "嘴", "R髋偏航", "R髋侧倾", "R髋俯仰", "R膝"]
W2C = [0, 1, 2, 3, 4, 5, 6, 7, 8, None, 9, 10, 11, 12]        # 线序 → 契约序 (嘴不在契约里; R踝 契约13 未录)
HOME_W = np.array([0.0, -0.0873, -0.3350, -0.0049, 0.3315, 0.3491, 0.3491, 0.0, 0.0, 0.0, 0.0, 0.0873, 0.3350, 0.0049])
LEGS = [("L髋俯仰", 2, 2), ("L膝", 3, 3), ("L踝", 4, 4), ("R髋俯仰", 12, 11), ("R膝", 13, 12)]      # (名, 线序, 契约序)
GROUPS = [("腿俯仰5关节", [2, 3, 4, 12, 13]), ("髋偏航/侧倾4", [0, 1, 10, 11]), ("颈+头4", [5, 6, 7, 8])]
L, DT = 30, 0.06
BIN = 11                                                        # 6.11Hz (L=30 帧 → 0.556Hz 分辨率)
FREQS = {"6.08Hz": 73 / 12, "10.58Hz": 127 / 12, "22.75Hz": 273 / 12}


def load():
    segs = []
    for p in sorted(RAW.glob("ev_*.json.gz")):
        fs = json.loads(gzip.open(p, "rb").read().decode("utf-8"))["frames"]
        cur, since, run = None, 999, []
        for fr in fs:
            tg, q, pol = fr.get("tg") or [], fr.get("q") or [], fr.get("policy")
            since = 0 if pol != cur else since + 1
            cur = pol
            ok = len(tg) == 14 and len(q) == 14 and pol == "stand" and since >= 10 and fr["tilt"] is not None and fr["tilt"] < 10 and fr.get("wall")
            if ok:
                run.append(fr)
            else:
                if len(run) >= L:
                    segs.append(run)
                run = []
        if len(run) >= L:
            segs.append(run)
    seen, use = set(), []
    for run in segs:
        key = round(run[0]["wall"], 1)
        if key in seen:
            continue
        seen.add(key)
        a0 = np.array([r["tg"][2] for r in run[:L]]) - HOME_W[2]
        q0 = np.array([r["q"][2] for r in run[:L]])
        if a0.std() >= 0.01 or q0.std() >= 0.003:
            use.append(run)
    return use


def grid(run, fn, n=L):
    t = np.array([r["wall"] for r in run[:n]])
    t -= t[0]
    return np.interp(np.arange(n) * DT, t, [fn(r) for r in run[:n]])


def fund(x, w):
    x = (x - x.mean()) * w
    return np.fft.rfft(x)[BIN] / w.sum() * 2                    # 正弦幅值估计: Hann 窗下 |X|=A·sum(w)/2 (2026-12-14 去掉多余的 sqrt(2))


def onnx_gains(f):
    fn = dg.DualOnnxMLP(str(hg.STAND), "cpu")
    ch = [6 + c for c in range(14)] + [3, 4]                   # 14 关节位置(+速度) , gx, gy
    N, DTp, TS, TM = len(ch), 0.02, 200, 600
    x0 = torch.zeros(N, 61)
    x0[:, 5] = -1.0
    last = torch.zeros(N, 14)
    out = []
    with torch.no_grad():
        for t in range(TS + TM):
            s = np.sin(2 * np.pi * f * t * DTp)
            v = 2 * np.pi * f * np.cos(2 * np.pi * f * (t - 1) * DTp)
            x = x0.clone()
            for k, idx in enumerate(ch):
                x[k, idx] = torch.tensor(s, dtype=torch.float32)
                if idx < 20:
                    x[k, idx + 14] = torch.tensor(v, dtype=torch.float32)
            x[:, 34:48] = last
            last = fn(x)
            out.append(last.clone())
    O = torch.stack(out)[TS:].numpy()
    tt = np.arange(TM) * DTp
    ref = np.exp(-1j * 2 * np.pi * f * tt)
    xf = 2 * (np.sin(2 * np.pi * f * tt) * ref).mean()
    G = np.zeros((5, N), dtype=complex)
    for i, (_, _, c) in enumerate(LEGS):
        for k in range(N):
            G[i, k] = 2 * (O[:, k, c] * ref).mean() / xf
    return G


def rms(z):
    return float(np.sqrt((np.abs(z) ** 2).mean()))


def main():
    use = load()
    print("活数据静站块: %d (L=%d 帧)" % (len(use), L))
    w = np.hanning(L)
    nw = len(WIRE)
    names = ["tg·" + n for n in WIRE] + ["q·" + n for n in WIRE] + ["gx", "gy"]

    def val(r, k):
        if k < nw:
            return r["tg"][k] - HOME_W[k]
        if k < 2 * nw:
            return r["q"][k - nw]
        return r["gx"] if k == 2 * nw else r["gy"]

    X = np.zeros((len(use), len(names)), dtype=complex)
    P = np.zeros((len(use), len(names)))
    for b, run in enumerate(use):
        for k in range(len(names)):
            x = grid(run, lambda r: val(r, k))
            X[b, k] = fund(x, w)
            P[b, k] = np.std(x)
    amp = np.sqrt((np.abs(X) ** 2).mean(0))
    ref = X[:, 2]                                               # tg·L髋俯仰
    print("\nA. 6.11Hz 频点幅值(rad, 块方均根) 与 它占该通道总 rms 的比例:")
    for k, n in enumerate(names):
        print("   %-12s 6.1Hz幅值 %.4f   总rms %.4f   功率占比 %3.0f%%" % (
            n, amp[k], np.sqrt((P[:, k] ** 2).mean()), 100 * amp[k] ** 2 / (2 * (P[:, k] ** 2).mean())))
    print("\nB. 振型(相对 tg·L髋俯仰 的 幅比/相位°/相干):")
    pr = (abs(ref) ** 2).mean()
    for k, n in enumerate(names):
        if k == 2:
            continue
        cross = (X[:, k] * np.conj(ref)).mean()
        coh = abs(cross) ** 2 / ((abs(X[:, k]) ** 2).mean() * pr)
        print("   %-12s 幅比 %5.2f  相位 %+4.0f°  相干 %.2f" % (n, abs(cross) / pr, np.degrees(np.angle(cross)), coh))

    print("\nC. ONNX 增益矩阵预测 vs 实测 (5 个腿输出; 输入=实测 13 个关节角 + gx/gy 的 6.1Hz 复幅):")
    qm = X[:, nw:2 * nw]
    meas = np.stack([X[:, w_] for _, w_, _ in LEGS], axis=1)
    for label, f in FREQS.items():
        G = onnx_gains(f)
        pred = np.zeros((len(use), 5), dtype=complex)
        for k, c in enumerate(W2C):
            if c is not None:
                pred += qm[:, k][:, None] * G[:, c][None, :]
        tilt = X[:, 2 * nw][:, None] * G[:, 14][None, :] + X[:, 2 * nw + 1][:, None] * G[:, 15][None, :]
        pred += tilt
        print("   %s:" % label)
        for i, (nm, w_, c) in enumerate(LEGS):
            cr = (pred[:, i] * np.conj(meas[:, i])).mean()
            coh = abs(cr) ** 2 / (rms(pred[:, i]) ** 2 * rms(meas[:, i]) ** 2)
            print("      %-7s 预测幅值 %.4f  实测 %.4f  模比 %.2f  相位差(预测-实测) %+4.0f°  相干 %.2f" % (
                nm, rms(pred[:, i]), rms(meas[:, i]), rms(pred[:, i]) / rms(meas[:, i]), np.degrees(np.angle(cr)), coh))
        if label == "6.08Hz":
            print("      各通道组对 L髋目标的 6.1Hz 贡献幅值:")
            for gn, ks in GROUPS:
                part = sum(qm[:, k][:, None] * G[:, W2C[k]][None, :] for k in ks)
                print("         %-12s %.4f   (对 L膝 %.4f  L踝 %.4f)" % (gn, rms(part[:, 0]), rms(part[:, 1]), rms(part[:, 2])))
            print("         %-12s %.4f   (对 L膝 %.4f  L踝 %.4f)" % ("倾角 gx/gy", rms(tilt[:, 0]), rms(tilt[:, 1]), rms(tilt[:, 2])))

    print("\nE. 混叠判别(真实时间戳最小二乘正弦拟合, 相邻帧 30-200ms 的连续活段, ≥60 帧):")
    runs, cur = [], []
    for run in use:
        for r in run:
            if cur and not (0.03 < r["wall"] - cur[-1]["wall"] < 0.2):
                runs.append(cur)
                cur = []
            cur.append(r)
    if cur:
        runs.append(cur)
    runs = [r for r in runs if len(r) >= 60]
    print("   长连续段数: %d (总帧 %d)" % (len(runs), sum(len(r) for r in runs)))
    if not runs:
        return

    def r2(t, y, f):
        M = np.stack([np.ones_like(t), np.cos(2 * np.pi * f * t), np.sin(2 * np.pi * f * t)], axis=1)
        coef, *_ = np.linalg.lstsq(M, y, rcond=None)
        res = y - M @ coef
        return 1 - (res ** 2).sum() / ((y - y.mean()) ** 2).sum()

    for nm, key in (("tg·L髋俯仰", lambda r: r["tg"][2] - HOME_W[2]), ("q·L髋俯仰", lambda r: r["q"][2]),
                    ("tg·头俯仰", lambda r: r["tg"][6] - HOME_W[6]), ("q·头俯仰", lambda r: r["q"][6])):
        out = []
        for band, fs in (("4-8Hz", np.arange(4.0, 8.01, 0.1)), ("9-13Hz", np.arange(9.0, 13.01, 0.1)), ("20-25Hz", np.arange(20.0, 24.91, 0.1))):
            acc = np.zeros(len(fs))
            for r in runs:
                t = np.array([x["wall"] for x in r])
                t -= t[0]
                y = np.array([key(x) for x in r])
                y -= y.mean()
                acc += np.array([r2(t, y, f) for f in fs])
            j = int(acc.argmax())
            out.append("%s 峰 %.1fHz R²=%.2f" % (band, fs[j], acc[j] / len(runs)))
        print("   %-10s " % nm + " | ".join(out))
    # 对照: 把同一批数据重采样到严格均匀 60ms 栅格再拟合 —— 均匀采样下 6.1/10.6/22.8 的解释率应完全相等
    for nm, key in (("tg·L髋俯仰", lambda r: r["tg"][2] - HOME_W[2]),):
        acc = {f: 0.0 for f in (6.111, 10.556, 22.778)}
        n = 0
        for r in runs:
            t = np.array([x["wall"] for x in r])
            t -= t[0]
            g = np.arange(int(t[-1] / DT)) * DT
            if len(g) < 60:
                continue
            y = np.interp(g, t, [key(x) for x in r])
            y -= y.mean()
            for f in acc:
                acc[f] += r2(g, y, f)
            n += 1
        print("   [对照] 均匀 60ms 栅格(插值) tg·L髋俯仰: " + " | ".join("%.1fHz R²=%.2f" % (f, v / max(n, 1)) for f, v in acc.items()))


if __name__ == "__main__":
    main()
