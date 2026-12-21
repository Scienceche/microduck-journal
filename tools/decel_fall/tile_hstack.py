#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""小工具 (2026-12-22): 把几张同样大小的图横向拼成一张 (比较用)。
用法: python decel_fall\tile_hstack.py <输出.png> <图1> <图2> ..."""
import sys
from pathlib import Path

from PIL import Image


def main():
    out, srcs = sys.argv[1], sys.argv[2:]
    ims = [Image.open(s) for s in srcs]
    h = max(im.height for im in ims)
    res = Image.new("RGB", (sum(im.width for im in ims) + 8 * (len(ims) - 1), h), (255, 0, 255))
    x = 0
    for im in ims:
        res.paste(im, (x, 0))
        x += im.width + 8
    res.save(out)
    print("已写出 %s %s" % (out, res.size))
    return 0


if __name__ == "__main__":
    sys.exit(main())
