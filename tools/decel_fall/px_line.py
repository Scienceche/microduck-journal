#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""小工具 (2026-12-22): 打印图片上一行 (或一列) 的像素值, 用来给“发灰 / 半透明”这类肉眼判断找数值证据。
用法: python decel_fall\px_line.py <图> <x0> <y0> <x1> <y1> [--step N]   (x0==x1 或 y0==y1 之一)"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    im = np.asarray(Image.open(sys.argv[1]).convert("RGB"))
    x0, y0, x1, y1 = map(int, sys.argv[2:6])
    step = int(sys.argv[sys.argv.index("--step") + 1]) if "--step" in sys.argv else 1
    if y0 == y1:
        print("行 y=%d, x %d…%d:" % (y0, x0, x1))
        for x in range(x0, x1 + 1, step):
            print("  x=%3d  %s" % (x, tuple(int(v) for v in im[y0, x])))
    else:
        print("列 x=%d, y %d…%d:" % (x0, y0, y1))
        for y in range(y0, y1 + 1, step):
            print("  y=%3d  %s" % (y, tuple(int(v) for v in im[y, x0])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
