# -*- coding: utf-8 -*-
"""补丁修正(2026-12-14): 主表完整性判定原来用 len(pr)==len(PROBE_VARIANTS); 加了噪声变体后 pr 有 11 项, 会把主表误判为"未齐/未过"。
改为按 PROBE_VARIANTS 里实际到齐的项数判。"""
from pathlib import Path
p = Path(r"E:\duck_work\decel_fall\stand_slot_verdict.py")
s = p.read_text(encoding="utf-8")
old = '''            v["probe"]["pass"] = bool(len(pr) == len(PROBE_VARIANTS) and v["probe"]["chain_max_pct"] <= GATES["loop_chain_max_pct"]
                                      and v["probe"]["cap_max_pct"] <= GATES["loop_cap_max_pct"])
            v["probe"]["complete"] = len(pr) == len(PROBE_VARIANTS)
'''
new = '''            v["probe"]["pass"] = bool(len(have) == len(PROBE_VARIANTS) and v["probe"]["chain_max_pct"] <= GATES["loop_chain_max_pct"]
                                      and v["probe"]["cap_max_pct"] <= GATES["loop_cap_max_pct"])
            v["probe"]["complete"] = len(have) == len(PROBE_VARIANTS)
'''
assert s.count(old) == 1
s = s.replace(old, new)
p.write_text(s, encoding="utf-8")
print("patched")
