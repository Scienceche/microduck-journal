#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""补丁 (2026-12-22, 幂等): bb_fk_view.py —— 上一轮 (patch_fk_view_1222.py) 打完后在真浏览器里实测 (iab, 1280×1500) 冒出来的三个问题。
  1. 12-20 窗口的两个间断挨着 (第 194 帧 87.5 s、第 195 帧 3.1 s, 图上只差 3 px): 后画的“间断 3.1 s”白底把先画的“间断 87 s”整块盖掉。
     → 标签记下已占的矩形, 撞上就往上挪一行 (每行 18 px, 最多 4 行)。
  2. 图例垫白底画在图里, 盖住了右端的高度曲线 (00:35:06 那帧蓝线在 x≈860–885 处被盖)。
     → 图区顶边下移到 y=24 (TOP), 上方 0…20 px 留给图例; 游标 / 间断虚线也都从 TOP 画起, 不再穿过图例。
  3. 说明栏“机身高度 61.8‑125.5 mm”数字没拆了, 但“机身高度”被拆成“机身高 | 度” → #meta 加 word-break:keep-all
     (实测: 只在空格和全角标点后断行, 第二行 = “机身高度 61.8‑125.5 mm；模型 robot_groundcontact.xml”)。
备份: bb_fk_view.py.bak-1222-chart
用法: python decel_fall\patch_fk_view_1222b.py"""
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PAIRS = [
    # 3. 说明栏不在中文词中间断行
    ('#meta{font-size:12px;color:#5a5f69;flex:1 1 420px;min-width:0}\n',
     '#meta{font-size:12px;color:#5a5f69;flex:1 1 420px;min-width:0;word-break:keep-all}   /* keep-all: 中文不在词中间断行 (12-22 实测“机身高|度”被拆开) */\n'),
    # 2. 图区顶边下移, 上方留给图例
    ('  var X = function(i){ return 70 + (CW-90)*i/Math.max(1,N-1); }, Y = function(v){ return 12 + (CH-40)*(1-(v-lo)/(hi-lo)); };\n',
     '  var TOP = 24;   // 图区顶边: 上方 0…20 px 留给图例 (12-22 实测图例白底盖住了右端的高度曲线)\n'
     '  var X = function(i){ return 70 + (CW-90)*i/Math.max(1,N-1); }, Y = function(v){ return TOP + (CH-28-TOP)*(1-(v-lo)/(hi-lo)); };\n'),
    # 1. 间断标签防重叠
    ('  for (i = 1; i < N; i++) { if (F[i].gap > 0) { x = X(i); g2.beginPath(); g2.moveTo(x, 0); g2.lineTo(x, CH-22); g2.stroke(); g2.setLineDash([]);\n'
     '    var lbl = "间断 " + (F[i].gap < 10 ? F[i].gap.toFixed(1) : F[i].gap.toFixed(0)) + " s", lx = x > CW - 110 ? x - 78 : x + 4;\n'
     '    g2.setLineDash([]); g2.fillStyle = "#ffffff"; g2.fillRect(lx - 3, CH - 47, g2.measureText(lbl).width + 6, 15);   // 白底: 别让灰色倾角曲线从字上划过 (验收意见)\n'
     '    g2.fillStyle = "#c0392b"; g2.fillText(lbl, lx, CH - 36); g2.setLineDash([4,4]); } }\n',
     '  // 间断标签: 垫白底 (别让灰色倾角曲线从字上划过, 验收意见)。\n'
     '  // 两个间断挨得近时 (12-20: 第 194/195 帧只差 3 px) 后画的白底会把先画的字盖掉 → 记下已占的矩形, 撞上就往上挪一行\n'
     '  var placed = [], lbl, lx, ly, lw, k2, tries, hit;\n'
     '  for (i = 1; i < N; i++) { if (F[i].gap > 0) { x = X(i); g2.beginPath(); g2.moveTo(x, TOP); g2.lineTo(x, CH-22); g2.stroke(); g2.setLineDash([]);\n'
     '    lbl = "间断 " + (F[i].gap < 10 ? F[i].gap.toFixed(1) : F[i].gap.toFixed(0)) + " s"; lx = x > CW - 110 ? x - 78 : x + 4; lw = g2.measureText(lbl).width; ly = CH - 36;\n'
     '    for (tries = 0; tries < 4; tries++) { hit = false;\n'
     '      for (k2 = 0; k2 < placed.length; k2++) { if (lx - 5 < placed[k2][1] && lx + lw + 5 > placed[k2][0] && ly - 14 < placed[k2][3] && ly + 5 > placed[k2][2]) { hit = true; break; } }\n'
     '      if (!hit) { break; } ly -= 18; }\n'
     '    placed.push([lx - 3, lx + lw + 3, ly - 12, ly + 3]);\n'
     '    g2.setLineDash([]); g2.fillStyle = "#ffffff"; g2.fillRect(lx - 3, ly - 12, lw + 6, 15);\n'
     '    g2.fillStyle = "#c0392b"; g2.fillText(lbl, lx, ly); g2.setLineDash([4,4]); } }\n'),
    # 游标从图区顶边画起
    ('  x = X(st.i); g2.strokeStyle = "#dc3c3c"; g2.beginPath(); g2.moveTo(x, 0); g2.lineTo(x, CH-22); g2.stroke();\n',
     '  x = X(st.i); g2.strokeStyle = "#dc3c3c"; g2.beginPath(); g2.moveTo(x, TOP); g2.lineTo(x, CH-22); g2.stroke();   // 从图区顶边画起, 不穿过上方的图例\n'),
    # 图例: 独立一行, 不再垫白底压在图上
    ('  var lg = "蓝: 机身高度 (mm)    灰: 倾角 (0–180° 映射到同一纵轴)    红线: 当前帧", lw = g2.measureText(lg).width;   // 图例最后画 + 白底: 曲线和游标不再压在字上\n'
     '  g2.fillStyle = "#ffffff"; g2.fillRect(CW - 26 - lw, 2, lw + 12, 16); g2.fillStyle = "#787c84"; g2.fillText(lg, CW - 20 - lw, 14);\n',
     '  var lg = "蓝: 机身高度 (mm)    灰: 倾角 (0–180° 映射到同一纵轴)    红线: 当前帧", lw = g2.measureText(lg).width;   // 图例在图区上方的独立一行 (12-22 改: 垫白底压在图上会盖住右端的高度曲线)\n'
     '  g2.fillStyle = "#787c84"; g2.fillText(lg, CW - 20 - lw, 14);\n'),
]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    p = HERE / "bb_fk_view.py"
    s = p.read_text(encoding="utf-8")
    if "var TOP = 24;" in s and all(new in s for _, new in PAIRS):
        print("bb_fk_view.py: 已经打过, 跳过")
        return 0
    assert "def fit_cam(" in s, "先打 patch_fk_view_1222.py"
    bak = HERE / "bb_fk_view.py.bak-1222-chart"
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
