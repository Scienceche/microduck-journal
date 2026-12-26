#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""探针 (2026-12-25, 只读): 摇杆没反应排查 —— 对比“请求的指令”和“策略实际拿到的指令”。
   黑匣子 d.cmd = robot.state 的 move.requested (padd 发来、原样存下的); d.eff = move.applied (经过 deadman 门控 + 平滑之后,
   真正喂给策略的)。按 robotd 源码: deadman 超时 / limp-fall / body-pose 激活 都会让 eff 归零或强制站立网络。
   用法: python decel_fall\bb_cmd_eff.py <事件目录> [--thr 0.05] [--from HH:MM:SS] [--to HH:MM:SS] [--every 1]
        不给 --from/--to: 对每一段 cmd 不为零的段汇总 eff; 给了: 逐帧打印"""
import glob
import gzip
import json
import sys
import time
from pathlib import Path

import numpy as np


def hms(w):
    return time.strftime("%H:%M:%S", time.localtime(w)) + ".%02d" % int((w % 1) * 100)


def to_wall(hms_str, ref):
    """把 HH:MM:SS 换成与参考帧同一天的 epoch 秒。"""
    base = time.localtime(ref)
    h, m, s = (float(x) for x in hms_str.split(":"))
    return time.mktime((base.tm_year, base.tm_mon, base.tm_mday, 0, 0, 0, 0, 0, -1)) + h * 3600 + m * 60 + s


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    a = sys.argv[1:]
    thr = float(a[a.index("--thr") + 1]) if "--thr" in a else 0.05
    every = int(a[a.index("--every") + 1]) if "--every" in a else 1
    rows = {}
    for f in sorted(glob.glob(str(Path(a[0]) / "ev_*.json.gz"))):
        try:
            fr = json.load(gzip.open(f, "rt", encoding="utf-8")).get("frames", [])
        except Exception:
            continue
        for x in fr:
            rows[round(x["wall"], 3)] = x
    fr = [rows[k] for k in sorted(rows)]
    cmd = np.array([x.get("d", {}).get("cmd") or [0, 0, 0] for x in fr], dtype=float)
    eff = np.array([x.get("d", {}).get("eff") or [0, 0, 0] for x in fr], dtype=float)
    t = np.array([x["wall"] for x in fr])
    pol = [x.get("policy") for x in fr]
    print("合并后 %d 帧, 覆盖 %s–%s; eff 全零的帧 %d, cmd 不为零的帧 %d, 其中 eff 全零 %d" % (
        len(fr), hms(t[0]), hms(t[-1]), int((np.abs(eff).sum(1) < 1e-6).sum()), int((np.abs(cmd).sum(1) >= thr).sum()),
        int(((np.abs(cmd).sum(1) >= thr) & (np.abs(eff).sum(1) < 1e-6)).sum())))
    if "--from" in a:
        lo = to_wall(a[a.index("--from") + 1], t[0]) if ":" in a[a.index("--from") + 1] else float(a[a.index("--from") + 1])
        hi = to_wall(a[a.index("--to") + 1], t[0]) if "--to" in a else t[-1]
        if hi < lo:
            hi += 86400
        k = [i for i in range(len(fr)) if lo <= t[i] <= hi][::every]
        print("  墙钟         策略          mode       tilt   V_min  fall  | cmd (请求)            | eff (实际)             loop")
        for i in k:
            d = fr[i].get("d", {})
            print("  %s  %-11s  %-9s  %5.1f  %s  %-5s  | %+.2f %+.2f %+.2f  | %+.2f %+.2f %+.2f  | %s" % (
                hms(t[i]), pol[i], fr[i].get("mode"), fr[i].get("tilt") or 0, fr[i].get("V_min"), fr[i].get("fallen"),
                cmd[i, 0], cmd[i, 1], cmd[i, 2], eff[i, 0], eff[i, 1], eff[i, 2], d.get("loop")))
        return 0
    on = np.abs(cmd).sum(1) >= thr
    i, n = 0, len(on)
    r = 0
    print("  #   起                止          时长   |cmd|均/最大   |eff|均/最大   eff全零帧  eff≠cmd 最大差  段内策略")
    while i < n:
        if not on[i]:
            i += 1
            continue
        j = i
        while j + 1 < n and t[j + 1] - t[j] <= 0.1 and on[i:j + 9].any() and (on[j + 1] or on[j + 2:j + 9].any()):
            j += 1
        cm, ef = np.linalg.norm(cmd[i:j + 1, :2], axis=1), np.linalg.norm(eff[i:j + 1, :2], axis=1)
        zero = int((np.abs(eff[i:j + 1]).sum(1) < 1e-6).sum())
        diff = np.abs(cmd[i:j + 1] - eff[i:j + 1]).max()
        seq, cur, k = [], pol[i], 1
        for p in pol[i + 1:j + 1]:
            if p == cur:
                k += 1
            else:
                seq.append("%s %.2fs" % (cur, k / 50.0))
                cur, k = p, 1
        seq.append("%s" % cur)
        print("  %-3d %s  %s  %5.2fs   %.2f / %.2f    %.2f / %.2f    %4d/%-4d   %.3f          %s%s" % (
            r, hms(t[i]), hms(t[j]), t[j] - t[i] + 0.02, cm.mean(), cm.max(), ef.mean(), ef.max(), zero, j - i + 1, diff,
            " > ".join(seq), "" if "walk" in pol[i:j + 1] else "   ← 没走"))
        r += 1
        i = j + 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
