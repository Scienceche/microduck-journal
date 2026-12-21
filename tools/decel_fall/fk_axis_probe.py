#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""探针 (2026-12-21; 只读): 模型躯干系哪边是“前” —— 嘴尖 / 摄像头 / ToF 相对躯干原点的 x, y 坐标。
为什么: 里程计“前进方向”按 +x 算; 行走数据里支撑脚总在后半段越落越后, 要排除“模型 +x 其实朝后”的可能。
用法: python decel_fall\fk_axis_probe.py <robot_groundcontact.xml>"""
import sys
from pathlib import Path

import mujoco
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bb_fk_replay as fkr  # noqa: E402


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    sk = fkr.Skeleton(sys.argv[1])
    m, d = sk.m, sk.d
    d.qpos[:] = m.qpos0
    mujoco.mj_kinematics(m, d)
    b = sk.body_names.index("trunk_base")
    print("躯干系 (mm): 站立零位")
    for n in ("mouth_tip", "head_camera", "tof", "head_imu", "imu"):
        if n in sk.sites:
            p = (d.site_xpos[sk.sites[n]] - d.xpos[b]) @ d.xmat[b].reshape(3, 3)
            print("  site %-12s x %+7.1f  y %+7.1f  z %+7.1f" % (n, 1000 * p[0], 1000 * p[1], 1000 * p[2]))
    for n in ("left_foot", "right_foot"):
        if n in sk.sites:
            p = (d.site_xpos[sk.sites[n]] - d.xpos[b]) @ d.xmat[b].reshape(3, 3)
            print("  site %-12s x %+7.1f  y %+7.1f  z %+7.1f" % (n, 1000 * p[0], 1000 * p[1], 1000 * p[2]))
    for n in ("ankle_left", "ankle_right", "jaw_soft", "neck"):
        i = sk.body_names.index(n)
        p = (d.xpos[i] - d.xpos[b]) @ d.xmat[b].reshape(3, 3)
        print("  body %-12s x %+7.1f  y %+7.1f  z %+7.1f" % (n, 1000 * p[0], 1000 * p[1], 1000 * p[2]))
    # 脚底碰撞网格的前后范围
    for g in sk.foot_g:
        Rg = d.geom_xmat[g].reshape(3, 3)
        k = sk.cg.index(g)
        v = sk.hull[k] @ Rg.T + d.geom_xpos[g] - d.xpos[b]
        print("  %-22s x %+7.1f…%+7.1f  y %+7.1f…%+7.1f" % (sk.cname[k], 1000 * v[:, 0].min(), 1000 * v[:, 0].max(), 1000 * v[:, 1].min(), 1000 * v[:, 1].max()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
