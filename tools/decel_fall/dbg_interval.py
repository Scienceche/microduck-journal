#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""只读调试 (2026-12-15 01:55): 用 handover_real.py 自己的读帧函数把一段时间内的帧逐帧打出来, 看"推杆 / 回中 / 交接"是怎么被认的。

起因: s3 (12-15 凌晨) 里 events_summary.py 按"触发前 1.5 s 内有 walk → stand"找到 6 次松手交接后摔, handover_real.py 只数到 3 次 ——
01:00:13 和 01:14:11 两次在 handover_real 的交接表里根本没有对应的那一行。怀疑: 那两次推的是原地转向 (只有偏航指令),
handover_real.cmd_mag 只取 cmd[0]、cmd[1] (平移), 不算"在行驶"。这里把原始 cmd 向量打出来对质。
用法: python dbg_interval.py <目录> <HH:MM:SS> <HH:MM:SS> [每隔几帧打一行]"""
import sys
import time
from pathlib import Path

sys.path.insert(0, r"E:\duck_work\decel_fall")
import numpy as np  # noqa: E402
import handover_real as H  # noqa: E402  (只取它的 load / cmd_mag / hoc; main 不会跑)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    d, t0, t1 = sys.argv[1], sys.argv[2], sys.argv[3]
    step = int(sys.argv[4]) if len(sys.argv) > 4 else 1
    fs = H.load([d])
    sel = [(i, f) for i, f in enumerate(fs) if t0 <= time.strftime("%H:%M:%S", time.localtime(f["wall"])) <= t1]
    print("帧 %d; 这段 %d 帧" % (len(fs), len(sel)))
    print("  序号  时刻      策略        cmd[x, y, yaw?]           cmd_mag  倾角   腿速   电压")
    for n, (i, f) in enumerate(sel):
        if n % step:
            continue
        c = (f.get("d") or {}).get("cmd")
        print("  %5d  %s  %-10s  %-26s  %6s  %5.1f  %5.2f  %5s" % (
            i, time.strftime("%H:%M:%S", time.localtime(f["wall"])) + (".%03d" % int((f["wall"] % 1) * 1000)), str(f.get("policy")),
            ("[%s]" % ", ".join("%+.2f" % x for x in c)) if isinstance(c, (list, tuple)) else str(c),
            ("%.3f" % H.cmd_mag(f)) if H.cmd_mag(f) is not None else "—",
            f.get("tilt") if f.get("tilt") is not None else float("nan"), H.v_rms(f), f.get("V_min")))


if __name__ == "__main__":
    main()
