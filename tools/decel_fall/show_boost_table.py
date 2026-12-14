#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""只读 (2026-12-14 17:47): 环路探针里"行驶后松杆"那一组 (BOOST) 的横向表 —— 它比 CAP 更接近用户的场景。
用法: python show_boost_table.py [策略,...]     (默认: 在役 + r17q_750 + run17s 六存点 + run17t 六存点)

BOOST 是什么 (microduck_rl/scripts/decel_capture_gate.py): walk 复合体按 0.3 m/s 指令走 2.5 s, 松杆那一瞬间给前向速度再加 Δv
  (模拟更快的行走), 然后要么立即切 stand 槽、要么不切继续用 walk 复合体; 摔 = 倾角 >45° 持续 0.5 s。
  每格 = Δv 0.1 / 0.2 两档的摔% (每档 48 个 env, 分辨率 2.1% —— 与候选表里的"交接链摔"是同一个数, 这里按变体排开看)。原始行在 loop_probe_<存点>.json 的 boost_switch_fell。
CAP 是什么: 站立姿态起步 + 初始前向速度 v0 ∈ {0.2..0.5}, 全程零指令交给 stand 槽 (就是候选表里的"接手")。
"""
import json
import sys
from pathlib import Path

DF = Path(r"E:\duck_work\decel_fall")
VARS = ["base 训练口径", "舵机 kp ×2.0", "执行器延迟 6-12 步", "速度观测噪声 σ2.5", "速度观测有色噪声 σ4·τ150ms", "速度观测有色噪声 σ4·τ150ms + 舵机 kp ×1.3",
        "舵机 kp ×3.2", "指令延迟常数 12 步"]
SHORT = {"base 训练口径": "标称", "舵机 kp ×2.0": "kp×2", "执行器延迟 6-12 步": "延迟6-12", "速度观测噪声 σ2.5": "σ2.5",
         "速度观测有色噪声 σ4·τ150ms": "有色σ4", "速度观测有色噪声 σ4·τ150ms + 舵机 kp ×1.3": "有色σ4+kp1.3",
         "舵机 kp ×3.2": "kp×3.2", "指令延迟常数 12 步": "延迟12"}


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    stems = sys.argv[1].split(",") if len(sys.argv) > 1 else (
        ["在役", "r17q_750"] + ["r17s_%d" % i for i in (250, 500, 750, 1000, 1250, 1499)] + ["r17t_%d" % i for i in (250, 500, 750, 1000, 1250, 1499)])
    print("行驶后松杆 → 立即切 stand 槽 的摔%  (每格: Δv0.1 / Δv0.2; 每档 48 个 env, 分辨率 2.1%; 松杆实速约 0.18 / 0.27 m/s)")
    print("  %-9s %s" % ("存点", "  ".join("%-16s" % SHORT[v] for v in VARS)))
    for stem in stems:
        p = DF / ("loop_probe.json" if stem == "在役" else "loop_probe_%s.json" % stem)
        if not p.is_file():
            print("  %-9s (缺 %s)" % (stem, p.name))
            continue
        rows = {r["name"]: r for r in json.loads(p.read_text(encoding="utf-8"))["rows"]}
        cells = []
        for v in VARS:
            b = (rows.get(v) or {}).get("boost_switch_fell")
            cells.append("%s / %s" % tuple(("%.1f" % x).replace(".0", "") for x in b) if b and len(b) == 2 else "—")
        print("  %-9s %s" % (stem, "  ".join("%-16s" % c.strip() for c in cells)))
    print("\n同一组不切、继续用 walk 复合体的摔% (base 变体, 仅在役件测过):")
    p = DF / "loop_probe.json"
    if p.is_file():
        d = json.loads(p.read_text(encoding="utf-8"))
        for k in d:
            if "boost" in k.lower():
                print("  %s = %s" % (k, json.dumps(d[k], ensure_ascii=False)[:200]))


if __name__ == "__main__":
    main()
