import sys
from pathlib import Path
sys.stdout.reconfigure(encoding="utf-8")
s = Path(sys.argv[1]).read_text(encoding="utf-8")
for a, b in (("<!-- Q3-TABLE-START -->", "<!-- Q3-TABLE-END -->"), ("<!-- NOISE-TABLE-START -->", "<!-- NOISE-TABLE-END -->")):
    if a in s:
        i, j = s.index(a), s.index(b) + len(b)
        t = s[i:j]
        print(t if len(sys.argv) < 3 else "\n".join(l[:int(sys.argv[2])] for l in t.split("\n")))
        print()
    else:
        print("MISSING", a)
