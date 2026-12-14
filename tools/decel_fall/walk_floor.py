#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""交接链门槛的"地板"测量 (2026-12-14): 在每个噪声维变体下, **不切槽、继续用 walk 复合体**的摔率是多少。

为什么要量: decel_capture_gate.run 的行驶段 (2.5 s, walk 复合体) 与 stand 候选共用同一份 OPT 噪声和同一个仿真舵机
  (kp / 延迟)。若 walk 复合体自己在该条件下行驶段就摔了一部分, 这部分摔在"交接链摔率"里对所有候选都一样,
  是候选再好也压不下去的地板。门槛 (链摔 ≤5%) 必须高于地板才公平 —— 守则 §4: 判据先校准。
做法: 直接调 loop_probe.gate(tag="floor") (在役 stand 策略, 每档 48 env, 与验收探针同种子同口径), 读出
  "BOOST 行驶后 +Δv → 继续复合体" 两行 (= 纯 walk 复合体、零指令、不切) 与 "→ 切stand槽" 两行 (= 在役件)。
输出: walk_floor.json + walk_floor.log。GPU 与队列串行: 队列暂停时跑。
"""
import json
import sys
import time
from pathlib import Path

DF = Path(r"E:\duck_work\decel_fall")
sys.path.insert(0, str(DF))
import loop_probe as lp  # noqa: E402

VARIANTS = [
    ("base 训练口径", dict()),
    ("速度观测噪声 σ2.5", dict(jv=2.5)),
    ("速度观测噪声 σ2.5 + 舵机 kp ×1.3", dict(jv=2.5, kp=1.3)),
    ("速度观测噪声 σ2.5 + 舵机 kp ×2.0", dict(jv=2.5, kp=2.0)),
    ("速度观测噪声 σ2.5 + 延迟常数 12", dict(jv=2.5, act_lag=(12, 12))),
]


def main():
    only = sys.argv[1:]           # 可选: 变体名过滤 (子串)
    res = {}
    t0 = time.time()
    for name, v in VARIANTS:
        if only and not any(o in name for o in only):
            continue
        lp.CUR.update(jv_lag=v.get("jv_lag"), act_lag=v.get("act_lag"), kp=v.get("kp"), q_lag=v.get("q_lag"),
                      kd=v.get("kd"), fric=v.get("fric"))
        lp.JV[0] = v.get("jv", 0.0)
        lp.OUTAU[0] = v.get("ou_tau", 0.0)
        lp.gate(tag="floor")
        d = json.loads((lp.OUT / "capture_gate_floor_seed1.json").read_text(encoding="utf-8"))
        rows = {}
        for r in d["results"]:
            if "BOOST" in r["name"]:
                key = "继续复合体(不切)" if "继续复合体" in r["name"] else "切stand槽(在役)"
                rows.setdefault(key, []).append((r["fell_pct"], r["v_at_handover_p50"], r["max_tilt_p50"]))
        res[name] = dict(生效=d.get("noise_filter"), rows=rows)
        print("%-34s | %s" % (name, "  ".join(
            "%s: 摔%% %s (松杆实速 %s, 最大倾角p50 %s)" % (k, [x[0] for x in xs], [x[1] for x in xs], [x[2] for x in xs])
            for k, xs in rows.items())), flush=True)
        (DF / "walk_floor.json").write_text(json.dumps(dict(n_per=48, seed=1, note=__doc__, results=res),
                                                   ensure_ascii=False, indent=1), encoding="utf-8")
    print("用时 %.0fs" % (time.time() - t0))


if __name__ == "__main__":
    main()
