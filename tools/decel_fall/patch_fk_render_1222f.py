#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""补丁 (2026-12-22, 幂等): bb_fk_render.py —— 按 fk_probe26/27 的实测把 1222b–e 的三个参数改对。
  • 地面组: 4 → 1。MjvOption 默认只开第 0–2 组 (模型的碰撞网格在第 3 组, 本来就不画); 放第 4 组等于没画地面 ——
    1222b 之后出的条带里没有地面 (所以没影子), 自检两边都不画地面, 比值恒为 1.00, 是个假自检。
  • znear: 0.4 → 保持默认 0.01。实测 (地面真画出来后): znear 0.4 在仰角 12° 就把近处地面裁掉一半 (地面像素只剩 47%),
    22° 时躺姿帧仍坏 (鸭子像素 16%); 没有哪个 znear 能既保住整块地面又修好高仰角。
  • iso 仰角: 16° → 12°。默认 znear 下 12–14° 两个帧都正常 (鸭 1.00 / 地 1.00), 16° 起坏。
  结论: 离屏渲染相机仰角一律 ≤12°; 真正的自检 (地面在第 1 组, 关掉它当参照) 兜底。
备份: bb_fk_render.py.bak-1222-grp"""
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PAIRS = [
    ('VIEWS = {"side": (90.0, 12.0), "iso": (125.0, 16.0), "front": (180.0, 8.0)}', 'VIEWS = {"side": (90.0, 12.0), "iso": (125.0, 12.0), "front": (180.0, 8.0)}'),
    ('ZNEAR = 0.4                                                                  # 近平面 = ZNEAR × extent (≈22 cm): 默认 0.01 时相机一抬高 (≥16°) 深度就失准, 见 depth_selfcheck\n',
     'ZNEAR = 0.01                                                                 # 近平面 = ZNEAR × extent。保持默认: 调大只会把“地面盖住鸭子”推后, 还会裁掉近处地面 (fk_probe27)\n'),
    ('FLOOR_GROUP = 4                                                              # 地面所在的几何体组 (模型自己用 2 / 3 组)\n',
     'FLOOR_GROUP = 1                                                              # 地面所在的几何体组: 必须在 0–2 组 (默认只开这三组; 模型自己用 2 / 3 组), 自检时关掉它当参照\n'),
    ('    m.vis.map.znear = ZNEAR                     # 2026-12-22: 默认 0.01 (5 mm) 时相机仰角 ≥16° 深度失准, 鸭子被地面“染透” (fk_probe16–24)\n',
     '    m.vis.map.znear = ZNEAR                     # 显式写出, 见常量说明\n'),
    ("渲染限制 (2026-12-22 实测, fk_probe16–24): 这个 MuJoCo 版本的离屏渲染在本机上相机仰角 ≥16° 时深度失准 (地面把鸭子“染透”),\n"
     "      只跟近平面和相机仰角有关, 跟灯光 / 开关 / 地面画法无关。所以: znear 调到 0.4×extent, 预设仰角都 ≤16°,\n"
     "      每次出图前跑 depth_selfcheck (画地面 / 不画地面两种分割渲染比鸭子像素数), 不过就报错停下。交互窗口里也别把视角抬太高。\n",
     "渲染限制 (2026-12-22 实测, fk_probe16–27): 这个 MuJoCo 版本的离屏渲染在本机上, 相机仰角 ≥16° 时整张画面会被地面盖住\n"
     "      (鸭子像被地面染透、脚下没阴影; 分割渲染里鸭子像素从 1 万掉到 0, 地面像素涨到 4 倍)。跟灯光 / 开关 / 抗锯齿 / 地面画法都无关;\n"
     "      调大近平面只是把问题推后, 还会裁掉近处地面。所以: 相机仰角一律 ≤12° (预设都是), 近平面保持默认,\n"
     "      每次出图前跑 depth_selfcheck (地面在第 1 组: 画地面 / 关掉地面两种分割渲染比鸭子像素数), 不过就报错停下。交互窗口里也别把视角抬高。\n"),
]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    p = HERE / "bb_fk_render.py"
    s = p.read_text(encoding="utf-8")
    if '"iso": (125.0, 12.0)' in s and "FLOOR_GROUP = 1 " in s:
        print("bb_fk_render.py: 已经打过, 跳过")
        return 0
    assert "取最差" in s, "先打 patch_fk_render_1222d.py"
    bak = HERE / "bb_fk_render.py.bak-1222-grp"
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
