#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""真机行走时的躯干倾角分布 (2026-12-14, 只读, CPU): 给 release_probe.py 的仿真结果找真机对照。

release_probe.py (仿真, 在役走线复合体): 摇杆回中后 walk 网络带着零指令, 停下来但躯干稳定地偏向一侧 —— 侧倾 中位 +3.7–3.8° (p5 2.7, p95 4.8),
  前倾回到 +0.6°; "两面都 ≤3°" 只占 5–8% → 固件 v3 的倾角闸门 (两面 3°) 在仿真里 92–95% 的松杆要等满 250 拍兜底。
真机这里能对的是"行驶中"的倾角 (黑匣子 policy=="walk" 的帧): 行驶时侧倾是不是也偏一侧? 松杆前 0.5 s 呢?
真机"回中后 walk 带零指令"的稳态没有数据 (旧固件回中当拍就切 stand) —— 只能上机量。
"""
import gzip
import json
import sys
from pathlib import Path

import numpy as np

RAW = Path(r"E:\duck_work\decel_fall\raw")
SKILLS = ("roulad", "kick", "ground", "sit", "pick", "spin", "swizzle", "crouch")


def ok(f):
    return f.get("gx") is not None and f.get("gy") is not None and f.get("fallen") in (False, None)


def deg(x):
    return np.degrees(np.arcsin(np.clip(np.asarray(x, dtype=np.float64), -1, 1)))


def q(x, ps=(5, 25, 50, 75, 95)):
    return " ".join("p%d %+.1f" % (p, v) for p, v in zip(ps, np.percentile(x, ps)))


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    drv_f, drv_l, pre_f, pre_l, long_f, long_l = [], [], [], [], [], []
    evs = {}
    for p in sorted(RAW.glob("ev_*.json.gz")):
        fs = json.loads(gzip.open(p, "rb").read().decode("utf-8"))["frames"]
        run = []
        for i, f in enumerate(fs):
            pol = str(f.get("policy") or "")
            walking = pol == "walk" and ok(f) and not any(s in pol for s in SKILLS)
            if walking:
                run.append(i)
                drv_f.append(f["gx"])
                drv_l.append(f["gy"])
                evs.setdefault(p.name, [0, 0])[0] += 1
                # 行驶了 ≥3 s 之后的帧 (起步过渡过去)
                if len(run) >= 50:
                    long_f.append(f["gx"])
                    long_l.append(f["gy"])
            else:
                run = []
            if pol == "stand" and i >= 1 and fs[i - 1].get("policy") == "walk":
                # 松杆前 0.5 s (10 帧) 的 walk 帧
                for m in range(max(0, i - 10), i):
                    if ok(fs[m]):
                        pre_f.append(fs[m]["gx"])
                        pre_l.append(fs[m]["gy"])
                evs.setdefault(p.name, [0, 0])[1] += 1
    print("真机行驶中 (policy==walk) 帧数 %d, 约 %.1f 分钟" % (len(drv_f), len(drv_f) * 0.06 / 60))
    print("  前倾°: %s   (均值 %+.1f)" % (q(deg(drv_f)), deg(drv_f).mean()))
    print("  侧倾°: %s   (均值 %+.1f)" % (q(deg(drv_l)), deg(drv_l).mean()))
    print("  其中行驶 ≥3 s 后 (%d 帧): 前倾 %s | 侧倾 %s" % (len(long_f), q(deg(long_f)), q(deg(long_l))))
    print("  |前倾|>3° 占 %.0f%%, |侧倾|>3° 占 %.0f%%, 两面都 ≤3° 占 %.0f%%; |侧倾|>6° 占 %.0f%%" % (
        100 * (np.abs(deg(drv_f)) > 3).mean(), 100 * (np.abs(deg(drv_l)) > 3).mean(),
        100 * ((np.abs(deg(drv_f)) <= 3) & (np.abs(deg(drv_l)) <= 3)).mean(), 100 * (np.abs(deg(drv_l)) > 6).mean()))
    print("松杆前 0.5 s 的 walk 帧 (%d 帧): 前倾 %s | 侧倾 %s" % (len(pre_f), q(deg(pre_f)), q(deg(pre_l))))
    print("松杆前最后一帧 (%d 次): 前倾 %s | 侧倾 %s" % (len(pre_f) // 10 if pre_f else 0, "", ""))
    # 每个事件文件里行驶段侧倾的中位 (看是不是总偏向同一侧)
    meds = []
    for p in sorted(RAW.glob("ev_*.json.gz")):
        fs = json.loads(gzip.open(p, "rb").read().decode("utf-8"))["frames"]
        g = [f["gy"] for f in fs if f.get("policy") == "walk" and ok(f)]
        if len(g) >= 100:
            meds.append((p.name[3:18], round(float(np.degrees(np.arcsin(np.clip(np.median(g), -1, 1)))), 1), len(g)))
    print("各事件文件 行驶段侧倾中位 (≥100 帧):", meds)


if __name__ == "__main__":
    main()
