#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""补丁 (2026-12-21, 幂等): 0.5 s 以下的帧间隔只算丢帧, 不算“事件窗口间断”。
为什么: 12-19 数据 (13:09:28) 一个 5 s 窗口被标成“段 1/50 … 段 50/50”, 标签上写着“间断 0 s” —— 那一段相邻事件文件的
      预触发缓冲之间只差 0.1–0.4 s, 原逻辑把任何超过 3 倍帧间隔 (60 ms) 的空隙都当成间断: 动图每处停 0.9 s, 没法看。
      真正的事件窗口间断是秒级 (昨晚那次 87 s)。间断秒数小于 10 s 的显示一位小数。
备份: bb_fk_view.py.bak-1221-gapmin
用法: python decel_fall\patch_fk_view_1221k.py"""
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PAIRS = [
    ("    big = 3.0 * float(np.median(np.diff(w))) if len(w) > 2 else np.inf\n",
     "    big = max(GAP_MIN, 3.0 * float(np.median(np.diff(w)))) if len(w) > 2 else np.inf   # GAP_MIN 以下只算丢帧\n"),
    ("            ngap = int((np.diff(wall[s:s + n].astype(np.float64)) > 3 * dt).sum())\n",
     "            ngap = int((np.diff(wall[s:s + n].astype(np.float64)) > max(GAP_MIN, 3 * dt)).sum())\n"),
    ("VB = []                                    # main 里按 visual_boxes 的键填\n",
     "VB = []                                    # main 里按 visual_boxes 的键填\n"
     "GAP_MIN = 0.5                              # 帧间隔超过它才算“事件窗口间断” (更短的只是相邻事件文件之间丢了零点几秒)\n"),
    ('    warn = "间断 %.0f s" % F["recent"] if F.get("recent") else ""',
     '    warn = "间断 %s" % fmt_gap(F["recent"]) if F.get("recent") else ""'),
    ("def label_text(F):\n",
     "def fmt_gap(g):\n    return \"%.1f s\" % g if g < 10.0 else \"%.0f s\" % g\n\n\ndef label_text(F):\n"),
    ("    if (f.recent > 0) { txt += \"   ⚠ 距上一段 \" + f.recent.toFixed(0) + \" s (事件窗口间断)\"; }",
     "    if (f.recent > 0) { txt += \"   ⚠ 距上一段 \" + (f.recent < 10 ? f.recent.toFixed(1) : f.recent.toFixed(0)) + \" s (事件窗口间断)\"; }"),
    ("    g2.fillText(\"间断 \" + F[i].gap.toFixed(0) + \" s\", x > CW - 110 ? x - 74 : x + 4, CH - 36); g2.setLineDash([4,4]); } }",
     "    g2.fillText(\"间断 \" + (F[i].gap < 10 ? F[i].gap.toFixed(1) : F[i].gap.toFixed(0)) + \" s\", x > CW - 110 ? x - 74 : x + 4, CH - 36); g2.setLineDash([4,4]); } }"),
    ("        span += \"（含 %d 处事件窗口间断，最长 %.0f s；间断处回放不连贯）\" % (len(gaps), max(gaps))",
     "        span += \"（含 %d 处事件窗口间断，最长 %s；间断处回放不连贯）\" % (len(gaps), fmt_gap(max(gaps)))"),
]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    p = HERE / "bb_fk_view.py"
    s = p.read_text(encoding="utf-8")
    if all(new in s for _, new in PAIRS):
        print("bb_fk_view.py: 已经打过, 跳过")
        return 0
    bak = HERE / "bb_fk_view.py.bak-1221-gapmin"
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
