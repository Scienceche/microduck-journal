#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""补丁 (2026-12-22, 幂等): bb_fk_view.py —— 接 patch_fk_view_1222b.py。
间断标签防重叠的第一版是“后一个撞上就往上挪”, 结果先出现的“间断 87 s”反而在下面一行 (真浏览器实测)。
改成: 横向重叠的标签归成一簇, 簇内按时间先后自上而下每行一个 (行距 18 px, 最下面一行仍是 CH−36)。
备份: bb_fk_view.py.bak-1222-gaporder
用法: python decel_fall\patch_fk_view_1222c.py"""
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
OLD = '''  // 间断标签: 垫白底 (别让灰色倾角曲线从字上划过, 验收意见)。
  // 两个间断挨得近时 (12-20: 第 194/195 帧只差 3 px) 后画的白底会把先画的字盖掉 → 记下已占的矩形, 撞上就往上挪一行
  var placed = [], lbl, lx, ly, lw, k2, tries, hit;
  for (i = 1; i < N; i++) { if (F[i].gap > 0) { x = X(i); g2.beginPath(); g2.moveTo(x, TOP); g2.lineTo(x, CH-22); g2.stroke(); g2.setLineDash([]);
    lbl = "间断 " + (F[i].gap < 10 ? F[i].gap.toFixed(1) : F[i].gap.toFixed(0)) + " s"; lx = x > CW - 110 ? x - 78 : x + 4; lw = g2.measureText(lbl).width; ly = CH - 36;
    for (tries = 0; tries < 4; tries++) { hit = false;
      for (k2 = 0; k2 < placed.length; k2++) { if (lx - 5 < placed[k2][1] && lx + lw + 5 > placed[k2][0] && ly - 14 < placed[k2][3] && ly + 5 > placed[k2][2]) { hit = true; break; } }
      if (!hit) { break; } ly -= 18; }
    placed.push([lx - 3, lx + lw + 3, ly - 12, ly + 3]);
    g2.setLineDash([]); g2.fillStyle = "#ffffff"; g2.fillRect(lx - 3, ly - 12, lw + 6, 15);
    g2.fillStyle = "#c0392b"; g2.fillText(lbl, lx, ly); g2.setLineDash([4,4]); } }
'''
NEW = '''  // 间断标签: 垫白底 (别让灰色倾角曲线从字上划过, 验收意见)。
  // 两个间断挨得近时 (12-20: 第 194/195 帧只差 3 px) 白底会互相盖字 → 横向重叠的标签归成一簇,
  // 簇内按时间先后自上而下每行一个 (行距 18 px, 最下面一行是 CH−36); 先画完全部白底再画字
  var labs = [], lbl, lx, ly, lw, a, c0;
  for (i = 1; i < N; i++) { if (F[i].gap > 0) { x = X(i); g2.beginPath(); g2.moveTo(x, TOP); g2.lineTo(x, CH-22); g2.stroke(); g2.setLineDash([]);
    lbl = "间断 " + (F[i].gap < 10 ? F[i].gap.toFixed(1) : F[i].gap.toFixed(0)) + " s"; lx = x > CW - 110 ? x - 78 : x + 4; lw = g2.measureText(lbl).width;
    labs.push([lx, lbl, lw, 0]); } }
  for (a = 0, c0 = 0; a <= labs.length; a++) {                       // 簇 = 时间上相邻且横向重叠的连续标签
    if (a < labs.length && a > c0 && labs[a][0] < labs[a-1][0] + labs[a-1][2] + 6 && labs[a-1][0] < labs[a][0] + labs[a][2] + 6) { continue; }
    for (i = c0; i < a; i++) { labs[i][3] = (a - c0 - 1) - (i - c0); }   // 行号 0 = 最下面; 簇内先出现的在上
    c0 = a; }
  for (a = 0; a < labs.length; a++) { g2.fillStyle = "#ffffff"; g2.fillRect(labs[a][0] - 3, CH - 48 - 18 * labs[a][3], labs[a][2] + 6, 15); }
  for (a = 0; a < labs.length; a++) { lx = labs[a][0]; lbl = labs[a][1]; ly = CH - 36 - 18 * labs[a][3];
    g2.fillStyle = "#c0392b"; g2.fillText(lbl, lx, ly); }
  g2.setLineDash([4,4]);
'''


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    p = HERE / "bb_fk_view.py"
    s = p.read_text(encoding="utf-8")
    if "var labs = [], lbl, lx, ly, lw, a, c0;" in s:
        print("bb_fk_view.py: 已经打过, 跳过")
        return 0
    assert "var TOP = 24;" in s, "先打 patch_fk_view_1222b.py"
    bak = HERE / "bb_fk_view.py.bak-1222-gaporder"
    if not bak.exists():
        shutil.copy2(p, bak)
        assert bak.exists(), "备份没写成"
    n = s.count(OLD)
    assert n == 1, "待替换文本出现 %d 次 (应为 1)" % n
    s = s.replace(OLD, NEW)
    p.write_text(s, encoding="utf-8")
    print("bb_fk_view.py: 已替换 1 处, 备份 %s" % bak.name)
    return 0


if __name__ == "__main__":
    sys.exit(main())
