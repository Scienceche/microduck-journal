# -*- coding: utf-8 -*-
"""只读(CPU): 黑匣子每个事件的元数据 + 按时间排列的"6Hz 起始时刻"定位 (2026-12-14)。
目的: stand 槽静站的 6Hz 振荡是会话中途出现的 —— 查是不是中途换过策略/配置/重启, 以及和电压的先后关系。"""
import gzip
import json
import time
from pathlib import Path

import numpy as np

RAW = Path(r"E:\duck_work\decel_fall\raw")
LEG = [2, 3, 4, 12, 13]
HOME_S = {2: -0.335, 3: -0.0049, 4: 0.3315, 12: 0.335, 13: 0.0049}
L, DT = 30, 0.06
f = np.fft.rfftfreq(L, DT)
band = (f >= 5.0) & (f <= 7.2)

evs = []
for p in sorted(RAW.glob("ev_*.json.gz")):
    d = json.loads(gzip.open(p, "rb").read().decode("utf-8"))
    fs = d["frames"]
    w0 = next((x["wall"] for x in fs if x.get("wall")), None)
    w1 = next((x["wall"] for x in fs[::-1] if x.get("wall")), None)
    vmin = [x["V_min"] for x in fs if x.get("V_min") is not None]
    pols = {}
    for x in fs:
        if x.get("policy"):
            pols[x["policy"]] = pols.get(x["policy"], 0) + 1
    evs.append((w0 or 0, p, d, w1, min(vmin) if vmin else None, pols))
evs.sort(key=lambda e: e[0])
first = evs[0][0]
print("事件数 %d, 时间跨度 %.0f 分钟" % (len(evs), (evs[-1][0] - first) / 60))
print("首个事件的 meta:", json.dumps(evs[0][2].get("meta"), ensure_ascii=False)[:900])
j = evs[0][2].get("journal")
print("首个事件的 journal 类型:", type(j).__name__, "|", (json.dumps(j, ensure_ascii=False)[:600] if j is not None else None))
print("-" * 120)
print("%-8s %-7s %-7s %5s %-5s %-28s %s" % ("+min", "时刻", "帧数", "Vmin", "槽位", "meta 指纹", "journal 行数/末行"))
metas = {}
for w0, p, d, w1, vmin, pols in evs:
    m = d.get("meta") or {}
    key = json.dumps({k: m[k] for k in sorted(m) if k not in ("started", "wall", "t0", "uptime_s")}, ensure_ascii=False, sort_keys=True)
    metas.setdefault(key, []).append(p.name)
    jl = j if isinstance(j := d.get("journal"), list) else []
    print("%-8.1f %-7s %-7d %5s %-5s %-28s %s" % (
        (w0 - first) / 60, time.strftime("%H:%M:%S", time.localtime(w0)), len(d["frames"]), vmin,
        "/".join("%s%d" % (k[:2], v) for k, v in sorted(pols.items(), key=lambda kv: -kv[1])[:2]),
        "|".join("%s=%s" % (k, (str(m[k])[:10])) for k in list(sorted(m))[:3]),
        "%d | %s" % (len(jl), (str(jl[-1])[:70] if jl else ""))))
print("-" * 120)
print("不同的 meta 指纹 %d 种:" % len(metas))
for k, v in metas.items():
    print("  %d 个事件: %s … 例 %s" % (len(v), k[:260], v[0]))
# journal 行里与 策略/模型/增益/P 有关的
seen = set()
for w0, p, d, w1, vmin, pols in evs:
    jl = d.get("journal")
    if not isinstance(jl, list):
        continue
    for line in jl:
        s = line if isinstance(line, str) else json.dumps(line, ensure_ascii=False)
        if any(k in s for k in ("policy loaded", "HD1910", "gain", "model", "stand", "walk", "arm", "P confirmed")):
            kk = s[40:200]
            if kk not in seen:
                seen.add(kk)
                print("  [journal] %s | %s" % (time.strftime("%H:%M:%S", time.localtime(w0)), s[:230]))
print("-" * 120)
# 6Hz 起始: 逐个 stand 静站块, 按时间列 out
rows = []
for w0, p, d, w1, vmin, pols in evs:
    fs = d["frames"]
    cur, since, run = None, 999, []
    for fr in fs:
        tg, pol = fr.get("tg") or [], fr.get("policy")
        since = 0 if pol != cur else since + 1
        cur = pol
        ok = len(tg) == 14 and pol == "stand" and since >= 10 and fr["tilt"] is not None and fr["tilt"] < 10 and fr.get("wall")
        if ok:
            run.append([fr["wall"], tg[2] - HOME_S[2], fr["tilt"], fr.get("V_min")])
        else:
            if len(run) >= L:
                rows.append(run)
            run = []
    if len(run) >= L:
        rows.append(run)
rows.sort(key=lambda r: r[0][0])
print("stand 静站块(≥30 帧) %d 个, 按时间: 每块 6Hz 带功率(左髋目标) / 电压 / 倾角" % len(rows))
prev_on = None
for run in rows:
    for st in range(0, len(run) - L + 1, L):
        blk = run[st:st + L]
        a = np.array([b[1] for b in blk]); a = a - a.mean()
        P = np.abs(np.fft.rfft(a * np.hanning(L))) ** 2
        p6 = float(P[band].sum() / max(P[1:].sum(), 1e-30))
        on = p6 > 0.25
        tag = ""
        if on != prev_on and prev_on is not None:
            tag = "  <== 6Hz %s" % ("开始" if on else "消失")
        prev_on = on
        print("  %s  6Hz占比 %.2f  V_min %.2f  倾角 %.1f%s" % (
            time.strftime("%H:%M:%S", time.localtime(blk[0][0])), p6, min((b[3] for b in blk if b[3] is not None), default=float("nan")),
            float(np.mean([b[2] for b in blk])), tag))
