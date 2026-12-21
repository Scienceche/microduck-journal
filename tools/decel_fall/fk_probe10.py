#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""探针 (2026-12-22; 离屏渲染, 原尺寸 640×400 直接看): 斜视里鸭子“像半透明”到底是什么。
      四格: (1) 灯随相机 (fk_probe8 的 G)   (2) G + 关掉 bloom / haze / 雾   (3) G + 地面纯红   (4) G + 不画地面。
      地面纯红那一格如果鸭子里透出红, 就是绘制顺序 / 混合的问题; 不透就是光照本身平。
用法: python decel_fall\fk_probe10.py   → sessions/fk_3d/_probe10.png"""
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


def flags_of(scn):
    return {n[6:].lower(): int(scn.flags[getattr(R, n)]) for n in dir(R) if n.startswith("mjRND_")}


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
    az, el = fr.VIEWS["iso"]
    variants = [
        ("G: 灯随相机 −35°/50°", ([0.96, 0.965, 0.97], [0.875, 0.885, 0.90]), False, True),
        ("G + 关 bloom / haze / 雾", ([0.96, 0.965, 0.97], [0.875, 0.885, 0.90]), True, True),
        ("G + 地面纯红", ([1.0, 0.1, 0.1], [1.0, 0.1, 0.1]), False, True),
        ("G + 不画地面", ([0.96, 0.965, 0.97], [0.875, 0.885, 0.90]), False, False),
    ]
    out = Image.new("RGB", (2 * W, 2 * H), (255, 255, 255))
    for k, (name, floor, off, draw_floor) in enumerate(variants):
        m, data = scene(meta, *floor)
        c, dist = fr.auto_camera(pts, W, H, float(m.vis.global_.fovy))
        set_light(m, c, az, 50.0, -35.0, 10.0, 0.55, 0.25)
        m.vis.headlight.diffuse[:] = [0.15] * 3
        cam = mujoco.MjvCamera()
        mujoco.mjv_defaultCamera(cam)
        cam.lookat[:] = c
        cam.distance = dist
        cam.azimuth, cam.elevation = az, el
        data.qpos[:] = fr.frame_qpos(z, i0 + i, A)
        mujoco.mj_forward(m, data)
        ren = mujoco.Renderer(m, height=H, width=W)
        ren.update_scene(data, camera=cam)
        if k == 0:
            print("Renderer 默认场景开关:", flags_of(ren.scene))
        if off:
            for n in ("mjRND_BLOOM", "mjRND_HAZE", "mjRND_FOG"):
                if hasattr(R, n):
                    ren.scene.flags[getattr(R, n)] = 0
        if not draw_floor:
            m.geom_rgba[m.geom("fk_floor").id] = [0.0, 0.0, 0.0, 0.0]       # alpha 0 = 不画 (MjvScene.geoms 不能整体赋值)
        img = Image.fromarray(ren.render())
        ren.close()
        ImageDraw.Draw(img).text((8, H - 20), name, fill=(20, 20, 20), font=fv.font(14))
        out.paste(img, (W * (k % 2), H * (k // 2)))
    p = HERE / "sessions" / "fk_3d" / "_probe10.png"
    out.save(p)
    print("已写出", p, out.size)
    return 0


if __name__ == "__main__":
    sys.exit(main())
