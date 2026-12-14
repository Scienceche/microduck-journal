# -*- coding: utf-8 -*-
"""补丁(2026-12-14): 噪声维分两档 —— 白噪声 4 变体 = 真机口径, 有色 2 变体 = 余量压力测试。
依据(在役策略自身, 标称舵机): 白噪声 σ2.5 → 静站倾角中位 1.5°、交接链摔 0%、接手 0-6%(与真机 1.9°、158 次摔 11 次吻合);
      有色 σ4·τ150ms → 倾角中位 25.7°、链摔 89.6%、接手 92-98% —— 真机不可能处于这个条件(它站得很稳)。
      §6.6 "有色噪声是最像真机的扰动" 的判断由此否证。门槛数值不变(链摔 ≤5% / 接手 ≤10%), 只是把结论分成两档明说。
改动: ① stand_slot_verdict: probe_noise.pass_white(4/4) + 结论 PASS / PASS_WHITE(真机口径过、有色余量未过) / FAIL
      ② queue4_eval: 过门条件 = 环路主表 + 白噪声 4 变体(过门才跑回放/起身)。"""
from pathlib import Path
import time
stamp = time.strftime("%Y%m%d-%H%M%S")

p = Path(r"E:\duck_work\decel_fall\stand_slot_verdict.py")
s = p.read_text(encoding="utf-8")
p.with_name(p.name + ".bak-noise3-%s" % stamp).write_text(s, encoding="utf-8")
old = '''    "速度观测有色噪声 σ4·τ150ms", "速度观测有色噪声 σ4·τ150ms + 舵机 kp ×1.3",       # 2026-12-14: 4 → 6
]
'''
new = '''    "速度观测有色噪声 σ4·τ150ms", "速度观测有色噪声 σ4·τ150ms + 舵机 kp ×1.3",       # 2026-12-14: 4 → 6
]
# 两档(2026-12-14): 前 4 个白噪声 = 真机口径(在役策略在 σ2.5 下静站倾角 1.5°、链摔 0%, 与真机吻合);
# 后 2 个有色 = 余量压力测试(在役策略在 σ4·τ150ms 下倾角中位 25.7°、链摔 89.6% —— 真机不可能处于这个条件)。
NOISE_VARIANTS_WHITE = NOISE_VARIANTS[:4]
'''
assert s.count(old) == 1
s = s.replace(old, new)
old = '''                                    complete=len(pn) == len(NOISE_VARIANTS))
'''
new = '''                                    complete=len(pn) == len(NOISE_VARIANTS))
            white = [x for x in NOISE_VARIANTS_WHITE if x in pn]
            v["probe_noise"]["pass_white"] = bool(len(white) == len(NOISE_VARIANTS_WHITE)
                                                  and max(max(pn[x]["chain_fell"]) for x in white) <= GATES["loop_chain_max_pct"]
                                                  and max(max(pn[x]["cap_fell"]) for x in white) <= GATES["loop_cap_max_pct"])
'''
assert s.count(old) == 1
s = s.replace(old, new)
old = '''    noise_ok = bool(v.get("probe_noise", {}).get("pass_")) if v.get("probe_noise") else None   # None = 没跑噪声维
    if v.get("probe") and v.get("replay") and g and len(g) == len(GETUP_CONDS):
        verdict = "PASS" if (v["probe"].get("pass") and v["replay"].get("pass_")
                             and all(x.get("pass_") for x in g.values()) and noise_ok is not False) else "FAIL"
'''
new = '''    noise_ok = bool(v.get("probe_noise", {}).get("pass_")) if v.get("probe_noise") else None          # 6/6 严格口径; None = 没跑噪声维
    white_ok = bool(v.get("probe_noise", {}).get("pass_white")) if v.get("probe_noise") else None     # 4/4 真机口径
    if v.get("probe") and v.get("replay") and g and len(g) == len(GETUP_CONDS):
        core = bool(v["probe"].get("pass") and v["replay"].get("pass_") and all(x.get("pass_") for x in g.values()))
        if core and noise_ok:
            verdict = "PASS"                 # 三门 + 噪声维 6/6
        elif core and white_ok:
            verdict = "PASS_WHITE"           # 三门 + 白噪声 4/4 过; 有色噪声余量未过 —— 上机前要明说
        else:
            verdict = "FAIL"
'''
assert s.count(old) == 1
s = s.replace(old, new)
old = '''            p.get("cap_max_pct"), GATES["loop_cap_max_pct"], p.get("chatter_max"), "过" if p.get("pass_") else "未过/未齐"))
'''
new = '''            p.get("cap_max_pct"), GATES["loop_cap_max_pct"], p.get("chatter_max"), "过" if p.get("pass_") else "未过/未齐"))
        print("  环路·噪声维·真机口径(白噪声 4 变体) → %s" % ("过" if p.get("pass_white") else "未过/未齐"))
'''
assert s.count(old) == 1
s = s.replace(old, new)
p.write_text(s, encoding="utf-8")
print("stand_slot_verdict.py patched")

