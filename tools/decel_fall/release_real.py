#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""真机"回中后 walk 带零指令撑 5 s"标定分析 (2026-12-14 11:24 写好待用; 只读, CPU) —— 上机第 0 步 (调试记录 §8.16 (5) / §8.17 (6)) 的出数脚本。

量什么 (对应 §8.16 (1) 的仿真表, 换成真机): 每次摇杆回中之后 ——
  ① 腿动作多快降下来: walk 槽腿部动作幅度 (|a| 最大, 归一化) 首次 ≤ ACTION_MAX 并保持 0.3 s 的时刻;
  ② 躯干: 回中后 +0.5 / 1 / 2 / 5 s 的前倾、侧倾, 1 s 内最大前倾;
  ③ 各拍"站直 / 腿动作小 / 三者同时满足"的占比 (第 1 / 5 / 25 / 50 / 100 / 250 拍);
  ④ 5 s 内摔没摔 (倾角 > 45° 持续 0.5 s, 或 fallen 标记);
  ⑤ 交给 stand 槽那一拍: 目标跳变、交接后 0.5 s 的抖动、交接后 1.5 s 内摔没摔;
  ⑥ 闸门回放 (选阈值用): 对一组 (FWD_DEG, LAT_DEG, ACTION_MAX, CALM_TICKS), 每次回中会在第几拍交给 stand (上限 DWELL 拍),
     以及"早交 / 晚交"两组各自的 5 s 内摔率 —— 只能看相关, 交出去之后的真机表现要上机对照。
数据: 黑匣子事件文件 decel_fall/raw/ev_*.json.gz。v4 + v5 黑匣子有 d.cmd (请求指令), 回中 = walk 槽下 |cmd| 从 > 0.1 掉到 ≤ 0.05;
  旧黑匣子没有 cmd → --legacy: 用 walk→stand 切换那一帧当回中 (旧固件回中当拍就切), ①–③ 没有 walk 撑的那一段, 只出 ④⑤。
用法: python release_real.py --from "2026-12-14 18:00" --tag dwell250 [--dwell 250] [--legacy-smoke]
  [--raw <目录>]... [--rows]
