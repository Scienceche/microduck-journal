# -*- coding: utf-8 -*-
"""补丁修正(2026-12-14, 队列3 第一步暴露):
① stand_slot_verdict.summarize: 噪声表从 pr 取, 而 pr 只装了主表 7 个变体 → 噪声表永远为空(在役件日志 "链摔max None")。
   改为 pr 装全部(主表+噪声表)变体。
② queue3_eval.py: 在役件补噪声维时 4 个变体被当成 4 个位置参数传给 loop_probe, 它只认第一个 → 只跑了 1 个。
   改为拼成一个逗号分隔参数(与 stand_slot_verdict.cmd_probe 一致)。"""
from pathlib import Path
import time
stamp = time.strftime("%Y%m%d-%H%M%S")

p = Path(r"E:\duck_work\decel_fall\stand_slot_verdict.py")
s = p.read_text(encoding="utf-8")
p.with_name(p.name + ".bak-fix3-%s" % stamp).write_text(s, encoding="utf-8")
old = '''        rows = {r["name"]: r for r in json.loads(pj.read_text(encoding="utf-8"))["rows"]}
        pr = {}
        for vn in PROBE_VARIANTS:
            if vn in rows:
'''
new = '''        rows = {r["name"]: r for r in json.loads(pj.read_text(encoding="utf-8"))["rows"]}
        pr = {}
        for vn in PROBE_VARIANTS + NOISE_VARIANTS:       # 主表 + 噪声表都装进 pr(2026-12-14 修正: 原来只装主表, 噪声表恒空)
            if vn in rows:
'''
assert s.count(old) == 1
s = s.replace(old, new)
p.write_text(s, encoding="utf-8")
print("stand_slot_verdict.py patched")

p = Path(r"E:\duck_work\decel_fall\queue3_eval.py")
s = p.read_text(encoding="utf-8")
p.with_name(p.name + ".bak-fix3-%s" % stamp).write_text(s, encoding="utf-8")
old = '''    sh([PY, str(DF / "loop_probe.py"), "=速度观测噪声 σ2.5", "=速度观测噪声 σ2.5 + 舵机 kp ×1.3",
        "=速度观测噪声 σ2.5 + 舵机 kp ×2.0", "=速度观测噪声 σ2.5 + 延迟常数 12"], lg)
'''
new = '''    # loop_probe 只认第一个位置参数当过滤串 → 4 个变体必须拼成一个逗号分隔参数
    sh([PY, str(DF / "loop_probe.py"), ",".join("=" + v for v in NOISE_VARIANTS)], lg)
'''
assert s.count(old) == 1
s = s.replace(old, new)
old = '''DEPLOYED_CKPT = LOGS / "2026-12-01_00-18-11_microduck_stand" / "model_750.pt"
'''
new = '''DEPLOYED_CKPT = LOGS / "2026-12-01_00-18-11_microduck_stand" / "model_750.pt"
NOISE_VARIANTS = [                                                 # 与 stand_slot_verdict.NOISE_VARIANTS 保持一致
    "速度观测噪声 σ2.5", "速度观测噪声 σ2.5 + 舵机 kp ×1.3", "速度观测噪声 σ2.5 + 舵机 kp ×2.0", "速度观测噪声 σ2.5 + 延迟常数 12",
]
'''
assert s.count(old) == 1
s = s.replace(old, new)
p.write_text(s, encoding="utf-8")
print("queue3_eval.py patched")
