# -*- coding: utf-8 -*-
"""补丁(2026-12-14): 噪声维 4 → 6 个变体: 加"速度观测有色噪声 σ4·τ150ms"(单独 / + 舵机 kp ×1.3)。
依据: 队列3 首个候选 r17k_250 在 白噪声 σ2.5 + 标称舵机 下 交接链摔 62.5–72.9%(在役件 0%) —— 速度噪声是决定性的一维;
      而 §6.6 的辨识里 有色噪声 σ≈4·τ=150ms 是最能复现真机松杆前栽的输入扰动(cg.OPT 的 ou_tau)。
改动: ① loop_probe.py 支持 ou_tau 变体参数 ② stand_slot_verdict.NOISE_VARIANTS 6 项 ③ queue3_eval.NOISE_VARIANTS 同步。"""
from pathlib import Path
import time
stamp = time.strftime("%Y%m%d-%H%M%S")

p = Path(r"E:\duck_work\decel_fall\loop_probe.py")
s = p.read_text(encoding="utf-8")
p.with_name(p.name + ".bak-noise2-%s" % stamp).write_text(s, encoding="utf-8")
old = 'JV = [0.0]      # 速度观测白噪声 std(rad/s), 变体参数 jv 设置; 训练自带噪声是 ±0.25 均匀\n'
new = ('JV = [0.0]      # 速度观测白噪声 std(rad/s), 变体参数 jv 设置; 训练自带噪声是 ±0.25 均匀\n'
       'OUTAU = [0.0]   # 速度观测噪声的 AR(1) 相关时间(s); 0 = 白噪声 (2026-12-14)\n')
assert s.count(old) == 1
s = s.replace(old, new)
old = '    cg.OPT.update(jv=JV[0], av=0.0, alpha=None, carry=True, ou_tau=0.0, prop=0.0)     # JV: 速度观测白噪声 std (2026-12-14)\n'
new = '    cg.OPT.update(jv=JV[0], av=0.0, alpha=None, carry=True, ou_tau=OUTAU[0], prop=0.0)     # JV/OUTAU: 速度观测噪声 std / 相关时间 (2026-12-14)\n'
assert s.count(old) == 1
s = s.replace(old, new)
old = '    cg.OPT.update(jv=JV[0], av=0.0, alpha=None, carry=True, ou_tau=0.0, prop=0.0)\n'
new = '    cg.OPT.update(jv=JV[0], av=0.0, alpha=None, carry=True, ou_tau=OUTAU[0], prop=0.0)\n'
assert s.count(old) == 1
s = s.replace(old, new)
old = '''    ("速度观测噪声 σ2.5 + 延迟常数 12", dict(jv=2.5, act_lag=(12, 12))),
]
'''
new = '''    ("速度观测噪声 σ2.5 + 延迟常数 12", dict(jv=2.5, act_lag=(12, 12))),
    # 2026-12-14 再加: 有色噪声(§6.6 辨识里最能复现真机松杆前栽的输入扰动)。r17k_250 在白噪声 σ2.5 下链摔 62-73%(在役件 0%)。
    ("速度观测有色噪声 σ4·τ150ms", dict(jv=4.0, ou_tau=0.15)),
    ("速度观测有色噪声 σ4·τ150ms + 舵机 kp ×1.3", dict(jv=4.0, ou_tau=0.15, kp=1.3)),
]
'''
assert s.count(old) == 1
s = s.replace(old, new)
old = '        JV[0] = v.get("jv", 0.0)\n'
new = '        JV[0] = v.get("jv", 0.0)\n        OUTAU[0] = v.get("ou_tau", 0.0)\n'
assert s.count(old) == 1
s = s.replace(old, new)
p.write_text(s, encoding="utf-8")
print("loop_probe.py patched")

p = Path(r"E:\duck_work\decel_fall\stand_slot_verdict.py")
s = p.read_text(encoding="utf-8")
p.with_name(p.name + ".bak-noise2-%s" % stamp).write_text(s, encoding="utf-8")
old = '''NOISE_VARIANTS = [
    "速度观测噪声 σ2.5", "速度观测噪声 σ2.5 + 舵机 kp ×1.3", "速度观测噪声 σ2.5 + 舵机 kp ×2.0", "速度观测噪声 σ2.5 + 延迟常数 12",
]
'''
new = '''NOISE_VARIANTS = [
    "速度观测噪声 σ2.5", "速度观测噪声 σ2.5 + 舵机 kp ×1.3", "速度观测噪声 σ2.5 + 舵机 kp ×2.0", "速度观测噪声 σ2.5 + 延迟常数 12",
    "速度观测有色噪声 σ4·τ150ms", "速度观测有色噪声 σ4·τ150ms + 舵机 kp ×1.3",       # 2026-12-14: 4 → 6
]
'''
assert s.count(old) == 1
s = s.replace(old, new)
p.write_text(s, encoding="utf-8")
print("stand_slot_verdict.py patched")

p = Path(r"E:\duck_work\decel_fall\queue3_eval.py")
s = p.read_text(encoding="utf-8")
p.with_name(p.name + ".bak-noise2-%s" % stamp).write_text(s, encoding="utf-8")
old = '''    "速度观测噪声 σ2.5", "速度观测噪声 σ2.5 + 舵机 kp ×1.3", "速度观测噪声 σ2.5 + 舵机 kp ×2.0", "速度观测噪声 σ2.5 + 延迟常数 12",
]
'''
new = '''    "速度观测噪声 σ2.5", "速度观测噪声 σ2.5 + 舵机 kp ×1.3", "速度观测噪声 σ2.5 + 舵机 kp ×2.0", "速度观测噪声 σ2.5 + 延迟常数 12",
    "速度观测有色噪声 σ4·τ150ms", "速度观测有色噪声 σ4·τ150ms + 舵机 kp ×1.3",
]
'''
assert s.count(old) == 1
s = s.replace(old, new)
p.write_text(s, encoding="utf-8")
print("queue3_eval.py patched")
