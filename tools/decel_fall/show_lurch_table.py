#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""只读 (2026-12-14 18:17): 全部候选的"栽一下"比例横向表 (handover_tilt_trace.py 的 screen_* 结果) + 实测范围内环路 + 起身, 一页看全。

主指标 (§8.20): 交接态起步 1.5 s 内最大倾角 >30° / >45° 的比例。真机 104 次松杆里超过 30° 的 13 次全摔 —— 所以这一列才是"上机会不会摔"的离线估计,
  仿真判摔率 (要 45° 持续 0.5 s) 会把"迈一大步、栽过去再拉回来"算成没摔。
三种噪声: 无额外 / 有色 σ4·τ150ms (真机静站抖动的标定条件) / 白噪声 σ2.5。取数: handover_tilt_trace_screen_<tag>.json (没有的格子写 —)。
用法: python show_lurch_table.py
"""
import json
import sys
from pathlib import Path

DF = Path(r"E:\duck_work\decel_fall")
VD = DF / "verdicts"
CONDS = [("base", "无额外噪声"), ("col4", "有色σ4"), ("w25", "白σ2.5")]
ORDER = ["deployed", "r17k_250", "r17k_500", "r17m_250", "r17m_500", "r17n_500", "r17q_250", "r17q_500", "r17q_750", "r17q_1000",
         "r17r_250", "r17r_500"] + ["r17s_%d" % i for i in (250, 500, 750, 1000, 1250, 1499)] + ["r17t_%d" % i for i in (250, 500, 750, 1000, 1250, 1499)]
INSIDE = [("probe", "base 训练口径"), ("probe", "舵机 kp ×2.0"), ("probe", "执行器延迟 6-12 步"), ("probe_noise", "速度观测噪声 σ2.5")]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    data = {}
    for tag, _ in CONDS:
        p = DF / ("handover_tilt_trace_screen_%s.json" % tag)
        if p.is_file():
            data[tag] = json.loads(p.read_text(encoding="utf-8"))["nets"]
    # 2026-12-14 18:32: run17u / run17v 的存点 (队列 5) —— 结果在 handover_tilt_trace_q5_<存点>_<tag>.json, 名单以 q5_table.json 的键为准
    q5p = DF / "q5_table.json"
    if q5p.is_file():
        for stem in sorted(json.loads(q5p.read_text(encoding="utf-8")), key=lambda s: (s.split("_")[0], int(s.split("_")[1]))):
            if stem in ORDER:
                continue
            hit = False
            for tag, _ in CONDS:
                p = DF / ("handover_tilt_trace_q5_%s_%s.json" % (stem, tag))
                d = json.loads(p.read_text(encoding="utf-8"))["nets"].get(stem) if p.is_file() else None
                if d:
                    data.setdefault(tag, {})[stem] = d
                    hit = True
            if hit:
                ORDER.append(stem)
    print("交接后“栽一下”的比例 (交接态起步 1.5 s 内最大倾角 >30° / >45°; 每格 = 无额外噪声 | 有色σ4 | 白σ2.5); 括号里是仿真判摔率 (无额外噪声)")
    print("  %-9s | %-44s | %-44s | %-22s | %-16s | %s" % ("存点", ">30°", ">45°", "最大倾角 p50 / p90 (无额外)", "环路 链摔/接手 最大", "起身标称 最低"))
    rows = []
    for stem in ORDER:
        if not any(stem in data[t] for t in data):
            continue
        cells = {t: data.get(t, {}).get(stem) for t, _ in CONDS}
        fmt = lambda key: " | ".join(("%5.1f%%" % cells[t][key]) if cells.get(t) else "   — " for t, _ in CONDS)  # noqa: E731
        b = cells.get("base") or {}
        mx = ("%.0f° / %.0f°" % (b["max_tilt"][1], b["max_tilt"][2])) if b else "—"
        vp = VD / ("verdict_%s.json" % stem)
        loop = "—"
        if vp.is_file():
            v = json.loads(vp.read_text(encoding="utf-8"))
            ch, cp = [], []
            for sec, name in INSIDE:
                r = ((v.get(sec) or {}).get("rows") or {}).get(name)
                if r and "chain_fell" in r:
                    ch.append(max(r["chain_fell"]))
                    cp.append(max(r["cap_fell"]))
            loop = ("%.1f / %.1f (%d/4)" % (max(ch), max(cp), len(ch))) if ch else "—"
            gu = v.get("getup") or {}
            g = gu.get("nominal") or {}
            gum = ("%.0f%%" % min(g["getup_success_pct"].values())) if g else "—"
        else:
            gum = "—"
        print("  %-9s | %-44s | %-44s | %-22s | %-16s | %s" % ("在役件" if stem == "deployed" else stem, fmt("over30_pct"), fmt("over45_pct"), mx, loop, gum))
        rows.append(dict(stem=stem, over30={t: (cells[t]["over30_pct"] if cells.get(t) else None) for t, _ in CONDS},
                         over45={t: (cells[t]["over45_pct"] if cells.get(t) else None) for t, _ in CONDS}, fell={t: (cells[t]["fell_pct"] if cells.get(t) else None) for t, _ in CONDS}))
    (DF / "lurch_table.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
