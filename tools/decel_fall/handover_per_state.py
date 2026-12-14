#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""交接电池按"真机状态"分组 (2026-12-14 10:47, GPU 约 2.5 GB): 仿真的闭合回路能不能复现在役件在真机上的
"摔的那 8 次交接抖、没摔的不抖"? 能, 仿真电池才是候选的可信离线预测; 不能, 就如实写"仿真缺触发条件"。

做法: 与 verify_handover_reset.py 同一套环境 (直接 import 它的 build), prob=1.0、real_frac=1.0 → 每个 env 都从一个真机交接状态出发。
  重置时记下"第几个 env 拿了池里第几条" (set_handover_state 里那次 torch.randint(池大小) 的输出; prob=1 时 env k ↔ idx[k]),
  跑 1.5 s, 逐 env 记 摔 / 抖动 / 最大倾角, 按池条目的 fell 标记分组。多条重置 → 每条状态约 20+ 个样本。
  另把真机记录里每次交接后 0.5 s 的抖动 (黑匣子 tg, 在役 stand 的实际输出) 按事件名对到池条目上, 与仿真逐条比。
用法: python handover_per_state.py --tag deployed [--onnx X.onnx] [--n 128] [--resets 24]
      环境变量 VERIFY_HO_JV="" = 不加额外噪声。输出 handover_per_state_<tag>_<噪声>.json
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
import verify_handover_reset as vh  # noqa: E402  (读环境变量、build、tilt_of; main 不会跑)
import decel_gate as dg  # noqa: E402
import decel_handover_gate as hg  # noqa: E402
import handover_openloop_cand as hoc  # noqa: E402


def real_chat_list():
    """真机记录: 每次交接后 9 帧在役 stand 的实际输出抖动 (与 handover_openloop_cand 同一换算)。一个事件文件里有多次交接,
    所以按 (事件名 + 关节角最近邻) 对到池条目上 —— 第一版按事件名建字典, 同一事件的多次交接被后一次覆盖 (只剩 28 条), 已改。"""
    out = []
    for n, h in enumerate(hoc.handovers()):
        fs, i = h["fs"], h["i"]
        A = np.array([hoc.w2t((np.array(fs[m]["tg"]) - hoc.HOME_S_WIRE) * hoc.vfac(fs[m].get("V_min"))) for m in range(i, min(i + hoc.K, len(fs)))])
        if len(A) < 3:
            continue
        out.append(dict(id=n, ev=h["ev"], joints=hoc.w2t(np.array(fs[i]["q"], dtype=float)), chat=float(np.abs(np.diff(A, axis=0))[:, hoc.LEGT].mean()),
                        cls=h["cls"]))
    return out


