#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""小修 (2026-12-14 17:53): 把 17:35 之后新写的几个脚本里"写快了"的时间戳改成文件真实的修改时间。可重复执行。

老毛病 (本会话第三次): 写脚本头的时候估时间, 估快了 1–16 分钟。判据: 文件里写的 2026-12-14 HH:MM 比文件自己的 mtime 还晚 → 改成 mtime 的时分。
  loop_probe.py 里 3 处 17:58 → 17:52; patch_loop_probe_gc.py 里同样的 4 处 → 跟 loop_probe.py 保持一致 (它的"已打过"判断要比对这段文字);
  make_stand_package.py 18:05 → 17:50; boost_quality.py 17:58 → 17:49; show_boost_table.py 17:50 → 17:47;
  handover_tilt_trace.py 17:47 → 17:42; show_battery_full.py 17:42 → 17:39。
"""
import re
import sys
from datetime import datetime
from pathlib import Path

DF = Path(r"E:\duck_work\decel_fall")
FILES = ["loop_probe.py", "patch_loop_probe_gc.py", "make_stand_package.py", "boost_quality.py", "show_boost_table.py",
         "handover_tilt_trace.py", "show_battery_full.py"]
PAT = re.compile(r"2026-12-14 (\d\d):(\d\d)")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    for name in FILES:
        p = DF / name
        mt = datetime.fromtimestamp(p.stat().st_mtime)
        ref = datetime.fromtimestamp((DF / "loop_probe.py").stat().st_mtime) if name == "patch_loop_probe_gc.py" else mt
        s = p.read_text(encoding="utf-8")
        n = 0

        def sub(m):
            nonlocal n
            hm = datetime(2026, 12, 14, int(m.group(1)), int(m.group(2)))
            if hm > ref:
                n += 1
                return ref.strftime("2026-12-14 %H:%M")
            return m.group(0)

        t = PAT.sub(sub, s)
        if n:
            p.write_text(t, encoding="utf-8")
        left = [m.group(0) for m in PAT.finditer(p.read_text(encoding="utf-8"))
                if datetime(2026, 12, 14, int(m.group(1)), int(m.group(2))) > ref]
        print("%-26s mtime %s  改 %d 处  仍晚于 mtime 的: %s" % (name, ref.strftime("%H:%M"), n, left))
        assert not left


if __name__ == "__main__":
    main()
