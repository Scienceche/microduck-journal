#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""列出打包目录里每个模型的部署契约中与"交接 / 环路"有关的字段 (2026-12-14, 只读)。

用途: 核对 walk 槽的 action_scale / 目标低通 —— 回放与交接链测试都把"上一拍动作 = tg - walk HOME"当成 walk 网络
的原始输出喂给 stand 网络; 若 walk 的缩放不是 1 或带低通, 这个口径就错了。
用法: python list_contracts.py [打包目录...]
"""
import json
import sys
from pathlib import Path

ROOTS = sys.argv[1:] or [
    r"E:\duck_work\kissqy-firmware\packaging\models",
    r"E:\duck_work\kissqy-firmware\packaging\roller",
    r"E:\duck_work\kissqy-firmware\packaging\walk",
]
KEYS = ["action_scale", "runtime_execution_profile", "previous_action_observation", "uses_global_action_scale",
        "action_filter", "joint_vel_noise", "ang_vel_noise", "gravity_noise", "actuator_delay_steps", "actuator_delay",
        "delay", "home", "joint_order"]


def pick(o, keys, maxlen=160):
    out = {}
    for k in keys:
        if k in o:
            s = json.dumps(o[k], ensure_ascii=False)
            out[k] = s if len(s) <= maxlen else s[:maxlen] + "…"
    return out


def walk_keys(o, pre="", depth=0, hits=None):
    """契约里所有名字带 scale / lowpass / filter / delay / noise 的键 (前 40 个)。"""
    if hits is None:
        hits = []
    if isinstance(o, dict) and depth < 4:
        for k, v in o.items():
            kl = k.lower()
            if any(t in kl for t in ("scale", "lowpass", "filter", "delay", "lag", "noise")) and not isinstance(v, (dict, list)):
                s = json.dumps(v, ensure_ascii=False)
                hits.append("%s%s = %s" % (pre, k, s if len(s) <= 120 else s[:120] + "…"))
            walk_keys(v, pre + k + ".", depth + 1, hits)
    return hits[:40]


def main():
    for root in ROOTS:
        rp = Path(root)
        if not rp.is_dir():
            continue
        for mf in sorted(rp.glob("*/manifest.json")):
            d = mf.parent
            try:
                mj = json.loads(mf.read_text(encoding="utf-8"))
            except Exception as e:  # noqa: BLE001
                print(d.name[:12], "manifest 读失败", e)
                continue
            cf = d / "deployment-contract.json"
            cj = json.loads(cf.read_text(encoding="utf-8")) if cf.is_file() else {}
            print("=" * 110)
            print(d.name[:16], "| task =", mj.get("task"), "| 契约文件:", cf.is_file())
            print("  顶层键:", list(cj.keys())[:30] if isinstance(cj, dict) else type(cj).__name__)
            for line in walk_keys(cj, "  "):
                print(line)
            print("  挑选:", pick(cj, KEYS))


if __name__ == "__main__":
    main()
