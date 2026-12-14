#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""只读: 打印 verdict JSON 的结构 (各节有哪些键、各节行名), 用来核对 show_loop_table.py 的取数。用法: python show_verdict_keys.py <存点> [...]"""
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
        print("===== %s  顶层键: %s" % (stem, [k for k in v.keys()]))
        for sec in ("probe", "probe_noise"):
            s = v.get(sec)
            if not isinstance(s, dict):
                print("  %s: %r" % (sec, s))
                continue
            print("  %s: 键 %s" % (sec, [k for k in s.keys() if k != "rows"]))
            for name, r in (s.get("rows") or {}).items():
                print("     %-44s %s" % (name, {k: (x if not isinstance(x, list) else "/".join("%.1f" % a for a in x)) for k, x in r.items() if k != "name"}))


if __name__ == "__main__":
    main()
