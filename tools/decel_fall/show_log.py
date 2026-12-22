#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""看日志的小工具 (2026-12-22): 按开头关键字筛行打印 (UTF-8)。免得在 shell 里内联 python (转义出过好几次错)。
用法: python decel_fall\show_log.py <日志> [开头关键字 ...]     不给关键字就全打"""
import sys
from pathlib import Path


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    p = Path(sys.argv[1])
    keys = tuple(sys.argv[2:])
    for l in p.read_text(encoding="utf-8", errors="replace").split("\n"):
        if not keys or l.startswith(keys):
            print(l[:300])


if __name__ == "__main__":
    main()
