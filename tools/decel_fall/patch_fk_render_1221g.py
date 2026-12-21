#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""补丁 (2026-12-21, 幂等): 灯太亮 (斜视角下模型被曝白发粉) + 离屏帧缓冲上限。
为什么: 交互窗口截图里模型发白, 一度怀疑是窗口渲染或截图时机; fk_probe5.py 同进程对照 (同帧同相机, 窗口 vs 离屏)
      两张一模一样地发白 —— 是灯的问题: MuJoCo 头灯 (环境 0.1 / 漫反射 0.4 / 高光 0.5) 之上又叠了自己加的
      环境 0.45 + 漫反射 0.55, 朝向相机的面白色壳 0.85×1.39 > 1 被削平, 橙色喙红通道削顶变成粉白。调到 环境 0.2 / 漫反射 0.4。
      另: 离屏帧缓冲默认只有 640×480, 按请求的分辨率放大 (fk_probe5 第一跑就撞了 1706 > 640)。
备份: bb_fk_render.py.bak-1221-exposure
用法: python decel_fall\patch_fk_render_1221g.py"""
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PAIRS = [
    ("    lg.diffuse = [0.55, 0.55, 0.55]\n    lg.ambient = [0.45, 0.45, 0.45]\n",
     "    lg.diffuse = [0.40, 0.40, 0.40]          # 曝光: 头灯 (0.1/0.4/0.5) 之上叠这盏; 再亮白色壳和橙色喙就被削顶发白 (第一版 0.55/0.45)\n"
     "    lg.ambient = [0.20, 0.20, 0.20]\n"),
    ("    m.geom_contype[:] = 0                 # 只做运动学 + 渲染: 高度 / 触地点已由 bb_fk_replay 用碰撞网格算好, 这里不算碰撞\n",
     "    m.vis.global_.offwidth, m.vis.global_.offheight = 1920, 1080   # 离屏帧缓冲默认 640×480, 不够大时 Renderer 直接报错\n"
     "    m.geom_contype[:] = 0                 # 只做运动学 + 渲染: 高度 / 触地点已由 bb_fk_replay 用碰撞网格算好, 这里不算碰撞\n"),
]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    p = HERE / "bb_fk_render.py"
    s = p.read_text(encoding="utf-8")
    if all(new in s for _, new in PAIRS):
        print("bb_fk_render.py: 已经打过, 跳过")
        return 0
    bak = HERE / "bb_fk_render.py.bak-1221-exposure"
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