2026-12-14 晚 (第一次上机后) 的改动: --raw 读抽头会话目录、按 tn 排时间 (v2); 回中识别改滞回状态机、多记"到下一次推杆之前"的结局 (v3);
记录断开处截断、--rows 逐次表 (v3b)。现役固件 (回中后 2–3 拍才切) 配 --dwell 0.5。
输出 decel_fall/release_real_<tag>_<from>.json (带口径定义、时间戳、事件数) + 手柄表。
"""
import argparse
import gzip
import json
import sys
import time
from pathlib import Path

import numpy as np

DF = Path(r"E:\duck_work\decel_fall")
RAW = DF / "raw"
sys.path.insert(0, str(DF))
import handover_openloop_cand as hoc  # noqa: E402

SKILLS = hoc.SKILLS
LEG = hoc.LEGT
BAND = 0.05            # 固件 will_stand 的带 (指令大小 ≤ 0.05 = 在带内)
DRIVE = 0.10           # 回中前"在行驶"的门限
TICKS = (1, 5, 25, 50, 100, 250)
GATES = [(f, l, a, c) for f in (2.0, 3.0, 4.0) for l in (4.0, 6.0, 8.0) for a in (0.3, 0.45, 0.6) for c in (1, 10, 20)]


def load_frames(dirs=None):
    """所有事件文件的帧按时间去重合并 (同一拍会出现在多个事件文件里)。dirs 缺省 = decel_fall/raw (历史黑匣子);
    抽头会话 (2026-12-14 起) 另外传 sessions/<会话名>/tap 和 …/blackbox。
    有 tn (robot.state 的 t_ns = robotd 启动以来的纳秒) 的帧: 用 tn 去重, 并把 wall 换成按 tn 排好的时间 ——
    wall 是收到时刻, 鸭子卡一下就会有一撮帧挤在同一毫秒里 (旧口径按 0.01 s 取整去重会误删)。"""
    seen, out, off = set(), [], {}
    for d in dirs or [RAW]:
        for p in sorted(Path(d).glob("ev_*.json.gz")):
            j = json.loads(gzip.open(p, "rb").read().decode("utf-8"))
            for f in j.get("frames") or []:
                w = f.get("wall")
                if not w or not hoc.ok(f):
                    continue
                tn = f.get("tn")
                if tn is not None:
                    off.setdefault("k", w - float(tn) * 1e-9)
                    f["wall"] = off["k"] + float(tn) * 1e-9
                    k = tn
                else:
                    k = round(w, 2)
                if k in seen:
                    continue
                seen.add(k)
                out.append(f)
    out.sort(key=lambda f: f["wall"])
    return out


def cmd_mag(f):
    d = f.get("d") or {}
    c = d.get("cmd")
    # 2026-12-15: 全部分量 (含偏航 = 原地转向); 之前只取 c[:2], 转向后松手的交接漏数
    return float(np.sqrt(sum(x * x for x in c))) if isinstance(c, (list, tuple)) and len(c) >= 2 else None


def leg_amp(f, home_wire):
    a = hoc.w2t((np.array(f["tg"], dtype=float) - home_wire) * hoc.vfac(f.get("V_min")))
    return float(np.abs(a[LEG]).max())


def lean(f):
    return float(np.degrees(np.arcsin(np.clip(f["gx"], -1, 1)))), float(np.degrees(np.arcsin(np.clip(f["gy"], -1, 1))))


def dt(i, fs):
    return (fs[i]["wall"] - fs[i - 1]["wall"]) if i > 0 else 0.02


def fallen_in(fs, i0, t_end):
    """从第 i0 帧起 t_end 秒内是否摔 (倾角 > 45° 持续 0.5 s 或 fallen 标记或策略名含 fallen)。"""
    t0, hot = fs[i0]["wall"], 0.0
    for k in range(i0, len(fs)):
        if fs[k]["wall"] - t0 > t_end:
            break
        pol = str(fs[k].get("policy") or "")
        if fs[k].get("fallen") or "fallen" in pol:
            return True
        if fs[k].get("tilt") is not None and fs[k]["tilt"] > 45:
            hot += dt(k, fs)
            if hot >= 0.5:
                return True
        else:
            hot = 0.0
    return False


def analyse(fs, i, dwell_s, home_walk, home_stand, has_cmd):
    """第 i 帧 = 回中那一帧 (walk 槽)。"""
    t0 = fs[i]["wall"]
    r = dict(t_release=time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(t0)), wall=t0)
    j = i
    while j + 1 < len(fs) and fs[j + 1]["wall"] - t0 <= dwell_s + 0.05 and str(fs[j + 1].get("policy")) == "walk" \
            and not any(s in str(fs[j + 1].get("policy") or "") for s in SKILLS):
        j += 1
    seg = fs[i:j + 1]                                                   # walk 槽带零指令撑的这一段
    tsw = fs[j + 1]["wall"] if j + 1 < len(fs) else None                # 交出去 (或记录结束) 的时刻
    r["hold_s"] = (seg[-1]["wall"] - t0)
    r["handover_dt"] = (tsw - t0) if tsw else None
    r["ended_by"] = str(fs[j + 1].get("policy")) if j + 1 < len(fs) else "记录结束"
    # 回中前 1 s 的腿动作幅度 (行驶强度代理; 黑匣子没有根速度)
    pre = [k for k in range(max(0, i - 80), i) if str(fs[k].get("policy")) == "walk" and fs[i]["wall"] - fs[k]["wall"] <= 1.0]
    r["pre_leg_amp_med"] = float(np.median([leg_amp(fs[k], home_walk) for k in pre])) if pre else None
    # ① 腿动作
    amp = np.array([leg_amp(f, home_walk) for f in seg])
    tt = np.array([f["wall"] - t0 for f in seg])
    r["calm_t"] = None
    for a_max in (0.45,):
        k = 0
        while k < len(amp):
            if amp[k] <= a_max:
                m = k
                while m < len(amp) and amp[m] <= a_max:
                    m += 1
                if tt[m - 1] - tt[k] >= 0.3 or (m == len(amp) and tt[m - 1] - tt[k] >= 0.25 and r["hold_s"] >= dwell_s - 0.1):
                    r["calm_t"] = float(tt[k])
                    break
                k = m
            else:
                k += 1
    r["amp_first"] = float(amp[0]) if len(amp) else None
    r["amp_min"] = float(amp.min()) if len(amp) else None
    # ② 躦干
    ln = np.array([lean(f) for f in seg]).reshape(-1, 2)
    for tq in (0.5, 1.0, 2.0, 5.0):
        m = np.abs(tt - tq) <= 0.25
        r["fwd_%.1f" % tq] = float(np.median(ln[m, 0])) if m.any() else None
        r["lat_%.1f" % tq] = float(np.median(ln[m, 1])) if m.any() else None
    m1 = tt <= 1.0
    r["fwd_max_1s"] = float(ln[m1, 0].max()) if m1.any() else None
    r["fwd0"], r["lat0"] = lean(fs[i])
    r["fwd_rate0"] = ((lean(fs[i])[0] - lean(fs[i - 1])[0]) / dt(i, fs)) if i > 0 else None
    # ③ 各拍满足度 + ⑥ 闸门回放
    ticks = np.maximum(1, np.round(tt / 0.02).astype(int))
    gate_open = {}
    for f, l, a, c in GATES:
        ok = (ln[:, 0] <= f) & (np.abs(ln[:, 1]) <= l) & (amp <= a)
        run, first = 0, None
        for k in range(len(ok)):
            run = run + 1 if ok[k] else 0
            if run >= c:
                first = int(ticks[k - c + 1])
                break
        gate_open[(f, l, a, c)] = first
    r["ticks"] = {t: dict(upright3=bool(len(ln) and abs(ln[k, 0]) <= 3 and abs(ln[k, 1]) <= 3) if (k := int(np.argmin(np.abs(tt - t * 0.02)))) is not None and tt[k] <= dwell_s else None,
                          leg_small=bool(amp[k] <= 0.45) if tt[k] <= dwell_s else None) for t in TICKS}
    # ④ 5 s 内摔 (walk 在控)
    r["fell_hold"] = fallen_in(fs, i, min(5.0, r["hold_s"] + 0.0)) if r["hold_s"] >= 0.2 else None
    # ⑤ 交接
    if j + 1 < len(fs) and str(fs[j + 1].get("policy")) == "stand":
        step = np.abs(hoc.w2t(np.array(fs[j + 1]["tg"], dtype=float) - np.array(fs[j]["tg"], dtype=float)))[LEG]
        r["step_mean"], r["step_max"] = float(step.mean()), float(step.max())
        A = np.array([hoc.w2t((np.array(fs[m]["tg"]) - home_stand) * hoc.vfac(fs[m].get("V_min"))) for m in range(j + 1, min(j + 10, len(fs)))])
        r["stand_chat"] = float(np.abs(np.diff(A, axis=0))[:, LEG].mean()) if len(A) >= 3 else None
        r["fell_after_handover"] = fallen_in(fs, j + 1, 1.5)
        # 交接后 1.5 s 的倾角轨迹 ("栽一下" 口径, 调试记录 §8.20): 最大倾角 / 最大前倾 / 越过 30° 的时刻 / 末了是否还倒着
        th = fs[j + 1]["wall"]
        post = []
        for k2 in range(j + 1, len(fs)):
            if fs[k2]["wall"] - th > 1.5 or fs[k2]["wall"] - fs[k2 - 1]["wall"] > 0.2:   # 1.5 s 到点, 或记录在这里断开
                break
            post.append(fs[k2])
        tl = [x["tilt"] for x in post if x.get("tilt") is not None]
        r["max_tilt_1p5"] = max(tl) if tl else None
        r["max_fwd_1p5"] = max(lean(x)[0] for x in post) if post else None
        r["tilt_end_1p5"] = tl[-1] if tl else None
        r["full_1p5"] = bool(post and post[-1]["wall"] - th >= 1.4)
        r["down_end"] = bool(post and (tl[-1] > 30 if tl else bool(post[-1].get("fallen"))))
        r["t_down"] = next((x["wall"] - th for x in post if x.get("tilt") is not None and x["tilt"] > 30), None)
        # 回中之后到下一次推杆 (|cmd| > DRIVE) 或记录结束: 这段有多长、里面摔没摔、交接后几秒出现 fallen / 倾角 >45°
        k3 = j + 1
        while k3 < len(fs) and not ((cmd_mag(fs[k3]) or 0.0) > DRIVE) and fs[k3]["wall"] - fs[k3 - 1]["wall"] <= 0.2:
            k3 += 1
        dur_u = fs[k3 - 1]["wall"] - th
        r["until_cmd_s"] = dur_u
        r["fell_before_cmd"] = fallen_in(fs, j + 1, dur_u) if dur_u >= 1.0 else None
        r["t_fall"] = next((fs[x]["wall"] - th for x in range(j + 1, k3)
                            if fs[x].get("fallen") or "fallen" in str(fs[x].get("policy") or "")
                            or (fs[x].get("tilt") is not None and fs[x]["tilt"] > 45)), None)
    else:
        r["step_mean"] = r["step_max"] = r["stand_chat"] = None
        r["fell_after_handover"] = None
        r["max_tilt_1p5"] = r["max_fwd_1p5"] = r["tilt_end_1p5"] = r["t_down"] = None
        r["full_1p5"] = r["down_end"] = None
    pc = [cmd_mag(fs[k]) for k in range(max(0, i - 25), i + 1)]
    pc = [x for x in pc if x is not None and x > DRIVE]
    r["pre_cmd"] = float(np.median(pc)) if pc else None          # 松杆前 0.5 s 的摇杆 |cmd| 中位 = 快慢档
    r["gate_open_tick"] = {"|".join("%.0f" % x for x in k): v for k, v in gate_open.items()}
    return r, gate_open


def med(xs):
    xs = [x for x in xs if x is not None]
    return float(np.median(xs)) if xs else float("nan")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--from", dest="since", default="", help="只看这个时间之后的事件 (YYYY-MM-DD HH:MM, 本地时间)")
    ap.add_argument("--tag", default="cond")
    ap.add_argument("--dwell", type=float, default=5.0, help="固件 dwell 上限 (秒); 默认 5 s = 250 拍")
    ap.add_argument("--legacy-smoke", action="store_true", help="旧黑匣子 (没有 d.cmd): 用 walk→stand 切换当回中, 只验脚本能跑")
    ap.add_argument("--raw", action="append", help="事件文件目录 (可重复; 缺省 decel_fall/raw)")
    ap.add_argument("--rows", action="store_true", help="逐次打印每次回中的关键字段")
    a = ap.parse_args()
    t_from = time.mktime(time.strptime(a.since, "%Y-%m-%d %H:%M")) if a.since else 0.0
    fs = load_frames(a.raw)
    fs = [f for f in fs if f["wall"] >= t_from]
    has_cmd = any(cmd_mag(f) is not None for f in fs)
    mode = "v4+ (d.cmd)" if has_cmd and not a.legacy_smoke else "legacy (walk→stand 切换当回中)"
    print("[release_real] 帧 %d (去重合并), 口径 %s, dwell 上限 %.0f s, 条件 %s" % (len(fs), mode, a.dwell, a.tag))
    rel = []
    drive_t = None
    driving = False
    for i in range(1, len(fs) - 1):
        p, p1 = str(fs[i].get("policy")), str(fs[i - 1].get("policy"))
        p2 = str(fs[i + 1].get("policy")) if i + 1 < len(fs) else ""
        m, m1 = cmd_mag(fs[i]), cmd_mag(fs[i - 1])
        if m is not None and m > DRIVE:
            drive_t = fs[i]["wall"]
        if has_cmd and not a.legacy_smoke:
            # v4+ 黑匣子, 滞回状态机 (2026-12-14 23:30 改): 原来要求 |cmd| 一拍之内从 > DRIVE 跳到 ≤ BAND,
            # 摇杆慢慢回中 / 回中后停在 0.05–0.10 之间的都漏掉 (第一次上机: 20 多次交接只认出 5 次)。
            # |cmd| > DRIVE → 行驶; 行驶中 |cmd| ≤ BAND 的第一帧 = 回中。回中那一帧可能已经是 stand (现役固件) → 用前一帧。
            if m is not None and m > DRIVE:
                driving, drive_t = True, fs[i]["wall"]
            elif driving and m is not None and m <= BAND:
                driving = False
                k = i if p == "walk" else i - 1
                if str(fs[k].get("policy")) == "walk":
                    rel.append(k)
        elif p == "walk" and p2 == "stand":
            rel.append(i)                                               # 旧固件: 第 i 帧 walk, 第 i+1 帧已切 stand → 回中≈第 i 帧
    if a.legacy_smoke:
        rel = [i for i in rel if not any(s in str(fs[i + 1].get("policy") or "") for s in SKILLS)]
    rows, gates = [], []
    for i in rel:
        if fs[i].get("tilt") is not None and fs[i]["tilt"] >= 45:
            continue
        r, g = analyse(fs, i, a.dwell, hoc.HOME_W_WIRE, hoc.HOME_S_WIRE, has_cmd)
        rows.append(r)
        gates.append(g)
    n = len(rows)
    fell_hold = [r["fell_hold"] for r in rows if r["fell_hold"] is not None]
    fell_after = [r["fell_after_handover"] for r in rows if r["fell_after_handover"] is not None]
    print("回中 %d 次; walk 在控期间摔 %d/%d; 交给 stand 后 1.5 s 内摔 %d/%d" % (
        n, sum(fell_hold), len(fell_hold), sum(fell_after), len(fell_after)))
    if any(r["hold_s"] >= 0.5 for r in rows):
        print("\n① walk 带零指令撑的这段 (n = %d): 腿动作首次 ≤0.45 并保持 0.3 s 的时刻 中位 %.2f s (p25 %.2f / p75 %.2f; 5 s 内没降下来的 %d 次)" % (
            n, med([r["calm_t"] for r in rows]), np.nanpercentile([r["calm_t"] if r["calm_t"] is not None else np.nan for r in rows], 25),
            np.nanpercentile([r["calm_t"] if r["calm_t"] is not None else np.nan for r in rows], 75), sum(r["calm_t"] is None for r in rows)))
        print("② 躯干 (前倾 / 侧倾 中位): 回中那一拍 %.1f° / %.1f°; +0.5 s %.1f / %.1f; +1 s %.1f / %.1f; +2 s %.1f / %.1f; +5 s %.1f / %.1f; 1 s 内最大前倾中位 %.1f°" % tuple(
            [med([r[k] for r in rows]) for k in ("fwd0", "lat0", "fwd_0.5", "lat_0.5", "fwd_1.0", "lat_1.0", "fwd_2.0", "lat_2.0", "fwd_5.0", "lat_5.0", "fwd_max_1s")]))
        print("③ 各拍满足占比:")
        for t in TICKS:
            up = [r["ticks"][t]["upright3"] for r in rows if r["ticks"][t]["upright3"] is not None]
            lg = [r["ticks"][t]["leg_small"] for r in rows if r["ticks"][t]["leg_small"] is not None]
            print("   第 %3d 拍: 站直(两面≤3°) %3.0f%% (n=%d)   腿动作≤0.45 %3.0f%% (n=%d)" % (
                t, 100 * np.mean(up) if up else float("nan"), len(up), 100 * np.mean(lg) if lg else float("nan"), len(lg)))
    print("⑤ 交给 stand 槽: 目标跳变均值中位 %.2f rad (最大单关节 %.2f); 交接后 0.5 s 抖动中位 %.2f" % (
        med([r["step_mean"] for r in rows]), med([r["step_max"] for r in rows]), med([r["stand_chat"] for r in rows])))
    # ⑥ 闸门回放表: 每组阈值下, 1 s 内 / 1.5 s 内交出的占比
    if n and any(r["hold_s"] >= 1.0 for r in rows):
        print("⑥ 闸门回放 (FWD / LAT / ACTION_MAX / CALM_TICKS → 第几拍交出; 250 拍兜底):")
        print("   %-28s %8s %9s %10s" % ("阈值", "≤50拍", "≤75拍", "中位拍数"))
        for key in sorted(rows[0]["gate_open_tick"]):
            ts = [(r["gate_open_tick"][key] if r["gate_open_tick"][key] is not None else 250) for r in rows]
            print("   %-28s %7.0f%% %8.0f%% %10.0f" % (key, 100 * np.mean([t <= 50 for t in ts]), 100 * np.mean([t <= 75 for t in ts]), np.median(ts)))
    # ⑦ 栽一下 (交接后 1.5 s 内最大倾角 > 30°; 真机上超过 30° 的 13 次全都倒地, 调试记录 §8.20) + 按松杆前摇杆幅度分档
    full = [r for r in rows if r.get("full_1p5")]
    mt = [r["max_tilt_1p5"] for r in full if r["max_tilt_1p5"] is not None]
    if mt:
        q = np.percentile(mt, [50, 75, 90, 95])
        o30 = [r for r in full if r["max_tilt_1p5"] is not None and r["max_tilt_1p5"] > 30]
        dn = [r for r in full if r["down_end"]]
        print("⑦ 交接后 1.5 s 内最大倾角 (n=%d, 记录满 1.5 s 的): p50 %.1f° / p75 %.1f / p90 %.1f / p95 %.1f; >30° %d 次 = %.1f%%; >45° %d 次; 1.5 s 末仍倒着 %d 次 = %.1f%%" % (
            len(mt), q[0], q[1], q[2], q[3], len(o30), 100.0 * len(o30) / len(mt), sum(x > 45 for x in mt), len(dn), 100.0 * len(dn) / len(mt)))
        if o30:
            tds = [r["t_down"] for r in o30 if r["t_down"] is not None]
            print("   >30° 的这 %d 次: 越过 30° 的时刻 (交接起算, s) 中位 %.2f (最早 %.2f / 最晚 %.2f); 末了仍倒着 %d" % (
                len(o30), med(tds), min(tds), max(tds), sum(bool(r["down_end"]) for r in o30)))
        pcs = sorted(r["pre_cmd"] for r in rows if r.get("pre_cmd") is not None)
        if len(pcs) >= 6:
            t1, t2 = pcs[len(pcs) // 3], pcs[2 * len(pcs) // 3]
            for nm, lab, sel in (("慢", "≤%.2f" % t1, lambda x: x <= t1), ("中", "%.2f–%.2f" % (t1, t2), lambda x: t1 < x <= t2),
                                 ("快", ">%.2f" % t2, lambda x: x > t2)):
                g = [r for r in rows if r.get("pre_cmd") is not None and r.get("full_1p5") and sel(r["pre_cmd"])]
                if g:
                    print("   %s档 (摇杆 |cmd| %s): %2d 次  1.5 s 内最大倾角中位 %5.1f°  >30° %d  末了倒着 %d" % (
                        nm, lab, len(g), med([r["max_tilt_1p5"] for r in g]),
                        sum(1 for r in g if r["max_tilt_1p5"] is not None and r["max_tilt_1p5"] > 30), sum(bool(r["down_end"]) for r in g)))
    # ⑧ 回中后到下一次推杆之前 (用户没再碰摇杆的那一段): 摔没摔
    fc = [r for r in rows if r.get("fell_before_cmd") is not None]
    if fc:
        us = [r["until_cmd_s"] for r in fc]
        print("⑧ 回中后到下一次推杆之前 (n=%d; 时长 中位 %.1f s, 最短 %.1f / 最长 %.1f): 这段里摔 %d 次 = %.1f%%; 摔的发生在交接后 %.1f s (中位)" % (
            len(fc), med(us), min(us), max(us), sum(bool(r["fell_before_cmd"]) for r in fc), 100.0 * sum(bool(r["fell_before_cmd"]) for r in fc) / len(fc),
            med([r["t_fall"] for r in fc if r["t_fall"] is not None])))
    if a.rows and rows:
        print("   时间       摇杆  回中→交接 腿动作  跳变  交接倾角  1.5s内最大倾角  越30°时刻  末了倒着  到下次推杆  其间摔  t_fall")
        for r in rows:
            f = lambda k, w, p=1: ("%*.*f" % (w, p, r[k])) if isinstance(r.get(k), (int, float)) and r.get(k) is not None else "-" * w  # noqa: E731
            b = lambda k: ("是" if r.get(k) else ("否" if r.get(k) is not None else "-"))  # noqa: E731
            print("   %s %s %s %s %s %s %s %s %s %s %s %s" % (
                r["t_release"], f("pre_cmd", 5, 2), f("hold_s", 8, 2), f("amp_first", 7, 2), f("step_mean", 5, 2), f("fwd0", 5, 1),
                f("max_tilt_1p5", 13, 1), f("t_down", 9, 2), b("down_end"), f("until_cmd_s", 10, 1), b("fell_before_cmd"), f("t_fall", 6, 1)))
    out = dict(timestamp=time.strftime("%Y-%m-%d %H:%M:%S"), tag=a.tag, since=a.since, mode=mode, dwell_s=a.dwell, n_releases=n,
               definitions=dict(release="walk 槽下 |cmd| 由 >%.2f 掉到 ≤%.2f (v4+); 旧黑匣子用 walk→stand 切换" % (DRIVE, BAND),
                                leg_amp="walk 槽目标 (tg) 换算成归一化动作后 腿 5 关节 |a| 最大", lean="前倾 asin(gx) / 侧倾 asin(gy), 度",
                                fell="倾角 >45° 持续 0.5 s 或 fallen 标记", calm="腿动作 ≤0.45 连续 0.3 s",
                                lurch="交接后 1.5 s 内最大倾角; >30° 记'栽一下' (真机 13/13 倒地, §8.20); down_end = 1.5 s 末倾角 >30° 或 fallen",
                                pre_cmd="松杆前 0.5 s 摇杆 |cmd| 中位 (请求指令, 0–1)",
                                gate="前倾≤FWD 且 |侧倾|≤LAT 且 腿动作≤ACTION_MAX 连续 CALM_TICKS 拍才交, 250 拍兜底"),
               rows=rows)
    fn = DF / ("release_real_%s_%s.json" % (a.tag, a.since.replace(" ", "_").replace(":", "") or "all"))
    fn.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    print("写出 %s" % fn.name)


if __name__ == "__main__":
    main()
