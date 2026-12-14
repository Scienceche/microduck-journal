#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 verdicts/verdict_*.json 的环路主表 + 噪声维表并排打印 (只读, 2026-12-14)。

用法: python show_verdicts.py [名字片段...]   (不给 = 全部)
"""
import json
import sys
from pathlib import Path

VD = Path(r"E:\duck_work\decel_fall\verdicts")


def main():
    pats = sys.argv[1:]
    for p in sorted(VD.glob("verdict_*.json")):
        stem = p.stem[len("verdict_"):]
        if pats and not any(x in stem for x in pats):
            continue
        v = json.loads(p.read_text(encoding="utf-8"))
        pr, n = v.get("probe") or {}, v.get("probe_noise") or {}
        print("=" * 108)
        print("%s  verdict=%s  ts=%s" % (stem, v.get("verdict"), v.get("timestamp")))
        print("  环路主表 (%d/7)            链摔pct       接手pct      静站抖动std      倾角" % pr.get("n_variants", 0))
        for name, r in (pr.get("rows") or {}).items():
            print("    %-26s %-12s %-12s %-16s %s" % (name[:26], r.get("chain_fell"), r.get("cap_fell"),
                                                   r.get("chatter") if not isinstance(r.get("chatter"), list) else "%.2f-%.2f" % (min(r["chatter"]), max(r["chatter"])),
                                                   r.get("tilt") if not isinstance(r.get("tilt"), list) else "%.1f" % max(r["tilt"])))
        print("  噪声维 (%s/6) pass=%s white=%s  链摔max %s 接手max %s 抖动max %s" % (
            n.get("n_variants"), n.get("pass_"), n.get("pass_white"), n.get("chain_max_pct"), n.get("cap_max_pct"), n.get("chatter_max")))
        for name, r in (n.get("rows") or {}).items():
            print("    %-34s 链摔%-12s 接手%-12s 抖动%-12s 倾角%s" % (name[:34], r.get("chain_fell"), r.get("cap_fell"), r.get("chatter"), r.get("tilt")))
        if v.get("replay"):
            r = v["replay"]
            print("  回放: %s" % {k: r.get(k) for k in ("file", "fall_decel_pct", "fall_skill_pct", "fall_nofall_pct", "pass_")})
        if v.get("getup"):
            print("  起身: %s" % {k: (x.get("getup_success_pct"), x.get("stand_end_pct"), x.get("pass_")) for k, x in v["getup"].items()})


if __name__ == "__main__":
    main()
