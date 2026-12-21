#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""FK 结果的逐桶时间线 (2026-12-21 写; 只读): 高度 / 倾角 / 姿态角 / 策略 / 支撑 body, 每桶一行。
为什么: 看一次动作 (翻滚、起身、坐下) 的高度和姿态怎么变, 比画图快, 也比 ev_timeline 多了高度和支撑点。
用法: python decel_fall\fk_timeline.py <fk_输出目录> --at "MM-DD HH:MM:SS" [--sec 6] [--bucket 0.25] [--after 0]"""
import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np

DEG = 180.0 / np.pi


def parse_t(s, year):
    for fmt in ("%m-%d %H:%M:%S.%f", "%H:%M:%S.%f", "%m-%d %H:%M:%S", "%H:%M:%S"):
        try:
            return time.mktime(time.strptime("%d %s" % (year, s), "%Y " + fmt))
        except ValueError:
            pass
    raise SystemExit("时间格式不对: %r" % s)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("dir")
    ap.add_argument("--at", required=True)
    ap.add_argument("--sec", type=float, default=6.0, help="触发时刻之前多少秒")
    ap.add_argument("--after", type=float, default=0.0, help="触发时刻之后多少秒")
    ap.add_argument("--bucket", type=float, default=0.25)
    a = ap.parse_args()
    z = np.load(Path(a.dir) / "fk_frames.npz", allow_pickle=False)
    meta = json.loads(str(z["meta"]))
    names = meta["body_names"]
    wall = z["wall"]
    t0 = parse_t(a.at, time.localtime(float(wall[0])).tm_year)
    sel = np.where((wall >= t0 - a.sec) & (wall <= t0 + a.after))[0]
    print("fk_frames: %s  桶 %.2f s;  h = 躯干离地高度 (运动学重建), 角度单位 °; pitch>0 = 头端朝下" % (Path(a.dir).name, a.bucket))
    print("  %-13s %-22s %6s %6s %7s %7s %7s  %s" % ("桶起点", "策略", "末倾角", "max倾角", "h中位", "h最小", "h最大", "支撑 body"))
    b0 = wall[sel[0]]
    for b in np.arange(b0, wall[sel[-1]] + 1e-6, a.bucket):
        m = (wall >= b) & (wall < b + a.bucket)
        if not m.any():
            continue
        pol = sorted(set(z["policy"][m]))
        sup = sorted({names[int(s)] for s in z["support_body"][m] if s >= 0})
        tilt = z["tilt_fk"][m]
        h = z["h"][m]
        print("  %-13s %-22s %6.1f %6.1f %7.1f %7.1f %7.1f  %s%s" % (
            time.strftime("%H:%M:%S", time.localtime(b)) + (".%02d" % (int(round(b * 100)) % 100)), "/".join(pol),
            float(np.nanmedian(tilt)) if np.isfinite(tilt).any() else float("nan"),
            float(np.nanmax(tilt)) if np.isfinite(tilt).any() else float("nan"),
            1000 * float(np.nanmedian(h)) if np.isfinite(h).any() else float("nan"),
            1000 * float(np.nanmin(h)) if np.isfinite(h).any() else float("nan"),
            1000 * float(np.nanmax(h)) if np.isfinite(h).any() else float("nan"), "/".join(s.replace("ankle_", "") for s in sup),
            "   ← 触发" if b <= t0 < b + a.bucket else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
