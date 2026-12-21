#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""探针 (2026-12-22; 离屏渲染): 最小场景里盒子上方相机抬高后被地面盖住 (fk_probe19) —— 换地面画法 / 深度范围 / 远近平面,
      在“会出问题的相机” (注视点 0.13 m, 距离 0.52 m, 方位 125°) 上扫仰角 10–60°, 看哪种组合盒子的像素数一直正常。
      F0 平面 2×2 m (原样)   F1 一小块盒子地面 0.4 m   F2 平面 + znear 调大   F3 平面 + zfar 调小   F4 平面 2×2 + 不开抗锯齿   F5 无限大平面
用法: python decel_fall\fk_probe20.py"""
import sys
from pathlib import Path

import mujoco
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

HEAD = """<mujoco>
  <visual><global offwidth="1920" offheight="1080"/><quality offsamples="{offs}"/>{vmap}</visual>
  <asset>
    <texture name="sky" type="skybox" builtin="gradient" rgb1="0.985 0.99 1.0" rgb2="0.80 0.82 0.86" width="256" height="256"/>
    <texture name="grid" type="2d" builtin="checker" rgb1="0.96 0.965 0.97" rgb2="0.875 0.885 0.90" width="64" height="64"/>
    <material name="fl" texture="grid" texrepeat="10 10" texuniform="true"/>
  </asset>
  <worldbody>
    {floor}
    <light name="lg" pos="3 -6 7.4" dir="-0.3 0.6 -0.74" cutoff="90" exponent="0" diffuse="0.55 0.55 0.55" ambient="0.25 0.25 0.25" castshadow="true"/>
    <geom name="box" type="box" size="0.05 0.05 0.125" pos="0 0 0.125" rgba="0.9 0.3 0.1 1"/>
  </worldbody>
</mujoco>
"""
PLANE = '<geom name="floor" type="plane" size="2 2 0.05" material="fl" contype="0" conaffinity="0"/>'
CASES = [
    ("F0 平面 2×2 m (原样)", PLANE, "", 4),
    ("F1 一小块盒子地面 0.4 m", '<geom name="floor" type="box" size="0.2 0.2 0.002" pos="0 0 -0.002" material="fl" contype="0" conaffinity="0"/>', "", 4),
    ("F2 平面 + znear 0.3", PLANE, '<map znear="0.3"/>', 4),
    ("F3 平面 + zfar 5", PLANE, '<map zfar="5"/>', 4),
    ("F4 平面 + 不开抗锯齿", PLANE, "", 0),
    ("F5 无限大平面", PLANE.replace('size="2 2 0.05"', 'size="0 0 0.05"'), "", 4),
    ("F6 平面 + shadowscale 1 / shadowclip 5", PLANE, '<map shadowscale="1" shadowclip="5"/>', 4),
]


def count(m, data, cam, fl):
    ren = mujoco.Renderer(m, height=240, width=320)
    ren.update_scene(data, camera=cam)
    ren.enable_segmentation_rendering()
    seg = ren.render()
    ren.close()
    mask = (seg[:, :, 1] == int(mujoco.mjtObj.mjOBJ_GEOM)) & (seg[:, :, 0] != fl) & (seg[:, :, 0] >= 0)
    return int(mask.sum())


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    for name, floor, vmap, offs in CASES:
        m = mujoco.MjModel.from_xml_string(HEAD.format(floor=floor, vmap=vmap, offs=offs))
        data = mujoco.MjData(m)
        mujoco.mj_forward(m, data)
        fl = m.geom("floor").id
        m.vis.headlight.diffuse[:] = [0.15] * 3
        cam = mujoco.MjvCamera()
        mujoco.mjv_defaultCamera(cam)
        cam.lookat[:] = [0.034, 0.033, 0.13]
        cam.distance = 0.52
        cam.azimuth = 125.0
        res = []
        for el in (10, 14, 16, 20, 30, 45, 60):
            cam.elevation = el
            res.append("%g°:%d" % (el, count(m, data, cam, fl)))
        print("%-34s extent %.2f  %s" % (name, m.stat.extent, "  ".join(res)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
