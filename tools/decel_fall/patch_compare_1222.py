#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""补丁 (2026-12-22, 幂等): mocap_compare.py 的“路程”改成速度对时间的积分, 并报告里程计自身的位置抖动。
为什么: 原来直接把公共时间格上的逐格位移加起来当路程。位置只要有毫米级噪声, 逐格累加就把噪声全算成路程
      (30 Hz 格、1 mm 噪声 ≈ 30 mm/s 的假路程); 里程计和动捕两边都会中招。速度是用前后各 --dt 秒的位置差分求的, 对噪声不敏感。
备份: mocap_compare.py.bak-1222-path
用法: python decel_fall\patch_compare_1222.py"""
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TARGET = HERE / "mocap_compare.py"

REPL = [
    ("    path_o = float(np.sum(np.linalg.norm(np.diff(mo, axis=0), axis=1)))\n"
     "    path_m = float(np.sum(np.linalg.norm(np.diff(mm, axis=0), axis=1)))\n"
     "    vo, vm = speed(tg, mo, a.dt), speed(tg, mm, a.dt)\n",
     "    # 路程 = 速度 × 时间格累加。不逐格累加位移: 位置只要有毫米级噪声, 逐格累加就把噪声全算成路程 (30 Hz 下 1 mm 噪声 ≈ 30 mm/s 的假路程)\n"
     "    vo, vm = speed(tg, mo, a.dt), speed(tg, mm, a.dt)\n"
     "    path_o = float(np.nansum(vo) * step)\n"
     "    path_m = float(np.nansum(vm) * step)\n"),
    ('            path_ratio="里程计路程 / 动捕路程 (同一时间格上累加位移)", v_ratio=',
     '            path_ratio="里程计路程 / 动捕路程 (路程 = 速度 × 时间格累加; 速度 = 前后各 speed_dt_s 秒的位置差分)", v_ratio='),
    ('        odom=dict(path_m=path_o, speed_mean=float(np.nanmean(vo))),\n',
     '        odom=dict(path_m=path_o, speed_mean=float(np.nanmean(vo)), '
     'raw_position_jitter_mm=1000 * float(np.sqrt(np.mean(np.sum((oxy - moving_mean(ow, oxy, a.smooth)) ** 2, axis=1))))),\n'),
    ('    print("位置差: RMS %.0f mm, 最大 %.0f mm, 终点 %.0f mm (= 路程的 %.1f%%)" % (\n',
     '    print("位置抖动 (相对 %.1f s 平滑): 里程计 %.1f mm / 动捕 %.1f mm" % (a.smooth, res["odom"]["raw_position_jitter_mm"], 1000 * jitter))\n'
     '    print("位置差: RMS %.0f mm, 最大 %.0f mm, 终点 %.0f mm (= 路程的 %.1f%%)" % (\n'),
]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    s = TARGET.read_text(encoding="utf-8")
    b = TARGET.with_name(TARGET.name + ".bak-1222-path")
    changed = []
    for old, new in REPL:
        if new in s:
            continue
        n = s.count(old)
        assert n == 1, "待替换文本出现 %d 次 (应为 1): %r" % (n, old[:70])
        if not b.exists():
            shutil.copy2(TARGET, b)
            assert b.exists(), "备份没写成"
        s = s.replace(old, new)
        changed.append(old.strip()[:36])
    if changed:
        TARGET.write_text(s, encoding="utf-8")
    print("mocap_compare.py:", "；".join(changed) if changed else "已经是最新, 跳过", "| 备份:", b.name if b.exists() else "无 (还没改过)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
