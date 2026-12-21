#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""探针 (2026-12-21; 会开一次 MuJoCo 交互窗口约 4 秒, 在别的窗口后面, 不抢前台): 交互窗口里模型发白像半透明,
离屏渲染同一帧是实心的 —— 同一个进程里两种方式各出一张, 并打印两边场景的渲染开关, 找出差别。
用法: python decel_fall\fk_probe5.py"""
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
RND = mujoco.mjtRndFlag


def flags_of(scn):
    names = [n for n in dir(RND) if n.startswith("mjRND_")]
    return {n: int(scn.flags[getattr(RND, n)]) for n in names}


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    fk = HERE / "sessions" / "fk_3d" / "blackbox_1220"
    z = np.load(fk / "fk_frames.npz", allow_pickle=False)
    meta = json.loads(str(z["meta"]))
    fv.IDX.update({n: i for i, n in enumerate(meta["body_names"])})
    fv.VB[:] = [b for b in fv.VB_ORDER if b in meta["visual_boxes"]]
    i0, i1 = fv.pick_window(z, "12-20 00:35:07", 5.0)
    frames = fv.build(z, meta, i0, i1)
    yaw = np.radians(z["yaw"][i0:i1].astype(np.float64))      # npz 存的是度
    A = fr.rz(-(yaw[np.isfinite(yaw)][0]))
    m, data = fr.build_scene(meta)
    qs = [fr.frame_qpos(z, i, A) for i in range(i0, i1)]
    pts = np.concatenate([np.vstack(f["boxes"]) for f in frames if f["ok"]])
    c, dist = fr.auto_camera(pts, 640, 400, float(m.vis.global_.fovy))
    az, el = fr.VIEWS["iso"]

    # B: 离屏渲染 (bb_fk_render 正常出图的那条路)
    data.qpos[:] = qs[25]
    mujoco.mj_forward(m, data)
    m.vis.global_.offwidth, m.vis.global_.offheight = 1920, 1080   # 离屏帧缓冲默认只有 640×480
    ren = mujoco.Renderer(m, height=960, width=1706)
    cam = mujoco.MjvCamera()
    mujoco.mjv_defaultCamera(cam)
    cam.lookat[:] = c
    cam.distance = dist
    cam.azimuth = az
    cam.elevation = el
    ren.update_scene(data, camera=cam)
    off = Image.fromarray(ren.render())
    ren.close()                      # 先关离屏上下文再开交互窗口: 两个 GLFW 上下文并存, 退出时报 "not initialized"
    print("离屏场景开关:", flags_of(ren._scene))
    print("离屏 geomgroup:", ren.scene_option.geomgroup.tolist() if hasattr(ren, "scene_option") else "(Renderer 默认)")

    # A: 交互窗口同一帧同一相机
    import mujoco.viewer as mv
    A_img = None
    with mv.launch_passive(m, data) as viewer:
        viewer.cam.lookat[:] = c
        viewer.cam.distance = dist
        viewer.cam.azimuth = az
        viewer.cam.elevation = el
        for _ in range(10):
            viewer.sync()
            time.sleep(0.05)
        print("窗口 Handle 属性:", sorted(k for k in vars(viewer) if not k.startswith("__")))
        print("窗口 user_scn 开关:", flags_of(viewer.user_scn))
        print("窗口 geomgroup:", viewer.opt.geomgroup.tolist())
        print("窗口 opt.flags(mjVIS_):", {n: int(viewer.opt.flags[getattr(mujoco.mjtVisFlag, n)]) for n in dir(mujoco.mjtVisFlag) if n.startswith("mjVIS_")})
        import mujoco as _mj
        print("mujoco 版本:", _mj.__version__, " 窗口相机: az %.0f el %.0f dist %.2f lookat %s" % (viewer.cam.azimuth, viewer.cam.elevation, viewer.cam.distance, np.round(viewer.cam.lookat, 3)))
        h = fr.find_viewer_hwnd()
        time.sleep(0.5)
        A_img = fr.capture_window(h)
    out = HERE / "sessions" / "fk_3d" / "_probe5.png"
    if A_img is None:
        print("窗口没截到")
        return 1
    both = Image.new("RGB", (1706, 2 * 960 + 60), (255, 255, 255))
    dr = ImageDraw.Draw(both)
    dr.text((10, 4), "上: 交互窗口 (PrintWindow 截图)   下: 离屏渲染, 同一帧同一相机", fill=(0, 0, 0), font=fv.font(20))
    both.paste(A_img, (0, 30))
    both.paste(off, (0, 30 + 960 + 30))
    both.save(out)
    print("已写出", out, A_img.size, off.size)
    return 0


if __name__ == "__main__":
    sys.exit(main())
