#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""松杆交接时的躯干姿态与摔率 (2026-12-14, 只读, CPU)。接 handover_openloop_cand.py (复用它的去重交接表)。

线索: 开环测试里, 摔的 8 次交接在交接帧的前倾 (gx) 中位 4.1°, 没摔的 96 次是 -0.1°。本脚本把 前倾 / 侧倾 / 倾角 /
倾角变化率 / 腿部动作 各自分箱算摔率, 再看"前倾 + 动作"联合条件能把多少次摔挡在外面 —— 给固件"停稳再交"的闸门选条件。
只做相关 (交接之后录到的是在役 stand 槽的动作, 没法离线模拟"walk 继续跑"会怎样)。
"""
import sys

import numpy as np

import handover_openloop_cand as hoc


def bins(rows, key, edges, fmt):
    x = np.array([r[key] for r in rows], dtype=np.float64)
    y = np.array([r["fell"] for r in rows])
    out = []
    for lo, hi in zip(edges[:-1], edges[1:]):
        m = (x >= lo) & (x < hi)
        out.append("  [%s, %s): 交接 %3d 次, 摔 %d (%s)" % (fmt % lo, fmt % hi, int(m.sum()), int(y[m].sum()),
                                                        ("%.0f%%" % (100 * y[m].mean())) if m.any() else "-"))
    return out


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    hs = hoc.handovers()
    rows = []
    for h in hs:
        fs, i = h["fs"], h["i"]
        t0, t1 = fs[i - 1].get("tilt"), fs[i].get("tilt")
        d = hoc.dt(fs, i)
        rows.append(dict(fell=h["cls"] == "减速摔", fwd=h["tilt_fwd"], lat=h["tilt_lat"], abs_lat=abs(h["tilt_lat"]), tilt=h["tilt"],
                         rate=(t1 - t0) / d if (t0 is not None and t1 is not None) else np.nan,
                         act=float(np.abs(h["last0"][hoc.LEGT]).max())))
    nf = sum(r["fell"] for r in rows)
    print("去重后的交接 %d 次, 摔 %d" % (len(rows), nf))
    print("按交接帧 前倾 (gx>0 = 向前):")
    print("\n".join(bins(rows, "fwd", [-30, -3, -1.5, 0, 1.5, 3, 5, 30], "%.1f")))
    print("按交接帧 侧倾 (gy):")
    print("\n".join(bins(rows, "lat", [-30, -3, -1.5, 0, 1.5, 3, 30], "%.1f")))
    print("按交接帧 总倾角:")
    print("\n".join(bins(rows, "tilt", [0, 2, 3.5, 5, 7, 90], "%.1f")))
    print("按交接帧 倾角变化率 (°/s):")
    print("\n".join(bins(rows, "rate", [-90, 0, 5, 10, 20, 400], "%.0f")))
    print("按 walk 最后一拍腿部动作最大 (rad):")
    print("\n".join(bins(rows, "act", [0, 0.3, 0.45, 0.6, 9], "%.2f")))
    print("\n联合条件 (若交接只在满足条件时发生, 被挡掉的交接里含多少次摔):")
    for name, fn in (
            ("动作 ≤ 0.45", lambda r: r["act"] <= 0.45),
            ("|前倾| ≤ 2°", lambda r: abs(r["fwd"]) <= 2.0),
            ("|前倾| ≤ 3°", lambda r: abs(r["fwd"]) <= 3.0),
            ("|前倾| ≤ 2° 且 |侧倾| ≤ 3°", lambda r: abs(r["fwd"]) <= 2.0 and abs(r["lat"]) <= 3.0),
            ("|前倾| ≤ 3° 且 |侧倾| ≤ 3°", lambda r: abs(r["fwd"]) <= 3.0 and abs(r["lat"]) <= 3.0),
            ("倾角变化率 ≤ 10°/s", lambda r: not (r["rate"] > 10)),
            ("动作 ≤ 0.45 且 |前倾| ≤ 3° 且 |侧倾| ≤ 3°", lambda r: r["act"] <= 0.45 and abs(r["fwd"]) <= 3.0 and abs(r["lat"]) <= 3.0),
            ("动作 ≤ 0.6 且 |前倾| ≤ 3° 且 |侧倾| ≤ 3° 且 变化率 ≤ 10", lambda r: r["act"] <= 0.6 and abs(r["fwd"]) <= 3.0 and abs(r["lat"]) <= 3.0 and not (r["rate"] > 10))):
        hold = [r for r in rows if not fn(r)]
        print("  %-44s 被挡 %3d 次交接, 其中摔 %d/%d; 放行 %3d 次里摔 %d" % (
            name, len(hold), sum(r["fell"] for r in hold), nf, len(rows) - len(hold), sum(r["fell"] for r in rows if fn(r))))
    print("\n摔的 8 次: 前倾 侧倾 倾角 变化率 动作")
    for r in rows:
        if r["fell"]:
            print("  前倾 %5.1f°  侧倾 %5.1f°  倾角 %4.1f°  变化率 %5.1f°/s  动作 %.2f" % (r["fwd"], r["lat"], r["tilt"], r["rate"], r["act"]))


if __name__ == "__main__":
    main()
