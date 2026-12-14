#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""只读诊断 (2026-12-14 17:55, GPU 约 2.5 GB): handover_tilt_trace 查出来的"前栽 50–60° 又拉回来"到底是什么动作。

已知 (handover_tilt_trace_base.log, 无额外噪声): r17q_750 / r17t_750 有 46–48% 的交接躯干前倾超过 45°, r17t_1250 / 1499 22–26%,
  在役件 9.8% (基本就是真摔的那 2.3% + 少数救回来), run17s 5.5%。最大倾角出现在交接后第 18–22 步 (0.36–0.44 s), 九成是前倾。
要分的几种可能: ① 头 / 嘴先着地当第三个支撑点再撑起来 (嘴啃泥); ② 迈一步接住 (脚离地, 躯干随之前倾); ③ 腿不动、光靠脚踝 torque 硬顶 (躯干大角度前倾但脚不离地)。
做法: 与 handover_tilt_trace 同一套环境与种子 (起点相同), 每个 env 记 全程 根高度 / 前向位移 / 头部两个 body (neck_pitch, jaw_soft) 的高度 / 两只脚 (ankle_left, ankle_right) 的高度,
  按"最大倾角"把 env 分成 栽 (>45°) / 中 (20–45°) / 稳 (<20°) 三组, 各组报: 最大倾角那一帧的头高、脚高、前移距离; 栽的那组里
  "头最低点 < 1.5 cm"的占比 (≈嘴着地)、"最大倾角前 0.4 s 内有脚抬过 2 cm"的占比 (≈迈步)、从起步到停住的前移距离。
用法: python handover_lurch_pose.py --tag xxx --onnx deployed,cand/r17t_750.onnx,... [--jv base|"1.0,8.0,0.005,0.25"|"4.0,4.0,0.15,0.15"]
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
import torch  # noqa: E402

HEAD = ["neck_pitch", "jaw_soft"]
FEET = ["ankle_left", "ankle_right"]


