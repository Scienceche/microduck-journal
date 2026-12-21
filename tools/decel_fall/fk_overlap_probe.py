#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""探针 (2026-12-21; 只读): 事件文件之间的时间重叠是怎么发生的, 单个文件内部帧间隔是否规整。
为什么: fk_rate_probe.py 发现合并后的时间线里 6–15% 的帧间隔小于 15 ms, 而这些“相邻帧”的关节角能差 0.07–1.3 rad
      (舵机 1.5 ms 动不了这么多) —— 说明不同文件对同一拍的 wall 时间戳并不一致到毫秒。里程计不能在这种交错重复的帧上积分。
用法: python decel_fall\fk_overlap_probe.py <黑匣子事件目录>"""
import glob
import gzip
import json
import re
import sys
from pathlib import Path

import numpy as np

NAME = re.compile(r"ev_(\d{8})-(\d{6})_(\d+)_(\w+)\.json\.gz$")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    files = sorted(glob.glob(str(Path(sys.argv[1]) / "*.json.gz")))
    rows = []
    for fn in files:
        j = json.loads(gzip.open(fn, "rb").read().decode("utf-8"))
        fr = j.get("frames") or []
        w = np.array([f["wall"] for f in fr if f.get("wall") is not None], dtype=np.float64)
        dt = np.diff(w)
        m = NAME.search(fn)
        rows.append(dict(fn=Path(fn).name, trig=m.group(2) if m else "?", typ=m.group(4) if m else "?", n=len(fr),
                         w0=w[0] if len(w) else np.nan, w1=w[-1] if len(w) else np.nan, span=(w[-1] - w[0]) if len(w) > 1 else np.nan,
                         dmed=np.median(dt) if len(dt) else np.nan, dmin=dt.min() if len(dt) else np.nan, dmax=dt.max() if len(dt) else np.nan,
                         keys=sorted(k for k in j.keys() if k != "frames")))
    if rows:
        print("顶层键 (第一个文件):", rows[0]["keys"])
    print("文件数 %d; 文件内帧间隔中位数分布: %s" % (len(rows), sorted({round(r["dmed"], 4) for r in rows if np.isfinite(r["dmed"])})[:8]))
    print("文件内最大帧间隔 >0.1 s 的文件: %d 个" % sum(1 for r in rows if r["dmax"] > 0.1))
    print("单文件跨度 (首帧到末帧): 中位 %.1f s, 最小 %.1f s, 最大 %.1f s" % (np.nanmedian([r["span"] for r in rows]), np.nanmin([r["span"] for r in rows]), np.nanmax([r["span"] for r in rows])))
    # 相邻文件 (按触发时间) 的重叠时长
    rows.sort(key=lambda r: r["w1"])
    ov = []
    for a, b in zip(rows, rows[1:]):
        ov.append(a["w1"] - b["w0"])
    print("相邻文件重叠时长: 中位 %.1f s, 最小 %.1f s, 最大 %.1f s; 重叠 >0 的占 %d/%d" % (np.median(ov), np.min(ov), np.max(ov), sum(1 for o in ov if o > 0), len(ov)))
    print("前 6 个文件:")
    for r in rows[:6]:
        print("  %-36s 帧 %4d  跨 %5.1f s  帧间隔中位 %.4f 最小 %.4f 最大 %.3f" % (r["fn"], r["n"], r["span"], r["dmed"], r["dmin"], r["dmax"]))


if __name__ == "__main__":
    sys.exit(main())
