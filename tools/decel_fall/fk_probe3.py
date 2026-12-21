#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""探针 (2026-12-21; 只读): 训练仓库 MJCF 拿来直接渲染之前, 先看清楚里面有什么 —— 网格多大、有没有材质/贴图、
geom 分组 (渲染器默认只画 0–2 组)、离屏渲染器和交互窗口在这台机器上能不能起。
用法: python decel_fall\fk_probe3.py <robot_groundcontact.xml>"""
import sys
from pathlib import Path

import mujoco
import numpy as np
from PIL import Image, features


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    spec = mujoco.MjSpec.from_file(str(Path(sys.argv[1]).resolve()))
    m = spec.compile()
    print("body %d  geom %d  mesh %d  material %d  texture %d" % (m.nbody, m.ngeom, m.nmesh, m.nmat, m.ntex))
    print("geom 分组分布 (组: 数量):", {int(g): int(n) for g, n in zip(*np.unique(m.geom_group, return_counts=True))})
    tri = 0
    biggest = (0, "")
    for g in range(m.ngeom):
        nm = mujoco.mj_id2name(m, mujoco.mjtObj.mjOBJ_GEOM, g) or "(无名)"
        mt = mujoco.mj_id2name(m, mujoco.mjtObj.mjOBJ_MATERIAL, int(m.geom_matid[g])) if m.geom_matid[g] >= 0 else "-"
        bn = mujoco.mj_id2name(m, mujoco.mjtObj.mjOBJ_BODY, int(m.geom_bodyid[g]))
        if m.geom_type[g] == mujoco.mjtGeom.mjGEOM_MESH:
            mi = int(m.geom_dataid[g])
            nf = int(m.mesh_facenum[mi])
            tri += nf
            if nf > biggest[0]:
                biggest = (nf, nm)
        else:
            nf = 0
        print("  组%d 碰撞%d/%d %-11s %-28s 材质 %-14s 面 %6d rgba %s" % (
            m.geom_group[g], m.geom_contype[g], m.geom_conaffinity[g], bn, nm, mt, nf, np.round(m.geom_rgba[g], 2)))
    print("网格三角面合计 %d, 最大单网格 %s %d" % (tri, biggest[1], biggest[0]))
    d = mujoco.MjData(m)
    d.qpos[:] = m.qpos0
    d.qpos[2] = 0.12
    ren = mujoco.Renderer(m, height=300, width=480)
    cam = mujoco.MjvCamera()
    mujoco.mjv_defaultCamera(cam)
    cam.lookat[:] = [0.0, 0.0, 0.15]
    cam.distance = 0.8
    cam.azimuth = 90
    cam.elevation = 10
    mujoco.mj_forward(m, d)
    ren.update_scene(d, camera=cam)
    img = ren.render()
    out = Path(__file__).resolve().parent / "sessions" / "fk_3d" / "_probe3_raw.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(img).save(out)
    print("离屏渲染 OK", img.shape, "→", out)
    print("PIL webp_anim:", features.check("webp_anim"))
    try:
        import importlib
        importlib.import_module("mujoco.viewer")   # 不写 import mujoco.viewer: 那会把 mujoco 变成函数局部名
        print("mujoco.viewer 可导入")
    except Exception as e:  # noqa: BLE001
        print("mujoco.viewer 导入失败:", repr(e))


if __name__ == "__main__":
    sys.exit(main())
