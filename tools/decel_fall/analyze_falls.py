#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""骤停惯性摔战役 Phase 0 — 摔例尸检/分布探针 v2(2026-12-13)。

v1 教训: fall 事件 dump 只含摔前 30s(600帧@20Hz), 触发点在缓冲区末尾, 且 robotd
官方 fallen 标志在倾角触发时还没置位 → onset 必须锚定在末端而不是扫描全段。

v2 指标(全部相对触发末端, 守则§4 先看分布再定阈值):
  - tilt@ -2.0/-1.0/-0.5/-0.25/0 s  (摔前姿态轨迹)
  - tipover_ms: tilt 从 <15° 升到 >45° 耗时 (惯性载倒≈300-1000ms; roulade 式速翻≈100-250ms)
  - vmin_pre5: 触发前 5s 电压最低 (brownout 软腿嫌疑)
  - skill: journal 里的 skill started 行
  - policy: 末端帧的策略名
输出: 控制台 + fall_taxonomy_probe.json
"""
import gzip
import json
from pathlib import Path

RAW = Path(__file__).parent / "raw"
OUT = Path(__file__).parent / "fall_taxonomy_probe.json"
HZ = 20.0


def at_end(frames, dt_s):
    """触发末端(最后帧)前 dt_s 秒的帧(dt_s<=0, 负值=向前)。"""
    off = max(int(round(dt_s * HZ)), -(len(frames) - 1))
    return frames[len(frames) - 1 + off]


def tipover_ms(frames):
    """从末端向前找最后一个 tilt<15 的帧 a, 与首个 tilt>45 的帧 b(从 a 向后), 返回 (b-a)/Hz。"""
    end = len(frames) - 1
    a = end
    while a >= 0 and frames[a]["tilt"] >= 15:
        a -= 1
    if a < 0:
        return None
    for b in range(a, end + 1):
        if frames[b]["tilt"] > 45:
            return round((b - a) / HZ * 1000)
    return None


rows = []
for p in sorted(RAW.glob("ev_*_fall.json.gz")):
    d = json.loads(gzip.open(p, "rb").read().decode("utf-8"))
    frames, meta, journal = d["frames"], d["meta"], d.get("journal", [])
    end = len(frames) - 1
    skills = ";".join(s.split("skill=")[-1].strip() for s in journal if "skill started" in s) or "-"
    pre5 = frames[max(0, end - int(5 * HZ)):]
    vmin5 = min((f["V_min"] for f in pre5 if f.get("V_min") is not None), default=None)
    r = {
        "ev": p.name.split("-")[1],  # HHMMSS
        "tip_ms": tipover_ms(frames),
        "vmin5": vmin5,
        "skill": skills,
        "policy": frames[end].get("policy"),
    }
    for dt in (-2.0, -1.0, -0.5, -0.25, 0.0):
        f = at_end(frames, dt)
        r["m%+.2f" % dt] = "tilt=%5.1f gx=%+.2f" % (f["tilt"], f["gx"])
    rows.append(r)

print("=" * 128)
print("%-7s %6s %5s %-8s %-6s | %-17s %-17s %-17s %-17s %s" %
      ("ev", "tip_ms", "vmin5", "skill", "policy", "-2.0s", "-1.0s", "-0.5s", "-0.25s", "end"))
print("-" * 128)
for r in rows:
    print("%(ev)-7s %(tip_ms)6s %(vmin5)5s %(skill)-8s %(policy)-6s | "
          "%(m-2.00)s | %(m-1.00)s | %(m-0.50)s | %(m-0.25)s | %(m+0.00)s" % r)

# ── 分布分位 ─────────────────────────────────────────────────────────────
tips = sorted(x["tip_ms"] for x in rows if x["tip_ms"])
vms = sorted(x["vmin5"] for x in rows if x["vmin5"] is not None)


def q(xs, p):
    if not xs:
        return None
    return xs[min(len(xs) - 1, int(round(p * (len(xs) - 1))))]


print("=" * 128)
print("tipover_ms 分位: p10=%s p25=%s p50=%s p75=%s p90=%s" %
      (q(tips, .1), q(tips, .25), q(tips, .5), q(tips, .75), q(tips, .9)))
print("vmin_pre5  分位: p10=%s p25=%s p50=%s p75=%s p90=%s" %
      (q(vms, .1), q(vms, .25), q(vms, .5), q(vms, .75), q(vms, .9)))
print("skill 分布:", {s: sum(1 for x in rows if x["skill"] == s) for s in {x["skill"] for x in rows}})
print("policy 分布:", {s: sum(1 for x in rows if x["policy"] == s) for s in {x["policy"] for x in rows}})

OUT.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
print("\n明细已写", OUT, "(%d 起)" % len(rows))
