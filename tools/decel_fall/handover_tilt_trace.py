#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""只读诊断 (2026-12-14 17:42, GPU 约 2.5 GB): 交接电池里"最大倾角中位"为什么差这么多。

起因: show_battery_full.txt (17:44) —— 三种噪声下电池的全部字段。摔 / 翻转 / 抖动三列以前都看过, 最大倾角这一列漏了:
  [训练噪声 σ∈U(1,8) rad/s·τ∈U(5,250) ms]  在役 39° (摔 13.3%) | r17q_750 51° | r17t_250/500/750 59/55/54° | r17t_1000 43°
                                            | r17t_1250/1499 16/17° | run17s 六个存点 9–10°  —— 摔率都只有 0–1.6%
  [无额外噪声]                              全部 9–17° (在役 10°)
  也就是 r17q_750 和 run17t 前中段在这个大噪声条件下"栽过 45° 又拉回来"是家常便饭 (中位!), 后段存点和 run17s 不是。
  这一列直接对应用户的问题 (松杆后往前栽), 选候选之前得弄清它是什么动作: 是腿不动、纯靠惯性往前翻到很深才救回来,
  还是主动蹲下 / 迈步 (躯干前倾但稳), 还是噪声让策略乱动。

做什么: 与 verify_handover_reset.py 同一套环境 (import 它的 build; prob=1.0, 每个 env 从一个交接态出发), 多个策略各跑一遍 75 步,
  每个策略重置前都 torch.manual_seed(0) (起点应当相同 —— 打印出来核对), 逐 env 记:
    前倾角 (verify_handover_reset 的 lean_fwd 定义: asin(g_x), 前倾为正)、倾角、前向速度、根高度、腿关节目标
  输出: ① 起点核对 ② 时间线 (每 6 步): 前倾中位 / p10 / p90、前速中位、高度中位、当时倾角 >30° 的占比
        ③ 最大倾角: 中位 / p90、>30° 与 >45° 的占比、出现在第几步 (中位)、当时是前倾还是后仰、末尾是否拉回
        ④ 起始前速与最大倾角的相关 (秩相关)  ⑤ 腿目标随时间的中位 (看腿是动还是不动)
用法: python handover_tilt_trace.py --tag xxx --onnx deployed,cand/r17q_750.onnx,cand/r17t_750.onnx [--jv "1.0,8.0,0.005,0.25"]
      --jv base = 不加额外噪声; --n 256。结果写 handover_tilt_trace_<tag>.json。只读, 不改任何文件。
