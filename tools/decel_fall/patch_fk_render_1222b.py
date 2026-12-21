#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""补丁 (2026-12-22, 幂等): bb_fk_render.py —— 更正 1222 号补丁里的错误结论, 并给深度问题加防护。
更正: 1222 号补丁把“斜视发灰、鸭子像半透明、脚下没阴影”归因于渲染开关 mjRND_HAZE —— 错的。
      后续用数值复核 (fk_probe13 放大逐格看 / fk_probe16 分割渲染数像素 / fk_probe17–24 最小场景): 关 haze 完全没用;
      关阴影 / 反射 / 天空盒 / 雾 / 剔除 / 头灯 / 主光、换地面画法 (小块 / 拆盒子 / 无限平面)、关抗锯齿、调 zfar —— 全都没用。
      真正的原因: 这个 MuJoCo (3.10.0) 的经典渲染器在本机 (GLFW + RTX 5060 Ti, GL 4.6) 上深度精度极差 ——
      同一方位仰角 ≤14° 正常, ≥16° 起地面把鸭子的像素“抢走” (分割渲染里非地面像素从 1 万掉到个位数; 深度图整张变成“很近”);
      唯一有效的旋钮是近平面 znear (默认 0.01×extent = 5 mm): 调到 0.4×extent (≈22 cm) 后 16° 正常, 22° 时好时坏, 30° 以上仍坏。
改法:
  (1) 删掉 scene_flags_off (haze 那套);  (2) build_scene 里 znear = 0.4;
  (3) iso 预设仰角 22° → 16°;  (4) 出图前做一次深度自检 (地面画 / 不画两种分割渲染, 非地面像素数必须基本相等), 不过就报错停下。
