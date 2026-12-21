#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""补丁 (2026-12-21, 幂等):
  (1) odom_outlier.py 第一段误把范围限在了第 0 段 (seg[0] == seg) —— 应该看全程; “单脚可用”那段改成“有可用支撑”。
  (2) bb_odom.py integrate() 插值只找到一侧可信帧时用那一侧, 两侧都没有时置 0 —— 否则打滑 / 超限帧的原始值会留在轨迹里。
备份: odom_outlier.py.bak-1221-scope, bb_odom.py.bak-1221-oneside"""
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
JOBS = [
    ("odom_outlier.py", "odom_outlier.py.bak-1221-scope", [
        ("    top = np.argsort(np.where(seg[0] == seg, L, 0))[-a.n:][::-1]\n", "    top = np.argsort(L)[-a.n:][::-1]\n"),
        ("    one = (ncom == 1) & ((flag & (F.F_INTERP | F.F_BODY)) == 0)\n", "    one = (ncom > 0) & ((flag & (F.F_INTERP | F.F_BODY | F.F_SLIP)) == 0)\n"),
        ('    print("单脚可用 (未插值、未触身) 帧里最大的 %d 步:" % a.n)\n', '    print("有可用支撑且未插值 / 未打滑 / 未触身 的帧里最大的 %d 步:" % a.n)\n'),
    ]),
    ("bb_odom.py", "bb_odom.py.bak-1221-oneside", [
        ("        if a is not None and b is not None:\n            step[k] = 0.5 * (step[a] + step[b])\n            flag[k] |= F_INTERP\n",
         "        if a is not None and b is not None:\n            step[k] = 0.5 * (step[a] + step[b])\n            flag[k] |= F_INTERP\n"
         "        elif a is not None or b is not None:          # 只有一侧可信: 用那一侧 (原始值不可信, 不能留)\n"
         "            step[k] = step[a if a is not None else b]\n            flag[k] |= F_INTERP\n"
         "        elif ncom[k] > 0:                            # 打滑 / 超限帧两侧都没有可信帧: 置 0\n"
         "            step[k] = 0.0\n"),
    ]),
]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    for name, bakname, pairs in JOBS:
        p = HERE / name
        s = p.read_text(encoding="utf-8")
        if all(new in s for _, new in pairs):
            print("%s: 已经打过, 跳过" % name)
            continue
        bak = HERE / bakname
        if not bak.exists():
            shutil.copy2(p, bak)
            assert bak.exists(), "备份没写成"
        for old, new in pairs:
            n = s.count(old)
            assert n == 1, "%s: 待替换文本出现 %d 次 (应为 1): %r" % (name, n, old[:60])
            s = s.replace(old, new)
        p.write_text(s, encoding="utf-8")
        print("%s: 已替换 %d 处, 备份 %s" % (name, len(pairs), bak.name))
    return 0


if __name__ == "__main__":
    sys.exit(main())
