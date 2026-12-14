#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""全速率黑匣子 (v4 + v5) 分析 (2026-12-14)。鸭子开机、打完 v4/v5 补丁、录完"静站 + 行驶 → 松杆"后,
把 raw/ev_*.json.gz 拉回本机跑这个脚本 —— 回答 §8.9 留下的四个问题:

 ① 静站时关节速度观测 (d.v) 的噪声: std、自相关 ρ1..ρ6 (50 Hz)、与"位置差分速度"的残差 (残差才是观测噪声,
    速度寄存器里还有腿在抖的真实运动); 并扫 0..3 拍的延迟对齐, 估速度观测的真实延迟拍数。
 ② 陀螺 / 重力的振动: std、谱峰 —— 与 stand 槽目标 tg15 的谱峰对照 (60 ms 采样时的 6.11 Hz 混叠到此为止)。
 ③ 每次 walk → stand 交接: 交接后 0.5 s 目标抖动、是否摔、交接时刻的状态 (倾角 / 速度 RMS / 陀螺 / 有效指令)。
 ④ 控制环: 帧间隔分布、loop.hz / missed / elapsed_ms_max。

帧格式 (patch_blackbox_v4.py / v5): policy, q15, tg15, tilt, gx, gy, V_min, wall,
    d = {v 关节速度[15], cur, gyro[3], quat[4], cmd[3], eff[3], loop {hz, missed, elapsed_ms_max, ticks, ...}}。