def match_real(pool, real):
    """每条池条目 → 真机记录里同事件、关节角最近的那次交接 (距离 > 0.3 rad 视为对不上)。"""
    out = []
    for e in pool:
        best, bd = None, 1e9
        for r in real:
            if r["ev"] != e.get("ev"):
                continue
            d = float(np.abs(r["joints"] - np.array(e["joints"], dtype=float)).max())
            if d < bd:
                best, bd = r, d
        out.append(best if (best is not None and bd < 0.3) else None)
    return out


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", required=True)
    ap.add_argument("--onnx", default="")
    ap.add_argument("--n", type=int, default=128)
    ap.add_argument("--resets", type=int, default=24)
    ap.add_argument("--states", default=r"E:\duck_work\handover_states.json", help="交接状态池 (去噪对照用 handover_states_denoised.json)")
    args = ap.parse_args()
    os.environ["MICRODUCK_HANDOVER_STATES"] = args.states       # verify_handover_reset 导入时把它设成原池; 这里在 build 之前换掉
    t00 = time.time()
    dev = "cuda:0"
    torch.manual_seed(0)
    pool = json.loads(Path(os.environ["MICRODUCK_HANDOVER_STATES"]).read_text(encoding="utf-8"))
    npool = len(pool)
    fell_pool = np.array([bool(e.get("fell")) for e in pool])
    print("[per_state] tag=%s n=%d resets=%d 池 %d 条 (摔 %d) JV_NOISE=%r 池文件=%s" % (
        args.tag, args.n, args.resets, npool, int(fell_pool.sum()), vh.JV, Path(args.states).name), flush=True)
    env = vh.build(args.n, dev)
    robot = env.scene["robot"]
    servo_idx = [i for i, n in enumerate(robot.joint_names) if not n.startswith("passive_")]
    home = robot.data.default_joint_pos[0, servo_idx].detach().float()
    path = args.onnx or str(hg.STAND)
    net = hg.Net(dg.DualOnnxMLP(path, dev), home, home, dev)

    cap = []
    orig = torch.randint

    def rec_randint(high, *a, **k):
        out = orig(high, *a, **k)
        if high == npool:
            cap.append(out.detach().cpu().numpy().tolist())
        return out

    rows = []
    torch.randint = rec_randint
    try:
        for rnd in range(args.resets):
            cap.clear()
            env.reset()
            assert len(cap) == 1 and len(cap[0]) == args.n, "重置里 torch.randint(%d) 的调用数/长度不对: %s" % (
                npool, [len(c) for c in cap])
            idx = np.array(cap[0])
            obs = env.observation_manager.compute(update_history=True)
            v0 = robot.data.root_link_lin_vel_b[:, 0].clone()
            g0 = obs["actor"][:, 3:6]
            fwd0 = torch.rad2deg(torch.asin(g0[:, 0].clamp(-1, 1)))
            A, TH = [], []
            for t in range(75):
                a = net.act(obs["actor"])
                A.append(a.clone())
                obs, *_ = env.step(a)
                TH.append(vh.tilt_of(robot).clone())
            A, TH = torch.stack(A), torch.stack(TH)
            fell = dg.fell_metric(TH, env.step_dt).cpu().numpy()
            chat = torch.abs(torch.diff(A[::3][:9], dim=0))[:, :, vh.LEGT].mean(dim=(0, 2)).cpu().numpy()
            maxt = TH.max(0).values.cpu().numpy()
            vend = robot.data.root_link_lin_vel_b[:, 0].cpu().numpy()
            for k in range(args.n):
                rows.append(dict(reset=rnd, env=k, pool=int(idx[k]), is_fall=bool(fell_pool[idx[k]]), ev=pool[idx[k]].get("ev"),
                                 v0=float(v0[k]), fwd0=float(fwd0[k]), fell=bool(fell[k]), chat=float(chat[k]), maxt=float(maxt[k]), vend=float(vend[k])))
            sub = [r for r in rows if r["reset"] == rnd]
            print("  重置 %2d/%d: 摔 %d/%d  已用 %.0f s" % (rnd + 1, args.resets, sum(r["fell"] for r in sub), len(sub), time.time() - t00), flush=True)
    finally:
        torch.randint = orig

    real = real_chat_list()
    matched = match_real(pool, real)                       # matched[i] = 第 i 条池条目对应的那次真机交接 (或 None)
    real_of = lambda r: matched[r["pool"]]                 # noqa: E731
    uniq = {m["id"]: m for m in matched if m is not None}   # 真机记录按"次"去重 (摔的在池里重复 3 遍)
    res = dict(timestamp=time.strftime("%Y-%m-%d %H:%M:%S"), tag=args.tag, onnx=path, jv_noise=vh.JV, n=args.n, resets=args.resets,
               npool=npool, n_fall_entries=int(fell_pool.sum()), states_file=os.environ["MICRODUCK_HANDOVER_STATES"],
               n_matched_unique=len(uniq), groups={}, per_entry=[], rows=rows)
    print("\n[%s] 按真机状态分组 (%d 个样本; 仿真里从该状态出发跑 1.5 s); 池条目对上真机记录 %d 条 (去重后 %d 次交接)" % (
        args.tag, len(rows), sum(m is not None for m in matched), len(uniq)))
    print("  %-14s %6s %8s %10s %8s %12s | %s" % ("状态", "样本", "仿真摔%", "抖动中位", "翻转%", "最大倾角中位", "真机记录的抖动中位 (同一批状态)"))
    for name, flag in (("摔的 8 次", True), ("没摔的 96 次", False)):
        rs = [r for r in rows if r["is_fall"] == flag]
        ch = np.array([r["chat"] for r in rs])
        rc = [m["chat"] for m in uniq.values() if (m["cls"] == "减速摔") == flag]
        g = dict(n=len(rs), fell_pct=100.0 * np.mean([r["fell"] for r in rs]), chat_p50=float(np.median(ch)),
                 chat_p25=float(np.percentile(ch, 25)), chat_p75=float(np.percentile(ch, 75)), flip_pct=100.0 * np.mean(ch > 0.5),
                 maxt_p50=float(np.median([r["maxt"] for r in rs])), real_chat_p50=float(np.median(rc)), real_n=len(rc))
        res["groups"]["fall" if flag else "nofall"] = g
        print("  %-14s %6d %8.1f %10.3f %8.1f %12.1f | %.3f (n=%d)" % (
            name, g["n"], g["fell_pct"], g["chat_p50"], g["flip_pct"], g["maxt_p50"], g["real_chat_p50"], g["real_n"]))
    # 逐条: 同一条真机状态, 真机记录抖动 vs 仿真抖动 (中位)
    print("\n  逐条对照 (摔的 8 次; 仿真 = 该状态全部样本的中位 / 摔率):")
    print("    %-20s %8s %8s %8s %8s" % ("事件", "真机抖动", "仿真抖动", "仿真摔%", "最大倾角"))
    byid = {}
    for r in rows:
        m = real_of(r)
        if m is not None:
            byid.setdefault(m["id"], []).append(r)
    for mid, m in sorted(uniq.items(), key=lambda kv: (kv[1]["cls"] != "减速摔", kv[1]["chat"])):
        rs = byid[mid]
        ch = np.array([r["chat"] for r in rs])
        res["per_entry"].append(dict(ev=m["ev"], cls=m["cls"], real_chat=m["chat"], sim_chat_p50=float(np.median(ch)), n=len(rs),
                                     sim_fell_pct=100.0 * np.mean([r["fell"] for r in rs]), sim_maxt_p50=float(np.median([r["maxt"] for r in rs]))))
        if m["cls"] == "减速摔":
            print("    %-20s %8.2f %8.2f %8.1f %8.1f" % (m["ev"], m["chat"], np.median(ch), 100.0 * np.mean([r["fell"] for r in rs]),
                                                     np.median([r["maxt"] for r in rs])))
    nf = sorted((e["sim_chat_p50"] for e in res["per_entry"] if e["cls"] == "没摔"))
    if nf:
        print("    没摔的 %d 次: 仿真抖动 p25/50/75 = %.2f / %.2f / %.2f   (真机 0.17)" % (len(nf), np.percentile(nf, 25), np.median(nf), np.percentile(nf, 75)))
    # 秩相关 (全体): 仿真抖动能否排出真机"哪些抖"
    evs = res["per_entry"]
    if len(evs) > 5:
        from scipy.stats import spearmanr
        x = [e["real_chat"] for e in evs]
        y = [e["sim_chat_p50"] for e in evs]
        rho, pval = spearmanr(x, y)
        res["spearman"] = dict(rho=float(rho), p=float(pval), n=len(evs))
        print("  秩相关 (%d 次交接的 真机抖动 vs 仿真抖动中位): ρ = %.3f (p = %.3g)" % (len(evs), rho, pval))
    fname = DF / ("handover_per_state_%s_%s.json" % (args.tag, vh.JVTAG))
    fname.write_text(json.dumps(res, ensure_ascii=False), encoding="utf-8")
    print("写出 %s" % fname.name)


if __name__ == "__main__":
    main()
