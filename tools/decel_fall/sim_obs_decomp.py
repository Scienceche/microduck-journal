#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""仿真观测分解 (2026-12-14, 只读): 验证"ONNX 线性增益矩阵能否解释策略自己的目标振荡"这个方法。

背景: 真机黑匣子里 6.1Hz 目标幅值 0.147rad(校正后), 用 ONNX 增益矩阵 × 实测关节角/倾角 只能预测出一半且不相干
      (real_mode_shape.py C)。但真机没记 陀螺/关节速度, 且 60ms 采样会混叠 —— 这个"解释不了"可能是方法本身不成立。
做法: 同一在役 stand 策略在仿真静站 96 env×300 拍, 存下全部 61 维观测(50Hz, 无混叠)与动作;
      在目标谱的共振线频点上, 用 ONNX 在同一频率的增益矩阵(14 关节位置+速度、14 关节速度单独、3 陀螺、gx/gy)
      去预测每个 env 的目标复幅, 与实测比: 模比 / 相位差 / 相干, 并按通道组拆贡献。
      仿真里若 模比≈1、相干≈1 → 方法成立, 真机上不成立就是真机的信息缺失; 仿真里也不成立 → 方法不成立, 真机结论作废。
变体: base(速度观测白噪声 2.5)、舵机 kp ×1.3(同噪声)、base 无噪声。
写 spec_obs/<变体>.npz 与 spec_obs/decomp.json。
"""
import json
import sys
import time
from pathlib import Path

import numpy as np
import torch

DF = Path(r"E:\duck_work\decel_fall")
sys.path.insert(0, str(DF))
import loop_probe as lp  # noqa: E402
import decel_capture_gate as cg  # noqa: E402
import decel_gate as dg  # noqa: E402
import decel_handover_gate as hg  # noqa: E402

vb = cg.vb
DEV = "cuda:0"
OUT = DF / "spec_obs"
LEGS = [("L髋俯仰", 2), ("L膝", 3), ("L踝", 4), ("R髋俯仰", 11), ("R膝", 12)]
VARIANTS = [
    ("base", dict(), 2.5),
    ("kp1.3", dict(kp=1.3), 2.5),
    ("base_noisefree", dict(), 0.0),
] + [("grid_kp%g_n%g" % (k, n), dict(kp=k), n) for k in (1.0, 1.3, 1.6) for n in (0.25, 1.0, 2.5, 4.0)]
DECOMP = ("base", "kp1.3", "base_noisefree")
REAL60 = {"a_L髋": dict(peak_hz=6.11, peak_share=0.21, prominence=5.8, std=0.1965, rho=[-0.34, 0.01, 0.16, -0.2, 0.05, -0.0]),
          "q_L髋": dict(peak_hz=6.11, peak_share=0.17, prominence=4.0, std=0.0414, rho=[0.08, 0.07, 0.19, -0.11, 0.07, 0.02]),
          "a_L踝": dict(peak_hz=6.11, peak_share=0.21, prominence=5.6, std=0.1997),
          "gx": dict(peak_hz=0.56, peak_share=0.26, prominence=11.2, std=0.0475), "gy": dict(std=0.0313)}


def window_stats(OBS, ACT):
    """真机同口径: 60ms 抽取(stride 3), 30 帧窗(步长 10 帧), 每窗去均值+Hann 周期图, 跨窗平均。"""
    S = slice(60, 300)
    X50 = np.concatenate([ACT[S][:, :, [2, 4]], OBS[S][:, :, 6 + 2:6 + 3], OBS[S][:, :, 3:5]], axis=2)   # a_L髋, a_L踝, q_L髋(相对), gx, gy
    X = X50[::3]                                                      # [80, n, 5]
    T = X.shape[0]
    wins = []
    for s0 in range(0, T - 30 + 1, 10):
        wins.append(X[s0:s0 + 30])
    Wn = np.stack(wins)                                               # [w, 30, n, 5]
    w = np.hanning(30)
    f = np.fft.rfftfreq(30, 0.06)
    P = np.zeros((len(f), 5))
    R = np.zeros((6, 5))
    for wi in range(Wn.shape[0]):
        for e in range(Wn.shape[2]):
            x = Wn[wi, :, e, :]
            x = x - x.mean(0, keepdims=True)
            P += np.abs(np.fft.rfft(x * w[:, None], axis=0)) ** 2 / (30 * (w ** 2).sum())
            v = np.maximum((x * x).mean(0), 1e-30)
            for l in range(6):
                R[l] += (x[:-l - 1] * x[l + 1:]).mean(0) / v
    P /= Wn.shape[0] * Wn.shape[2]
    R /= Wn.shape[0] * Wn.shape[2]
    out = {}
    for k, nm in enumerate(("a_L髋", "a_L踝", "q_L髋", "gx", "gy")):
        m = P[:, k]
        i = int(np.argmax(m[1:]) + 1)
        tot = m[1:].sum()
        out[nm] = dict(peak_hz=round(float(f[i]), 2), peak_share=round(float(m[i] / tot), 3) if tot > 0 else 0.0,
                       prominence=round(float(m[i] / max(np.median(m[1:]), 1e-30)), 1),
                       std=round(float(X.reshape(-1, 5)[:, k].std()), 4), rho=[round(float(v), 2) for v in R[:, k]])
    return out


def stat_line(tag, d):
    a, q, g = d["a_L髋"], d["q_L髋"], d["gx"]
    return "%-22s a_L髋 峰 %5.2f 占比 %.2f 显著 %4.1f std %.4f ρ %s | q_L髋 峰 %5.2f 占比 %.2f 显著 %4.1f std %.4f | gx std %.4f" % (
        tag, a["peak_hz"], a["peak_share"], a["prominence"], a["std"], " ".join("%+.2f" % x for x in a["rho"]),
        q["peak_hz"], q["peak_share"], q["prominence"], q["std"], g["std"])


def sim_run(v, noise):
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
    O, A = [], []
    for _ in range(T):
        O.append(obs["actor"].clone())
        a = net.act(obs["actor"], ids)
        A.append(a.clone())
        obs, *_ = env.step(a)
        bench.set_commands(zero3, body)
    del env, bench, net
    torch.cuda.empty_cache()
    return torch.stack(O).cpu().numpy(), torch.stack(A).cpu().numpy()      # [T, n, 61], [T, n, 14]


def onnx_gains(f, T=240):
    """ONNX 对 33 条输入在频率 f 的复增益 [5 输出, 33 输入]。T 拍测量, f·T·0.02 取整数周期。"""
    fn = dg.DualOnnxMLP(str(hg.STAND), "cpu")
    ch = [("posvel", k) for k in range(14)] + [("vel", k) for k in range(14)] + [("gyro", 0), ("gyro", 1), ("gyro", 2), ("grav", 3), ("grav", 4)]
    N = len(ch)
    DTp, TS, TM = 0.02, 200, T
    x0 = torch.zeros(N, 61)
    x0[:, 5] = -1.0
    last = torch.zeros(N, 14)
    out = []
    w = 2 * np.pi * f
    with torch.no_grad():
        for t in range(TS + TM):
            s, v = np.sin(w * t * DTp), w * np.cos(w * (t - 1) * DTp)
            x = x0.clone()
            for k, (kind, j) in enumerate(ch):
                if kind == "posvel":
                    x[k, 6 + j] = torch.tensor(s, dtype=torch.float32)
                    x[k, 20 + j] = torch.tensor(v, dtype=torch.float32)
                elif kind == "vel":
                    x[k, 20 + j] = torch.tensor(v, dtype=torch.float32)
                else:
                    x[k, j] = torch.tensor(s, dtype=torch.float32)
            x[:, 34:48] = last
            last = fn(x)
            out.append(last.clone())
    O = torch.stack(out)[TS:].numpy()
    tt = np.arange(TM) * DTp
    ref = np.exp(-1j * w * tt)
    xf = 2 * (np.sin(w * tt) * ref).mean()
    vf = 2 * (w * np.cos(w * (tt - 1) * DTp) * ref).mean()
    G = np.zeros((5, N), dtype=complex)
    for i, (_, c) in enumerate(LEGS):
        for k, (kind, _) in enumerate(ch):
            G[i, k] = 2 * (O[:, k, c] * ref).mean() / (xf if kind in ("posvel", "gyro", "grav") else vf)
    return G


def spec(X):
    """X: [T, n, D] → 复谱 [F, n, D] (去均值, Hann; 归一成 正弦复幅 = 2|X|/sum(w))."""
    T = X.shape[0]
    X = X - X.mean(0, keepdims=True)
    w = np.hanning(T)
    return np.fft.rfft(X * w[:, None, None], axis=0) * 2 / w.sum()


def rms(z):
    return float(np.sqrt((np.abs(z) ** 2).mean()))


def analyze(name, OBS, ACT):
    S = slice(60, 300)
    f = np.fft.rfftfreq(S.stop - S.start, 0.02)
    SA, SO = spec(ACT[S]), spec(OBS[S])
    band = (f >= 3.0) & (f <= 9.0)
    pa = (np.abs(SA[:, :, 2]) ** 2).mean(1)
    pk = int(np.argmax(np.where(band, pa, 0)))
    fpk = float(f[pk])
    G = onnx_gains(fpk, S.stop - S.start)
    Q, V, W, GR = SO[:, :, 6:20], SO[:, :, 20:34], SO[:, :, 0:3], SO[:, :, 3:5]
    M = np.stack([SA[:, :, c] for _, c in LEGS], axis=-1)                 # [F, n, 5]
    # 位置通道的增益是"位置+一致速度"一起测的, 所以速度通道只补 噪声/不一致 的残差部分: V − jωQ
    w = 2 * np.pi * fpk
    resid = V - 1j * w * Q
    parts = {
        "腿关节位置(5)": sum(Q[:, :, k][:, :, None] * G[:, k][None, :] for k in (2, 3, 4, 11, 12)),
        "髋偏航/侧倾(4)": sum(Q[:, :, k][:, :, None] * G[:, k][None, :] for k in (0, 1, 9, 10)),
        "颈+头(4)": sum(Q[:, :, k][:, :, None] * G[:, k][None, :] for k in (5, 6, 7, 8)),
        "关节速度残差(14)": sum(resid[:, :, k][:, :, None] * G[:, 14 + k][None, :] for k in range(14)),
        "陀螺(3)": sum(W[:, :, k][:, :, None] * G[:, 28 + k][None, :] for k in range(3)),
        "倾角 gx/gy": GR[:, :, 0][:, :, None] * G[:, 31][None, :] + GR[:, :, 1][:, :, None] * G[:, 32][None, :],
    }
    pred = sum(parts.values())
    m, p = M[pk], pred[pk]
    out = dict(peak_hz=fpk, outputs={})
    print("── %s: 目标(L髋)共振线 %.2fHz ──" % (name, fpk))
    for i, (nm, _) in enumerate(LEGS):
        cr = (p[:, i] * np.conj(m[:, i])).mean()
        coh = abs(cr) ** 2 / max(rms(p[:, i]) ** 2 * rms(m[:, i]) ** 2, 1e-30)
        out["outputs"][nm] = dict(pred=rms(p[:, i]), meas=rms(m[:, i]), ratio=rms(p[:, i]) / max(rms(m[:, i]), 1e-12),
                                  phase=float(np.degrees(np.angle(cr))), coh=float(coh))
        print("   %-7s 预测 %.4f 实测 %.4f 模比 %.2f 相位差 %+4.0f° 相干 %.2f" % (nm, rms(p[:, i]), rms(m[:, i]), rms(p[:, i]) / max(rms(m[:, i]), 1e-12), np.degrees(np.angle(cr)), coh))
    print("   各通道组对 L髋目标共振线的贡献幅值: " + " | ".join("%s %.4f" % (k, rms(v[pk, :, 0])) for k, v in parts.items()))
    nm_of = {c: nm for nm, c in LEGS}
    print("   实测共振线复幅: " + " ".join("%s q %.4f" % (nm_of[k], rms(Q[pk, :, k])) for k in (2, 3, 4, 11, 12))
          + " | 陀螺 %.3f %.3f %.3f | gx %.4f gy %.4f" % (rms(W[pk, :, 0]), rms(W[pk, :, 1]), rms(W[pk, :, 2]), rms(GR[pk, :, 0]), rms(GR[pk, :, 1])))
    out["groups"] = {k: rms(v[pk, :, 0]) for k, v in parts.items()}
    out["meas_q"] = {nm_of[k]: rms(Q[pk, :, k]) for k in (2, 3, 4, 11, 12)}
    out["meas_gyro"] = [rms(W[pk, :, k]) for k in range(3)]
    out["meas_grav"] = [rms(GR[pk, :, k]) for k in range(2)]
    return out


def main():
    only = sys.argv[1] if len(sys.argv) > 1 else None
    OUT.mkdir(exist_ok=True)
    jf = OUT / "decomp.json"
    res = json.loads(jf.read_text(encoding="utf-8")) if jf.is_file() else {}
    for name, v, noise in VARIANTS:
        if only and name not in only.split(","):
            continue
        t0 = time.time()
        if not (OUT / (name + ".npz")).is_file():
            lp.CUR.update(jv_lag=None, act_lag=v.get("act_lag"), kp=v.get("kp"), q_lag=None, kd=v.get("kd"), fric=v.get("fric"))
            OBS, ACT = sim_run(v, noise)
            np.savez_compressed(OUT / (name + ".npz"), obs=OBS.astype(np.float32), act=ACT.astype(np.float32))
        d = np.load(OUT / (name + ".npz"))
        ws = window_stats(d["obs"].astype(np.float64), d["act"].astype(np.float64))
        row = dict(variant=v, noise=noise, window60=ws)
        if name in DECOMP:
            row.update(analyze(name, d["obs"].astype(np.float64), d["act"].astype(np.float64)))
        res[name] = row
        res[name]["secs"] = round(time.time() - t0)
        jf.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
        print("   [60ms/30帧 真机同口径] " + stat_line(name, ws))
    print()
    print("【真机同口径对照】")
    print(stat_line("真机", REAL60))
    print("已写", jf)


if __name__ == "__main__":
    main()
