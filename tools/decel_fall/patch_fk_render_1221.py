#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""补丁 (2026-12-21, 幂等): bb_fk_render.py 画面质量 —— 自己看第一版条带图 (fk_render_roulade_side_strip.png) 的问题。
  (1) 地面被聚光灯照成两截 (脚前一片发白, 身后一条灰带), 棋盘格在侧视掠射角下几乎看不见 → 改成近似平行光
      (远处 + 大光锥 + 指数 0; 这个 MuJoCo 版本的 MjsLight 没有 directional 属性), 棋盘格加大到 10 cm 并加深对比;
  (2) 鸭子只占画面高度一半, 上方大片空 → 自动取景收紧 (边距 1.08→1.02, 厚度项 0.5→0.3);
  (3) 斜视时棋盘格有摩尔纹 → 离屏渲染开 4 倍抗锯齿;
  (4) 条带图的打印把帧数写成了动图帧数 → 各写各的。
备份: bb_fk_render.py.bak-1221-quality
用法: python decel_fall\patch_fk_render_1221.py"""
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PAIRS = [
    ("    grid.rgb1 = [0.955, 0.96, 0.97]\n    grid.rgb2 = [0.885, 0.895, 0.915]",
     "    grid.rgb1 = [0.91, 0.915, 0.925]\n    grid.rgb2 = [0.81, 0.82, 0.84]"),
    ("    mat.texrepeat = [20.0, 20.0]          # texuniform: 每 1 m 重复 20 次 → 5 cm 一格 (量级对得上 STAND_Z 0.115 m 的鸭)",
     "    mat.texrepeat = [10.0, 10.0]          # texuniform: 每 1 m 重复 10 次 → 10 cm 一格 (侧视掠射角下 5 cm 的格子会糊成一片)"),
    ("    lg.pos = [0.6, -1.2, 1.5]\n    lg.dir = [-0.3, 0.6, -0.74]\n    lg.diffuse = [0.7, 0.7, 0.7]\n    lg.ambient = [0.35, 0.35, 0.35]\n    lg.castshadow = True",
     "    lg.pos = [3.0, -6.0, 7.4]              # = 地面原点沿 −dir 反方向 10 m: 离得远 + 光锥内不衰减 ≈ 平行光 (这个版本的 MjsLight 没有 directional)\n"
     "    lg.dir = [-0.3, 0.6, -0.74]\n"
     "    lg.cutoff = 90.0\n"
     "    lg.exponent = 0.0\n"
     "    lg.diffuse = [0.55, 0.55, 0.55]\n    lg.ambient = [0.45, 0.45, 0.45]\n    lg.castshadow = True\n"
     "    spec.visual.quality.offsamples = 4    # 离屏渲染 4 倍抗锯齿 (斜视时棋盘格的摩尔纹)"),
    ("    need_h = (0.5 * (hi[2] - lo[2]) * 1.08) / t\n    need_w = (0.5 * math.hypot(hi[0] - lo[0], hi[1] - lo[1]) * 1.08) / t / (W / H)\n"
     "    return c, max(need_h, need_w) + 0.5 * math.hypot(hi[0] - lo[0], hi[1] - lo[1])",
     "    need_h = (0.5 * (hi[2] - lo[2]) * 1.02) / t\n    need_w = (0.5 * math.hypot(hi[0] - lo[0], hi[1] - lo[1]) * 1.02) / t / (W / H)\n"
     "    return c, max(need_h, need_w) + 0.3 * math.hypot(hi[0] - lo[0], hi[1] - lo[1])"),
    ("    for p in (str(stem) + \".webp\", str(stem) + \".gif\", str(stem) + \"_strip.png\"):\n"
     "        print(\"已写出 %s（%d 帧, %.0f KB）\" % (p, len(imgs), Path(p).stat().st_size / 1024))",
     "    for p, nf in ((str(stem) + \".webp\", len(imgs)), (str(stem) + \".gif\", len(imgs)), (str(stem) + \"_strip.png\", len(pick))):\n"
     "        print(\"已写出 %s（%d 帧, %.0f KB）\" % (p, nf, Path(p).stat().st_size / 1024))"),
]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    p = HERE / "bb_fk_render.py"
    s = p.read_text(encoding="utf-8")
    if all(new in s for _, new in PAIRS):
        print("bb_fk_render.py: 已经打过, 跳过")
        return 0
    bak = HERE / "bb_fk_render.py.bak-1221-quality"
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
