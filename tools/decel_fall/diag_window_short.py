#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""诊断 (2026-12-14 23:50; 只读): handover_real 第三版在历史数据上有 12 次交接"窗口短、但既不是记录断开也不是被下一次交接截断"
—— 看其中一次 (22:08:42) 的结局窗口到底为什么停了: 打印 h、e、e 处帧与前一帧的时间差、h_next。"""
import sys
import time
from pathlib import Path

DF = Path(r"E:\duck_work\decel_fall")
sys.path.insert(0, str(DF))
sys.stdout.reconfigure(encoding="utf-8")
import handover_real as hr  # noqa: E402

fs = hr.load([DF / "raw"])
n = len(fs)
hms = lambda t: time.strftime("%H:%M:%S", time.localtime(t)) + ".%03d" % int((t % 1) * 1000)  # noqa: E731
drv = [str(f.get("policy")) == "walk" for f in fs]
rows = hr.json.loads((DF / "handover_real_legacy.json").read_text(encoding="utf-8"))["rows"]
for r in rows:
    if not r["full"] and not r["cut_by_gap"] and not r["cut_by_next"]:
        h = min(range(n), key=lambda i: abs(fs[i]["wall"] - r["wall"]))
        print("\n交接 %s  窗口 %.2f s  最大倾角 %.0f°" % (r["t_handover"], r["win_s"], r["max_tilt"] or -1))
        for x in range(h - 2, h + 40):
            if x >= n:
                print("   到记录末尾 n=%d" % n)
                break
            print("   %s %-12s 倾角 %5s  与前一帧间隔 %.3f s" % (
                hms(fs[x]["wall"]), str(fs[x].get("policy"))[:12], fs[x].get("tilt"), fs[x]["wall"] - fs[x - 1]["wall"] if x else 0))
            if fs[x]["wall"] - fs[h]["wall"] > 1.6:
                break
        break
