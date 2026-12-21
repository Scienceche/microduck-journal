#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""用 MuJoCo 自己的网格渲染核对盒子骨架 (2026-12-21 写; 只读): 把 bb_fk_replay 给出的 4 个包围盒 (躯干 / 头 / 两脚) 作为半透明红盒
直接加进 MJCF, 与真实网格同机位渲染。盒子罩住对应网格 = 骨架几何对。
为什么: 盒子骨架是碰撞网格的包围盒, 只是近似; 而两个渲染器各摆一个相机再并排比 (第一版) 会混进相机模型的差异 ——
      同一个场景里叠加才干净。
用法: python decel_fall\fk_render_check.py <fk_输出目录> --at "MM-DD HH:MM:SS" [--az -90] [--el 15] [--out xx.png]"""
import argparse
import json
import math
import sys
import time
from pathlib import Path

import mujoco
import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bb_fk_view as fv  # noqa: E402

BOXES = ("trunk_base", "jaw_soft", "ankle_left", "ankle_right")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("dir")
    ap.add_argument("--at", required=True)
    ap.add_argument("--out", default=None)
    ap.add_argument("--az", type=float, default=-90.0, help="MuJoCo 自由相机方位角 (度): -90 = 鸭头朝左的侧视")
    ap.add_argument("--el", type=float, default=15.0)
    ap.add_argument("--theta", type=float, default=-90.0, help="盒子骨架那一半的相机 (bb_fk_view.Cam)")
    a = ap.parse_args()
    d = Path(a.dir)
    z = np.load(d / "fk_frames.npz", allow_pickle=False)
    meta = json.loads(str(z["meta"]))
    fv.IDX.update({n: i for i, n in enumerate(meta["body_names"])})
    fv.VB[:] = [b for b in fv.VB_ORDER if b in meta["visual_boxes"]]
    t = fv.parse_t(a.at, time.localtime(float(z["wall"][0])).tm_year)
    i = int(np.argmin(np.abs(z["wall"] - t)))
    spec = mujoco.MjSpec.from_file(meta["model"])
    fl = spec.worldbody.add_geom()
    fl.name = "chk_floor"
    fl.type = mujoco.mjtGeom.mjGEOM_PLANE
    fl.size = [2.0, 2.0, 0.1]
    fl.rgba = [0.93, 0.94, 0.95, 1]
    for n in meta["visual_boxes"]:                    # 半透明红盒 = 每个 body 全部网格的包围盒 (骨架图的盒子取自这里)
        g = spec.body(n).add_geom()
        g.name = "chk_" + n
        g.type = mujoco.mjtGeom.mjGEOM_BOX
        g.pos = meta["visual_boxes"][n]["center"]
        g.size = meta["visual_boxes"][n]["half"]
        g.rgba = [0.9, 0.1, 0.1, 0.4]
        g.contype = 0
        g.conaffinity = 0
    lg = spec.worldbody.add_light()
    lg.pos = [0.5, -1.2, 1.5]
    lg.dir = [-0.3, 0.7, -0.8]
    lg.diffuse = [0.9, 0.9, 0.9]
    lg.ambient = [0.5, 0.5, 0.5]
    lg.castshadow = False
    m = spec.compile()
    dd = mujoco.MjData(m)
    # 与 bb_fk_view.build 一样: 世界系绕 z 转 −yaw(本帧), 让鸭头朝 +x; MuJoCo 相机 az = −90 时画面里鸭头朝左
    ang = -np.radians(float(z["yaw"][i])) / 2      # npz 存的是度
    w1, z1 = math.cos(ang), math.sin(ang)
    w2, x2, y2, z2 = np.array(z["quat"][i], dtype=np.float64) / np.linalg.norm(z["quat"][i])
    dd.qpos[0:3] = [0.0, 0.0, float(z["h"][i])]
    dd.qpos[3:7] = [w1 * w2 - z1 * z2, w1 * x2 + z1 * y2, w1 * y2 - z1 * x2, w1 * z2 + z1 * w2]
    dd.qpos[7:] = z["q15"][i][[0, 1, 2, 3, 4, 5, 6, 7, 8, 10, 11, 12, 13, 14]]
    mujoco.mj_forward(m, dd)
    W, H = 640, 400
    ren = mujoco.Renderer(m, height=H, width=W)
    imgs = []
    for az, el in ((a.az, a.el), (a.az - 45.0, a.el + 15.0)):
        mc = mujoco.MjvCamera()
        mujoco.mjv_defaultCamera(mc)
        mc.type = mujoco.mjtCamera.mjCAMERA_FREE
        mc.lookat[:] = [0.0, 0.0, 0.165]   # 与盒子骨架那一半同一注视高度 (2026-12-21 改: 0.125 时头被切)
        mc.distance = 0.72
        mc.azimuth = az
        mc.elevation = el
        ren.update_scene(dd, camera=mc)
        imgs.append(Image.fromarray(ren.render()))
    cam = fv.Cam(theta=a.theta, pitch=15.0, f=620, zc=0.165, dy=18, W=W, H=H)
    frames = fv.build(z, meta, i, i + 1)
    sk = fv.draw(Image.new("RGB", (W, H)), frames[0], cam)
    out = Path(a.out) if a.out else d / "fk_render_check.png"
    both = Image.new("RGB", (3 * W, H + 26), (255, 255, 255))
    both.paste(imgs[0], (0, 26))
    both.paste(imgs[1], (W, 26))
    both.paste(sk, (2 * W, 26))
    dr = ImageDraw.Draw(both)
    dr.text((10, 4), "MuJoCo 真实网格 + 半透明红盒 (= 骨架包围盒): 侧视 | 斜 45°   ‖   右: 盒子骨架   帧 %s  h=%.1f mm  倾角 %.1f°" % (
        time.strftime("%H:%M:%S", time.localtime(frames[0]["wall"])), 1000 * frames[0]["h"], frames[0]["tilt"]), fill=(30, 32, 38), font=fv.font(15))
    both.save(out)
    print("已写出", out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
