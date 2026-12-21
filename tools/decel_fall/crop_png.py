#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""小工具 (2026-12-22): 从大图里裁一块放大存出来, 方便自己看细节 (条带图 1920 px 宽直接看会被缩小)。
用法: python decel_fall\crop_png.py <源图> <x0> <y0> <x1> <y1> <放大倍数> <输出.png>"""
import sys
from pathlib import Path

from PIL import Image


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    src, x0, y0, x1, y1, k, out = sys.argv[1], *map(int, sys.argv[2:7]), sys.argv[7]
    im = Image.open(src).crop((x0, y0, x1, y1))
    im = im.resize((int(im.width * k), int(im.height * k)), Image.LANCZOS)
    im.save(out)
    print("已写出 %s %s" % (out, im.size))
    return 0


if __name__ == "__main__":
    sys.exit(main())
