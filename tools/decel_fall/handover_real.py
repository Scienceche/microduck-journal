#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""真机交接结局表 (2026-12-14 23:50 写; 23:35 第三版; 只读, CPU) —— 以"交接"为单位, 不是以"回中"为单位。
    python handover_real.py --raw <事件目录> [--raw …] [--tag <名>] [--rows]      (缺省 --raw decel_fall/raw = 历史黑匣子)

为什么要另写: 第一次上机 (s1, 现役固件) 的记录里摇杆是慢慢回中的, 回中后还会在 0.05 附近来回 —— release_real.py 按"回中"数出 41 次,
里面同一次交接被数了 3–4 遍, 另有十几次摇杆只回到 0.05–0.10、固件根本没交接。真机上决定结局的是"交给 stand 的那一拍鸭子什么状态",
所以这里一次 walk→stand 交接算一次。
单位: 前一帧策略 = walk、这一帧 = stand (不是技能 / 摔倒恢复), 之前 3 s 内推过杆 (|cmd| > 0.10; 没有摇杆记录的历史数据用
  "策略一直是 walk"代替), 这一推 ≥ 0.3 s, 交接那一拍倾角 ≤ 30°。
  不算的: 带边来回 (这一推 < 0.3 s); 交接时已经栽了 / 倒着 (上一次松杆的延续); 上一次交接之后没重新推杆的反复切换。
每次交接记:
  交接那一拍: 前倾 / 侧倾 (度; asin(gx) / asin(gy)), 交接前 0.1 s 最大前倾, 腿目标帧间跳变 (腿 6 关节 |Δtg| 均值 / 最大, rad),
             腿关节速度 rms (rad/s; 舵机速度寄存器, 交接前一拍), walk 腿动作幅度 (目标 − walk HOME, 归一化, 腿最大; 交接前一拍);
  之前: 摇杆幅度 (松杆前 0.5 s 的 |cmd| 中位), 这一推走了多久, 回中 (|cmd| ≤ 0.05) → 交接 的间隔;
  之后 1.5 s (到记录断开、或下一次交接为止; 中途又推杆也算在内, 另记 repush_s = 几秒后又推了、推那一刻的倾角): 最大倾角 / 最大前倾,
             越过 30° 的时刻, 末了倾角, 摔没摔 (fallen 标记 / 策略名含 fallen, 或倾角 > 45° 持续 0.5 s), 是否记满 1.4 s 以上;
  到下一次推杆之前: 时长, 这段里摔没摔, 交接后几秒出现 fallen / 倾角 >45°。
三版的来龙去脉 (都是对着历史黑匣子的 36 次 fall 事件逐条核对出来的, diag_fall_vs_handover.py / diag_fall_missed.py):
  第一版把"1.5 s 内又推了杆"的交接一律截断 —— 摔的正好都在被截断的那批里 (用户看见鸭子栽了会去推杆)。
  第二版改成算到 1.5 s, 又加了"离上一次交接不到 1.5 s 的不另算" —— 结果漏掉两次摔 (23:06:07、23:34:17): 用户松杆 → 站稳 →
    1 秒后又一推一松, 第二次交接后面就摔了; 被并进了第一次交接, 而第一次交接的 1.5 s 里看不到摔。
  第三版: 每次交接都算, 但每次交接的结局只算到"下一次交接"为止 —— 一次摔只归给摔之前的那一次交接, 前一次交接的结局是"又推杆时还稳着"。
早先的"104 次交接 8 次摔"是低估: 那套 (hoc.handovers) 要求交接之后在同一份事件文件里还有足够多的帧, 而摔得快的那几次,
  事件文件正好在触发那一刻结束 —— 被筛掉的恰恰是摔的。
