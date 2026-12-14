# -*- coding: utf-8 -*-
"""补丁修正(2026-12-14): queue4_eval.py 多轮扫描改成"到点为止"的循环 —— 原来的 6 轮上限在没活可干时每轮只隔 5 分钟,
半小时就会提前收工, 而训练要到 13:00。另去掉一行无用赋值。"""
from pathlib import Path
p = Path(r"E:\duck_work\decel_fall\queue4_eval.py")
s = p.read_text(encoding="utf-8")
old = '''        v = verdict_of(stem) if False else None
'''
assert s.count(old) == 1
s = s.replace(old, "")
old = '''    for npass in range(6):                        # 多轮扫描: 上一轮没评完(探针中途失败/存点当时还没出)的, 下一轮补
        pending = 0
'''
new = '''    npass = 0
    DEADLINE = time.time() + 11 * 3600             # 到 17:00 左右为止; 训练预计 13:00 跑完
    while time.time() < DEADLINE:                  # 多轮扫描: 上一轮没评完(探针中途失败/存点当时还没出)的, 下一轮补
        npass += 1
        pending = 0
'''
assert s.count(old) == 1
s = s.replace(old, new)
old = '''        if pending == 0:
            break
        log("第 %d 轮结束, 还有 %d 个存点没出; 5 分钟后下一轮" % (npass + 1, pending))
        time.sleep(300)
'''
new = '''        left = [1 for run, it in ORDER if not (noise_done("r17%s_%d" % (run[-1], it)) and verdict_of("r17%s_%d" % (run[-1], it)).get("probe", {}).get("complete"))]
        if not left:
            break
        log("第 %d 轮结束, 还有 %d 个存点没评完(其中 %d 个还没出); 5 分钟后下一轮" % (npass, len(left), pending))
        time.sleep(300)
'''
assert s.count(old) == 1
s = s.replace(old, new)
p.write_text(s, encoding="utf-8")
print("patched")
