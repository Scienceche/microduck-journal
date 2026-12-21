#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""探针 (2026-12-22; 离屏渲染): fk_probe6 看出斜视里阴影被“头灯” (跟着相机走、不投影) 冲淡 —— 这里把头灯调暗,
      配几组“灯随相机”的方位 / 仰角 / 曝光, 外加一组关雾的, 挑一组三个视角都清楚的。
用法: python decel_fall\fk_probe7.py   → sessions/fk_3d/_probe7.png"""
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
    m, data = fr.build_scene(meta)
    pts = np.concatenate([np.vstack(f["boxes"]) for f in frames if f["ok"]])
    W, H = 480, 300
    c, dist = fr.auto_camera(pts, W, H, float(m.vis.global_.fovy))
    i_stand = int(np.argmin([abs(f["wall"] - fv.parse_t("12-20 00:35:07.0", 2026)) if f["ok"] else 9 for f in frames]))
    i_lie = len(frames) - 1
    configs = [
        ("A: 灯=相机−60° 仰角55° 主光.40 环.20 头灯.12", dict(el_l=55, d_az=-60, diffuse=0.40, ambient=0.20, hl=0.12)),
        ("B: 同上 主光.50 环.25 头灯.08", dict(el_l=55, d_az=-60, diffuse=0.50, ambient=0.25, hl=0.08)),
        ("C: 灯=相机−60° 仰角45° 主光.50 环.25 头灯.08", dict(el_l=45, d_az=-60, diffuse=0.50, ambient=0.25, hl=0.08)),
        ("D: 灯=相机−35° 仰角45° 主光.50 环.25 头灯.08", dict(el_l=45, d_az=-35, diffuse=0.50, ambient=0.25, hl=0.08)),
        ("E: = C 且关雾", dict(el_l=45, d_az=-60, diffuse=0.50, ambient=0.25, hl=0.08, fog=False)),
        ("F: = C 且关头灯", dict(el_l=45, d_az=-60, diffuse=0.50, ambient=0.25, hl=0.0)),
    ]
    cams = [("iso 125°/22°", *fr.VIEWS["iso"]), ("side 90°/12°", *fr.VIEWS["side"]), ("front 180°/8°", *fr.VIEWS["front"])]
    ren = mujoco.Renderer(m, height=H, width=W)
    out = Image.new("RGB", (W * len(configs), 30 + H * 6), (255, 255, 255))
    dr = ImageDraw.Draw(out)
    for k, (name, _) in enumerate(configs):
        dr.text((W * k + 8, 6), name, fill=(20, 20, 20), font=fv.font(14))
    row = 0
    for cname, az, el in cams:
        for i in (i_stand, i_lie):
            cam = mujoco.MjvCamera()
            mujoco.mjv_defaultCamera(cam)
            cam.lookat[:] = c
            cam.distance = dist
            cam.azimuth, cam.elevation = az, el
            data.qpos[:] = fr.frame_qpos(z, i0 + i, A)
            for k, (name, cfg) in enumerate(configs):
                set_light(m, c, az, cfg["el_l"], cfg["d_az"], 10.0, cfg["diffuse"], cfg["ambient"])
                m.vis.headlight.diffuse[:] = [cfg["hl"]] * 3
                mujoco.mj_forward(m, data)
                ren.update_scene(data, camera=cam)
                if not cfg.get("fog", True):
                    ren.scene.flags[mujoco.mjtRndFlag.mjRND_FOG] = 0
                img = Image.fromarray(ren.render())
                d2 = ImageDraw.Draw(img)
                d2.text((8, H - 18), "%s  %s" % (cname, frames[i]["policy"]), fill=(20, 20, 20), font=fv.font(14))
                out.paste(img, (W * k, 30 + H * row))
            row += 1
    ren.close()
    p = HERE / "sessions" / "fk_3d" / "_probe7.png"
    out.save(p)
    print("已写出", p, out.size)
    return 0


if __name__ == "__main__":
    sys.exit(main())
