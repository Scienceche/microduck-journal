#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""补丁 (2026-12-14 08:50): handover_feats.py 的"动作"用错了 HOME 的线序 —— 右腿四个关节的 HOME 错位。

错在哪: 黑匣子 q/tg 是 wire 序 [左腿5, 颈头4, 嘴(9), 右髋偏航(10), 右髋侧摆(11), 右髋俯仰(12), 右膝(13)] (右踝被 [:14] 截掉),
  而 HOME_W / HOME_S 是训练序 [左腿5, 颈头4, 右髋偏航(9), 右髋侧摆(10), 右髋俯仰(11), 右膝(12), 右踝(13)]
  (pkg_build/models/<sha>/deployment-contract.json 的 runtime_joint_order + runtime_home_rad)。
  原代码直接 `a = tg(wire) - HOME_W(训练序)`: wire[12] 右髋俯仰 减成了 0.0049 (应减 0.4579), wire[13] 右膝 减成了 -0.453 (应减 0.0049)。
  → 右膝"动作"整体多算 0.458 rad, 右髋俯仰多算约 0.45 rad。§8.11 (1) 那张分箱表的阈值因此是错的 (定性结论待重算)。
  帧间差分类特征 (dtarget_pre / qd_*) 不受影响 —— 常数偏置在差分里消掉。
改法: 按线序逐槽取 HOME (wire 9 是嘴, 不参与)。可重复执行。
守则 §1: 落盘执行; 锚点 assert; 备份; py_compile; 打完 grep 复核。
"""
import py_compile
import shutil
import sys
from datetime import datetime
from pathlib import Path

P = Path(r"E:\duck_work\decel_fall\handover_feats.py")


def main():
    s = P.read_text(encoding="utf-8")
    if "HOME_W_WIRE" in s:
        print("已打过, 不重复")
        return
    bak = P.with_name(P.name + ".bak-wireorder-" + datetime.now().strftime("%Y%m%d-%H%M%S"))
    shutil.copy2(P, bak)

    def rep(old, new):
        nonlocal s
        assert s.count(old) == 1, "锚点应恰好 1 次: %r (%d)" % (old[:50], s.count(old))
        s = s.replace(old, new)

    rep('LEGS = [2, 3, 4, 12, 13]\nKNEES = [3, 13]\n',
        'LEGS = [2, 3, 4, 12, 13]\nKNEES = [3, 13]\n'
        '# 2026-12-14 08:50 更正: HOME_* 是训练序, 黑匣子 q/tg 是 wire 序 (嘴在 9, 右踝被截掉)。按 wire 槽取对应的训练序 HOME:\n'
        '#   wire 0..8 同训练序 0..8; wire 9 = 嘴 (不用); wire 10..13 = 右髋偏航/侧摆/俯仰/右膝 = 训练序 9..12。\n'
        'HOME_W_WIRE = HOME_W[[0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 9, 10, 11, 12]]      # 第 9 位是嘴, 占位用训练序 9 的值, 不参与统计\n'
        'HOME_S_WIRE = HOME_S[[0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 9, 10, 11, 12]]\n')
    rep('    a = a_last - HOME_W\n', '    a = a_last - HOME_W_WIRE\n')
    P.write_text(s, encoding="utf-8")
    py_compile.compile(str(P), doraise=True)
    c = P.read_text(encoding="utf-8")
    assert "a = a_last - HOME_W_WIRE" in c and "a = a_last - HOME_W\n" not in c
    for k in ("HOME_W_WIRE", "HOME_S_WIRE"):
        assert k in c, k
    print("已打补丁: %s (备份 %s)" % (P, bak.name))


if __name__ == "__main__":
    sys.exit(main())
