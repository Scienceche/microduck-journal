# -*- coding: utf-8 -*-
"""补丁(2026-12-14): ① loop_probe.py 加"速度观测白噪声"变体; ② stand_slot_verdict.py 加噪声维门槛表。
依据: spec_probe 仿真谱 —— 在役策略标称下共振线 5.00Hz, 真机 6.11Hz; 对得上的是 舵机 kp ×1.3 + 速度观测噪声 2.5 rad/s
      (线 6.04Hz, q std 0.038 vs 真机 0.041)。训练噪声只有 ±0.25 rad/s, HD1910 速度寄存器 0.077 rad/s/计数, 真机噪声未知但可能大一个量级。
      候选若只在无噪声口径下过环路门, 对真机是乐观的。"""
from pathlib import Path
import time
stamp = time.strftime("%Y%m%d-%H%M%S")

# ---------- ① loop_probe.py ----------
p = Path(r"E:\duck_work\decel_fall\loop_probe.py")
s = p.read_text(encoding="utf-8")
bak = p.with_name(p.name + ".bak-noise-%s" % stamp)
bak.write_text(s, encoding="utf-8")

old = '''    cg.OPT.update(jv=0.0, av=0.0, alpha=None, carry=True, ou_tau=0.0, prop=0.0)
    ids = torch.arange(n, device=DEV)
'''
new = '''    cg.OPT.update(jv=JV[0], av=0.0, alpha=None, carry=True, ou_tau=0.0, prop=0.0)     # JV: 速度观测白噪声 std (2026-12-14)
    ids = torch.arange(n, device=DEV)
'''
assert s.count(old) == 1
s = s.replace(old, new)

old = '''def gate(seed=1, n_per=48, tag="lp"):
    cg.OPT.update(jv=0.0, av=0.0, alpha=None, carry=True, ou_tau=0.0, prop=0.0)
'''
new = '''def gate(seed=1, n_per=48, tag="lp"):
    cg.OPT.update(jv=JV[0], av=0.0, alpha=None, carry=True, ou_tau=0.0, prop=0.0)
'''
assert s.count(old) == 1
s = s.replace(old, new)

old = '''STEM = ["deployed"]
'''
new = '''STEM = ["deployed"]
JV = [0.0]      # 速度观测白噪声 std(rad/s), 变体参数 jv 设置; 训练自带噪声是 ±0.25 均匀
'''
assert s.count(old) == 1
s = s.replace(old, new)

old = '''    ("干摩擦 ×0.1", dict(fric=0.1)),
]
'''
new = '''    ("干摩擦 ×0.1", dict(fric=0.1)),
    # 2026-12-14 追加: 速度观测噪声维(见 patch_noise_axis.py 依据)。真机静站抖动 ≈ 标称 + σ2.5; 候选要在同样激励下也不摔。
    ("速度观测噪声 σ2.5", dict(jv=2.5)),
    ("速度观测噪声 σ2.5 + 舵机 kp ×1.3", dict(jv=2.5, kp=1.3)),
    ("速度观测噪声 σ2.5 + 舵机 kp ×2.0", dict(jv=2.5, kp=2.0)),
    ("速度观测噪声 σ2.5 + 延迟常数 12", dict(jv=2.5, act_lag=(12, 12))),
]
NOISE_NAMES = [n for n, v in VARIANTS if "jv" in v]
'''
assert s.count(old) == 1
s = s.replace(old, new)

old = '''        VSCALE[0] = v.get("vscale", 1.0)
        c = chatter()
'''
new = '''        VSCALE[0] = v.get("vscale", 1.0)
        JV[0] = v.get("jv", 0.0)
        c = chatter()
'''
assert s.count(old) == 1
s = s.replace(old, new)
p.write_text(s, encoding="utf-8")
print("loop_probe.py patched")

# ---------- ② stand_slot_verdict.py ----------
p = Path(r"E:\duck_work\decel_fall\stand_slot_verdict.py")
s = p.read_text(encoding="utf-8")
bak = p.with_name(p.name + ".bak-noise-%s" % stamp)
bak.write_text(s, encoding="utf-8")

