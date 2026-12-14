import gzip, json, sys
from pathlib import Path
import numpy as np
sys.stdout.reconfigure(encoding="utf-8")
RAW = Path(r"E:\duck_work\decel_fall\raw")
rows = []
for p in sorted(RAW.glob("ev_*fall*.json.gz")):
    d = json.loads(gzip.open(p, "rb").read().decode("utf-8"))
    fs = d["frames"]
    for i, f in enumerate(fs):
        t = f.get("tilt")
        if t is not None and t >= 30 and f.get("gx") is not None:
            rows.append((p.name[3:22], round(f["tilt"], 1), round(np.degrees(np.arcsin(np.clip(f["gx"], -1, 1))), 1), round(np.degrees(np.arcsin(np.clip(f["gy"], -1, 1))), 1), str(f.get("policy"))))
            break
print("摔倒方向 (倾角首次 ≥30° 那一帧): 事件 倾角 gx° gy° 策略")
for r in rows:
    print("  ", r)
gx = np.array([r[2] for r in rows]); gy = np.array([r[3] for r in rows])
print("中位 gx %.1f°  gy %.1f°  gx>0 的占比 %.0f%%" % (np.median(gx), np.median(gy), 100 * (gx > 0).mean()))
