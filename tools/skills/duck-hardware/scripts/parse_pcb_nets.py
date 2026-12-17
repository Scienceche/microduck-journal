# 反查网络：列出指定网络上所有 pad。用法: python parse_pcb_nets.py <pcb> <net编号|net名> ...
import re
import sys

PCB = sys.argv[1]
want = set(sys.argv[2:])
text = open(PCB, encoding="utf-8").read()

starts = [m.start() for m in re.finditer(r"\n\t\(footprint ", text)]
blocks = []
for i, s in enumerate(starts):
    e = starts[i + 1] if i + 1 < len(starts) else len(text)
    blocks.append(text[s:e])

# pad 块内的 (net K "NAME") 出现在 pad 描述内；逐 footprint 找
hits = {}
for b in blocks:
    rm = re.search(r'\(property "Reference" "([^"]*)"', b)
    if not rm:
        continue
    ref = rm.group(1)
    for pm in re.finditer(r'\(pad "([^"]*)"[^\n]*\n(.*?)\n\t\t\)', b, re.S):
        pad, body = pm.group(1), pm.group(2)
        nm = re.search(r'\(net (\d+) "([^"]*)"\)', body)
        if not nm:
            continue
        num, name = nm.group(1), nm.group(2)
        if num in want or name in want:
            hits.setdefault((num, name), []).append(f"{ref}.{pad}")

for (num, name), pads in sorted(hits.items(), key=lambda kv: int(kv[0][0])):
    print(f"net {num}  {name}")
    for p in pads:
        print(f"   {p}")
