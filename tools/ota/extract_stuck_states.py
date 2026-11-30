#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从真机录制里提取"卡头状态"作为微调初始状态池(2026-12-01, run16)。

来源(全字段录制, 25Hz):
  摔倒头贴地尝试起来.json  — 新策略(run15@2000)接管后的 12 次卡头事件(11 次自行脱出,
                            最长鏖战 9.2s; 事件清单见调试记录)
  卡头姿态.json            — 旧策略的无限期卡死状态(接管前采集)
判据: 躯干前倾(g_x > 0.5, 即倾角>30°)的帧 = 头贴地区域。
采样: 每 5 帧(0.2s)取 1 帧去重近邻; 输出训练 14 关节序(左腿5+颈头4+右腿5, 去嘴)。
产物: C:/duck_work/stuck_states_run16.json  [{"gravity":[3], "joints":[14]}, ...]
"""
import json
from pathlib import Path

SRC = [p for p in [
    Path(r"C:\duck_work\shadow_period\fall_recs\摔倒头贴地尝试起来.json"),
    Path(r"C:\duck_work\shadow_period\fall_recs\卡头姿态.json"),   # 鸭子充电离线中, 暂缺可跳过(上线后补采)
] if p.is_file()]
assert SRC, "一个录制都没有"
OUT = Path(r"C:\duck_work\stuck_states_run16.json")
# 录制 15 关节序(20-24,30-34,10-14) -> 训练 14 关节序(去嘴: 30-34 里的 34)
REC2TRAIN = [0, 1, 2, 3, 4, 5, 6, 7, 8, 10, 11, 12, 13, 14]

states = []
for src in SRC:
    d = json.loads(src.read_text(encoding="utf-8"))
    s = d["samples"]
    stuck = [i for i, x in enumerate(s) if (x.get("gravity") or [0])[0] > 0.5]
    # 每 5 帧取 1
    picked = stuck[::5]
    for i in picked:
        x = s[i]
        g = x["gravity"]
        j = x["joints"]
        if len(j) != 15 or not all(abs(v) < 3.2 for v in j):
            continue
        states.append({
            "gravity": [round(float(v), 4) for v in g],
            "joints": [round(float(j[k]), 4) for k in REC2TRAIN],
        })
    print("%s: %d 帧卡头, 取 %d 状态" % (src.name, len(stuck), len(picked)))

# 去重: gravity+joints 完全相同的相邻状态(录制静止时)只留一份
seen = set()
uniq = []
for st in states:
    key = (tuple(st["gravity"]), tuple(st["joints"]))
    if key in seen:
        continue
    seen.add(key)
    uniq.append(st)

OUT.write_text(json.dumps(uniq, ensure_ascii=False), encoding="utf-8")
print("合计 %d -> 去重 %d 状态 -> %s" % (len(states), len(uniq), OUT))
# 抽查分布
import statistics
gxs = [st["gravity"][0] for st in uniq]
print("g_x 分布: min %.2f 中位 %.2f max %.2f" % (min(gxs), statistics.median(gxs), max(gxs)))
