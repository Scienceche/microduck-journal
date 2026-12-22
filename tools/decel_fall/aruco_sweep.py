#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""扫相机高度 (2026-12-22 写): 每个高度合成一段同样的视频、跑一遍 aruco_selftest.py --no-compare, 汇成一张表 —— 回答“真机验收时相机要架多高”。
只是量给大家看, 不设合格线 (每个高度自己那一行的“通过 / 不通过”是 aruco_selftest 按精度预算给的)。
用法: E:\duck_work\aruco_venv\Scripts\python.exe decel_fall\aruco_sweep.py [0.8 1.1 1.5 1.9]"""
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASE = HERE / "sessions" / "mocap_selftest"


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    heights = [float(a) for a in sys.argv[1:]] or [0.8, 1.1, 1.5, 1.9]
    rows = []
    for z in heights:
        tag = "cam_%.2f" % z
        r = subprocess.run([sys.executable, "-W", "error", str(HERE / "aruco_selftest.py"), "--cam-z", str(z), "--tag", tag, "--no-compare"],
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        if r.returncode not in (0, 1):
            print("相机高 %.2f m: 自测脚本出错 (退出码 %d)" % (z, r.returncode))
            print("\n".join((r.stdout + r.stderr).strip().split("\n")[-6:]))
        p = BASE / tag / "selftest.json"
        if not p.exists():
            print("相机高 %.2f m: 没有结果" % z)
            continue
        s = json.loads(p.read_text(encoding="utf-8"))
        t = s["track_true"]
        rows.append(dict(cam_z_m=z, elev_deg=t["elev_deg"], marker_px=t["marker_px"], n_ok=t["n_ok"], xy_rms_mm=t["xy_rms_mm"], xy_max_mm=t["xy_max_mm"],
                         pos_budget_mm=t["pos_budget_mm"], yaw_rms_deg=t["yaw_rms_deg"], yaw_max_deg=t["yaw_max_deg"], yaw_budget_deg=t["yaw_budget_deg"],
                         missed=t["missed_visible"], passed=s["passed"]["track"]))
    print("相机高   俯角   码在图上(px)   检到帧/300   位置 RMS / 最大 mm (预算)    朝向 RMS / 最大 ° (预算)    判定")
    for r in rows:
        print("%5.2f m  %4.0f°   %4.0f × %-4.0f      %3d       %5.1f / %-5.1f  (%.1f)        %.2f / %-5.2f  (%.2f)      %s%s" % (
            r["cam_z_m"], r["elev_deg"], r["marker_px"][0], r["marker_px"][1], r["n_ok"], r["xy_rms_mm"], r["xy_max_mm"], r["pos_budget_mm"],
            r["yaw_rms_deg"], r["yaw_max_deg"], r["yaw_budget_deg"], "通过" if r["passed"] else "不通过", ("  (漏检 %d 帧)" % r["missed"]) if r["missed"] else ""))
    (BASE / "sweep.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    print("已写出 %s" % (BASE / "sweep.json"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
