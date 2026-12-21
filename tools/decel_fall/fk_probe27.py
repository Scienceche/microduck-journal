#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""探针 (2026-12-22; 离屏渲染): 两个更正之后重新定量选 znear。
      更正 1 (fk_probe26): MjvOption 默认只开第 0–3 组, 地面放进第 4 组等于没画 —— 之前 1222b 之后出的图里根本没有地面 (所以没影子),
            “深度自检”两边都不画地面, 比值当然 1.00。默认只开第 0–2 组 (模型的碰撞网格在第 3 组, 本来就不画): 地面改放第 1 组, 自检用“关第 1 组”当参照。
      更正 2: 地面在第 0 组时 znear=0.4 会把近处地面裁掉一半 —— 近平面比我以为的大得多。
      这里扫 znear × 仰角: 指标 A = 鸭子像素 (画地面 / 不画地面, 应≈1); 指标 B = 地面像素 / (仰角 12°·znear 0.01 时的地面像素, 应≈1)。
用法: python decel_fall\fk_probe27.py"""
import json
import sys
from pathlib import Path

import mujoco
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bb_fk_render as fr  # noqa: E402
import bb_fk_view as fv  # noqa: E402

HERE = Path(__file__).resolve().parent


def seg_counts(ren, m, data, cam, fl, hide=None):
    opt = mujoco.MjvOption()
    if hide is not None:
        opt.geomgroup[hide] = 0
    ren.update_scene(data, camera=cam, scene_option=opt)
    ren.enable_segmentation_rendering()
    seg = ren.render()
    ren.disable_segmentation_rendering()
    isfloor = seg[:, :, 0] == fl
    duck = (seg[:, :, 1] == int(mujoco.mjtObj.mjOBJ_GEOM)) & ~isfloor & (seg[:, :, 0] >= 0)
    return int(isfloor.sum()), int(duck.sum())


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
    W, H = 480, 300
    m, data = fr.build_scene(meta)
    fl = m.geom("fk_floor").id
    m.geom_group[fl] = 1
    print("模型里各组几何体数:", {g: int((m.geom_group == g).sum()) for g in np.unique(m.geom_group)})
    c, dist = fr.auto_camera(pts, W, H, float(m.vis.global_.fovy))
    fr.aim_light(m, c, 125.0)
    ren = mujoco.Renderer(m, height=H, width=W)
    # 参照: 仰角 12°, znear 0.01 的地面像素 (每帧各自参照)
    ref = {}
    for tag, ii in (("站", i_stand), ("躺", len(frames) - 1)):
        data.qpos[:] = fr.frame_qpos(z, i0 + ii, A)
        mujoco.mj_forward(m, data)
        m.vis.map.znear = 0.01
        cam = mujoco.MjvCamera()
        mujoco.mjv_defaultCamera(cam)
        cam.lookat[:] = c
        cam.distance = dist
        cam.azimuth = 125.0
        cam.elevation = 12.0
        ref[tag] = seg_counts(ren, m, data, cam, fl)
        print("%s帧参照 (12°, znear 0.01): 地面 %d / 鸭子 %d 像素" % (tag, ref[tag][0], ref[tag][1]))
    for zn in (0.01, 0.05, 0.1, 0.2, 0.4):
        for tag, ii in (("站", i_stand), ("躺", len(frames) - 1)):
            data.qpos[:] = fr.frame_qpos(z, i0 + ii, A)
            mujoco.mj_forward(m, data)
            m.vis.map.znear = zn
            res = []
            for el in (12.0, 16.0, 22.0, 30.0):
                cam = mujoco.MjvCamera()
                mujoco.mjv_defaultCamera(cam)
                cam.lookat[:] = c
                cam.distance = dist
                cam.azimuth = 125.0
                cam.elevation = el
                nf, nd = seg_counts(ren, m, data, cam, fl)
                _, nb = seg_counts(ren, m, data, cam, fl, hide=1)
                res.append("%g°: 鸭 %.2f 地 %.2f" % (el, nd / max(1, nb), nf / max(1, ref[tag][0])))
            print("znear %-4g %s帧: %s" % (zn, tag, " | ".join(res)))
    ren.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
