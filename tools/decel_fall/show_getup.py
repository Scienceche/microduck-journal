#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""只读: 打印起身电池结果 (eval_getup.py 的 JSON) —— 两档 × 五种起始姿态 的起身成功率 / 结束站立率 / 中位起身时间。用法: python show_getup.py <存点> [...]
存点名 → decel_fall/verdicts/getup_<run 目录前 19 字符>_<ckpt>_<条件>.json 里最新的那一份 (同一存点可能来自不同 run 目录时取最新)。
"""
import json
import sys
from pathlib import Path

VD = Path(r"E:\duck_work\decel_fall\verdicts")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    for stem in sys.argv[1:]:
        it = stem.split("_")[-1]
        files = sorted(VD.glob("getup_*_model_%s_*.json" % it), key=lambda p: p.stat().st_mtime)
        # 同一迭代号可能对应多条线的存点 (r17q_750 / r17s_750 …): 只留 run 目录与 verdict 里记录的 ckpt 一致的
        vp = VD / ("verdict_%s.json" % stem)
        want = ""
        if vp.is_file():
            for cond, x in ((json.loads(vp.read_text(encoding="utf-8")).get("getup")) or {}).items():
                want = want or str(x.get("file") or "")
        rows = []
        for p in files:
            try:
                j = json.loads(p.read_text(encoding="utf-8"))
            except Exception:
                continue
            rows.append((p, j))
        if want:
            wn = Path(want).name.rsplit("_", 1)[0]
            rows = [r for r in rows if r[0].name.rsplit("_", 1)[0] == wn] or rows
        if not rows:
            print("%s: 没有起身结果" % stem)
            continue
        print("===== %s" % stem)
        for p, j in rows:
            res = j.get("results") or []
            ok = all((r.get("success_pct") or 0) >= 70.0 for r in res) and res
            print("  [%s] %s  起身成功率 %s  结束站立 %s  中位起身 %s  → %s" % (
                p.name.rsplit("_", 1)[-1].replace(".json", ""), j.get("time"),
                " / ".join("%s %.0f%%" % (r.get("batch"), r.get("success_pct") or 0) for r in res),
                " / ".join("%.0f" % (r.get("end_standing_pct") or 0) for r in res),
                " / ".join("%.1fs" % (r.get("median_rise_s") or 0) for r in res),
                "过 (≥70%)" if ok else "未过"))


if __name__ == "__main__":
    main()