old = '''GATES = dict(loop_chain_max_pct=5.0, loop_cap_max_pct=10.0, replay_fall_max_pct=15.0,
             getup_min_pct=70.0, stand_end_min_pct=90.0)
'''
new = '''# 2026-12-14 追加: 速度观测噪声维(真机静站抖动 ≈ 标称 + σ2.5 rad/s, 见 patch_noise_axis.py)。单独一张表, 门槛同环路。
NOISE_VARIANTS = [
    "速度观测噪声 σ2.5", "速度观测噪声 σ2.5 + 舵机 kp ×1.3", "速度观测噪声 σ2.5 + 舵机 kp ×2.0", "速度观测噪声 σ2.5 + 延迟常数 12",
]
GATES = dict(loop_chain_max_pct=5.0, loop_cap_max_pct=10.0, replay_fall_max_pct=15.0,
             getup_min_pct=70.0, stand_end_min_pct=90.0)
'''
assert s.count(old) == 1
s = s.replace(old, new)

old = '''    arg.append(",".join("=" + v for v in PROBE_VARIANTS))
'''
new = '''    arg.append(",".join("=" + v for v in PROBE_VARIANTS + NOISE_VARIANTS))
'''
assert s.count(old) == 1
s = s.replace(old, new)

old = '''        have = [x for x in PROBE_VARIANTS if x in pr]
'''
new = '''        # 噪声维单独一张表(2026-12-14)
        pn = {vn: pr[vn] for vn in NOISE_VARIANTS if vn in pr}
        if pn:
            have_n = [x for x in NOISE_VARIANTS if x in pn]
            v["probe_noise"] = dict(n_variants=len(pn), rows=pn,
                                    chain_max_pct=max(max(pn[x]["chain_fell"]) for x in have_n),
                                    cap_max_pct=max(max(pn[x]["cap_fell"]) for x in have_n),
                                    chatter_max=max(max(pn[x]["chatter_dstd"]) for x in have_n),
                                    pass_=bool(len(pn) == len(NOISE_VARIANTS) and max(max(pn[x]["chain_fell"]) for x in have_n) <= GATES["loop_chain_max_pct"]
                                               and max(max(pn[x]["cap_fell"]) for x in have_n) <= GATES["loop_cap_max_pct"]),
                                    complete=len(pn) == len(NOISE_VARIANTS))
        have = [x for x in PROBE_VARIANTS if x in pr]
'''
assert s.count(old) == 1
s = s.replace(old, new)

old = '''    verdict = "INCOMPLETE"
    if v.get("probe") and v.get("replay") and g and len(g) == len(GETUP_CONDS):
        verdict = "PASS" if (v["probe"].get("pass") and v["replay"].get("pass_")
                             and all(x.get("pass_") for x in g.values())) else "FAIL"
'''
new = '''    verdict = "INCOMPLETE"
    noise_ok = bool(v.get("probe_noise", {}).get("pass_")) if v.get("probe_noise") else None   # None = 没跑噪声维
    if v.get("probe") and v.get("replay") and g and len(g) == len(GETUP_CONDS):
        verdict = "PASS" if (v["probe"].get("pass") and v["replay"].get("pass_")
                             and all(x.get("pass_") for x in g.values()) and noise_ok is not False) else "FAIL"
'''
assert s.count(old) == 1
s = s.replace(old, new)

old = '''    if v.get("replay"):
        r = v["replay"]
        print("  回放(增益×2+延迟12): 真机减速摔交接→仿真摔 %s%% (门槛 ≤%g) → %s" % (
'''
new = '''    if v.get("probe_noise"):
        p = v["probe_noise"]
        print("  环路·噪声维: %d/%d 变体 | 交接链摔最大 %s%% (≤%g) | 接手摔最大 %s%% (≤%g) | 静站抖动最大 %s → %s" % (
            p["n_variants"], len(NOISE_VARIANTS), p.get("chain_max_pct"), GATES["loop_chain_max_pct"],
            p.get("cap_max_pct"), GATES["loop_cap_max_pct"], p.get("chatter_max"), "过" if p.get("pass_") else "未过/未齐"))
    if v.get("replay"):
        r = v["replay"]
        print("  回放(增益×2+延迟12): 真机减速摔交接→仿真摔 %s%% (门槛 ≤%g) → %s" % (
'''
assert s.count(old) == 1
s = s.replace(old, new)
p.write_text(s, encoding="utf-8")
print("stand_slot_verdict.py patched")
