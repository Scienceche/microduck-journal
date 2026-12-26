#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""探针 (2026-12-25, 只读): 摇杆没反应排查 —— 在黑匣子事件文件里找出每一段“摇杆指令不为零”的时间 (50 Hz 全分辨率),
   看这段里策略是什么、多久切到 walk、还是始终没切。用来回答“指令到了 robotd, 为什么不走”。
   一段 = |cmd| ≥ --thr 的连续帧 (允许 ≤ --gap 秒的空洞, 死区边缘会抖); 段前后各留 --pad 秒的上下文。
用法: python decel_fall\bb_cmd_runs.py <事件目录> [--thr 0.05] [--gap 0.1] [--pad 1.0] [--all]
      默认只列“没切成 walk 的段”和前面 3 段对照; --all 全列"""
import glob
import gzip
import json
import sys
import time
from pathlib import Path

import numpy as np


def hms(w):
    return time.strftime("%H:%M:%S", time.localtime(w)) + ".%02d" % int((w % 1) * 100)


def compress(pol):
    """策略序列压成 'stand 0.12s > walk 1.30s > stand'。"""
    out, cur, n = [], pol[0], 1
    for p in pol[1:]:
        if p == cur:
            n += 1
        else:
            out.append((cur, n))
            cur, n = p, 1
    out.append((cur, n))
    return " > ".join("%s %.2fs" % (p, k / 50.0) for p, k in out)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    a = sys.argv[1:]
    thr = float(a[a.index("--thr") + 1]) if "--thr" in a else 0.05
    gap = float(a[a.index("--gap") + 1]) if "--gap" in a else 0.1
    pad = float(a[a.index("--pad") + 1]) if "--pad" in a else 1.0
    allr = "--all" in a
    rows = {}
    for f in sorted(glob.glob(str(Path(a[0]) / "ev_*.json.gz"))):
        try:
            fr = json.load(gzip.open(f, "rt", encoding="utf-8")).get("frames", [])
        except Exception:
            continue
        for x in fr:
            rows[round(x["wall"], 3)] = x                     # 同一时刻多份文件都有 → 去重
    fr = [rows[k] for k in sorted(rows)]
    print("合并后 %d 帧, 覆盖 %s–%s (中间有空档)" % (len(fr), hms(fr[0]["wall"]), hms(fr[-1]["wall"])))
    v = np.array([x.get("d", {}).get("cmd") or [0, 0, 0] for x in fr], dtype=float)
    mag = np.linalg.norm(v[:, :2], axis=1) + np.abs(v[:, 2]) * 0.2      # 平移模长 + 一点转向权重
    t = np.array([x["wall"] for x in fr])
    pol = [x.get("policy") for x in fr]
    on = mag >= thr
    i, n, k = 0, len(fr), 0
    runs = []
    while i < n:
        if not on[i]:
            i += 1
            continue
        j = i
        while j + 1 < n and (on[j + 1] or (t[j + 1] - t[j] <= gap and on[j + 1:j + 8].any())):
            j += 1
        runs.append((i, j))
        i = j + 1
    print("共 %d 段指令不为零 (阈值 %.2f):" % (len(runs), thr))
    print("  #   起                止          时长   |v|均值/最大   vx均   vy均   vyaw均   段内策略 (含前 %.0f s 上下文)" % pad)
    shown = 0
    for r, (i, j) in enumerate(runs):
        dur = t[j] - t[i] + 0.02
        seg_pol = pol[i:j + 1]
        walked = "walk" in seg_pol
        first = next((q for q, p in enumerate(seg_pol) if p == "walk"), None)
        lo = max(0, i - int(pad * 50))
        if not walked or allr or r < 3 or r >= len(runs) - 3:
            shown += 1
            print("  %-3d %s  %s  %5.2fs   %.2f / %.2f   %+.2f  %+.2f   %+.2f    %s%s" % (
                r, hms(t[i]), hms(t[j]), dur, mag[i:j + 1].mean(), mag[i:j + 1].max(), v[i:j + 1, 0].mean(), v[i:j + 1, 1].mean(), v[i:j + 1, 2].mean(),
                compress(pol[lo:j + 1]), "" if walked else "   ← 没走", ))
    if not allr:
        print("  (其余 %d 段都切到了 walk, 没逐条列)" % (len(runs) - shown))


if __name__ == "__main__":
    sys.exit(main())
