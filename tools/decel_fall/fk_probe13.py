#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""探针 (2026-12-22; 离屏渲染): fk_probe12 的 V5 (关 haze + 关背面剔除) 画面恢复正常 —— 这里把两个开关分开,
      并在仰角 12° 也各做一遍, 确认到底是哪一个、低仰角下是否也有同样的毛病。
用法: python decel_fall\fk_probe13.py   → sessions/fk_3d/_probe13.png"""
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
from fk_probe12 import scene  # noqa: E402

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
    sets = [("原样", ()), ("只关 haze", ("mjRND_HAZE",)), ("只关背面剔除", ("mjRND_CULL_FACE",)), ("两个都关", ("mjRND_HAZE", "mjRND_CULL_FACE"))]
    out = Image.new("RGB", (4 * W, 2 * H), (255, 255, 255))
    for r, el in enumerate((22.0, 12.0)):
        m, data = scene(meta, floor)
        c, dist = fr.auto_camera(pts, W, H, float(m.vis.global_.fovy))
        set_light(m, c, 125.0, 50.0, -35.0, 10.0, 0.55, 0.25)
        m.vis.headlight.diffuse[:] = [0.15] * 3
        cam = mujoco.MjvCamera()
        mujoco.mjv_defaultCamera(cam)
        cam.lookat[:] = c
        cam.distance = dist
        cam.azimuth, cam.elevation = 125.0, el
        data.qpos[:] = fr.frame_qpos(z, i0 + i, A)
        mujoco.mj_forward(m, data)
        for k, (name, off) in enumerate(sets):
            ren = mujoco.Renderer(m, height=H, width=W)
            ren.update_scene(data, camera=cam)
            for n in off:
                ren.scene.flags[getattr(R, n)] = 0
            img = Image.fromarray(ren.render())
            ren.close()
            ImageDraw.Draw(img).text((8, H - 20), "仰角 %g°  %s" % (el, name), fill=(20, 20, 20), font=fv.font(14))
            out.paste(img, (W * k, H * r))
    p = HERE / "sessions" / "fk_3d" / "_probe13.png"
    out.save(p)
    print("已写出", p, out.size)
    return 0


if __name__ == "__main__":
    sys.exit(main())
