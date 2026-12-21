#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""探针 (2026-12-22; 离屏渲染): 相机仰角扫描 —— 非地面像素数在哪个体仰角开始掉到 0 (fk_probe16/17: 12° 正常 1 万, 22° 只剩 6 个)。
      再看这个门槛是否随“注视点高度”“相机距离”“方位角”移动。
用法: python decel_fall\fk_probe18.py"""
import json
import sys
from pathlib import Path

import mujoco
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bb_fk_render as fr  # noqa: E402
import bb_fk_view as fv  # noqa: E402
from fk_probe6 import set_light  # noqa: E402
from fk_probe12 import scene  # noqa: E402

HERE = Path(__file__).resolve().parent
GREY = ([0.96, 0.965, 0.97], [0.875, 0.885, 0.90])


def count(m, data, cam, q, fl):
    data.qpos[:] = q
    mujoco.mj_forward(m, data)
    ren = mujoco.Renderer(m, height=240, width=320)
    ren.update_scene(data, camera=cam)
    ren.enable_segmentation_rendering()
    seg = ren.render()
    ren.close()
    mask = (seg[:, :, 1] == int(mujoco.mjtObj.mjOBJ_GEOM)) & (seg[:, :, 0] != fl) & (seg[:, :, 0] >= 0)
    return int(mask.sum())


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
    m, data = scene(meta, GREY)
    fl = m.geom("fk_floor").id
    c, dist = fr.auto_camera(pts, 480, 300, float(m.vis.global_.fovy))
    set_light(m, c, 125.0, 50.0, -35.0, 10.0, 0.55, 0.25)
    m.vis.headlight.diffuse[:] = [0.15] * 3
    print("auto_camera: lookat %s dist %.3f" % (np.round(c, 3), dist))

    def run(label, az, els, lookat, d):
        cam = mujoco.MjvCamera()
        mujoco.mjv_defaultCamera(cam)
        cam.lookat[:] = lookat
        cam.distance = d
        cam.azimuth = az
        res = []
        for el in els:
            cam.elevation = el
            res.append("%g°:%d" % (el, count(m, data, cam, q, fl)))
        print("%-34s %s" % (label, "  ".join(res)))

    els = [10, 14, 16, 17, 18, 19, 20, 21, 22, 25, 30]
    run("方位 125°, 注视点 %.2f m, 距离 %.2f" % (c[2], dist), 125.0, els, c, dist)
    run("方位 90°", 90.0, els, c, dist)
    run("方位 0°", 0.0, els, c, dist)
    run("方位 180°", 180.0, els, c, dist)
    low = c.copy()
    low[2] = 0.05
    run("方位 125°, 注视点降到 0.05 m", 125.0, els, low, dist)
    hi = c.copy()
    hi[2] = 0.30
    run("方位 125°, 注视点升到 0.30 m", 125.0, els, hi, dist)
    run("方位 125°, 距离 1.5 m", 125.0, els, c, 1.5)
    run("方位 125°, 距离 0.3 m", 125.0, els, c, 0.3)
    return 0


if __name__ == "__main__":
    sys.exit(main())
