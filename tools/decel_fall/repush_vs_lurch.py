#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""只读 (2026-12-15 01:38): 真机上"松手之后多快又推杆"与栽不栽有没有关系。

起因: 逐行看 s1 / s2 / s3 的交接表, 6 次栽里有 3 次是松手后 0.16–0.20 s 就又推了杆 (s1 23:10:42、s2 23:28:10、s3 01:01:02),
之后 0.4–0.6 s 内前栽 —— 站立策略刚接手、鸭子还在晃, 就又被切回行走 ("接手" 的反方向)。这里是把这条规律数出来, 不靠眼 看。
做法: 读 handover_real_<tag>.json 的 rows (字段 repush_s / tilt_at_repush / max_tilt / down_end / cut_by_*), 按
  "松手后 0.6 s 内又推杆、且推的那一刻倾角 <15° (还没在栽)" 分成"马上又推"与"其它", 各数栽 (>30°) 的比例。
口径与 handover_real.py 一致: 栽 = 交接后 1.5 s 内最大倾角 >30°; 结局窗口被技能 / 记录断开截断的照算 (断开的 3 次都是栽倒触发的事件)。
用法: python repush_vs_lurch.py handover_real_s1_oldrule.json handover_real_s2_baseline_oldrule.json handover_real_s3_morning_oldrule.json
"""
import json
import sys
from pathlib import Path

QUICK_S, CALM_DEG = 0.6, 15.0


def load(fn):
    d = json.loads(Path(fn).read_text(encoding="utf-8"))
    return d.get("tag") or Path(fn).stem, d.get("rows") or []


def classify(rs):
    quick, other = [], []
    for r in rs:
        rp, tilt = r.get("repush_s"), r.get("tilt_at_repush")
        if r.get("max_tilt") is None:
            continue
        if rp is not None and rp < QUICK_S and (tilt is None or tilt < CALM_DEG):
            quick.append(r)
        else:
            other.append(r)
    return quick, other


def lurched(r):
    return r["max_tilt"] > 30


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    allq, allo = [], []
    for fn in sys.argv[1:]:
        tag, rs = load(fn)
        if rs and "repush_s" not in rs[0]:
            print("== %s: 这份结果没有 repush_s 字段 (旧版工具出的), 跳过" % tag)
            continue
        q, o = classify(rs)
        lq, lo = [r for r in q if lurched(r)], [r for r in o if lurched(r)]
        print("== %s: 交接 %d 次, 栽 %d 次" % (tag, len(q) + len(o), len(lq) + len(lo)))
        print("   马上又推 (<%.1f s 且推时倾角 <%d°): %2d 次, 栽 %d (%s)  |  推 → 越过 30° 用时: %s" % (
            QUICK_S, CALM_DEG, len(q), len(lq), ("%.0f%%" % (100.0 * len(lq) / len(q))) if q else "—",
            "/".join("%.2f" % (r["t30"] if "t30" in r else -1) for r in lq) or "—"))
        for r in lq:
            print("      %s  推了 %.1f s → 松手 → 交接 → %.2f s 又推 (推时倾角 %.1f°) → 最大倾角 %.0f°  前倾 %.1f° 侧倾 %.1f° 腿速 %.1f" % (
                r["t_handover"], r.get("push_s") or 0, r["repush_s"], r.get("tilt_at_repush") or 0, r["max_tilt"],
                r.get("fwd") or 0, r.get("lat") or 0, r.get("v_rms") or 0))
        print("   其它:                              %2d 次, 栽 %d (%s)" % (len(o), len(lo), ("%.0f%%" % (100.0 * len(lo) / len(o))) if o else "—"))
        for r in lo:
            print("      %s  推了 %.1f s → 松手 → 交接 → 最大倾角 %.0f°  前倾 %.1f° 侧倾 %.1f° 腿速 %.1f  %s" % (
                r["t_handover"], r.get("push_s") or 0, r["max_tilt"], r.get("fwd") or 0, r.get("lat") or 0, r.get("v_rms") or 0,
                ("(%.2f s 后又推, 推时倾角 %.0f°)" % (r["repush_s"], r["tilt_at_repush"])) if r.get("repush_s") is not None and r["repush_s"] < 3 else ""))
        allq += q
        allo += o
    if len(sys.argv) > 2:
        lq, lo = [r for r in allq if lurched(r)], [r for r in allo if lurched(r)]
        print("== 合计: 马上又推 %d 次栽 %d (%.0f%%) ｜ 其它 %d 次栽 %d (%.0f%%)" % (
            len(allq), len(lq), 100.0 * len(lq) / max(1, len(allq)), len(allo), len(lo), 100.0 * len(lo) / max(1, len(allo))))


if __name__ == "__main__":
    main()
