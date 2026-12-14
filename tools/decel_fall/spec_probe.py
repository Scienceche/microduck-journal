#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""静站抖动的频谱对比 (2026-12-14): 用"振荡频率"而不是"抖动幅度"去对仿真与真机。

动机: 环路探针里"舵机增益 ×2"和"指令延迟 9 步"都是靠 std(Δa)/关节角 std 的幅度对上真机静站的;
      但自相关形状对不上 —— 真机 ρ1..ρ6 ≈ (−0.22, +0.05, +0.18, −0.15, +0.04, +0.06) 像 3 个采样(180ms, ≈5.6Hz)一循环,
      仿真 ×2 基本是平的, 延迟 9/12 也不是这个形状。幅度取决于激励强度(噪声), 频率取决于刚度/惯量,
      所以频率是更可靠的判据: 若真机的固有频率是仿真基准的 √2 倍 → 等效刚度 ≈2×。
真机侧: 黑匣子 stand 槽纯静站段(同 acf_calib.py 的选段: policy=="stand"、进槽≥10 帧、倾角<10°、≥30 帧),
      wall 时间戳重采样到均匀间隔, 每段去均值+Hann 窗+周期图, 跨段平均功率谱。
      信号: 关节角 q(5 腿关节)、目标 a=tg−HOME、重力分量 gx/gy(身体摆动)。
仿真侧: 同一在役 stand ONNX 静站 96 env×300 拍(50Hz), 每 env 周期图跨 env 平均; 变体 = 舵机增益 ×1/1.3/1.6/2/3.2、
      指令延迟常数 9/12 步; 关节速度观测加白噪声 σ(默认 2.5 rad/s ≈ 真机静站抖动所需激励)。
      另给 60ms 抽取后的同一统计, 与真机同口径。
