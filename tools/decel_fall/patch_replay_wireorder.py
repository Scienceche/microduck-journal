#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""补丁 (2026-12-14 08:55): real_state_replay.py 的"上一拍动作"也犯了线序错 (同 handover_feats.py, 见 patch_handover_wireorder.py)。

a_raw = tg(wire 序) - HOME_W(训练序): 右髋俯仰 / 右膝 / 右髋偏航 / 右髋侧摆 四个槽的 HOME 错一位 (右膝多算 0.458 rad)。
之后 main() 再按 BB2TR 把 a_raw 从 wire 位搬到训练位 —— 搬的是已经减错的数。改成按 wire 槽取对应的训练序 HOME。
real_dpost (交接后 0.5 s 的帧间差分) 不受影响 (常数偏置在差分里消掉), 顺手改成同一写法。
注意: 08:00 前后的回放日志 (replay_*.log) 都是用错位的 a_raw 跑的; 它们的结论已被 12-14 记录 §8.13 (4) 撤回, 不重跑。
守则 §1: 落盘执行; 锚点 assert; 备份; py_compile; 打完 grep 复核。可重复执行。
"""
import py_compile
import shutil
import sys
from datetime import datetime
from pathlib import Path

P = Path(r"E:\duck_work\decel_fall\real_state_replay.py")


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

    rep('HOME_W = np.array([0, -0.0873, -0.4579, -0.0049, 0.453, 0.3491, 0.3491, 0, 0, 0, 0.0873, 0.4579, 0.0049, -0.453])\n',
        'HOME_W = np.array([0, -0.0873, -0.4579, -0.0049, 0.453, 0.3491, 0.3491, 0, 0, 0, 0.0873, 0.4579, 0.0049, -0.453])\n'
        '# 2026-12-14 08:55 更正: HOME_* 是训练序, 黑匣子 q/tg 是 wire 序 (嘴在 9, 右踝被截掉)。按 wire 槽取对应的训练序 HOME:\n'
        '#   wire 0..8 = 训练序 0..8; wire 9 = 嘴 (不用); wire 10..13 = 右髋偏航/侧摆/俯仰/右膝 = 训练序 9..12。\n'
        'HOME_W_WIRE = HOME_W[[0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 9, 10, 11, 12]]\n'
        'HOME_S_WIRE = HOME_S[[0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 9, 10, 11, 12]]\n')
    rep('a_raw=np.array(tg) - HOME_W, dt=dt,', 'a_raw=np.array(tg) - HOME_W_WIRE, dt=dt,')
    rep('acts = [np.array(fs[i + k]["tg"]) - HOME_S for k in range(9)', 'acts = [np.array(fs[i + k]["tg"]) - HOME_S_WIRE for k in range(9)')
    P.write_text(s, encoding="utf-8")
    py_compile.compile(str(P), doraise=True)
    c = P.read_text(encoding="utf-8")
    assert "a_raw=np.array(tg) - HOME_W_WIRE, dt=dt," in c and "- HOME_S_WIRE for k in range(9)" in c
    print("已打补丁: %s (备份 %s)" % (P, bak.name))


if __name__ == "__main__":
    sys.exit(main())
