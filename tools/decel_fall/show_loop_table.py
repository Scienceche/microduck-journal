#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""只读: 环路维 (7 变体) 与 噪声维 (6 变体) 的 "链摔% / 接手摔%" 横向表 —— 每列一个策略, 行是变体。用法: python show_loop_table.py [策略,...]
取数: decel_fall/verdicts/verdict_<存点>.json 的 probe / probe_noise 两节 (在役件 = verdict_deployed.json);
每格 = 两档起始速度的 链摔% / 接手摔% (各自两档, 用 / 分隔)。loop_probe*.json 的原始行是另一套字段 (av / cap_fell / boost_switch_fell), 不直接用。
"""
import json
import sys
from pathlib import Path

DF = Path(r"E:\duck_work\decel_fall")
LOOP = ["base 训练口径", "舵机 kp ×2.0", "舵机 kp ×3.2", "执行器延迟 6-12 步", "指令延迟常数 12 步", "舵机 kp ×2.0 + 延迟常数 12", "舵机 kp ×3.2 + 延迟常数 12"]
NOISE = ["速度观测噪声 σ2.5", "速度观测噪声 σ2.5 + 舵机 kp ×1.3", "速度观测噪声 σ2.5 + 舵机 kp ×2.0", "速度观测噪声 σ2.5 + 延迟常数 12",
         "速度观测有色噪声 σ4·τ150ms", "速度观测有色噪声 σ4·τ150ms + 舵机 kp ×1.3"]
REAL = {"base 训练口径": "✓", "舵机 kp ×2.0": "≈上限", "执行器延迟 6-12 步": "≈上限", "速度观测噪声 σ2.5": "✓"}   # 走线真机: 增益 ≲1.6×、延迟 ≲6 步


def cells(r):
    if "chain_fell" not in r:
        return "(旧口径)"
    fmt = lambda xs: "/".join("%.1f" % x for x in xs)  # noqa: E731
    return "%s | %s" % (fmt(r["chain_fell"]), fmt(r["cap_fell"]))


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    stems = sys.argv[1].split(",") if len(sys.argv) > 1 else ["在役", "r17s_250", "r17s_500", "r17n_500", "r17q_750", "r17r_500"]
    tab = {}
    for stem in stems:
        p = DF / "verdicts" / ("verdict_%s.json" % ("deployed" if stem == "在役" else stem))
        if not p.is_file():
            print("缺 %s" % p.name)
            continue
        v = json.loads(p.read_text(encoding="utf-8"))
        for sec, allowed in (("probe", LOOP), ("probe_noise", NOISE)):
            # 2026-12-14 10:56: verdict 的 probe.rows 里其实 13 行都有 (summarize 把整份 loop_probe JSON 原样放进去了); 作废噪声维时只删了 probe_noise 一节,
            # probe.rows 里被污染的 6 行噪声还留着, 等队列重测后 summarize 才会刷新。所以这里只从各自的节里取各自的名字。
            for name, r in ((v.get(sec) or {}).get("rows") or {}).items():
                if name in allowed and "chain_fell" in r:
                    tab.setdefault(name, {})[stem] = cells(r)
    for title, names in (("环路维", LOOP), ("噪声维", NOISE)):
        print("\n%s  (每格: 链摔%% 两档 | 接手摔%% 两档; 第 4 列 = 是否在实测到的真机范围内)" % title)
        print("  %-40s" % "变体" + "".join("%-26s" % s for s in stems) + "真机范围")
        for n in names:
            print("  %-40s" % n + "".join("%-26s" % tab.get(n, {}).get(s, "—") for s in stems) + REAL.get(n, "超出"))


if __name__ == "__main__":
    main()
