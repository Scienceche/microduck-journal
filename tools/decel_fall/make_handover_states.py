#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""真机交接状态池 (2026-12-14, 只读, CPU): 把黑匣子里每一次 walk→stand 交接"那一拍"的状态做成训练重置用的 JSON。

给 run17s 的 set_handover_state 用 (patch_run17s_env.py): 训练重置时按概率把 env 放进这些真实姿态里。
来源: decel_fall/raw/ev_*.json.gz (12-13 22:05–23:34, 20 Hz); 去重口径与 handover_openloop_cand.py 相同
  (同一拍出现在多个事件文件里只算一次; 交接帧已倾 ≥45° 的、切进技能的不计) → 104 次: 摔 8 / 没摔 96。
每条: gravity [gx, gy, gz] (机体系单位重力向量, gx>0 = 前倾), joints [14 rad 训练序, 绝对角; 右踝没记, 取 -左踝],
      last [14 rad 训练序, walk 最后一拍的原始动作 = (目标 - walk HOME)·V/7.4], fell bool, ev 事件名, tilt_deg,
      qd [14 rad/s 训练序] + rate_fwd / rate_lat [°/s]: 交接帧前后两帧中心差商估的关节速度和倾角变化率 (vel_est=False 时为 0),
      z: 该姿态下"最低的脚正好触地"时的躯干高度 m (由 handover_pool_calib.py 补, 没补时条目里没有这个键)。
摔的 8 次重复 3 遍入池 (8×3 + 96 = 120 条), 让"摔过的那种交接"在池里不是 8%。
黑匣子没记的根线速度由 set_handover_state 随机采 (U(0.05, 0.6) m/s, 走线指令上限 0.4)。
输出 E:\duck_work\handover_states.json + 打印摘要。
"""
import json
import sys
from pathlib import Path

import numpy as np

import handover_openloop_cand as hoc
import handover_qd_stats as hqs
import handover_rate_stats as hrs

OUT = Path(r"E:\duck_work\handover_states.json")
REPEAT_FALL = 3


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    hs = hoc.handovers()
    rows = []
    for h in hs:
        f = h["fs"][h["i"]]
        q = np.array(f["q"], dtype=np.float64)
        gx, gy = f["gx"], f["gy"]
        # 2026-12-14 09:40: 黑匣子没有速度通道 —— 关节速度、倾角变化率用交接帧前后两帧的中心差商估
        # (handover_qd_stats.py / handover_rate_stats.py: 腿部约 1 rad/s rms; 摔的 8 次前倾变化率中位 +17°/s, 没摔 -5°/s)。
        # 估不出来 (前后帧缺) 时用 0 并标 "vel_est": false。z 由 handover_pool_calib.py 用仿真正运动学补上 (最低的脚正好触地)。
        fs, i = h["fs"], h["i"]
        v = hqs.estimate(fs, i)
        if 1 <= i < len(fs) - 1:
            dt = fs[i + 1]["wall"] - fs[i - 1]["wall"]
            a, b = hrs.lean(fs[i - 1]), hrs.lean(fs[i + 1])
            rf = (b[0] - a[0]) / dt if 0.03 <= dt <= 0.25 else 0.0
            rl = (b[1] - a[1]) / dt if 0.03 <= dt <= 0.25 else 0.0
        else:
            rf = rl = 0.0
        rows.append(dict(
            gravity=[round(gx, 5), round(gy, 5), round(-float(np.sqrt(max(1e-6, 1.0 - gx * gx - gy * gy))), 5)],
            joints=[round(float(v), 4) for v in hoc.w2t(q)],
            last=[round(float(v), 4) for v in h["last0"]],
            qd=[round(float(x), 3) for x in v] if v is not None else [0.0] * 14,
            rate_fwd=round(float(rf), 2), rate_lat=round(float(rl), 2),
            vel_est=bool(v is not None),
            fell=bool(h["cls"] == "减速摔"), ev=h["ev"], tilt_deg=h["tilt"],
        ))
    pool = []
    for r in rows:
        pool.extend([r] * (REPEAT_FALL if r["fell"] else 1))
    OUT.write_text(json.dumps(pool, ensure_ascii=False), encoding="utf-8")
    g = np.array([r["gravity"] for r in rows])
    j = np.array([r["joints"] for r in rows])
    a = np.array([r["last"] for r in rows])
    print("交接 %d 次 (摔 %d / 没摔 %d) → 池 %d 条 (摔的重复 %d 遍) → %s" % (len(rows), sum(r["fell"] for r in rows), len(rows) - sum(r["fell"] for r in rows), len(pool), REPEAT_FALL, OUT))
    print("重力 gx 中位 %.3f (最小 %.3f 最大 %.3f), gy 中位 %.3f (最小 %.3f 最大 %.3f), |g| 范围 %.4f–%.4f" % (
        np.median(g[:, 0]), g[:, 0].min(), g[:, 0].max(), np.median(g[:, 1]), g[:, 1].min(), g[:, 1].max(),
        np.linalg.norm(g, axis=1).min(), np.linalg.norm(g, axis=1).max()))
    print("关节角 (训练序) 最小 / 最大:", np.round(j.min(0), 2).tolist(), "/", np.round(j.max(0), 2).tolist())
    print("上一拍动作 腿部最大 |a| 中位 %.2f 最大 %.2f" % (np.median(np.abs(a[:, hoc.LEGT]).max(1)), np.abs(a).max()))
    assert all(len(r["gravity"]) == 3 and len(r["joints"]) == 14 and len(r["last"]) == 14 and len(r["qd"]) == 14 for r in pool)
    assert all(r["vel_est"] for r in pool), "有交接帧估不出速度 (需要再查)"
    d = np.array([r["qd"] for r in rows])
    rf = np.array([r["rate_fwd"] for r in rows])
    print("关节速度估计 (训练序) 腿部 rms %.2f rad/s; 前倾变化率 p25 %.1f p50 %.1f p75 %.1f °/s (摔的中位 %.1f)" % (
        np.sqrt((d[:, hoc.LEGT] ** 2).mean()), *np.quantile(rf, [.25, .5, .75]).tolist(), np.median(rf[[r["fell"] for r in rows]])))
    assert np.isfinite(d).all() and np.isfinite(rf).all()
    assert np.isfinite(j).all() and np.isfinite(a).all() and np.isfinite(g).all()
    assert np.abs(j).max() < 3.2, np.abs(j).max()
    back = json.loads(OUT.read_text(encoding="utf-8"))
    assert len(back) == len(pool) and back[0]["joints"] == pool[0]["joints"]
    print("回读校验通过")


if __name__ == "__main__":
    main()
