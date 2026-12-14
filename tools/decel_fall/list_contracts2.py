#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""每个打包模型: 任务名 + 动作缩放/滤波 + 推理执行配置 (只读; list_contracts.py 的精简版, 2026-12-14)。"""
import json
import sys
from pathlib import Path

ROOTS = sys.argv[1:] or [r"E:\duck_work\kissqy-firmware\packaging\models", r"E:\duck_work\kissqy-firmware\packaging\roller",
                         r"E:\duck_work\kissqy-firmware\packaging\walk"]


def short(v, n=300):
    s = json.dumps(v, ensure_ascii=False)
    return s if len(s) <= n else s[:n] + "…"


def main():
    for root in ROOTS:
        rp = Path(root)
        if not rp.is_dir():
            print("(无此目录)", root)
            continue
        for cf in sorted(rp.glob("*/deployment-contract.json")):
            d = cf.parent
            mj = json.loads((d / "manifest.json").read_text(encoding="utf-8")) if (d / "manifest.json").is_file() else {}
            cj = json.loads(cf.read_text(encoding="utf-8"))
            print("=" * 100)
            print(d.name[:16], "|", cj.get("task") or mj.get("task"))
            for k in ("actions", "action_filter", "action_ema_old_weight", "runtime_execution_profile", "execution", "infer", "inference",
                      "control", "servo", "actuators", "training_harness", "task_adapter", "deployment_verified"):
                if k in cj:
                    print("  %s = %s" % (k, short(cj[k])))
            extra = [k for k in cj if any(t in k.lower() for t in ("profile", "exec", "scale", "filter", "voltage", "gain"))]
            print("  其它相关键:", [k for k in extra if k not in ("actions", "action_filter", "runtime_execution_profile")])


if __name__ == "__main__":
    main()
