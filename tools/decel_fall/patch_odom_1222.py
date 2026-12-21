#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""补丁 (2026-12-22, 幂等): bb_odom.py —— odom.npz 里的 grade (漂移等级) 存成了 object 数组。
为什么: 写 odom_rerun_check.py 时发现 np.load(..., allow_pickle=False) 读不了 odom.npz (ValueError: Object arrays cannot be loaded)。
      之后接 ArUco 动捕的比对脚本按规矩都是 allow_pickle=False 读档, 会在这一步直接崩。grade 是字符串, 存成 <U 数组即可, 数值不变。
备份: bb_odom.py.bak-1222-grade
用法: python decel_fall\patch_odom_1222.py"""
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PAIRS = [
    ('                        seg=seg, grade=np.array(grades), unc=unc, policy=policy, eff=eff, V_min=vmin, src=np.array(src), noise=noise,\n',
     '                        seg=seg, grade=np.array(grades, dtype=str), unc=unc, policy=policy, eff=eff, V_min=vmin, src=np.array(src), noise=noise,   # dtype=str (12-22): object 数组读的时候必须 allow_pickle=True\n'),
]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    p = HERE / "bb_odom.py"
    s = p.read_text(encoding="utf-8")
    if "grade=np.array(grades, dtype=str)" in s:
        print("bb_odom.py: 已经打过, 跳过")
        return 0
    bak = HERE / "bb_odom.py.bak-1222-grade"
    if not bak.exists():
        shutil.copy2(p, bak)
        assert bak.exists(), "备份没写成"
    for old, new in PAIRS:
        n = s.count(old)
        assert n == 1, "待替换文本出现 %d 次 (应为 1): %r" % (n, old[:80])
        s = s.replace(old, new)
    p.write_text(s, encoding="utf-8")
    print("bb_odom.py: 已替换 %d 处, 备份 %s" % (len(PAIRS), bak.name))
    return 0


if __name__ == "__main__":
    sys.exit(main())
