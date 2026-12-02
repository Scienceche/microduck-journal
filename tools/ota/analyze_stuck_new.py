#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""分析新录制的 5 份 摔倒卡住状态*.json。"""
import glob
import json
import math
from pathlib import Path

FILES = sorted(glob.glob(r"C:\duck_work\shadow_period\fall_recs\摔倒卡住状态*.json"))

IDS = {
    "20": "L_yaw", "21": "L_roll", "22": "L_pitch", "23": "L_knee", "24": "L_ank",
    "30": "neck", "31": "h_pitch", "32": "h_yaw", "33": "h_roll",
    "10": "R_yaw", "11": "R_roll", "12": "R_pitch", "13": "R_knee", "14": "R_ank",
}


def classify_g(g):
    # 与 replay_falls.py 仿真自标定一致: face_down(+x), face_up(-x), left(+y), right(-y), upright(-z)
    gx, gy, gz = g
    cands = [
        ("face_down(趴)", gx),
        ("face_up(仰)", -gx),
        ("left(左侧)", gy),
        ("right(右侧)", -gy),
        ("upright(立)", -gz),
        ("upside(倒扣)", gz),
    ]
    return max(cands, key=lambda x: x[1])


for fp in FILES:
    p = Path(fp)
    d = json.loads(p.read_text(encoding="utf-8"))
    samples = d.get("samples") if isinstance(d, dict) else d
    n = len(samples)
    dur = (samples[-1].get("t", 0) - samples[0].get("t", 0)) if n >= 2 else 0
    fallen_n = sum(1 for s in samples if s.get("fallen"))
    pols = {}
    for s in samples:
        k = str(s.get("policy") or s.get("phase") or "?")
        pols[k] = pols.get(k, 0) + 1

    gs = [s.get("gravity") or (s.get("imu") or {}).get("gravity") for s in samples]
    gs = [g for g in gs if g and all(math.isfinite(x) for x in g)]
    mean_g = [sum(g[i] for g in gs) / len(gs) for i in range(3)] if gs else [0, 0, 0]
    p_name, p_dot = classify_g(mean_g)
    tilts = [math.degrees(math.acos(max(-1.0, min(1.0, -g[2])))) for g in gs]

    # 关节实测与目标(支持 list + joint_ids)
    j_avg, t_avg, v_max, err_avg = {}, {}, {}, {}
    j_rng = {}
    for sid_str in ("30", "31", "32", "33", "20", "21", "22", "23", "24", "10", "11", "12", "13", "14"):
        sid = int(sid_str)
        vals, tvals, vvals = [], [], []
        for s in samples:
            ids = s.get("joint_ids") or []
            js = s.get("joints") or []
            tg = s.get("targets") or []
            vl = s.get("velocities") or []
            if isinstance(js, list) and sid in ids:
                idx = ids.index(sid)
                vals.append(js[idx])
                if idx < len(tg):
                    tvals.append(tg[idx])
                if idx < len(vl):
                    vvals.append(abs(vl[idx]))
        if vals:
            nm = IDS[sid_str]
            j_avg[nm] = round(sum(vals) / len(vals), 2)
            j_rng[nm] = round(max(vals) - min(vals), 2)
        if tvals:
            t_avg[IDS[sid_str]] = round(sum(tvals) / len(tvals), 2)
            err_avg[IDS[sid_str]] = round(sum(abs(a - b) for a, b in zip(tvals, vals)) / len(tvals), 2)
        if vvals:
            v_max[IDS[sid_str]] = round(max(vvals), 2)

    print("=== %s ===" % p.name)
    print("  帧数=%d 时长=%.1fs fallen=%d/%d(%.0f%%) policy=%s" % (
        n, dur, fallen_n, n, 100.0 * fallen_n / max(n, 1), pols))
    print("  平均重力=[%+.2f, %+.2f, %+.2f] -> %s (dot=%.2f) 倾角 %.0f~%.0f°" % (
        mean_g[0], mean_g[1], mean_g[2], p_name, p_dot,
        min(tilts) if tilts else -1, max(tilts) if tilts else -1))
    print("  实测均值: %s" % j_avg)
    print("  目标均值: %s" % t_avg)
    print("  |目标-实测|均值: %s" % err_avg)
    print("  实测摆幅: %s" % j_rng)
    print("  最大角速: %s" % v_max)
