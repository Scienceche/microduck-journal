#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""只读 (2026-12-14 23:59): 按这一推的时长分箱看栽率 —— 历史黑匣子 (handover_real_legacy.json) 与今晚 s1 (…_s1_oldrule.json)。
来由: 两份数据里"栽的"那一组推杆时长的中位都明显短 (0.92 s / 0.75 s 对 2.44 s / 1.92 s)。
箱界先看分布再定 (判据先校准): 打印推杆时长的分位, 再按 1 s / 2 s 分箱。"""
import json
import sys
from pathlib import Path

import numpy as np

DF = Path(r"E:\duck_work\decel_fall")
sys.stdout.reconfigure(encoding="utf-8")


def lur(r):
    return r["max_tilt"] is not None and r["max_tilt"] > 30


for tag, name in (("legacy", "历史黑匣子 12-13"), ("s1_oldrule", "今晚 s1 (现役固件, 低电量)")):
    rows = json.loads((DF / ("handover_real_%s.json" % tag)).read_text(encoding="utf-8"))["rows"]
    ps = np.array([r["push_s"] for r in rows])
    print("\n== %s: %d 次 ==" % (name, len(rows)))
    print("推杆时长分位 p10 / p25 / p50 / p75 / p90: %.2f / %.2f / %.2f / %.2f / %.2f s" % tuple(np.percentile(ps, [10, 25, 50, 75, 90])))
    for lo, hi in ((0, 0.8), (0.8, 1.2), (1.2, 2.0), (2.0, 99)):
        g = [r for r in rows if lo <= r["push_s"] < hi]
        if g:
            print("   推了 %4s–%-4s s: %3d 次  栽 %d (%4.0f%%)  交接那一拍前倾中位 %5.1f°  腿动作中位 %.2f%s" % (
                lo, hi if hi < 99 else "∞", len(g), sum(lur(r) for r in g), 100.0 * sum(lur(r) for r in g) / len(g),
                np.median([r["fwd"] for r in g]), np.median([r["leg_amp"] for r in g]),
                ("  腿速rms中位 %.2f" % np.median([r["v_rms"] for r in g])) if g[0].get("v_rms") is not None else ""))
    # 交接那一拍的前倾
    for lo, hi in ((-99, 0), (0, 3), (3, 99)):
        g = [r for r in rows if lo <= r["fwd"] < hi]
        if g:
            print("   交接那一拍前倾 %4s–%-4s°: %3d 次  栽 %d (%4.0f%%)" % (lo, hi, len(g), sum(lur(r) for r in g), 100.0 * sum(lur(r) for r in g) / len(g)))
    for lo, hi in ((0, 0.3), (0.3, 0.4), (0.4, 0.5), (0.5, 99)):
        g = [r for r in rows if lo <= r["leg_amp"] < hi]
        if g:
            print("   交接前一拍腿动作 %3.1f–%-3.1f  : %3d 次  栽 %d (%4.0f%%)" % (lo, hi, len(g), sum(lur(r) for r in g), 100.0 * sum(lur(r) for r in g) / len(g)))
