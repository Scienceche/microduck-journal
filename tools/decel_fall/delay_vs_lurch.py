#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""只读 (2026-12-15 01:12): 真机上"摇杆回中 → 交接"的延迟 (centre_to_h) 与栽不栽有没有关系。为什么要查: 仿真 dwell_probe 显示切得越早越好
(回中后 10 拍内切 stand 槽 0 摔 0 栽; 让 walk 带零指令多控一会儿, 栽的动作发生在 walk 还在控的时候)。真机旧规则这个延迟是 80–460 ms,
如果延迟大的交接更容易栽, 就与仿真同向。用法: python delay_vs_lurch.py <handover_real_*.json> [...]。只读文件, 不写任何东西。"""
import json
import sys
from pathlib import Path

BINS = [(0, 0.10), (0.10, 0.20), (0.20, 0.30), (0.30, 99.0)]


def rows_of(fn):
    d = json.loads(Path(fn).read_text(encoding="utf-8"))
    return d.get("rows") or [], d


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    allr = []
    for fn in sys.argv[1:]:
        rs, d = rows_of(fn)
        tag = d.get("tag") or Path(fn).stem
        lur = [r for r in rs if r.get("max_tilt") is not None and r["max_tilt"] > 30]
        dn = [r for r in rs if r.get("down_end")]
        print("== %s: 交接 %d 次, 栽 (>30°) %d, 末了倒着 %d" % (tag, len(rs), len(lur), len(dn)))
        print("   回中→交接 延迟 (s) 分位 p5/25/50/75/95: %s" % " / ".join(
            "%.3f" % v for v in _q([r["centre_to_h"] for r in rs if r.get("centre_to_h") is not None])))
        print("   %-14s %5s %9s %9s   | %s" % ("延迟档 (s)", "n", "栽", "末了倒", "栽的那些: 延迟 / 推杆时长 / 前倾 / 腿速rms"))
        for lo, hi in BINS:
            g = [r for r in rs if r.get("centre_to_h") is not None and lo <= r["centre_to_h"] < hi]
            l = [r for r in g if r.get("max_tilt") is not None and r["max_tilt"] > 30]
            dd = [r for r in g if r.get("down_end")]
            detail = "; ".join("%.2f / %.1f / %.1f° / %.1f" % (r["centre_to_h"], r.get("push_s") or 0, r.get("fwd") or 0, r.get("v_rms") or 0) for r in l)
            print("   %-14s %5d %4d (%3.0f%%) %4d (%3.0f%%)   | %s" % (
                "[%.2f, %.2f)" % (lo, hi) if hi < 99 else "≥ %.2f" % lo, len(g), len(l), 100.0 * len(l) / max(1, len(g)),
                len(dd), 100.0 * len(dd) / max(1, len(g)), detail))
        for r in rs:
            r["_tag"] = tag
        allr += rs
    if len(sys.argv) > 2:
        print("== 合计 %d 次" % len(allr))
        print("   %-14s %5s %9s %9s" % ("延迟档 (s)", "n", "栽", "末了倒"))
        for lo, hi in BINS:
            g = [r for r in allr if r.get("centre_to_h") is not None and lo <= r["centre_to_h"] < hi]
            l = [r for r in g if r.get("max_tilt") is not None and r["max_tilt"] > 30]
            dd = [r for r in g if r.get("down_end")]
            print("   %-14s %5d %4d (%3.0f%%) %4d (%3.0f%%)" % (
                "[%.2f, %.2f)" % (lo, hi) if hi < 99 else "≥ %.2f" % lo, len(g), len(l), 100.0 * len(l) / max(1, len(g)),
                len(dd), 100.0 * len(dd) / max(1, len(g))))


def _q(xs):
    xs = sorted(xs)
    if not xs:
        return []
    return [xs[int(round(p * (len(xs) - 1)))] for p in (0.05, 0.25, 0.5, 0.75, 0.95)]


if __name__ == "__main__":
    main()
