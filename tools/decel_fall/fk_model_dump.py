#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""把机器人 MJCF 的运动学树打印出来 (2026-12-21 写; 只读): body / 父 / 安装位姿 / 质量 / 关节 (名、轴、范围、qpos 地址) /
碰撞体 / site。为什么: 黑匣子 → 全身 3D 姿态重建 (bb_fk_replay.py) 要知道 q15 的 wire 序怎么对到模型关节、脚底 / 头顶是哪个 geom。
用法: python decel_fall\fk_model_dump.py <robot_*.xml> [--geoms]"""
import sys
from pathlib import Path

import mujoco
import numpy as np

np.set_printoptions(precision=4, suppress=True, linewidth=150)
TYP = {mujoco.mjtGeom.mjGEOM_PLANE: "plane", mujoco.mjtGeom.mjGEOM_SPHERE: "sphere", mujoco.mjtGeom.mjGEOM_CAPSULE: "capsule",
       mujoco.mjtGeom.mjGEOM_BOX: "box", mujoco.mjtGeom.mjGEOM_MESH: "mesh", mujoco.mjtGeom.mjGEOM_CYLINDER: "cylinder"}
JT = {mujoco.mjtJoint.mjJNT_FREE: "free", mujoco.mjtJoint.mjJNT_BALL: "ball", mujoco.mjtJoint.mjJNT_HINGE: "hinge",
      mujoco.mjtJoint.mjJNT_SLIDE: "slide"}


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    m = mujoco.MjModel.from_xml_path(str(Path(sys.argv[1]).resolve()))
    show_geoms = "--geoms" in sys.argv

    def name(obj, i):
        return mujoco.mj_id2name(m, obj, i) or ""

    print("nbody %d  nq %d  nv %d  ngeom %d  总质量 %.4f kg" % (m.nbody, m.nq, m.nv, m.ngeom, m.body_mass[1:].sum()))
    for i in range(m.nbody):
        p = int(m.body_parentid[i])
        print("[%2d] %-18s 父=%-12s pos=%s quat=%s 质量 %.1f g  ipos=%s" % (
            i, name(mujoco.mjtObj.mjOBJ_BODY, i), name(mujoco.mjtObj.mjOBJ_BODY, p) if p >= 0 else "-",
            m.body_pos[i], m.body_quat[i], 1000 * m.body_mass[i], m.body_ipos[i]))
        for j in range(m.body_jntadr[i], m.body_jntadr[i] + m.body_jntnum[i]):
            print("       关节 qposadr=%d dofadr=%d  %-22s %-6s 轴=%s 范围=%s" % (
                m.jnt_qposadr[j], m.jnt_dofadr[j], name(mujoco.mjtObj.mjOBJ_JOINT, j), JT[m.jnt_type[j]], m.jnt_axis[j], m.jnt_range[j]))
        for s in range(m.nsite):
            if m.site_bodyid[s] == i:
                print("       site %-22s pos=%s quat=%s" % (name(mujoco.mjtObj.mjOBJ_SITE, s), m.site_pos[s], m.site_quat[s]))
        if show_geoms:
            for g in range(m.body_geomadr[i], m.body_geomadr[i] + m.body_geomnum[i]):
                print("       geom %-26s %-8s size=%s pos=%s contype=%d conaff=%d" % (
                    name(mujoco.mjtObj.mjOBJ_GEOM, g), TYP[m.geom_type[g]], m.geom_size[g], m.geom_pos[g], m.geom_contype[g], m.geom_conaffinity[g]))
    # 默认 (qpos0) 位形下的 body 位置 —— 看一眼站立高度
    d = mujoco.MjData(m)
    mujoco.mj_kinematics(m, d)
    mujoco.mj_comPos(m, d)
    print()
    print("qpos0 下各 body 原点的世界坐标 (根 = trunk_base):")
    for i in range(1, m.nbody):
        print("   %-18s %s" % (name(mujoco.mjtObj.mjOBJ_BODY, i), d.xpos[i]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
