#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""小修 (2026-12-14 18:33): 18:00 之后新写的脚本里"写快了"的时间戳改成文件真实的修改时间 (老毛病的第四次; 判据同 patch_fix_timestamps3.py)。
只动脚本头 / 注释里的 2026-12-14 HH:MM 文字, 不动逻辑。可重复执行。"""
import re
import sys
from datetime import datetime
from pathlib import Path

DF = Path(r"E:\duck_work\decel_fall")
DW = Path(r"E:\duck_work")
FILES = [DF / n for n in ("patch_sec820_fix.py", "patch_gen_q5rows.py", "show_lurch_table.py", "real_tilt_after.py", "queue5_eval.py", "verify_handover_lurch.py",
                          "patch_run17u_orig_backup.py", "handover_lurch_pose.py", "boost_quality.py", "show_boost_table.py", "show_lurch_table.py")] + \
        [DW / n for n in ("launch_run17u.py", "launch_run17v.py")]
PAT = re.compile(r"2026-12-14 (\d\d):(\d\d)")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    for p in FILES:
        mt = datetime.fromtimestamp(p.stat().st_mtime)
        s = p.read_text(encoding="utf-8")
        n = 0

        def sub(m):
            nonlocal n
            if datetime(2026, 12, 14, int(m.group(1)), int(m.group(2))) > mt:
                n += 1
                return mt.strftime("2026-12-14 %H:%M")
            return m.group(0)

        t = PAT.sub(sub, s)
        if n:
            p.write_text(t, encoding="utf-8")
        print("%-30s mtime %s  改 %d 处" % (p.name, mt.strftime("%H:%M"), n))


if __name__ == "__main__":
    main()
