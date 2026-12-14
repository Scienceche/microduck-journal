#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""只读 (2026-12-15 01:50): 把一个黑匣子摔事件触发前几秒压成 0.25 s 一桶的时间线, 用来给"这一下到底是怎么摔的"定性。

为什么要它: events_summary.py --trace 逐帧打印, 相邻事件文件的帧重叠, 一次几十 KB 看不过来 (01:50 实际发生)。
做法: 按触发时刻 t_trigger_wall 找到那个事件文件, 取触发前 --sec 秒到触发后的帧, 每 --bucket 秒一桶:
  桶内出现过的策略 (去重)、末帧倾角、桶内最大摇杆指令 (全部分量合范数)、桶内最大腿速 rms、最低舵机电压。
用法: python ev_timeline.py <目录> <HH:MM:SS 触发时刻> [--sec 6] [--bucket 0.25] [--after 1.0]"""
import glob
import gzip
import json
import math
import sys
import time
from pathlib import Path

sys.path.insert(0, r"E:\duck_work\decel_fall")


def vrms(f):
    v = (f.get("d") or {}).get("v") if isinstance(f.get("d"), dict) else None
    if not v:
        return float("nan")
    leg = [v[i] for i in (0, 1, 2, 3, 4, 9, 10, 11, 12, 13) if i < len(v) and v[i] is not None]
    return math.sqrt(sum(x * x for x in leg) / len(leg)) if leg else float("nan")


def cmd(f):
    c = (f.get("d") or {}).get("cmd") if isinstance(f.get("d"), dict) else None
    return math.sqrt(sum(x * x for x in c)) if c else float("nan")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    d, want = sys.argv[1], sys.argv[2]
    sec = float(sys.argv[sys.argv.index("--sec") + 1]) if "--sec" in sys.argv else 6.0
    bk = float(sys.argv[sys.argv.index("--bucket") + 1]) if "--bucket" in sys.argv else 0.25
    af = float(sys.argv[sys.argv.index("--after") + 1]) if "--after" in sys.argv else 1.0
    hit = None
    for fn in sorted(glob.glob(str(Path(d) / "ev_*.json.gz"))):
        try:
            j = json.loads(gzip.open(fn, "rb").read().decode("utf-8"))
        except Exception:
            continue
        tw = (j.get("meta") or {}).get("t_trigger_wall")
        if tw and time.strftime("%H:%M:%S", time.localtime(tw)) == want:
            hit = (fn, j, tw)
            break
    if hit is None:
        print("没有触发时刻为 %s 的事件" % want)
        return 2
    fn, j, tw = hit
    fr = sorted((f for f in j.get("frames") or [] if f.get("wall") is not None), key=lambda f: f["wall"])
    print("%s  类型(文件名) %s  触发倾角 %.1f°  最低电压 %s" % (
        Path(fn).name, Path(fn).name.split("_")[-1].replace(".json.gz", ""),
        (j.get("meta") or {}).get("tilt_trigger") or float("nan"), (j.get("meta") or {}).get("V_min_trigger")))
    print("  桶起点     策略(桶内出现过的)     末帧倾角  摇杆max  腿速max  最低电压")
    t0 = tw - sec
    n = int(round((sec + af) / bk))
    for b in range(n):
        a, e = t0 + b * bk, t0 + (b + 1) * bk
        g = [f for f in fr if a <= f["wall"] < e]
        if not g:
            continue
        pol = []
        for f in g:
            p = str(f.get("policy"))
            if p not in pol:
                pol.append(p)
        vs = [vrms(f) for f in g]
        vm = [f.get("V_min") for f in g if f.get("V_min") is not None]
        mark = " ← 触发" if a <= tw < e else ""
        print("  %s  %-22s %6.1f  %7.2f  %7.2f  %7s%s" % (
            time.strftime("%H:%M:%S", time.localtime(a)) + (".%02d" % int((a % 1) * 100)),
            "/".join(pol), g[-1].get("tilt") if g[-1].get("tilt") is not None else float("nan"),
            max(cmd(f) for f in g), max(vs), ("%.2f" % min(vm)) if vm else "—", mark))
    return 0


if __name__ == "__main__":
    sys.exit(main())
