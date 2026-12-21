#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""补丁 (2026-12-22, 幂等): bb_fk_render.py —— 接 patch_fk_render_1222g.py。合成出来的接触阴影边缘是锯齿状的
(阴影贴图的有效分辨率不高, 640 px 画面上一级台阶约 4 px)。把“被影子压到几成”这张图先做 1.5 px 高斯模糊再合成, 影边就柔了。
备份: bb_fk_render.py.bak-1222-shadowblur
用法: python decel_fall\patch_fk_render_1222h.py"""
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PAIRS = [
    ('from PIL import Image, ImageDraw\n', 'from PIL import Image, ImageDraw, ImageFilter\n'),
    ('    duck = (seg[:, :, 1] == int(mujoco.mjtObj.mjOBJ_GEOM)) & (seg[:, :, 0] != fid) & (seg[:, :, 0] >= 0)\n'
     '    s = np.clip(sh / np.maximum(out, 1.0), 0.0, 1.0).min(axis=2)          # 这格地面被影子压到亮处的几成 (没影子 = 1; 天空两遍一样也是 1)\n',
     '    duck = (seg[:, :, 1] == int(mujoco.mjtObj.mjOBJ_GEOM)) & (seg[:, :, 0] != fid) & (seg[:, :, 0] >= 0)\n'
     '    s = np.clip(sh / np.maximum(out, 1.0), 0.0, 1.0).min(axis=2)          # 这格地面被影子压到亮处的几成 (没影子 = 1; 天空两遍一样也是 1)\n'
     '    s[duck] = 1.0                                                         # 鸭子身上的比值没有意义 (那一遍它自己就是花的), 糊之前先当成“没影子”, 免得往轮廓外渗黑边\n'),
    ('    s = np.clip(sh / np.maximum(out, 1.0), 0.0, 1.0).min(axis=2)          # 这格地面被影子压到亮处的几成 (没影子 = 1; 天空两遍一样也是 1)\n'
     '    s[duck] = 1.0                                                         # 鸭子身上的比值没有意义 (那一遍它自己就是花的), 糊之前先当成“没影子”, 免得往轮廓外渗黑边\n',
     '    s = np.clip(sh / np.maximum(out, 1.0), 0.0, 1.0).min(axis=2)          # 这格地面被影子压到亮处的几成 (没影子 = 1; 天空两遍一样也是 1)\n'
     '    s[duck] = 1.0                                                         # 鸭子身上的比值没有意义 (那一遍它自己就是花的), 糊之前先当成“没影子”, 免得往轮廓外渗黑边\n'
     '    s = np.asarray(Image.fromarray(s.astype(np.float32), mode="F").filter(ImageFilter.GaussianBlur(1.5)))   # 影边柔化: 阴影贴图的有效分辨率不高, 不糊的话边是一级 ~4 px 的锯齿\n'),
]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    p = HERE / "bb_fk_render.py"
    s = p.read_text(encoding="utf-8")
    if "ImageFilter.GaussianBlur(1.5)" in s:
        print("bb_fk_render.py: 已经打过, 跳过")
        return 0
    assert "SHADOW_K = 0.75" in s, "先打 patch_fk_render_1222g.py"
    bak = HERE / "bb_fk_render.py.bak-1222-shadowblur"
    if not bak.exists():
        shutil.copy2(p, bak)
        assert bak.exists(), "备份没写成"
    for old, new in PAIRS:
        n = s.count(old)
        assert n == 1, "待替换文本出现 %d 次 (应为 1): %r" % (n, old[:80])
        s = s.replace(old, new)
    p.write_text(s, encoding="utf-8")
    print("bb_fk_render.py: 已替换 %d 处, 备份 %s" % (len(PAIRS), bak.name))
    return 0


if __name__ == "__main__":
    sys.exit(main())
