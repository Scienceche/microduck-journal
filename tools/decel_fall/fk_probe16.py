#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""探针 (2026-12-22; 离屏渲染): 用数值定“鸭子被地面染透”的混合比例, 不靠肉眼。
做法: 同一帧同一相机同一盏灯, 地面染红 / 染蓝各建一次场景各渲一次; 用分割渲染拿到“鸭子”的像素掩膜 (geom id ≠ 地面);
      掩膜内平均颜色若随地面颜色变, 就是混了地面: α = 红地面时鸭子均值的 R 通道 / 255 (蓝地面时看 B 通道)。
      顺带打印 m.vis.map / quality / global 的全部字段 (找这个版本新加的开关)。
用法: python decel_fall\fk_probe16.py"""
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
    m, data = scene(meta, GREY)
    print("m.vis.map:", {n: float(getattr(m.vis.map, n)) for n in dir(m.vis.map) if not n.startswith("_") and np.isscalar(getattr(m.vis.map, n))})
    c, dist = fr.auto_camera(pts, W, H, float(m.vis.global_.fovy))
    cases = [("仰角 22°", 22.0, 4, ()), ("仰角 12°", 12.0, 4, ()), ("仰角 22° 不抗锯齿", 22.0, 0, ()),
             ("仰角 22° 关阴影", 22.0, 4, ("mjRND_SHADOW", "mjRND_CASTSHADOW")), ("仰角 22° 关 haze", 22.0, 4, ("mjRND_HAZE",)),
             ("仰角 22° 关天空盒", 22.0, 4, ("mjRND_SKYBOX",)), ("仰角 22° 关反射", 22.0, 4, ("mjRND_REFLECTION",))]
    for name, el, offs, off in cases:
        acc = {}
        for col, rgb in (("red", [1.0, 0.0, 0.0]), ("blue", [0.0, 0.0, 1.0])):
            m, data = scene(meta, (rgb, rgb))
            m.vis.quality.offsamples = offs
            fl = m.geom("fk_floor").id
            set_light(m, c, 125.0, 50.0, -35.0, 10.0, 0.55, 0.25)
            m.vis.headlight.diffuse[:] = [0.15] * 3
            cam = mujoco.MjvCamera()
            mujoco.mjv_defaultCamera(cam)
            cam.lookat[:] = c
            cam.distance = dist
            cam.azimuth, cam.elevation = 125.0, el
            ren = mujoco.Renderer(m, height=H, width=W)
            data.qpos[:] = q
            mujoco.mj_forward(m, data)
            ren.update_scene(data, camera=cam)
            for n in off:
                ren.scene.flags[getattr(mujoco.mjtRndFlag, n)] = 0
            img = ren.render().astype(np.float64)
            ren.update_scene(data, camera=cam)
            ren.enable_segmentation_rendering()
            seg = ren.render()
            ren.disable_segmentation_rendering()
            if col == "red" and name == cases[0][0]:
                print("分割图: 类型列的取值", np.unique(seg[:, :, 1]).tolist(), "id 列的非负个数", int((seg[:, :, 0] >= 0).sum()), "mjOBJ_GEOM =", int(mujoco.mjtObj.mjOBJ_GEOM), "地面 id", fl)
            mask = (seg[:, :, 1] == int(mujoco.mjtObj.mjOBJ_GEOM)) & (seg[:, :, 0] != fl) & (seg[:, :, 0] >= 0)
            acc[col] = (img, mask)
            ren.close()
        mr = acc["red"][0][acc["red"][1]].mean(axis=0)
        mb = acc["blue"][0][acc["blue"][1]].mean(axis=0)
        print("%-18s 鸭子像素 %4d: 红地面 → 鸭子均值 RGB %s | 蓝地面 → %s  ⇒ α_R %.2f  α_B %.2f" % (
            name, int(acc["red"][1].sum()), np.round(mr, 1), np.round(mb, 1), mr[0] / 255.0, mb[2] / 255.0))
    return 0


if __name__ == "__main__":
    sys.exit(main())
