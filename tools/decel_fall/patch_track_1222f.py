#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""补丁 (2026-12-22, 幂等): aruco_track.py --print 的画布宽度公式再修一次: 120 mm 的码带留白本来就有 180 mm 宽, 上一版又在整体外面多加了一圈留白,
      变成 210 mm —— 正好是 A4 的宽, 打印机印不到边, 会被缩放或裁掉。改成“码+留白”和“校验尺起点 + 100 mm”两者取宽。
备份: aruco_track.py.bak-1222-print3
用法: python decel_fall\patch_track_1222f.py"""
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TARGET = HERE / "aruco_track.py"

OLD = "        W = max(n + 2 * pad, int(round(100 * mm))) + pad       # 校验尺从 pad 起画 100 mm, 画布要留出起点和右边的余量\n"
NEW = "        W = max(n + 2 * pad, int(round(100 * mm)) + pad)        # 宽度 = max(码+留白, 校验尺起点 + 100 mm); 120 mm 的码连留白 180 mm, A4 印得下\n"


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    s = TARGET.read_text(encoding="utf-8")
    b = TARGET.with_name(TARGET.name + ".bak-1222-print3")
    if NEW in s:
        print("aruco_track.py: 已经打过, 跳过")
        return 0
    assert s.count(OLD) == 1, "待替换文本出现 %d 次 (应为 1)" % s.count(OLD)
    if not b.exists():
        shutil.copy2(TARGET, b)
        assert b.exists(), "备份没写成"
    TARGET.write_text(s.replace(OLD, NEW), encoding="utf-8")
    print("aruco_track.py: --print 画布宽度公式已改; 备份:", b.name)
    return 0


if __name__ == "__main__":
    sys.exit(main())
