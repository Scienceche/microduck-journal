#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""探针 (2026-12-22; 离屏渲染): 读深度图 —— 最小场景里盒子中心那个像素, 在“正常”的相机 (仰角 14°) 和“出问题”的相机 (22°) 下
      深度各是多少、分割给的是谁。盒子离相机约 0.52 m, 它身后的地面更远; 如果出问题时中心像素深度反而更近 / 更远得离谱, 就是深度值本身错了。
      同时把同一相机下的颜色图存下来看。
用法: python decel_fall\fk_probe21.py   → sessions/fk_3d/_probe21.png"""
import sys
from pathlib import Path

import mujoco
import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fk_probe20 import HEAD, PLANE  # noqa: E402

HERE = Path(__file__).resolve().parent


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    m = mujoco.MjModel.from_xml_string(HEAD.format(floor=PLANE, vmap="", offs=4))
    data = mujoco.MjData(m)
    mujoco.mj_forward(m, data)
    m.vis.headlight.diffuse[:] = [0.15] * 3
    W, H = 320, 240
    out = Image.new("RGB", (2 * W, 3 * H), (255, 255, 255))
    for k, el in enumerate((14.0, 22.0)):
        cam = mujoco.MjvCamera()
        mujoco.mjv_defaultCamera(cam)
        cam.lookat[:] = [0.034, 0.033, 0.13]
        cam.distance = 0.52
        cam.azimuth = 125.0
        cam.elevation = el
        ren = mujoco.Renderer(m, height=H, width=W)
        ren.update_scene(data, camera=cam)
        col = ren.render()
        ren.update_scene(data, camera=cam)
        ren.enable_depth_rendering()
        dep = ren.render()
        ren.disable_depth_rendering()
        ren.update_scene(data, camera=cam)
        ren.enable_segmentation_rendering()
        seg = ren.render()
        ren.disable_segmentation_rendering()
        ren.close()
        cx, cy = W // 2, int(H * 0.55)
        print("仰角 %g°: 中心像素 颜色 %s  深度 %.3f m  分割 (id, type) %s | 全图深度 最小 %.3f 最大 %.3f | 盒子像素 %d" % (
            el, col[cy, cx].tolist(), float(dep[cy, cx]), seg[cy, cx].tolist(), float(dep.min()), float(dep.max()),
            int(((seg[:, :, 1] == int(mujoco.mjtObj.mjOBJ_GEOM)) & (seg[:, :, 0] != m.geom("floor").id) & (seg[:, :, 0] >= 0)).sum())))
        # 沿图像中线一列, 从上到下每隔 20 行打印深度和分割 id
        print("   中线一列 (行: 深度 / id):", "  ".join("%d:%.2f/%d" % (y, float(dep[y, cx]), int(seg[y, cx, 0])) for y in range(40, H, 20)))
        im = Image.fromarray(col)
        ImageDraw.Draw(im).text((8, H - 18), "仰角 %g° 颜色" % el, fill=(20, 20, 20))
        out.paste(im, (W * k, 0))
        d8 = (255 * (dep - dep.min()) / max(1e-6, dep.max() - dep.min())).astype(np.uint8)
        im2 = Image.fromarray(np.stack([d8] * 3, axis=2))
        ImageDraw.Draw(im2).text((8, H - 18), "深度 (近黑远白)", fill=(255, 0, 0))
        out.paste(im2, (W * k, H))
        s = ((seg[:, :, 0].astype(np.int64) * 37 + seg[:, :, 1] * 11) % 256).astype(np.uint8)
        im3 = Image.fromarray(np.stack([s] * 3, axis=2))
        ImageDraw.Draw(im3).text((8, H - 18), "分割 id", fill=(255, 0, 0))
        out.paste(im3, (W * k, 2 * H))
    p = HERE / "sessions" / "fk_3d" / "_probe21.png"
    out.save(p)
    print("已写出", p, out.size)
    return 0


if __name__ == "__main__":
    sys.exit(main())
