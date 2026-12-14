#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""核对 (2026-12-14 23:40; 只读): 历史黑匣子上, handover_real 的 19 次"交接后 1.5 s 内栽"和早先 hoc.handovers() 的 104 次 / 13 次 >30° 差在哪。
逐条对时间 (0.1 s 内算同一个交接), 打印: 两边都有的 / 只在 handover_real 里的 / 只在 hoc 里的, 以及只在一边的那些交接后面还剩几帧记录。"""
import json
import sys
from pathlib import Path

DF = Path(r"E:\duck_work\decel_fall")
sys.path.insert(0, str(DF))
sys.stdout.reconfigure(encoding="utf-8")
import handover_openloop_cand as hoc  # noqa: E402

hs = hoc.handovers()
mine = json.loads((DF / "handover_real_legacy.json").read_text(encoding="utf-8"))["rows"]
hoc_t = sorted(h["fs"][h["i"]]["wall"] for h in hs)
hoc_lurch = sorted(h["fs"][h["i"]]["wall"] for h in hs if h["cls"] == "减速摔")
print("hoc: 交接 %d 次, 其中减速摔 %d 次; handover_real: %d 次, 其中 1.5 s 内 >30° %d 次" % (
    len(hs), len(hoc_lurch), len(mine), sum(1 for r in mine if r["max_tilt"] is not None and r["max_tilt"] > 30)))


def near(t, ts, tol=0.1):
    return any(abs(t - x) <= tol for x in ts)


both = [r for r in mine if near(r["wall"], hoc_t)]
only_m = [r for r in mine if not near(r["wall"], hoc_t)]
only_h = [t for t in hoc_t if not near(t, [r["wall"] for r in mine])]
print("两边都有 %d 次; 只在 handover_real 里 %d 次; 只在 hoc 里 %d 次" % (len(both), len(only_m), len(only_h)))
ml = [r for r in mine if r["max_tilt"] is not None and r["max_tilt"] > 30]
print("\nhandover_real 里栽的 %d 次:" % len(ml))
for r in ml:
    print("  %s  hoc 里有这个交接: %-5s  窗口 %.2f s %s  最大倾角 %.0f°  交接那一拍倾角 %.0f°" % (
        r["t_handover"], "是" if near(r["wall"], hoc_t) else "否", r["win_s"], "(记录断开)" if not r["full"] else "", r["max_tilt"], r["tilt_h"] or -1))
print("\n只在 handover_real 里、且没栽的 %d 次:" % len([r for r in only_m if not (r["max_tilt"] or 0) > 30]))
for r in [r for r in only_m if not (r["max_tilt"] or 0) > 30][:12]:
    print("  %s  推了 %.1f s  窗口 %.2f s  最大倾角 %.0f°  %s" % (r["t_handover"], r["push_s"], r["win_s"], r["max_tilt"] or -1, "(记录断开)" if not r["full"] else ""))
print("\n只在 hoc 里的交接 (时刻 / 类别):")
import time  # noqa: E402
for t in only_h:
    c = [h["cls"] for h in hs if abs(h["fs"][h["i"]]["wall"] - t) <= 0.01]
    print("  %s  %s" % (time.strftime("%H:%M:%S", time.localtime(t)), c))
