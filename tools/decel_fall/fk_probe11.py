#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""探针 (2026-12-22; 离屏渲染): 斜视里鸭子被地面颜色“染透” (fk_probe10: 地面纯红 → 鸭子变红)。
      一次只动一个因素, 定位是相机仰角 / 方位、地面大小、反射、头灯高光、抗锯齿、阴影里的哪一个:
      E1 相机 125°/12°   E2 相机 90°/22°   E3 地面缩小到 0.6 m   E4 关反射   E5 头灯高光 0   E6 不抗锯齿   E7 关阴影   E0 原样 (125°/22°)
用法: python decel_fall\fk_probe11.py   → sessions/fk_3d/_probe11.png"""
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
from fk_probe8 import scene  # noqa: E402

HERE = Path(__file__).resolve().parent
R = mujoco.mjtRndFlag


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
    variants = [
        ("E0 原样 125°/22°", dict()),
        ("E1 相机 125°/12°", dict(az=125.0, el=12.0)),
        ("E2 相机 90°/22°", dict(az=90.0, el=22.0)),
        ("E3 地面缩到 0.6 m", dict(floor_size=0.6)),
        ("E4 关反射", dict(off=("mjRND_REFLECTION",))),
        ("E5 头灯高光 0", dict(hl_spec=0.0)),
        ("E6 不抗锯齿", dict(offsamples=0)),
        ("E7 关阴影", dict(off=("mjRND_SHADOW", "mjRND_CASTSHADOW"))),
    ]
    out = Image.new("RGB", (4 * W, 2 * H), (255, 255, 255))
    for k, (name, v) in enumerate(variants):
        m, data = scene(meta, *floor)
        fl = m.geom("fk_floor").id
        if "floor_size" in v:
            m.geom_size[fl][0] = m.geom_size[fl][1] = v["floor_size"]
        if "offsamples" in v:
            m.vis.quality.offsamples = v["offsamples"]
        c, dist = fr.auto_camera(pts, W, H, float(m.vis.global_.fovy))
        az, el = v.get("az", 125.0), v.get("el", 22.0)
        set_light(m, c, az, 50.0, -35.0, 10.0, 0.55, 0.25)
        m.vis.headlight.diffuse[:] = [0.15] * 3
        if "hl_spec" in v:
            m.vis.headlight.specular[:] = [v["hl_spec"]] * 3
        cam = mujoco.MjvCamera()
        mujoco.mjv_defaultCamera(cam)
        cam.lookat[:] = c
        cam.distance = dist
        cam.azimuth, cam.elevation = az, el
        data.qpos[:] = fr.frame_qpos(z, i0 + i, A)
        mujoco.mj_forward(m, data)
        ren = mujoco.Renderer(m, height=H, width=W)
        ren.update_scene(data, camera=cam)
        for n in v.get("off", ()):
            if hasattr(R, n):
                ren.scene.flags[getattr(R, n)] = 0
        img = Image.fromarray(ren.render())
        ren.close()
        ImageDraw.Draw(img).text((8, H - 20), name, fill=(20, 20, 20), font=fv.font(14))
        out.paste(img, (W * (k % 4), H * (k // 4)))
    p = HERE / "sessions" / "fk_3d" / "_probe11.png"
    out.save(p)
    print("已写出", p, out.size)
    return 0


if __name__ == "__main__":
    sys.exit(main())
