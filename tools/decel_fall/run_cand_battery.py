#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""候选 stand 策略评测组合 (2026-12-14 run17n)。一个进程内顺序跑, 不与训练抢显存峰值。

两部分(全部是行为评测, 奖励不参与):
  A 接手包线: 复用 decel_capture_gate.run —— 站立姿态起步 + 前向初速 v0, 零指令, 判定摔 = tilt>45° 持续≥0.5s。
    另含 BOOST 组: 行走 2.5s → 松杆瞬间再加速 → 立即切 stand 槽 (真机交接链)。
    噪声条件:
      clean    无
      white4   关节速度白噪声 σ=4 (+角速度白噪声 0.4)        ← 旧基线同款
      col4     关节速度 AR(1) σ=4 τ=150ms (角速度不加)        ← 主口径(陀螺是干净数字传感器)
      col4_av  关节速度 AR(1) σ=4 τ=150ms + 角速度白噪声 0.4   ← 旧基线同款(续比用; 0.4 未经实测)
      col6     关节速度 AR(1) σ=6 τ=150ms (+角速度 0.6)
  B 静站抖动: 与真机黑匣子同口径 (compare_chatter.py): 20Hz 采样相邻动作变化量 std(Δa)、一阶自相关 ρ1。
    真机 stand 槽静站实测: L髋俯仰 Δ0.282 ρ1+0.38 / L膝 Δ0.302 ρ1+0.45 / L踝 Δ0.205 / R髋俯仰 Δ0.251 / R膝 Δ0.282
用法:
  python run_cand_battery.py --label base                      # 在役 stand 槽(部署包)
  python run_cand_battery.py --label r17n_500 --onnx <path.onnx>
  可选: --seeds 1,2  --n-per 64  --v0s 0.2,0.3,0.4,0.5  --conds clean,col4  --no-chatter
输出: decel_fall/capture_gate_<label>_<cond>_seed<N>.json + decel_fall/battery_<label>_summary.json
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
import decel_gate as dg  # noqa: E402
import decel_handover_gate as hg  # noqa: E402

OUT = Path(r"E:\duck_work\decel_fall")
CONDS = {
    "clean":   dict(jv=0.0, av=0.0, ou_tau=0.0),
    "white4":  dict(jv=4.0, av=0.4, ou_tau=0.0),
    "col4":    dict(jv=4.0, av=0.0, ou_tau=0.15),
    "col4_av": dict(jv=4.0, av=0.4, ou_tau=0.15),
    "col6":    dict(jv=6.0, av=0.6, ou_tau=0.15),
}
LEG_COLS = [2, 3, 4, 11, 12]
NAMES = ["L髋俯仰", "L膝", "L踝", "R髋俯仰", "R膝"]
REAL = {"L髋俯仰": 0.282, "L膝": 0.302, "L踝": 0.205, "R髋俯仰": 0.251, "R膝": 0.282}   # 真机 std(Δa)
DEV = "cuda:0"


def chatter(onnx, jv, tau, n=64, T=200, seed=0):
    """静站抖动同口径统计。onnx=None → 在役部署包。"""
    torch.manual_seed(seed)
    _, home_stand, _ = hg.contract_home(hg.STAND_SHA)
    env = cg.vb.build_env(n, DEV, seed)
    bench = cg.vb.Bench(env)
    servo_idx = [i for i, nm in enumerate(bench.robot.joint_names) if not nm.startswith("passive_")]
    home_env = bench.robot.data.default_joint_pos[0, servo_idx].detach().float().cpu()
    net = cg.WrappedNet(hg.Net(dg.DualOnnxMLP(onnx or str(hg.STAND), DEV), home_stand, home_env, DEV), n)
    cg.OPT.update(jv=jv, av=0.0, alpha=None, carry=True, ou_tau=tau, prop=0.0)
    ids = torch.arange(n, device=DEV)
    zero3, body = torch.zeros(n, 3, device=DEV), torch.zeros(n, 6, device=DEV)
    env.reset()
    bench.set_commands(zero3, body)
    obs = bench.refresh_obs()
    acts, tilts = [], []
    for _ in range(T):
        a = net.act(obs["actor"], ids)
        acts.append(a.clone())
        obs, *_ = env.step(a)
        bench.set_commands(zero3, body)
        tilts.append(bench.state()["tilt"].clone())
    A = torch.stack(acts)[40:].cpu().numpy()        # [T', N, 14] 丢前 0.8s 瞬态
    tl = torch.stack(tilts)[40:]
    res = {}
    for k, name in enumerate(NAMES):
        col = LEG_COLS[k]
        x = A[:, :, col]                              # [T', N]
        i20 = np.round(np.arange(0, x.shape[0] / 50, 0.05) * 50).astype(int)
        i20 = i20[i20 < x.shape[0]]
        per = []
        for e in range(n):
            s = x[i20][:, e]
            d = np.diff(s)
            rho = float(np.corrcoef(s[:-1], s[1:])[0, 1]) if s.std() > 1e-9 else float("nan")
            per.append((float(s.std()), float(d.std()), rho))
        per = np.array(per)
        res[name] = dict(std=round(float(per[:, 0].mean()), 3), dstd=round(float(per[:, 1].mean()), 3),
                         rho1=round(float(np.nanmean(per[:, 2])), 2))
    res["tilt_p50_deg"] = round(float(tl.median()), 2)
    res["tilt_p90_deg"] = round(float(tl.flatten().quantile(0.9)), 2)
    del env, bench
    torch.cuda.empty_cache()
    return res


