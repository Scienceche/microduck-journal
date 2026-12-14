#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""打印各候选 verdict JSON 里的环路探针逐变体结果 (只读, CPU): 链摔 / 接手摔 / 静站抖动。用法: python show_loop.py <存点> [<存点>…]"""
import json
import sys
from pathlib import Path

VD = Path(r"E:\duck_work\decel_fall\verdicts")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    for stem in sys.argv[1:]:
        p = VD / ("verdict_%s.json" % stem)
        if not p.is_file():
            print("%s: 没有 verdict" % stem)
            continue
        v = json.loads(p.read_text(encoding="utf-8"))
        for key, title in (("probe", "环路 7 变体"), ("probe_noise", "噪声维")):
            sec = v.get(key) or {}
            print("===== %s | %s (%s) =====" % (stem, title, sec.get("pass", sec.get("pass_white", "?"))))
            for name, r in (sec.get("rows") or {}).items():
                print("  %-36s 链摔 %-16s 接手 %-16s 抖动 max %.2f" % (
                    name, "/".join("%.1f" % x for x in r.get("chain_fell", [])), "/".join("%.1f" % x for x in r.get("cap_fell", [])),
                    max(r.get("chatter_dstd") or [0])))


if __name__ == "__main__":
    main()
