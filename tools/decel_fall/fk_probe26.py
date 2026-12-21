#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""探针 (2026-12-22; 离屏渲染): 新条带里地面不见了 (脚下一片天空白, 没影子)。查是 znear=0.4 还是“地面放进第 4 组”造成的:
      分割渲染数“地面像素”(应占大半) / “鸭子像素”, 四种设置: 现状 | znear 改回 0.01 | 地面组改回 0 | 两者都改回。
用法: python decel_fall\fk_probe26.py"""
import json
import sys
from pathlib import Path

import mujoco
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bb_fk_render as fr  # noqa: E402
import bb_fk_view as fv  # noqa: E402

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
    pts = np.concatenate([np.vstack(f["boxes"]) for f in frames if f["ok"]])
    i = int(np.argmin([abs(f["wall"] - fv.parse_t("12-20 00:35:07.0", 2026)) if f["ok"] else 9 for f in frames]))
    q = fr.frame_qpos(z, i0 + i, A)
    W, H = 480, 300
    for name, zn, grp in (("现状 (znear 0.4, 地面第 4 组)", 0.4, 4), ("znear 改回 0.01", 0.01, 4), ("地面组改回 0", 0.4, 0), ("两者都改回", 0.01, 0), ("znear 0.2", 0.2, 4), ("znear 0.1", 0.1, 4)):
        m, data = fr.build_scene(meta)
        fl = m.geom("fk_floor").id
        m.vis.map.znear = zn
        m.geom_group[fl] = grp
        c, dist = fr.auto_camera(pts, W, H, float(m.vis.global_.fovy))
        cam = mujoco.MjvCamera()
        mujoco.mjv_defaultCamera(cam)
        cam.lookat[:] = c
        cam.distance = dist
        cam.azimuth, cam.elevation = 90.0, 12.0
        fr.aim_light(m, c, 90.0)
        ren = mujoco.Renderer(m, height=H, width=W)
        data.qpos[:] = q
        mujoco.mj_forward(m, data)
        ren.update_scene(data, camera=cam)
        col = ren.render()
        ren.update_scene(data, camera=cam)
        ren.enable_segmentation_rendering()
        seg = ren.render()
        ren.disable_segmentation_rendering()
        ren.close()
        isfloor = seg[:, :, 0] == fl
        duck = (seg[:, :, 1] == int(mujoco.mjtObj.mjOBJ_GEOM)) & ~isfloor & (seg[:, :, 0] >= 0)
        fy = int(np.where(isfloor.any(axis=1))[0].min()) if isfloor.any() else -1
        print("%-28s 地面像素 %6d (最上一行 y=%3d)  鸭子像素 %5d  背景像素 %6d | 脚下 (240, 285) 颜色 %s | 渲染场景里的 geom 数 %d" % (
            name, int(isfloor.sum()), fy, int(duck.sum()), int((seg[:, :, 0] < 0).sum()), col[285, 240].tolist(), len(ren.scene.geoms) if False else -1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
