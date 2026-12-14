#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""真机 104 次松杆交接上比较几种倾角闸门 (只读, CPU): 挡掉几次摔 / 放过去几次摔 / 放过去多少没摔的。

背景 (2026-12-14 09:38): release_probe.py 在仿真里发现摇杆回中后 walk 网络带着零指令会稳定地侧倾 3.8° 左右 ——
  v3 的"两面都 ≤3°"闸门会把 92–95% 的松杆挡到 250 拍兜底。真机行驶中侧倾本来就有 45% 的帧超过 3° (walk_lean_stats.py)。
  这里看: 只管前倾、或侧倾放宽到 6–8°, 在真机 104 次交接上还挡不挡得住摔。
"""
import sys

import numpy as np

import handover_openloop_cand as hoc


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    hs = hoc.handovers()
    f = np.array([h["tilt_fwd"] for h in hs])
    l = np.array([h["tilt_lat"] for h in hs])
    fell = np.array([h["cls"] == "减速摔" for h in hs])
    print("交接 %d 次, 摔 %d 次。前倾 p5/50/95 = %s; 侧倾 p5/50/95 = %s" % (
        len(hs), int(fell.sum()), np.round(np.percentile(f, [5, 50, 95]), 1), np.round(np.percentile(l, [5, 50, 95]), 1)))
    print("%-30s | %-14s | %-14s | %s" % ("闸门 (放行条件)", "挡掉 摔/全部", "放过 摔/没摔", "放过去的摔率"))
    gates = [
        ("无 (旧规则)", np.ones(len(hs), bool)),
        ("|前倾|<=3 且 |侧倾|<=3 (v3)", (np.abs(f) <= 3) & (np.abs(l) <= 3)),
        ("前倾<=3 (只管往前)", f <= 3),
        ("前倾<=3 且 |侧倾|<=6", (f <= 3) & (np.abs(l) <= 6)),
        ("前倾<=3 且 |侧倾|<=8", (f <= 3) & (np.abs(l) <= 8)),
        ("前倾<=2 且 |侧倾|<=6", (f <= 2) & (np.abs(l) <= 6)),
        ("前倾<=4 且 |侧倾|<=6", (f <= 4) & (np.abs(l) <= 6)),
        ("|侧倾|<=6 (只管侧倾)", np.abs(l) <= 6),
    ]
    for name, ok in gates:
        blocked_falls = int((fell & ~ok).sum())
        blocked_all = int((~ok).sum())
        passed_falls = int((fell & ok).sum())
        passed_nofall = int(((~fell) & ok).sum())
        print("%-30s | %-14s | %-14s | %.1f%%" % (
            name, "%d/%d" % (blocked_falls, blocked_all), "%d/%d" % (passed_falls, passed_nofall),
            100 * passed_falls / max(1, int(ok.sum()))))
    print("摔的 8 次: 前倾 / 侧倾 =", [(round(a, 1), round(b, 1)) for a, b, fl in zip(f, l, fell) if fl])


if __name__ == "__main__":
    main()