只读。写 spec_probe.json。用法: python spec_probe.py [变体名子串,…]
"""
import gzip
import json
import sys
import time
from pathlib import Path

import numpy as np
import torch

DF = Path(r"E:\duck_work\decel_fall")
RAW = DF / "raw"
sys.path.insert(0, str(DF))
import loop_probe as lp  # noqa: E402
import decel_capture_gate as cg  # noqa: E402
import decel_gate as dg  # noqa: E402
import decel_handover_gate as hg  # noqa: E402

vb = cg.vb
DEV = "cuda:0"
LEG_BB = [2, 3, 4, 12, 13]
HOME_S = {2: -0.335, 3: -0.0049, 4: 0.3315, 12: 0.335, 13: 0.0049}
SIG = ["q_L髋", "q_L膝", "q_L踝", "q_R髋", "q_R膝", "a_L髋", "a_L踝", "gx", "gy"]
VARIANTS = [
    ("base ×1.0 无噪声", dict(), 0.0),
    ("base ×1.0", dict(), 2.5),
    ("舵机 kp ×1.3", dict(kp=1.3), 2.5),
    ("舵机 kp ×1.6", dict(kp=1.6), 2.5),
    ("舵机 kp ×2.0", dict(kp=2.0), 2.5),
    ("舵机 kp ×3.2", dict(kp=3.2), 2.5),
    ("指令延迟常数 9 步", dict(act_lag=(9, 9)), 2.5),
    ("指令延迟常数 12 步", dict(act_lag=(12, 12)), 2.5),
    ("反电动势阻尼 ×0.5", dict(kd=0.5), 0.0),
    ("反电动势阻尼 ×0.25", dict(kd=0.25), 0.0),
    ("干摩擦 ×0.5", dict(fric=0.5), 0.0),
    ("干摩擦 ×0.25", dict(fric=0.25), 0.0),
    ("干摩擦 ×0.1", dict(fric=0.1), 0.0),
]


def periodogram(x, dt):
    """x: [T, K] 均匀采样 → (freqs, power[T/2+1, K])。去均值 + Hann 窗。"""
    x = np.asarray(x, dtype=float)
    T = x.shape[0]
    x = x - x.mean(0, keepdims=True)
    w = np.hanning(T)[:, None]
    X = np.fft.rfft(x * w, axis=0)
    P = (np.abs(X) ** 2) / (T * (w[:, 0] ** 2).sum())
    return np.fft.rfftfreq(T, dt), P


def peaks(f, P):
    """P: [F] 单条功率谱 → (峰频 Hz, 峰值占比, 谱重心 Hz, 峰显著度=峰值/中位)。"""
    m = P.mean(-1) if P.ndim > 1 else P
    i = int(np.argmax(m[1:]) + 1)                      # 跳过直流档
    tot = m[1:].sum()
    return dict(peak_hz=round(float(f[i]), 2), peak_share=round(float(m[i] / tot), 3) if tot > 0 else 0.0,
                centroid_hz=round(float((f[1:] * m[1:]).sum() / tot), 2) if tot > 0 else 0.0,
                prominence=round(float(m[i] / max(np.median(m[1:]), 1e-30)), 1))


def acf(x, lags):
    x = x - x.mean(0, keepdims=True)
    v = np.maximum((x * x).mean(0), 1e-30)
    return np.stack([(x[:-l] * x[l:]).mean(0) / v for l in range(1, lags + 1)])


def summarize_signals(X, dt):
    """X: [T, 9] → 每条信号的谱特征 + ACF(1..6)。"""
    f, P = periodogram(X, dt)
    r = acf(X, 6)
    return {s: dict(**peaks(f, P[:, k]), std=round(float(X[:, k].std()), 4),
                    rho=[round(float(v), 2) for v in r[:, k]]) for k, s in enumerate(SIG)}, f, P


def real_side():
    segs = []
    for p in sorted(RAW.glob("ev_*.json.gz")):
        fs = json.loads(gzip.open(p, "rb").read().decode("utf-8"))["frames"]
        cur, since, run = None, 999, []
        for fr in fs:
            tg, q, pol = fr.get("tg") or [], fr.get("q") or [], fr.get("policy")
            since = 0 if pol != cur else since + 1
            cur = pol
            ok = (len(tg) == 14 and len(q) == 14 and pol == "stand" and since >= 10 and fr["tilt"] is not None and fr["tilt"] < 10
                  and fr.get("gx") is not None and fr.get("wall") is not None)
            if ok:
                run.append([fr["wall"], q[2], q[3], q[4], q[12], q[13], tg[2] - HOME_S[2], tg[4] - HOME_S[4], fr["gx"], fr["gy"]])
            else:
                if len(run) >= 30:
                    segs.append(np.array(run))
                run = []
        if len(run) >= 30:
            segs.append(np.array(run))
    dts = np.concatenate([np.diff(s[:, 0]) for s in segs])
    dt = float(np.median(dts))
    L = 30                                              # 每段统一取前 30 帧(1.8s): 段长不一, 周期图要同长才能平均; 分辨率 0.56Hz
    Pacc, Xcat, n, n_stale = None, [], 0, [0]
    for s in segs:
        t = s[:L, 0] - s[0, 0]
        grid = np.arange(L) * dt                      # 固定 30 点; 段尾略短时 interp 取末值补齐
        X = np.stack([np.interp(grid, t, s[:L, k + 1]) for k in range(9)], 1)
        # 剔除"卡住的旧帧": robotd 流断开时黑匣子反复记录同一个状态 —— 目标/关节角 1.8s 内几乎一字不变。
        # 真机活数据的目标 std 最小也有 0.02, 旧帧 <0.001。(sixhz_amp.py: 106 块里 60 多块是旧帧)
        if X[:, 5].std() < 0.01 and X[:, 0].std() < 0.003:
            n_stale[0] += 1
            continue
        f, P = periodogram(X, dt)
        Pacc = P if Pacc is None else Pacc + P
        Xcat.append(X)
        n += 1
    Pm = Pacc / n
    R = np.mean([acf(x, 6) for x in Xcat], axis=0)              # [lags, 9] 逐段算再平均(避免段边界伪相关)
    out = {s: dict(**peaks(f, Pm[:, k]), std=round(float(np.concatenate([x[:, k] for x in Xcat]).std()), 4),
                   rho=[round(float(v), 2) for v in R[:, k]]) for k, s in enumerate(SIG)}
    print("真机: %d 段活数据静站(每段前 30 帧=1.8s; 另剔除 %d 段卡住的旧帧), 采样间隔中位 %.4fs" % (n, n_stale[0], dt))
    return dict(n_segs=n, n_stale=n_stale[0], dt=dt, signals=out, freqs=[round(float(x), 3) for x in f],
                power={s: [float("%.3g" % v) for v in Pm[:, k]] for k, s in enumerate(SIG)})


def sim_side(v, noise):
    n, T = 96, 300
    torch.manual_seed(1)
    _, home_stand, _ = hg.contract_home(hg.STAND_SHA)
    env = vb.build_env(n, DEV, 0)
    bench = vb.Bench(env)
    servo_idx = [i for i, nm in enumerate(bench.robot.joint_names) if not nm.startswith("passive_")]
    home_env = bench.robot.data.default_joint_pos[0, servo_idx].detach().float().cpu()
    net = cg.WrappedNet(hg.Net(dg.DualOnnxMLP(str(hg.STAND), DEV), home_stand, home_env, DEV), n)
    cg.OPT.update(jv=noise, av=0.0, alpha=None, carry=True, ou_tau=0.0, prop=0.0)
    ids = torch.arange(n, device=DEV)
    zero3, body = torch.zeros(n, 3, device=DEV), torch.zeros(n, 6, device=DEV)
    env.reset()
    bench.set_commands(zero3, body)
    obs = bench.refresh_obs()
    Q, A, G = [], [], []
    for _ in range(T):
        a = net.act(obs["actor"], ids)
        obs, *_ = env.step(a)
        bench.set_commands(zero3, body)
        Q.append(bench.robot.data.joint_pos[:, servo_idx].clone())
        A.append(a.clone())
        G.append(bench.robot.data.projected_gravity_b[:, :2].clone())
    Qt = (torch.stack(Q)[60:] - home_env.to(DEV)[None, None, :]).cpu().numpy()
    At = torch.stack(A)[60:].cpu().numpy()
    Gt = torch.stack(G)[60:].cpu().numpy()
    del env, bench, net
    torch.cuda.empty_cache()
    res = {}
    for tag, stride in (("50Hz", 1), ("60ms", 3)):
        Pacc = None
        Xc = []
        for e in range(n):
            X = np.concatenate([Qt[::stride, e][:, [2, 3, 4, 11, 12]], At[::stride, e][:, [2, 4]], Gt[::stride, e]], 1)
            X = X - X.mean(0, keepdims=True)
            f, P = periodogram(X, 0.02 * stride)
            Pacc = P if Pacc is None else Pacc + P
            Xc.append(X)
        Pm = Pacc / n
        Xall = np.concatenate(Xc)
        r = acf(np.stack(Xc, axis=1), 6)                        # [T, n, 9] → [lags, n, 9] 逐 env 再平均
        res[tag] = {s: dict(**peaks(f, Pm[:, k]), std=round(float(Xall[:, k].std()), 4),
                            rho=[round(float(x), 2) for x in r[:, :, k].mean(1)]) for k, s in enumerate(SIG)}
        res[tag + "_freqs"] = [round(float(x), 3) for x in f]
    return res


def line(tag, d):
    return "%-22s q_L髋 峰 %5.2fHz 占比 %.2f 重心 %5.2f | gx 峰 %5.2f 占比 %.2f | a_L髋 峰 %5.2f | std q %.4f a %.3f gx %.4f | ρ(q_L髋) %s" % (
        tag, d["q_L髋"]["peak_hz"], d["q_L髋"]["peak_share"], d["q_L髋"]["centroid_hz"], d["gx"]["peak_hz"], d["gx"]["peak_share"],
        d["a_L髋"]["peak_hz"], d["q_L髋"]["std"], d["a_L髋"]["std"], d["gx"]["std"], " ".join("%+.2f" % x for x in d["q_L髋"]["rho"]))


def main():
    only = sys.argv[1] if len(sys.argv) > 1 else None
    jf = DF / "spec_probe.json"
    old = json.loads(jf.read_text(encoding="utf-8")) if jf.is_file() else {}
    real = old.get("real") or real_side()
    print("── 真机(60ms) ──")
    for s in SIG:
        d = real["signals"][s]
        print("   %-7s 峰 %5.2fHz 占比 %.2f 重心 %5.2f 显著度 %5.1f | std %.4f | ρ %s" % (
            s, d["peak_hz"], d["peak_share"], d["centroid_hz"], d["prominence"], d["std"], d["rho"]))
    rows = old.get("rows", [])
    t0 = time.time()
    for name, v, noise in VARIANTS:
        if only and not any(o in name for o in only.split(",")):
            continue
        if any(r["name"] == name for r in rows):
            continue
        lp.CUR.update(jv_lag=None, act_lag=v.get("act_lag"), kp=v.get("kp"), q_lag=None, kd=v.get("kd"), fric=v.get("fric"))
        res = sim_side(v, noise)
        rows = [r for r in rows if r["name"] != name] + [dict(name=name, **v, noise=noise, res=res)]
        print("── 仿真 %-22s (%.0fs) ──" % (name, time.time() - t0))
        print("   [60ms 同口径] " + line(name, res["60ms"]))
        print("   [50Hz 原生 ] " + line(name, res["50Hz"]))
        jf.write_text(json.dumps(dict(real=real, rows=rows), ensure_ascii=False, indent=1), encoding="utf-8")
    print("已写", jf)


if __name__ == "__main__":
    main()
