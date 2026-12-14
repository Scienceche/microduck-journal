#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""走线策略对"舵机增益 / 指令延迟"的敏感性 (2026-12-14) —— 对增益假设的独立检验。

动机: "真机等效舵机增益 ≈2× 训练模型"目前只靠在役 stand 策略的静站抖动对上(单一策略、单一现象)。
      在役走线复合体是另一个网络。真机上行驶是正常的(用户没报行驶中摔)。
      若它在仿真里 kp×2 下就大量摔/抖动剧烈 → 增益假设被削弱(真机不可能是 2×);
      若 kp×2 下照常能走 → 与增益假设不矛盾, 但也说明"行走对失稳不敏感"不是证据。
真机参照(黑匣子 raw/ev_*.json.gz, 记录间隔≈60ms): policy=="walk" 的连续段 —— 行驶中摔倒次数/行驶时长,
      以及 60ms 口径的 目标抖动 std(Δa)、曲率比 R=std(Δ²a)/std(Δa)(0..2, 越大高频成分越多)、ρ1(Δa)、关节角 std。
仿真: 在役复合体 f8015443(comp0 = 实际部署口径) 与 walk 专家单独(walkonly), 指令 vx=0.2/0.35, 12s,
      每变体 128 env; 统计 2-12s 窗口。变体同 loop_probe。只读仿真, 不改训练文件。
