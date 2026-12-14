#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""舵机通路频率响应探针 (2026-12-14): 仿真里 量"目标 → 关节角"的传递函数, 与真机在 6.1Hz 的实测点对比。

真机实测点怎么来的(servo_resp_real.py): 静站时 stand 策略在 ≈6.1Hz 自激; 自激频点上环路增益=1, 且
  q = H_servo·a 恒成立(a 就是舵机的输入) → 该频点上 关节角/目标 的跨谱 = 舵机+延迟通路的传递函数。
  26 段活数据, 相干 0.81-0.96: 左髋俯仰 |H|0.16 滞后 162° | 左踝 0.18 / 147° | 左膝 0.12 / 159°。
仿真做法: 在役 stand 策略照常平衡, 另在目标上叠加已知正弦 u (幅 0.06 rad, 2-8Hz), 注入能量所在频点上
  关系 q = H·a 同样成立(a 含策略的反应, 不影响该关系) → 互谱 A*·Q / 自谱 A·A* 得 H(f)。
  同时给出策略自身在该频点的反馈 P = (a−u)/q, 与真机的 A/Q ≈ 6.25∠162°(左髋) 对照 —— 策略是同一个 ONNX,
  P 应当一致; 若 P 一致而 H 不一致, 差别就在舵机/腿这一侧。
变体: 舵机增益 ×1/1.3/1.6/2/3.2, 反电动势阻尼 ×0.5/×0.25, 干摩擦 ×0.5/×0.1, 指令延迟常数 9 步。
只读。写 servo_freq_probe.json。用法: python servo_freq_probe.py [变体名子串,…]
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
JOINTS = [("L髋俯仰", 2), ("L膝", 3), ("L踝", 4), ("R髋俯仰", 11), ("R膝", 12)]
FREQS = [2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0]
AMP = 0.06
REP = 4
REAL61 = {"L髋俯仰": (0.16, 162), "L膝": (0.12, 159), "L踝": (0.18, 147), "R髋俯仰": (0.15, 155), "R膝": (0.13, 170)}
REAL_P61 = {"L髋俯仰": (6.25, 162)}       # 真机 6.1Hz 策略反馈 A/Q: 模 6.25, 超前 162°
VARIANTS = [
    ("base ×1.0", dict()),
    ("kp ×1.3", dict(kp=1.3)),
    ("kp ×1.6", dict(kp=1.6)),
    ("kp ×2.0", dict(kp=2.0)),
    ("kp ×3.2", dict(kp=3.2)),
    ("kd ×0.5", dict(kd=0.5)),
    ("kd ×0.25", dict(kd=0.25)),
    ("fric ×0.5", dict(fric=0.5)),
    ("fric ×0.1", dict(fric=0.1)),
    ("延迟常数 9 步", dict(act_lag=(9, 9))),
]


