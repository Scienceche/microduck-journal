#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""探针 (2026-12-25): 打印黑匣子事件文件的结构 (顶层键、一帧的键和样例), 给后面的摇杆排查用。只读。
用法: python decel_fall\bb_schema_probe.py <事件 json.gz>"""
import gzip
import json
import sys
from pathlib import Path


def show(v, depth=0, maxdepth=2):
    pad = "  " * depth
    if isinstance(v, dict):
        for k, x in list(v.items())[:40]:
            if isinstance(x, (dict, list)) and depth < maxdepth:
                print("%s%s: %s(len %d)" % (pad, k, type(x).__name__, len(x)))
                show(x, depth + 1, maxdepth)
            else:
                s = repr(x)
                print("%s%s = %s" % (pad, k, s[:110]))
    elif isinstance(v, list):
        if v and isinstance(v[0], (dict, list)) and depth < maxdepth:
            print("%s[0]:" % pad)
            show(v[0], depth + 1, maxdepth)
        else:
            print("%s%s" % (pad, repr(v)[:110]))


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    d = json.load(gzip.open(sys.argv[1], "rt", encoding="utf-8"))
    print("顶层类型:", type(d).__name__)
    show(d, 0, 2)
    return 0


if __name__ == "__main__":
    sys.exit(main())
