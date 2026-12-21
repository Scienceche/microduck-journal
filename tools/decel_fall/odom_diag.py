#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""诊断 (2026-12-21; 只读): 里程计第一版 (bb_odom.py) 在最长行走段上哪里来的大步长 —— 逐类拆, 逐帧看最大的几步。
为什么: 第一版速度对标比值 1.24–1.66, 逐帧速度有 ±1.5 m/s 的离群点; 要分清是策略真走得快, 还是里程计自己在某些帧跳了。
用法: python decel_fall\odom_diag.py <odom 输出目录>"""
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bb_odom as od  # noqa: E402

F = od


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    z = np.load(Path(sys.argv[1]) / "odom.npz", allow_pickle=False)
    flag, step, ncom, policy, t, eff, yaw_un, touch, zrel = z["flag"], z["step"], z["ncom"], z["policy"], z["t_reg"], z["eff"], z["yaw_un"], z["touch"], z["zrel"]
    seg = z["seg"]
    L = np.linalg.norm(step, axis=1)
    # 行走段: 给了 --t0 "MM-DD HH:MM:SS" 就取包含该时刻的那一段, 否则取最长的一段
    import time as _t
    tsel = None
    if "--t0" in sys.argv:
        tsel = od.fkr.parse_t(sys.argv[sys.argv.index("--t0") + 1], _t.localtime(float(z["wall"][0])).tm_year)
    best, k0 = 0, None
    k = 0
    while k < len(policy):
        if policy[k] == "walk":
            j = k
            while j < len(policy) and policy[j] == "walk" and seg[j] == seg[k]:
                j += 1
            if (tsel is not None and z["wall"][k] <= tsel <= z["wall"][j - 1]) or (tsel is None and j - k > best):
                best, k0 = j - k, (k, j)
            k = j
        else:
            k += 1
    k = np.arange(k0[0], k0[1])
    print("行走段 %d 帧 (%.1f s)" % (len(k), t[k[-1]] - t[k[0]]))
    cats = {"SUP2": (flag[k] & F.F_SUP2) != 0, "SUP1": (flag[k] & F.F_SUP1) != 0, "SWITCH": (flag[k] & F.F_SWITCH) != 0, "SLIP": (flag[k] & F.F_SLIP) != 0}
    tot = L[k].sum()
    print("  总路程 %.3f m" % tot)
    for n, m in cats.items():
        mm = m & (L[k] > 0)
        print("  %-7s 帧 %4d  路程贡献 %.3f m (%4.1f%%)  步长中位 %.2f mm  p95 %.2f mm  最大 %.2f mm" % (
            n, int(m.sum()), L[k][mm].sum(), 100 * L[k][mm].sum() / tot, 1000 * np.median(L[k][mm]) if mm.any() else 0,
            1000 * np.percentile(L[k][mm], 95) if mm.any() else 0, 1000 * L[k][mm].max() if mm.any() else 0))
    # 步长分布
    print("  步长分位 (mm): p50 %.2f  p90 %.2f  p99 %.2f  p99.9 %.2f  最大 %.2f" % tuple(1000 * np.percentile(L[k], [50, 90, 99, 99.9, 100])))
    print("  去掉最大的 1%% 帧后的路程: %.3f m (差 %.3f m)" % (np.sort(L[k])[: int(0.99 * len(k))].sum(), tot - np.sort(L[k])[: int(0.99 * len(k))].sum()))
    top = k[np.argsort(L[k])[-12:]][::-1]
    print("  最大的 12 步:")
    for j in top:
        print("    t=%6.2f s  步长 %5.1f mm  左脚离地 %5.1f mm 右脚离地 %5.1f mm  共同支撑 %d  标记 %s  eff %s" % (
            t[j] - t[k[0]], 1000 * L[j], 1000 * zrel[j, 0], 1000 * zrel[j, 1], ncom[j],
            "|".join(n for n, b in F.FLAG_NAMES if flag[j] & b), np.round(eff[j], 2)))
    # 摆动脚离地高度: 最小值分布 (触地阈值该定多少)
    sw = []
    for j in k[1:]:
        if ncom[j] == 1:
            f = 0 if zrel[j, 0] > zrel[j, 1] else 1            # 离地高的那只是摆动脚
            sw.append(zrel[j, f])
    sw = np.array(sw)
    print("  单脚支撑时摆动脚离地高度 (mm): p1 %.2f  p5 %.2f  p10 %.2f  p25 %.2f  中位 %.2f" % tuple(1000 * np.percentile(sw, [1, 5, 10, 25, 50])))
    # 0.5 s 分箱对标
    print("  0.5 s 分箱: 指令 vx | 里程计前进 | 里程计侧向 | 指令 yaw 率 | IMU yaw 率 | 打滑帧")
    hd = yaw_un[k]
    dt = np.diff(t[k], prepend=t[k[0]] - 0.02)
    fx = step[k, 0] * np.cos(hd) + step[k, 1] * np.sin(hd)
    fy = -step[k, 0] * np.sin(hd) + step[k, 1] * np.cos(hd)
    yr = np.degrees(np.gradient(yaw_un[k], t[k]))
    b = 0
    while b < len(k):
        e = min(len(k), b + 25)
        if t[k[e - 1]] - t[k[b]] > 0.3:
            print("    %5.1f s  %+6.3f  |  %+6.3f  |  %+6.3f  |  %+6.2f  |  %+6.2f  |  %d" % (
                t[k[b]] - t[k[0]], np.mean(eff[k[b:e], 0]), fx[b:e].sum() / (t[k[e - 1]] - t[k[b]] + 0.02), fy[b:e].sum() / (t[k[e - 1]] - t[k[b]] + 0.02),
                np.mean(eff[k[b:e], 2]), np.mean(yr[b:e]), int(((flag[k[b:e]] & F.F_SLIP) != 0).sum())))
        b = e
    ok = np.abs(eff[k, 2]) < 0.15
    print("  只看 |指令 yaw 率| < 0.15 rad/s 的帧 (%d 帧): 指令 vx 均值 %.3f, 里程计前进速度均值 %.3f m/s, 侧向 %.3f" % (
        ok.sum(), np.mean(eff[k][ok, 0]), (fx[ok] / dt[ok]).mean(), (fy[ok] / dt[ok]).mean()))
    m2 = (flag[k] & (F.F_SLIP | F.F_SWITCH)) == 0
    print("  再去掉打滑 / 未知帧 (%d 帧): 前进 %.3f, 侧向 %.3f m/s" % ((ok & m2).sum(), (fx[ok & m2] / dt[ok & m2]).mean(), (fy[ok & m2] / dt[ok & m2]).mean()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
