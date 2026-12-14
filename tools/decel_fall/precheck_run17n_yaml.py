#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""启动前预检(2026-12-14 run17n): 训练器在建 env 后会把 env cfg 用 yaml.dump 写进
<run>/params/env.yaml (mjlab/scripts/train.py:162)。新增的 Ar1NoiseCfg 是普通 dataclass,
若 yaml 表示不了会在启动一两分钟后才炸 —— 先单独试一次, 并确认落盘内容带着噪声参数。"""
import os
import sys
import tempfile
from pathlib import Path

RL = Path(r"E:\duck_work\microduck_rl")
sys.path.insert(0, r"E:\duck_work\bam")
sys.path.insert(0, str(RL / "src"))

os.environ["MICRODUCK_JV_NOISE"] = "1.0,8.0,0.03,0.25"
os.environ["MICRODUCK_STUCK_STATES"] = r"E:\duck_work\stuck_states_run16.json"
os.environ["MICRODUCK_STUCK_PROB"] = "0.30"

import mjlab_microduck.tasks  # noqa: E402,F401
from mjlab.tasks.registry import load_env_cfg  # noqa: E402
from mjlab.utils.os import dump_yaml  # noqa: E402

cfg = load_env_cfg("Mjlab-StandUp-Flat-Backlash-MicroDuck")
out = Path(tempfile.gettempdir()) / "run17n_env_cfg_precheck.yaml"
dump_yaml(out, cfg)
text = out.read_text(encoding="utf-8")
i = text.find("Ar1NoiseCfg")
assert i >= 0, "env.yaml 里找不到 Ar1NoiseCfg"
print("dump_yaml 成功:", out, "(%d 字节)" % len(text))
print("----- env.yaml 中的噪声段 -----")
print(text[max(0, i - 200): i + 700])
