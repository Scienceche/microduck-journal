#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""诊断 (2026-12-21; 只读): 里程计里最大的几步 —— 逐个看是哪一帧、当时两只脚各算了多少、帧间隔多少。
为什么: 第三版 (刚性点) 静站自检很干净, 但“双脚位移差最大 200 mm”这种离群值要逐个定性 (缺帧 / 摔倒 / 四元数跳变 / 真打滑)。
用法: python decel_fall\odom_outlier.py <odom 目录> [--n 12] [--only SLAG]"""
import argparse
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bb_odom as od  # noqa: E402

F = od


def fmt(j, wall, dt, policy, eff, zrel, ncom, stepf, step, h, flag, incons):
    return "  %s 策略 %-6s 帧间隔 %6.3f s | 指令 %+.2f %+.2f | 离地 L %5.1f R %5.1f | 各脚前移 L %+7.1f R %+7.1f | 合并 (%+6.1f, %+6.1f) | h %5.1f cm | 两脚差 %6.1f | %s" % (
        time.strftime("%m-%d %H:%M:%S", time.localtime(wall[j])) + (".%03d" % int(round(wall[j] * 1000) % 1000)), policy[j], dt[j], eff[j, 0], eff[j, 2],
        1000 * zrel[j, 0], 1000 * zrel[j, 1], 1000 * np.hypot(*stepf[j, 0]), 1000 * np.hypot(*stepf[j, 1]), 1000 * step[j, 0], 1000 * step[j, 1], 100 * h[j], 1000 * incons[j],
        "|".join(n for n, b in F.FLAG_NAMES if flag[j] & b and n not in ("NEWSEG", "FROZEN")) or "双" if ncom[j] == 2 else "")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("dir")
    ap.add_argument("--n", type=int, default=12)
    a = ap.parse_args()
    z = np.load(Path(a.dir) / "odom.npz", allow_pickle=False)
    wall, policy, eff, zrel, ncom, stepf, step, h, flag, incons, seg, yaw_un = (z[k].astype(np.float64) if z[k].dtype.kind == "f" else z[k] for k in
                                                                               ("wall", "policy", "eff", "zrel", "ncom", "stepf", "step", "h", "flag", "incons", "seg", "yaw_un"))
    wall, policy, ncom, flag, seg = z["wall"].astype(np.float64), z["policy"], z["ncom"], z["flag"], z["seg"]
    dt = np.diff(wall, prepend=wall[0] - 0.02)
    L = np.linalg.norm(step, axis=1)
    fin = np.isfinite(incons)
    print("帧 %d; 合并步长分位 (mm): p50 %.2f p90 %.2f p99 %.2f p99.9 %.2f 最大 %.2f; 帧间隔 >0.1 s 的帧 %d 个 (其中步长 >10 mm 的 %d 个)" % (
        len(wall), *(1000 * np.nanpercentile(L, [50, 90, 99, 99.9, 100])), int((dt > 0.1).sum()), int(((dt > 0.1) & (L > 0.01)).sum())))
    top = np.argsort(L)[-a.n:][::-1]
    print("最大的 %d 步 (合并):" % a.n)
    for j in top:
        print(fmt(j, wall, dt, policy, eff, zrel, ncom, stepf, step, h, flag, incons))
    top = np.argsort(np.where(fin, incons, 0))[-a.n:][::-1]
    print("两脚位移差最大的 %d 帧:" % a.n)
    for j in top:
        print(fmt(j, wall, dt, policy, eff, zrel, ncom, stepf, step, h, flag, incons))
    # 单脚可用帧里最大的步
    one = (ncom > 0) & ((flag & (F.F_INTERP | F.F_BODY | F.F_SLIP)) == 0)
    L1 = np.where(one, L, 0)
    top = np.argsort(L1)[-a.n:][::-1]
    print("有可用支撑且未插值 / 未打滑 / 未触身 的帧里最大的 %d 步:" % a.n)
    for j in top:
        print(fmt(j, wall, dt, policy, eff, zrel, ncom, stepf, step, h, flag, incons))
    return 0


if __name__ == "__main__":
    sys.exit(main())
