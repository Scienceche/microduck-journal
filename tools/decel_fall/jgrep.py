import re, sys
from pathlib import Path
sys.stdout.reconfigure(encoding="utf-8")
root = Path(r"E:\c1349\复刻microduck\microduck-journal\docs")
pat = re.compile(sys.argv[1])
skip = sys.argv[2] if len(sys.argv) > 2 else None
mx = int(sys.argv[3]) if len(sys.argv) > 3 else 30
n = 0
for p in sorted(root.glob("*.md")):
    if skip and skip in p.name:
        continue
    for i, l in enumerate(p.read_text(encoding="utf-8", errors="replace").split("\n"), 1):
        m = pat.search(l)
        if m:
            a = max(0, m.start() - 110)
            print("%s:%d: …%s" % (p.name[5:16], i, l[a:m.end() + 170]))
            n += 1
            if n >= mx:
                sys.exit()
