#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""交接"目标跳变"统计 (2026-12-14 10:36, 只读, CPU): walk → stand 切换那一拍, 舵机收到的目标位置跳了多大。

为什么看它: openloop_why_flip.py 显示在役件在冻住的交接姿态上不抖 (0.06), 抖动是被"交接后腿真的在动"带出来的;
  openloop_noise.py 显示观测噪声激不出在役件的翻转。那就该看切换那一拍塞给舵机的目标阶跃 —— 它才是让腿动起来的那一下,
  而且只用交接帧之前的记录 (walk 的目标) 和网络在第 0 帧的输出, 不依赖交接之后的记录。
两条线:
  ① 真机记录 (104 次交接, 黑匣子 tg, 线序 → 训练序): 第 0 帧目标 − 前一帧目标, 腿 5 关节 |Δ| 的均值 / 最大 (rad), 摔 vs 没摔。
     若摔的那几次跳变明显更大 → 跳变是真机风险因素, 候选在同一批姿态上的"预测跳变"才有比较的意义。
  ② 各网络在同一批交接帧上的预测跳变 |A0 − last0| (归一化动作单位; last0 = walk 最后一拍原始输出换算), 摔 vs 没摔。
输出 handover_step.json; 用法: python handover_step.py
"""
import json
import sys
import time
from pathlib import Path

import numpy as np

DF = Path(r"E:\duck_work\decel_fall")
sys.path.insert(0, str(DF))
import handover_openloop_cand as hoc  # noqa: E402


def q(xs, ps=(25, 50, 75)):
    xs = np.asarray(xs, dtype=float)
    return " / ".join("%.2f" % v for v in np.percentile(xs, ps))


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    hs = hoc.handovers()
    real = []
    for h in hs:
        fs, i = h["fs"], h["i"]
        step = np.abs(hoc.w2t(np.array(fs[i]["tg"]) - np.array(fs[i - 1]["tg"])))[hoc.LEGT]
        walk_a = np.abs(hoc.w2t((np.array(fs[i - 1]["tg"]) - hoc.HOME_W_WIRE) * hoc.vfac(fs[i - 1].get("V_min"))))[hoc.LEGT]
        stand_a0 = np.abs(hoc.w2t((np.array(fs[i]["tg"]) - hoc.HOME_S_WIRE) * hoc.vfac(fs[i].get("V_min"))))[hoc.LEGT]
        real.append(dict(cls=h["cls"], ev=h["ev"], step_mean=float(step.mean()), step_max=float(step.max()),
                         walk_last_max=float(walk_a.max()), stand_a0_max=float(stand_a0.max()),
                         home_gap=float(np.abs(hoc.HOME_S - hoc.HOME_W)[hoc.LEGT].mean())))
    res = dict(timestamp=time.strftime("%Y-%m-%d %H:%M:%S"), real={}, models={})
    print("① 真机记录: 切换那一拍的目标跳变 (rad, 腿 5 关节)")
    print("   %-6s n=%-3s 跳变均值 p25/50/75        跳变最大 p25/50/75      walk 最后一拍|a|max   stand 第0帧|a|max" % ("类别", ""))
    for c in ("减速摔", "没摔"):
        rs = [r for r in real if r["cls"] == c]
        res["real"][c] = dict(n=len(rs), step_mean_p50=float(np.median([r["step_mean"] for r in rs])),
                              step_max_p50=float(np.median([r["step_max"] for r in rs])))
        print("   %-6s n=%-3d %-26s %-24s %-20s %s" % (
            c, len(rs), q([r["step_mean"] for r in rs]), q([r["step_max"] for r in rs]),
            q([r["walk_last_max"] for r in rs]), q([r["stand_a0_max"] for r in rs])))
    print("   两个槽的 HOME 在腿上的平均差: %.3f rad (膝 %.3f, 踝 %.3f) —— 切换本身自带的跳变" % (
        real[0]["home_gap"], abs(hoc.HOME_S[3] - hoc.HOME_W[3]), abs(hoc.HOME_S[4] - hoc.HOME_W[4])))
    print("   摔的 8 次逐条: 事件  跳变均值  跳变最大  walk 最后一拍|a|max")
    for r in real:
        if r["cls"] == "减速摔":
            print("     %-20s %5.2f     %5.2f      %5.2f" % (r["ev"], r["step_mean"], r["step_max"], r["walk_last_max"]))
    # 跳变大小与摔的关系: 按跳变均值分箱
    sm = np.array([r["step_mean"] for r in real]); fl = np.array([r["cls"] == "减速摔" for r in real])
    edges = np.percentile(sm, [0, 50, 75, 90, 100])
    print("   按跳变均值分箱 (下界含):")
    res["real"]["bins"] = []
    for lo, hi in zip(edges[:-1], edges[1:]):
        m = (sm >= lo) & (sm <= hi) if hi == edges[-1] else (sm >= lo) & (sm < hi)
        res["real"]["bins"].append(dict(lo=float(lo), hi=float(hi), n=int(m.sum()), falls=int(fl[m].sum())))
        print("     [%.2f, %.2f] rad: 交接 %3d 次, 摔 %d 次 (%.1f%%)" % (lo, hi, int(m.sum()), int(fl[m].sum()), 100.0 * fl[m].mean()))

    print("\n② 各网络的预测跳变 |A0 − last0| (归一化动作, 腿 5 关节均值; 中位 [p25 / p75])")
    models = [("deployed(在役)", hoc.DEPLOYED)] + [(p.stem, p) for p in sorted(hoc.CAND.glob("r17*.onnx")) if "selfcheck" not in p.name]
    print("   %-16s %-26s %-26s %-14s" % ("模型", "摔 n=8", "没摔 n=96", "|A0| 中位 摔/没摔"))
    for name, path in models:
        net = hoc.Net(path)
        row = {}
        for c in ("减速摔", "没摔"):
            steps, a0 = [], []
            for h in hs:
                if h["cls"] != c:
                    continue
                A0 = net(hoc.obs_at(h["fs"], h["i"], h["last0"])[None, :])[0]
                steps.append(float(np.abs(A0 - h["last0"])[hoc.LEGT].mean()))
                a0.append(float(np.abs(A0)[hoc.LEGT].max()))
            row[c] = dict(n=len(steps), p50=float(np.median(steps)), p25=float(np.percentile(steps, 25)), p75=float(np.percentile(steps, 75)),
                          a0_p50=float(np.median(a0)))
        res["models"][name] = row
        print("   %-16s %-26s %-26s %5.2f / %5.2f" % (
            name[:16], "%.2f [%.2f / %.2f]" % (row["减速摔"]["p50"], row["减速摔"]["p25"], row["减速摔"]["p75"]),
            "%.2f [%.2f / %.2f]" % (row["没摔"]["p50"], row["没摔"]["p25"], row["没摔"]["p75"]),
            row["减速摔"]["a0_p50"], row["没摔"]["a0_p50"]))
    (DF / "handover_step.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
