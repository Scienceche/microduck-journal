#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""交接状态池去噪副本 (2026-12-14 10:50, 只读原池, 写新文件): 把"20 Hz 差商噪声底"从池里的关节速度中去掉。

为什么: handover_per_state.py 显示仿真里在役件从"真机摔的 8 个状态"和"没摔的 96 个状态"出发表现不分 (抖动 0.64 / 0.62, 摔 10.0 / 10.1%),
  真机是 0.93 / 0.17、摔 8 / 0。池里的关节速度是 20 Hz 关节角中心差商 (handover_qd_stats.py): 腿部 rms 摔 1.56、没摔 1.03 rad/s,
  而安静站立帧同样差商的噪声底已有 0.93 —— 没摔的状态里约 80% 的方差是噪声 (1.03² = 1.06, 噪声 0.93² = 0.86)。
  原池把这份"假腿速"原样 (×0.8–1.25) 塞给了仿真, 所以仿真里没摔的状态腿也在动。
做法: 每条按"腿部 rms 相对噪声底"整体缩放 s = sqrt(max(1 - (σ_n / rms)², 0)), σ_n = 0.93 rad/s (逐关节同比例缩放, 方向不变);
  rms ≤ σ_n 的条目关节速度置 0。躯干倾角变化率同理: 噪声 σ 取 19.4 °/s (交接帧), s 同式。
  只写新文件 handover_states_denoised.json, 并在每条里记 scale_qd / scale_rate; 原池不动。
用法: python make_pool_denoised.py
"""
import json
import sys
from pathlib import Path

import numpy as np

SRC = Path(r"E:\duck_work\handover_states.json")
DST = Path(r"E:\duck_work\handover_states_denoised.json")
LEGT = [2, 3, 4, 11, 12]
SIGMA_QD, SIGMA_RATE = 0.93, 19.4


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    pool = json.loads(SRC.read_text(encoding="utf-8"))
    out, stat = [], {"摔": [], "没摔": []}
    for e in pool:
        qd = np.array(e["qd"], dtype=float)
        rms = float(np.sqrt(np.mean(qd[LEGT] ** 2)))
        sq = float(np.sqrt(max(1.0 - (SIGMA_QD / max(rms, 1e-9)) ** 2, 0.0)))
        rate = np.array([e.get("rate_fwd", 0.0), e.get("rate_lat", 0.0)], dtype=float)
        r_rms = float(np.sqrt(np.mean(rate ** 2)))
        sr = float(np.sqrt(max(1.0 - (SIGMA_RATE / max(r_rms, 1e-9)) ** 2, 0.0)))
        n = dict(e)
        n["qd_raw"] = e["qd"]
        n["qd"] = (qd * sq).tolist()
        n["rate_fwd"], n["rate_lat"] = float(rate[0] * sr), float(rate[1] * sr)
        n["scale_qd"], n["scale_rate"], n["qd_rms_raw"] = sq, sr, rms
        out.append(n)
        stat["摔" if e.get("fell") else "没摔"].append((rms, sq))
    DST.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    back = json.loads(DST.read_text(encoding="utf-8"))
    assert len(back) == len(pool)
    print("原池 %d 条 → 去噪池 %d 条: %s" % (len(pool), len(back), DST))
    for c, xs in stat.items():
        r = np.array(xs)
        print("  %-4s n=%-3d 原腿部 rms p25/50/75 = %.2f / %.2f / %.2f rad/s → 缩放系数 p25/50/75 = %.2f / %.2f / %.2f; 置 0 的 %d 条" % (
            c, len(r), *np.percentile(r[:, 0], [25, 50, 75]), *np.percentile(r[:, 1], [25, 50, 75]), int((r[:, 1] == 0).sum())))
    ev = sorted({e.get("ev") for e in pool})
    print("  池里不同事件名 %d 个; 摔的事件: %s" % (len(ev), sorted({e.get("ev") for e in pool if e.get("fell")})))
    print("  每条字段: %s" % sorted(pool[0].keys()))


if __name__ == "__main__":
    main()
