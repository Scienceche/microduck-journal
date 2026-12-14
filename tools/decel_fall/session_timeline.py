#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""会话时间线 (2026-12-14 23:18; 只读, CPU): python session_timeline.py <会话名>
把抽头分片按时间排成一条线, 打印: 策略切换点 (时刻 / 前后策略 / 那一拍的倾角 / 摇杆幅度 / 电压)、
每个"推杆段" (|cmd| > 0.10 连续段: 起止时刻、时长、摇杆幅度中位、段内最大倾角、段后 1.5 s 最大倾角)、
每秒一行概览 (策略 / |cmd| / 倾角 / 最低电压)。用来回答"刚才鸭子在干什么、什么时候摔的"。"""
import gzip
import json
import sys
from pathlib import Path

import numpy as np

DF = Path(r"E:\duck_work\decel_fall")
DRIVE = 0.10


def load(tag):
    fs = []
    for p in sorted((DF / "sessions" / tag / "tap").glob("ev_*.json.gz")):
        fs += json.loads(gzip.open(p, "rb").read().decode("utf-8"))["frames"]
    fs.sort(key=lambda f: f["wall"])
    off, seen, out = None, set(), []
    for f in fs:
        tn = f.get("tn")
        if tn is not None:
            if off is None:
                off = f["wall"] - tn * 1e-9
            f["wall"] = off + tn * 1e-9
            if tn in seen:
                continue
            seen.add(tn)
        out.append(f)
    return out


def hms(t):
    return sys_time(t)


def sys_time(t):
    import time
    return time.strftime("%H:%M:%S", time.localtime(t)) + (".%02d" % int((t % 1) * 100))


def cmd(f):
    c = (f.get("d") or {}).get("cmd")
    return float(np.sqrt(sum(x * x for x in c))) if isinstance(c, (list, tuple)) and len(c) >= 2 else None    # 全部分量 (含偏航 = 原地转向), 2026-12-15


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    tag = sys.argv[1]
    fs = load(tag)
    print("会话 %s: %d 帧, %s → %s (%.0f s)" % (tag, len(fs), hms(fs[0]["wall"]), hms(fs[-1]["wall"]), fs[-1]["wall"] - fs[0]["wall"]))
    print("\n== 策略切换点 ==")
    for i in range(1, len(fs)):
        a, b = str(fs[i - 1].get("policy")), str(fs[i].get("policy"))
        if a != b:
            print("  %s  %-18s → %-12s 倾角 %5.1f°  |cmd| %.2f  V_min %s" % (
                hms(fs[i]["wall"]), a[:18], b[:12], fs[i]["tilt"] or 0, cmd(fs[i]) or 0, fs[i].get("V_min")))
    print("\n== 推杆段 (|cmd| > %.2f 连续) ==" % DRIVE)
    i, n = 0, 0
    while i < len(fs):
        c = cmd(fs[i])
        if c is None or c <= DRIVE:
            i += 1
            continue
        j = i
        while j + 1 < len(fs) and (cmd(fs[j + 1]) or 0) > DRIVE:
            j += 1
        dur = fs[j]["wall"] - fs[i]["wall"]
        pols = sorted({str(f.get("policy")) for f in fs[i:j + 1]})
        mags = [cmd(f) for f in fs[i:j + 1]]
        tmax = max((f["tilt"] or 0) for f in fs[i:j + 1])
        # 段后 1.5 s: 策略序列与最大倾角
        k = j + 1
        post = []
        while k < len(fs) and fs[k]["wall"] - fs[j]["wall"] <= 1.5 and (cmd(fs[k]) or 0) <= DRIVE:
            post.append(fs[k])
            k += 1
        seq = []
        for f in post:
            s = str(f.get("policy"))
            if not seq or seq[-1][0] != s:
                seq.append([s, 1])
            else:
                seq[-1][1] += 1
        pmax = max((f["tilt"] or 0) for f in post) if post else None
        n += 1
        if dur >= 0.2:
            print("  #%2d %s  时长 %4.1f s  摇杆中位 %.2f 最大 %.2f  段内策略 %s  段内最大倾角 %5.1f°  | 段后 %.1f s: %s  最大倾角 %s" % (
                n, hms(fs[i]["wall"]), dur, float(np.median(mags)), max(mags), ",".join(pols), tmax,
                (post[-1]["wall"] - fs[j]["wall"]) if post else 0, " ".join("%s×%d" % (s, c2) for s, c2 in seq) or "—",
                ("%.1f°" % pmax) if pmax is not None else "—"))
        i = j + 1
    print("\n== 每秒概览 (策略 |cmd|最大 倾角最大/末了 V_min) ==")
    t0 = fs[0]["wall"]
    sec = {}
    for f in fs:
        sec.setdefault(int(f["wall"] - t0), []).append(f)
    for s in sorted(sec):
        g = sec[s]
        cs = [cmd(f) or 0 for f in g]
        print("  %s  %-6s |cmd| %.2f  倾角 %5.1f/%5.1f  V %s" % (
            hms(g[0]["wall"]), ",".join(sorted({str(f.get("policy")) for f in g})), max(cs),
            max((f["tilt"] or 0) for f in g), g[-1]["tilt"] or 0, g[-1].get("V_min")))


if __name__ == "__main__":
    main()
