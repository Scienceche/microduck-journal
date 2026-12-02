#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从 5 份新录制的 仰面卡住 录音提取状态池(与 stuck_states_run16.json 同格式)。

这批录音的特殊性: 用户是在鸭子卡住期间录的, 全程 100% fallen, 每一帧都是
货真价实的"卡在这个状态起不来"。因此不做阈值筛选, 每 5 帧取 1 帧。

格式: [{"gravity":[3], "joints":[14 训练序]}, ...]
关节序 = REC2TRAIN: 舵机 [20,21,22,23,24,30,31,32,33,10,11,12,13,14] 去掉嘴(34)
          -> 训练关节序 left_hip_yaw..right_ankle
"""
import glob
import json
import math
from pathlib import Path

FILES = sorted(glob.glob(r"C:\duck_work\shadow_period\fall_recs\摔倒卡住状态*.json"))
OUT = Path(r"C:\duck_work\stuck_states_faceup.json")

# 舵机id -> 训练序下标 (与 extract_stuck_states.py 的 REC2TRAIN 一致)
REC2TRAIN = [20, 21, 22, 23, 24, 30, 31, 32, 33, 10, 11, 12, 13, 14]

pool = []
for fp in FILES:
    d = json.loads(Path(fp).read_text(encoding="utf-8"))
    samples = d.get("samples") if isinstance(d, dict) else d
    taken = 0
    for i, s in enumerate(samples):
        if i % 5:
            continue
        g = s.get("gravity")
        js = s.get("joints")
        ids = s.get("joint_ids") or []
        if not g or not all(math.isfinite(x) for x in g):
            continue
        if not isinstance(js, list) or len(ids) != len(js):
            continue
        byid = dict(zip(ids, js))
        joints = [byid.get(sid, 0.0) for sid in REC2TRAIN]
        if not all(math.isfinite(x) for x in joints):
            continue
        if not s.get("fallen"):
            continue
        pool.append({"gravity": [round(x, 4) for x in g],
                     "joints": [round(x, 4) for x in joints]})
        taken += 1
    print("%s: 取 %d 状态" % (Path(fp).name, taken))

OUT.write_text(json.dumps(pool, ensure_ascii=False), encoding="utf-8")
gx = [p["gravity"][0] for p in pool]
gy = [p["gravity"][1] for p in pool]
print("合计 %d 状态 -> %s" % (len(pool), OUT))
print("g_x 范围 [%.2f, %.2f]  g_y 范围 [%.2f, %.2f]  (run16 池是 g_x 0.51~0.99, 这批是仰面+左倾)" % (
    min(gx), max(gx), min(gy), max(gy)))