def run_variant(v):
    nJ, nF = len(JOINTS), len(FREQS)
    N = nJ * nF * REP
    torch.manual_seed(3)
    _, home_stand, _ = hg.contract_home(hg.STAND_SHA)
    env = vb.build_env(N, DEV, 0)           # loop_probe 导入时已把 vb.build_env 换成带覆盖的版本(只返回 env)
    _a0 = env.scene["robot"].actuators[0]
    eff = dict(kp=float(_a0.kp_scale.flatten()[0]), kd=float(_a0.kd_scale.flatten()[0]),
               fric=lp.CUR["fric"], act_lag=lp.CUR["act_lag"])
    bench = vb.Bench(env)
    servo_idx = [i for i, nm in enumerate(bench.robot.joint_names) if not nm.startswith("passive_")]
    home_env = bench.robot.data.default_joint_pos[0, servo_idx].detach().float().cpu()
    net = cg.WrappedNet(hg.Net(dg.DualOnnxMLP(str(hg.STAND), DEV), home_stand, home_env, DEV), N)
    cg.OPT.update(jv=0.0, av=0.0, alpha=None, carry=True, ou_tau=0.0, prop=0.0)
    ids = torch.arange(N, device=DEV)
    jid = (ids // (nF * REP))                    # 关节号
    fid = (ids // REP) % nF                      # 频率号
    col = torch.tensor([c for _, c in JOINTS], device=DEV)[jid]
    fr = torch.tensor(FREQS, device=DEV)[fid]
    env.reset()
    zero3, body = torch.zeros(N, 3, device=DEV), torch.zeros(N, 6, device=DEV)
    bench.set_commands(zero3, body)
    obs = bench.refresh_obs()
    T0, T1 = 50, 250                             # 先稳定 1s, 再注入 5s
    A_tot, A_pol, U, Q, TL = [], [], [], [], []
    for t in range(T0 + T1):
        a = net.act(obs["actor"], ids)
        if t >= T0:
            tt = float(t - T0)
            u = torch.zeros(N, 14, device=DEV)
            u[:, :] = 0.0
            u.scatter_(1, col[:, None], (AMP * torch.sin(2 * np.pi * fr * tt))[:, None])
            A_pol.append(a.clone())
            U.append(u.clone())
            a = a + u
        A_tot.append(a.clone())
        obs, *_ = env.step(a)
        bench.set_commands(zero3, body)
        Q.append(bench.robot.data.joint_pos[:, servo_idx].clone())
        TL.append(bench.state()["tilt"].clone())
    At = torch.stack(A_tot)[T0 + 50:].cpu().numpy()       # 分析后 4s(丢注入后前 1s 的过渡)
    Qt = (torch.stack(Q)[T0 + 50:] - home_env.to(DEV)[None, None, :]).cpu().numpy()
    Ut = torch.stack(U)[50:].cpu().numpy()
    Pt = (torch.stack(A_pol)[50:]).cpu().numpy()
    tl = torch.stack(TL)[T0:].max(0).values.cpu().numpy()
    del env, bench, net
    torch.cuda.empty_cache()
    T = At.shape[0]
    w = np.hanning(T)[:, None, None]
    FA = np.fft.rfft((At - At.mean(0)) * w, axis=0)
    FQ = np.fft.rfft((Qt - Qt.mean(0)) * w, axis=0)
    FU = np.fft.rfft(Ut * w, axis=0)
    FP = np.fft.rfft((Pt - Pt.mean(0)) * w, axis=0)
    fres = np.fft.rfftfreq(T, 0.02)
    jid_np, fid_np = jid.cpu().numpy(), fid.cpu().numpy()
    out = {}
    for jn, c in JOINTS:
        out[jn] = {}
        for f0 in FREQS:
            i = int(np.argmin(np.abs(fres - f0)))
            m = (jid_np == [k for k, (_, cc) in enumerate(JOINTS) if cc == c][0]) & (fid_np == FREQS.index(f0))
            assert int(m.sum()) == REP, (jn, f0, int(m.sum()))
            a = FA[i, m, c]; q = FQ[i, m, c]; u = FU[i, m, c]; p = FP[i, m, c]
            H = (np.conj(u) * q).mean() / (np.conj(u) * a).mean()      # 以注入 u 为外参考: S_uq / S_ua
            P = (np.conj(q) * p).mean() / (np.conj(q) * q).mean()       # 策略输出(不含注入)/关节角
            G = (np.conj(u) * q).mean() / (np.conj(u) * u).mean()       # 注入→关节角 闭环
            out[jn]["%.1f" % f0] = dict(H_abs=round(float(abs(H)), 3), H_lag=round(float(-np.degrees(np.angle(H))), 0),
                                       P_abs=round(float(abs(P)), 2), P_lead=round(float(np.degrees(np.angle(P))), 0),
                                       G_abs=round(float(abs(G)), 3))
    return eff, out, float(tl.mean()), float((tl > 30).mean() * 100)


def main():
    only = sys.argv[1] if len(sys.argv) > 1 else None
    jf = DF / "servo_freq_probe.json"
    old = json.loads(jf.read_text(encoding="utf-8")) if jf.is_file() else {}
    rows = old.get("rows", [])
    print("真机 6.1Hz 实测点(舵机+延迟通路): " + " | ".join("%s |H|%.2f 滞后%.0f°" % (k, v[0], v[1]) for k, v in REAL61.items()))
    print("真机 6.1Hz 策略反馈 A/Q: " + " | ".join("%s |P|%.2f 超前%.0f°" % (k, v[0], v[1]) for k, v in REAL_P61.items()))
    t0 = time.time()
    for name, v in VARIANTS:
        if only and not any(o in name for o in only.split(",")):
            continue
        if any(r["name"] == name for r in rows):
            continue
        lp.CUR.update(jv_lag=None, act_lag=v.get("act_lag"), kp=v.get("kp"), q_lag=None, kd=v.get("kd"), fric=v.get("fric"))
        eff, out, tilt, fell = run_variant(v)
        rows = [r for r in rows if r["name"] != name] + [dict(name=name, **v, eff=eff, res=out, tilt_mean=tilt, fell_pct=fell)]
        print("── %-14s (%.0fs) 生效参数 kd=%s fric=%s kp=%s lag=%s | 倾角均值 %.1f° 倾角>30° 占 %.0f%%" % (
            name, time.time() - t0, eff.get("kd"), eff.get("fric"), eff.get("kp"), eff.get("act_lag"), tilt, fell), flush=True)
        for jn, _ in JOINTS:
            print("     %-7s " % jn + " | ".join("%sHz |H|%.2f 滞%3.0f° P%.1f∠%+4.0f°" % (
                f0, r["H_abs"], r["H_lag"], r["P_abs"], r["P_lead"]) for f0, r in out[jn].items() if float(f0) in (3.0, 4.0, 5.0, 6.0, 7.0, 8.0)),
                flush=True)
        jf.write_text(json.dumps(dict(real_61=REAL61, real_P61=REAL_P61, rows=rows), ensure_ascii=False, indent=1), encoding="utf-8")
    print("已写", jf)


if __name__ == "__main__":
    main()
