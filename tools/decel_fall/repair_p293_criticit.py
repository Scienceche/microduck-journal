#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""修复 run17a 热启动体(2026-12-14): p293_mass828/model_0.pt 的 critic 是 0 键空壳
(导出手术体不带 critic), rsl_rl ppo.load 严格加载即炸。
修法: actor 留 p293(=部署件 f8015444? 不, f8015443 的精确 actor), critic/optimizer
借同谱系真实训练 run 2026-11-12_13-21-15/model_1999.pt(29 键同构、无形状冲突,
16/29 actor 权重全同=差异全在手术换过的 stand 半边, 实证见会话记录)。
产物: velstand/p293_recrit/model_0.pt。守则: assert + 落盘复核。
"""
from pathlib import Path

import torch

RL = Path(r"E:\duck_work\microduck_rl\logs\rsl_rl\velstand")
P293 = RL / "p293_mass828" / "model_0.pt"
NOV12 = RL / "2026-11-12_13-21-15_velstand" / "model_1999.pt"
OUT_DIR = RL / "p293_recrit"
OUT_DIR.mkdir(exist_ok=True)

p293 = torch.load(P293, map_location="cpu", weights_only=False)
nov12 = torch.load(NOV12, map_location="cpu", weights_only=False)

assert len(p293["actor_state_dict"]) == 29, "p293 actor 键数异常"
assert len(p293["critic_state_dict"]) == 0, "p293 critic 不是空壳?"
assert len(nov12["critic_state_dict"]) == 12, "nov12 critic 键数异常"
# actor 同构再核一遍(修复前提)
assert set(p293["actor_state_dict"]) == set(nov12["actor_state_dict"]), "actor 键集不同构"
for k, v in p293["actor_state_dict"].items():
    assert v.shape == nov12["actor_state_dict"][k].shape, "形状冲突: " + k

repaired = {
    "actor_state_dict": p293["actor_state_dict"],
    "critic_state_dict": nov12["critic_state_dict"],
    "optimizer_state_dict": nov12["optimizer_state_dict"],
    "iter": 0,
    "infos": {},
}
torch.save(repaired, OUT_DIR / "model_0.pt")

# 落盘复核
back = torch.load(OUT_DIR / "model_0.pt", map_location="cpu", weights_only=False)
assert len(back["critic_state_dict"]) == 12
assert torch.equal(back["actor_state_dict"]["mlp.0.weight"], p293["actor_state_dict"]["mlp.0.weight"]), "actor 未保留 p293"
assert back["iter"] == 0
print("OK:", OUT_DIR / "model_0.pt", "(actor=p293 在役, critic/optim=nov12)")
