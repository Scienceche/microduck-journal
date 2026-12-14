# -*- coding: utf-8 -*-
"""补丁修正(2026-12-14): ① verdict 主表变体数只数主表 7 个(混入噪声行后显示 8/7); ② 日志候选表缺失值显示 — 而不是 None。"""
from pathlib import Path
import time
stamp = time.strftime("%Y%m%d-%H%M%S")
p = Path(r"E:\duck_work\decel_fall\stand_slot_verdict.py")
s = p.read_text(encoding="utf-8")
p.with_name(p.name + ".bak-fix4-%s" % stamp).write_text(s, encoding="utf-8")
old = '        v["probe"] = dict(file=str(pj), n_variants=len(pr), rows=pr)\n'
new = '        v["probe"] = dict(file=str(pj), n_variants=len([x for x in PROBE_VARIANTS if x in pr]), rows=pr)\n'
assert s.count(old) == 1
s = s.replace(old, new)
p.write_text(s, encoding="utf-8")

p = Path(r"E:\duck_work\decel_fall\patch_journal_sec8.py")
s = p.read_text(encoding="utf-8")
old = '''        out.append("| %s | %d/7 | %s%% | %s%% | %s | %d/4 | %s%% / %s%% | %s | %s / %s | %s |" % (
            tag + ("" if tag == "deployed" else "@" + p.stem.split("_")[-1]), pr.get("n_variants", 0), pr.get("chain_max_pct"), pr.get("cap_max_pct"),
            pr.get("chatter_max"), pn.get("n_variants", 0), pn.get("chain_max_pct"), pn.get("cap_max_pct"),
            rp.get("max_decel_pct"), gu("nominal"), gu("kp2_lag12"), v.get("verdict")))
'''
new = '''        nz = lambda x: "—" if x is None else x
        out.append("| %s | %d/7 | %s%% | %s%% | %s | %d/4 | %s%% / %s%% | %s%% | %s / %s | %s |" % (
            tag + ("" if tag == "deployed" else "@" + p.stem.split("_")[-1]), pr.get("n_variants", 0), nz(pr.get("chain_max_pct")), nz(pr.get("cap_max_pct")),
            nz(pr.get("chatter_max")), pn.get("n_variants", 0), nz(pn.get("chain_max_pct")), nz(pn.get("cap_max_pct")),
            nz(rp.get("max_decel_pct")), gu("nominal"), gu("kp2_lag12"), v.get("verdict")))
'''
assert s.count(old) == 1
s = s.replace(old, new)
p.write_text(s, encoding="utf-8")
print("patched")
