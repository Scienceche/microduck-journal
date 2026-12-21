#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""补丁 (2026-12-22, 幂等): 1222b 打完后回读发现的三个小错:
  (1) depth_selfcheck 的文档串末尾多了一段 '"      ""' (语法错);
  (2) “地面所在组没被模型占用”的断言按“地面是最后一个 geom”写, 实际地面是第 0 个 → 改成按地面 id 排除;
  (3) aim_light 的说明里还留着“每次 update_scene 都会重置场景开关, 所以出图一律走 render_frame”(haze 时代的理由), 删掉;
      模块说明里补上渲染限制 (仰角 ≤16°)。
备份: bb_fk_render.py.bak-1222-fix"""
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PAIRS = [
    ('    返回比值; 低于 min_ratio 时调用方应当停下。"      ""\n', '    返回比值; 低于 min_ratio 时调用方应当停下。"""\n'),
    ('    assert FLOOR_GROUP not in set(int(g) for g in m.geom_group[:m.ngeom - 1]), "模型的几何体已经用了第 %d 组, 换一个 FLOOR_GROUP" % FLOOR_GROUP\n',
     '    fid = m.geom("fk_floor").id                                            # 地面是第 0 个 geom (worldbody 的排在最前), 断言时按 id 排除\n'
     '    assert all(int(m.geom_group[i]) != FLOOR_GROUP for i in range(m.ngeom) if i != fid), "模型的几何体已经用了第 %d 组, 换一个 FLOOR_GROUP" % FLOOR_GROUP\n'),
    ('    这个版本的 Renderer 每次 update_scene 都会重置场景开关, 所以出图一律走 render_frame()。"""\n',
     '    """\n'),
    ("      这里的地面棋盘格、灯光、天空渐变是本脚本临时加的, 不改模型文件。\n",
     "      这里的地面棋盘格、灯光、天空渐变是本脚本临时加的, 不改模型文件。\n"
     "渲染限制 (2026-12-22 实测, fk_probe16–24): 这个 MuJoCo 版本的离屏渲染在本机上相机仰角 ≥16° 时深度失准 (地面把鸭子“染透”),\n"
     "      只跟近平面和相机仰角有关, 跟灯光 / 开关 / 地面画法无关。所以: znear 调到 0.4×extent, 预设仰角都 ≤16°,\n"
     "      每次出图前跑 depth_selfcheck (画地面 / 不画地面两种分割渲染比鸭子像素数), 不过就报错停下。交互窗口里也别把视角抬太高。\n"),
]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    p = HERE / "bb_fk_render.py"
    s = p.read_text(encoding="utf-8")
    if "按 id 排除" in s and all(new in s for _, new in PAIRS):
        print("bb_fk_render.py: 已经打过, 跳过")
        return 0
    assert "def depth_selfcheck(" in s, "先打 patch_fk_render_1222b.py"
    bak = HERE / "bb_fk_render.py.bak-1222-fix"
    if not bak.exists():
        shutil.copy2(p, bak)
        assert bak.exists(), "备份没写成"
    for old, new in PAIRS:
        n = s.count(old)
        assert n == 1, "待替换文本出现 %d 次 (应为 1): %r" % (n, old[:70])
        s = s.replace(old, new)
    p.write_text(s, encoding="utf-8")
    print("bb_fk_render.py: 已替换 %d 处, 备份 %s" % (len(PAIRS), bak.name))
    return 0


if __name__ == "__main__":
    sys.exit(main())
