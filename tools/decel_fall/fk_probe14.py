#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""探针 (2026-12-22; 离屏渲染): 打完灯光补丁后条带图里的斜视还是偏灰、脚下没阴影 (fk_render_roulade_iso_strip.png),
      但 fk_probe13 里同样的关 haze 是鲜亮的。这里 A/B: 左 = 模块自己的 build_scene + aim_light + render_frame,
      右 = probe12/13 的 scene + set_light + 手动关 haze, 同一帧同一相机。还要打印灯的位置 / 方向和场景里实际用的灯。
用法: python decel_fall\fk_probe14.py   → sessions/fk_3d/_probe14.png"""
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
    out = Image.new("RGB", (2 * W, H + 20), (255, 255, 255))
    # A: 模块路径
    m, data = fr.build_scene(meta)
    c, dist = fr.auto_camera(pts, W, H, float(m.vis.global_.fovy))
    cam = mujoco.MjvCamera()
    mujoco.mjv_defaultCamera(cam)
    cam.lookat[:] = c
    cam.distance = dist
    cam.azimuth, cam.elevation = az, el
    fr.aim_light(m, c, az)
    print("A 模型里的灯: pos", np.round(m.light_pos[0], 3), "dir", np.round(m.light_dir[0], 3), "diffuse", m.light_diffuse[0], "ambient", m.light_ambient[0],
          "cutoff", m.light_cutoff[0], "exponent", m.light_exponent[0], "castshadow", m.light_castshadow[0], "| 头灯", m.vis.headlight.diffuse, m.vis.headlight.ambient)
    ren = mujoco.Renderer(m, height=H, width=W)
    imgA = fr.render_frame(ren, m, data, cam, fr.frame_qpos(z, i0 + i, A))
    ren.close()
    out.paste(imgA, (0, 20))
    ImageDraw.Draw(out).text((8, 4), "A: build_scene + aim_light + render_frame", fill=(20, 20, 20), font=fv.font(14))
    # B: 探针路径
    m2, data2 = scene(meta, ([0.96, 0.965, 0.97], [0.875, 0.885, 0.90]))
    c2, dist2 = fr.auto_camera(pts, W, H, float(m2.vis.global_.fovy))
    set_light(m2, c2, az, 50.0, -35.0, 10.0, 0.55, 0.25)
    m2.vis.headlight.diffuse[:] = [0.15] * 3
    print("B 探针里的灯: pos", np.round(m2.light_pos[0], 3), "dir", np.round(m2.light_dir[0], 3), "diffuse", m2.light_diffuse[0], "ambient", m2.light_ambient[0],
          "cutoff", m2.light_cutoff[0], "exponent", m2.light_exponent[0], "castshadow", m2.light_castshadow[0], "| 头灯", m2.vis.headlight.diffuse)
    cam2 = mujoco.MjvCamera()
    mujoco.mjv_defaultCamera(cam2)
    cam2.lookat[:] = c2
    cam2.distance = dist2
    cam2.azimuth, cam2.elevation = az, el
    data2.qpos[:] = fr.frame_qpos(z, i0 + i, A)
    mujoco.mj_forward(m2, data2)
    ren2 = mujoco.Renderer(m2, height=H, width=W)
    ren2.update_scene(data2, camera=cam2)
    ren2.scene.flags[mujoco.mjtRndFlag.mjRND_HAZE] = 0
    imgB = Image.fromarray(ren2.render())
    print("B 场景里的灯: pos", np.round(ren2.scene.lights[0].pos, 3), "dir", np.round(ren2.scene.lights[0].dir, 3), "diffuse", np.round(ren2.scene.lights[0].diffuse, 3),
          "ambient", np.round(ren2.scene.lights[0].ambient, 3), "type", int(ren2.scene.lights[0].type), "cutoff", ren2.scene.lights[0].cutoff, "exponent", ren2.scene.lights[0].exponent)
    ren2.close()
    out.paste(imgB, (W, 20))
    ImageDraw.Draw(out).text((W + 8, 4), "B: probe12.scene + set_light + 手动关 haze", fill=(20, 20, 20), font=fv.font(14))
    ren = mujoco.Renderer(m, height=H, width=W)
    ren.update_scene(data, camera=cam)
    print("A 场景里的灯: pos", np.round(ren.scene.lights[0].pos, 3), "dir", np.round(ren.scene.lights[0].dir, 3), "diffuse", np.round(ren.scene.lights[0].diffuse, 3),
          "ambient", np.round(ren.scene.lights[0].ambient, 3), "type", int(ren.scene.lights[0].type), "cutoff", ren.scene.lights[0].cutoff, "exponent", ren.scene.lights[0].exponent,
          "nlight", ren.scene.nlight, "headlight", np.round(ren.scene.lights[ren.scene.nlight].diffuse, 3) if ren.scene.nlight < len(ren.scene.lights) else None)
    ren.close()
    p = HERE / "sessions" / "fk_3d" / "_probe14.png"
    out.save(p)
    print("已写出", p, out.size)
    return 0


if __name__ == "__main__":
    sys.exit(main())
