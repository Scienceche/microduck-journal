#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""探针 (2026-12-22; 离屏渲染): 深度问题解决后 (znear 0.4) 重新选灯光 —— 现在鸭子偏暗 (大头像帽子, 仰角 50° 的主光把身子全挡在阴影里)。
      4 组灯光 × (斜视站 / 斜视躺 / 侧视站 / 正面站), 全部走模块自己的 build_scene + render_frame (znear 已修)。
      L1 现状 (相机−35° / 仰角 50° / 主光 .55 / 环 .25 / 头灯 .15)
      L2 相机−40° / 仰角 35° / 主光 .50 / 环 .25 / 头灯 .25     L3 相机+40° / 仰角 35° / 其余同 L2     L4 相机−40° / 仰角 45° / 主光 .45 / 环 .30 / 头灯 .35
用法: python decel_fall\fk_probe25.py   → sessions/fk_3d/_probe25.png"""
import json
import sys
from pathlib import Path

import mujoco
import numpy as np
from PIL import Image, ImageDraw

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
    i_stand = int(np.argmin([abs(f["wall"] - fv.parse_t("12-20 00:35:07.0", 2026)) if f["ok"] else 9 for f in frames]))
    W, H = 480, 300
    lights = [
        ("L1 现状 −35°/50° .55/.25 头灯.15", dict(daz=-35.0, el=50.0, diff=0.55, amb=0.25, head=0.15)),
        ("L2 −40°/35° .50/.25 头灯.25", dict(daz=-40.0, el=35.0, diff=0.50, amb=0.25, head=0.25)),
        ("L3 +40°/35° .50/.25 头灯.25", dict(daz=40.0, el=35.0, diff=0.50, amb=0.25, head=0.25)),
        ("L4 −40°/45° .45/.30 头灯.35", dict(daz=-40.0, el=45.0, diff=0.45, amb=0.30, head=0.35)),
    ]
    rows = [("斜视 125°/16° 站", 125.0, 16.0, i_stand), ("斜视 125°/16° 躺", 125.0, 16.0, len(frames) - 1), ("侧视 90°/12° 站", 90.0, 12.0, i_stand), ("正面 180°/8° 站", 180.0, 8.0, i_stand)]
    out = Image.new("RGB", (W * len(lights), 30 + H * len(rows)), (255, 255, 255))
    dr = ImageDraw.Draw(out)
    for k, (name, _) in enumerate(lights):
        dr.text((W * k + 8, 8), name, fill=(20, 20, 20), font=fv.font(14))
    m, data = fr.build_scene(meta)
    c, dist = fr.auto_camera(pts, W, H, float(m.vis.global_.fovy))
    lid = m.light("fk_light").id
    ren = mujoco.Renderer(m, height=H, width=W)
    for r, (rname, az, el, i) in enumerate(rows):
        cam = mujoco.MjvCamera()
        mujoco.mjv_defaultCamera(cam)
        cam.lookat[:] = c
        cam.distance = dist
        cam.azimuth, cam.elevation = az, el
        for k, (name, L) in enumerate(lights):
            fr.LIGHT_DAZ, fr.LIGHT_EL = L["daz"], L["el"]
            fr.aim_light(m, c, az)
            m.light_diffuse[lid] = [L["diff"]] * 3
            m.light_ambient[lid] = [L["amb"]] * 3
            m.vis.headlight.diffuse[:] = [L["head"]] * 3
            img = fr.render_frame(ren, m, data, cam, fr.frame_qpos(z, i0 + i, A))
            ImageDraw.Draw(img).text((8, H - 18), rname, fill=(20, 20, 20), font=fv.font(14))
            out.paste(img, (W * k, 30 + H * r))
    ren.close()
    p = HERE / "sessions" / "fk_3d" / "_probe25.png"
    out.save(p)
    print("已写出", p, out.size)
    return 0


if __name__ == "__main__":
    sys.exit(main())
