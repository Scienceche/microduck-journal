#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""补丁 (2026-12-21, 幂等): --grab 自查截图截到的是别的窗口。
为什么: 第一次 --viewer --grab 截到的是前台的别的窗口 —— 系统不让后台进程开的新窗口抢前台, MuJoCo 窗口开在了后面,
      按客户区坐标截屏截到的是压在它上面的窗口。截图已删 (不是 MuJoCo 窗口的内容)。
改法: 截之前先把 MuJoCo 窗口还原并提到最前, 停 0.6 s 再截。只影响 --grab 自查路径, 正常 --viewer 不动前台。
备份: bb_fk_render.py.bak-1221-grab
用法: python decel_fall\patch_fk_render_1221c.py"""
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PAIRS = [
    ("    if not found:\n        return None\n    r = wintypes.RECT()",
     "    if not found:\n        return None\n"
     "    try:                                            # 自查截图用: 新窗口常开在别的窗口后面, 先还原并提到最前再截\n"
     "        u.ShowWindow(found[0], 9)                   # SW_RESTORE\n"
     "        u.SetForegroundWindow(found[0])\n"
     "        u.BringWindowToTop(found[0])\n"
     "    except Exception:  # noqa: BLE001\n"
     "        pass\n"
     "    r = wintypes.RECT()"),
    ("                r = viewer_rect()\n                if r:\n",
     "                r = viewer_rect()\n                if r:\n                    time.sleep(0.6)                 # 等窗口到最前并重绘\n"),
]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    p = HERE / "bb_fk_render.py"
    s = p.read_text(encoding="utf-8")
    if all(new in s for _, new in PAIRS):
        print("bb_fk_render.py: 已经打过, 跳过")
        return 0
    bak = HERE / "bb_fk_render.py.bak-1221-grab"
    if not bak.exists():
        shutil.copy2(p, bak)
        assert bak.exists(), "备份没写成"
    for old, new in PAIRS:
        n = s.count(old)
        assert n == 1, "待替换文本出现 %d 次 (应为 1): %r" % (n, old[:70])
        s = s.replace(old, new)
    p.write_text(s, encoding="utf-8")
    print("bb_fk_render.py: 已替换 %d 处, 备份 %s" % (len(PAIRS), bak.name))
    return 0


if __name__ == "__main__":
    sys.exit(main())
