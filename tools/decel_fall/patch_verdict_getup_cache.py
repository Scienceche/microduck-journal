#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""stand_slot_verdict.py 补丁 (2026-12-14 11:21): getup 的某一档结果文件已存在就不重跑。可重复执行。

为什么: 起身电池一档约 13 分钟 (64 env × 6 批)。队列每评一个 run17s / run17t 存点都量起身, 队列重启 (改脚本后难免) 不该把量过的档重算一遍。
做法: cmd_getup 里, 归档文件 getup_<run>_<ckpt>_<条件>.json 已存在 → 打印一行并跳过。存点文件写出后不会再变, 所以不会用到过期结果; 要重跑先删那个文件。
"""
import py_compile
import shutil
import sys
from datetime import datetime
from pathlib import Path

P = Path(r"E:\duck_work\decel_fall\stand_slot_verdict.py")
OLD = '''    for cname, kp, lag in only:
        env = {k: v for k, v in BASEENV.items() if k not in ("MICRODUCK_KP_RANGE", "MICRODUCK_ACT_DELAY")}
'''
NEW = '''    for cname, kp, lag in only:
        # 2026-12-14 11:21: 这一档的结果文件已存在就不重跑 (一档约 13 分钟; 队列重启不该把它重算一遍)。要重跑先删那个文件。
        dst0 = VD / ("getup_%s_%s_%s.json" % (ck.parent.name[:19], ck.stem, cname))
        if dst0.is_file():
            print("getup %-10s 已有结果, 不重跑 → %s" % (cname, dst0.name), flush=True)
            continue
        env = {k: v for k, v in BASEENV.items() if k not in ("MICRODUCK_KP_RANGE", "MICRODUCK_ACT_DELAY")}
'''


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    s = P.read_text(encoding="utf-8")
    if "已有结果, 不重跑" in s:
        print("已打过, 不重复")
        return
    assert s.count(OLD) == 1, s.count(OLD)
    bak = P.with_name(P.name + ".bak-getupcache-" + datetime.now().strftime("%Y%m%d-%H%M%S"))
    shutil.copy2(P, bak)
    P.write_text(s.replace(OLD, NEW), encoding="utf-8")
    py_compile.compile(str(P), doraise=True)
    t = P.read_text(encoding="utf-8")
    assert t.count("已有结果, 不重跑") == 1 and t.count("dst0.is_file()") == 1
    print("已打补丁: %s (备份 %s)" % (P, bak.name))


if __name__ == "__main__":
    main()
