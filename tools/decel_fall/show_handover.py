# -*- coding: utf-8 -*-
"""只读: 打印 handover_gate_seed*.json (松杆交接链仿真: 立即切 / 延时切 / 停稳再切 / 不切) 的结果。"""
import json
import sys
from pathlib import Path
p = Path(sys.argv[1] if len(sys.argv) > 1 else r"E:\duck_work\decel_fall\handover_gate_seed1.json")
d = json.loads(p.read_text(encoding="utf-8"))
lines = ["seed=%s n_per=%s drive=%ss watch=%ss" % (d.get("seed"), d.get("n_per"), d.get("drive_s"), d.get("watch_s"))]
for r in d["results"]:
    lines.append("%-34s vx=%.2f 摔 %5.1f%% 倾角p50 %5.1f 停稳 %s s (未停 %4.1f%%) 滑行 %s m 松杆实速 %.2f" % (
        r["variant"], r["vx_cmd"], r["fell_pct"], r["max_tilt_p50"], r["stop_s_p50"], r["never_stopped_pct"], r["coast_m_p50"], r["vx_at_release_p50"]))
Path(r"E:\duck_work\decel_fall\show_handover.out.txt").write_text("\n".join(lines), encoding="utf-8")
print("ok")