def summarize(label, conds, seeds, onnx):
    rows = []
    suffix = ("_" + Path(onnx).stem) if onnx else ""     # cg.run 给候选的 TAG 自动接了文件名
    for cond in conds:
        for seed in seeds:
            p = OUT / ("capture_gate_%s_%s%s_seed%d.json" % (label, cond, suffix, seed))
            if not p.is_file():
                continue
            d = json.loads(p.read_text(encoding="utf-8"))
            for r in d["results"]:
                rows.append(dict(cond=cond, seed=seed, name=r["name"], fell=r["fell_pct"],
                                 stop=r["stop_s_p50"], never=r["never_stopped_pct"], tilt=r["max_tilt_p50"],
                                 v=r["v_at_handover_p50"]))
    # 按 (条件, 组名) 汇总跨种子均值
    agg = {}
    for r in rows:
        agg.setdefault((r["cond"], r["name"]), []).append(r)
    table = []
    for (cond, name), rs in agg.items():
        table.append(dict(cond=cond, name=name, n_seeds=len(rs),
                          fell=round(float(np.mean([x["fell"] for x in rs])), 1),
                          never=round(float(np.mean([x["never"] for x in rs])), 1),
                          stop=round(float(np.nanmean([x["stop"] if x["stop"] is not None else np.nan for x in rs])), 2)
                          if any(x["stop"] is not None for x in rs) else None,
                          tilt=round(float(np.mean([x["tilt"] for x in rs])), 1)))
    return table


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--label", required=True)
    ap.add_argument("--onnx", default=None)
    ap.add_argument("--seeds", default="1,2")
    ap.add_argument("--n-per", type=int, default=64)
    ap.add_argument("--v0s", default="0.2,0.3,0.4,0.5")
    ap.add_argument("--conds", default="clean,white4,col4,col4_av,col6")
    ap.add_argument("--no-chatter", action="store_true")
    a = ap.parse_args()
    seeds = [int(s) for s in a.seeds.split(",")]
    conds = [c for c in a.conds.split(",") if c]
    cg.STAND_ONNX = str(Path(a.onnx).resolve()) if a.onnx else None
    cg.V0S = [float(v) for v in a.v0s.split(",")]
    on = Path(a.onnx).resolve() if a.onnx else None
    print("== 候选评测组合 label=%s onnx=%s seeds=%s n_per=%d v0s=%s ==" % (
        a.label, on or "在役部署包", seeds, a.n_per, cg.V0S), flush=True)
    t0 = time.time()
    for cond in conds:
        c = CONDS[cond]
        for seed in seeds:
            # cg.run 会把 TAG 后面自动接候选文件名; 这里先把候选名并进 label, 避免重复
            tag = "%s_%s" % (a.label, cond)
            cg.OPT.update(jv=c["jv"], av=c["av"], alpha=None, carry=True, ou_tau=c["ou_tau"], prop=0.0)
            print("--- 条件 %s seed %d: %s  (已用 %.0fs) ---" % (cond, seed, c, time.time() - t0), flush=True)
            cg.run(seed, a.n_per, tag)
    chat = {}
    if not a.no_chatter:
        for cond in ("clean", "col4", "col6"):
            c = CONDS[cond]
            chat[cond] = chatter(str(on) if on else None, c["jv"], c["ou_tau"])
            print("--- 静站抖动 %s: " % cond + ", ".join(
                "%s std %.3f Δ %.3f ρ1 %+.2f" % (k, v["std"], v["dstd"], v["rho1"]) for k, v in chat[cond].items()
                if isinstance(v, dict)) + "  倾角p50 %.1f° p90 %.1f°" % (
                chat[cond]["tilt_p50_deg"], chat[cond]["tilt_p90_deg"]), flush=True)
        print("    真机 stand 槽静站 std(Δa): " + ", ".join("%s %.3f" % (k, v) for k, v in REAL.items()), flush=True)
    table = summarize(a.label, conds, seeds, on)
    summary = dict(
        label=a.label, onnx=str(on) if on else "deployed:38342156", seeds=seeds, n_per=a.n_per, v0s=cg.V0S,
        conds={c: CONDS[c] for c in conds}, handover=table, chatter=chat,
        real_quiet_stand_dstd=REAL, timestamp=time.strftime("%Y-%m-%d %H:%M:%S"))
    (OUT / ("battery_%s_summary.json" % a.label)).write_text(
        json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    print("== 汇总 (跨种子均值, 摔% / 未停稳% / 停稳s / 最大倾角p50°) ==", flush=True)
    for r in table:
        print("  %-8s %-30s 摔 %5.1f%%  未停 %5.1f%%  停稳 %ss  倾角 %4.1f°" % (
            r["cond"], r["name"], r["fell"], r["never"], r["stop"], r["tilt"]), flush=True)
    print("结果已写", OUT / ("battery_%s_summary.json" % a.label), "(总用时 %.0fs)" % (time.time() - t0), flush=True)


if __name__ == "__main__":
    main()
