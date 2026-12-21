#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""补丁 (2026-12-21, 幂等): 回放页视角预设带各自的相机距离; 斜视角拉远到 0.74 m。
为什么: 上一版只把斜视角仰角降到 22°, 浏览器实拍 (fk_page_end_iso.png) 躺倒帧两脚的方块仍被画布底边切掉 ——
      斜着看时贴地姿态整体往画面下方掉, 仰角降一点不够, 要拉远。
备份: bb_fk_view.py.bak-1221-isodist
用法: python decel_fall\patch_fk_view_1221i.py"""
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PAIRS = [
    ("var views = {side:[-90,15], front:[0,10], top:[-90,88], iso:[-135,22]};",
     "var views = {side:[-90,15,0.62], front:[0,10,0.62], top:[-90,88,0.62], iso:[-135,22,0.74]};   // [方位角, 仰角, 距离]"),
    ("  cam.theta = v[0]; cam.pitch = v[1]; cam.dist = 0.62; basis(); show(); }; });",
     "  cam.theta = v[0]; cam.pitch = v[1]; cam.dist = v[2]; basis(); show(); }; });"),
]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    p = HERE / "bb_fk_view.py"
    s = p.read_text(encoding="utf-8")
    if all(new in s for _, new in PAIRS):
        print("bb_fk_view.py: 已经打过, 跳过")
        return 0
    bak = HERE / "bb_fk_view.py.bak-1221-isodist"
    if not bak.exists():
        shutil.copy2(p, bak)
        assert bak.exists(), "备份没写成"
    for old, new in PAIRS:
        n = s.count(old)
        assert n == 1, "待替换文本出现 %d 次 (应为 1): %r" % (n, old[:70])
        s = s.replace(old, new)
    p.write_text(s, encoding="utf-8")
    print("bb_fk_view.py: 已替换 %d 处, 备份 %s" % (len(PAIRS), bak.name))
    return 0


if __name__ == "__main__":
    sys.exit(main())
