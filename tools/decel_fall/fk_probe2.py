#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""网格顶点坐标约定的确定性判法 (2026-12-21; 只读): 临时加一块地板 (box), 用 MuJoCo 自己的 mj_geomDistance 量每个碰撞网格到地板的
距离, 与“顶点直接在 geom 系”/“顶点先过 mesh_pos,mesh_quat”两种约定各自算出的最低点高度对比。哪种对得上就是哪种。
射线法 (mj_ray) 从下往上打会先撞到别的部件, 不可靠 —— bb_fk_replay.validate() 第一版就是这么误报的。
用法: python decel_fall\fk_probe2.py <robot_groundcontact.xml>"""
import sys
from pathlib import Path

import mujoco
import numpy as np

np.set_printoptions(precision=5, suppress=True, linewidth=160)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    spec = mujoco.MjSpec.from_file(str(Path(sys.argv[1]).resolve()))
    floor = spec.worldbody.add_geom()
    floor.name = "probe_floor"
    floor.type = mujoco.mjtGeom.mjGEOM_BOX
    floor.size = [2.0, 2.0, 0.05]
    floor.pos = [0.0, 0.0, -0.05]
    floor.contype = 0
    floor.conaffinity = 0
    m = spec.compile()
    d = mujoco.MjData(m)
    gf = mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_GEOM, "probe_floor")
    d.qpos[:] = m.qpos0
    d.qpos[2] = 0.3                                  # trunk 抬高, 保证不接触
    d.qpos[3:7] = [0.93, 0.12, -0.2, 0.27]
    d.qpos[7:] = [0.0, -0.0873, -0.335, -0.0049, 0.3315, 0.3491, 0.3491, 0.0, 0.0, 0.0, 0.0873, 0.335, 0.0049, -0.3315]
    mujoco.mj_kinematics(m, d)
    print("geom 类型分布:", {int(t): int(n) for t, n in zip(*np.unique(m.geom_type, return_counts=True))})
    worst = {"B": 0.0, "A": 0.0}
    for g in range(m.ngeom):
        if g == gf or not (m.geom_contype[g] | m.geom_conaffinity[g]):
            continue
        mi = int(m.geom_dataid[g])
        R = d.geom_xmat[g].reshape(3, 3)
        if m.geom_type[g] == mujoco.mjtGeom.mjGEOM_MESH and mi >= 0:
            v = np.array(m.mesh_vert[m.mesh_vertadr[mi]: m.mesh_vertadr[mi] + m.mesh_vertnum[mi]], dtype=np.float64)
            zB = float((v @ R[2]).min() + d.geom_xpos[g][2])
            rm = np.zeros(9)
            mujoco.mju_quat2Mat(rm, m.mesh_quat[mi])
            v2 = v @ rm.reshape(3, 3).T + m.mesh_pos[mi]
            zA = float((v2 @ R[2]).min() + d.geom_xpos[g][2])
        else:
            zB = zA = float("nan")
        ft = np.zeros(6)
        dist = mujoco.mj_geomDistance(m, d, gf, g, 1.0, ft)
        nm = mujoco.mj_id2name(m, mujoco.mjtObj.mjOBJ_GEOM, g) or "(无名)"
        bn = mujoco.mj_id2name(m, mujoco.mjtObj.mjOBJ_BODY, int(m.geom_bodyid[g]))
        eB, eA = abs(zB - dist), abs(zA - dist)
        worst["B"] = max(worst["B"], eB if np.isfinite(eB) else 0)
        worst["A"] = max(worst["A"], eA if np.isfinite(eA) else 0)
        print("  %-12s %-24s 引擎距离 %.5f | B 直接 %.5f (差 %+.5f) | A 过 mesh_pos %.5f (差 %+.5f)" % (bn, nm, dist, zB, zB - dist, zA, zA - dist))
    print("最大误差: 约定 B %.2e   约定 A %.2e" % (worst["B"], worst["A"]))


if __name__ == "__main__":
    sys.exit(main())
