#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""补丁 (2026-12-21, 幂等): 动图标签两处显示缺陷。
为什么: 自己看条带图 —— (1) “⚠” 在雅黑里是空方框; (2) 加了“段 k/n”后标签顶到 640 px 画面右缘。
改法: 间断提示去掉 ⚠, 改浅红底 + 红字; 多片段时电压让位给片段号。
备份: bb_fk_view.py.bak-1221-warn
用法: python decel_fall\patch_fk_view_1221d.py"""
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PAIRS = [
    ("    if F.get(\"nseg\", 1) > 1:\n        base += \"   段 %d/%d\" % (F[\"seg\"], F[\"nseg\"])\n",
     "    if F.get(\"nseg\", 1) > 1:                          # 多片段: 电压让位给片段号 (640 px 宽的画面放不下)\n"
     "        return base + \"   段 %d/%d\" % (F[\"seg\"], F[\"nseg\"])\n"),
    ("    warn = \"⚠ 间断 %.0f s\" % F[\"recent\"] if F.get(\"recent\") else \"\"",
     "    warn = \"间断 %.0f s\" % F[\"recent\"] if F.get(\"recent\") else \"\""),
    ("    d.rectangle([8, 8, 8 + d.textlength(txt + warn, font=fnt) + 14, 34], fill=(255, 255, 255))\n"
     "    d.text((15, 12), txt, fill=TEXT, font=fnt)\n"
     "    if warn:\n"
     "        d.text((15 + d.textlength(txt, font=fnt), 12), warn, fill=(200, 30, 30), font=fnt)\n",
     "    d.rectangle([8, 8, 8 + d.textlength(txt + warn, font=fnt) + 30, 34], fill=(255, 255, 255))\n"
     "    d.text((15, 12), txt, fill=TEXT, font=fnt)\n"
     "    if warn:                                        # 浅红底 + 红字 (⚠ 在雅黑里是空方框, 不用符号)\n"
     "        x0 = 15 + d.textlength(txt, font=fnt) + 4\n"
     "        d.rectangle([x0, 9, x0 + d.textlength(warn, font=fnt) + 10, 33], fill=(253, 224, 224))\n"
     "        d.text((x0 + 5, 12), warn, fill=(176, 24, 24), font=fnt)\n"),
]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    p = HERE / "bb_fk_view.py"
    s = p.read_text(encoding="utf-8")
    if all(new in s for _, new in PAIRS):
        print("bb_fk_view.py: 已经打过, 跳过")
        return 0
    bak = HERE / "bb_fk_view.py.bak-1221-warn"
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
