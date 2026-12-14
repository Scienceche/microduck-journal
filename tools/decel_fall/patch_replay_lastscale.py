#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""补丁 (2026-12-14 08:05): real_state_replay.py 加 --last-scale (交接第一帧"上一拍动作"的整体倍率)。

依据 (handover_feats.py, 150 次真机交接): 按交接那一拍 walk 网络最后一拍腿部动作最大值分箱, 摔率
  <0.5: 0/52; 0.5-0.7: 3/60; 0.7-0.9: 4/30; 0.9-1.1: 2/6; >=1.1: 2/2 —— 单调上升。
  假说: 大的 last_action (摆动腿) 把 stand 网络的递推带进大幅正负翻转。回放里真实值已经放进去过 (a_raw = tg - HOME_W),
  但黑匣子 60 ms 采样, 速度被低估。这个开关用来扫: last_action 放大多少倍、关节速度放大多少倍时, 在役策略开始摔。
默认 1.0 = 与以前完全相同。可重复执行。守则 §1: 落盘执行、assert、备份、编译、grep 复核。
"""
import py_compile
import shutil
import sys
from datetime import datetime
from pathlib import Path

P = Path(r"E:\duck_work\decel_fall\real_state_replay.py")


def main():
    s = P.read_text(encoding="utf-8")
    if '"--last-scale"' in s:
        print("已打过, 不重复")
        return
    bak = P.with_name(P.name + ".bak-lastscale-" + datetime.now().strftime("%Y%m%d-%H%M%S"))
    shutil.copy2(P, bak)

    def rep(old, new):
        nonlocal s
        assert s.count(old) == 1, "锚点应恰好 1 次: %r (%d)" % (old[:50], s.count(old))
        s = s.replace(old, new)

    rep('''    ap.add_argument("--seed", type=int, default=0, help="噪声随机种子")
''',
        '''    ap.add_argument("--seed", type=int, default=0, help="噪声随机种子")
    ap.add_argument("--last-scale", type=float, default=1.0, help="交接第一帧上一拍动作的整体倍率 (默认 1 = 真机原值)")
''')
    rep('''        last[n] = a14
''',
        '''        last[n] = a14 * a.last_scale
''')
    rep('''        over += "_jv%g%s_s%d" % (a.jv, ("_ou%g" % a.ou_tau) if a.ou_tau > 0 else "", a.seed)
''',
        '''        over += "_jv%g%s_s%d" % (a.jv, ("_ou%g" % a.ou_tau) if a.ou_tau > 0 else "", a.seed)
    if a.last_scale != 1.0:
        assert a.last_scale > 0, a.last_scale
        over += "_last%g" % a.last_scale
        print("上一拍动作整体 ×%g" % a.last_scale, flush=True)
''')
    rep('''                          jv_noise=a.jv, ou_tau=a.ou_tau, seed=a.seed),
''',
        '''                          jv_noise=a.jv, ou_tau=a.ou_tau, seed=a.seed, last_scale=a.last_scale),
''')
    P.write_text(s, encoding="utf-8")
    py_compile.compile(str(P), doraise=True)
    c = P.read_text(encoding="utf-8")
    for key in ('"--last-scale"', "last[n] = a14 * a.last_scale", 'over += "_last%g"', "last_scale=a.last_scale"):
        assert key in c, key
    print("已打补丁: %s (备份 %s)" % (P, bak.name))


if __name__ == "__main__":
    sys.exit(main())
