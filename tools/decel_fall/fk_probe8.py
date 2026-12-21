#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""探针 (2026-12-22; 离屏渲染): 斜视画面发灰 (fk_probe7): 地面是中灰、鸭子背光面发白没层次。
      这里把地面调亮、主光挪到相机侧前方 (可见面受光)、头灯补一点, 配 4 组看哪组斜视 / 侧视都清楚。
用法: python decel_fall\fk_probe8.py   → sessions/fk_3d/_probe8.png"""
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


def scene(meta, floor1, floor2):
    """同 bb_fk_render.build_scene, 只是地面两种颜色可调 (灯的摆法随后用 set_light 设)。"""
    mjT, mjB, mjG = mujoco.mjtTexture, mujoco.mjtBuiltin, mujoco.mjtGeom
    spec = mujoco.MjSpec.from_file(meta["model"])
    sky = spec.add_texture()
    sky.name, sky.type, sky.builtin = "fk_sky", mjT.mjTEXTURE_SKYBOX, mjB.mjBUILTIN_GRADIENT
    sky.rgb1, sky.rgb2, sky.width, sky.height = [0.985, 0.99, 1.0], [0.80, 0.82, 0.86], 256, 256
    grid = spec.add_texture()
    grid.name, grid.type, grid.builtin = "fk_grid", mjT.mjTEXTURE_2D, mjB.mjBUILTIN_CHECKER
    grid.rgb1, grid.rgb2, grid.width, grid.height = list(floor1), list(floor2), 64, 64
    mat = spec.add_material()
    mat.name, mat.texrepeat, mat.texuniform = "fk_floor_mat", [10.0, 10.0], True
    mat.textures[mujoco.mjtTextureRole.mjTEXROLE_RGB] = "fk_grid"
    fl = spec.worldbody.add_geom()
    fl.name, fl.type, fl.size, fl.material = "fk_floor", mjG.mjGEOM_PLANE, [2.0, 2.0, 0.05], "fk_floor_mat"
    fl.contype = fl.conaffinity = 0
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
    W, H = 480, 300
    i_stand = int(np.argmin([abs(f["wall"] - fv.parse_t("12-20 00:35:07.0", 2026)) if f["ok"] else 9 for f in frames]))
    bright = ([0.96, 0.965, 0.97], [0.875, 0.885, 0.90])
    old = ([0.91, 0.915, 0.925], [0.81, 0.82, 0.84])
    configs = [
        ("G: 灯=相机−35° 仰角50° 主光.55 环.25 头灯.15 地面亮", dict(el_l=50, d_az=-35, diffuse=0.55, ambient=0.25, hl=0.15, floor=bright)),
        ("H: 灯=相机−50° 仰角50° 其余同 G", dict(el_l=50, d_az=-50, diffuse=0.55, ambient=0.25, hl=0.15, floor=bright)),
        ("I: 灯=相机−35° 仰角50° 主光.55 环.32 头灯.18 地面亮", dict(el_l=50, d_az=-35, diffuse=0.55, ambient=0.32, hl=0.18, floor=bright)),
        ("J: 灯=相机+35° 仰角50° 其余同 G", dict(el_l=50, d_az=35, diffuse=0.55, ambient=0.25, hl=0.15, floor=bright)),
        ("对照: 现状 (固定灯 / 头灯.4 / 地面原色)", dict(el_l=None, floor=old)),
    ]
    cams = [("iso 125°/22°", *fr.VIEWS["iso"]), ("side 90°/12°", *fr.VIEWS["side"])]
    out = Image.new("RGB", (W * len(configs), 30 + H * 4), (255, 255, 255))
    dr = ImageDraw.Draw(out)
    for k, (name, _) in enumerate(configs):
        dr.text((W * k + 8, 6), name, fill=(20, 20, 20), font=fv.font(14))
    row = 0
    for cname, az, el in cams:
        for i in (i_stand, len(frames) - 1):
            for k, (name, cfg) in enumerate(configs):
                m, data = scene(meta, *cfg["floor"])
                c, dist = fr.auto_camera(pts, W, H, float(m.vis.global_.fovy))
                cam = mujoco.MjvCamera()
                mujoco.mjv_defaultCamera(cam)
                cam.lookat[:] = c
                cam.distance = dist
                cam.azimuth, cam.elevation = az, el
                data.qpos[:] = fr.frame_qpos(z, i0 + i, A)
                if cfg["el_l"] is not None:
                    set_light(m, c, az, cfg["el_l"], cfg["d_az"], 10.0, cfg["diffuse"], cfg["ambient"])
                    m.vis.headlight.diffuse[:] = [cfg["hl"]] * 3
                mujoco.mj_forward(m, data)
                ren = mujoco.Renderer(m, height=H, width=W)
                ren.update_scene(data, camera=cam)
                img = Image.fromarray(ren.render())
                ren.close()
                ImageDraw.Draw(img).text((8, H - 18), "%s  %s" % (cname, frames[i]["policy"]), fill=(20, 20, 20), font=fv.font(14))
                out.paste(img, (W * k, 30 + H * row))
            row += 1
    p = HERE / "sessions" / "fk_3d" / "_probe8.png"
    out.save(p)
    print("已写出", p, out.size)
    return 0


if __name__ == "__main__":
    sys.exit(main())
