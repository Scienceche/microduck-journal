#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""补丁 (2026-12-21, 幂等): --grab 自查截图改成 PrintWindow 直接取窗口内容, 不再抢前台。
为什么: 按屏幕坐标截屏试了三次 —— 两次截到压在 MuJoCo 窗口上面的别的窗口 (系统不让后台进程抢前台; 其中一次截到了
      用户正在用的别的会话界面, 已删), 一次截到刚提到前台、还在系统淡入动画里的半透明样。用户此刻在别的会话里干活,
      不该再弹窗抢前台。PrintWindow(PW_RENDERFULLCONTENT) 窗口在后面也能截。
备份: bb_fk_render.py.bak-1221-printwindow
用法: python decel_fall\patch_fk_render_1221e.py"""
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
NEW_FUNCS = '''def find_viewer_hwnd():
    """本进程的 MuJoCo 交互窗口句柄 (GLFW 窗口); 找不到返回 None。只给 --grab 自查截图用。"""
    import ctypes
    from ctypes import wintypes
    u = ctypes.windll.user32
    found = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def cb(h, _):
        pid = wintypes.DWORD()
        u.GetWindowThreadProcessId(h, ctypes.byref(pid))
        if pid.value == os.getpid() and u.IsWindowVisible(h):
            buf = ctypes.create_unicode_buffer(256)
            u.GetClassNameW(h, buf, 256)
            if "GLFW" in buf.value:
                found.append(h)
        return True

    u.EnumWindows(cb, 0)
    return found[0] if found else None


def capture_window(hwnd):
    """PrintWindow(PW_RENDERFULLCONTENT) 把窗口内容截成 PIL 图: 窗口在别的窗口后面也能截, 不抢前台。"""
    import ctypes
    from ctypes import wintypes
    u, g = ctypes.windll.user32, ctypes.windll.gdi32
    u.GetWindowDC.restype = wintypes.HDC
    g.CreateCompatibleDC.restype = wintypes.HDC
    g.CreateCompatibleBitmap.restype = wintypes.HBITMAP
    g.SelectObject.restype = wintypes.HGDIOBJ
    u.PrintWindow.restype = wintypes.BOOL
    u.PrintWindow.argtypes = [wintypes.HWND, wintypes.HDC, wintypes.UINT]
    r = wintypes.RECT()
    u.GetClientRect(hwnd, ctypes.byref(r))
    w, h = r.right, r.bottom
    if w <= 0 or h <= 0:
        return None

    class BMI(ctypes.Structure):
        _fields_ = [("biSize", wintypes.DWORD), ("biWidth", ctypes.c_long), ("biHeight", ctypes.c_long), ("biPlanes", wintypes.WORD),
                    ("biBitCount", wintypes.WORD), ("biCompression", wintypes.DWORD), ("biSizeImage", wintypes.DWORD),
                    ("biXPelsPerMeter", ctypes.c_long), ("biYPelsPerMeter", ctypes.c_long), ("biClrUsed", wintypes.DWORD),
                    ("biClrImportant", wintypes.DWORD)]

    hdc = u.GetWindowDC(hwnd)
    mem = g.CreateCompatibleDC(hdc)
    bmp = g.CreateCompatibleBitmap(hdc, w, h)
    g.SelectObject(mem, bmp)
    try:
        if not u.PrintWindow(hwnd, mem, 2):            # 2 = PW_RENDERFULLCONTENT
            return None
        bmi = BMI(ctypes.sizeof(BMI), w, -h, 1, 32, 0, 0, 0, 0, 0, 0)
        buf = ctypes.create_string_buffer(w * h * 4)
        if g.GetDIBits(mem, bmp, 0, h, buf, ctypes.byref(bmi), 0) != h:
            return None
        arr = np.frombuffer(buf, dtype=np.uint8).reshape(h, w, 4)
        return Image.fromarray(np.ascontiguousarray(arr[:, :, :3][:, :, ::-1]))   # BGRA → RGB
    finally:
        g.DeleteObject(bmp)
        g.DeleteDC(mem)
        u.ReleaseDC(hwnd, hdc)

'''
OLD_BLOCK_START = "            if grab and i >= 25 and not grabbed:      # 自查: 播 25 帧后截窗口客户区, 然后退出\n"
OLD_BLOCK_END = "                grabbed = True\n                break\n"
NEW_BLOCK = '''            if grab and i >= 25 and not grabbed:      # 自查: 播 25 帧后把窗口内容截下来 (PrintWindow, 不抢前台), 然后退出
                time.sleep(1.0)
                h = find_viewer_hwnd()
                img = capture_window(h) if h else None
                if img is not None:
                    img.save(grab)
                    print("已截取交互窗口 →", grab, img.size)
                else:
                    print("没截到交互窗口")
                grabbed = True
                break
'''


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    p = HERE / "bb_fk_render.py"
    s = p.read_text(encoding="utf-8")
    if "def capture_window(hwnd):" in s:
        print("bb_fk_render.py: 已经打过, 跳过")
        return 0
    a = s.find("def viewer_rect():\n")
    b = s.find("def run_viewer(m, data, cam, qs, frames, speed, grab):\n")
    assert a > 0 and b > a, "函数定位失败 a=%d b=%d" % (a, b)
    c = s.find(OLD_BLOCK_START, b)
    e = s.find(OLD_BLOCK_END, c)
    assert c > b and e > c and e - c < 1200, "自查块定位失败 c=%d e=%d" % (c, e)
    bak = HERE / "bb_fk_render.py.bak-1221-printwindow"
    if not bak.exists():
        shutil.copy2(p, bak)
        assert bak.exists(), "备份没写成"
    s = s[:a] + NEW_FUNCS + s[b:c] + NEW_BLOCK + s[e + len(OLD_BLOCK_END):]
    p.write_text(s, encoding="utf-8")
    print("bb_fk_render.py: 已替换 (旧函数 %d 字符, 旧自查块 %d 字符), 备份 %s" % (b - a, e + len(OLD_BLOCK_END) - c, bak.name))
    return 0


if __name__ == "__main__":
    sys.exit(main())
