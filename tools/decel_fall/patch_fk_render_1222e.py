#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""补丁 (2026-12-22, 幂等): bb_fk_render.py 灯光定稿 —— fk_probe25 (深度修好之后重新比了 4 组 × 4 个视角, 取 L3):
      主光 = 相机方位 +40°、仰角 35° (仰角 50° 时大头把身子全挡在阴影里), 主光 0.50 / 环境 0.25 / 头灯 0.25。
      同时把 patch_fk_render_1222.py 说明里“根因是 mjRND_HAZE”的错误结论改成事后查明的结论 (脚本本身已执行过, 不重跑)。
备份: bb_fk_render.py.bak-1222-l3, patch_fk_render_1222.py.bak-1222-note"""
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
JOBS = [
    ("bb_fk_render.py", "bb_fk_render.py.bak-1222-l3", [
        ("LIGHT_DAZ, LIGHT_EL, LIGHT_DIST = -35.0, 50.0, 10.0                           # 主光: 方位 = 相机方位 −35°, 仰角 50°, 离注视点 10 m (光锥内不衰减 ≈ 平行光)\n",
         "LIGHT_DAZ, LIGHT_EL, LIGHT_DIST = 40.0, 35.0, 10.0                            # 主光: 方位 = 相机方位 +40°, 仰角 35°, 离注视点 10 m (光锥内不衰减 ≈ 平行光)\n"
         "                                                                            #       (fk_probe25: 仰角 50° 时大头把身子全挡在阴影里, 鸭子整体偏暗; 35° + 从另一侧打光最清楚)\n"),
        ("LIGHT_DIFFUSE, LIGHT_AMBIENT, HEADLIGHT = 0.55, 0.25, 0.15                     # 曝光 (fk_probe8 G 组): 头灯跟相机走又不投影, 太亮会冲淡接触阴影\n",
         "LIGHT_DIFFUSE, LIGHT_AMBIENT, HEADLIGHT = 0.50, 0.25, 0.25                     # 曝光 (fk_probe25 L3 组, 深度问题修好之后重选)\n"),
    ]),
    ("patch_fk_render_1222.py", "patch_fk_render_1222.py.bak-1222-note", [
        ("  • 斜视 (仰角 22°) 画面发灰、鸭子像半透明、脚下没阴影 —— 根因是渲染开关 mjRND_HAZE (这个版本的 Renderer 默认开):\n"
         "    地面染红鸭子就变红 (probe10); 同方位仰角降到 12° 就正常 (probe11); 只关 haze 立刻恢复鲜亮 + 接触阴影 (probe13)。关背面剔除 / 雾 / 反射都没用。\n",
         "  • 斜视 (仰角 22°) 画面发灰、鸭子像半透明、脚下没阴影 —— 当时归因于渲染开关 mjRND_HAZE, **后来查明是错的**:\n"
         "    把 probe13 放大逐格看, 关 haze 并没有用; fk_probe16–24 用分割渲染数像素、换最小场景才定位到真因 —— 这个 MuJoCo 版本在本机上\n"
         "    相机仰角 ≥16° 时深度失准 (默认近平面 5 mm), 只有近平面 znear 和相机仰角有影响。修法与自检见 patch_fk_render_1222b/c/d。\n"),
    ]),
]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    for name, bakname, pairs in JOBS:
        p = HERE / name
        s = p.read_text(encoding="utf-8")
        if all(new in s for _, new in pairs):
            print("%s: 已经打过, 跳过" % name)
            continue
        bak = HERE / bakname
        if not bak.exists():
            shutil.copy2(p, bak)
            assert bak.exists(), "备份没写成"
        for old, new in pairs:
            n = s.count(old)
            assert n == 1, "%s: 待替换文本出现 %d 次 (应为 1): %r" % (name, n, old[:60])
            s = s.replace(old, new)
        p.write_text(s, encoding="utf-8")
        print("%s: 已替换 %d 处, 备份 %s" % (name, len(pairs), bak.name))
    return 0


if __name__ == "__main__":
    sys.exit(main())
