#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""补丁 (2026-12-21, 幂等): ctypes 调 Win32 接口补 argtypes。
为什么: 上一版 --grab 一跑报 "argument 1: OverflowError: int too long to convert" —— 不写 argtypes 时 ctypes 把 Python 整数
      当 32 位 C int 传, 窗口句柄 / DC 句柄是 64 位值, 这次句柄高位非零就溢出了 (前几次句柄小, 碰巧没炸)。
备份: bb_fk_render.py.bak-1221-argtypes
用法: python decel_fall\patch_fk_render_1221f.py"""
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PAIRS = [
    ("    u = ctypes.windll.user32\n    found = []\n",
     "    u = ctypes.windll.user32\n"
     "    for name, args in ((\"IsWindowVisible\", [wintypes.HWND]), (\"GetClassNameW\", [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]),\n"
     "                       (\"GetWindowThreadProcessId\", [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)])):\n"
     "        getattr(u, name).argtypes = args                    # 不写 argtypes 时句柄按 32 位 int 传, 高位非零会 OverflowError\n"
     "    found = []\n"),
    ("    u.PrintWindow.argtypes = [wintypes.HWND, wintypes.HDC, wintypes.UINT]\n",
     "    u.PrintWindow.argtypes = [wintypes.HWND, wintypes.HDC, wintypes.UINT]\n"
     "    u.GetWindowDC.argtypes = [wintypes.HWND]\n"
     "    u.GetClientRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]\n"
     "    u.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]\n"
     "    g.CreateCompatibleBitmap.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int]\n"
     "    g.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]\n"
     "    g.DeleteObject.argtypes = [wintypes.HGDIOBJ]\n"
     "    g.DeleteDC.argtypes = [wintypes.HDC]\n"),
    ("        bmi = BMI(ctypes.sizeof(BMI), w, -h, 1, 32, 0, 0, 0, 0, 0, 0)\n",
     "        bmi = BMI(ctypes.sizeof(BMI), w, -h, 1, 32, 0, 0, 0, 0, 0, 0)\n"
     "        g.GetDIBits.argtypes = [wintypes.HDC, wintypes.HBITMAP, wintypes.UINT, wintypes.UINT, ctypes.c_void_p,\n"
     "                                ctypes.POINTER(BMI), wintypes.UINT]\n"),
]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    p = HERE / "bb_fk_render.py"
    s = p.read_text(encoding="utf-8")
    if all(new in s for _, new in PAIRS):
        print("bb_fk_render.py: 已经打过, 跳过")
        return 0
    bak = HERE / "bb_fk_render.py.bak-1221-argtypes"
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
