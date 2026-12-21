#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""探针 (2026-12-22; 离屏渲染): 地盖住鸭子这件事是不是我这个场景特有的 —— 换成一个最小场景 (一块地面 + 一个盒子 + 一盏灯) 跑同一组相机。
      盒子的非地面像素数在哪些相机位置掉到 0, 就说明是这个 MuJoCo 版本渲染器本身的行为; 不掉, 说明是机器人模型这边的问题。
用法: python decel_fall\fk_probe19.py"""
import sys
from pathlib import Path

import mujoco
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))


def count(m, data, cam, fl):
    ren = mujoco.Renderer(m, height=240, width=320)
    ren.update_scene(data, camera=cam)
    ren.enable_segmentation_rendering()
    seg = ren.render()
    ren.close()
    mask = (seg[:, :, 1] == int(mujoco.mjtObj.mjOBJ_GEOM)) & (seg[:, :, 0] != fl) & (seg[:, :, 0] >= 0)
    return int(mask.sum())


XML = """
<mujoco>
  <visual><global offwidth="1920" offheight="1080"/><quality offsamples="4"/></visual>
  <asset>
    <texture name="sky" type="skybox" builtin="gradient" rgb1="0.985 0.99 1.0" rgb2="0.80 0.82 0.86" width="256" height="256"/>
    <texture name="grid" type="2d" builtin="checker" rgb1="0.96 0.965 0.97" rgb2="0.875 0.885 0.90" width="64" height="64"/>
    <material name="fl" texture="grid" texrepeat="10 10" texuniform="true"/>
  </asset>
  <worldbody>
    <geom name="floor" type="plane" size="2 2 0.05" material="fl" contype="0" conaffinity="0"/>
    <light name="lg" pos="3 -6 7.4" dir="-0.3 0.6 -0.74" cutoff="90" exponent="0" diffuse="0.55 0.55 0.55" ambient="0.25 0.25 0.25" castshadow="true"/>
    <geom name="box" type="box" size="0.05 0.05 0.125" pos="0 0 0.125" rgba="0.9 0.3 0.1 1"/>
  </worldbody>
</mujoco>
"""


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    for label, xml in (("最小场景", XML), ("最小场景·无天空盒", XML.replace('<texture name="sky"', '<texture name="sky" type="skybox" builtin="none" rgb1="0.985 0.99 1.0" rgb2="0.80 0.82 0.86" width="256" height="256" _x="1" type="skybox" builtin="gradient"').replace('type="skybox" builtin="none" rgb1="0.985 0.99 1.0" rgb2="0.80 0.82 0.86" width="256" height="256" _x="1" ', '')),
                       ("最小场景·不抗锯齿", XML.replace('offsamples="4"', 'offsamples="0"'))):
        m = mujoco.MjModel.from_xml_string(xml)
        data = mujoco.MjData(m)
        mujoco.mj_forward(m, data)
        fl = m.geom("floor").id
        m.vis.headlight.diffuse[:] = [0.15] * 3
        c = np.array([0.034, 0.033, 0.13])
        res = []
        cam = mujoco.MjvCamera()
        mujoco.mjv_defaultCamera(cam)
        cam.lookat[:] = c
        cam.distance = 0.52
        cam.azimuth = 125.0
        for el in (10, 14, 16, 20, 30, 45, 60, 89):
            cam.elevation = el
            res.append("%g°:%d" % (el, count(m, data, cam, fl)))
        print("%-18s 注视点 0.13 / 距离 0.52: %s" % (label, "  ".join(res)))
        for lz, d in ((0.05, 0.52), (0.30, 0.52), (0.13, 1.5), (0.13, 0.3)):
            cam.lookat[:] = [0.034, 0.033, lz]
            cam.distance = d
            res = []
            for el in (10, 20, 30):
                cam.elevation = el
                res.append("%g°:%d" % (el, count(m, data, cam, fl)))
            print("%-18s 注视点 %.2f / 距离 %.2f: %s" % ("", lz, d, "  ".join(res)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
