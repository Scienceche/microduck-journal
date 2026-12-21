#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""补丁 (2026-12-21, 幂等): 回放取景 + 头 / 躯干配色。
为什么: 自己看 fk_replay_roulade_strip.png 发现站立 / 行走帧的头被画面上沿和标签条切掉 (f=760, zc=0.125 时画面顶只到约 0.27 m,
      而站直时头顶在 0.28–0.30 m); 躺倒帧里头和躯干两块黄盒挨在一起分不清。
改法: Cam 加主点下移 dy (画面中心往下挪, 顶部留给标签), 取景拉远抬高; 头用浅一档的黄。
      网页 (JS) 与动图 (PIL) 两边用同一套相机参数口径。
备份: bb_fk_view.py.bak-1220-view / fk_render_check.py.bak-1220-view
用法: python decel_fall\patch_fk_view_1221.py"""
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def patch(name, bak, pairs):
    p = HERE / name
    s = p.read_text(encoding="utf-8")
    if all(new in s for _, new in pairs):
        print("%s: 已经打过, 跳过" % name)
        return
    if not (HERE / bak).exists():
        shutil.copy2(p, HERE / bak)
        assert (HERE / bak).exists() and (HERE / bak).stat().st_size == p.stat().st_size, "备份没写成"
    for old, new in pairs:
        n = s.count(old)
        assert n == 1, "%s: 待替换文本出现 %d 次 (应为 1): %r" % (name, n, old[:60])
        s = s.replace(old, new)
    p.write_text(s, encoding="utf-8")
    print("%s: 已替换 %d 处, 备份 %s" % (name, len(pairs), bak))


VIEW = [
    ("    def __init__(self, theta=-90.0, pitch=15.0, dist=0.62, f=1500.0, zc=0.125, W=960, H=540):",
     "    def __init__(self, theta=-90.0, pitch=15.0, dist=0.62, f=1500.0, zc=0.125, dy=0.0, W=960, H=540):"),
    ("        self.dist, self.f, self.target, self.W, self.H = dist, f, np.array([0.0, 0.0, zc]), W, H",
     "        self.dist, self.f, self.target, self.W, self.H, self.dy = dist, f, np.array([0.0, 0.0, zc]), W, H, dy"),
    ("        return np.stack([self.W / 2 + s * X, self.H / 2 - s * Z, self.dist - Y], axis=1)",
     "        return np.stack([self.W / 2 + s * X, self.H / 2 + self.dy - s * Z, self.dist - Y], axis=1)"),
    ('    """theta = 相机方位角 (度; −90 = 从鸭子右侧看, 头朝右; 0 = 正面), pitch = 仰角, dist = 距离, f = 焦距 (像素), zc = 注视高度。"""',
     '    """theta = 相机方位角 (度; −90 = 从鸭子右侧看, 头朝右; 0 = 正面), pitch = 仰角, dist = 距离, f = 焦距 (像素), zc = 注视高度,\n'
     '    dy = 主点下移 (像素): 画面中心往下挪, 顶部留给标签条。"""'),
    ("BODY_FILL, BODY_LINE, FOOT_FILL, FOOT_LINE = (247, 201, 72), (107, 79, 0), (239, 143, 42), (110, 54, 0)",
     "BODY_FILL, BODY_LINE, FOOT_FILL, FOOT_LINE = (247, 201, 72), (107, 79, 0), (239, 143, 42), (110, 54, 0)\n"
     "HEAD_FILL, HEAD_LINE = (252, 224, 128), (150, 118, 28)    # 头比躯干浅一档: 躺倒时两块黄盒挨在一起要分得开 (2026-12-21)"),
    ('    """body 名 → (填充色, 描边色): 头 / 躯干黄, 脚橙, 其余 (舵机壳等) 灰。"""',
     '    """body 名 → (填充色, 描边色): 躯干黄, 头浅黄, 脚橙, 其余 (舵机壳等) 灰。"""'),
    ('    if b in ("trunk_base", "jaw_soft"):\n        return BODY_FILL, BODY_LINE',
     '    if b == "jaw_soft":\n        return HEAD_FILL, HEAD_LINE\n    if b == "trunk_base":\n        return BODY_FILL, BODY_LINE'),
    ("骨架怎么画 (“方块鸭”): 每个 body 画一个盒 = 该 body 全部网格的包围盒 (fk_meta.json 的 visual_boxes; 头 / 躯干黄, 脚橙,",
     "骨架怎么画 (“方块鸭”): 每个 body 画一个盒 = 该 body 全部网格的包围盒 (fk_meta.json 的 visual_boxes; 躯干黄, 头浅黄, 脚橙,"),
    ("（头 / 躯干黄，脚橙，舵机壳灰）", "（躯干黄，头浅黄，脚橙，舵机壳灰）"),
    ("var cam = {theta:-90, pitch:15, dist:0.62, f:1000, zc:0.125};",
     "var cam = {theta:-90, pitch:15, dist:0.62, f:860, zc:0.165, dy:24};"),
    ("    out.push([W/2 + s*X, H/2 - s*Z, cam.dist - Y]); }",
     "    out.push([W/2 + s*X, H/2 + cam.dy - s*Z, cam.dist - Y]); }"),
    ("        cam = Cam(W=640, H=400, f=760)      # 取景要罩住整只鸭: 头顶在约 0.28–0.30 m (第一版 f=1000 把头切到了画面外)",
     "        # 取景要罩住整只鸭: 站直时头顶在约 0.28–0.30 m, 标签条又占掉顶部 34 px —— 画面可见范围约 −0.05…0.31 m\n"
     "        # (2026-12-21 改; 前两版 f=1000 / f=760, zc=0.125 都把头切在了画面外)\n"
     "        cam = Cam(W=640, H=400, f=620, zc=0.165, dy=18)"),
]
CHECK = [
    ("        mc.lookat[:] = [0.0, 0.0, 0.125]\n        mc.distance = 0.62",
     "        mc.lookat[:] = [0.0, 0.0, 0.165]   # 与盒子骨架那一半同一注视高度 (2026-12-21 改: 0.125 时头被切)\n        mc.distance = 0.72"),
    ("    cam = fv.Cam(theta=a.theta, pitch=15.0, f=760, W=W, H=H)",
     "    cam = fv.Cam(theta=a.theta, pitch=15.0, f=620, zc=0.165, dy=18, W=W, H=H)"),
]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    patch("bb_fk_view.py", "bb_fk_view.py.bak-1221-view", VIEW)
    patch("fk_render_check.py", "fk_render_check.py.bak-1221-view", CHECK)
    return 0


if __name__ == "__main__":
    sys.exit(main())
