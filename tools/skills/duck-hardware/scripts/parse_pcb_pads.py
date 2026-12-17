# 解析 elec_RPI_Robot_HAT.kicad_pcb：列出指定元件每个 pad 连接的网络
# 用法: python parse_pcb_pads.py <pcb文件> <参考设计器1> [参考设计器2 ...]
import re
import sys

PCB = sys.argv[1]
refs = sys.argv[2:]

text = open(PCB, encoding="utf-8").read()

# 每个 footprint 块从 "(footprint" 开始到下一个 "(footprint" 或文件尾
starts = [m.start() for m in re.finditer(r"\n\t\(footprint ", text)]
blocks = []
for i, s in enumerate(starts):
    e = starts[i + 1] if i + 1 < len(starts) else len(text)
    blocks.append(text[s:e])

for ref in refs:
    hit = False
    for b in blocks:
        m = re.search(r'\(property "Reference" "%s"' % re.escape(ref), b)
        if not m:
            continue
        hit = True
        fp_name = re.search(r'\(footprint "([^"]+)"', b)
        print(f"=== {ref}  footprint: {fp_name.group(1) if fp_name else '?'} ===")
        # pad 块: (pad "N" ... (net K "NAME") ...)
        for pm in re.finditer(
            r'\(pad "([^"]*)" ([^\n]*)\n(?:.*?\n)*?\s*\(net (\d+) "([^"]*)"\)?',
            b,
        ):
            pad, netnum, netname = pm.group(1), pm.group(3), pm.group(4)
            print(f"  pad {pad:4s} -> net {netnum:3s} {netname}")
        # 无网络的 pad 也要列出来（含机械孔）
        pads_all = re.findall(r'\(pad "([^"]*)"', b)
        nets = {pm.group(1) for pm in re.finditer(r'\(pad "([^"]*)" [^\n]*\n(?:.*?\n)*?\s*\(net', b)}
        if not nets:
            print("  (没有任何带网络的 pad)")
        break
    if not hit:
        print(f"=== {ref}: 未找到 ===")
