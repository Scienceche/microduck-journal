#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""探针 (2026-12-22; 离屏渲染): 最小场景, 出问题的相机 (仰角 22°, 默认 znear), 逐个关渲染开关 / 换设置, 看盒子像素数是否恢复 (应≈1.2 万)。
      关阴影 / 关反射 / 关天空盒 / 关雾+雾色 / 关剔除 / 头灯关 / 灯不投影 / 地面不接收阴影(alpha?) / 相机改固定相机
用法: python decel_fall\fk_probe24.py"""
import sys
from pathlib import Path

import mujoco
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fk_probe20 import HEAD, PLANE  # noqa: E402

R = mujoco.mjtRndFlag


def count(m, data, cam, fl, off=(), after=None):
    ren = mujoco.Renderer(m, height=240, width=320)
    ren.update_scene(data, camera=cam)
    for n in off:
        ren.scene.flags[getattr(R, "mjRND_" + n)] = 0
    if after:
        after(ren)
    ren.enable_segmentation_rendering()
    seg = ren.render()
    ren.close()
    mask = (seg[:, :, 1] == int(mujoco.mjtObj.mjOBJ_GEOM)) & (seg[:, :, 0] != fl) & (seg[:, :, 0] >= 0)
    return int(mask.sum())


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    m = mujoco.MjModel.from_xml_string(HEAD.format(floor=PLANE, vmap="", offs=4))
    data = mujoco.MjData(m)
    mujoco.mj_forward(m, data)
    fl = m.geom("floor").id
    m.vis.headlight.diffuse[:] = [0.15] * 3
    cam = mujoco.MjvCamera()
    mujoco.mjv_defaultCamera(cam)
    cam.lookat[:] = [0.034, 0.033, 0.13]
    cam.distance = 0.52
    cam.azimuth = 125.0
    cam.elevation = 22.0
    tests = [
        ("原样", {}, ()),
        ("关阴影 (SHADOW+CASTSHADOW)", {}, ("SHADOW",)),
        ("关反射", {}, ("REFLECTION",)),
        ("关天空盒", {}, ("SKYBOX",)),
        ("关雾 / 关 haze", {}, ("FOG", "HAZE")),
        ("关背面剔除", {}, ("CULL_FACE",)),
        ("灯不投影", dict(light=dict(castshadow=False)), ()),
        ("头灯关 (diffuse 0 / ambient 0)", dict(head=(0.0, 0.0)), ()),
        ("主光关 (diffuse 0 / ambient 0)", dict(light=dict(diffuse=[0, 0, 0], ambient=[0, 0, 0])), ()),
        ("灯 exponent 10 (默认值)", dict(light=dict(exponent=10.0)), ()),
        ("灯 cutoff 45", dict(light=dict(cutoff=45.0)), ()),
        ("地面材质无贴图", dict(mat_tex=False), ()),
    ]
    for name, mod, off in tests:
        mm = mujoco.MjModel.from_xml_string(HEAD.format(floor=PLANE, vmap="", offs=4))
        dd = mujoco.MjData(mm)
        if "light" in mod:
            for k, v in mod["light"].items():
                getattr(mm, "light_" + k)[0] = v
        if "head" in mod:
            mm.vis.headlight.diffuse[:] = [mod["head"][0]] * 3
            mm.vis.headlight.ambient[:] = [mod["head"][1]] * 3
        if mod.get("mat_tex") is False:
            mm.geom_matid[fl] = -1
            mm.geom_rgba[fl] = [0.9, 0.9, 0.92, 1]
        mujoco.mj_forward(mm, dd)
        if "head" in mod:
            pass
        else:
            mm.vis.headlight.diffuse[:] = [0.15] * 3
        print("%-36s 盒子像素 %d" % (name, count(mm, dd, cam, fl, off)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
