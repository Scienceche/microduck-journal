#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""补丁 (2026-12-22, 幂等): bb_fk_render.py 灯光与两个渲染缺陷。
证据 (fk_probe6–13, 都是同一帧同一相机只动一个因素):
  • 斜视 (仰角 22°) 画面发灰、鸭子像半透明、脚下没阴影 —— 当时归因于渲染开关 mjRND_HAZE, **后来查明是错的**:
    把 probe13 放大逐格看, 关 haze 并没有用; fk_probe16–24 用分割渲染数像素、换最小场景才定位到真因 —— 这个 MuJoCo 版本在本机上
    相机仰角 ≥16° 时深度失准 (默认近平面 5 mm), 只有近平面 znear 和相机仰角有影响。修法与自检见 patch_fk_render_1222b/c/d。
  • 阴影落到画面外: 灯原来固定在世界系一个方向, 相机一换方位阴影就跑到鸭子身后。改成灯随相机 (方位 = 相机 −35°, 仰角 50°)。
  • 头灯 (跟相机走、不投影) 默认 0.4 太亮, 把接触阴影冲淡 → 降到 0.15, 主光补到 0.55, 地面调亮一档 (probe8 的 G 组)。
  • 条带图的 6 帧改成与方块版条带完全相同的帧序号 (原来各自在抽帧后的序列里取, 同一标签时间下高度对不上)。
