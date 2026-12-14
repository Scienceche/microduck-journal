#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""只读仿真 (2026-12-15 01:15, GPU 约 3–5 GB, 一个进程 1–3 分钟): 摇杆回中之后 walk 复合体带零指令**再控 k 拍**才切 stand 槽 —— 结局怎么随 k 变。

为什么要测: 同一天的两份仿真结果互相矛盾, 而它们决定上机第 0 步 (回中后让 walk 控满 5 s) 安不安全:
  A  release_probe.py (12-14 记录 §8.16 (1)): 在役复合体按指令 vx 走 4 s → 指令归零 5 s, **不切** —— 摔 5.5% (vx=0.4) / 1.6% (vx=0.2)。
  B  decel_capture_gate.py 的 BOOST 组 (§8.20 (5)): 按指令 0.3 走 2.5 s, 松杆那一瞬给前向速度再加 +0.1 / +0.2 m/s, 不切 —— 摔 60.4% / 56.2%。
两处的做法差在三处: 行驶时长 (4 s 对 2.5 s)、松杆瞬间有没有加一截速度、松杆后有没有 refresh_obs。真机松杆没有"加一截速度"这回事,
所以 A 更像真机 —— 但这是推测, 这里把三处差别逐个拆开量。同时补一份一直没量过的: **切得早好还是切得晚好**
(k = 0 / 3 / 6 / 10 / 25 / 50 / 100 拍 / 一直不切; 真机旧规则回中到交接 80–460 ms = 4–23 拍)。

做法 (环境 / 网络包装与 loop_probe.gate 同一套: 导入 loop_probe 即装好带覆盖的 build_env; 标称舵机; 无观测噪声; last-action 按真机口径 carry):
  每组 n 个 env, 从静止起步按指令 vc 走 drive 秒 → 松杆 (指令归零; kick > 0 时给根速度前向加 kick) → 之后 watch 秒里前 k 拍用 walk 复合体,
  第 k 拍起切 stand 槽 (切入那一拍 fresh=True; k = -1 = 一直不切)。逐拍记倾角 / 前速。每组输出:
  摔 (倾角 >45° 持续 ≥0.5 s, decel_capture_gate 同口径) / 栽一下 (松杆后全程最大倾角 >30°; 另给"切换后 1.5 s 内"一列) /
  切换之前 (walk 还在控) 就越过 30° 的比例 / 最大倾角 p50·p90 / 停稳时间 (|v| < 0.05 连续 10 拍) / 松杆实速。
口径提醒 (§8.16 (1) 同): 仿真走线比真机慢、姿态不同, 数字是"逻辑在仿真里的表现", 不是真机预测。
用法: python dwell_probe.py --vc 0.3 [--kick 0] [--drive 4.0] [--ks 0,3,6,10,25,50,100,-1] [--n 48] [--seed 1]
                           [--stand deployed|<候选 onnx>] [--watch 5] [--refresh 0|1]