用法: python walk_probe.py ["变体名子串,…" ]      写 walk_probe.json
"""
import gzip
import json
import sys
import time
from pathlib import Path

import numpy as np
import torch

DF = Path(r"E:\duck_work\decel_fall")
sys.path.insert(0, str(DF))
import loop_probe as lp  # noqa: E402  (复用 build_env_over / acf; 导入即把 vb.build_env 换成带覆盖的版本)
import decel_capture_gate as cg  # noqa: E402
import decel_gate as dg  # noqa: E402
import decel_handover_gate as hg  # noqa: E402

vb = cg.vb
DEV = "cuda:0"
LEG = [2, 3, 4, 12, 13]            # wire/训练序下的 腿关节: L髋俯仰 L膝 L踝 R髋俯仰 R膝
WV = [
    ("base 训练口径", dict()),
    ("舵机 kp ×1.6", dict(kp=1.6)),
    ("舵机 kp ×2.0", dict(kp=2.0)),
    ("舵机 kp ×3.2", dict(kp=3.2)),
    ("指令延迟常数 12 步", dict(act_lag=(12, 12))),
    ("执行器延迟 6-12 步", dict(act_lag=(6, 12))),
    ("舵机 kp ×2.0 + 延迟常数 12", dict(kp=2.0, act_lag=(12, 12))),
]


def curv_stats(A):
    """A: [T, N, 5] 60ms 采样的目标(去均值不必)。返回 std(Δa), R=std(Δ²a)/std(Δa), ρ1(Δa)(L髋)。"""
    d1 = np.diff(A, axis=0)
    d2 = np.diff(A, n=2, axis=0)
    sd1 = d1.std(axis=(0, 1))
    sd2 = d2.std(axis=(0, 1))
    r1 = float(np.mean([lp.acf(d1[:, e], 1)[0, 0] for e in range(d1.shape[1])]))
    return sd1, sd2 / np.maximum(sd1, 1e-9), r1


def real_reference():
    tot, falls, segs, runs = 0, 0, 0, 0
    A_all, Q_all, T_all = [], [], []
    for p in sorted((DF / "raw").glob("ev_*.json.gz")):
        fs = json.loads(gzip.open(p, "rb").read().decode("utf-8"))["frames"]
        i, n = 0, len(fs)
        while i < n:
            if fs[i].get("policy") != "walk":
                i += 1
                continue
            j = i
            while j < n and fs[j].get("policy") == "walk":
                j += 1
            run = fs[i:j]
            ok = [f for f in run if len(f.get("tg") or []) == 14 and f.get("tilt") is not None]
            tot += len(ok)
            # 行驶中摔倒: run 内 tilt 由 <30° 越过 45°, 且此前 ≥10 帧(≈0.6s)都在走且没倒
            for k in range(10, len(ok)):
                if ok[k]["tilt"] > 45 and all(ok[m]["tilt"] < 30 for m in range(k - 10, k)) and ok[k - 1]["tilt"] <= 45:
                    falls += 1
            good = [f for f in ok if f["tilt"] < 30]
            if len(good) >= 50:                              # ≥3s 的行驶段才量抖动
                runs += 1
                A = np.array([[f["tg"][c] for c in LEG] for f in good[5:]], dtype=float)
                Q = np.array([[f["q"][c] for c in LEG] for f in good[5:]], dtype=float)
                A_all.append(A - A.mean(0, keepdims=True))
                Q_all.append(Q - Q.mean(0, keepdims=True))
                T_all += [f["tilt"] for f in good[5:]]
            i = j
    sd1 = np.mean([curv_stats(a[:, None, :])[0] for a in A_all], axis=0) if A_all else [np.nan] * 5
    R = np.mean([curv_stats(a[:, None, :])[1] for a in A_all], axis=0) if A_all else [np.nan] * 5
    r1 = float(np.mean([curv_stats(a[:, None, :])[2] for a in A_all])) if A_all else np.nan
    qsd = np.mean([a.std(0) for a in Q_all], axis=0) if Q_all else [np.nan] * 5
    out = dict(walk_frames=tot, walk_minutes=tot * 0.06 / 60.0, falls_while_walking=falls,
               segs_used=runs, dstd=[round(float(x), 3) for x in sd1], curv_R=[round(float(x), 2) for x in R],
               rho1=round(r1, 2), qstd=[round(float(x), 3) for x in qsd], tilt=round(float(np.median(T_all)), 1) if T_all else None)
    print("真机参照(walk 槽连续段): 行驶 %.1f 分钟(%d 帧, %d 个事件), 行驶中摔倒 %d 次; 抖动取自 %d 个≥3s 段" % (
        out["walk_minutes"], tot, len(list((DF / "raw").glob("ev_*.json.gz"))), falls, runs))
    print("   std(Δa) %s | 曲率比 R %s | ρ1(Δa) %.2f | 关节角 std %s | 倾角中位 %s°" % (
        out["dstd"], out["curv_R"], out["rho1"], out["qstd"], out["tilt"]), flush=True)
    return out


def sim(v, n_per=32, T=600, seed=1):
    torch.manual_seed(seed)
    env, eff = lp.build_env_over(n_per * 4, DEV, 0, v.get("jv_lag"), v.get("act_lag"), v.get("kp"), v.get("q_lag"))
    print("      [env] 生效参数: %s" % eff, flush=True)
    bench = vb.Bench(env)
    servo_idx = [i for i, nm in enumerate(bench.robot.joint_names) if not nm.startswith("passive_")]
    home_env = bench.robot.data.default_joint_pos[0, servo_idx].detach().float().cpu()
    names_w, home_walk, _ = hg.contract_home("f8015443d9b8bec36f9073f4ea46631d69d77405a1c98f88a473fff160c6459b")
    N = n_per * 4
    nets = {"comp0": cg.WrappedNet(hg.Net(dg.DualOnnxMLP(str(hg.COMP), DEV), home_env, home_env, DEV), N),
            "walkonly": hg.Net(hg.WalkOnly(str(hg.COMP), DEV), home_walk, home_env, DEV)}
    cg.OPT.update(jv=0.0, av=0.0, alpha=None, carry=True, ou_tau=0.0, prop=0.0)
    kind = torch.arange(N, device=DEV) // (n_per * 2)                 # 0: comp0, 1: walkonly
    spd = (torch.arange(N, device=DEV) // n_per) % 2                  # 0: vx 0.2, 1: vx 0.35
    env.reset()
    body = torch.zeros(N, 6, device=DEV)
    twist = torch.zeros(N, 3, device=DEV)
    twist[:, 0] = torch.where(spd == 1, torch.tensor(0.35, device=DEV), torch.tensor(0.2, device=DEV))
    bench.set_commands(twist, body)
    obs = bench.refresh_obs()
    A, Q, TL, VX = [], [], [], []
    for _ in range(T):
        a = torch.empty(N, 14, device=DEV)
        for k, nm in enumerate(nets):
            ids = (kind == k).nonzero().flatten()
            a[ids] = nets[nm].act(obs["actor"][ids]) if nm == "walkonly" else nets[nm].act(obs["actor"][ids], ids)
        A.append(a.clone())
        obs, *_ = env.step(a)
        bench.set_commands(twist, body)
        Q.append(bench.robot.data.joint_pos[:, servo_idx].clone())
        s = bench.state()
        TL.append(s["tilt"].clone())
        VX.append(s["vx"].clone())
    At = torch.stack(A).cpu().numpy()
    Qt = (torch.stack(Q) - home_env.to(DEV)[None, None, :]).cpu().numpy()
    tl, vx = torch.stack(TL), torch.stack(VX)
    w0 = 100                                                   # 2s 之后
    fell = dg.fell_metric(tl[w0:], bench.dt)
    res = {}
    for k, nm in enumerate(nets):
        for si, sv in ((0, 0.2), (1, 0.35)):
            m = ((kind == k) & (spd == si)).cpu().numpy()
            if not m.any():
                continue
            A60 = At[w0:, m][:, :, LEG][::3]
            sd1, R, r1 = curv_stats(A60)
            res["%s vx=%.2f" % (nm, sv)] = dict(
                fell_pct=round(float(fell.cpu().numpy()[m].mean() * 100), 1),
                vx_mean=round(float(vx[w0:, m].mean()), 3), tilt=round(float(tl[w0:, m].median()), 1),
                dstd=[round(float(x), 3) for x in sd1], curv_R=[round(float(x), 2) for x in R], rho1=round(r1, 2),
                qstd=[round(float(x), 3) for x in Qt[w0:, m][:, :, LEG][::3].std(axis=(0, 1))])
    del env, bench, nets
    torch.cuda.empty_cache()
    return eff, res


def main():
    only = sys.argv[1] if len(sys.argv) > 1 else None
    real = real_reference()
    jf = DF / "walk_probe.json"
    rows = json.loads(jf.read_text(encoding="utf-8"))["rows"] if jf.is_file() else []
    done = {r["name"]: r for r in rows}
    t0 = time.time()
    for name, v in WV:
        if only and not any(o in name for o in only.split(",")):
            continue
        if name in done:
            continue
        eff, res = sim(v)
        rows = [r for r in rows if r["name"] != name] + [dict(name=name, **v, eff=eff, res=res)]
        print("%-28s (%.0fs)" % (name, time.time() - t0), flush=True)
        for key, r in res.items():
            print("    %-18s 摔 %5.1f%% 实速 %.2f 倾角 %4.1f° | std(Δa) %s | R %s | ρ1 %+.2f | q std %s" % (
                key, r["fell_pct"], r["vx_mean"], r["tilt"], "/".join("%.2f" % x for x in r["dstd"]),
                "/".join("%.2f" % x for x in r["curv_R"]), r["rho1"], "/".join("%.3f" % x for x in r["qstd"])), flush=True)
        jf.write_text(json.dumps(dict(real=real, rows=[r for n_, _ in WV for r in rows if r["name"] == n_]),
                                 ensure_ascii=False, indent=1), encoding="utf-8")
    print("已写", jf)


if __name__ == "__main__":
    main()
