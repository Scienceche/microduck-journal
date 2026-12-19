#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""静站段里陀螺 / 重力的静态值检查 (2026-12-20; 只读, CPU): 每段前 N 秒的均值、中位数、p2–p98, 以及逐秒均值。
为什么: 画出来的图上陀螺像有个 +0.2 rad/s 的平台, 而合并均值接近 0 —— 要分清是读图错了还是数算错了。
       陀螺静态偏置是策略的输入, 静站时真值应为 0; 训练噪声范围 ±0.03。
用法: python decel_fall\stand_gyro_bias.py <黑匣子目录> [--min-sec 15] [--sec 12]"""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import stand_head_twitch as sht  # noqa: E402
import stand_obs_replay as sor  # noqa: E402


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    args = [a for a in sys.argv[1:] if not a.startswith("--") and a != (sys.argv[sys.argv.index("--min-sec") + 1] if "--min-sec" in sys.argv else "")]
    sec = float(sys.argv[sys.argv.index("--sec") + 1]) if "--sec" in sys.argv else 12.0
    n_files, n_frames, fs = sht.load([args[0]])
    sts = sht.standing_stretches(fs)
    index = {round(f["wall"], 4): i for i, f in enumerate(fs)}
    for n, s in enumerate(sts):
        i0 = index[round(s[0]["wall"], 4)]
        m = min(len(s), int(sec / 0.02))
        B = sor.build(s[:m], fs[i0 - 1])
        g, gr = B["gyro"], B["grav"]
        print("段 %d (%.0f s) 前 %.0f s:" % (n + 1, len(s) * 0.02, m * 0.02))
        for k, nm in enumerate("xyz"):
            print("   陀螺 %s  均值 %+.4f  中位 %+.4f  p2–p98 %+.4f … %+.4f  σ %.4f" % (
                nm, g[:, k].mean(), np.median(g[:, k]), *np.percentile(g[:, k], [2, 98]), g[:, k].std()))
        for k, nm in enumerate("xy"):
            print("   重力 %s  均值 %+.4f  中位 %+.4f  p2–p98 %+.4f … %+.4f  σ %.4f" % (
                nm, gr[:, k].mean(), np.median(gr[:, k]), *np.percentile(gr[:, k], [2, 98]), gr[:, k].std()))
        print("   逐秒均值  陀螺 z: " + " ".join("%+.3f" % g[k:k + 50, 2].mean() for k in range(0, m - 49, 50)))
        print("   逐秒均值  陀螺 x: " + " ".join("%+.3f" % g[k:k + 50, 0].mean() for k in range(0, m - 49, 50)))
        print("   逐秒 σ    陀螺 z: " + " ".join("%.3f" % g[k:k + 50, 2].std() for k in range(0, m - 49, 50)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
