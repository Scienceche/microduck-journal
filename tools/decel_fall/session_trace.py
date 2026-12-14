#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""会话逐帧轨迹 (2026-12-14 23:25; 只读, CPU): python session_trace.py <会话名> <HH:MM:SS[.m]> <HH:MM:SS[.m]> [每几帧打一行=2]
每一行一帧 (默认隔一帧): 时刻 策略 |cmd| 前倾° 侧倾° 倾角° 陀螺 xyz(rad/s) 腿关节速度rms(rad/s, 真机速度寄存器) 腿目标帧间变化(rad) 最低电压。
腿 = 线序 [L髋俯仰, L膝, L踝, R髋俯仰, R膝, R踝] 里的 5 个 (同 hoc.LEGT); 用来逐拍看"松杆 → 交接 → 栽 / 稳"的过程。"""
import gzip
import json
import sys
import time
from pathlib import Path

import numpy as np

DF = Path(r"E:\duck_work\decel_fall")
LEG = [0, 1, 2, 5, 6, 7]          # 线序腿部 (左髋俯仰 左膝 左踝 右髋俯仰 右膝 右踝)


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


def tparse(s, base):
    h, m, sec = s.split(":")
    t = time.localtime(base)
    return time.mktime((t.tm_year, t.tm_mon, t.tm_mday, int(h), int(m), 0, 0, 0, -1)) + float(sec)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    tag, a, b = sys.argv[1], sys.argv[2], sys.argv[3]
    step = int(sys.argv[4]) if len(sys.argv) > 4 else 2
    fs = load(tag)
    t0, t1 = tparse(a, fs[0]["wall"]), tparse(b, fs[0]["wall"])
    print("会话 %s  %s → %s  (每 %d 帧一行)" % (tag, a, b, step))
    print("时刻       策略          |cmd|  前倾  侧倾  倾角 | 陀螺 x y z (rad/s)      | 腿速度rms | 腿目标帧间变化 | V_min")
    prev = None
    for i, f in enumerate(fs):
        if f["wall"] < t0 or f["wall"] > t1:
            prev = f
            continue
        if i % step:
            continue
        c = (f.get("d") or {}).get("cmd") or [0, 0, 0]
        cm = float(np.sqrt(sum(x * x for x in c)))      # 全部分量 (含偏航 = 原地转向), 2026-12-15
        g = (f.get("d") or {}).get("gyro") or [0, 0, 0]
        v = (f.get("d") or {}).get("v")
        vrms = float(np.sqrt(np.mean(np.square([v[k] for k in LEG])))) if v and len(v) >= 14 else float("nan")
        tg = np.array(f.get("tg") or [], dtype=float)
        dtg = float(np.abs(tg[LEG] - np.array(prev["tg"], dtype=float)[LEG]).max()) if prev is not None and len(tg) >= 14 and len(prev.get("tg") or []) >= 14 else float("nan")
        fwd = float(np.degrees(np.arcsin(np.clip(f["gx"], -1, 1))))
        lat = float(np.degrees(np.arcsin(np.clip(f["gy"], -1, 1))))
        print("%s %-12s %.2f  %6.1f %6.1f %5.1f | %7.2f %7.2f %7.2f | %7.2f  | %6.3f | %s" % (
            time.strftime("%H:%M:%S", time.localtime(f["wall"])) + ".%03d" % int((f["wall"] % 1) * 1000),
            str(f.get("policy"))[:12], cm, fwd, lat, f["tilt"] or 0, g[0], g[1], g[2], vrms, dtg, f.get("V_min")))
        prev = f


if __name__ == "__main__":
    main()
