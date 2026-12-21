#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""探针 (2026-12-22; 只读): 斜视里鸭子像是半透明 (fk_probe8 放大后能透过身子看到地面格线), 侧视却是实心的。
      查模型里有多少几何体 / 材质带透明 (alpha<1), 以及渲染场景里的开关 (雾 / 阴影 / 光晕)。
用法: python decel_fall\fk_probe9.py"""
import json
import sys
from pathlib import Path

import mujoco
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bb_fk_render as fr  # noqa: E402


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    meta = json.loads(str(np.load(Path(fr.__file__).parent / "sessions" / "fk_3d" / "blackbox_1220" / "fk_frames.npz", allow_pickle=False)["meta"]))
    m, d = fr.build_scene(meta)
    a = m.geom_rgba[:, 3]
    print("geom %d 个: alpha<1 的 %d 个; alpha 取值 %s" % (m.ngeom, int((a < 0.999).sum()), sorted(set(np.round(a, 3).tolist()))))
    ma = m.mat_rgba[:, 3]
    print("material %d 个: alpha<1 的 %d 个 %s" % (m.nmat, int((ma < 0.999).sum()), [(m.material(i).name, round(float(ma[i]), 3)) for i in range(m.nmat) if ma[i] < 0.999][:12]))
    low = [i for i in range(m.ngeom) if a[i] < 0.999]
    for i in low[:12]:
        g = m.geom(i)
        print("  geom %s body %s group %d mat %s rgba %s" % (g.name, m.body(g.bodyid[0]).name, g.group[0], m.material(g.matid[0]).name if g.matid[0] >= 0 else "-", np.round(m.geom_rgba[i], 3)))
    print("材质反射率 reflectance: 非零的 %d 个, 最大 %.3f; 发光 emission 最大 %.3f; specular 最大 %.3f, shininess 最大 %.3f" % (
        int((m.mat_reflectance > 0).sum()), float(m.mat_reflectance.max()), float(m.mat_emission.max()), float(m.mat_specular.max()), float(m.mat_shininess.max())))
    print("geom 自带 reflectance (matid=-1):", int((m.geom_reflectance > 0).sum()))
    R = mujoco.mjtRndFlag
    print("mjRND 开关名:", [n for n in dir(R) if n.startswith("mjRND_")])
    ren = mujoco.Renderer(m, height=240, width=320)
    ren.update_scene(d)
    print("Renderer 默认场景开关:", {n: int(ren.scene.flags[getattr(R, n)]) for n in dir(R) if n.startswith("mjRND_")})
    ren.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