备份: bb_fk_render.py.bak-1222-depth
用法: python decel_fall\patch_fk_render_1222b.py"""
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PAIRS = [
    # VIEWS
    ('VIEWS = {"side": (90.0, 12.0), "iso": (125.0, 22.0), "front": (180.0, 8.0)}   # MuJoCo 相机 (方位角°, 仰角°): az=90 → 鸭头朝右 (同方块版侧面)\n',
     'VIEWS = {"side": (90.0, 12.0), "iso": (125.0, 16.0), "front": (180.0, 8.0)}   # MuJoCo 相机 (方位角°, 仰角°): az=90 → 鸭头朝右 (同方块版侧面)\n'
     'ZNEAR = 0.4                                                                  # 近平面 = ZNEAR × extent (≈22 cm): 默认 0.01 时相机一抬高 (≥16°) 深度就失准, 见 depth_selfcheck\n'),
    # 地面放进第 4 组 (自检时好把它单独藏起来)
    ('    fl.material = "fk_floor_mat"\n    fl.contype = fl.conaffinity = 0\n',
     '    fl.material = "fk_floor_mat"\n    fl.contype = fl.conaffinity = 0\n    fl.group = FLOOR_GROUP                                             # 单独一组: 深度自检时要能只把地面藏起来\n'),
    # znear + 断言地面组没被模型占用
    ('    m.vis.headlight.diffuse[:] = [HEADLIGHT] * 3   # 头灯跟着相机走、不投影: 默认 0.4 会把接触阴影冲淡 (斜视时几乎看不见)\n    return m, mujoco.MjData(m)\n',
     '    m.vis.headlight.diffuse[:] = [HEADLIGHT] * 3   # 头灯跟着相机走、不投影: 默认 0.4 会把接触阴影冲淡 (斜视时几乎看不见)\n'
     '    assert FLOOR_GROUP not in set(int(g) for g in m.geom_group[:m.ngeom - 1]), "模型的几何体已经用了第 %d 组, 换一个 FLOOR_GROUP" % FLOOR_GROUP\n'
     '    m.vis.map.znear = ZNEAR                     # 2026-12-22: 默认 0.01 (5 mm) 时相机仰角 ≥16° 深度失准, 鸭子被地面“染透” (fk_probe16–24)\n'
     '    return m, mujoco.MjData(m)\n'),
    # 删 scene_flags_off
    ('def scene_flags_off(scn):\n    """关 mjRND_HAZE: 开着时相机一抬高 (仰角 ≥ ~20°) 画面就发灰、鸭子像被地面颜色染透 (fk_probe10/11/13, 2026-12-22)。"""\n    scn.flags[mujoco.mjtRndFlag.mjRND_HAZE] = 0\n\n\n', ''),
    ('    ren.update_scene(data, camera=cam)\n    scene_flags_off(ren.scene)\n    return Image.fromarray(ren.render())\n',
     '    ren.update_scene(data, camera=cam)\n    return Image.fromarray(ren.render())\n'
     '\n\n'
     'def nonground_pixels(ren, data, cam, floor_id, opt=None):\n'
     '    """分割渲染: 数“不是地面”的像素 (分割图每像素给 (物体 id, 物体类型))。"""\n'
     '    ren.update_scene(data, camera=cam, scene_option=opt)\n'
     '    ren.enable_segmentation_rendering()\n'
     '    seg = ren.render()\n'
     '    ren.disable_segmentation_rendering()\n'
     '    return int(((seg[:, :, 1] == int(mujoco.mjtObj.mjOBJ_GEOM)) & (seg[:, :, 0] != floor_id) & (seg[:, :, 0] >= 0)).sum())\n'
     '\n\n'
     'def depth_selfcheck(ren, m, data, cam, qpos, min_ratio=0.9):\n'
     '    """深度自检: 地面画出来时鸭子的像素数, 必须基本等于把地面藏起来时的像素数。\n'
     '    这个版本的渲染器在本机上相机一抬高深度就失准 —— 地面会把鸭子的像素“抢走”, 画面上鸭子像被地面颜色染透、脚下没阴影\n'
     '    (fk_probe16: 仰角 22° 时非地面像素从 1 万掉到 6 个)。调灯光 / 开关 / 地面画法都没用, 只有近平面和相机仰角有用。\n'
     '    返回比值; 低于 min_ratio 时调用方应当停下。"      ""\n'
     '    data.qpos[:] = qpos\n'
     '    mujoco.mj_forward(m, data)\n'
     '    fid = m.geom("fk_floor").id\n'
     '    n_floor = nonground_pixels(ren, data, cam, fid)\n'
     '    opt = mujoco.MjvOption()\n'
     '    opt.geomgroup[FLOOR_GROUP] = 0\n'
     '    n_bare = nonground_pixels(ren, data, cam, fid, opt)\n'
     '    return n_floor / max(1, n_bare), n_floor, n_bare\n'),
    # run_viewer 里的两处
    ('    with mv.launch_passive(m, data) as viewer:\n        scene_flags_off(viewer.user_scn)                       # 交互窗口同样关 haze\n',
     '    with mv.launch_passive(m, data) as viewer:\n'),
    ('            scene_flags_off(viewer.user_scn)\n            aim_light(m, cam.lookat, viewer.cam.azimuth)     # 用户转视角时灯跟着走\n',
     '            aim_light(m, cam.lookat, viewer.cam.azimuth)     # 用户转视角时灯跟着走\n'),
    # main: 自检
    ('    ren = mujoco.Renderer(m, height=a.height, width=a.width)\n    imgs = []\n',
     '    ren = mujoco.Renderer(m, height=a.height, width=a.width)\n'
     '    first_ok = next(i for i, f in enumerate(frames) if f["ok"])\n'
     '    ratio, n_floor, n_bare = depth_selfcheck(ren, m, data, cam, qs[first_ok])\n'
     '    print("深度自检: 鸭子像素 画地面 %d / 不画地面 %d (比 %.2f%s)" % (n_floor, n_bare, ratio, "" if ratio >= 0.9 else "  ← 不合格"))\n'
     '    if ratio < 0.9:\n'
     '        raise SystemExit("深度自检没过 (比 %.2f < 0.9): 这个相机 (方位 %.0f° 仰角 %.0f° 距离 %.2f m) 下渲染器的深度失准, 地面会把鸭子盖掉。"\n'
     '                         "把仰角降到 16° 以下 (或把距离拉近) 再试; 原因见 depth_selfcheck 的说明。" % (ratio, az, el, dist))\n'
     '    imgs = []\n'),
    ('            im = render_frame(ren, m, data, cam, qs[int(j)])\n', '            im = render_frame(ren, m, data, cam, qs[int(j)])\n'),
]
FLOOR_GROUP_DEF = ("Q14 = [0, 1, 2, 3, 4, 5, 6, 7, 8, 10, 11, 12, 13, 14]",
                   "FLOOR_GROUP = 4                                                              # 地面所在的几何体组 (模型自己用 2 / 3 组)\nQ14 = [0, 1, 2, 3, 4, 5, 6, 7, 8, 10, 11, 12, 13, 14]")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    p = HERE / "bb_fk_render.py"
    s = p.read_text(encoding="utf-8")
    if "def depth_selfcheck(" in s and all(new in s for _, new in PAIRS):
        print("bb_fk_render.py: 已经打过, 跳过")
        return 0
    assert "def aim_light(" in s, "先打 patch_fk_render_1222.py"
    assert "def scene_flags_off(" in s
    bak = HERE / "bb_fk_render.py.bak-1222-depth"
    if not bak.exists():
        shutil.copy2(p, bak)
        assert bak.exists(), "备份没写成"
    for old, new in PAIRS:
        n = s.count(old)
        assert n == 1, "待替换文本出现 %d 次 (应为 1): %r" % (n, old[:70])
        s = s.replace(old, new)
    assert s.count(FLOOR_GROUP_DEF[0]) == 1
    s = s.replace(*FLOOR_GROUP_DEF)
    assert "scene_flags_off" not in s and "mjRND_HAZE" not in s, "haze 相关没清干净"
    p.write_text(s, encoding="utf-8")
    print("bb_fk_render.py: 已替换 %d 处, 备份 %s" % (len(PAIRS), bak.name))
    return 0


if __name__ == "__main__":
    sys.exit(main())