p = Path(r"E:\duck_work\decel_fall\queue4_eval.py")
s = p.read_text(encoding="utf-8")
p.with_name(p.name + ".bak-noise3-%s" % stamp).write_text(s, encoding="utf-8")
old = '''    return bool(p.get("pass")), bool(n.get("pass_"))
'''
new = '''    return bool(p.get("pass")), bool(n.get("pass_white"))      # 噪声维按真机口径(白噪声 4 变体)过门; 有色 2 变体是余量, 写进结论
'''
assert s.count(old) == 1
s = s.replace(old, new)
old = '''    log("%s probe rc=%d | 环路 %d/7 链摔max %s 接手max %s → %s | 噪声维 %d/6 链摔max %s 接手max %s 抖动max %s → %s" % (
        stem, rc, p.get("n_variants", 0), mx(p.get("rows"), "chain_fell"), mx(p.get("rows"), "cap_fell"), "过" if main_ok else "未过",
        n.get("n_variants", 0), mx(n.get("rows"), "chain_fell"), mx(n.get("rows"), "cap_fell"), n.get("chatter_max"), "过" if noise_ok else "未过"))
'''
new = '''    wn = {k: r for k, r in (n.get("rows") or {}).items() if "有色" not in k}
    log("%s probe rc=%d | 环路 %d/7 链摔max %s 接手max %s → %s | 噪声维 %d/6 白噪声(真机口径) 链摔max %s 接手max %s → %s | 全 6 变体 链摔max %s 接手max %s 抖动max %s" % (
        stem, rc, p.get("n_variants", 0), mx(p.get("rows"), "chain_fell"), mx(p.get("rows"), "cap_fell"), "过" if main_ok else "未过",
        n.get("n_variants", 0), mx(wn, "chain_fell"), mx(wn, "cap_fell"), "过" if noise_ok else "未过",
        mx(n.get("rows"), "chain_fell"), mx(n.get("rows"), "cap_fell"), n.get("chatter_max")))
'''
assert s.count(old) == 1
s = s.replace(old, new)
# 顺序: r17q 优先(主候选), r17m 作对照
old = s[s.index("ORDER = [("):s.index("ENV = {")]
new = '''ORDER = [("r17q", 250), ("r17m", 500), ("r17q", 500), ("r17m", 750), ("r17q", 750), ("r17m", 1000), ("r17q", 1000),
         ("r17m", 1250), ("r17q", 1250), ("r17m", 1500), ("r17q", 1500), ("r17m", 1750), ("r17q", 1750), ("r17m", 2000),
         ("r17q", 2000), ("r17m", 2250), ("r17q", 2250), ("r17m", 2500), ("r17q", 2500), ("r17m", 2750), ("r17q", 2750),
         ("r17m", 3000), ("r17q", 3000), ("r17k", 500), ("r17k", 750), ("r17k", 1000)]
'''
s = s.replace(old, new)
p.write_text(s, encoding="utf-8")
print("queue4_eval.py patched")