上游没发布的字段是 None —— 这里一律跳过并报告"缺", 不补零。
用法: python analyze_v5.py [raw 目录] [--json 输出路径]
"""
import glob
import gzip
import json
import sys
from pathlib import Path

import numpy as np

RAW = Path(r"E:\duck_work\decel_fall\raw")
OUT = Path(r"E:\duck_work\decel_fall\v5_analysis.json")
SKILLS = ("roulad", "kick", "ground", "sit", "pick", "spin", "swizzle", "crouch", "ground_pick")
LEG = [2, 3, 4, 12, 13, 14]                      # 线序: L 髋俯仰/膝/踝, R 髋俯仰/膝/踝 (全 15 关节时右踝在 14)
LEG_NAMES = ["L髋俯仰", "L膝", "L踝", "R髋俯仰", "R膝", "R踝"]


def arr(frames, key, n=None):
    """从一串帧里取一个定长数值列表 → [T, n]; 任何一帧缺失/长度不对就返回 None。"""
    rows = []
    for f in frames:
        x = f
        for k in key.split("."):
            x = (x or {}).get(k) if isinstance(x, dict) else None
        if not isinstance(x, (list, tuple)):
            return None
        rows.append(list(x))
    a = np.array(rows, dtype=np.float64)
    return a if n is None or a.shape[1] >= n else None


def acf(x, lags=6):
    x = x - x.mean()
    v = float((x * x).mean())
    return [float((x[:-l] * x[l:]).mean() / v) if v > 1e-12 else 0.0 for l in range(1, lags + 1)]


def peak_freqs(x, dt, fmin=0.5, fmax=25.0, top=3):
    """周期图 (Hann) 的前几个谱峰: (频率 Hz, 占比 = 峰功率 / 总功率)。"""
    x = np.asarray(x, dtype=np.float64)
    x = x - x.mean()
    n = len(x)
    if n < 32 or not np.isfinite(x).all() or float((x * x).sum()) < 1e-14:
        return []
    w = np.hanning(n)
    p = np.abs(np.fft.rfft(x * w)) ** 2
    f = np.fft.rfftfreq(n, dt)
    tot = float(p.sum()) or 1.0
    m = (f >= fmin) & (f <= fmax)
    idx = np.where(m)[0]
    out = []
    for i in idx:
        if 0 < i < len(p) - 1 and p[i] >= p[i - 1] and p[i] >= p[i + 1]:
            out.append((float(f[i]), float(p[i] / tot)))
    out.sort(key=lambda t: -t[1])
    return out[:top]


def med_dt(frames):
    w = [f.get("wall") for f in frames]
    d = np.array([b - a for a, b in zip(w[:-1], w[1:]) if a and b])
    return float(np.median(d)) if len(d) else float("nan"), d


def quiet_segments(frames, min_len=150):
    """stand 槽、倾角 <5°、有效指令近零 (没有 eff 字段就不看指令) 的连续段。"""
    segs, cur = [], []
    for i, f in enumerate(frames):
        pol = str(f.get("policy") or "")
        eff = (f.get("d") or {}).get("eff")
        ok = (pol.startswith("stand") and not any(s in pol for s in SKILLS) and f.get("tilt") is not None
              and abs(f["tilt"]) < 5.0 and (eff is None or max(abs(float(x)) for x in eff) < 0.01)
              and f.get("d") is not None and f["d"].get("v") is not None)
        if ok:
            cur.append(f)
        else:
            if len(cur) >= min_len:
                segs.append(cur)
            cur = []
    if len(cur) >= min_len:
        segs.append(cur)
    return segs


def velocity_noise(frames, dt):
    """① 关节速度观测噪声: 残差 = v_t − (q_{t+k} − q_t)/dt, k 扫 1..4 拍取方差最小 → 观测延迟。"""
    V = arr(frames, "d.v", 15)
    Q = arr(frames, "q15", 15)
    if V is None or Q is None:
        return None
    T = min(len(V), len(Q))
    V, Q = V[:T], Q[:T]
    res = {}
    for name, j in zip(LEG_NAMES, LEG):
        best = None
        for k in (1, 2, 3, 4):
            dq = (Q[k:, j] - Q[:-k, j]) / (k * dt)
            r = V[:-k, j] - dq
            s = float(np.std(r))
            if best is None or s < best[1]:
                best = (k, s, r)
        k, s, r = best
        res[name] = dict(v_std=round(float(V[:, j].std()), 3), resid_std=round(s, 3),
                         resid_rho=[round(x, 2) for x in acf(r, 6)],
                         v_peak=[(round(a, 2), round(b, 2)) for a, b in peak_freqs(V[:, j], dt)],
                         obs_lag_ticks=k)
    return res


def vibration(frames, dt):
    """② 陀螺 / 重力 / 目标 / 关节角 的 std 与谱峰。"""
    out = {}
    G = arr(frames, "d.gyro", 3)
    if G is not None:
        out["gyro_std"] = [round(float(x), 3) for x in G.std(0)]
        out["gyro_peak"] = [[(round(a, 2), round(b, 2)) for a, b in peak_freqs(G[:, c], dt)] for c in range(3)]
    gx = np.array([f["gx"] for f in frames if f.get("gx") is not None], dtype=np.float64)
    gy = np.array([f["gy"] for f in frames if f.get("gy") is not None], dtype=np.float64)
    if len(gx) == len(frames) and len(gx) > 32:
        out["gravity_xy_std"] = [round(float(gx.std()), 4), round(float(gy.std()), 4)]
        out["gravity_peak"] = [[(round(a, 2), round(b, 2)) for a, b in peak_freqs(gx, dt)],
                               [(round(a, 2), round(b, 2)) for a, b in peak_freqs(gy, dt)]]
    TG = arr(frames, "tg15", 15)
    Q = arr(frames, "q15", 15)
    if TG is not None:
        out["target_std"] = [round(float(TG[:, j].std()), 3) for j in LEG]
        out["target_peak"] = [[(round(a, 2), round(b, 2)) for a, b in peak_freqs(TG[:, j], dt)] for j in LEG]
    if Q is not None:
        out["joint_std"] = [round(float(Q[:, j].std()), 3) for j in LEG]
        out["joint_peak"] = [[(round(a, 2), round(b, 2)) for a, b in peak_freqs(Q[:, j], dt)] for j in LEG]
    return out


def handovers(frames, dt):
    """③ 每次 walk → stand 交接。"""
    TG = arr(frames, "tg15", 15)
    V = arr(frames, "d.v", 15)
    G = arr(frames, "d.gyro", 3)
    E = arr(frames, "d.eff", 3)
    H = int(round(0.5 / dt))
    out = []
    for i in range(1, len(frames) - 2 * H):
        if not (str(frames[i].get("policy") or "").startswith("stand") and str(frames[i - 1].get("policy") or "").startswith("walk")):
            continue
        fell, skill, t_fall = False, False, None
        for k in range(2 * H):
            pol = str(frames[i + k].get("policy") or "")
            if any(s in pol for s in SKILLS):
                skill = True
                break
            t = frames[i + k].get("tilt")
            if t is not None and t > 45:
                fell, t_fall = True, k * dt
                break
        rec = dict(i=i, tilt_at=float(frames[i]["tilt"]) if frames[i].get("tilt") is not None else None,
                   vmin=frames[i].get("V_min"), cls="技能" if skill else ("摔" if fell else "没摔"), t_fall_s=t_fall)
        if TG is not None:
            seg = TG[i:i + H, LEG]
            rec["post_dtarget_absmax"] = round(float(np.abs(np.diff(seg, axis=0)).max()), 3)
            rec["post_dtarget_rms"] = round(float(np.sqrt((np.diff(seg, axis=0) ** 2).mean())), 3)
            pre = TG[i - H:i, LEG]
            rec["pre_dtarget_rms"] = round(float(np.sqrt((np.diff(pre, axis=0) ** 2).mean())), 3)
        if V is not None:
            rec["v_rms_at"] = round(float(np.sqrt((V[max(0, i - 5):i + 1] ** 2).mean())), 2)
            rec["v_absmax_at"] = round(float(np.abs(V[i]).max()), 2)
        if G is not None:
            rec["gyro_absmax_at"] = round(float(np.abs(G[i]).max()), 2)
        if E is not None:
            rec["eff_at"] = [round(float(x), 3) for x in E[i]]
        out.append(rec)
    return out


def loop_health(frames):
    """④ 控制环。"""
    hz, missed, emax, ticks = [], [], [], []
    for f in frames:
        lp = f.get("loop") or (f.get("d") or {}).get("loop") or {}
        if lp.get("hz") is not None:
            hz.append(float(lp["hz"]))
        if lp.get("missed") is not None:
            missed.append(float(lp["missed"]))
        if lp.get("elapsed_ms_max") is not None:
            emax.append(float(lp["elapsed_ms_max"]))
        if lp.get("ticks") is not None:
            ticks.append(int(lp["ticks"]))
    d = np.diff(ticks) if len(ticks) > 1 else np.array([])
    return dict(hz_med=float(np.median(hz)) if hz else None, missed_max=float(max(missed)) if missed else None,
                elapsed_ms_max=float(max(emax)) if emax else None,
                ticks_step_counts={int(k): int(v) for k, v in zip(*np.unique(d, return_counts=True))} if len(d) else None)


def analyze_event(path):
    fs = json.loads(gzip.open(path, "rb").read().decode("utf-8"))["frames"]
    dt, dts = med_dt(fs)
    if not np.isfinite(dt) or dt <= 0:
        return None
    dt = float(np.clip(dt, 0.005, 0.1))
    rep = dict(event=Path(path).name, n_frames=len(fs), dt_med=round(dt, 4),
               dt_p5_p95=[round(float(np.percentile(dts, 5)), 4), round(float(np.percentile(dts, 95)), 4)],
               has_v=sum(1 for f in fs if (f.get("d") or {}).get("v") is not None),
               has_gyro=sum(1 for f in fs if (f.get("d") or {}).get("gyro") is not None))
    segs = quiet_segments(fs)
    rep["n_quiet_segments"] = len(segs)
    rep["n_quiet_frames"] = int(sum(len(s) for s in segs))
    if segs:
        q = segs[0]                                   # 最长/第一段足够估计噪声; 多段在汇总时合并
        rep["quiet"] = dict(frames=len(q), velocity_noise=velocity_noise(q, dt), vibration=vibration(q, dt))
    rep["handovers"] = handovers(fs, dt)
    rep["loop"] = loop_health(fs)
    return rep


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    raw = Path(args[0]) if args else RAW
    if "--json" in sys.argv:
        global OUT
        OUT = Path(sys.argv[sys.argv.index("--json") + 1])
    files = sorted(glob.glob(str(raw / "ev_*.json.gz")))
    print("事件文件 %d 个: %s" % (len(files), raw))
    reports = [r for r in (analyze_event(p) for p in files) if r]
    lines = []

    def say(s=""):
        lines.append(s)

    say("== 全速率黑匣子分析 (%d 个事件, 帧间隔中位 %s s) ==" % (len(reports), sorted({r["dt_med"] for r in reports})))
    dt = reports[0]["dt_med"] if reports else 0.02
    # ① 汇总各事件静站段的噪声 (按静站帧数加权)
    vn_all = {}
    for r in reports:
        vn = (r.get("quiet") or {}).get("velocity_noise")
        if not vn:
            continue
        for name, d in vn.items():
            vn_all.setdefault(name, []).append((r["quiet"]["frames"], d))
    say("① 静站时关节速度观测 (d.v):  std | 残差 std (= v − Δq/dt, 才是观测噪声) | 残差 ρ1..ρ6 | 速度谱峰 Hz(占比) | 观测延迟拍")
    for name in LEG_NAMES:
        xs = vn_all.get(name)
        if not xs:
            continue
        w = np.array([n for n, _ in xs], dtype=np.float64)
        f = lambda key: float(np.sum([wi * d[key] for wi, (_, d) in zip(w, xs)]) / w.sum())
        rho = np.average(np.array([d["resid_rho"] for _, d in xs]), axis=0, weights=w)
        lag = min(xs, key=lambda t: t[1]["resid_std"])[1]["obs_lag_ticks"]
        peak = max(xs, key=lambda t: t[0])[1]["v_peak"][:2]
        say("   %-7s v std %.2f | 残差 std %.2f | ρ %s | 峰 %s | 延迟 %d 拍" % (
            name, f("v_std"), f("resid_std"), " ".join("%+.2f" % x for x in rho), peak, lag))
    if not vn_all:
        say("   (没有带 d.v 的静站段 —— v4 补丁没打上, 或 publish_velocity_and_load 关着, 或没有静站数据)")
    # ② 振动
    vib = [(r["quiet"]["frames"], r["quiet"]["vibration"]) for r in reports if (r.get("quiet") or {}).get("vibration")]
    say("② 静站振动 (帧数最多的一段):")
    if vib:
        v = max(vib, key=lambda t: t[0])[1]
        for k in ("gyro_std", "gyro_peak", "gravity_xy_std", "gravity_peak", "target_std", "target_peak", "joint_std", "joint_peak"):
            if k in v:
                say("   %-14s %s" % (k, v[k]))
    # ③ 交接
    hs = [(Path(r["event"]).name[3:22], h) for r in reports for h in r["handovers"]]
    nf = sum(1 for _, h in hs if h["cls"] == "摔")
    say("③ walk→stand 交接 %d 次: 摔 %d / 技能 %d / 没摔 %d" % (
        len(hs), nf, sum(1 for _, h in hs if h["cls"] == "技能"), sum(1 for _, h in hs if h["cls"] == "没摔")))
    for key in ("post_dtarget_rms", "post_dtarget_absmax", "pre_dtarget_rms", "v_rms_at", "v_absmax_at", "gyro_absmax_at", "tilt_at"):
        for cls in ("摔", "没摔"):
            xs = [h[key] for _, h in hs if h["cls"] == cls and h.get(key) is not None]
            if xs:
                say("   %-20s %-4s 中位 %.3f  最大 %.3f  (n=%d)" % (key, cls, float(np.median(xs)), float(max(xs)), len(xs)))
    # ④ 环路
    say("④ 控制环 (各事件):")
    for r in reports:
        say("   %s  hz %s  missed_max %s  elapsed_ms_max %s  ticks 步长计数 %s" % (
            r["event"][3:22], r["loop"]["hz_med"], r["loop"]["missed_max"], r["loop"]["elapsed_ms_max"], r["loop"]["ticks_step_counts"]))
    text = "\n".join(lines)
    print(text)
    OUT.write_text(json.dumps(dict(timestamp=__import__("time").strftime("%Y-%m-%d %H:%M:%S"), reports=reports),
                              ensure_ascii=False, indent=1), encoding="utf-8")
    (OUT.with_suffix(".txt")).write_text(text, encoding="utf-8")
    print("已写", OUT, "和", OUT.with_suffix(".txt"))


if __name__ == "__main__":
    main()
