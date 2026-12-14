#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""松杆探针 (2026-12-14, 只读仿真, GPU 约 2-3 GB): 在役走线复合体在仿真里"摇杆回中"之后多快停稳?

用途: 给固件 v3 的"停稳再交"做上机前的预判 (12-14 记录 §8.14 的两个风险): ① 回中后 walk 网络带着零指令会不会原地踏步、站不直
  (若 250 拍都等不到"站直", 闸门就形同虚设, 总是兜底交接); ② 闸门期间前倾会不会继续变大。
做法: walk 环境 (与 walk_probe.py 同一套: loop_probe.build_env_over, 在役复合体 comp0, 标称舵机), N=128 env;
  先以指令 vx 行驶 4 s (200 拍), 然后指令归零 5 s (250 拍), 每拍记 躯干前倾 asin(gx) / 侧倾 asin(gy) / walk 原始动作的腿部最大 |a|
  (固件 LEG_ACTION_SLOTS = 10 个腿关节) / 前向速度。统计:
  - 松杆后第 1 / 25 / 50 / 100 拍时"站直 (两面 ≤3°)"和"腿动作 ≤0.45"的占比 (对应 dwell = 0.5 s / 1 s / 2 s 各档会交出什么样的鸭子);
  - 首次站直 / 首次腿动作降下来 / 两者都满足 的拍数分布, 以及 250 拍内一直没满足的占比;
  - 满足之后 1 s 内保持的占比 (会不会又乱);
  - 松杆后 1 s 内的最大前倾 (风险 ②)、松杆期间的摔率、速度衰减。
