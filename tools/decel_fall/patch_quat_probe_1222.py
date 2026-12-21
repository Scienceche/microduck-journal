#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""补丁 (2026-12-22, 幂等): quat_probe.py 的说明头 —— 它的前提 (“12-15 的 yaw 一帧 +3.1° 一帧 −3.1° 地跳”) 是错的。
真相 (角度单位事故, 见 patch_units_1221.py): 当时 npz 里 yaw 存的是弧度 (CSV 才是度), “±3.1” 是 ±π 处的卷绕, 不是 3.1° 的量化台阶。
本探针自己的输出 (12-22 对 blackbox_1215 复跑): 四元数分量 1.6–2.3 万个不同值, yaw 相邻间隔中位 0.009°, 帧间 yaw 变化中位 0.277°、
符号翻转率 0.35 —— 没有粗量化。只改说明, 代码不动。
备份: quat_probe.py.bak-1222-note
用法: python decel_fall\patch_quat_probe_1222.py"""
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
OLD = ('r"""探针 (2026-12-21; 只读): 黑匣子 quat 的量化 —— 12-15 的 yaw 一帧 +3.1° 一帧 −3.1° 地跳, 看原始四元数分量是不是存得太粗。\n')
NEW = ('r"""探针 (2026-12-21; 只读): 黑匣子 quat 的量化 —— 12-15 的 yaw 一帧 +3.1° 一帧 −3.1° 地跳, 看原始四元数分量是不是存得太粗。\n'
       '【12-22 更正】上面这个前提是错的: 当时 npz 里 yaw 存的是弧度 (CSV 才是度), “±3.1” 是 ±π 处的卷绕, 不是 3.1° 的量化台阶\n'
       '      (角度单位事故, 见 patch_units_1221.py; npz 从 12-21 23:59 起改存度, 本脚本现在按度读)。\n'
       '      本探针对 blackbox_1215 的输出: 四元数分量 1.6–2.3 万个不同值, yaw 相邻间隔中位 0.009°, 帧间 yaw 变化中位 0.277°、\n'
       '      符号翻转率 0.35 (白噪声交替才接近 1) —— 没有粗量化。\n')


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    p = HERE / "quat_probe.py"
    s = p.read_text(encoding="utf-8")
    if "【12-22 更正】" in s:
        print("quat_probe.py: 已经打过, 跳过")
        return 0
    bak = HERE / "quat_probe.py.bak-1222-note"
    if not bak.exists():
        shutil.copy2(p, bak)
        assert bak.exists(), "备份没写成"
    n = s.count(OLD)
    assert n == 1, "待替换文本出现 %d 次 (应为 1)" % n
    p.write_text(s.replace(OLD, NEW), encoding="utf-8")
    print("quat_probe.py: 已替换 1 处, 备份 %s" % bak.name)
    return 0


if __name__ == "__main__":
    sys.exit(main())
