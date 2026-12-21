#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""探针 (2026-12-22; 离屏渲染): fk_probe16 用分割渲染量出来 —— 相机仰角 22° 时, 鸭子所在的位置几乎全部像素被判给了地面
      (非地面像素只剩 6 个; 仰角 12° 时是 10561 个)。也就是地面的深度值跑到了鸭子前面, 不是光照 / 混合 / 开关的问题。
      这里试几种修法, 指标 = 非地面像素数 (应≈1 万) 和地面颜色混入比例 α (应≈0):
      S0 原样 | S1 znear/zfar 收窄 | S2 地面缩小到 1.2 m | S3 地面拆成 8×8 块小盒子 | S4 = S1 + 不抗锯齿; 另外用仰角 35° 复测 S0/S1/S3
用法: python decel_fall\fk_probe17.py   → sessions/fk_3d/_probe17.png"""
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
GREY = ([0.96, 0.965, 0.97], [0.875, 0.885, 0.90])


def scene(meta, floor=GREY, size=2.0, grid=0, znear=None, zfar=None, offsamples=4):
    mjT, mjB, mjG = mujoco.mjtTexture, mujoco.mjtBuiltin, mujoco.mjtGeom
    spec = mujoco.MjSpec.from_file(meta["model"])
    sky = spec.add_texture()
    sky.name, sky.type, sky.builtin = "fk_sky", mjT.mjTEXTURE_SKYBOX, mjB.mjBUILTIN_GRADIENT
    sky.rgb1, sky.rgb2, sky.width, sky.height = [0.985, 0.99, 1.0], [0.80, 0.82, 0.86], 256, 256
    gtex = spec.add_texture()
    gtex.name, gtex.type, gtex.builtin = "fk_grid", mjT.mjTEXTURE_2D, mjB.mjBUILTIN_CHECKER
    gtex.rgb1, gtex.rgb2, gtex.width, gtex.height = list(floor[0]), list(floor[1]), 64, 64
    mat = spec.add_material()
    mat.name, mat.texrepeat, mat.texuniform = "fk_floor_mat", [10.0, 10.0], True
    mat.textures[mujoco.mjtTextureRole.mjTEXROLE_RGB] = "fk_grid"
    ids = []
    if not grid:
        fl = spec.worldbody.add_geom()
        fl.name, fl.type, fl.size, fl.material = "fk_floor", mjG.mjGEOM_PLANE, [size, size, 0.05], "fk_floor_mat"
        fl.contype = fl.conaffinity = 0
        ids.append("fk_floor")
    else:
        half = size / grid
        for ix in range(-grid // 2, grid // 2):
            for iy in range(-grid // 2, grid // 2):
                b = spec.worldbody.add_geom()
                b.name, b.type = "fk_floor_%d_%d" % (ix, iy), mjG.mjGEOM_BOX
                b.size, b.pos, b.material = [half, half, 0.002], [(ix + 0.5) * 2 * half, (iy + 0.5) * 2 * half, -0.002], "fk_floor_mat"
                b.contype = b.conaffinity = 0
                ids.append(b.name)
    lg = spec.worldbody.add_light()
    lg.name, lg.cutoff, lg.exponent, lg.castshadow = "fk_light", 90.0, 0.0, True
    spec.visual.quality.offsamples = offsamples
    m = spec.compile()
    if znear:
        m.vis.map.znear = znear          # MjSpec 没有 .map, 只能在编译后的模型上设
    if zfar:
        m.vis.map.zfar = zfar
    m.vis.global_.offwidth, m.vis.global_.offheight = 1920, 1080
    m.geom_contype[:] = 0
    m.geom_conaffinity[:] = 0
    return m, mujoco.MjData(m), {m.geom(n).id for n in ids}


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
    q = fr.frame_qpos(z, i0 + i, A)
    W, H = 480, 300
    m, data, _ = scene(meta)
    c, dist = fr.auto_camera(pts, W, H, float(m.vis.global_.fovy))
    cases = [
        ("S0 原样 22°", dict(el=22.0)),
        ("S1 znear .05 / zfar 10, 22°", dict(el=22.0, znear=0.05, zfar=10.0)),
        ("S2 地面 1.2 m, 22°", dict(el=22.0, size=0.6)),
        ("S3 地面拆 8×8 盒子, 22°", dict(el=22.0, grid=8)),
        ("S4 = S1 + 不抗锯齿, 22°", dict(el=22.0, znear=0.05, zfar=10.0, offsamples=0)),
        ("S0 原样 35°", dict(el=35.0)),
        ("S1 znear .05 / zfar 10, 35°", dict(el=35.0, znear=0.05, zfar=10.0)),
        ("S3 地面拆 8×8 盒子, 35°", dict(el=35.0, grid=8)),
    ]
    out = Image.new("RGB", (4 * W, 30 + H * 2), (255, 255, 255))
    dr = ImageDraw.Draw(out)
    for k, (name, v) in enumerate(cases):
        m, data, floor_ids = scene(meta, **{kk: vv for kk, vv in v.items() if kk != "el"})
        set_light(m, c, 125.0, 50.0, -35.0, 10.0, 0.55, 0.25)
        m.vis.headlight.diffuse[:] = [0.15] * 3
        cam = mujoco.MjvCamera()
        mujoco.mjv_defaultCamera(cam)
        cam.lookat[:] = c
        cam.distance = dist
        cam.azimuth, cam.elevation = 125.0, v["el"]
        data.qpos[:] = q
        mujoco.mj_forward(m, data)
        ren = mujoco.Renderer(m, height=H, width=W)
        ren.update_scene(data, camera=cam)
        img = np.asarray(ren.render())
        ren.update_scene(data, camera=cam)
        ren.enable_segmentation_rendering()
        seg = ren.render()
        ren.disable_segmentation_rendering()
        ren.close()
        isfloor = np.isin(seg[:, :, 0], list(floor_ids))
        mask = (seg[:, :, 1] == int(mujoco.mjtObj.mjOBJ_GEOM)) & ~isfloor & (seg[:, :, 0] >= 0)
        print("%-30s 非地面像素 %5d  地面像素 %6d  鸭子区均值 RGB %s" % (name, int(mask.sum()), int(isfloor.sum()), np.round(img[mask].mean(axis=0), 1) if mask.any() else None))
        im = Image.fromarray(img)
        ImageDraw.Draw(im).text((8, H - 18), name, fill=(20, 20, 20), font=fv.font(14))
        out.paste(im, (W * (k % 4), 30 + H * (k // 4)))
    dr.text((8, 8), "仰角 22° (上排) / 35° (下排): 左起 S0 S1 S2 S3 | S0 S1 S3 -", fill=(20, 20, 20), font=fv.font(14))
    p = HERE / "sessions" / "fk_3d" / "_probe17.png"
    out.save(p)
    print("已写出", p, out.size)
    return 0


if __name__ == "__main__":
    sys.exit(main())
