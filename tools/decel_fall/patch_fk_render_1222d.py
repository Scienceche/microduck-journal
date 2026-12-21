#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""补丁 (2026-12-22, 幂等): 深度自检只查了窗口第一帧 —— 不够。
      实测 (仰角 30°): 第一帧过 (比 1.00), 但 fk_probe23 里站姿帧 / 躺姿帧在同样设置下坏掉 (3099 / 10561)。会不会触发跟姿势有关。
      改成把要出的每一帧 (动图抽帧 + 条带 6 帧) 都查一遍, 取最差的一帧判定。
备份: bb_fk_render.py.bak-1222-checkall"""
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PAIRS = [
    ('    first_ok = next(i for i, f in enumerate(frames) if f["ok"])\n'
     '    ratio, n_floor, n_bare = depth_selfcheck(ren, m, data, cam, qs[first_ok])\n'
     '    print("深度自检: 鸭子像素 画地面 %d / 不画地面 %d (比 %.2f%s)" % (n_floor, n_bare, ratio, "" if ratio >= 0.9 else "  ← 不合格"))\n'
     '    if ratio < 0.9:\n',
     '    pick = np.linspace(0, len(frames) - 1, 6).round().astype(int)        # 与方块版条带 (bb_fk_view.py) 同样 6 帧: 标签时间是同一帧\n'
     '    check = sorted(set(idx) | {int(j) for j in pick})                     # 要出的每一帧都查: 会不会触发深度问题跟姿势有关 (2026-12-22 实测)\n'
     '    ratio, n_floor, n_bare = min((depth_selfcheck(ren, m, data, cam, qs[i]) for i in check), key=lambda t: t[0])\n'
     '    print("深度自检 (%d 帧, 取最差): 鸭子像素 画地面 %d / 不画地面 %d (比 %.2f%s)" % (\n'
     '        len(check), n_floor, n_bare, ratio, "" if ratio >= 0.9 else "  ← 不合格"))\n'
     '    if ratio < 0.9:\n'),
    ('    pick = np.linspace(0, len(frames) - 1, 6).round().astype(int)        # 与方块版条带 (bb_fk_view.py) 同样 6 帧: 标签时间是同一帧\n'
     '    have = {i: im for i, im in zip(idx, imgs)}\n',
     '    have = {i: im for i, im in zip(idx, imgs)}\n'),
]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    p = HERE / "bb_fk_render.py"
    s = p.read_text(encoding="utf-8")
    if "取最差" in s:
        print("bb_fk_render.py: 已经打过, 跳过")
        return 0
    assert "按 id 排除" in s, "先打 patch_fk_render_1222c.py"
    bak = HERE / "bb_fk_render.py.bak-1222-checkall"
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
