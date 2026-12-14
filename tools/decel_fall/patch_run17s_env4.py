#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""run17s 环境补丁第四版 (2026-12-14 09:22): 参数化交接态的俯仰角速度上限默认值 15 → 30 °/s。可重复执行。

为什么: cfg 里 "pitch_rate_max_deg" 一直取的是旧环境变量 MICRODUCK_HANDOVER_RATE (默认 15), 第二版给函数签名新加的默认值 30
被这个参数盖住了 —— run17s 第一次启动的日志里是 pitch_rate=[-25,15]。真机实测交接那一拍的前倾变化率 p95 是 +30 °/s、
摔的 8 次中位 +17 (handover_rate_stats.py), 上限 15 把"正在往前栽"的那一档参数化样本挡在外面。改成 30。
(patch_run17s_env2.py 的文本已同步改过; 这个脚本只修已经打过第二版的文件。)
"""
import py_compile
import shutil
import sys
from datetime import datetime
from pathlib import Path

P = Path(r"E:\duck_work\microduck_rl\src\mjlab_microduck\tasks\microduck_standup_env_cfg.py")
OLD = '        _hr = float(_ev.get("MICRODUCK_HANDOVER_RATE", "15"))\n'
NEW = '        _hr = float(_ev.get("MICRODUCK_HANDOVER_RATE", "30"))     # 2026-12-14: 15 → 30 (真机交接帧前倾变化率 p95 = +30 °/s)\n'


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    s = P.read_text(encoding="utf-8")
    if NEW in s:
        print("已打过, 不重复")
        return
    assert s.count(OLD) == 1, s.count(OLD)
    bak = P.with_name(P.name + ".bak-run17s4-" + datetime.now().strftime("%Y%m%d-%H%M%S"))
    shutil.copy2(P, bak)
    P.write_text(s.replace(OLD, NEW), encoding="utf-8")
    py_compile.compile(str(P), doraise=True)
    t = P.read_text(encoding="utf-8")
    assert t.count(NEW) == 1 and OLD not in t
    print("已打补丁: %s (备份 %s)" % (P, bak.name))


if __name__ == "__main__":
    main()