"""
import argparse
import json
import os
import sys
import time
from pathlib import Path

os.environ["MICRODUCK_HANDOVER_PROB"] = "1.0"
os.environ["MICRODUCK_HANDOVER_REAL_FRAC"] = "1.0"
DF = Path(r"E:\duck_work\decel_fall")
for p in (r"E:\duck_work\bam", r"E:\duck_work\microduck_rl\src", r"E:\duck_work\microduck_rl\scripts", str(DF)):
    if p not in sys.path:
        sys.path.insert(0, p)
import numpy as np  # noqa: E402
import torch  # noqa: E402

LEGT = [2, 3, 4, 11, 12]


def q(x, ps):
    return [round(float(v), 2) for v in torch.quantile(x.float(), torch.tensor(ps, device=x.device)).tolist()]


def spearman(a, b):
    ra, rb = a.argsort().argsort().float(), b.argsort().argsort().float()
    ra, rb = ra - ra.mean(), rb - rb.mean()
    return round(float((ra * rb).sum() / (ra.norm() * rb.norm() + 1e-9)), 3)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", required=True)
    ap.add_argument("--onnx", required=True, help="逗号分隔; deployed = 在役部署包")
    ap.add_argument("--jv", default="1.0,8.0,0.005,0.25", help='MICRODUCK_JV_NOISE 四个数; "base" = 不加额外噪声')
    ap.add_argument("--n", type=int, default=256)
    args = ap.parse_args()
    os.environ["VERIFY_HO_N"] = str(args.n)
    os.environ["VERIFY_HO_JV"] = "" if args.jv == "base" else args.jv
    t00 = time.time()
    import verify_handover_reset as vh  # noqa: E402  (读环境变量、build、tilt_of; main 不会跑)
    import decel_gate as dg  # noqa: E402
    import decel_handover_gate as hg  # noqa: E402
    print("[trace] tag=%s n=%d JV_NOISE=%r (%.0fs 导入)" % (args.tag, args.n, vh.JV, time.time() - t00), flush=True)
    dev = "cuda:0"
    env = vh.build(args.n, dev)
    robot = env.scene["robot"]
    servo_idx = [i for i, n in enumerate(robot.joint_names) if not n.startswith("passive_")]
    home = robot.data.default_joint_pos[0, servo_idx].detach().float()
    z0 = env.scene.env_origins[:, 2]
    print("[trace] 环境建好 (%.0fs), 步长 %.3f s" % (time.time() - t00, env.step_dt), flush=True)
    out = dict(tag=args.tag, jv=vh.JV, n=args.n, nets={})
    for item in args.onnx.split(","):
        path = str(hg.STAND) if item == "deployed" else str(Path(item).resolve())
        stem = "deployed" if item == "deployed" else Path(item).stem
        net = hg.Net(dg.DualOnnxMLP(path, dev), home, home, dev)
        torch.manual_seed(0)
        env.reset()
        obs = env.observation_manager.compute(update_history=True)
        v0 = robot.data.root_link_lin_vel_b[:, 0].clone()
        qsum = (obs["actor"][:, 6:20] + home.unsqueeze(0)).sum(1).clone()
        fwd, tilt, v, z, act, fell_now = [], [], [], [], [], []
        T = 75
        for t in range(T):
            g = obs["actor"][:, 3:6]
            fwd.append(torch.rad2deg(torch.asin(g[:, 0].clamp(-1, 1))).clone())
            tilt.append(vh.tilt_of(robot).clone())
            v.append(robot.data.root_link_lin_vel_b[:, 0].clone())
            z.append((robot.data.root_link_pos_w[:, 2] - z0).clone())
            a = net.act(obs["actor"])
            act.append(a.clone())
            obs, *_ = env.step(a)
        g = obs["actor"][:, 3:6]
        fwd.append(torch.rad2deg(torch.asin(g[:, 0].clamp(-1, 1))).clone())
        tilt.append(vh.tilt_of(robot).clone())
        v.append(robot.data.root_link_lin_vel_b[:, 0].clone())
        z.append((robot.data.root_link_pos_w[:, 2] - z0).clone())
        fwd, tilt, v, z = (torch.stack(x) for x in (fwd, tilt, v, z))        # (T+1, n)
        act = torch.stack(act)                                                 # (T, n, 14)
        fell = dg.fell_metric(tilt[1:], env.step_dt).float()          # 与电池同一口径: 每步之后量的 T 帧
        maxt, argmax = tilt.max(0)
        fwd_at = fwd.gather(0, argmax.unsqueeze(0))[0]
        rec = dict(stem=stem, onnx=path, start=dict(fwd_p50=q(fwd[0], [0.5]), v_p50=q(v[0], [0.5]), v_p10=q(v[0], [0.1]),
                                                    v_p90=q(v[0], [0.9]), tilt_p50=q(tilt[0], [0.5]), z_p50=q(z[0], [0.5]),
                                                    qsum_sum=round(float(qsum.sum()), 3)),
                   fell_pct=round(100 * float(fell.mean()), 1),
                   max_tilt=q(maxt, [0.1, 0.5, 0.9]), over30_pct=round(100 * float((maxt > 30).float().mean()), 1),
                   over45_pct=round(100 * float((maxt > 45).float().mean()), 1),
                   argmax_p50=float(argmax.float().median()), fwd_at_max_p50=q(fwd_at, [0.1, 0.5, 0.9]),
                   fwd_at_max_pos_pct=round(100 * float((fwd_at > 0).float().mean()), 1),
                   final_tilt_p50=q(tilt[-1], [0.5]), final_v_p50=q(v[-1], [0.5]), rho_v0_maxt=spearman(v0, maxt),
                   timeline=[], legs=[])
        print("\n=== %s ===" % stem, flush=True)
        print("  起点: 前倾中位 %s°  前速中位 %s m/s (p10 %s, p90 %s)  高度中位 %s  关节角合计 %.1f  (各策略应相同)" % (
            rec["start"]["fwd_p50"][0], rec["start"]["v_p50"][0], rec["start"]["v_p10"][0], rec["start"]["v_p90"][0],
            rec["start"]["z_p50"][0], rec["start"]["qsum_sum"]), flush=True)
        print("  摔 %.1f%% | 最大倾角 p10/p50/p90 = %s° | >30°: %.1f%%  >45°: %.1f%% | 出现在第 %.0f 步 (中位) | 那一帧前倾 p10/p50/p90 = %s° (前倾的占 %.1f%%)"
              % (rec["fell_pct"], rec["max_tilt"], rec["over30_pct"], rec["over45_pct"], rec["argmax_p50"], rec["fwd_at_max_p50"],
                 rec["fwd_at_max_pos_pct"]), flush=True)
        print("  末尾: 倾角中位 %s°  前速中位 %s | 起始前速 ↔ 最大倾角 秩相关 %s" % (
            rec["final_tilt_p50"], rec["final_v_p50"], rec["rho_v0_maxt"]), flush=True)
        print("  步   t(s)  前倾p10   中位   p90 | >30°占比  前速中位  高度中位 | 腿目标中位 (训练序 2,3,4 | 11,12)", flush=True)
        for t in list(range(0, T + 1, 6)) + [T]:
            row = dict(t=t, fwd=q(fwd[t], [0.1, 0.5, 0.9]), over30=round(100 * float((tilt[t] > 30).float().mean()), 1),
                       v=q(v[t], [0.5]), z=q(z[t], [0.5]))
            rec["timeline"].append(row)
            legs = [round(float(act[t][:, j].median()), 2) for j in LEGT] if t < T else None
            if legs is not None:
                rec["legs"].append(dict(t=t, med=legs))
            print("  %3d  %.2f  %6.1f %6.1f %6.1f | %6.1f%%  %7.3f  %7.3f | %s" % (
                t, t * env.step_dt, row["fwd"][0], row["fwd"][1], row["fwd"][2], row["over30"], row["v"][0], row["z"][0],
                " ".join("%+.2f" % x for x in legs) if legs else ""), flush=True)
        # 摔了的 vs 没摔的分开看最大倾角
        if bool((fell > 0).any()) and bool((fell == 0).any()):
            print("  摔了的 %d 个: 最大倾角中位 %.1f°; 没摔的 %d 个: %.1f°" % (
                int(fell.sum()), float(maxt[fell > 0].median()), int((fell == 0).sum()), float(maxt[fell == 0].median())), flush=True)
        out["nets"][stem] = rec
    (DF / ("handover_tilt_trace_%s.json" % args.tag)).write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print("\n[trace] 写出 handover_tilt_trace_%s.json (%.0fs)" % (args.tag, time.time() - t00), flush=True)


if __name__ == "__main__":
    main()