def q(x, ps=(0.25, 0.5, 0.75)):
    return " / ".join("%.3f" % float(v) for v in torch.quantile(x.float(), torch.tensor(ps, device=x.device)).tolist())


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", required=True)
    ap.add_argument("--onnx", required=True)
    ap.add_argument("--jv", default="base", help='MICRODUCK_JV_NOISE 四个数; "base" = 不加额外噪声')
    ap.add_argument("--n", type=int, default=256)
    args = ap.parse_args()
    os.environ["VERIFY_HO_N"] = str(args.n)
    os.environ["VERIFY_HO_JV"] = "" if args.jv == "base" else args.jv
    t00 = time.time()
    import verify_handover_reset as vh  # noqa: E402
    import decel_gate as dg  # noqa: E402
    import decel_handover_gate as hg  # noqa: E402
    print("[pose] tag=%s n=%d JV_NOISE=%r (%.0fs 导入)" % (args.tag, args.n, vh.JV, time.time() - t00), flush=True)
    dev = "cuda:0"
    env = vh.build(args.n, dev)
    robot = env.scene["robot"]
    names = list(robot.body_names)
    hi = [names.index(b) for b in HEAD]
    fi = [names.index(b) for b in FEET]
    servo_idx = [i for i, n in enumerate(robot.joint_names) if not n.startswith("passive_")]
    home = robot.data.default_joint_pos[0, servo_idx].detach().float()
    z0 = env.scene.env_origins[:, 2]
    x0z = env.scene.env_origins[:, :2]
    print("[pose] 环境建好 (%.0fs); body: %s" % (time.time() - t00, names), flush=True)
    out = dict(tag=args.tag, jv=vh.JV, n=args.n, nets={})
    T = 75
    for item in args.onnx.split(","):
        path = str(hg.STAND) if item == "deployed" else str(Path(item).resolve())
        stem = "deployed" if item == "deployed" else Path(item).stem
        net = hg.Net(dg.DualOnnxMLP(path, dev), home, home, dev)
        torch.manual_seed(0)
        env.reset()
        obs = env.observation_manager.compute(update_history=True)
        HZ, FZ, RZ, RX, TILT = [], [], [], [], []
        for t in range(T + 1):
            bp = robot.data.body_com_pos_w        # mjlab 的 body 位置字段叫 body_com_pos_w (第一版写成 body_pos_w, AttributeError)
            HZ.append((bp[:, hi, 2] - z0[:, None]).clone())
            FZ.append((bp[:, fi, 2] - z0[:, None]).clone())
            RZ.append((robot.data.root_link_pos_w[:, 2] - z0).clone())
            RX.append((robot.data.root_link_pos_w[:, :2] - x0z).clone())
            TILT.append(vh.tilt_of(robot).clone())
            if t == T:
                break
            obs, *_ = env.step(net.act(obs["actor"]))
        HZ, FZ, RZ, RX, TILT = (torch.stack(x) for x in (HZ, FZ, RZ, RX, TILT))     # (T+1, n[, k])
        fwd = torch.linalg.vector_norm(RX, dim=2)                                   # 距起点的水平距离
        maxt, argmax = TILT.max(0)
        fell = dg.fell_metric(TILT[1:], env.step_dt)
        hmin = HZ[:argmax.max() + 1].amin(0).amin(1)                                 # 每个env 到自己最大倾角那一帧为止, 头部两 body 的最低点
        rows = torch.arange(args.n, device=dev)
        # 最大倾角前 0.4 s (20 步) 内脚的最大抬升 (相对起步时的脚高)
        lift = torch.stack([(FZ[max(0, int(a) - 20):int(a) + 1, k] - FZ[0, k]).max() for k, a in zip(rows.tolist(), argmax.tolist())])
        hz_at = HZ[argmax, rows]                                                     # (n, 2)
        fz_at = FZ[argmax, rows]
        disp_at = fwd[argmax, rows]
        rec = dict(stem=stem, fell_pct=round(100 * float(fell.float().mean()), 1))
        print("\n=== %s ===  摔 %.1f%% | 最大倾角 p25/p50/p75 = %s°" % (stem, rec["fell_pct"], q(maxt)), flush=True)
        print("  组       n   | 最大倾角那一帧: 根高   头高(neck_pitch / jaw_soft)   左脚高  右脚高 | 前移(m) p25/p50/p75 | 头最低<1.5cm 占比 | 迈步(脚抬>2cm) 占比 | 到这一帧前移 p50",
              flush=True)
        rec["groups"] = {}
        for gname, m in (("栽 >45°", maxt > 45), ("中 20–45°", (maxt > 20) & (maxt <= 45)), ("稳 ≤20°", maxt <= 20)):
            if not bool(m.any()):
                print("  %-9s 0" % gname)
                continue
            g = dict(n=int(m.sum()), root_z=q(RZ[argmax, rows][m]), head_z=[q(hz_at[m][:, j]) for j in range(2)], foot_z=[q(fz_at[m][:, j]) for j in range(2)],
                     disp_end=q(fwd[-1][m]), head_touch_pct=round(100 * float((hmin[m] < 0.015).float().mean()), 1),
                     step_pct=round(100 * float((lift[m] > 0.02).float().mean()), 1), disp_at=q(disp_at[m]))
            rec["groups"][gname] = g
            print("  %-9s %3d |   %s   %s / %s    %s  %s |  %s  |  %5.1f%%  |  %5.1f%%  | %s" % (
                gname, g["n"], g["root_z"], g["head_z"][0], g["head_z"][1], g["foot_z"][0], g["foot_z"][1], g["disp_end"],
                g["head_touch_pct"], g["step_pct"], g["disp_at"][1]), flush=True)
        # 起步时脚离地的那只 (交接态是迈步中) —— 与"栽"是否相关
        print("  全部: 起步时 左脚高 %s  右脚高 %s (p25/p50/p75) | 末尾前移 %s m | 末尾头高 jaw %s m" % (
            q(FZ[0][:, 0]), q(FZ[0][:, 1]), q(fwd[-1]), q(HZ[-1][:, 1])), flush=True)
        out["nets"][stem] = rec
    (DF / ("handover_lurch_pose_%s.json" % args.tag)).write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print("\n[pose] 写出 handover_lurch_pose_%s.json (%.0fs)" % (args.tag, time.time() - t00), flush=True)


if __name__ == "__main__":
    main()
