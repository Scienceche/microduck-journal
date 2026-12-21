#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""探针 (2026-12-22; 离屏渲染): 相机仰角 22° 时鸭子被地面颜色染透 (fk_probe11: 同方位 12° 就正常)。
      再拆一层, 看是不是“平面地面”这种几何的画法问题:
      V0 原样 (平面 2×2 m)   V1 鸭子悬空 +0.3 m   V2 地面换成薄盒子 (不是 plane)   V3 无限大平面 (size 0)
      V4 关天空盒              V5 关 haze + 关背面剔除
用法: python decel_fall\fk_probe12.py   → sessions/fk_3d/_probe12.png"""
import json
import sys
from pathlib import Path

import mujoco
import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bb_fk_render as fr  # noqa: E402
import bb_fk_view as fv  # noqa: E402
from fk_probe6 import set_light  # noqa: E402

HERE = Path(__file__).resolve().parent
R = mujoco.mjtRndFlag


def scene(meta, floor, kind="plane", size=2.0):
    mjT, mjB, mjG = mujoco.mjtTexture, mujoco.mjtBuiltin, mujoco.mjtGeom
    spec = mujoco.MjSpec.from_file(meta["model"])
    sky = spec.add_texture()
    sky.name, sky.type, sky.builtin = "fk_sky", mjT.mjTEXTURE_SKYBOX, mjB.mjBUILTIN_GRADIENT
    sky.rgb1, sky.rgb2, sky.width, sky.height = [0.985, 0.99, 1.0], [0.80, 0.82, 0.86], 256, 256
    grid = spec.add_texture()
    grid.name, grid.type, grid.builtin = "fk_grid", mjT.mjTEXTURE_2D, mjB.mjBUILTIN_CHECKER
    grid.rgb1, grid.rgb2, grid.width, grid.height = list(floor[0]), list(floor[1]), 64, 64
    mat = spec.add_material()
    mat.name, mat.texrepeat, mat.texuniform = "fk_floor_mat", [10.0, 10.0], True
    mat.textures[mujoco.mjtTextureRole.mjTEXROLE_RGB] = "fk_grid"
    fl = spec.worldbody.add_geom()
    fl.name, fl.material = "fk_floor", "fk_floor_mat"
    fl.contype = fl.conaffinity = 0
    if kind == "plane":
        fl.type, fl.size = mjG.mjGEOM_PLANE, [size, size, 0.05]
    else:
        fl.type, fl.size, fl.pos = mjG.mjGEOM_BOX, [size, size, 0.005], [0.0, 0.0, -0.005]
    lg = spec.worldbody.add_light()
    lg.name, lg.cutoff, lg.exponent, lg.castshadow = "fk_light", 90.0, 0.0, True
    spec.visual.quality.offsamples = 4
    m = spec.compile()
    m.vis.global_.offwidth, m.vis.global_.offheight = 1920, 1080
    m.geom_contype[:] = 0
    m.geom_conaffinity[:] = 0
    return m, mujoco.MjData(m)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    fk = HERE / "sessions" / "fk_3d" / "blackbox_1220"
    z = np.load(fk / "fk_frames.npz", allow_pickle=False)
    meta = json.loads(str(z["meta"]))
    fv.IDX.update({n: i for i, n in enumerate(meta["body_names"])})
    fv.VB[:] = [b for b in fv.VB_ORDER if b in meta["visual_boxes"]]
    i0, i1 = fv.pick_window(z, "12-20 00:35:07", 5.0)
    frames = fv.build(z, meta, i0, i1)
    yaw = np.radians(z["yaw"][i0:i1].astype(np.float64))
    A = fr.rz(-(yaw[np.isfinite(yaw)][0]))
    pts = np.concatenate([np.vstack(f["boxes"]) for f in frames if f["ok"]])
    i = int(np.argmin([abs(f["wall"] - fv.parse_t("12-20 00:35:07.0", 2026)) if f["ok"] else 9 for f in frames]))
    W, H = 640, 400
    floor = ([0.96, 0.965, 0.97], [0.875, 0.885, 0.90])
    az, el = 125.0, 22.0
    variants = [
        ("V0 原样 (平面 2×2 m)", dict()),
        ("V1 鸭子悬空 +0.3 m", dict(dz=0.3)),
        ("V2 地面换成薄盒子", dict(kind="box")),
        ("V3 无限大平面", dict(size=0.0)),
        ("V4 关天空盒", dict(off=("mjRND_SKYBOX",))),
        ("V5 关 haze + 关背面剔除", dict(off=("mjRND_HAZE", "mjRND_CULL_FACE"))),
    ]
    out = Image.new("RGB", (3 * W, 2 * H), (255, 255, 255))
    for k, (name, v) in enumerate(variants):
        m, data = scene(meta, floor, v.get("kind", "plane"), v.get("size", 2.0))
        c, dist = fr.auto_camera(pts, W, H, float(m.vis.global_.fovy))
        set_light(m, c, az, 50.0, -35.0, 10.0, 0.55, 0.25)
        m.vis.headlight.diffuse[:] = [0.15] * 3
        cam = mujoco.MjvCamera()
        mujoco.mjv_defaultCamera(cam)
        cam.lookat[:] = c
        cam.distance = dist
        cam.azimuth, cam.elevation = az, el
        q = fr.frame_qpos(z, i0 + i, A)
        q[2] += v.get("dz", 0.0)
        data.qpos[:] = q
        mujoco.mj_forward(m, data)
        ren = mujoco.Renderer(m, height=H, width=W)
        ren.update_scene(data, camera=cam)
        for n in v.get("off", ()):
            ren.scene.flags[getattr(R, n)] = 0
        img = Image.fromarray(ren.render())
        ren.close()
        ImageDraw.Draw(img).text((8, H - 20), name, fill=(20, 20, 20), font=fv.font(14))
        out.paste(img, (W * (k % 3), H * (k // 3)))
    p = HERE / "sessions" / "fk_3d" / "_probe12.png"
    out.save(p)
    print("已写出", p, out.size)
    return 0


if __name__ == "__main__":
    sys.exit(main())
