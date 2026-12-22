#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""补丁 (2026-12-22, 幂等): mocap_compare.py 加 --dump <npz>: 把公共时间格上的两条轨迹和速度存下来, 方便事后排查
      (对时、路程比有疑问时不用重跑一遍猜)。不传就不写。
备份: mocap_compare.py.bak-1222-dump
用法: python decel_fall\patch_compare_1222f.py"""
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TARGET = HERE / "mocap_compare.py"

REPL = [
    ('    ap.add_argument("--move-speed", type=float, default=0.03,',
     '    ap.add_argument("--dump", default=None, help="把公共时间格上的两条轨迹 / 速度 / 朝向存成这个 npz (排查用)")\n'
     '    ap.add_argument("--move-speed", type=float, default=0.03,'),
    ('    out = a.out or (str(Path(a.mocap).with_suffix("")) + "_vs_odom")\n',
     '    if a.dump:\n'
     '        np.savez_compressed(a.dump, t=tg, odom_xy=mo, mocap_xy=mm, v_odom=vo, v_mocap=vm, yaw_odom=yaw_o, yaw_mocap=yaw_m, herr=herr,\n'
     '                           offset_s=S, moving=moving)\n'
     '        print("已写出 %s" % a.dump)\n'
     '    out = a.out or (str(Path(a.mocap).with_suffix("")) + "_vs_odom")\n'),
]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    s = TARGET.read_text(encoding="utf-8")
    b = TARGET.with_name(TARGET.name + ".bak-1222-dump")
    changed = []
    for old, new in REPL:
        if new in s:
            continue
        n = s.count(old)
        assert n == 1, "待替换文本出现 %d 次 (应为 1): %r" % (n, old[:60])
        if not b.exists():
            shutil.copy2(TARGET, b)
            assert b.exists(), "备份没写成"
        s = s.replace(old, new)
        changed.append(old.strip()[:34])
    if changed:
        TARGET.write_text(s, encoding="utf-8")
    print("mocap_compare.py:", "；".join(changed) if changed else "已经是最新, 跳过", "| 备份:", b.name if b.exists() else "无 (还没改过)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