输出: decel_fall/handover_real_<tag>.json (带口径定义、数据目录、时间戳)。"""
import argparse
import gzip
import json
import sys
import time
from pathlib import Path

import numpy as np

DF = Path(r"E:\duck_work\decel_fall")
sys.path.insert(0, str(DF))
import handover_openloop_cand as hoc  # noqa: E402

SKILLS = hoc.SKILLS
LEG = hoc.LEGT
DRIVE, BAND, GAP = 0.10, 0.05, 0.2


def load(dirs):
    """同 release_real.load_frames: 多目录合并去重; 有 tn 的帧按 tn 排时间 (wall 是收到时刻, 会卡顿成撮)。"""
    seen, out, off = set(), [], {}
    for d in dirs:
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
    """指令大小 = 平移 (cmd[0], cmd[1]) 与偏航 (cmd[2], 原地转向) 的合范数。2026-12-15 02:00 之前只取前两个: 原地转向的推杆被当成"没推杆", 转向松手后的 walk → stand 交接 (固件同样会切) 整个漏数。"""
    c = (f.get("d") or {}).get("cmd")
    return float(np.sqrt(sum(float(x) * float(x) for x in c))) if isinstance(c, (list, tuple)) and len(c) >= 2 else None


def planar(f):
    """只有平移部分 (前后、左右) 的指令大小; 用来分辨这一推是不是"原地转向"。"""
    c = (f.get("d") or {}).get("cmd")
    return float(np.hypot(c[0], c[1])) if isinstance(c, (list, tuple)) and len(c) >= 2 else None


def lean(f):
    return float(np.degrees(np.arcsin(np.clip(f["gx"], -1, 1)))), float(np.degrees(np.arcsin(np.clip(f["gy"], -1, 1))))


def leg_amp(f):
    return float(np.abs(hoc.w2t((np.array(f["tg"], dtype=float) - hoc.HOME_W_WIRE) * hoc.vfac(f.get("V_min"))))[LEG].max())


def v_rms(f):
    v = (f.get("d") or {}).get("v")
    return float(np.sqrt(np.mean(np.square([v[i] for i in LEG])))) if isinstance(v, list) and len(v) >= 14 else None


def is_fallen(f):
    return bool(f.get("fallen")) or "fallen" in str(f.get("policy") or "")


def fell_in(fs, i0, i1):
    """[i0, i1) 内是否摔: fallen 标记 / 策略名含 fallen, 或倾角 > 45° 持续 0.5 s。"""
    hot = 0.0
    for k in range(i0, i1):
        if is_fallen(fs[k]):
            return True
        if fs[k].get("tilt") is not None and fs[k]["tilt"] > 45:
            hot += fs[k]["wall"] - fs[k - 1]["wall"]
            if hot >= 0.5:
                return True
        else:
            hot = 0.0
    return False


def med(xs):
    xs = [x for x in xs if x is not None]
    return float(np.median(xs)) if xs else float("nan")


def pct(xs, ps):
    xs = [x for x in xs if x is not None]
    return np.percentile(xs, ps) if xs else [float("nan")] * len(ps)


def lur(r):
    return r["max_tilt"] is not None and r["max_tilt"] > 30


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", action="append", help="事件文件目录 (可重复; 缺省 decel_fall/raw)")
    ap.add_argument("--tag", default="all")
    ap.add_argument("--rows", action="store_true", help="逐次打印")
    a = ap.parse_args()
    dirs = a.raw or [DF / "raw"]
    fs = load(dirs)
    n = len(fs)
    has_cmd = any(cmd_mag(f) is not None for f in fs)
    drv = [((cmd_mag(f) or 0.0) > DRIVE) for f in fs] if has_cmd else [str(f.get("policy")) == "walk" for f in fs]
    names = ", ".join(str(Path(d)) if Path(d) != DF / "raw" else "raw" for d in dirs)
    print("[handover_real] 帧 %d, 数据 %s, 摇杆记录 %s" % (n, names, "有" if has_cmd else "无 (历史黑匣子: 用策略一直是 walk 代替推杆)"))

    # 第一遍: 找出所有算数的交接
    cands, last_h = [], -1
    excl = dict(chatter=0, down=0, repeat=0)
    for h in range(1, n - 1):
        if str(fs[h].get("policy")) != "stand" or str(fs[h - 1].get("policy")) != "walk":
            continue
        if any(s in str(fs[h].get("policy") or "") for s in SKILLS) or fs[h]["wall"] - fs[h - 1]["wall"] > GAP:
            continue
        k = h - 1
        while k >= 0 and not drv[k]:
            k -= 1
        if k < 0 or fs[h]["wall"] - fs[k]["wall"] > 0.2 * (h - k) + 0.5:
            continue                                    # 不是松杆交接 (之前没有推杆, 或中间记录断开)
        if k <= last_h:
            excl["repeat"] += 1
            continue                                    # 上次交接之后没重新推杆 → 同一次松杆的反复切换
        s0 = k
        while s0 > 0 and drv[s0 - 1] and fs[s0]["wall"] - fs[s0 - 1]["wall"] <= GAP:
            s0 -= 1
        push_s = fs[k]["wall"] - fs[s0]["wall"] + (fs[s0]["wall"] - fs[s0 - 1]["wall"] if s0 else 0.02)
        tilt_h = fs[h].get("tilt")
        last_h = h
        if tilt_h is not None and tilt_h > 30:
            excl["down"] += 1
            continue                                    # 交接时已经栽了 / 倒着
        if push_s < 0.3:
            excl["chatter"] += 1
            continue                                    # 带边来回, 不算一次松杆
        c = k + 1
        while c < h and (cmd_mag(fs[c]) or 0.0) > BAND:
            c += 1
        pre = [cmd_mag(fs[x]) for x in range(max(0, h - 25), h) if cmd_mag(fs[x]) is not None and cmd_mag(fs[x]) > DRIVE]
        _pl = [planar(fs[x]) for x in range(s0, k + 1) if drv[x] and planar(fs[x]) is not None]
        cands.append(dict(h=h, push_s=push_s, c=c, pre_cmd=float(np.median(pre)) if pre else None,
                          yaw_only=(bool(np.median(_pl) < DRIVE) if _pl else None)))     # 只有偏航指令的推杆 = 原地转向 (2026-12-15)

    # 第二遍: 每次交接的结局算到 1.5 s / 记录断开 / 下一次交接 为止
    rows = []
    for idx, cd in enumerate(cands):
        h, k = cd["h"], None
        h_next = cands[idx + 1]["h"] if idx + 1 < len(cands) else None
        step = np.abs(hoc.w2t(np.array(fs[h]["tg"], dtype=float) - np.array(fs[h - 1]["tg"], dtype=float))[LEG])
        is_skill = lambda x: any(s in str(fs[x].get("policy") or "") for s in SKILLS)  # noqa: E731
        e = h                                           # 技能开始那一帧不算 (技能自己会翻出大倾角)
        while e < n and fs[e]["wall"] - fs[h]["wall"] < 1.5 and (e == h or fs[e]["wall"] - fs[e - 1]["wall"] <= GAP) \
                and (h_next is None or e < h_next) and not is_skill(e):
            e += 1
        win = fs[h:e]
        tl = [x["tilt"] for x in win if x.get("tilt") is not None]
        rp = next((x for x in range(h + 1, e) if drv[x]), None)
        r = dict(t_handover=time.strftime("%H:%M:%S", time.localtime(fs[h]["wall"])) + ".%03d" % int((fs[h]["wall"] % 1) * 1000),
                 wall=fs[h]["wall"], fwd=lean(fs[h])[0], lat=lean(fs[h])[1], tilt_h=fs[h].get("tilt"),
                 fwd_pre_max=max(lean(fs[x])[0] for x in range(max(0, h - 5), h + 1)),
                 step_mean=float(step.mean()), step_max=float(step.max()), leg_amp=leg_amp(fs[h - 1]), v_rms=v_rms(fs[h - 1]),
                 pre_cmd=cd["pre_cmd"], push_s=cd["push_s"], yaw_only=cd["yaw_only"],
                 centre_to_h=(fs[h]["wall"] - fs[cd["c"]]["wall"]) if (has_cmd and cd["c"] < h) else None,
                 win_s=(fs[e - 1]["wall"] - fs[h]["wall"]) if e > h else 0.0,
                 ended=("记录结束" if e >= n else "技能" if is_skill(e) else "下一次交接" if h_next == e
                        else "记录断开" if fs[e]["wall"] - fs[e - 1]["wall"] > GAP and fs[e - 1]["wall"] - fs[h]["wall"] < 1.4
                        else "记满"),
                 repush_s=(fs[rp]["wall"] - fs[h]["wall"]) if rp is not None else None,
                 tilt_at_repush=fs[rp].get("tilt") if rp is not None else None,
                 max_tilt=max(tl) if tl else None, max_fwd=max((lean(x)[0] for x in win), default=None),
                 tilt_end=tl[-1] if tl else None,
                 t_down=next((x["wall"] - fs[h]["wall"] for x in win if x.get("tilt") is not None and x["tilt"] > 30), None),
                 fell_win=fell_in(fs, h, e) if e > h else None,
                 down_end=(tl[-1] > 30 or is_fallen(win[-1])) if win else None)
        r["full"] = r["win_s"] >= 1.4
        r["cut_by_skill"] = r["ended"] == "技能"
        r["cut_by_next"] = r["ended"] == "下一次交接"
        r["cut_by_gap"] = r["ended"] == "记录断开"
        r["max_gap"] = max((fs[x]["wall"] - fs[x - 1]["wall"] for x in range(h + 1, e)), default=0.0)
        u = h                                           # 到下一次推杆之前
        while u < n and not drv[u] and (u == h or fs[u]["wall"] - fs[u - 1]["wall"] <= GAP) and not is_skill(u):
            u += 1
        r["until_cmd_s"] = (fs[u - 1]["wall"] - fs[h]["wall"]) if u > h else 0.0
        r["until_cmd_end"] = "推杆" if (u < n and drv[u]) else ("技能" if (u < n and is_skill(u)) else ("记录断开" if u < n else "记录结束"))
        r["fell_before_cmd"] = fell_in(fs, h, u) if r["until_cmd_s"] >= 1.0 else None
        r["t_fall"] = next((fs[x]["wall"] - fs[h]["wall"] for x in range(h, u)
                            if is_fallen(fs[x]) or (fs[x].get("tilt") or 0) > 45), None)
        rows.append(r)

    N = len(rows)
    print("交接 %d 次 (不算: 带边来回 %d 次, 交接时已栽 / 倒着 %d 次, 同一次松杆里的反复切换 %d 次)" % (N, excl["chatter"], excl["down"], excl["repeat"]))
    d = [r["centre_to_h"] for r in rows if r.get("centre_to_h") is not None]
    if d:
        q = pct(d, [5, 50, 95])
        print("回中 → 交接 间隔: p5 / 中位 / p95 = %.0f / %.0f / %.0f ms" % (q[0] * 1000, q[1] * 1000, q[2] * 1000))
    full = [r for r in rows if r["full"]]
    clean = [r for r in full if r["repush_s"] is None]
    rep = [r for r in full if r["repush_s"] is not None]
    cutg = [r for r in rows if r["cut_by_gap"]]
    cutn = [r for r in rows if r["cut_by_next"]]

    def line(tag, g):
        mt = [r["max_tilt"] for r in g if r["max_tilt"] is not None]
        if not mt:
            return
        q = pct(mt, [50, 75, 90, 95])
        nl, nd = sum(lur(r) for r in g), sum(bool(r["down_end"]) for r in g)
        print("  %-18s n=%3d  最大倾角 p50 %5.1f / p75 %5.1f / p90 %5.1f / p95 %5.1f  >30° %d (%.0f%%)  末了倒着 %d (%.0f%%)  严格判摔 %d" % (
            tag, len(mt), q[0], q[1], q[2], q[3], nl, 100.0 * nl / len(mt), nd, 100.0 * nd / len(mt), sum(bool(r["fell_win"]) for r in g)))

    nl_all, nd_all = sum(lur(r) for r in rows), sum(bool(r["down_end"]) for r in rows)
    print("交接后 1.5 s 内最大倾角 —— 全部 %d 次里 >30° ('栽一下') %d 次 = %.1f%%; 末了倒着 %d 次 = %.1f%%" % (
        N, nl_all, 100.0 * nl_all / N if N else 0, nd_all, 100.0 * nd_all / N if N else 0))
    print("  (结局窗口 = 交接后 1.5 s; 记满 1.4 s 以上的 %d 次, 记录在 1.4 s 内断开的 %d 次, 被下一次交接截断的 %d 次)" % (len(full), len(cutg), len(cutn)))
    yn = [r for r in rows if r.get("yaw_only")]
    if yn:
        print("  其中原地转向后松手 (只有偏航指令) %d 次: 栽 %d, 末了倒着 %d ｜ 平移推杆后松手 %d 次: 栽 %d, 末了倒着 %d" % (
            len(yn), sum(lur(r) for r in yn), sum(bool(r["down_end"]) for r in yn),
            N - len(yn), sum(lur(r) for r in rows if not r.get("yaw_only")), sum(bool(r["down_end"]) for r in rows if not r.get("yaw_only"))))
    line("记满的·全部", full)
    line("记满的·没再推杆", clean)
    line("记满的·又推了杆", rep)
    line("记录断开截断的", cutg)
    line("被下一次交接截断", cutn)
    cuts = [r for r in rows if r.get("cut_by_skill")]
    line("技能开始处截断的", cuts)
    if cuts:
        print("     技能截断的这 %d 次: 交接 → 技能开始 %.2f s (中位); 技能开始那一帧倾角中位 %.1f°" % (
            len(cuts), med([r["win_s"] for r in cuts]), med([r["tilt_end"] for r in cuts])))
    print("  分类核对: %s (总数 %d; 按停止原因互斥)" % (
        ", ".join("%s %d" % (k, sum(1 for r in rows if r["ended"] == k)) for k in ("记满", "记录断开", "下一次交接", "技能", "记录结束")), N))
    if rep:
        print("     又推杆的这 %d 次: 推杆那一刻倾角中位 %.1f° (最大 %.1f°), 推杆时刻中位 %.2f s" % (
            len(rep), med([r["tilt_at_repush"] for r in rep]), max(r["tilt_at_repush"] or 0 for r in rep), med([r["repush_s"] for r in rep])))
    o30 = [r for r in rows if lur(r)]
    if o30:
        td = [r["t_down"] for r in o30 if r["t_down"] is not None]
        print("  >30° 的 %d 次: 越过 30° 的时刻 (交接起算) 中位 %.2f s (最早 %.2f / 最晚 %.2f); 末了倒着 %d" % (
            len(o30), med(td), min(td), max(td), sum(bool(r["down_end"]) for r in o30)))
    ok30 = [r for r in rows if not lur(r)]
    mt_ok = [r["max_tilt"] for r in ok30 if r["max_tilt"] is not None]
    if mt_ok:
        print("  没栽的 %d 次: 最大倾角 p50 %.1f / p90 %.1f / 最大 %.1f°" % (len(mt_ok), pct(mt_ok, [50])[0], pct(mt_ok, [90])[0], max(mt_ok)))
    uc = [r for r in rows if r["fell_before_cmd"] is not None]
    if uc:
        nf = sum(bool(r["fell_before_cmd"]) for r in uc)
        print("到下一次推杆之前 (≥ 1 s 的 %d 次; 时长中位 %.1f s, 最长 %.1f s): 这段里摔 %d 次 = %.1f%%" % (
            len(uc), med([r["until_cmd_s"] for r in uc]), max(r["until_cmd_s"] for r in uc), nf, 100.0 * nf / len(uc)))
    keys = ("fwd", "lat", "fwd_pre_max", "step_mean", "step_max", "leg_amp", "v_rms", "pre_cmd", "push_s", "centre_to_h")
    lur_r, ok_r = [r for r in rows if lur(r)], [r for r in rows if not lur(r)]
    if lur_r and len(ok_r) >= 5:
        print("交接那一拍的中位数 (栽 %d 次 ｜ 没栽 %d 次):" % (len(lur_r), len(ok_r)))
        for k in keys:
            print("   %-12s %7.2f ｜ %7.2f" % (k, med([r[k] for r in lur_r]), med([r[k] for r in ok_r])))
    vs = [r for r in rows if r["v_rms"] is not None and not r["cut_by_gap"]]
    if vs:
        print("按交接前一拍腿速 rms 分 (共 %d 次 = 有腿速记录、且结局窗口没被记录断开截断的; 栽 = 窗口内 >30°):" % len(vs))
        for t in (1.5, 2.0, 2.5, 3.0, 3.5, 4.0):
            hi = [r for r in vs if r["v_rms"] > t]
            lo = [r for r in vs if r["v_rms"] <= t]
            print("   > %.1f rad/s: %2d 次, 栽 %d 末了倒着 %d ｜ ≤ %.1f: %2d 次, 栽 %d 末了倒着 %d" % (
                t, len(hi), sum(lur(r) for r in hi), sum(bool(r["down_end"]) for r in hi), t, len(lo), sum(lur(r) for r in lo), sum(bool(r["down_end"]) for r in lo)))
    if a.rows:
        print("   时刻         前倾  侧倾 跳变均值 跳变最大 腿动作 腿速rms 摇杆  推了 回中→交接 窗口 最大倾角 越30° 末了倾角 又推杆 推时倾角 到下次推杆 其间摔 t_fall")
        for r in rows:
            g = lambda k, p=2: ("%.*f" % (p, r[k])) if isinstance(r.get(k), (int, float)) and r[k] is not None else "-"  # noqa: E731
            b = lambda k: ("是" if r[k] else ("否" if r[k] is not None else "-"))  # noqa: E731
            print("   %s %6s %5s %8s %8s %6s %7s %5s %5s %9s %5s %8s %5s %8s %6s %8s %10s %6s %5s%s%s" % (
                r["t_handover"], g("fwd", 1), g("lat", 1), g("step_mean"), g("step_max"), g("leg_amp"), g("v_rms"), g("pre_cmd"),
                g("push_s", 1), g("centre_to_h", 2), g("win_s", 1), g("max_tilt", 1), g("t_down"), g("tilt_end", 0), g("repush_s"),
                g("tilt_at_repush", 0), g("until_cmd_s", 1), b("fell_before_cmd"), g("t_fall", 1),
                " 断" if r["cut_by_gap"] else (" 接" if r["cut_by_next"] else (" 技" if r.get("cut_by_skill") else "")), (" 转" if r.get("yaw_only") else "")))
    out = dict(timestamp=time.strftime("%Y-%m-%d %H:%M:%S"), tag=a.tag, data=[str(d) for d in dirs], n_frames=n, has_cmd=has_cmd,
               excluded=excl, n=N, n_lurch=nl_all, n_down_end=nd_all,
               definitions=dict(unit="walk→stand 交接 (非技能 / 摔倒恢复), 之前 3 s 内推过杆且这一推 ≥ 0.3 s, 交接那一拍倾角 ≤ 30°",
                                excluded="带边来回 (这一推 < 0.3 s) / 交接时已栽或倒着 (倾角 > 30°) / 上次交接后没重新推杆的反复切换",
                                lean="前倾 asin(gx) / 侧倾 asin(gy), 度", step="交接那一拍与前一拍的腿目标差 (线序换任务序, 腿 6 关节 |Δ| 均值 / 最大), rad",
                                v_rms="交接前一拍腿 6 关节速度 rms (舵机速度寄存器), rad/s", leg_amp="walk 目标 − walk HOME, 归一化, 腿最大",
                                window="交接后 1.5 s, 到记录断开 / 技能开始 / 下一次交接为止 (中途又推杆不算断, 另记 repush_s); full = 记满 1.4 s 以上; 技能自己翻出来的倾角不算栽",
                                lurch="窗口内最大倾角 > 30°; down_end = 窗口末倾角 > 30° 或 fallen",
                                fell="fallen 标记 / 策略名含 fallen, 或倾角 > 45° 持续 0.5 s",
                                until_cmd="交接后到下一次推杆 (|cmd| > 0.10) 或记录断开 / 结束"),
               rows=rows)
    fn = DF / ("handover_real_%s.json" % a.tag)
    fn.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    print("写出 %s" % fn.name)


if __name__ == "__main__":
    main()
