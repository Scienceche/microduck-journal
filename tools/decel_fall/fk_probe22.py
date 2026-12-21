#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""探针 (2026-12-22; 离屏渲染): 深度图读数 (fk_probe21) 说明这个 GL 后端的深度精度极差 (地面离相机 0.26 m 却读出 0.04 m,
      相机一抬高整张深度图都变成“很近”)。fk_probe20 里把 znear 调大就有好转 —— 这里扫 znear, 找能把盒子像素数恢复正常的值。
      顺带打印 GL 版本 / 渲染器, 和深度位深。
用法: python decel_fall\fk_probe22.py"""
import ctypes
import sys
from pathlib import Path

import mujoco
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fk_probe20 import HEAD, PLANE  # noqa: E402
from fk_probe20 import count  # noqa: E402


def gl_info():
    from mujoco import gl_context
    ctx = gl_context.GLContext(64, 64)
    ctx.make_current()
    try:
        gl = ctypes.CDLL("opengl32.dll")
        gl.glGetString.restype = ctypes.c_char_p
        gl.glGetString.argtypes = [ctypes.c_uint]
        ver, ren = gl.glGetString(0x1F02), gl.glGetString(0x1F01)
        bits = ctypes.c_int()
        gl.glGetIntegerv(0x0D56, ctypes.byref(bits))       # GL_DEPTH_BITS
        return ver.decode() if ver else "?", ren.decode() if ren else "?", bits.value
    finally:
        ctx.free()


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        print("GL 版本 %s | 渲染器 %s | 默认帧缓冲深度位 %d" % gl_info())
    except Exception as e:  # noqa: BLE001
        print("GL 信息没取到:", repr(e))
    for zn in (0.01, 0.3, 0.6, 1.0, 2.0):
        m = mujoco.MjModel.from_xml_string(HEAD.format(floor=PLANE, vmap='<map znear="%g"/>' % zn, offs=4))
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
        for el in (10, 16, 22, 30, 45, 60):
            cam.elevation = el
            res.append("%g°:%d" % (el, count(m, data, cam, fl)))
        print("znear %-4g (近平面 %.3f m, extent %.2f): %s" % (zn, zn * m.stat.extent, m.stat.extent, "  ".join(res)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
