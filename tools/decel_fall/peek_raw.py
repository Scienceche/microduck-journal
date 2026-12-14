import gzip, json, sys, collections
from pathlib import Path
import numpy as np
sys.stdout.reconfigure(encoding="utf-8")
RAW = Path(r"E:\duck_work\decel_fall\raw")
ps = sorted(RAW.glob("ev_*.json.gz"))
print("events", len(ps))
kinds = collections.Counter(p.name.split("_")[-1].replace(".json.gz", "") for p in ps)
print("kinds", dict(kinds))
d = json.loads(gzip.open(ps[0], "rb").read().decode("utf-8"))
print("top keys", list(d.keys()))
for k, v in d.items():
    if k != "frames":
        print("  ", k, "=", json.dumps(v, ensure_ascii=False)[:300])
fs = d["frames"]
print("frames", len(fs))
kc = collections.Counter()
for f in fs:
    for k in f:
        kc[k] += 1
print("frame key counts", dict(kc))
dk = collections.Counter()
for f in fs:
    if isinstance(f.get("d"), dict):
        for k in f["d"]:
            dk[k] += 1
print("d.* key counts", dict(dk))
for i in (0, 1, 2, len(fs) // 2):
    f = dict(fs[i])
    print("--- frame", i, json.dumps(f, ensure_ascii=False)[:1500])
# versions / time range
import re
vers = collections.Counter(d.get("ver", d.get("v", "?")) for d in (json.loads(gzip.open(p, "rb").read().decode("utf-8")) for p in ps))
print("versions", dict(vers))
print("name range", ps[0].name, ps[-1].name)
