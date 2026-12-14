#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""真机交接统计 (2026-12-14, 只读, CPU): 摔的交接与没摔的交接, 在"交接那一刻"差在哪里?

线索 (show_fall_handover.py 逐帧): 摔的 4 次交接里, walk 网络最后一拍的原始输出都有一个很大的膝关节值
  (R 膝 +0.80 ~ +1.18); 没摔的那次只有 -0.19。假说: 交接发生在摆动相 (摆动腿膝关节目标很大) 时,
  stand 网络第一拍看到的 last_action 里带着 ≈1 rad 的膝动作, 把它自己的递推带进大幅正负翻转。
做法: 对 158 次交接各取一组特征, 比较摔 / 没摔 两类的分布 (中位数、四分位), 并算一个简单的判别:
  last_action 腿部最大绝对值 > 阈值 的交接里摔的比例。
输出 handover_feats.json + 手柄打印。
"""
import glob
import gzip
import json
from pathlib import Path

import numpy as np

RAW = Path(r"E:\duck_work\decel_fall\raw")
HOME_W = np.array([0, -0.0873, -0.4579, -0.0049, 0.453, 0.3491, 0.3491, 0, 0, 0, 0.0873, 0.4579, 0.0049, -0.453])
HOME_S = np.array([0, -0.0873, -0.3350, -0.0049, 0.3315, 0.3491, 0.3491, 0, 0, 0, 0.0873, 0.3350, 0.0049, -0.3315])
SKILLS = ("roulad", "kick", "ground", "sit", "pick", "spin", "swizzle", "crouch")
LEGS = [2, 3, 4, 12, 13]
KNEES = [3, 13]
# 2026-12-14 08:50 更正: HOME_* 是训练序, 黑匣子 q/tg 是 wire 序 (嘴在 9, 右踝被截掉)。按 wire 槽取对应的训练序 HOME:
#   wire 0..8 同训练序 0..8; wire 9 = 嘴 (不用); wire 10..13 = 右髋偏航/侧摆/俯仰/右膝 = 训练序 9..12。
HOME_W_WIRE = HOME_W[[0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 9, 10, 11, 12]]      # 第 9 位是嘴, 占位用训练序 9 的值, 不参与统计
HOME_S_WIRE = HOME_S[[0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 9, 10, 11, 12]]


def q14(x):
    return np.array(x, dtype=np.float64) if x and len(x) >= 14 else None


def features(fs, i):
    a_last = q14(fs[i - 1].get("tg"))
    q = q14(fs[i].get("q"))
    qprev = q14(fs[i - 1].get("q"))
    if a_last is None or q is None or qprev is None:
        return None
    a = a_last - HOME_W_WIRE
    dt = (fs[i]["wall"] - fs[i - 1]["wall"]) if fs[i].get("wall") and fs[i - 1].get("wall") else 0.06
    dt = dt if 0.03 < dt < 0.2 else 0.06
    qd = (q - qprev) / dt
    tilt_prev = fs[i - 1].get("tilt")
    tilt = fs[i].get("tilt")
    return dict(
        a_leg_absmax=float(np.abs(a[LEGS]).max()), a_knee_max=float(a[KNEES].max()), a_leg_abs_sum=float(np.abs(a[LEGS]).sum()),
        qd_leg_absmax=float(np.abs(qd[LEGS]).max()), qd_leg_rms=float(np.sqrt((qd[LEGS] ** 2).mean())),
        tilt=float(tilt) if tilt is not None else float("nan"),
        tilt_rate=float(tilt - tilt_prev) / dt if (tilt is not None and tilt_prev is not None) else float("nan"),
        dtarget_pre=float(np.abs(a_last - np.array(fs[i - 2].get("tg"))).mean()) if len(fs[i - 2].get("tg") or []) >= 14 else float("nan"),
        vmin=fs[i].get("V_min") or float("nan"),
    )


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--from", dest="since", default="", help="只统计文件名时间 >= 该值的事件 (YYYYMMDD-HHMMSS); 上机前后对照用")
    ap.add_argument("--tag", default="", help="输出文件后缀: handover_feats_<tag>.json / .txt (默认不带后缀)")
    args = ap.parse_args()
    rows = []
    n_files = 0
    for p in sorted(RAW.glob("ev_*.json.gz")):
        if args.since and p.name[3:18] < args.since:      # 文件名 ev_YYYYMMDD-HHMMSS_mmm_<kind>.json.gz, 时间按字典序可比
            continue
        n_files += 1
        fs = json.loads(gzip.open(p, "rb").read().decode("utf-8"))["frames"]
        for i in range(2, len(fs) - 25):
            if fs[i].get("policy") != "stand" or fs[i - 1].get("policy") != "walk":
                continue
            fell, skill = False, False
            for k in range(20):
                pol = str(fs[i + k].get("policy") or "")
                if any(s in pol for s in SKILLS):
                    skill = True
                    break
                t = fs[i + k].get("tilt")
                if t is not None and t > 45:
                    fell = True
                    break
            if skill:
                continue
            f = features(fs, i)
            if f:
                f.update(ev=p.name[3:22], cls="摔" if fell else "没摔")
                rows.append(f)
    if not rows:                                           # 过滤后一次交接都没有: 明说, 不要 IndexError
        print("没有 walk -> stand 交接事件 (事件 %d 个, 自 %s)" % (n_files, args.since or "最早"))
        return
    keys = [k for k in rows[0] if k not in ("ev", "cls")]
    out = ["事件 %d 个 (自 %s)" % (n_files, args.since or "最早"),
           "交接 %d 次: 摔 %d / 没摔 %d" % (len(rows), sum(r["cls"] == "摔" for r in rows), sum(r["cls"] == "没摔" for r in rows))]
    out.append("%-16s %-26s %-26s" % ("特征", "摔: 中位 [p25, p75]", "没摔: 中位 [p25, p75]"))
    for k in keys:
        a = np.array([r[k] for r in rows if r["cls"] == "摔"], dtype=np.float64)
        b = np.array([r[k] for r in rows if r["cls"] == "没摔"], dtype=np.float64)
        a, b = a[np.isfinite(a)], b[np.isfinite(b)]
        out.append("%-16s %5.2f [%5.2f, %5.2f]   n=%2d   %5.2f [%5.2f, %5.2f]  n=%3d" % (
            k, np.median(a), *np.percentile(a, [25, 75]), len(a), np.median(b), *np.percentile(b, [25, 75]), len(b)))
    out.append("")
    out.append("按 last_action 腿部最大绝对值分箱的摔率:")
    xs = np.array([r["a_leg_absmax"] for r in rows])
    ys = np.array([r["cls"] == "摔" for r in rows])
    for lo, hi in ((0, 0.5), (0.5, 0.7), (0.7, 0.9), (0.9, 1.1), (1.1, 9)):
        m = (xs >= lo) & (xs < hi)
        out.append("   [%.1f, %.1f): 交接 %3d 次, 摔 %2d (%.0f%%)" % (lo, hi, int(m.sum()), int(ys[m].sum()), 100 * ys[m].mean() if m.any() else 0))
    out.append("按 walk 最后一拍膝最大值分箱的摔率:")
    xs = np.array([r["a_knee_max"] for r in rows])
    for lo, hi in ((-9, 0.3), (0.3, 0.6), (0.6, 0.9), (0.9, 9)):
        m = (xs >= lo) & (xs < hi)
        out.append("   [%.1f, %.1f): 交接 %3d 次, 摔 %2d (%.0f%%)" % (lo, hi, int(m.sum()), int(ys[m].sum()), 100 * ys[m].mean() if m.any() else 0))
    text = "\n".join(out)
    sfx = ("_" + args.tag) if args.tag else ""
    Path(r"E:\duck_work\decel_fall\handover_feats%s.json" % sfx).write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    Path(r"E:\duck_work\decel_fall\handover_feats%s.txt" % sfx).write_text(text, encoding="utf-8")
    print("ok", len(rows))


if __name__ == "__main__":
    main()
