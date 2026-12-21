#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""补丁 (2026-12-22, 幂等): bb_fk_render.py —— 验收 (12-22 第二轮) 判“真实网格里白色外壳渲染成中灰带黑斑”。
原因 (fk_probe28): 这个 MuJoCo 版本在本机上阴影贴图会把鸭子自己打花 —— 外壳大半被误判成阴影, 成了“迷彩”;
      关掉阴影外壳就是干净的白 / 灰 / 橙 (鸭子像素亮度中位 51→92, p90 93→122), 而 shadowsize 8192 / shadowclip 0.5、2 / shadowscale 0.5
      全都跟现状逐像素一样, 灯拉近也没用。可地面上那条接触阴影是对的, 而且是上一轮验收点名要的。
改法: render_frame 画两遍再合成 —— 鸭子像素取“不开阴影”那一遍; 地面 / 天空像素用两遍的比值当接触阴影, 按 SHADOW_K 压暗。
      同时曝光提上来 (fk_probe28 V8: 环境光 .45 / 头灯 .40, 外壳才像白的), 地面棋盘格相应调暗一档, 白鸭才站得出来。
      交互窗口 (--viewer) 没法合成, 干脆关阴影 (注释写明)。
备份: bb_fk_render.py.bak-1222-shadow
用法: python decel_fall\patch_fk_render_1222g.py"""
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PAIRS = [
    # 文档: 渲染限制后面补一段阴影合成
    ('      每次出图前跑 depth_selfcheck (地面在第 1 组: 画地面 / 关掉地面两种分割渲染比鸭子像素数), 不过就报错停下。交互窗口里也别把视角抬高。\n',
     '      每次出图前跑 depth_selfcheck (地面在第 1 组: 画地面 / 关掉地面两种分割渲染比鸭子像素数), 不过就报错停下。交互窗口里也别把视角抬高。\n'
     '阴影 (2026-12-22 实测, fk_probe28): 同一个渲染器的阴影贴图会把鸭子自己打花 (白色外壳大半被误判成阴影), 调阴影贴图参数没用。\n'
     '      所以离屏出图是“画两遍再合成”: 鸭子像素不开阴影, 地面像素拿两遍的比值当接触阴影 (见 render_frame)。交互窗口只能关阴影。\n'),
    ('LIGHT_DIFFUSE, LIGHT_AMBIENT, HEADLIGHT = 0.50, 0.25, 0.25                     # 曝光 (fk_probe25 L3 组, 深度问题修好之后重选)\n',
     'LIGHT_DIFFUSE, LIGHT_AMBIENT, HEADLIGHT = 0.50, 0.45, 0.40                     # 曝光 (fk_probe28 V8 组: 环境光 / 头灯提上来白壳才是白的; 12-22 之前是 .50/.25/.25, 鸭子整体偏暗)\n'
     'SHADOW_K = 0.75                                                             # 合成接触阴影的强度: 被影子盖住的地面最暗压到亮处的 1−SHADOW_K (25%)\n'),
    ('    grid.rgb1 = [0.96, 0.965, 0.97]         # 2026-12-22 调亮一档: 原色 (0.91/0.81) 被主光一照是中灰, 白色外壳跟地面分不开\n'
     '    grid.rgb2 = [0.875, 0.885, 0.90]\n',
     '    grid.rgb1 = [0.77, 0.775, 0.78]         # 地面亮度: 曝光 (环境光 .45 / 头灯 .40) 下这两个颜色出来约 160 / 148, 白色外壳 (~220) 站得出来, 影子也看得见\n'
     '    grid.rgb2 = [0.70, 0.71, 0.72]          # (12-22 前是 0.96 / 0.875, 配旧的暗曝光; 换曝光后地面发白 198, 跟白壳分不开)\n'),
    ('    m.vis.headlight.diffuse[:] = [HEADLIGHT] * 3   # 头灯跟着相机走、不投影: 默认 0.4 会把接触阴影冲淡 (斜视时几乎看不见)\n',
     '    m.vis.headlight.diffuse[:] = [HEADLIGHT] * 3   # 头灯跟着相机走。注意它会被并进 0 号灯, 所以也在阴影贴图的管辖内 (影子里连头灯一起没)\n'),
    ('def render_frame(ren, m, data, cam, qpos):\n'
     '    """摆好一帧 → 离屏渲染成 PIL 图。"""\n'
     '    data.qpos[:] = qpos\n'
     '    mujoco.mj_forward(m, data)\n'
     '    ren.update_scene(data, camera=cam)\n'
     '    return Image.fromarray(ren.render())\n',
     'SHADOW = mujoco.mjtRndFlag.mjRND_SHADOW\n'
     '\n'
     '\n'
     'def render_frame(ren, m, data, cam, qpos):\n'
     '    """摆好一帧 → 离屏渲染成 PIL 图。画两遍再合成 (2026-12-22, fk_probe28)。\n'
     '    这个版本在本机上阴影贴图会把鸭子自己打花 (白色外壳大半被误判成阴影), 调阴影贴图参数没用; 可地面上那条接触阴影是对的。\n'
     '    所以: 鸭子像素取“不开阴影”那一遍 (干净的明暗); 地面 / 天空像素用两遍的比值当接触阴影, 按 SHADOW_K 压暗。"""\n'
     '    data.qpos[:] = qpos\n'
     '    mujoco.mj_forward(m, data)\n'
     '    ren.update_scene(data, camera=cam)\n'
     '    ren.scene.flags[SHADOW] = 1\n'
     '    sh = np.asarray(ren.render(), dtype=np.float64)\n'
     '    ren.update_scene(data, camera=cam)\n'
     '    ren.scene.flags[SHADOW] = 0\n'
     '    out = np.asarray(ren.render(), dtype=np.float64)\n'
     '    ren.update_scene(data, camera=cam)\n'
     '    ren.enable_segmentation_rendering()\n'
     '    seg = ren.render()\n'
     '    ren.disable_segmentation_rendering()\n'
     '    fid = m.geom("fk_floor").id\n'
     '    duck = (seg[:, :, 1] == int(mujoco.mjtObj.mjOBJ_GEOM)) & (seg[:, :, 0] != fid) & (seg[:, :, 0] >= 0)\n'
     '    s = np.clip(sh / np.maximum(out, 1.0), 0.0, 1.0).min(axis=2)          # 这格地面被影子压到亮处的几成 (没影子 = 1; 天空两遍一样也是 1)\n'
     '    out *= np.where(duck, 1.0, 1.0 - SHADOW_K * (1.0 - s))[:, :, None]\n'
     '    return Image.fromarray(np.clip(np.rint(out), 0, 255).astype(np.uint8))\n'),
    # 交互窗口: 关阴影
    ('            aim_light(m, cam.lookat, viewer.cam.azimuth)     # 用户转视角时灯跟着走\n'
     '            viewer.sync()\n',
     '            aim_light(m, cam.lookat, viewer.cam.azimuth)     # 用户转视角时灯跟着走\n'
     '            viewer.scene.flags[SHADOW] = 0                   # 交互窗口做不了合成: 关阴影, 否则鸭子被阴影贴图打花 (见 render_frame)\n'
     '            viewer.sync()\n'),
    ('    ap.add_argument("--viewer", action="store_true", help="改开 MuJoCo 交互窗口循环播放 (鼠标转视角 / 滚轮缩放; 关窗退出)")\n',
     '    ap.add_argument("--viewer", action="store_true", help="改开 MuJoCo 交互窗口循环播放 (鼠标转视角 / 滚轮缩放; 关窗退出; 窗口里没有接触阴影)")\n'),
]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    p = HERE / "bb_fk_render.py"
    s = p.read_text(encoding="utf-8")
    if "SHADOW_K = 0.75" in s and all(new in s for _, new in PAIRS):
        print("bb_fk_render.py: 已经打过, 跳过")
        return 0
    assert 'VIEWS = {"side": (90.0, 12.0)' in s, "先打 patch_fk_render_1222*.py (仰角 12° 那一版)"
    bak = HERE / "bb_fk_render.py.bak-1222-shadow"
    if not bak.exists():
        shutil.copy2(p, bak)
        assert bak.exists(), "备份没写成"
    for old, new in PAIRS:
        n = s.count(old)
        assert n == 1, "待替换文本出现 %d 次 (应为 1): %r" % (n, old[:80])
        s = s.replace(old, new)
    p.write_text(s, encoding="utf-8")
    print("bb_fk_render.py: 已替换 %d 处, 备份 %s" % (len(PAIRS), bak.name))
    return 0


if __name__ == "__main__":
    sys.exit(main())
