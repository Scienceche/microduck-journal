#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""补丁 (2026-12-21, 幂等): odom_feet.py 统计段在“两只脚都能用”的帧数为 0 时崩 (空数组取分位) —— 加空判断。
备份: odom_feet.py.bak-1221-empty"""
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
OLD = """    print("  两只脚都能用 (各连续 3 帧触地) 的帧 %4.1f%%: 左脚 %+.2f  右脚 %+.2f  (中位)   |左−右| 中位 %.2f  p90 %.2f  >2 mm 占 %.0f%%  >8 mm 占 %.0f%%" % (
        100 * both.mean(), m * med(fw[k[both], 0]), m * med(fw[k[both], 1]), m * med(dif[both]), m * np.percentile(dif[both], 90), 100 * (dif[both] > 0.002).mean(), 100 * (dif[both] > 0.008).mean()))
"""
NEW = """    print("  两只脚都能用 (各连续 3 帧触地) 的帧 %4.1f%% (%d)%s" % (100 * both.mean(), int(both.sum()), "" if not both.any() else
          ": 左脚 %+.2f  右脚 %+.2f  (中位)   |左−右| 中位 %.2f  p90 %.2f  >2 mm 占 %.0f%%  >8 mm 占 %.0f%%" % (
              m * med(fw[k[both], 0]), m * med(fw[k[both], 1]), m * med(dif[both]), m * np.percentile(dif[both], 90),
              100 * (dif[both] > 0.002).mean(), 100 * (dif[both] > 0.008).mean())))
"""


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    p = HERE / "odom_feet.py"
    s = p.read_text(encoding="utf-8")
    if NEW in s:
        print("odom_feet.py: 已经打过, 跳过")
        return 0
    bak = HERE / "odom_feet.py.bak-1221-empty"
    if not bak.exists():
        shutil.copy2(p, bak)
        assert bak.exists(), "备份没写成"
    assert s.count(OLD) == 1, "待替换文本出现 %d 次 (应为 1)" % s.count(OLD)
    s = s.replace(OLD, NEW)
    p.write_text(s, encoding="utf-8")
    print("odom_feet.py: 已替换 1 处, 备份 %s" % bak.name)
    return 0


if __name__ == "__main__":
    sys.exit(main())
