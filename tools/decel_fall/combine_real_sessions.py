#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""只读 (2026-12-15 01:40): 把几份 handover_real_<tag>.json 的交接合成一张分档表 (栽 = 交接后 1.5 s 内最大倾角 >30°)。

为什么要合: 单个会话只有 4–24 次交接, 分档后每格个位数。现役固件 + 会话抽头的三段 (s1 / s2 / s3) 都是低电量, 合起来 47 次,
再看哪些量在三次里都分得开。口径与 handover_real.py / push_bins.py 一致; 每份结果各自带的数据字段不够的档跳过。
用法: python combine_real_sessions.py <handover_real_*.json> [...]   →  屏幕 + combine_real_sessions.txt"""
import json
import sys
from pathlib import Path


def load(fn):
    d = json.loads(Path(fn).read_text(encoding="utf-8"))
    return d.get("tag") or Path(fn).stem, [r for r in (d.get("rows") or []) if r.get("max_tilt") is not None]


def bins(rs, key, edges, label, fmt="%g", absolute=False):
    if not rs or key not in rs[0]:
        return ["   (没有 %s 字段)" % key]
    out = ["   按 %s 分:" % label]
    xs = sorted(edges)
    import math
    for i in range(len(xs) + 1):
        lo = -math.inf if i == 0 else xs[i - 1]
        hi = math.inf if i == len(xs) else xs[i]
        g = [r for r in rs if r.get(key) is not None and lo <= abs(r[key]) < hi] if absolute else \
            [r for r in rs if r.get(key) is not None and lo <= r[key] < hi]
        l = [r for r in g if r["max_tilt"] > 30]
        name = ("< " + fmt) % hi if i == 0 else ("≥ " + fmt) % lo if i == len(xs) else ("[" + fmt + ", " + fmt + ")") % (lo, hi)
        out.append("     %-14s %3d 次  栽 %d (%s)" % (name, len(g), len(l), ("%.0f%%" % (100.0 * len(l) / len(g))) if g else "—"))
    return out


def med(xs):
    xs = sorted(v for v in xs if v is not None)
    return xs[len(xs) // 2] if xs else float("nan")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    rows, tags = [], []
    for fn in sys.argv[1:]:
        tag, rs = load(fn)
        rows += rs
        tags.append("%s %d 次 / 栽 %d" % (tag, len(rs), sum(1 for r in rs if r["max_tilt"] > 30)))
    lur = [r for r in rows if r["max_tilt"] > 30]
    dn = [r for r in lur if r.get("down_end")]
    out = ["合计: %s" % "；".join(tags),
           "  交接 %d 次, 栽 %d (%.1f%%), 其中末了倒着 %d" % (len(rows), len(lur), 100.0 * len(lur) / max(1, len(rows)), len(dn)),
           "  交接那一拍的中位数 (栽 ｜ 没栽): 前倾 %.1f° ｜ %.1f°   侧倾(绝对值) %.1f° ｜ %.1f°   腿速 rms %.2f ｜ %.2f rad/s   推杆时长 %.1f ｜ %.1f s" % (
               med([r.get("fwd") for r in lur]), med([r.get("fwd") for r in rows if r["max_tilt"] <= 30]),
               med([abs(r.get("lat") or 0) for r in lur]), med([abs(r.get("lat") or 0) for r in rows if r["max_tilt"] <= 30]),
               med([r.get("v_rms") for r in lur]), med([r.get("v_rms") for r in rows if r["max_tilt"] <= 30]),
               med([r.get("push_s") for r in lur]), med([r.get("push_s") for r in rows if r["max_tilt"] <= 30]))]
    out += bins(rows, "push_s", [0.8, 1.2, 2.0], "松手前推杆时长 (s)")
    out += bins(rows, "fwd", [0.0, 3.0], "交接那一拍前倾 (°)")
    out += bins(rows, "lat", [3.0, 6.0], "交接那一拍侧倾绝对值 (°)", absolute=True)
    out += bins(rows, "v_rms", [1.5, 2.5, 3.5], "交接前一拍腿速 rms (rad/s)")
    out += bins(rows, "step_max", [0.3, 0.5, 0.8], "交接那一拍目标跳变最大 (rad)")
    out += bins(rows, "centre_to_h", [0.15, 0.3], "回中 → 交接 (s)", fmt="%.2f")
    out.append("  栽的每一次:")
    for r in sorted(lur, key=lambda r: r["t_handover"]):
        out.append("     %s  推 %.1f s  前倾 %5.1f°  侧倾 %5.1f°  腿速 %4.1f  跳变最大 %.2f  回中→交接 %.2f s  最大倾角 %.0f°" % (
            r["t_handover"], r.get("push_s") or 0, r.get("fwd") or 0, r.get("lat") or 0, r.get("v_rms") or 0,
            r.get("step_max") or 0, r.get("centre_to_h") or 0, r["max_tilt"]))
    txt = "\n".join(out)
    print(txt)
    Path(r"E:\duck_work\decel_fall\combine_real_sessions.txt").write_text(txt + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
