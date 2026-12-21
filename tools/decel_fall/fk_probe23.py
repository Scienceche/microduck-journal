#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""探针 (2026-12-22; 离屏渲染): 在真实场景 (训练仓库 MJCF + 地面) 里复核 —— znear 调大后, 斜视仰角 16–45° 下鸭子像素数是否恢复正常。
      指标: 分割渲染里“非地面”像素数 (仰角 12° 时约 1 万 @480×300)。
用法: python decel_fall\fk_probe23.py"""
import json
import sys
from pathlib import Path

import mujoco
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bb_fk_render as fr  # noqa: E402
import bb_fk_view as fv  # noqa: E402

HERE = Path(__file__).resolve().parent


def count(ren, data, cam, fl):
    ren.update_scene(data, camera=cam)
    ren.enable_segmentation_rendering()
    seg = ren.render()
    ren.disable_segmentation_rendering()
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
    i_stand = int(np.argmin([abs(f["wall"] - fv.parse_t("12-20 00:35:07.0", 2026)) if f["ok"] else 9 for f in frames]))
    m, data = fr.build_scene(meta)
    fl = m.geom("fk_floor").id
    W, H = 480, 300
    c, dist = fr.auto_camera(pts, W, H, float(m.vis.global_.fovy))
    ren = mujoco.Renderer(m, height=H, width=W)
    for tag, ii in (("站", i_stand), ("躺", len(frames) - 1)):
        data.qpos[:] = fr.frame_qpos(z, i0 + ii, A)
        mujoco.mj_forward(m, data)
        for zn in (0.01, 0.3, 0.4, 0.6):
            m.vis.map.znear = zn
            cam = mujoco.MjvCamera()
            mujoco.mjv_defaultCamera(cam)
            cam.lookat[:] = c
            cam.distance = dist
            cam.azimuth = 125.0
            res = []
            for el in (12, 16, 22, 30, 45):
                cam.elevation = el
                res.append("%g°:%d" % (el, count(ren, data, cam, fl)))
            print("%s 帧 znear %-4g (近平面 %.3f m): %s" % (tag, zn, zn * m.stat.extent, "  ".join(res)))
    ren.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
