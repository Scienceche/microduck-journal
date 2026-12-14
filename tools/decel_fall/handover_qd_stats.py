#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""真机交接那一拍的关节速度 (2026-12-14, 只读, CPU): 给 run17s 的 set_handover_state 定 qd 分布 (判据先校准)。

黑匣子 20 Hz 只有关节角, 没有速度 —— 这里用交接帧前后两帧的中心差商估: qd = (q[i+1] - q[i-1]) / (t[i+1] - t[i-1])。
噪声底: 同样的差商放到"交接后 ≥1.5 s 的安静站立"帧上, 看编码器量化能 fake 出多大的"速度"。
输出: 每个关节 (训练序) 的 |qd| 中位 / p90; 摔 / 没摔分开; 噪声底。只打印, 不写任何文件。
(make_handover_states.py 负责把估出来的 qd 写进 handover_states.json。)
"""
import sys

import numpy as np

import handover_openloop_cand as hoc

NAMES = ["L_hip_yaw", "L_hip_roll", "L_hip_pitch", "L_knee", "L_ankle", "neck_pitch", "head_pitch", "head_yaw", "head_roll",
         "R_hip_yaw", "R_hip_roll", "R_hip_pitch", "R_knee", "R_ankle"]
LEGT = hoc.LEGT


def fd(a, b, c):
    dt = c["wall"] - a["wall"]
    if not (0.03 <= dt <= 0.25):
        return None
    return hoc.w2t((np.array(c["q"], dtype=np.float64) - np.array(a["q"], dtype=np.float64)) / dt)


def q(x, p):
    return float(np.quantile(x, p)) if len(x) else float("nan")


def estimate(fs, i):
    """交接帧 i 的关节速度估计; 前后帧缺了或时间跨度不对就返回 None。"""
    if not (1 <= i < len(fs) - 1):
        return None
    return fd(fs[i - 1], fs[i], fs[i + 1])


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    hs = hoc.handovers()
    est, fell, dts = [], [], []
    calm = []
    for h in hs:
        fs, i = h["fs"], h["i"]
        v = estimate(fs, i)
        if v is not None:
            est.append(v)
            fell.append(h["cls"] == "减速摔")
            dts.append(fs[i + 1]["wall"] - fs[i - 1]["wall"])
        # 噪声底: 交接后 1.5 s 起每 5 帧取一个, 要 stand 槽、没摔、imu_ok
        j = i + int(round(1.5 / 0.05))
        while j + 1 < len(fs) - 1 and j < i + 400:
            f = fs[j]
            if str(f.get("policy")) == "stand" and f.get("fallen") in (False, None) and hoc.ok(f):
                v = fd(fs[j - 1], f, fs[j + 1])
                if v is not None:
                    calm.append(v)
            j += 5
    E = np.array(est)
    fell = np.array(fell)
    C = np.array(calm)
    print("交接 %d 次, 其中能估速度的 %d 次 (摔 %d); 中心差商时间跨度 中位 %.3f s (最小 %.3f 最大 %.3f)" % (
        len(hs), len(E), int(fell.sum()), np.median(dts), min(dts), max(dts)))
    print("噪声底 (安静站立帧 %d 个, 同样的差商): |qd| 中位 %.3f  p90 %.3f  p99 %.3f rad/s; 合并 rms %.3f" % (
        len(C), np.median(np.abs(C)), q(np.abs(C), 0.9), q(np.abs(C), 0.99), np.sqrt((C ** 2).mean())))
    print("%-12s %-18s %-18s %-18s %s" % ("关节", "交接|qd|中位/p90", "摔 中位/p90", "没摔 中位/p90", "安静站立 rms"))
    for j, nm in enumerate(NAMES):
        a = np.abs(E[:, j])
        f_ = np.abs(E[fell][:, j])
        n_ = np.abs(E[~fell][:, j])
        print("%-12s %5.2f / %5.2f      %5.2f / %5.2f      %5.2f / %5.2f       %5.2f" % (
            nm, q(a, .5), q(a, .9), q(f_, .5), q(f_, .9), q(n_, .5), q(n_, .9), np.sqrt((C[:, j] ** 2).mean())))
    leg = E[:, LEGT]
    print("腿部 5 关节合并: rms %.2f, |qd| p50 %.2f p90 %.2f p99 %.2f max %.2f rad/s (摔: rms %.2f; 没摔: rms %.2f)" % (
        np.sqrt((leg ** 2).mean()), q(np.abs(leg), .5), q(np.abs(leg), .9), q(np.abs(leg), .99), np.abs(leg).max(),
        np.sqrt((E[fell][:, LEGT] ** 2).mean()), np.sqrt((E[~fell][:, LEGT] ** 2).mean())))
    for a, b, nm in ((2, 4, "L hip_pitch ~ L ankle"), (11, 13, "R hip_pitch ~ R ankle"), (2, 11, "L hip_pitch ~ R hip_pitch"),
                     (3, 12, "L knee ~ R knee")):
        print("  相关 %-26s %+.2f" % (nm, np.corrcoef(E[:, a], E[:, b])[0, 1]))


if __name__ == "__main__":
    main()
