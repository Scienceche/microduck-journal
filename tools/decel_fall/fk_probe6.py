#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""探针 (2026-12-22; 离屏渲染, 不开窗口): 同一帧同一相机, 换 5 种灯光摆法, 看哪种斜视时脚下有清楚的接触阴影。
为什么: 验收说真实网格斜视条带里看不到接触阴影 (侧视条带里有)。灯光现在是世界系里固定的一盏远聚光灯, 斜视相机的方位一换,
      阴影就落到鸭子身后 / 画面外, 或者被头灯冲淡。
用法: python decel_fall\fk_probe6.py   → sessions/fk_3d/_probe6.png"""
import json
import math
import sys
from pathlib import Path

import mujoco
import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bb_fk_render as fr  # noqa: E402
import bb_fk_view as fv  # noqa: E402

HERE = Path(__file__).resolve().parent


def set_light(m, lookat, az_cam, el_l, d_az, dist, diffuse, ambient, cutoff=90.0):
    """灯放在“相机方位角 + d_az”的方向上、仰角 el_l、离注视点 dist 米, 照向注视点。"""
    a = math.radians(az_cam + d_az)
    L = np.array([math.cos(a) * math.cos(math.radians(el_l)), math.sin(a) * math.cos(math.radians(el_l)), math.sin(math.radians(el_l))])
    lid = m.light("fk_light").id
    m.light_pos[lid] = np.asarray(lookat) + dist * L
    m.light_dir[lid] = -L
    m.light_cutoff[lid] = cutoff
    m.light_diffuse[lid] = [diffuse] * 3
    m.light_ambient[lid] = [ambient] * 3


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
    # 取两帧: 站着 (00:35:07) 和 躺着 (窗口最后一帧)
    i_stand = int(np.argmin([abs(f["wall"] - fv.parse_t("12-20 00:35:07.0", 2026)) if f["ok"] else 9 for f in frames]))
    i_lie = len(frames) - 1
    configs = [
        ("现状: 世界系固定灯", dict(d_az=None)),
        ("灯 = 相机方位 −60°, 仰角 55°", dict(el_l=55, d_az=-60, dist=10, diffuse=0.40, ambient=0.20)),
        ("灯 = 相机方位 +60°, 仰角 55°", dict(el_l=55, d_az=60, dist=10, diffuse=0.40, ambient=0.20)),
        ("灯 = 相机方位 −60°, 仰角 40°, 近灯", dict(el_l=40, d_az=-60, dist=1.2, diffuse=0.55, ambient=0.10, cutoff=70)),
        ("现状灯 + 头灯关", dict(d_az=None, headlight_off=True)),
    ]
    cams = [("iso 125°/22°", *fr.VIEWS["iso"]), ("side 90°/12°", *fr.VIEWS["side"]), ("front 180°/8°", *fr.VIEWS["front"])]
    ren = mujoco.Renderer(m, height=H, width=W)
    out = Image.new("RGB", (W * len(configs), 30 + H * (len(cams) * 2)), (255, 255, 255))
    dr = ImageDraw.Draw(out)
    for k, (name, _) in enumerate(configs):
        dr.text((W * k + 8, 6), name, fill=(20, 20, 20), font=fv.font(15))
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
                m.light_pos[0] = [3.0, -6.0, 7.4]
                m.light_dir[0] = [-0.3, 0.6, -0.74]
                m.light_cutoff[0] = 90.0
                m.light_diffuse[0] = [0.40] * 3
                m.light_ambient[0] = [0.20] * 3
                m.vis.headlight.diffuse[:] = [0.4, 0.4, 0.4]
                if cfg.get("d_az") is not None:
                    set_light(m, c, az, cfg["el_l"], cfg["d_az"], cfg["dist"], cfg["diffuse"], cfg["ambient"], cfg.get("cutoff", 90.0))
                if cfg.get("headlight_off"):
                    m.vis.headlight.diffuse[:] = [0.0, 0.0, 0.0]
                mujoco.mj_forward(m, data)
                ren.update_scene(data, camera=cam)
                img = Image.fromarray(ren.render())
                d2 = ImageDraw.Draw(img)
                d2.text((8, H - 18), "%s  %s  h=%.1f" % (cname, frames[i]["policy"], 1000 * frames[i]["h"]), fill=(20, 20, 20), font=fv.font(14))
                out.paste(img, (W * k, 30 + H * row))
            row += 1
    ren.close()
    p = HERE / "sessions" / "fk_3d" / "_probe6.png"
    out.save(p)
    print("已写出", p, out.size)
    return 0


if __name__ == "__main__":
    sys.exit(main())
