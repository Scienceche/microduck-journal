#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""自检(2026-12-14): 候选评测通道量的是不是"在役 stand 槽"本身。

三个 ONNX 对质:
  A 在役部署包  pkg_build/models/38342156…/policy.onnx        (鸭子上实际在跑的)
  B 历史导出件  run16 目录/export_750/policy.onnx              (12-01 部署时导的)
  C 本机重导    decel_fall/cand/selfcheck_run16_750.onnx       (export_cand.py 从 model_750.pt 导的)
检查: 算子结构一致; 初始权重逐项最大绝对差; 用门禁同一执行器(DualOnnxMLP)喂同一批观测比输出。
C≈A 成立 → 以后用 export_cand.py 导出的 run17n 候选, 与在役件走的是同一条"checkpoint→onnx→门禁"的路。
"""
import sys
from pathlib import Path

import numpy as np
import onnx
from onnx import numpy_helper
import torch

RL = Path(r"E:\duck_work\microduck_rl")
sys.path.insert(0, r"E:\duck_work\bam")
sys.path.insert(0, str(RL / "src"))
sys.path.insert(0, str(RL / "scripts"))
import decel_gate as dg  # noqa: E402

A = RL.parent / "pkg_build" / "models" / "38342156636d037d3a6023debea4f0f5e12884ab587fa5c33757014464be0cba" / "policy.onnx"
B = RL / "logs/rsl_rl/microduck_stand/2026-12-01_00-18-11_microduck_stand/export_750/policy.onnx"
C = Path(r"E:\duck_work\decel_fall\cand\selfcheck_run16_750.onnx")


def load(p):
    m = onnx.load(str(p))
    ops = [n.op_type for n in m.graph.node]
    w = {i.name: numpy_helper.to_array(i) for i in m.graph.initializer}
    return m, ops, w


mA, opsA, wA = load(A)
mB, opsB, wB = load(B)
mC, opsC, wC = load(C)
print("文件大小: A 在役 %d  B 历史导出 %d  C 本机重导 %d" % (A.stat().st_size, B.stat().st_size, C.stat().st_size))
print("算子数: A %d  B %d  C %d ;  算子序列一致: A=B %s  A=C %s" % (len(opsA), len(opsB), len(opsC), opsA == opsB, opsA == opsC))
print("算子类型统计(A):", {o: opsA.count(o) for o in sorted(set(opsA))})
print("输入/输出: in=%s out=%s" % ([i.name for i in mA.graph.input], [o.name for o in mA.graph.output]))
for tag, wX in (("B 历史导出", wB), ("C 本机重导", wC)):
    same_keys = set(wA) == set(wX)
    diffs = {k: float(np.max(np.abs(wA[k].astype(np.float64) - wX[k].astype(np.float64)))) for k in wA if k in wX}
    worst = max(diffs.values()) if diffs else float("nan")
    n_diff = sum(1 for v in diffs.values() if v > 0)
    print("%s vs A 在役: 权重键集合一致=%s (A %d 项 / 对方 %d 项), 逐项最大绝对差=%.3e, 有差异的项=%d"
          % (tag, same_keys, len(wA), len(wX), worst, n_diff))
    for k in sorted(diffs, key=lambda k: -diffs[k])[:3]:
        print("     %-28s 最大差 %.3e  (范数 %.3e)" % (k, diffs[k], float(np.linalg.norm(wA[k].astype(np.float64)))))
shapes = {k: tuple(v.shape) for k, v in wA.items()}
print("A 权重形状:", shapes)

# 元数据(溯源信息)
for tag, m in (("A", mA), ("B", mB), ("C", mC)):
    meta = {p.key: p.value for p in m.metadata_props}
    keep = {k: (v[:90] + "…" if len(v) > 90 else v) for k, v in meta.items()
            if any(s in k.lower() for s in ("task", "iter", "checkpoint", "run_path", "sha", "home", "git", "time", "date"))}
    print("元数据 %s: %s" % (tag, keep))

# 数值对质: 门禁同一执行器, 同一批观测
dev = "cuda:0"
torch.manual_seed(0)
obs = torch.randn(4096, 61, device=dev) * torch.tensor(
    [2, 2, 2, 1, 1, 1] + [0.5] * 14 + [3, 3, 3, 0.5, 0.5, 0.5, 0, 0, 0, 0, 0, 0, 0, 0] + [0.3] * 14 + [0.3] * 3 + [0.1] * 4 + [0.02] * 6, device=dev)
fA, fB, fC = (dg.DualOnnxMLP(str(p), dev) for p in (A, B, C))
with torch.no_grad():
    yA, yB, yC = fA(obs), fB(obs), fC(obs)
print("同一执行器输出: max|A-B|=%.3e  max|A-C|=%.3e  (动作幅度 |A| 中位 %.3f, 最大 %.3f)"
      % (float((yA - yB).abs().max()), float((yA - yC).abs().max()), float(yA.abs().median()), float(yA.abs().max())))
ok = float((yA - yC).abs().max()) < 1e-4
print("结论: 本机重导件与在役部署包数值%s → 候选评测通道可信" % ("一致 ✓" if ok else "不一致 ✗"))
sys.exit(0 if ok else 1)
