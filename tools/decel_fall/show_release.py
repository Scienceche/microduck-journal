#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""打印 release_probe.json 里松杆后各拍的 前倾 / 侧倾 / 腿动作 分布 (只读, CPU)。"""
import json
import sys
from pathlib import Path

P = Path(r"E:\duck_work\decel_fall\release_probe.json")


def q3(s):
    return "/".join(s.split("/")[i] for i in (0, 2, 4))


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    j = json.loads(P.read_text(encoding="utf-8"))
    for k in ("vx0.40", "vx0.20"):
        r = j[k]
        print(k, "松杆那一拍 侧倾 p5/25/50/75/95", r["pre"]["lat"], "| 前倾", r["pre"]["fwd"])
        for t, a in r["at"].items():
            print("  拍 %-4s 站直 %5.1f%%  前倾 p5/50/95 %-22s 侧倾 p5/50/95 %-22s 腿 p5/50/95 %s" % (
                t, a["upright_pct"], q3(a["fwd_deg"]), q3(a["lat_deg"]), q3(a["leg"])))


if __name__ == "__main__":
    main()
