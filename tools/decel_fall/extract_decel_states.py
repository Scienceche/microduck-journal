#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""骤停惯性摔战役 Phase 1 — decel-fall 状态池提取(2026-12-13)。

事件入选(尸检探针 fall_taxonomy_probe.json 校准, 2026-12-13 28 起摔例):
  - policy_end ∈ {walk,stand,sit} 且 tilt@-1.0s<12°(摔前直立) 且 gx@end>+0.55(前倾载倒)
  - tip_ms∈[140,500] (roulade 式速翻≈100-150 且 policy=roulade 已被 policy 过滤兜底)
  - journal 无 kick 技能行(踢腿失衡是另一病)
帧入选(从触发端向前): tilt∈[8,38] 且 gx∈[0.10,0.60] —— "已前倾但尚可救"区,
  每事件隔 1 帧取样、上限 8 条, 单事件不垄断池子。
gz 重建: 黑匣子只记 gx/gy, gz=-sqrt(1-gx²-gy²)(直立 gz≈-1, 与现有池约定一致);
  内建校验: acos(-gz) 必须≈记录 tilt(±8°), 不符即丢弃该帧。
关节序: 黑匣子 q = robotd wire 序[:14] = [左5,颈头4,右5](嘴在 index9 被 [:14] 恰好
  截掉, duck-control/src/model.rs JOINT_IDS 实证) = 训练 14 关节序, 零重映射。
输出: decel_states.json — [{"gravity":[3], "joints":[14], "v", "src", "tilt"}]
  (v=该时刻 V_min 供 Phase 2 电压条件化; set_recorded_state 只读 gravity/joints)
"""
import gzip
import json
import math
from pathlib import Path

RAW = Path(__file__).parent / "raw"
OUT = Path(__file__).parent / "decel_states.json"
HZ = 20.0

EV_POLICY_OK = {"walk", "stand", "sit"}
TIP_LO, TIP_HI = 140, 500
GX_END_MIN = 0.55
TILT_PRE1_MAX = 12.0
F_TILT_LO, F_TILT_HI = 8.0, 38.0
F_GX_LO, F_GX_HI = 0.10, 0.60
PER_EVENT_CAP = 8
STEP = 2  # 每 2 帧(0.1s)取 1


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


pool = []
report = []
for p in sorted(RAW.glob("ev_*_fall.json.gz")):
    d = json.loads(gzip.open(p, "rb").read().decode("utf-8"))
    frames, journal = d["frames"], d.get("journal", [])
    end = len(frames) - 1
    ev = p.name.split("-")[1]
    skill_txt = " ".join(journal)
    tip = tipover_ms(frames)
    pre1 = at_end(frames, -1.0)
    why = None
    if frames[end].get("policy") not in EV_POLICY_OK:
        why = "policy=%s" % frames[end].get("policy")
    elif "kick" in skill_txt:
        why = "kick技能"
    elif tip is None or not (TIP_LO <= tip <= TIP_HI):
        why = "tip=%s" % tip
    elif at_end(frames, 0.0)["gx"] <= GX_END_MIN:
        why = "gx_end=%.2f" % at_end(frames, 0.0)["gx"]
    elif pre1["tilt"] >= TILT_PRE1_MAX:
        why = "pre1_tilt=%.1f" % pre1["tilt"]
    if why:
        report.append("%s: 排除(%s)" % (ev, why))
        continue

    # 从触发端向前走 tilt>=8° 的连续段
    i = end
    seg = []
    while i >= 0 and frames[i]["tilt"] >= F_TILT_LO:
        seg.append(i)
        i -= 1
    picked = []
    for k, idx in enumerate(seg):  # seg 从晚到早
        f = frames[idx]
        if k % STEP:
            continue
        if not (F_TILT_LO <= f["tilt"] <= F_TILT_HI):
            continue
        gx, gy = f["gx"], f["gy"]
        if not (F_GX_LO <= gx <= F_GX_HI):
            continue
        gz2 = 1.0 - gx * gx - gy * gy
        if gz2 <= 0:
            continue
        gz = -math.sqrt(gz2)
        tilt_calc = math.degrees(math.acos(min(1.0, -gz)))
        if abs(tilt_calc - f["tilt"]) > 8.0:
            continue  # gz 符号/一致性校验不过 → 弃帧
        q = f["q"]
        if len(q) != 14 or not all(abs(v) < 3.2 for v in q):
            continue
        picked.append({"gravity": [round(gx, 4), round(gy, 4), round(gz, 4)],
                       "joints": [round(v, 4) for v in q],
                       "v": f.get("V_min"), "src": ev, "tilt": round(f["tilt"], 1)})
        if len(picked) >= PER_EVENT_CAP:
            break
    pool.extend(picked)
    vmin = min((f["V_min"] for f in frames[max(0, end - 100):] if f.get("V_min") is not None), default=None)
    report.append("%s: 入选 %d 态 (tip=%dms, policy=%s, V≈%s)" %
                  (ev, len(picked), tip, frames[end]["policy"], vmin))

# 相邻去重(gravity+joints 完全相同)
seen, uniq = set(), []
for st in pool:
    key = (tuple(st["gravity"]), tuple(st["joints"]))
    if key in seen:
        continue
    seen.add(key)
    uniq.append(st)

for line in report:
    print(line)
tilts = sorted(st["tilt"] for st in uniq)
vs = sorted(st["v"] for st in uniq if st["v"] is not None)
print("=" * 70)
print("池子: %d 态 (去重前 %d)" % (len(uniq), len(pool)))
if tilts:
    print("tilt 分布: min %.1f p50 %.1f max %.1f" %
          (tilts[0], tilts[len(tilts) // 2], tilts[-1]))
if vs:
    print("电压分布: min %.1f p50 %.1f max %.1f  ← Phase 2 电压条件化依据" %
          (vs[0], vs[len(vs) // 2], vs[-1]))
OUT.write_text(json.dumps(uniq, ensure_ascii=False), encoding="utf-8")
print("已写", OUT)
