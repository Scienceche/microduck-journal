#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""探针 (2026-12-21; 只读): bb_fk_render 的场景里前景地面发黑、天空发黑, 逐项关掉看是谁的锅。
四种场景同机位并排: 原样 / 关阴影 / 关自加灯光 (只留 MuJoCo 头灯) / 地面不用贴图材质。
用法: python decel_fall\fk_probe4.py"""
import sys
from pathlib import Path

import mujoco
import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bb_fk_render as fr  # noqa: E402
import bb_fk_view as fv  # noqa: E402

HERE = Path(__file__).resolve().parent


def variant(meta, shadow, light, floor_mat, sky):
    spec = mujoco.MjSpec.from_file(meta["model"])
    if sky:
        t = spec.add_texture()
        t.name = "fk_sky"
        t.type = mujoco.mjtTexture.mjTEXTURE_SKYBOX
        t.builtin = mujoco.mjtBuiltin.mjBUILTIN_GRADIENT
        t.rgb1 = [0.985, 0.99, 1.0]
        t.rgb2 = [0.80, 0.82, 0.86]
        t.width = t.height = 256
    if floor_mat:
        g = spec.add_texture()
        g.name = "fk_grid"
        g.type = mujoco.mjtTexture.mjTEXTURE_2D
        g.builtin = mujoco.mjtBuiltin.mjBUILTIN_CHECKER
        g.rgb1 = [0.955, 0.96, 0.97]
        g.rgb2 = [0.885, 0.895, 0.915]
        g.width = g.height = 64
        mt = spec.add_material()
        mt.name = "fk_floor_mat"
        mt.textures[mujoco.mjtTextureRole.mjTEXROLE_RGB] = "fk_grid"
        mt.texrepeat = [20.0, 20.0]
        mt.texuniform = True
    fl = spec.worldbody.add_geom()
    fl.name = "fk_floor"
    fl.type = mujoco.mjtGeom.mjGEOM_PLANE
    fl.size = [2.0, 2.0, 0.05]
    fl.rgba = [0.93, 0.94, 0.95, 1]
    fl.material = "fk_floor_mat" if floor_mat else ""
    fl.contype = fl.conaffinity = 0
    if light:
        lg = spec.worldbody.add_light()
        lg.name = "fk_light"
        lg.pos = [0.6, -1.2, 1.5]
        lg.dir = [-0.3, 0.6, -0.74]
        lg.diffuse = [0.7, 0.7, 0.7]
        lg.ambient = [0.35, 0.35, 0.35]
        lg.castshadow = bool(shadow)
    m = spec.compile()
    m.geom_contype[:] = 0
    m.geom_conaffinity[:] = 0
    return m, mujoco.MjData(m)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    fk = HERE / "sessions" / "fk_3d" / "blackbox_1220"
    z = np.load(fk / "fk_frames.npz", allow_pickle=False)
    import json
    meta = json.loads(str(z["meta"]))
    i0, i1 = fv.pick_window(z, "12-20 00:35:04", 2.0)
    frames = fv.build(z, meta, i0, i1)
    yaw = np.radians(z["yaw"][i0:i1].astype(np.float64))      # npz 存的是度
    A = fr.rz(-(yaw[np.isfinite(yaw)][0]))
    q = fr.frame_qpos(z, i0 + 25, A)
    W, H = 480, 300
    out = Image.new("RGB", (2 * W, 2 * H + 52), (255, 255, 255))
    dr = ImageDraw.Draw(out)
    for k, (name, shadow, light, fmat, sky) in enumerate((
            ("原样 (阴影+灯光+贴图地面+天空)", True, True, True, True),
            ("关阴影", False, True, True, True),
            ("关自加灯光 (只留头灯)", True, False, True, True),
            ("地面不用贴图材质", True, True, False, True))):
        m, d = variant(meta, shadow, light, fmat, sky)
        d.qpos[:] = q
        mujoco.mj_forward(m, d)
        ren = mujoco.Renderer(m, height=H, width=W)
        cam = mujoco.MjvCamera()
        mujoco.mjv_defaultCamera(cam)
        cam.lookat[:] = [0.0, 0.0, 0.17]
        cam.distance = 0.63
        cam.azimuth = 90
        cam.elevation = 12
        ren.update_scene(d, camera=cam)
        img = Image.fromarray(ren.render())
        out.paste(img, (W * (k % 2), 26 + H * (k // 2)))
        dr.text((W * (k % 2) + 8, 26 + H * (k // 2) - 20), name, fill=(0, 0, 0), font=fv.font(15))
        if k == 0:
            print("ntex %d  tex_type %s  skybox texid %d" % (m.ntex, m.tex_type.tolist(), mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_TEXTURE, "fk_sky")))
            print("headlight ambient %s diffuse %s" % (np.round(m.vis.headlight.ambient, 3), np.round(m.vis.headlight.diffuse, 3)))
            print("map znear %.4f zfar %.2f haze %.3f shadowclip %.2f shadowscale %.2f" % (
                m.vis.map.znear, m.vis.map.zfar, m.vis.map.haze, m.vis.map.shadowclip, m.vis.map.shadowscale))
    p = HERE / "sessions" / "fk_3d" / "_probe4.png"
    out.save(p)
    print("已写出", p)


if __name__ == "__main__":
    sys.exit(main())
