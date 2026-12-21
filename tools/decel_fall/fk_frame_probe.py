#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""探针 (2026-12-21; 只读): 看一个行走事件文件里 d 块的字段格式 (cmd / eff / gyro / loop), 以及 meta / journal 里有什么。
用法: python decel_fall\fk_frame_probe.py <事件文件>"""
import gzip
import json
import sys
from pathlib import Path

import numpy as np


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    j = json.loads(gzip.open(sys.argv[1], "rb").read().decode("utf-8"))
    fr = j["frames"]
    print("meta:", json.dumps(j.get("meta"), ensure_ascii=False)[:600])
    print("journal 类型:", type(j.get("journal")).__name__, str(j.get("journal"))[:300])
    f = fr[len(fr) // 2]
    print("帧键:", sorted(f.keys()))
    print("d 键:", sorted(f["d"].keys()))
    print("d.loop:", f["d"].get("loop"), " d.cur:", f["d"].get("cur"), " d.eff:", f["d"].get("eff"), " d.cmd:", f["d"].get("cmd"))
    cmd = np.array([x["d"]["cmd"] for x in fr if x.get("d") and x["d"].get("cmd")], dtype=np.float64)
    eff = np.array([x["d"]["eff"] for x in fr if x.get("d") and x["d"].get("eff")], dtype=np.float64)
    print("cmd (n=%d) 各维 min %s max %s | eff 各维 min %s max %s" % (len(cmd), np.round(cmd.min(0), 3), np.round(cmd.max(0), 3), np.round(eff.min(0), 3), np.round(eff.max(0), 3)))
    for x in fr[len(fr) // 2: len(fr) // 2 + 12]:
        print("  wall %.3f 策略 %-7s cmd %s eff %s gyro %s" % (x["wall"], x.get("policy"), x["d"]["cmd"], x["d"]["eff"], x["d"]["gyro"]))


if __name__ == "__main__":
    sys.exit(main())
