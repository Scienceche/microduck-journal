#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""补丁 (2026-12-22, 幂等): bb_fk_render.py —— 接 patch_fk_render_1222h.py。上一版用 PIL 的 GaussianBlur 糊 "F" 模式图,
PIL 直接报 ValueError: image has wrong mode (GaussianBlur 不支持单精度浮点图)。改用 scipy.ndimage.gaussian_filter (训练环境本来就有 scipy)。
备份: bb_fk_render.py.bak-1222-shadowblur2
用法: python decel_fall\patch_fk_render_1222i.py"""
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PAIRS = [
    ('from PIL import Image, ImageDraw, ImageFilter\n', 'from PIL import Image, ImageDraw\n'),
    ('import mujoco\nimport numpy as np\n', 'import mujoco\nimport numpy as np\nfrom scipy.ndimage import gaussian_filter\n'),
    ('    s = np.asarray(Image.fromarray(s.astype(np.float32), mode="F").filter(ImageFilter.GaussianBlur(1.5)))   # 影边柔化: 阴影贴图的有效分辨率不高, 不糊的话边是一级 ~4 px 的锯齿\n',
     '    s = gaussian_filter(s, 1.5)                                          # 影边柔化: 阴影贴图的有效分辨率不高, 不糊的话边是一级 ~4 px 的锯齿\n'),
]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    p = HERE / "bb_fk_render.py"
    s = p.read_text(encoding="utf-8")
    if "s = gaussian_filter(s, 1.5)" in s:
        print("bb_fk_render.py: 已经打过, 跳过")
        return 0
    assert "s[duck] = 1.0" in s, "先打 patch_fk_render_1222h.py"
    bak = HERE / "bb_fk_render.py.bak-1222-shadowblur2"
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
