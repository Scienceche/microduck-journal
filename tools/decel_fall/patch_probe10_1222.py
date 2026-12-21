#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""补丁 (2026-12-22, 幂等): fk_probe10.py 第 4 格“不画地面”—— MjvScene.geoms 不能整体赋值, 改成把地面 alpha 置 0。"""
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
OLD = """        if not draw_floor:
            for g in range(m.ngeom):
                if m.geom_type[g] == mujoco.mjtGeom.mjGEOM_PLANE:
                    ren.scene.geoms = [gg for gg in ren.scene.geoms if gg.objtype != mujoco.mjtObj.mjOBJ_GEOM or gg.objid != g]
"""
NEW = """        if not draw_floor:
            m.geom_rgba[m.geom("fk_floor").id] = [0.0, 0.0, 0.0, 0.0]       # alpha 0 = 不画 (MjvScene.geoms 不能整体赋值)
"""


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    p = HERE / "fk_probe10.py"
    s = p.read_text(encoding="utf-8")
    if NEW in s:
        print("已经打过, 跳过")
        return 0
    bak = HERE / "fk_probe10.py.bak-1222"
    if not bak.exists():
        shutil.copy2(p, bak)
    assert s.count(OLD) == 1
    p.write_text(s.replace(OLD, NEW), encoding="utf-8")
    print("已替换 1 处")
    return 0


if __name__ == "__main__":
    sys.exit(main())
