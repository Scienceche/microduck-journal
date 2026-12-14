import json, sys
from pathlib import Path
sys.stdout.reconfigure(encoding="utf-8")
for stem in sys.argv[1:]:
    p = Path(r"E:\duck_work\decel_fall\verdicts") / ("verdict_%s.json" % stem)
    d = json.loads(p.read_text(encoding="utf-8"))
    print("=====", stem, {k: d[k] for k in d if not isinstance(d[k], (list, dict))})
    for k, v in d.items():
        if isinstance(v, dict):
            print(" [%s]" % k)
            for kk, vv in v.items():
                s = json.dumps(vv, ensure_ascii=False)
                print("   %-34s %s" % (kk, s[:260]))
        elif isinstance(v, list):
            print(" [%s] len=%d" % (k, len(v)))
            for it in v[:40]:
                s = json.dumps(it, ensure_ascii=False)
                print("   " + s[:300])
