#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""汇总 dwell_probe_*.json (2026-12-15, 只读): 同一 (stand, vc, kick, drive, refresh, k) 下各 seed 的 env 数相加, 率取加权平均。
摔 / 栽的个数按各 seed 的率 × 该 seed 的 n 反算 (率只保留一位小数, n=48 时一个 env = 2.1%, 误差 ≤ 0.5 个 env)。
用法: python dwell_probe_table.py [--stand deployed] [--vc 0.3] [--kick 0] [--drive 4] [--refresh 0]
输出另存 dwell_probe_table_<stand>_vc<vc>_kick<kick>_d<drive>_r<refresh>.txt (存在的才汇总; 没有文件就提示)。"""
import argparse
import glob
import json
import sys
from pathlib import Path

DF = Path(r"E:\duck_work\decel_fall")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--stand", default="deployed")
    ap.add_argument("--vc", type=float, default=None, help="不给 = 全部")
    ap.add_argument("--kick", type=float, default=None)
    ap.add_argument("--drive", type=float, default=None)
    ap.add_argument("--refresh", type=int, default=None)
    ap.add_argument("--save", action="store_true", help="同时存成 .txt")
    a = ap.parse_args()
    files = sorted(glob.glob(str(DF / "dwell_probe_*.json")))
    agg = {}
    for f in files:
        d = json.loads(Path(f).read_text(encoding="utf-8"))
        if d["stand"] != a.stand and (a.stand != "deployed" or d["stand"] != "deployed"):
            continue
        if a.vc is not None and abs(d["vc"] - a.vc) > 1e-9:
            continue
        if a.kick is not None and abs(d["kick"] - a.kick) > 1e-9:
            continue
        if a.drive is not None and abs(d["drive_s"] - a.drive) > 1e-9:
            continue
        if a.refresh is not None and d["refresh"] != a.refresh:
            continue
        for r in d["rows"]:
            key = (d["stand"], d["vc"], d["kick"], d["drive_s"], d["refresh"], r["k"])
            g = agg.setdefault(key, dict(n=0, fell=0.0, lurch=0.0, after=0.0, before=0.0, seeds=[], tilt50=[], tilt90=[], vrel=[]))
            n = r["n"]
            g["n"] += n
            g["fell"] += r["fell_pct"] * n / 100
            g["lurch"] += r["lurch_any_pct"] * n / 100
            g["after"] += r["lurch_after_switch_pct"] * n / 100
            if r["lurch_before_switch_pct"] is not None:
                g["before"] += r["lurch_before_switch_pct"] * n / 100
            g["seeds"].append(d["seed"])
            g["tilt50"].append(r["max_tilt_p50"])
            g["tilt90"].append(r["max_tilt_p90"])
            g["vrel"].append(r["v_release_p50"])
    if not agg:
        print("没有符合条件的文件 (stand=%s vc=%s kick=%s drive=%s refresh=%s)" % (a.stand, a.vc, a.kick, a.drive, a.refresh))
        return 1
    lines = ["dwell_probe 汇总 (stand=%s; 每格 = 各 seed 相加; 摔 = 倾角>45° 持续 0.5 s; 栽 = 松杆后最大倾角>30°; 切前 = 还在 walk 控的时候就越过 30°)" % a.stand,
             "  %-40s %5s %5s | %-18s | %-18s | %-18s | %-11s | %s" % (
                 "vc / kick / drive / refresh", "k(拍)", "n", "摔 个/率", "栽 个/率", "切后1.5s栽 个/率", "切前栽", "倾角p50 / 松杆速")]
    for key in sorted(agg, key=lambda t: (t[0], t[1], t[2], t[3], t[4], 10 ** 6 if t[5] < 0 else t[5])):
        g = agg[key]
        cnt = lambda x: int(round(x))  # noqa: E731
        t50 = sorted(v for v in g["tilt50"] if v is not None)
        vrel = sorted(v for v in g["vrel"] if v is not None)
        lines.append("  %-40s %5s %5d | %5d / %5.1f%%      | %5d / %5.1f%%      | %5d / %5.1f%%      | %4s / %4s%% | %s / %s  seeds %s" % (
            "vc%.2f kick%.2f d%.1f r%d" % key[1:5], "不切" if key[5] < 0 else key[5], g["n"],
            cnt(g["fell"]), 100 * g["fell"] / g["n"], cnt(g["lurch"]), 100 * g["lurch"] / g["n"],
            cnt(g["after"]), 100 * g["after"] / g["n"], cnt(g["before"]), ("%.1f" % (100 * g["before"] / g["n"])) if g["before"] else "—",
            t50[len(t50) // 2] if t50 else "—", vrel[len(vrel) // 2] if vrel else "—", sorted(set(g["seeds"]))))
    out = "\n".join(lines)
    print(out)
    if a.save:
        fn = DF / ("dwell_probe_table_%s%s%s%s%s.txt" % (
            a.stand, "" if a.vc is None else "_vc%s" % a.vc, "" if a.kick is None else "_kick%s" % a.kick,
            "" if a.drive is None else "_d%s" % a.drive, "" if a.refresh is None else "_r%d" % a.refresh))
        fn.write_text(out + "\n", encoding="utf-8")
        print("写出", fn.name)
    return 0


if __name__ == "__main__":
    sys.exit(main())
