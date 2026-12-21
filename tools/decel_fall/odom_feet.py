#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""诊断 (2026-12-21; 只读): 两只脚各自算出来的位移是多少 —— 分清“鸭子没走出去”和“摆动脚拖着地被当成了支撑”。
为什么: 合并后的里程计在 12-15 (s3) 行走段给出“指令前进 +0.3, 里程计前进 −0.1 m/s, 分箱相关 −0.8”。相关是负的,
      更像系统性问题而不是噪声: 双脚都在地面高度时两脚各算一遍, 一只真踩住 (增量朝前), 一只拖着地往前蹭 (增量朝后),
      取平均就被拖步的那只拉成负的。这里把每只脚的增量分开看。
做法: 脚的位置用踝关节 (跟脚刚性连接, 脚平放时踝和接触点一样不动), 增量 = −Δ(踝在世界系的位置), 投影到机身 x 轴 (IMU yaw)。
用法: python decel_fall\odom_feet.py <fk 目录> <odom 目录> --t0 "MM-DD HH:MM:SS" [--dur 12] [--every 4]"""
import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bb_fk_replay as fkr  # noqa: E402
import bb_odom as od  # noqa: E402

F = od


def med(x):
    return float(np.median(x)) if len(x) else float("nan")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("fk")
    ap.add_argument("odom")
    ap.add_argument("--t0", required=True)
    ap.add_argument("--dur", type=float, default=12.0)
    ap.add_argument("--every", type=int, default=4)
    a = ap.parse_args()
    z = np.load(Path(a.fk) / "fk_frames.npz", allow_pickle=False)
    o = np.load(Path(a.odom) / "odom.npz", allow_pickle=False)
    names = json.loads(str(z["meta"]))["body_names"]
    wall = z["wall"].astype(np.float64)
    # fk 与 odom 各自去重, 帧数差 1–2: 按 wall 时间对上 (2 ms 以内), 对不上的帧 odom 侧取 NaN
    ow = o["wall"].astype(np.float64)
    oi = np.clip(np.searchsorted(ow, wall), 0, len(ow) - 1)
    oi2 = np.clip(oi - 1, 0, len(ow) - 1)
    pick = np.where(np.abs(ow[oi] - wall) <= np.abs(ow[oi2] - wall), oi, oi2)
    hit = np.abs(ow[pick] - wall) < 2e-3
    print("fk %d 帧, odom %d 帧, 按时间对上 %d 帧" % (len(wall), len(ow), int(hit.sum())))
    it, il, ir = names.index("trunk_base"), names.index("ankle_left"), names.index("ankle_right")
    pos = z["pos_bodies"].astype(np.float64)
    yaw = np.radians(z["yaw"].astype(np.float64))
    inc = np.full((len(wall), 2, 2), np.nan)                # [帧, 脚, xy]: 躯干相对这只脚的位移 (世界水平轴)
    for f, ib in enumerate((il, ir)):
        d = pos[1:, ib, :2] - pos[:-1, ib, :2]
        inc[1:, f] = -d
    fw = inc[:, :, 0] * np.cos(yaw)[:, None] + inc[:, :, 1] * np.sin(yaw)[:, None]
    lt = -inc[:, :, 0] * np.sin(yaw)[:, None] + inc[:, :, 1] * np.cos(yaw)[:, None]
    txl = np.einsum("tij,tj->ti", np.transpose(z["R"].astype(np.float64), (0, 2, 1)), pos[:, il] - pos[:, it])     # 躯干系踝位置
    txr = np.einsum("tij,tj->ti", np.transpose(z["R"].astype(np.float64), (0, 2, 1)), pos[:, ir] - pos[:, it])
    # odom 侧的量换成按 fk 帧对齐后的; 对不上的帧: 标记 NONE, 其余 NaN
    zrel, flag, ncom, okf, eff = o["zrel"][pick], o["flag"][pick], o["ncom"][pick], o["okf"][pick], o["eff"][pick]
    zrel, eff, okf = zrel.astype(np.float64), eff.astype(np.float64), okf.astype(bool)
    zrel[~hit], ncom[~hit], okf[~hit], eff[~hit] = np.nan, 0, False, np.nan
    flag = np.where(hit, flag, F.F_NONE)
    ostep = np.where(hit[:, None], o["step"][pick], np.nan)
    policy = z["policy"]
    year = time.localtime(float(wall[0])).tm_year
    t0 = fkr.parse_t(a.t0, year)
    k = np.where((wall >= t0) & (wall <= t0 + a.dur))[0]
    k = k[k >= 1]
    m = 1000.0
    print("窗口 %s 起 %.1f s, %d 帧 (策略 %s); 指令 vx 均值 %+.3f, wz 均值 %+.2f" % (
        time.strftime("%m-%d %H:%M:%S", time.localtime(t0)), a.dur, len(k), "/".join(sorted(set(policy[k]))), float(np.nanmean(eff[k, 0])), float(np.nanmean(eff[k, 2]))))
    print("  时间      策略  | 指令 vx  wz | 离地 L   R | 踝(躯干系) x: L     R | 每帧前移 (mm): 左脚   右脚  合并 | 标记")
    for j in k[:: a.every]:
        print("  %s %-5s | %+.2f %+.2f | %5.1f %5.1f | %+6.1f %+6.1f | %+6.2f %+6.2f %+6.2f | %s" % (
            time.strftime("%H:%M:%S", time.localtime(wall[j])) + (".%02d" % int(round(wall[j] * 100) % 100)), policy[j], eff[j, 0], eff[j, 2],
            m * zrel[j, 0], m * zrel[j, 1], m * txl[j, 0], m * txr[j, 0], m * fw[j, 0], m * fw[j, 1],
            m * (ostep[j, 0] * np.cos(yaw[j]) + ostep[j, 1] * np.sin(yaw[j])), "|".join(n for n, b in F.FLAG_NAMES if flag[j] & b)))
    seg_ok = (o["seg"][k] == o["seg"][k[0]])
    k = k[seg_ok]
    fin = np.isfinite(fw[k]).all(axis=1) & np.isfinite(zrel[k]).all(axis=1)
    k = k[fin]
    print("统计 (%d 帧, 单位 mm/帧, 正 = 躯干相对这只脚向前):" % len(k))
    both = okf[k, 0] & okf[k, 1]
    dif = np.abs(fw[k, 0] - fw[k, 1])
    print("  两只脚都能用 (各连续 3 帧触地) 的帧 %4.1f%% (%d)%s" % (100 * both.mean(), int(both.sum()), "" if not both.any() else
          ": 左脚 %+.2f  右脚 %+.2f  (中位)   |左−右| 中位 %.2f  p90 %.2f  >2 mm 占 %.0f%%  >8 mm 占 %.0f%%" % (
              m * med(fw[k[both], 0]), m * med(fw[k[both], 1]), m * med(dif[both]), m * np.percentile(dif[both], 90),
              100 * (dif[both] > 0.002).mean(), 100 * (dif[both] > 0.008).mean())))
    for f, nm in ((0, "左"), (1, "右")):
        low = (zrel[k, f] <= F.TOUCH) & (zrel[k, 1 - f] > 0.005)          # 这只脚触地、另一只离地 >5 mm: 干净的单脚支撑
        print("  %s脚踩住、另一只离地 >5 mm 的帧 %4.1f%% (%d): %s脚增量 中位 %+.2f  均值 %+.2f  正的占 %.0f%%  |  离地那只脚的增量 中位 %+.2f" % (
            nm, 100 * low.mean(), int(low.sum()), nm, m * med(fw[k[low], f]), m * float(np.mean(fw[k[low], f])) if low.any() else float("nan"),
            100 * (fw[k[low], f] > 0).mean() if low.any() else float("nan"), m * med(fw[k[low], 1 - f])))
    ground = (zrel[k] <= 0.005).all(axis=1)                                # 两只脚都在 5 mm 以内
    print("  两只脚都在地面 5 mm 以内的帧 %4.1f%%: 左 %+.2f  右 %+.2f  |左−右| 中位 %.2f" % (100 * ground.mean(), m * med(fw[k[ground], 0]), m * med(fw[k[ground], 1]), m * med(dif[ground])))
    print("  两只脚都离地 >1 mm 的帧 %4.1f%%" % (100 * (zrel[k] > F.TOUCH).all(axis=1).mean()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