备份: bb_fk_render.py.bak-1222-light
用法: python decel_fall\patch_fk_render_1222.py"""
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PAIRS = [
    ("GAP_HOLD = 0.9                                                                # 事件窗口间断处停留 (s)\n",
     "GAP_HOLD = 0.9                                                                # 事件窗口间断处停留 (s)\n"
     "LIGHT_DAZ, LIGHT_EL, LIGHT_DIST = -35.0, 50.0, 10.0                           # 主光: 方位 = 相机方位 −35°, 仰角 50°, 离注视点 10 m (光锥内不衰减 ≈ 平行光)\n"
     "LIGHT_DIFFUSE, LIGHT_AMBIENT, HEADLIGHT = 0.55, 0.25, 0.15                     # 曝光 (fk_probe8 G 组): 头灯跟相机走又不投影, 太亮会冲淡接触阴影\n"),
    ("    grid.rgb1 = [0.91, 0.915, 0.925]\n    grid.rgb2 = [0.81, 0.82, 0.84]\n",
     "    grid.rgb1 = [0.96, 0.965, 0.97]         # 2026-12-22 调亮一档: 原色 (0.91/0.81) 被主光一照是中灰, 白色外壳跟地面分不开\n"
     "    grid.rgb2 = [0.875, 0.885, 0.90]\n"),
    ("    lg.pos = [3.0, -6.0, 7.4]              # = 地面原点沿 −dir 反方向 10 m: 离得远 + 光锥内不衰减 ≈ 平行光 (这个版本的 MjsLight 没有 directional)\n"
     "    lg.dir = [-0.3, 0.6, -0.74]\n"
     "    lg.cutoff = 90.0\n"
     "    lg.exponent = 0.0\n"
     "    lg.diffuse = [0.40, 0.40, 0.40]          # 曝光: 头灯 (0.1/0.4/0.5) 之上叠这盏; 再亮白色壳和橙色喙就被削顶发白 (第一版 0.55/0.45)\n"
     "    lg.ambient = [0.20, 0.20, 0.20]\n"
     "    lg.castshadow = True\n",
     "    lg.pos = [3.0, -6.0, 7.4]              # 占位: 渲染前由 aim_light() 按相机方位摆 (这个版本的 MjsLight 没有 directional; 离得远 + 光锥内不衰减 ≈ 平行光)\n"
     "    lg.dir = [-0.3, 0.6, -0.74]\n"
     "    lg.cutoff = 90.0\n"
     "    lg.exponent = 0.0\n"
     "    lg.diffuse = [LIGHT_DIFFUSE] * 3\n"
     "    lg.ambient = [LIGHT_AMBIENT] * 3\n"
     "    lg.castshadow = True\n"),
    ("    m.geom_conaffinity[:] = 0\n    return m, mujoco.MjData(m)\n",
     "    m.geom_conaffinity[:] = 0\n"
     "    m.vis.headlight.diffuse[:] = [HEADLIGHT] * 3   # 头灯跟着相机走、不投影: 默认 0.4 会把接触阴影冲淡 (斜视时几乎看不见)\n"
     "    return m, mujoco.MjData(m)\n"
     "\n\n"
     "def aim_light(m, lookat, az_cam):\n"
     "    \"\"\"主光摆到“相机方位角 + LIGHT_DAZ、仰角 LIGHT_EL、离注视点 LIGHT_DIST 米”, 照向注视点: 阴影始终落在鸭子侧后方, 画面里看得见。\n"
     "    这个版本的 Renderer 每次 update_scene 都会重置场景开关, 所以出图一律走 render_frame()。\"\"\"\n"
     "    a = math.radians(az_cam + LIGHT_DAZ)\n"
     "    L = np.array([math.cos(a) * math.cos(math.radians(LIGHT_EL)), math.sin(a) * math.cos(math.radians(LIGHT_EL)), math.sin(math.radians(LIGHT_EL))])\n"
     "    lid = m.light(\"fk_light\").id\n"
     "    m.light_pos[lid] = np.asarray(lookat, dtype=np.float64) + LIGHT_DIST * L\n"
     "    m.light_dir[lid] = -L\n"
     "\n\n"
     "def scene_flags_off(scn):\n"
     "    \"\"\"关 mjRND_HAZE: 开着时相机一抬高 (仰角 ≥ ~20°) 画面就发灰、鸭子像被地面颜色染透 (fk_probe10/11/13, 2026-12-22)。\"\"\"\n"
     "    scn.flags[mujoco.mjtRndFlag.mjRND_HAZE] = 0\n"
     "\n\n"
     "def render_frame(ren, m, data, cam, qpos):\n"
     "    \"\"\"摆好一帧 → 离屏渲染成 PIL 图。\"\"\"\n"
     "    data.qpos[:] = qpos\n"
     "    mujoco.mj_forward(m, data)\n"
     "    ren.update_scene(data, camera=cam)\n"
     "    scene_flags_off(ren.scene)\n"
     "    return Image.fromarray(ren.render())\n"),
    ("    cam.azimuth = az\n    cam.elevation = el\n    t0 = time.strftime(\"%m-%d %H:%M:%S\", time.localtime(frames[0][\"wall\"]))\n",
     "    cam.azimuth = az\n    cam.elevation = el\n    aim_light(m, c, az)\n    t0 = time.strftime(\"%m-%d %H:%M:%S\", time.localtime(frames[0][\"wall\"]))\n"),
    ("        data.qpos[:] = qs[i]\n        mujoco.mj_forward(m, data)\n        ren.update_scene(data, camera=cam)\n        img = Image.fromarray(ren.render())\n        fv.draw_label(img, frames[i])\n",
     "        img = render_frame(ren, m, data, cam, qs[i])\n        fv.draw_label(img, frames[i])\n"),
    ("    pick = np.linspace(0, len(imgs) - 1, 6).round().astype(int)\n    for k, j in enumerate(pick):\n        strip.paste(imgs[int(j)], (W * (k % 3), 26 + H * (k // 3)))\n",
     "    pick = np.linspace(0, len(frames) - 1, 6).round().astype(int)        # 与方块版条带 (bb_fk_view.py) 同样 6 帧: 标签时间是同一帧\n"
     "    have = {i: im for i, im in zip(idx, imgs)}\n"
     "    for k, j in enumerate(pick):\n"
     "        im = have.get(int(j))\n"
     "        if im is None:                                                   # 抽帧没抽到的那几帧单独补渲\n"
     "            im = render_frame(ren, m, data, cam, qs[int(j)])\n"
     "            fv.draw_label(im, frames[int(j)])\n"
     "        strip.paste(im, (W * (k % 3), 26 + H * (k // 3)))\n"),
    ("    with mv.launch_passive(m, data) as viewer:\n        viewer.cam.type = mujoco.mjtCamera.mjCAMERA_FREE\n",
     "    with mv.launch_passive(m, data) as viewer:\n        scene_flags_off(viewer.user_scn)                       # 交互窗口同样关 haze\n        viewer.cam.type = mujoco.mjtCamera.mjCAMERA_FREE\n"),
    ("            mujoco.mj_forward(m, data)\n            viewer.sync()\n            if grab and i >= 25 and not grabbed:",
     "            mujoco.mj_forward(m, data)\n            scene_flags_off(viewer.user_scn)\n            aim_light(m, cam.lookat, viewer.cam.azimuth)     # 用户转视角时灯跟着走\n            viewer.sync()\n            if grab and i >= 25 and not grabbed:"),
]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    p = HERE / "bb_fk_render.py"
    s = p.read_text(encoding="utf-8")
    if "def aim_light(" in s and all(new in s for _, new in PAIRS):
        print("bb_fk_render.py: 已经打过, 跳过")
        return 0
    assert 'yaw = np.radians(z["yaw"][i0:i1].astype(np.float64))' in s, "先打 patch_units_1221.py"
    bak = HERE / "bb_fk_render.py.bak-1222-light"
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