输出: dwell_probe_<stand>_vc<vc>_kick<kick>_d<drive>_r<refresh>_seed<seed>.json (不改任何已有文件)。汇总: dwell_probe_table.py。
"""
import argparse
import gc
import json
import sys
import time
from pathlib import Path

import torch

DF = Path(r"E:\duck_work\decel_fall")
for _p in (str(DF), r"E:\duck_work\bam", r"E:\duck_work\microduck_rl\src", r"E:\duck_work\microduck_rl\scripts"):
    if _p not in sys.path:
        sys.path.insert(0, _p)
WALK_SHA = "f8015443d9b8bec36f9073f4ea46631d69d77405a1c98f88a473fff160c6459b"
NEVER = 10 ** 6
V_STOP, H_STOP = 0.05, 10


def pct(x, q):
    x = x[~torch.isnan(x)]
    return round(float(torch.quantile(x, q).item()), 2) if x.numel() else None


def run(a, stem):
    import loop_probe as lp
    import decel_capture_gate as cg
    import decel_gate as dg
    import decel_handover_gate as hg
    vb = cg.vb
    lp.ONNX[0] = None if a.stand == "deployed" else str(Path(a.stand).resolve())
    lp.CUR.update(jv_lag=None, act_lag=None, kp=None, q_lag=None, kd=None, fric=None)
    lp.VSCALE[0] = 1.0
    lp.JV[0] = 0.0
    lp.OUTAU[0] = 0.0
    lp.GV[0] = 0.0
    lp.AV[0] = 0.0
    cg.OPT.update(jv=0.0, av=0.0, gv=0.0, alpha=None, carry=True, ou_tau=0.0, prop=0.0)

    ks = [int(x) for x in a.ks.split(",")]
    assert len(set(ks)) == len(ks), "ks 里有重复"
    dev = "cuda:0"
    torch.manual_seed(a.seed)
    _, _home_walk, _ = hg.contract_home(WALK_SHA)
    _, home_stand, _ = hg.contract_home(hg.STAND_SHA)
    stand_path = lp.ONNX[0] or str(hg.STAND)
    n = a.n
    N = len(ks) * n
    env, eff = lp.build_env_over(N, dev, a.seed)
    bench = vb.Bench(env)
    servo_idx = [i for i, nm in enumerate(bench.robot.joint_names) if not nm.startswith("passive_")]
    home_env = bench.robot.data.default_joint_pos[0, servo_idx].detach().float().cpu()
    assert torch.allclose(home_env, home_stand, atol=1e-5), "环境默认姿态与在役 stand 契约不一致"
    nets = {"walk": cg.WrappedNet(hg.Net(dg.DualOnnxMLP(str(hg.COMP), dev), home_env, home_env, dev), N),
            "stand": cg.WrappedNet(hg.Net(dg.DualOnnxMLP(stand_path, dev), home_stand, home_env, dev), N)}
    gid = torch.arange(N, device=dev) // n
    k_env = torch.tensor([NEVER if k < 0 else k for k in ks], device=dev)[gid]
    ids = torch.arange(N, device=dev)
    body = torch.zeros(N, 6, device=dev)
    twist = torch.zeros(N, 3, device=dev)
    twist[:, 0] = a.vc
    env.reset()
    bench.set_commands(twist, body)
    obs = bench.refresh_obs()
    T_drive, T_watch = int(round(a.drive / bench.dt)), int(round(a.watch / bench.dt))
    for _ in range(T_drive):
        obs, *_ = env.step(nets["walk"].act(obs["actor"], ids))
        bench.set_commands(twist, body)
    # ---- 松杆 ----
    s = bench.state()
    v_pre, tilt_pre = s["vx"].clone(), s["tilt"].clone()
    if a.kick > 0:
        cg.add_forward_vel(bench, env, torch.ones(N, dtype=torch.bool, device=dev), a.kick)
    twist[:, 0] = 0.0
    bench.set_commands(twist, body)
    if a.refresh:
        obs = bench.refresh_obs()
    v_rel = bench.state()["vx"].clone()
    switched = torch.zeros(N, dtype=torch.bool, device=dev)
    tilts, vxs = torch.zeros(T_watch, N, device=dev), torch.zeros(T_watch, N, device=dev)
    for step in range(T_watch):
        new = (~switched) & (step >= k_env)
        out = torch.empty(N, 14, device=dev)
        for mask, net, fresh in ((new, "stand", True), (switched, "stand", False), (~switched & ~new, "walk", False)):
            sel = mask.nonzero().flatten()
            if sel.numel():
                out[sel] = nets[net].act(obs["actor"][sel], sel, fresh=fresh)
        switched |= new
        obs, *_ = env.step(out)
        bench.set_commands(twist, body)
        s = bench.state()
        tilts[step], vxs[step] = s["tilt"].clone(), s["vx"].clone()
    assert bool((switched == (k_env <= T_watch - 1)).all()), "切换标记与 k 不一致"

    dt = bench.dt
    w15 = int(round(1.5 / dt))
    rows = []
    for gi, k in enumerate(ks):
        m = gid == gi
        th, vh = tilts[:, m], vxs[:, m]
        fell = dg.fell_metric(th, dt)
        mx = th.max(0).values
        k0 = 0 if k < 0 else k
        slow = vh.abs() < V_STOP
        stop_t = torch.full((int(m.sum()),), float("nan"), device=dev)
        for t in range(H_STOP - 1, th.shape[0]):
            first = slow[t - H_STOP + 1:t + 1].all(0) & torch.isnan(stop_t)
            stop_t[first] = (t + 1) * dt
        ever45 = (th > 45).any(0)
        t45 = (th > 45).float().argmax(0).float() * dt
        nf = max(1, int(ever45.sum()))
        rows.append(dict(
            k=k, n=int(m.sum()),
            fell_pct=round(100 * fell.float().mean().item(), 1),
            lurch_any_pct=round(100 * (mx > 30).float().mean().item(), 1),
            lurch_after_switch_pct=round(100 * (th[k0:k0 + w15].max(0).values > 30).float().mean().item(), 1),
            lurch_before_switch_pct=(round(100 * (th[:k0].max(0).values > 30).float().mean().item(), 1) if k > 0 else None),
            over45_within_0p5s_pct_of_fell=round(100 * (t45[ever45] < 0.5).float().sum().item() / nf, 1),
            over45_within_1s_pct_of_fell=round(100 * (t45[ever45] < 1.0).float().sum().item() / nf, 1),
            max_tilt_p50=pct(mx, 0.5), max_tilt_p90=pct(mx, 0.9),
            stop_s_p50=pct(stop_t, 0.5), never_stopped_pct=round(100 * torch.isnan(stop_t).float().mean().item(), 1),
            v_release_p50=pct(v_rel[m], 0.5), v_before_kick_p50=pct(v_pre[m], 0.5), tilt_release_p50=pct(tilt_pre[m], 0.5)))
    res = dict(timestamp=time.strftime("%Y-%m-%d %H:%M:%S"), walk_sha=WALK_SHA, stand=a.stand, stand_path=stand_path,
               vc=a.vc, kick=a.kick, drive_s=a.drive, watch_s=a.watch, refresh=a.refresh, seed=a.seed, n_per_group=n,
               dt=float(dt), eff=eff, rows=rows)
    fn = DF / ("dwell_probe_%s_vc%s_kick%s_d%s_r%d_seed%d.json" % (stem, a.vc, a.kick, a.drive, a.refresh, a.seed))
    fn.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print("  [env] 生效参数: %s   walk %s…   stand %s   dt %.3f s   每组 %d env" % (
        eff, WALK_SHA[:12], Path(stand_path).name, dt, n), flush=True)
    print("  %-9s %6s %6s %6s %10s %8s %9s %9s %9s %8s %8s" % (
        "k(拍)", "摔%", "栽30°%", "切后栽%", "切前栽30°%", "倾角p50", "倾角p90", "0.5s内倒%", "1s内倒%", "停稳s", "松杆速"), flush=True)
    for r in rows:
        print("  %-9s %6.1f %6.1f %6.1f %10s %8s %9s %9s %8s %8s %8.2f" % (
            ("不切" if r["k"] < 0 else str(r["k"])), r["fell_pct"], r["lurch_any_pct"], r["lurch_after_switch_pct"],
            ("%.1f" % r["lurch_before_switch_pct"]) if r["lurch_before_switch_pct"] is not None else "—",
            r["max_tilt_p50"], r["max_tilt_p90"], r["over45_within_0p5s_pct_of_fell"], r["over45_within_1s_pct_of_fell"],
            ("%.2f" % r["stop_s_p50"]) if r["stop_s_p50"] is not None else "未停", r["v_release_p50"]), flush=True)
    del env, bench, nets
    gc.collect()
    torch.cuda.empty_cache()
    return fn


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--vc", type=float, default=0.3, help="行驶段指令速度 m/s")
    ap.add_argument("--kick", type=float, default=0.0, help="松杆瞬间给根速度前向再加多少 m/s (0 = 不加, 像真机)")
    ap.add_argument("--drive", type=float, default=4.0, help="行驶时长 s")
    ap.add_argument("--ks", default="0,3,6,10,25,50,100,-1", help="各组 walk 再控多少拍才切 (-1 = 不切)")
    ap.add_argument("--n", type=int, default=48, help="每组 env 数")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--stand", default="deployed", help="deployed = 在役部署包; 否则是候选 stand 的 onnx 路径")
    ap.add_argument("--watch", type=float, default=5.0, help="松杆后看多少秒")
    ap.add_argument("--refresh", type=int, default=0, help="松杆后要不要像 decel_capture_gate 那样 refresh_obs")
    a = ap.parse_args()
    stem = "deployed" if a.stand == "deployed" else Path(a.stand).stem[:40]
    t0 = time.time()
    fn = run(a, stem)
    print("[dwell_probe] vc=%.2f kick=%.2f drive=%.1fs refresh=%d seed=%d  %.0fs  写出 %s" % (
        a.vc, a.kick, a.drive, a.refresh, a.seed, time.time() - t0, fn.name), flush=True)


if __name__ == "__main__":
    main()
