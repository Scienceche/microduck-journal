#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""诊断 (2026-12-21; 只读): 关节目标 tg15 对比实际位置 q15 —— “行走”时腿不动, 是策略没发目标, 还是舵机跟不上。
用法: python decel_fall\odom_trace3.py <事件文件> --t0 "MM-DD HH:MM:SS" --dur 1.3 [--every 5]"""
import argparse
import gzip
import json
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bb_fk_replay as fkr  # noqa: E402


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("file")
    ap.add_argument("--t0", required=True)
    ap.add_argument("--dur", type=float, default=1.3)
    ap.add_argument("--every", type=int, default=5)
    a = ap.parse_args()
    j = json.loads(gzip.open(a.file, "rb").read().decode("utf-8"))
    fr = [f for f in j["frames"] if f.get("q15") is not None and f.get("tg15") is not None]
    wall = np.array([f["wall"] for f in fr], dtype=np.float64)
    t0 = fkr.parse_t(a.t0, time.localtime(wall[0]).tm_year)
    k = np.where((wall >= t0) & (wall <= t0 + a.dur))[0][:: a.every]
    print("  时间     策略   电压 | 左腿目标 髋俯仰  膝   踝 | 左腿实际 髋俯仰  膝   踝 | 右腿目标 髋俯仰  膝   踝 | 右腿实际 髋俯仰  膝   踝 | loop")
    for i in k:
        f = fr[i]
        tg = np.degrees(f["tg15"])
        q = np.degrees(f["q15"])
        print("  %s %-6s %.2f | %+7.1f %+6.1f %+6.1f | %+7.1f %+6.1f %+6.1f | %+7.1f %+6.1f %+6.1f | %+7.1f %+6.1f %+6.1f | %s" % (
            time.strftime("%H:%M:%S", time.localtime(wall[i])) + (".%02d" % int(round(wall[i] * 100) % 100)), f.get("policy"), f.get("V_min") or float("nan"),
            tg[2], tg[3], tg[4], q[2], q[3], q[4], tg[12], tg[13], tg[14], q[12], q[13], q[14], f["d"].get("loop")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
