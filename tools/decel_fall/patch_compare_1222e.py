#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""补丁 (2026-12-22, 幂等): mocap_compare.py 的“路程比”只在动着的时间格上算 (动捕平滑后速度 ≥ --move-speed, 默认 0.03 m/s)。
为什么: 站着不动时速度不是 0 而是噪声的绝对值 (动捕约 0.015 m/s), 取模累加就成了一段假路程 —— 自测里 6 s 的站立 / 原地转
      给动捕多加了约 9 cm、给里程计多加了约 6 cm, 路程比从 0.70 被拉到 0.69。站立段本来就不含“量到几成”的信息。
      全部时间格的比值照样留在 json 里 (path_ratio_all_points)。
备份: mocap_compare.py.bak-1222-moving
用法: python decel_fall\patch_compare_1222e.py"""
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TARGET = HERE / "mocap_compare.py"

REPL = [
    ("    path_o = float(np.nansum(vo) * step)\n    path_m = float(np.nansum(vm) * step)\n",
     "    path_o = float(np.nansum(vo) * step)\n    path_m = float(np.nansum(vm) * step)\n"
     "    # 只在动着的时间格上再算一遍路程 (站着不动时速度是噪声的绝对值, 取模累加会变成假路程; 站立段也不含“量到几成”的信息)\n"
     "    moving = np.isfinite(vo) & np.isfinite(vm) & (vm >= a.move_speed)\n"
     "    assert moving.sum() >= 30, \"动着的时间格太少 (%d): 这段几乎没走, 量不出路程比\" % int(moving.sum())\n"
     "    path_o_mv = float(np.nansum(vo[moving]) * step)\n"
     "    path_m_mv = float(np.nansum(vm[moving]) * step)\n"),
    ('        path_ratio=path_o / path_m if path_m > 0 else float("nan"),\n',
     '        path_ratio=path_o_mv / path_m_mv if path_m_mv > 0 else float("nan"), path_ratio_all_points=path_o / path_m if path_m > 0 else float("nan"),\n'
     '        moving=dict(threshold_m_s=a.move_speed, fraction=float(moving.mean()), odom_path_m=path_o_mv, mocap_path_m=path_m_mv),\n'),
    ('            path_ratio="里程计路程 / 动捕路程 (路程 = 速度 × 时间格累加; 速度 = 前后各 speed_dt_s 秒的位置差分)", ',
     '            path_ratio="里程计路程 / 动捕路程 (只在动捕速度 ≥ move_speed 的时间格上累加; 路程 = 速度 × 时间格; 速度 = 前后各 speed_dt_s 秒的位置差分); '
     'path_ratio_all_points = 全部时间格上的同一个比值, 含站立段的噪声路程", '),
    ('    print("路程: 里程计 %.3f m / 动捕 %.3f m → 比值 %.2f;  逐秒速度比 均值 %.2f ± %.2f (n=%d, 范围 %.2f–%.2f)" % (\n'
     '        path_o, path_m, res["path_ratio"], res["v_ratio"]["mean"], res["v_ratio"]["std"], res["v_ratio"]["n"], res["v_ratio"]["min"], res["v_ratio"]["max"]))\n',
     '    print("路程 (只在动着的时间格上, 动捕速度 ≥ %.2f m/s, 占 %.0f%%): 里程计 %.3f m / 动捕 %.3f m → 比值 %.2f;  逐秒速度比 均值 %.2f ± %.2f (n=%d, 范围 %.2f–%.2f); '
     '全部时间格的比值 %.2f" % (\n'
     '        a.move_speed, 100 * res["moving"]["fraction"], path_o_mv, path_m_mv, res["path_ratio"], res["v_ratio"]["mean"], res["v_ratio"]["std"], res["v_ratio"]["n"],\n'
     '        res["v_ratio"]["min"], res["v_ratio"]["max"], res["path_ratio_all_points"]))\n'),
    ('    ap.add_argument("--still-rate", type=float, default=5.0,',
     '    ap.add_argument("--move-speed", type=float, default=0.03, help="动捕平滑后速度不低于这个值 (m/s) 的时间格才算“动着”, 路程比只在动着的时间格上算")\n'
     '    ap.add_argument("--still-rate", type=float, default=5.0,'),
]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    s = TARGET.read_text(encoding="utf-8")
    b = TARGET.with_name(TARGET.name + ".bak-1222-moving")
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