口径提醒: 仿真走线比真机慢、姿态不同 (12-14 记录 §8.9), 这里的数字是"闸门逻辑在仿真里的表现", 不是真机预测。
输出 release_probe.json。用法: python release_probe.py
"""
import json
import sys
import time
from pathlib import Path

import torch

DF = Path(r"E:\duck_work\decel_fall")
sys.path.insert(0, str(DF))
import loop_probe as lp  # noqa: E402,F401  (导入即把 vb.build_env 换成带覆盖的版本)
import decel_capture_gate as cg  # noqa: E402
import decel_gate as dg  # noqa: E402
import decel_handover_gate as hg  # noqa: E402

vb = cg.vb
DEV = "cuda:0"
LEGS = [0, 1, 2, 3, 4, 9, 10, 11, 12, 13]      # 固件 control.rs LEG_ACTION_SLOTS
T_WALK, T_REL = 200, 250                        # 4 s 行驶, 5 s 松杆 (步长 0.02 s)
TILT_DEG, ACT_MAX = 3.0, 0.45                   # 固件 v3 上机草案的闸门值
N = 128


def pct(x, ps=(0.05, 0.25, 0.5, 0.75, 0.95)):
    x = torch.as_tensor(x, dtype=torch.float32)
    if x.numel() == 0:
        return "—"
    q = torch.quantile(x, torch.tensor(ps, device=x.device)).tolist()
    return "/".join("%.3g" % v for v in q)


def run(vx0, seed=3):
    torch.manual_seed(seed)
    env, eff = lp.build_env_over(N, DEV, seed)
    bench = vb.Bench(env)
    robot = bench.robot
    servo_idx = [i for i, nm in enumerate(robot.joint_names) if not nm.startswith("passive_")]
    home_env = robot.data.default_joint_pos[0, servo_idx].detach().float()
    net = cg.WrappedNet(hg.Net(dg.DualOnnxMLP(str(hg.COMP), DEV), home_env, home_env, DEV), N)
    cg.OPT.update(jv=0.0, av=0.0, alpha=None, carry=True, ou_tau=0.0, prop=0.0)
    env.reset()
    ids = torch.arange(N, device=DEV)
    body = torch.zeros(N, 6, device=DEV)
    twist = torch.zeros(N, 3, device=DEV)
    twist[:, 0] = vx0
    bench.set_commands(twist, body)
    obs = bench.refresh_obs()

    def fwd_lat():
        g = robot.data.projected_gravity_b
        return torch.rad2deg(torch.asin(g[:, 0].clamp(-1, 1))), torch.rad2deg(torch.asin(g[:, 1].clamp(-1, 1)))

    for _ in range(T_WALK):
        a = net.act(obs["actor"], ids)
        obs, *_ = env.step(a)
        bench.set_commands(twist, body)
    f0, l0 = fwd_lat()
    pre = dict(fwd=f0.clone(), lat=l0.clone(), leg=net.last_raw.abs()[:, LEGS].amax(1).clone(),
               vx=robot.data.root_link_lin_vel_b[:, 0].clone())
    twist[:, 0] = 0.0
    bench.set_commands(twist, body)
    F, L, A, V, T = [], [], [], [], []
    for _ in range(T_REL):
        a = net.act(obs["actor"], ids)
        obs, *_ = env.step(a)
        bench.set_commands(twist, body)
        f, l = fwd_lat()
        F.append(f.clone())
        L.append(l.clone())
        A.append(a[:, LEGS].abs().amax(1).clone())
        V.append(robot.data.root_link_lin_vel_b[:, 0].clone())
        T.append(bench.state()["tilt"].clone())
    F, L, A, V, T = torch.stack(F), torch.stack(L), torch.stack(A), torch.stack(V), torch.stack(T)   # [T_REL, N]
    fell = dg.fell_metric(T, bench.dt)
    upright = (F.abs() <= TILT_DEG) & (L.abs() <= TILT_DEG)
    calm_leg = A <= ACT_MAX
    both = upright & calm_leg

    def first(mask):
        """首次满足的拍号 (1 起); 一直没有 → T_REL+1。"""
        t = torch.argmax(torch.cat([mask, torch.ones(1, N, dtype=torch.bool, device=DEV)], 0).to(torch.uint8), 0) + 1
        return t

    t_up, t_leg, t_both = first(upright), first(calm_leg), first(both)

    def keep(t_first, mask):
        """首次满足之后 50 拍 (1 s) 内满足的占比 (每个 env), 取中位 / p10。"""
        k = []
        for e in range(N):
            s = int(t_first[e].item())
            k.append(mask[s:s + 50, e].float().mean().item() if s - 1 < T_REL else float("nan"))
        k = torch.tensor(k)
        return float(torch.nanmedian(k)), float(torch.nanquantile(k, 0.1))

    res = dict(vx_cmd=vx0, n=N, eff=eff,
               pre=dict(fwd=pct(pre["fwd"]), lat=pct(pre["lat"]), vx=pct(pre["vx"]), leg=pct(pre["leg"])),
               at={})
    for t in (1, 5, 25, 50, 100, 250):
        i = t - 1
        res["at"][t] = dict(upright_pct=round(100 * upright[i].float().mean().item(), 1),
                            leg_ok_pct=round(100 * calm_leg[i].float().mean().item(), 1),
                            both_pct=round(100 * both[i].float().mean().item(), 1),
                            fwd_deg=pct(F[i]), lat_deg=pct(L[i]), leg=pct(A[i]), vx=pct(V[i]))
    res.update(
        fell_pct=round(100 * fell.float().mean().item(), 1),
        first_upright=pct(t_up.float()), never_upright_pct=round(100 * (t_up > T_REL).float().mean().item(), 1),
        first_leg=pct(t_leg.float()), never_leg_pct=round(100 * (t_leg > T_REL).float().mean().item(), 1),
        first_both=pct(t_both.float()), never_both_pct=round(100 * (t_both > T_REL).float().mean().item(), 1),
        keep_upright_1s=keep(t_up, upright), keep_both_1s=keep(t_both, both),
        max_fwd_1s=pct(F[:50].max(0).values), min_fwd_1s=pct(F[:50].min(0).values),
        max_fwd_5s=pct(F.max(0).values), leg_end=pct(A[-50:].mean(0)),
    )
    del env, bench, net
    torch.cuda.empty_cache()
    return res


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    out = {}
    for vx0 in (0.4, 0.2):
        t0 = time.time()
        r = run(vx0)
        out["vx%.2f" % vx0] = r
        print("\n===== 指令 vx=%.1f m/s 行驶 4 s 后松杆 (N=%d; %.0fs; 生效参数 %s)" % (vx0, r["n"], time.time() - t0, r["eff"]), flush=True)
        print("  松杆那一拍: 前倾° p5/25/50/75/95 = %s | 侧倾° = %s | 前速 m/s = %s | walk 腿动作 = %s" % (
            r["pre"]["fwd"], r["pre"]["lat"], r["pre"]["vx"], r["pre"]["leg"]), flush=True)
        print("  %-6s %-22s %-22s %-22s %-22s %-22s %s" % ("拍", "站直(≤3°) %", "腿动作≤0.45 %", "两者 %", "前倾° p5/50/95", "腿动作 p5/50/95", "前速 p50"))
        for t, a in r["at"].items():
            q = lambda s: "/".join(s.split("/")[i] for i in (0, 2, 4))
            print("  %-6d %-22s %-22s %-22s %-22s %-22s %s" % (t, a["upright_pct"], a["leg_ok_pct"], a["both_pct"], q(a["fwd_deg"]), q(a["leg"]), a["vx"].split("/")[2]), flush=True)
        print("  首次站直 的拍数 p5/25/50/75/95 = %s (250 拍内没有: %.1f%%); 首次腿动作降下来 = %s (没有: %.1f%%); 两者都满足 = %s (没有: %.1f%%)" % (
            r["first_upright"], r["never_upright_pct"], r["first_leg"], r["never_leg_pct"], r["first_both"], r["never_both_pct"]), flush=True)
        print("  满足之后 1 s 内保持的占比: 站直 中位 %.0f%% / p10 %.0f%%; 两者 中位 %.0f%% / p10 %.0f%%" % (
            100 * r["keep_upright_1s"][0], 100 * r["keep_upright_1s"][1], 100 * r["keep_both_1s"][0], 100 * r["keep_both_1s"][1]), flush=True)
        print("  松杆后 1 s 内最大前倾° %s, 最小前倾° %s; 5 s 内最大前倾° %s; 最后 1 s 腿动作 %s; 松杆期间摔 %.1f%%" % (
            r["max_fwd_1s"], r["min_fwd_1s"], r["max_fwd_5s"], r["leg_end"], r["fell_pct"]), flush=True)
    (DF / "release_probe.json").write_text(json.dumps(dict(timestamp=time.strftime("%Y-%m-%d %H:%M:%S"), tilt_deg=TILT_DEG, act_max=ACT_MAX, **out),
                                                  ensure_ascii=False, indent=1), encoding="utf-8")
    print("\n已写 release_probe.json", flush=True)


if __name__ == "__main__":
    main()
