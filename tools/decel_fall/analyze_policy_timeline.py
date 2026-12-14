#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""骤停摔事件的"策略槽位时间线"(2026-12-14, 只读)。

动机: run17a 的 Actor 是 DualExpertMLPModel —— 两专家全冻结、只训 4 个门控标量,
学不出新动作。且门控有"零指令→站立专家"的指令分支(σ_c)。那么松杆瞬间,
真机上到底是哪个策略在接管? 黑匣子每帧记了 robotd 的 policy 槽位名。
本脚本对入选的骤停摔事件(判据同 extract_decel_states.py)打印摔前 5s 的
策略槽位游程编码(相对触发时刻, 负=之前), 统计各时刻槽位分布。
不修改任何文件。
"""
import gzip
import json
from collections import Counter
from pathlib import Path

RAW = Path(__file__).parent / "raw"
HZ = 20.0
EV_POLICY_OK = {"walk", "stand", "sit"}


def at_end(frames, dt_s):
    off = max(int(round(dt_s * HZ)), -(len(frames) - 1))
    return frames[len(frames) - 1 + off]


def tipover_ms(frames):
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


PROBES = (-2.5, -2.0, -1.5, -1.25, -1.0, -0.75, -0.5, -0.35, -0.25)
dist = {t: Counter() for t in PROBES}
n_ev = 0
for p in sorted(RAW.glob("ev_*_fall.json.gz")):
    d = json.loads(gzip.open(p, "rb").read().decode("utf-8"))
    frames, journal = d["frames"], d.get("journal", [])
    end = len(frames) - 1
    tip = tipover_ms(frames)
    if (frames[end].get("policy") not in EV_POLICY_OK or "kick" in " ".join(journal)
            or tip is None or not (140 <= tip <= 500)
            or at_end(frames, 0.0)["gx"] <= 0.55 or at_end(frames, -1.0)["tilt"] >= 12.0):
        continue
    n_ev += 1
    ev = p.name.split("-")[1][:6]
    # 摔前 5s 游程编码
    seg = frames[max(0, end - int(5 * HZ)): end + 1]
    runs = []
    for k, f in enumerate(seg):
        t = (k - (len(seg) - 1)) / HZ
        if runs and runs[-1][0] == f.get("policy"):
            runs[-1][2] = t
        else:
            runs.append([f.get("policy"), t, t])
    print("%s tip=%dms 末槽位=%s | %s" % (
        ev, tip, frames[end].get("policy"),
        "  ".join("%s[%.2f..%.2f]" % (r[0], r[1], r[2]) for r in runs)))
    for t in PROBES:
        dist[t][at_end(frames, t).get("policy")] += 1

print("=" * 100)
print("入选 %d 起。各时刻(相对触发)的策略槽位分布:" % n_ev)
for t in PROBES:
    print("  t=%+.2fs  %s" % (t, dict(dist[t])))
