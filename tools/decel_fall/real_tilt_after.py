#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""只读 (2026-12-14 18:02, CPU): 真机上松杆交给 stand 槽之后, 躯干倾角怎么走的 —— 真机有没有"栽过 45° 又拉回来"这种事。

为什么要看: handover_lurch_pose_base.log (仿真, 同一批真机交接态) —— 在役 stand 槽 10% 的交接躯干前倾超过 45°, 其中只有 0.8% 判摔;
  r17q_750 / r17t_750 是 46% (判摔 0–0.4%), r17t_1250 / 1499 22–27%, run17s 4–5%。动作是"迈一大步接住"(脚抬 2–7 cm, 头没着地)。
  如果真机上在役件也经常"栽过 45° 再救回来", 那仿真的"判摔率"低估不了多少; 如果真机上不摔的松杆从没超过 30–40°,
  那就是真机一旦栽过这个角度基本就摔了 (真机 8/104 ≈ 仿真 10% 的"栽"), 仿真里"栽了又救回来"的候选上机大概率是摔。
取数: decel_fall/raw/ev_*.json.gz 黑匣子事件 (交接后仍是 stand 槽在驱动的真实记录), 交接表复用 handover_openloop_cand.handovers() (104 次去重交接)。
输出: 没摔 / 摔 两组, 交接后 1.5 s 内最大倾角的分位数, 超过 30° / 45° 的次数; 以及交接后倾角随时间的分位 (每次交接按 wall 时间对齐)。
"""
import sys
from pathlib import Path

DF = Path(r"E:\duck_work\decel_fall")
sys.path.insert(0, str(DF))
sys.path.insert(0, r"E:\duck_work\microduck_rl\scripts")
import numpy as np  # noqa: E402
import handover_openloop_cand as hoc  # noqa: E402


def pct(x, ps=(50, 75, 90, 95, 100)):
    return " ".join("p%d %.1f" % (p, float(np.percentile(x, p))) for p in ps) if len(x) else "—"


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    hs = hoc.handovers()
    print("去重交接 %d 次; 类别: %s" % (len(hs), {c: sum(1 for h in hs if h["cls"] == c) for c in sorted(set(h["cls"] for h in hs))}))
    rows = []
    for h in hs:
        fs, i = h["fs"], h["i"]
        t0 = fs[i].get("wall")
        post = [(f.get("wall") - t0, f.get("tilt")) for f in fs[i:i + 60]
                if f.get("wall") is not None and t0 is not None and f.get("tilt") is not None and 0 <= f.get("wall") - t0 <= 1.5]
        if len(post) < 5:
            continue
        tl = np.array([t[1] for t in post], dtype=float)
        rows.append(dict(cls=h["cls"], ev=h["ev"], tilt0=fs[i].get("tilt"), maxt=float(tl.max()), n=len(post),
                         t_over30=next((t for t, v in post if v > 30), None), t_over45=next((t for t, v in post if v > 45), None),
                         series=[(round(t, 2), round(float(v), 1)) for t, v in post], dz=(fs[i].get("phase"), fs[i].get("mode"))))
    print("交接后 1.5 s 内有 ≥5 帧记录的: %d 次 (帧间隔约 60 ms 以上, 黑匣子抽稀过 → 峰值可能被漏采)" % len(rows))
    for cls in sorted(set(r["cls"] for r in rows)):
        sub = [r for r in rows if r["cls"] == cls]
        m = np.array([r["maxt"] for r in sub])
        print("\n[%s] %d 次  交接那一帧倾角: %s" % (cls, len(sub), pct(np.array([r["tilt0"] for r in sub], dtype=float), (50, 90, 100))))
        print("   交接后 1.5 s 内最大倾角: %s" % pct(m))
        print("   最大倾角 >30°: %d 次; >45°: %d 次; 末帧仍 >45°: %d 次" % (
            int((m > 30).sum()), int((m > 45).sum()), int((np.array([r["series"][-1][1] for r in sub]) > 45).sum())))
        big = sorted((r for r in sub if r["maxt"] > 30), key=lambda r: -r["maxt"])
        for r in big[:14]:
            print("     %s  最大 %.0f°  轨迹(秒,°): %s" % (r["ev"], r["maxt"], " ".join("%.1f:%.0f" % (t, v) for t, v in r["series"][::2])))
    # 按时间对齐的分位曲线
    for cls in sorted(set(r["cls"] for r in rows)):
        sub = [r for r in rows if r["cls"] == cls]
        line = []
        for tt in np.arange(0, 1.51, 0.2):
            vals = [min(r["series"], key=lambda p: abs(p[0] - tt))[1] for r in sub if abs(min(r["series"], key=lambda p: abs(p[0] - tt))[0] - tt) <= 0.07]
            line.append("%.1fs:%s" % (tt, pct(np.array(vals), (50, 90)) if vals else "—"))
        print("\n[%s] 交接后倾角 分位: %s" % (cls, " | ".join(line)))


if __name__ == "__main__":
    main()
