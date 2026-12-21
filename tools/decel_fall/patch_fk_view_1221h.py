#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""补丁 (2026-12-21, 幂等): 回放页“斜 45°”预设仰角 30° → 22°。
为什么: 浏览器实拍 (fk_page_iso.png, 躺倒帧) 里两脚的方块下沿被画布底边切掉 —— 仰角越大地面在画面里越高,
      贴地的姿态 (躺倒) 就越往下掉。22° 与真实网格渲染的 iso 视角 (bb_fk_render.VIEWS) 一致。
备份: bb_fk_view.py.bak-1221-iso
用法: python decel_fall\patch_fk_view_1221h.py"""
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
OLD = 'var views = {side:[-90,15], front:[0,10], top:[-90,88], iso:[-135,30]};'
NEW = 'var views = {side:[-90,15], front:[0,10], top:[-90,88], iso:[-135,22]};   // iso 仰角 22°: 30° 时躺倒帧的脚会被画布底边切掉 (2026-12-21 实拍)'


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    p = HERE / "bb_fk_view.py"
    s = p.read_text(encoding="utf-8")
    if NEW in s:
        print("bb_fk_view.py: 已经打过, 跳过")
        return 0
    bak = HERE / "bb_fk_view.py.bak-1221-iso"
    if not bak.exists():
        shutil.copy2(p, bak)
        assert bak.exists(), "备份没写成"
    assert s.count(OLD) == 1, "待替换文本出现 %d 次 (应为 1)" % s.count(OLD)
    p.write_text(s.replace(OLD, NEW), encoding="utf-8")
    print("bb_fk_view.py: 已替换 1 处, 备份 %s" % bak.name)
    return 0


if __name__ == "__main__":
    sys.exit(main())
