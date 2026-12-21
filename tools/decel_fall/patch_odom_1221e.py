#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""补丁 (2026-12-21, 幂等): bb_odom.py 阈值按分布校准 (AGENTS §4: 判据先校准)。
  • 单帧步长上限 30 → 15 mm: 12-20 全程合并步长 p99 = 6.0 mm, p99.9 = 14.5 mm; 指令最快 0.3 m/s = 6 mm/帧。
    15 mm = 0.75 m/s, 是指令速度的 2.5 倍, 落在 p99.9 上 —— 超过它的单帧增量要么是支撑脚打滑 (单脚支撑时查不出来), 要么是被搬动。
    (30 mm 时 00:32:06 / 00:34:40–43 策略 stand 下 24–29 mm 的单帧步子还被当真记进轨迹。)
  • 汇总里“两脚位移差”多报 p99 / p99.9, 打滑阈值 SLIP_EPS 照着它定。
备份: bb_odom.py.bak-1221-thresh"""
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PAIRS = [
    ("MAX_STEP = 0.030       # m/帧: 躯干相对踩住的脚一帧挪过它 (= 1.5 m/s) 不当真: 被搬动 / 起跳 / 缺帧, 改用插值\n",
     "MAX_STEP = 0.015       # m/帧: 躯干相对踩住的脚一帧挪过它 (= 0.75 m/s; 指令最快 0.3 m/s) 不当真: 打滑 / 被搬动 / 缺帧, 改用插值\n"
     "                       #       校准 (12-20 全程): 合并步长 p99 6.0 mm, p99.9 14.5 mm → 取 p99.9\n"),
    ("单帧超 %.0f mm 的帧不取值", "单帧超 %.0f mm 的帧不取值"),
    ("两脚结果矛盾 >8 mm/帧 的打滑帧、单帧 >30 mm 的超限帧 (被搬动 / 起跳):\n",
     "两脚结果矛盾超过 SLIP_EPS 的打滑帧、单帧 >15 mm 的超限帧 (打滑 / 被搬动):\n"),
    ('    lines.append("双脚都可用时两脚各自算出的位移差 (打滑指标): 中位 %.2f mm, p95 %.2f mm, 最大 %.2f mm (n=%d)" % (\n'
     '        1000 * np.median(fin) if len(fin) else 0, 1000 * np.percentile(fin, 95) if len(fin) else 0, 1000 * fin.max() if len(fin) else 0, len(fin)))\n',
     '    lines.append("双脚都可用时两脚各自算出的位移差 (打滑指标, 阈值 %.0f mm/帧): 中位 %.2f mm, p95 %.2f, p99 %.2f, p99.9 %.2f, 最大 %.2f mm (n=%d); 超过阈值的 %d 帧" % (\n'
     '        1000 * SLIP_EPS, 1000 * np.median(fin) if len(fin) else 0, *(1000 * np.percentile(fin, [95, 99, 99.9]) if len(fin) else (0, 0, 0)),\n'
     '        1000 * fin.max() if len(fin) else 0, len(fin), int((fin > SLIP_EPS).sum())))\n'),
]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    p = HERE / "bb_odom.py"
    s = p.read_text(encoding="utf-8")
    if all(new in s for _, new in PAIRS):
        print("bb_odom.py: 已经打过, 跳过")
        return 0
    assert "def integrate(c, zrel, h, body_low, t_reg):" in s, "先打 patch_odom_1221c.py"
    bak = HERE / "bb_odom.py.bak-1221-thresh"
    if not bak.exists():
        shutil.copy2(p, bak)
        assert bak.exists(), "备份没写成"
    for old, new in PAIRS:
        n = s.count(old)
        assert n == 1, "待替换文本出现 %d 次 (应为 1): %r" % (n, old[:70])
        s = s.replace(old, new)
    p.write_text(s, encoding="utf-8")
    print("bb_odom.py: 已替换 %d 处, 备份 %s" % (len(PAIRS), bak.name))
    return 0


if __name__ == "__main__":
    sys.exit(main())
