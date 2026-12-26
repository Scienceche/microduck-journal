#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""探针 (2026-12-25, 只读): 摇杆没反应排查 —— 把一批黑匣子事件文件按时间排开, 打印
   ① 每个事件的 meta; ② 文件里附带的 robotd journal 行 (断电丢的那段日志在这里还能找回一部分); ③ 逐 0.5 s 一行:
   墙钟时间 / 策略 / mode / phase / 倾角 / 最低电压 / fallen / 摇杆指令 (d 里的 cmd 类字段)。
用法: python decel_fall\bb_pad_probe.py <事件目录> [--bucket 0.5] [--keys k1,k2,...] [--journal-only]
      不给 --keys 时第一次会打印一帧 d 的全部键, 按需再指定"""
import glob
import gzip
import json
import sys
import time
from pathlib import Path

import numpy as np


def local(w):
    return time.strftime("%H:%M:%S", time.localtime(w)) + (".%02d" % int(round((w % 1) * 100) % 100))


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    a = sys.argv[1:]
    d = Path(a[0])
    bucket, keys, jonly = 0.5, None, "--journal-only" in a
    if "--bucket" in a:
        bucket = float(a[a.index("--bucket") + 1])
    if "--keys" in a:
        keys = a[a.index("--keys") + 1].split(",")
    files = sorted(glob.glob(str(d / "ev_*.json.gz")))
    ev = []
    for f in files:
        try:
            j = json.load(gzip.open(f, "rt", encoding="utf-8"))
        except (EOFError, OSError, json.JSONDecodeError) as e:        # 断电时没写完 / 还在写的文件
            print("   读不了 %s: %s %s" % (Path(f).name, type(e).__name__, str(e)[:60]))
            continue
        ev.append((Path(f).name, j))
    print("== ① 事件 meta")
    for name, j in ev:
        m = j.get("meta", {})
        fr = j.get("frames", [])
        print("%-38s %-9s 触发 %s 帧 %5d  覆盖 %s–%s  tilt_trig=%s V_min_trig=%s" % (
            name, m.get("type"), local(m.get("t_trigger_wall", 0)), len(fr), local(fr[0]["wall"]) if fr else "-", local(fr[-1]["wall"]) if fr else "-",
            m.get("tilt_trigger"), m.get("V_min_trigger")))
    if ev and ev[0][1].get("frames") and keys is None and not jonly:
        fr0 = ev[-1][1]["frames"][len(ev[-1][1]["frames"]) // 2]
        print("== d 的键 (取最后一个事件的中间一帧):")
        for k, v in fr0.get("d", {}).items():
            s = repr(v)
            print("   %-22s %s" % (k, s[:100]))
        return 0
    print("== ② 事件文件里附带的 journal (按时间去重)")
    seen = set()
    for name, j in ev:
        for l in j.get("journal", []):
            if l not in seen:
                seen.add(l)
    for l in sorted(seen):
        print("   " + l[:330])
    if jonly or keys is None:
        return 0
    print("== ③ 逐 %.1f s 时间线 (字段: %s)" % (bucket, " ".join(keys)))
    shown = set()
    for name, j in ev:
        fr = j.get("frames", [])
        for w0 in np.arange(np.floor(fr[0]["wall"] / bucket) * bucket, fr[-1]["wall"], bucket):
            k = int(np.argmin([abs(f["wall"] - w0) for f in fr]))
            if abs(fr[k]["wall"] - w0) > bucket:
                continue
            f = fr[k]
            kk = round(w0, 1)
            if kk in shown:
                continue
            shown.add(kk)
            vals = []
            for key in keys:
                v = f.get(key, f.get("d", {}).get(key, "<无此键>"))
                if isinstance(v, float):
                    vals.append("%+.3f" % v)
                elif isinstance(v, (list, tuple)):
                    vals.append("/".join("%+.2f" % x if isinstance(x, float) else str(x) for x in v[:3]))
                else:
                    vals.append(str(v))
            print("   %s  pol=%-10s mode=%-10s phase=%-10s tilt=%5.1f V=%s fall=%-5s | %s" % (
                local(f["wall"]), f.get("policy"), f.get("mode"), f.get("phase"), f.get("tilt") or 0, f.get("V_min"), f.get("fallen"), "  ".join(vals)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
