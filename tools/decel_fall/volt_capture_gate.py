#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""电压 × 接手包线 (2026-12-14): 低电压本身能不能复现真机的松杆前栽?

动机: 真机 17 起骤停摔全部发生在 V_min ≤ 7.5V(最低舵机电压, 负载下), 而此前所有仿真门禁
      的舵机供电都在训练区间 vin∈U(7.4, 8.0)V − 负载压降(≤0.2×Σ|τ|) 内 —— 电压这个变量从没动过。
      噪声再校准(acf_calib.py)又显示: 真机静站抖动对应的噪声只有 σ≈2-2.5 rad/s(白),
      不足以在仿真里复现摔 → 电压成为头号待验因素。
做法: 与 decel_capture_gate 完全相同的评测, 只在 env 建好后把每个 env 的电池电压钉成 V
      (BamActuator.vin_tensor, compute() 每步读它; 负载压降 drop_gain 照旧)。
⚠️ BAM 模型在 7.4V 以下未经实测校准(直流电机线性外推: 力矩/空载转速随电压成比例下降),
      结论只用于"判断电压是否是主因"的方向性判断, 定量需鸭子侧低压阶跃标定。
用法: python volt_capture_gate.py [--volts 7.7,7.4,7.2,7.0,6.8] [--jv 0] [--seed 1] [--n-per 64]
"""
import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
import torch

RL = Path(r"E:\duck_work\microduck_rl")
sys.path.insert(0, r"E:\duck_work\bam")
sys.path.insert(0, str(RL / "src"))
sys.path.insert(0, str(RL / "scripts"))
import decel_capture_gate as cg  # noqa: E402

vb = cg.vb
OUT = Path(r"E:\duck_work\decel_fall")
_orig_build = vb.build_env


def make_build(volt):
    def build(n, dev, seed):
        env = _orig_build(n, dev, seed)
        robot = env.scene["robot"]
        hit = [a for a in robot.actuators if getattr(a, "vin_tensor", None) is not None]
        assert hit, "没找到带 vin_tensor 的执行器"
        for a in hit:
            before = (float(a.vin_tensor.min()), float(a.vin_tensor.max()))
            a.vin_tensor[:] = volt
            assert bool((a.vin_tensor == volt).all()), "电压写入失败"
            print("[volt] 执行器 %s: vin_tensor %s → %.2fV (shape %s)" % (
                type(a).__name__, tuple(round(x, 2) for x in before), volt, tuple(a.vin_tensor.shape)), flush=True)
        return env
    return build


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--volts", default="7.7,7.4,7.2,7.0,6.8")
    ap.add_argument("--jv", default="0", help="关节速度白噪声 σ 列表(与 volts 一一对应或单个值广播)")
    ap.add_argument("--tau", type=float, default=0.0, help="AR(1) τ (0=白噪声)")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--n-per", type=int, default=64)
    ap.add_argument("--v0s", default="0.2,0.3,0.4,0.5")
    ap.add_argument("--tag", default="volt")
    a = ap.parse_args()
    volts = [float(v) for v in a.volts.split(",")]
    jvs = [float(v) for v in a.jv.split(",")]
    if len(jvs) == 1:
        jvs = jvs * len(volts)
    assert len(jvs) == len(volts)
    cg.V0S = [float(v) for v in a.v0s.split(",")]
    table = []
    t0 = time.time()
    for volt, jv in zip(volts, jvs):
        vb.build_env = make_build(volt)
        cg.OPT.update(jv=jv, av=0.0, alpha=None, carry=True, ou_tau=a.tau, prop=0.0)
        tag = "%s%g_jv%g" % (a.tag, volt, jv)
        print("=== vin=%.2fV  关节速度噪声 σ=%g τ=%g  seed=%d n_per=%d  (%.0fs) ===" % (
            volt, jv, a.tau, a.seed, a.n_per, time.time() - t0), flush=True)
        cg.run(a.seed, a.n_per, tag)
        d = json.loads((OUT / ("capture_gate_%s_seed%d.json" % (tag, a.seed))).read_text(encoding="utf-8"))
        for r in d["results"]:
            table.append(dict(volt=volt, jv=jv, name=r["name"], fell=r["fell_pct"], never=r["never_stopped_pct"],
                              stop=r["stop_s_p50"], tilt=r["max_tilt_p50"]))
    (OUT / ("volt_gate_%s_seed%d.json" % (a.tag, a.seed))).write_text(json.dumps(dict(
        seed=a.seed, n_per=a.n_per, v0s=cg.V0S, tau=a.tau, timestamp=time.strftime("%Y-%m-%d %H:%M:%S"),
        note="BAM <7.4V uncalibrated extrapolation; vin_tensor pinned, drop_gain kept", rows=table),
        ensure_ascii=False, indent=1), encoding="utf-8")
    print("== 汇总: 电压 × (摔% / 未停稳% / 停稳s / 最大倾角p50) ==", flush=True)
    for r in table:
        if "standslot" in r["name"] or "切stand槽" in r["name"]:
            print("  %.1fV jv%-3g %-30s 摔 %5.1f%%  未停 %5.1f%%  停稳 %ss  倾角 %4.1f°" % (
                r["volt"], r["jv"], r["name"], r["fell"], r["never"], r["stop"], r["tilt"]), flush=True)
    print("结果已写", OUT / ("volt_gate_%s_seed%d.json" % (a.tag, a.seed)), "(总用时 %.0fs)" % (time.time() - t0), flush=True)


if __name__ == "__main__":
    main()
