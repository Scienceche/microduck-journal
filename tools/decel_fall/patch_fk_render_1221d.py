#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""补丁 (2026-12-21, 幂等): --grab 自查截图等窗时间 0.6 → 1.5 s。
为什么: 第二次 --viewer --grab 截到了 MuJoCo 窗口, 但模型发白像半透明 —— 窗口刚被提到前台, 可能截到了系统淡入动画的中途。
      等久一点再截, 分清是截图时机问题还是窗口渲染问题。
备份: bb_fk_render.py.bak-1221-grab2
用法: python decel_fall\patch_fk_render_1221d.py"""
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
OLD = "                    time.sleep(0.6)                 # 等窗口到最前并重绘\n"
NEW = "                    time.sleep(1.5)                 # 等窗口到最前、过了系统的淡入动画再截 (0.6 s 时截到过半透明样)\n"


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    p = HERE / "bb_fk_render.py"
    s = p.read_text(encoding="utf-8")
    if NEW in s:
        print("bb_fk_render.py: 已经打过, 跳过")
        return 0
    bak = HERE / "bb_fk_render.py.bak-1221-grab2"
    if not bak.exists():
        shutil.copy2(p, bak)
        assert bak.exists(), "备份没写成"
    assert s.count(OLD) == 1, "待替换文本出现 %d 次 (应为 1)" % s.count(OLD)
    p.write_text(s.replace(OLD, NEW), encoding="utf-8")
    print("bb_fk_render.py: 已替换 1 处, 备份 %s" % bak.name)
    return 0


if __name__ == "__main__":
    sys.exit(main())
