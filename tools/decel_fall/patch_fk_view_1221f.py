#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""补丁 (2026-12-21, 幂等): 把 draw() 里的标签条抽成 draw_label(img, F)。
为什么: 真实网格渲染 (bb_fk_render.py) 要在同一条标签上叠字 (时间 / 策略 / 支撑 / 高度 / 倾角 / 片段号 / 间断提示),
      不该复制一份 —— 两处各改各的迟早对不上。
备份: bb_fk_view.py.bak-1221-label
用法: python decel_fall\patch_fk_view_1221f.py"""
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
START = "    fnt = font()\n"
END = "    return img\n\n\ndef chart_values(frames):\n"
NEW = '''    draw_label(img, F)
    return img


def draw_label(img, F):
    """左上角标签条 (方块回放与真实网格渲染共用): 时间 / 策略 / 支撑 / 机身高度 / 倾角 / 片段号; 间断后 1 s 内加浅红底提示。"""
    d = ImageDraw.Draw(img)
    fnt = font()
    txt = label_text(F) if F["ok"] else "%s   IMU 没有有效四元数" % time.strftime("%H:%M:%S", time.localtime(F["wall"]))
    warn = "间断 %.0f s" % F["recent"] if F.get("recent") else ""
    d.rectangle([8, 8, 8 + d.textlength(txt + warn, font=fnt) + 30, 34], fill=(255, 255, 255))
    d.text((15, 12), txt, fill=TEXT, font=fnt)
    if warn:                                        # 浅红底 + 红字 (⚠ 在雅黑里是空方框, 不用符号)
        x0 = 15 + d.textlength(txt, font=fnt) + 4
        d.rectangle([x0, 9, x0 + d.textlength(warn, font=fnt) + 10, 33], fill=(253, 224, 224))
        d.text((x0 + 5, 12), warn, fill=(176, 24, 24), font=fnt)
    return txt + warn


def chart_values(frames):
'''


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    p = HERE / "bb_fk_view.py"
    s = p.read_text(encoding="utf-8")
    if "def draw_label(img, F):" in s:
        print("bb_fk_view.py: 已经打过, 跳过")
        return 0
    a = s.find(START)
    b = s.find(END)
    assert s.count(START) == 1 and s.count(END) == 1, "定位标记应各出现 1 次: START %d END %d" % (s.count(START), s.count(END))
    assert 0 < a < b and b - a < 1500, "标记位置不对: a=%d b=%d" % (a, b)
    old = s[a:b + len(END)]
    assert old.count("d.text((15, 12), txt") == 1 and old.count("return img") == 1 and old.endswith(END), \
        "被替换的块内容不符合预期:\n%s" % old
    bak = HERE / "bb_fk_view.py.bak-1221-label"
    if not bak.exists():
        shutil.copy2(p, bak)
        assert bak.exists(), "备份没写成"
    s = s[:a] + NEW + s[b + len(END):]
    p.write_text(s, encoding="utf-8")
    print("bb_fk_view.py: 已抽出 draw_label (替换 %d 字符), 备份 %s" % (len(old), bak.name))
    return 0


if __name__ == "__main__":
    sys.exit(main())
