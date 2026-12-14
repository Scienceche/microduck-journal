#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""抽头数据自检 (2026-12-14 23:10; 只读, CPU): python tap_check.py <会话名>
看的是 decel_fall/sessions/<会话名>/tap/*.json.gz —— 帧的键齐不齐、d.v / d.cmd / d.gyro 有没有值、
帧间隔 (tn = robot.state 的 t_ns 相邻差; wall = 收到时刻) 的分布、策略名 / 摔标记 / 倾角 / 电压的取值范围。"""
import gzip
import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np

DF = Path(r"E:\duck_work\decel_fall")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    tag = sys.argv[1]
    files = sorted((DF / "sessions" / tag / "tap").glob("ev_*.json.gz"))
    assert files, "没有分片: %s" % (DF / "sessions" / tag / "tap")
    fs = []
    for p in files:
        j = json.loads(gzip.open(p, "rb").read().decode("utf-8"))
        m = j["meta"]
        fs += j["frames"]
        print("%s  n=%d hz=%s 去重键=%s 丢同拍=%s 中断=%s" % (p.name[3:40], m["n"], m["hz"], m["dedupe_key"], m["dup_dropped"], len(m["gaps"])))
    f0 = fs[0]
    print("\n帧键:", sorted(f0.keys()))
    for k in ("q", "tg", "q15", "tg15"):
        print("  %-5s 长度 %s" % (k, sorted({len(f.get(k) or []) for f in fs})))
    d = f0.get("d") or {}
    print("  d 的键:", sorted(d.keys()))
    for k in ("v", "cur", "gyro", "quat", "cmd", "eff"):
        lens = Counter(len(f["d"].get(k) or []) if isinstance(f.get("d"), dict) else -1 for f in fs)
        print("  d.%-4s 长度分布 %s" % (k, dict(lens)))
    lk = Counter()
    for f in fs:
        for k in ((f.get("d") or {}).get("loop") or {}):
            lk[k] += 1
    print("  d.loop 的键:", dict(lk))
    tn = np.array([f.get("tn") for f in fs], dtype=float)
    if np.all(np.isfinite(tn)) and len(tn) > 2:
        dtn = np.diff(tn)
        unit = 1e6 if np.nanmax(dtn) > 1e6 else 1.0
        print("\nt_ns 相邻差 (ms) 分位 p1/p50/p99: %.2f / %.2f / %.2f ; 最小 %.3f ; 非正 %d 个" % (
            *(np.percentile(dtn, [1, 50, 99]) / unit), dtn.min() / unit, int((dtn <= 0).sum())))
        c = Counter(np.round(dtn / unit, 1))
        print("  最常见的 8 种间隔 (ms: 次数):", c.most_common(8))
    w = np.array([f["wall"] for f in fs])
    dw = np.diff(w) * 1000
    print("wall 相邻差 (ms) 分位 p1/p50/p99: %.2f / %.2f / %.2f ; > 100 ms 的间隔 %d 个 (最大 %.0f ms)" % (
        *(np.percentile(dw, [1, 50, 99])), int((dw > 100).sum()), dw.max()))
    print("\n策略名:", dict(Counter(str(f.get("policy")) for f in fs)))
    print("fallen=True 的帧: %d ; phase 取值: %s ; mode 取值: %s" % (
        sum(bool(f.get("fallen")) for f in fs), dict(Counter(str(f.get("phase")) for f in fs)), dict(Counter(str(f.get("mode")) for f in fs))))
    tilt = np.array([f["tilt"] for f in fs if f.get("tilt") is not None])
    print("倾角 (°) p1/p50/p99: %.1f / %.1f / %.1f" % tuple(np.percentile(tilt, [1, 50, 99])))
    v = [f.get("V_min") for f in fs if f.get("V_min") is not None]
    print("最低舵机电压 (V): min %.2f / 中位 %.2f / max %.2f" % (min(v), float(np.median(v)), max(v)) if v else "  电压: 无")
    cmd = np.array([f["d"]["cmd"][:2] for f in fs if isinstance(f.get("d"), dict) and f["d"].get("cmd")], dtype=float)
    if len(cmd):
        mag = np.hypot(cmd[:, 0], cmd[:, 1])
        print("|cmd| (请求指令, 摇杆): p50 %.3f / p95 %.3f / max %.3f ; > 0.1 的帧 %d" % (
            np.median(mag), np.percentile(mag, 95), mag.max(), int((mag > 0.1).sum())))
    vv = np.array([f["d"]["v"] for f in fs if isinstance(f.get("d"), dict) and f["d"].get("v")], dtype=float)
    if len(vv):
        print("关节速度 d.v (rad/s) 逐关节 |v| p50 的最大值 %.3f ; rms %.3f" % (np.median(np.abs(vv), axis=0).max(), np.sqrt((vv ** 2).mean())))
    print("总帧 %d, 时长 %.1f s" % (len(fs), fs[-1]["wall"] - fs[0]["wall"]))


if __name__ == "__main__":
    main()
