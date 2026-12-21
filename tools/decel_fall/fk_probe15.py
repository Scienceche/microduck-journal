#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""探针 (2026-12-22; 离屏渲染): fk_probe13 (关 haze → 鲜亮) 与 fk_probe14 (关 haze → 仍发灰) 矛盾。
      两边唯一没对齐的是“取哪一帧”。这里固定相机 125°/22°、同一盏灯, 换 4 帧 (站 / 走 / 迈步 / 躺) × haze 开 / 关,
      并打印每帧的序号 / 时刻 / 高度 / 策略, 看“发灰”到底跟帧有关还是跟 haze 有关。
用法: python decel_fall\fk_probe15.py   → sessions/fk_3d/_probe15.png"""
import json
import sys
import time
from pathlib import Path

import mujoco
import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bb_fk_render as fr  # noqa: E402
import bb_fk_view as fv  # noqa: E402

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
    i_stand = int(np.argmin([abs(f["wall"] - fv.parse_t("12-20 00:35:07.0", 2026)) if f["ok"] else 9 for f in frames]))
    picks = [("站 (argmin 00:35:07.0)", i_stand), ("走 (站帧 −25)", i_stand - 25), ("迈步 (站帧 −60)", i_stand - 60), ("躺 (窗口末帧)", len(frames) - 1)]
    W, H = 480, 300
    az, el = fr.VIEWS["iso"]
    out = Image.new("RGB", (2 * W, 30 + H * len(picks)), (255, 255, 255))
    dr = ImageDraw.Draw(out)
    m, data = fr.build_scene(meta)
    c, dist = fr.auto_camera(pts, W, H, float(m.vis.global_.fovy))
    fr.aim_light(m, c, az)
    cam = mujoco.MjvCamera()
    mujoco.mjv_defaultCamera(cam)
    cam.lookat[:] = c
    cam.distance = dist
    cam.azimuth, cam.elevation = az, el
    ren = mujoco.Renderer(m, height=H, width=W)
    for r, (name, i) in enumerate(picks):
        f = frames[i]
        print("%-22s 帧序号 %3d  时刻 %s  h %.1f  策略 %s  支撑 %s" % (name, i, time.strftime("%H:%M:%S", time.localtime(f["wall"])) + (".%02d" % int(round(f["wall"] * 100) % 100)), 1000 * f["h"], f["policy"], f["support"]))
        for k, haze in enumerate((1, 0)):
            data.qpos[:] = fr.frame_qpos(z, i0 + i, A)
            mujoco.mj_forward(m, data)
            ren.update_scene(data, camera=cam)
            ren.scene.flags[R.mjRND_HAZE] = haze
            img = Image.fromarray(ren.render())
            ImageDraw.Draw(img).text((8, H - 18), "%s  haze=%d" % (name, haze), fill=(20, 20, 20), font=fv.font(14))
            out.paste(img, (W * k, 30 + H * r))
    ren.close()
    dr.text((8, 8), "左: haze 开 (默认)        右: haze 关", fill=(20, 20, 20), font=fv.font(14))
    p = HERE / "sessions" / "fk_3d" / "_probe15.png"
    out.save(p)
    print("已写出", p, out.size)
    return 0


if __name__ == "__main__":
    sys.exit(main())
