#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把训练 checkpoint 导成可部署 ONNX (2026-12-14, 候选评测通道用)。

走与 scripts/export.py 完全相同的入口 mjlab_microduck.export.run_export ——
"从 checkpoint 到 .onnx 的唯一路径": runner.export_policy_to_onnx, 观测归一化已烤进图里。
不手工转权重 (export.py 头注释: 手转会漏归一化)。
用法: python export_cand.py <checkpoint.pt> <out.onnx> [--cpu]
"""
import sys
from pathlib import Path

RL = Path(r"E:\duck_work\microduck_rl")
sys.path.insert(0, r"E:\duck_work\bam")
sys.path.insert(0, str(RL / "src"))

import mjlab_microduck.tasks  # noqa: E402,F401  注册任务
from mjlab_microduck.export import ExportConfig, run_export  # noqa: E402

TASK = "Mjlab-StandUp-Flat-Backlash-MicroDuck"


def main():
    ckpt, out = Path(sys.argv[1]), Path(sys.argv[2])
    assert ckpt.is_file(), ckpt
    out.parent.mkdir(parents=True, exist_ok=True)
    res = run_export(TASK, ExportConfig(
        onnx_file=str(out), checkpoint_file=str(ckpt), num_envs=1,
        device="cpu" if "--cpu" in sys.argv else "cuda:0"))
    print("EXPORT_OK onnx=%s ckpt=%s iter=%s" % (res.onnx_path, res.checkpoint_path, res.checkpoint_iteration))


if __name__ == "__main__":
    main()
