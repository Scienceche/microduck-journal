#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""补丁 (2026-12-22, 幂等): fk_probe17.py —— MjSpec 没有 .map, znear/zfar 改到编译后的 m.vis.map 上设。"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
OLD = """    if znear:
        spec.map.znear = znear
    if zfar:
        spec.map.zfar = zfar
    m = spec.compile()
"""
NEW = """    m = spec.compile()
    if znear:
        m.vis.map.znear = znear          # MjSpec 没有 .map, 只能在编译后的模型上设
    if zfar:
        m.vis.map.zfar = zfar
"""


def main():
    p = HERE / "fk_probe17.py"
    s = p.read_text(encoding="utf-8")
    if NEW in s:
        print("已经打过, 跳过")
        return 0
    assert s.count(OLD) == 1
    p.write_text(s.replace(OLD, NEW), encoding="utf-8")
    print("已替换 1 处")
    return 0


if __name__ == "__main__":
    sys.exit(main())
