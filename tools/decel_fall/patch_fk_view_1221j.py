#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""补丁 (2026-12-21, 幂等): 自动挑窗口时优先挑数据连续的段。
为什么: 12-19 数据自动挑出来的 6 s 窗口里含 91 处事件窗口间断 (302 帧) —— 原逻辑只看“高度变化最大”,
      连续摔倒的区域事件一个接一个, 数据最碎, 恰好被挑中, 回放全是跳变, 没法看。
改法: 先比间断数 (越少越好), 再比高度变化。
备份: bb_fk_view.py.bak-1221-pick
用法: python decel_fall\patch_fk_view_1221j.py"""
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
OLD = '''        best, i0 = -1.0, 0
        for s in range(0, max(1, len(h) - n), 10):
            seg = h[s:s + n]
            if np.isfinite(seg).sum() < n // 2:
                continue
            r = float(np.nanmax(seg) - np.nanmin(seg))
            if r > best:
                best, i0 = r, s
'''
NEW = '''        best, i0 = (-1, -1.0), 0                          # (−间断数, 高度变化): 先要数据连续, 再要变化大
        for s in range(0, max(1, len(h) - n), 10):
            seg = h[s:s + n]
            if np.isfinite(seg).sum() < n // 2:
                continue
            ngap = int((np.diff(wall[s:s + n].astype(np.float64)) > 3 * dt).sum())
            r = float(np.nanmax(seg) - np.nanmin(seg))
            if (-ngap, r) > best:
                best, i0 = (-ngap, r), s
'''


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    p = HERE / "bb_fk_view.py"
    s = p.read_text(encoding="utf-8")
    if NEW in s:
        print("bb_fk_view.py: 已经打过, 跳过")
        return 0
    bak = HERE / "bb_fk_view.py.bak-1221-pick"
    if not bak.exists():
        shutil.copy2(p, bak)
        assert bak.exists(), "备份没写成"
    assert s.count(OLD) == 1, "待替换文本出现 %d 次 (应为 1)" % s.count(OLD)
    p.write_text(s.replace(OLD, NEW), encoding="utf-8")
    print("bb_fk_view.py: 已替换 1 处, 备份 %s" % bak.name)
    return 0


if __name__ == "__main__":
    sys.exit(main())
