#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""补丁 (2026-12-22, 幂等): aruco_track.py --print 的两处小毛病: 图上的说明文字改成 ASCII (OpenCV 自带字体画不了中文, 打出来是 ????);
      校验尺右端被画布裁掉 (画布宽度没把校验尺的起点算进去)。
备份: aruco_track.py.bak-1222-print2
用法: python decel_fall\patch_track_1222e.py"""
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TARGET = HERE / "aruco_track.py"

REPL = [
    ('        W = max(n + 2 * pad, int(round(110 * mm)))\n', '        W = max(n + 2 * pad, int(round(100 * mm))) + pad       # 校验尺从 pad 起画 100 mm, 画布要留出起点和右边的余量\n'),
    ('        cv2.putText(page, "id %d  %s  %.0f mm (黑框外缘)   |--- 100 mm ---|" % (mid, a.dict, side), (x0, y0 - int(round(7 * mm))),\n',
     '        cv2.putText(page, "id %d  %s  %.0f mm (black border, outer edge)   |<-- 100 mm -->|" % (mid, a.dict, side), (x0, y0 - int(round(7 * mm))),\n'),
]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    s = TARGET.read_text(encoding="utf-8")
    b = TARGET.with_name(TARGET.name + ".bak-1222-print2")
    changed = []
    for old, new in REPL:
        if new in s:
            continue
        n = s.count(old)
        assert n == 1, "待替换文本出现 %d 次 (应为 1): %r" % (n, old[:60])
        if not b.exists():
            shutil.copy2(TARGET, b)
            assert b.exists(), "备份没写成"
        s = s.replace(old, new)
        changed.append(old.strip()[:40])
    if changed:
        TARGET.write_text(s, encoding="utf-8")
    print("aruco_track.py:", "；".join(changed) if changed else "已经是最新, 跳过", "| 备份:", b.name if b.exists() else "无 (还没改过)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
