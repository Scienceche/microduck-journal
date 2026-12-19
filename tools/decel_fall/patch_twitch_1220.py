#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""stand_head_twitch.py 健壮性补丁 (2026-12-20 写): lag_best 里某个滞后下如果一侧是常数切片, np.corrcoef 会报 RuntimeWarning
(invalid value encountered in divide), 在 -W error 下直接抛异常 —— 12-20 跑当晚黑匣子 (35 个事件) 时踩到, 整张表没出来。
改成先判 σ 再算相关。幂等 (已打过就跳过); 先备份 .bak-1220; 保留原文件的换行风格。
用法: python decel_fall\patch_twitch_1220.py"""
import sys
from pathlib import Path

F = Path(r"E:\duck_work\decel_fall\stand_head_twitch.py")
OLD = """        if len(x) < 20:
            continue
        c = float(np.corrcoef(x, y)[0, 1])
"""
NEW = """        if len(x) < 20 or np.std(x) == 0 or np.std(y) == 0:
            continue              # 常数切片: corrcoef 会出 nan 并报 RuntimeWarning (-W error 下抛异常, 12-20 踩到)
        c = float(np.corrcoef(x, y)[0, 1])
"""


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    raw = F.read_bytes()
    crlf = b"\r\n" in raw
    s = raw.decode("utf-8").replace("\r\n", "\n")
    if NEW in s:
        print("已打过, 跳过")
        return 0
    assert s.count(OLD) == 1, "锚点数 = %d (应为 1)" % s.count(OLD)
    bak = F.with_name(F.name + ".bak-1220")
    if not bak.exists():
        bak.write_bytes(raw)
    s = s.replace(OLD, NEW)
    assert s.count(NEW) == 1
    F.write_bytes((s.replace("\n", "\r\n") if crlf else s).encode("utf-8"))
    t = F.read_bytes().decode("utf-8").replace("\r\n", "\n")
    assert t.count(NEW) == 1 and t.count(OLD) == 0
    print("已修补 %s (备份 %s; 换行 %s)" % (F.name, bak.name, "CRLF" if crlf else "LF"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
