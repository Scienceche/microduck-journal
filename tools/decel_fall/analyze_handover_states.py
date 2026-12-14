#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""真机松杆交接的真实状态 (2026-12-14, 只读): 摔倒的交接 vs 没摔的交接, 差在哪?

背景: 仿真干净条件下 stand 槽能接住 0.2-0.5 m/s、7.2V 以上都不摔; 噪声按真机静站形态校准
      (σ≈2-2.5) 也不足以复现。→ 之前的仿真 CAP 测试起点是"直立站姿 + 纯前向速度",
      而真机松杆那一刻是"行走中、跨步相位中、可能已经前倾"。本脚本量这个。
黑匣子帧 (20Hz): policy, tilt, gx, gy, q[:14], tg[:14], V_min。
  wire 序 q/tg: [左腿5(髋偏航,髋侧摆,髋俯仰,膝,踝), 颈4, 嘴(idx9), 右髋偏航(10), 右髋侧摆(11),
                右髋俯仰(12), 右膝(13)]  ← 右踝被 [:14] 截掉 (已知缺陷)
  HOME_stand: 左髋俯仰 -0.335, 左膝 -0.0049, 左踝 0.3315, 右髋俯仰 0.335, 右膝 0.0049
交接 = 相邻帧 policy 由 walk 变 stand。按交接后 1.0s 内是否 tilt>45° 分"摔/没摔"。
输出: 两组在交接帧的 倾角/重力分量/腿部关节角/目标, 交接后 0.5s 的目标抖动与变化量, 电压, 到摔的时间。
"""
import gzip
import json
from pathlib import Path

import numpy as np

RAW = Path(r"E:\duck_work\decel_fall\raw")
OUT = Path(r"E:\duck_work\decel_fall\handover_states.json")
HOME = {2: -0.335, 3: -0.0049, 4: 0.3315, 12: 0.335, 13: 0.0049}
LEGQ = [("L髋俯仰", 2), ("L膝", 3), ("L踝", 4), ("R髋俯仰", 12), ("R膝", 13)]
FALL_T, FALL_TILT = 20, 45.0     # 交接后 1.0s 内 tilt>45° 算摔
PRE, POST = 10, 10               # 交接前 0.5s / 后 0.5s


def tilt_at(fs, i, k):
    j = i + k
    return fs[j]["tilt"] if 0 <= j < len(fs) and fs[j]["tilt"] is not None else np.nan


rows = []
for p in sorted(RAW.glob("ev_*.json.gz")):
    d = json.loads(gzip.open(p, "rb").read().decode("utf-8"))
    fs = d["frames"]
    for i in range(1, len(fs) - FALL_T):
        if fs[i].get("policy") != "stand" or fs[i - 1].get("policy") != "walk":
            continue
        q, tg = fs[i].get("q") or [], fs[i].get("tg") or []
        if len(q) != 14 or len(tg) != 14 or fs[i]["tilt"] is None:
            continue
        post_t = [tilt_at(fs, i, k) for k in range(FALL_T)]
        fell = any(t > FALL_TILT for t in post_t if not np.isnan(t))
        t_fall = next((k for k, t in enumerate(post_t) if t > FALL_TILT), None)
        # 交接后是否一直留在 stand 槽(有的摔前又被切走/进技能)
        stay = all((fs[i + k].get("policy") in (None, "stand")) for k in range(1, min(FALL_T, len(fs) - i)) if fs[i + k].get("policy") is not None)
        act = lambda f: np.array([f["tg"][k] - HOME.get(k, 0.0) for k in range(14)])  # noqa: E731
        a_post = [act(fs[i + k]) for k in range(POST) if i + k < len(fs) and len(fs[i + k].get("tg") or []) == 14]
        a_pre = [act(fs[i - k]) for k in range(1, PRE + 1) if i - k >= 0 and len(fs[i - k].get("tg") or []) == 14]
        dpost = np.abs(np.diff(np.array(a_post), axis=0)).mean(0) if len(a_post) > 1 else np.full(14, np.nan)
        dpre = np.abs(np.diff(np.array(a_pre[::-1]), axis=0)).mean(0) if len(a_pre) > 1 else np.full(14, np.nan)
        # 目标相对站姿的偏移量: stand 槽接手后想把关节摆到哪 (a = tg - HOME)
        rows.append(dict(
            ev=p.name, i=i, fell=fell, t_fall_s=(t_fall / 20.0 if t_fall is not None else None), stay_in_stand=stay,
            tilt=fs[i]["tilt"], tilt_pre5=np.nanmean([tilt_at(fs, i, -k) for k in range(1, 6)]),
            gx=fs[i]["gx"], gy=fs[i]["gy"], vmin=fs[i]["V_min"],
            tilt_traj=[tilt_at(fs, i, k) for k in range(-5, 13)],
            q_leg={n: q[k] for n, k in LEGQ}, a_leg={n: tg[k] - HOME[k] for n, k in LEGQ},
            q_leg_pre={n: ((fs[i - 1].get("q") or [np.nan] * 14)[k]) for n, k in LEGQ},
            a_first={n: float(a_post[0][k]) for n, k in LEGQ} if a_post else None,
            a_mean_post={n: float(np.mean([a[k] for a in a_post])) for n, k in LEGQ},
            a_max_post={n: float(np.max([np.abs(a[k]) for a in a_post])) for n, k in LEGQ},
            tgt_step_at_switch={n: tg[k] - fs[i - 1]["tg"][k] for n, k in LEGQ} if len(fs[i - 1].get("tg") or []) == 14 else None,
            dpost_leg={n: float(dpost[k]) for n, k in LEGQ}, dpre_leg={n: float(dpre[k]) for n, k in LEGQ},
            a_post0=[float(x) for x in a_post[0][:5]] if a_post else None,
        ))

fell = [r for r in rows if r["fell"]]
ok = [r for r in rows if not r["fell"]]
print("=" * 96)
print("黑匣子 63 个事件里找到 %d 次 walk→stand 交接: 交接后 1s 内摔 %d 次, 没摔 %d 次" % (len(rows), len(fell), len(ok)))


def med(vals):
    v = np.array([x for x in vals if x is not None and not (isinstance(x, float) and np.isnan(x))], dtype=float)
    return (float(np.median(v)), float(np.percentile(v, 25)), float(np.percentile(v, 75)), len(v)) if len(v) else (np.nan,) * 4


def line(name, vals_f, vals_o, fmt="%7.2f"):
    mf, mo = med(vals_f), med(vals_o)
    print("  %-26s 摔: %s (n=%d)    没摔: %s (n=%d)" % (
        name, ("p50 " + fmt + "  [%s, %s]" % (fmt, fmt)) % mf[:3] if len(mf) == 4 else "无数据", mf[-1] if len(mf) == 4 else 0,
        ("p50 " + fmt + "  [%s, %s]" % (fmt, fmt)) % mo[:3] if len(mo) == 4 else "无数据", mo[-1] if len(mo) == 4 else 0))


print("-" * 96)
print("① 交接那一帧的状态")
line("倾角 tilt (°)", [r["tilt"] for r in fell], [r["tilt"] for r in ok])
line("交接前 0.25s 平均倾角 (°)", [r["tilt_pre5"] for r in fell], [r["tilt_pre5"] for r in ok])
line("重力分量 gx", [r["gx"] for r in fell], [r["gx"] for r in ok])
line("重力分量 gy", [r["gy"] for r in fell], [r["gy"] for r in ok])
line("最低舵机电压 V_min (V)", [r["vmin"] for r in fell], [r["vmin"] for r in ok], "%7.2f")
for n, _ in LEGQ:
    line("实测关节角 q " + n, [r["q_leg"][n] for r in fell], [r["q_leg"][n] for r in ok], "%+7.3f")
for n, _ in LEGQ:
    line("目标 a=tg-HOME " + n, [r["a_leg"][n] for r in fell], [r["a_leg"][n] for r in ok], "%+7.3f")

print("-" * 96)
print("② 交接后 0.5s (10 帧) stand 槽的动作")
for n, _ in LEGQ:
    line("目标逐帧变化 |Δa| " + n, [r["dpost_leg"][n] for r in fell], [r["dpost_leg"][n] for r in ok], "%7.3f")
print("  对照: 交接前 0.5s (walk 槽) 的 |Δa|")
for n, _ in LEGQ:
    line("   |Δa| " + n, [r["dpre_leg"][n] for r in fell], [r["dpre_leg"][n] for r in ok], "%7.3f")
print("  交接后 0.5s 内目标相对站姿的最大偏移")
for n, _ in LEGQ:
    line("   max|a| " + n, [r["a_max_post"][n] for r in fell], [r["a_max_post"][n] for r in ok], "%7.3f")

print("-" * 96)
print("③ 到摔的时间 / 是否留在 stand 槽 / 倾角轨迹 (逐事件)")
print("  事件                                    摔  到摔s  留stand  V_min  倾角轨迹: 交接前0.25s → 交接后0.6s (每 50ms)")
for r in sorted(rows, key=lambda r: (not r["fell"], r["ev"], r["i"])):
    traj = " ".join(("%4.0f" % t if not np.isnan(t) else "   -") for t in r["tilt_traj"])
    print("  %-38s %s  %5s  %5s   %5.2f  %s" % (
        r["ev"][:38], "摔 " if r["fell"] else "没摔", ("%.2f" % r["t_fall_s"]) if r["t_fall_s"] is not None else "  -  ",
        "是" if r["stay_in_stand"] else "否", r["vmin"], traj))

OUT.write_text(json.dumps(dict(n=len(rows), n_fell=len(fell), rows=rows), ensure_ascii=False, indent=1), encoding="utf-8")
print("已写", OUT)
