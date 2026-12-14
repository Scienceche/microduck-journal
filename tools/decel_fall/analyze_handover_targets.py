#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""真机 stand 槽在"松杆→栽倒"半秒里实际输出了什么(2026-12-14, 只读)。

背景: 仿真里 stand 槽(run16@750)接前冲动量很稳(0.5 m/s 只摔 3%), 真机却 15/17 摔在该槽位。
黑匣子每帧记 q/tg(均为 wire 序[:14] = [左5, 颈头4, 嘴, 右髋偏航/侧摆/俯仰, 右膝]; 无右踝)。
动作 ≈ tg - HOME_stand(STAND3, 缩放 1)。逐帧看: 切换前后 tilt 与各关节动作, 回答
  - 真机 stand 策略在交接后是"出步去接"(目标大幅变化)还是"定住"(目标几乎不动)?
  - 切换第一拍目标有没有跳变(last_action 串槽效应)?
"""
import gzip
import json
from pathlib import Path

RAW = Path(__file__).parent / "raw"
HZ = 20
# q/tg 的 14 槽里可解读的腿部关节: 索引 → (名, HOME_stand)
J = [(2, "L髋俯仰", -0.335), (3, "L膝", -0.0049), (4, "L踝", 0.3315),
     (12, "R髋俯仰", 0.335), (13, "R膝", 0.0049),
     (0, "L髋偏航", 0.0), (10, "R髋偏航", 0.0), (1, "L髋侧摆", -0.0873), (11, "R髋侧摆", 0.0873)]
LEG = J[:5]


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


n = 0
for p in sorted(RAW.glob("ev_*_fall.json.gz")):
    d = json.loads(gzip.open(p, "rb").read().decode("utf-8"))
    fs = d["frames"]
    end = len(fs) - 1
    if fs[end].get("policy") not in ("stand", "walk") or tipover_ms(fs) is None:
        continue
    if fs[end]["gx"] <= 0.55 or fs[max(0, end - 20)]["tilt"] >= 12:
        continue
    # 最后一次 walk→stand 切换
    sw = None
    for i in range(max(1, end - int(4 * HZ)), end + 1):
        if fs[i].get("policy") == "stand" and fs[i - 1].get("policy") == "walk":
            sw = i
    if sw is None or (end - sw) > int(2.0 * HZ) or (end - sw) < 2:
        continue
    n += 1
    print("=" * 112)
    print("%s  切换于触发前 %.2fs  V_min(切换帧)=%s" % (p.name.split("-")[1][:6], (end - sw) / HZ, fs[sw].get("V_min")))
    print("  %6s %-5s %5s | %s | %s" % ("t", "槽位", "倾角", " ".join("%-9s" % j[1] for j in LEG), "实测关节角(同序)"))
    for i in range(sw - 4, end + 1):
        f = fs[i]
        tg, q = f.get("tg") or [], f.get("q") or []
        if len(tg) != 14 or len(q) != 14:
            continue
        acts = " ".join("%+9.3f" % (tg[k] - h) for k, _, h in LEG)
        qs = " ".join("%+9.3f" % q[k] for k, _, _ in LEG)
        mark = "→" if i == sw else " "
        print("%s %5.2f %-5s %5.1f | %s | %s" % (mark, (i - end) / HZ, f.get("policy"), f["tilt"], acts, qs))
    # 量化: stand 段内各腿部关节目标的活动范围(max-min)
    seg = [fs[i]["tg"] for i in range(sw, end + 1) if fs[i].get("tg")]
    rng = [max(s[k] for s in seg) - min(s[k] for s in seg) for k, _, _ in LEG]
    jump = [abs(seg[0][k] - fs[sw - 1]["tg"][k]) for k, _, _ in LEG]
    print("  stand 段目标活动范围(rad): " + " ".join("%s %.3f" % (J[i][1], r) for i, r in enumerate(rng)))
    print("  切换第一拍目标跳变(rad):   " + " ".join("%s %.3f" % (J[i][1], r) for i, r in enumerate(jump)))
print("=" * 112)
print("入选 %d 起" % n)
