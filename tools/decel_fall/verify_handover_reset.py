#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""run17s 环境自检 (2026-12-14): set_handover_state 真的把 env 放进了"松杆交接态"吗? 观测拿得到吗? 在役策略从这些状态出发什么样?

背景 (调试记录 2026-12-14 §8.13): 真机摔的松杆都是"躯干前倾 + 迈步中"时交给 stand 槽, 站立网络对这种输入逐帧翻转;
  训练里从没给过它这种起点。patch_run17s_env.py 给 StandUp 环境加了 reset 事件 set_handover_state (MICRODUCK_HANDOVER_PROB>0 才启用)。
检查 (每个概率档重置 3 次):
  ① 根的前向速度是否落在设定区间 (交接态的 env 数量对不对)
  ② 观测里的重力 → 前倾 / 侧倾分布; 关节角是否贴着真机池 (最近邻距离); 上一拍动作是否非零
  ③ 观测 last_action 是否等于动作缓冲区 (重置时写进去的 walk 上一拍动作, 观测拿得到 —— 否则这个池白给)
  ④ 交接电池 (基线): 在役 stand 策略从这些状态出发跑 1.5 s: 摔率 (倾角>45° 持续 0.5 s)、交接后 0.5 s 目标抖动、最大倾角中位
     —— run17s 训练要打败的就是这一行。
用法: python verify_handover_reset.py            (VERIFY_HO_PROB=1.0 / 0.25, VERIFY_HO_N=256)
输出 verify_handover_reset.txt / .json。占 GPU (约 2-3 GB)。
"""
import json
import os
import sys
from pathlib import Path

PROB = float(os.environ.get("VERIFY_HO_PROB", "1.0"))
N = int(os.environ.get("VERIFY_HO_N", "256"))
os.environ["MICRODUCK_HANDOVER_PROB"] = str(PROB)
os.environ["MICRODUCK_HANDOVER_STATES"] = r"E:\duck_work\handover_states.json"
os.environ.setdefault("MICRODUCK_STUCK_STATES", r"E:\duck_work\stuck_states_run16.json")
os.environ.setdefault("MICRODUCK_STUCK_PROB", "0.30")
os.environ.setdefault("MICRODUCK_ACTION_RATE_FIXED", "-0.6")
# 关节速度观测噪声: 默认 = run17s 训练用的有色噪声; VERIFY_HO_JV="4.0,4.0,0.15,0.15" 换成"最能复现真机前栽"的那档,
# VERIFY_HO_JV="" (空) = 不加额外噪声 (环境自带的 ±0.25)。电池要在三种噪声下各跑一遍 (2026-12-14 09:40)。
if "VERIFY_HO_JV" in os.environ:
    if os.environ["VERIFY_HO_JV"]:
        os.environ["MICRODUCK_JV_NOISE"] = os.environ["VERIFY_HO_JV"]
    else:
        os.environ.pop("MICRODUCK_JV_NOISE", None)
else:
    os.environ.setdefault("MICRODUCK_JV_NOISE", "1.0,8.0,0.005,0.25")
JV = os.environ.get("MICRODUCK_JV_NOISE", "")
JVTAG = ("base" if not JV else "-".join(JV.split(",")[:2]))
VMIN, VMAX = 0.05, 0.60      # set_handover_state 的根线速度区间 (走线指令上限 0.4 m/s)
# VERIFY_HO_ONNX=<候选 onnx>: 同一套电池换候选跑 (队列4 给每个 run17s 存点跑), 输出 handover_battery_<存点>_<噪声>.json
ONNX = os.environ.get("VERIFY_HO_ONNX", "")
STEM = Path(ONNX).stem if ONNX else "deployed"
import hashlib  # noqa: E402
RL = Path(r"E:\duck_work\microduck_rl")
for p in (r"E:\duck_work\bam", str(RL / "src"), str(RL / "scripts"), str(Path(__file__).parent)):
    if p not in sys.path:
        sys.path.insert(0, p)
import numpy as np  # noqa: E402
import torch  # noqa: E402
import mjlab_microduck.tasks  # noqa: F401,E402  (registers tasks)
from mjlab.envs.manager_based_rl_env import ManagerBasedRlEnv  # noqa: E402
from mjlab_microduck.tasks import make_microduck_standup_env_cfg  # noqa: E402
from mjlab_microduck.tasks.backlash import make_backlash_variant  # noqa: E402
from mjlab_microduck.robot.microduck_constants import MICRODUCK_BACKLASH_ROBOT_CFG  # noqa: E402
import decel_gate as dg  # noqa: E402
import decel_handover_gate as hg  # noqa: E402

OUT = Path(r"E:\duck_work\decel_fall")
LEGT = [2, 3, 4, 11, 12]


def build(n, dev, seed=0):
    cfg = make_backlash_variant(make_microduck_standup_env_cfg(), MICRODUCK_BACKLASH_ROBOT_CFG)
    cfg.scene.num_envs = n
    cfg.seed = seed
    cfg.episode_length_s = 1e5
    for k in ("fallen_too_long", "time_out", "fell_over"):
        cfg.terminations.pop(k, None)
    env = ManagerBasedRlEnv(cfg=cfg, device=dev)
    env.common_step_counter = 10 ** 9
    return env


def tilt_of(robot):
    g = robot.data.projected_gravity_b
    return torch.rad2deg(torch.acos((-g[:, 2]).clamp(-1, 1)))


def pct(x):
    return "p5 %6.2f  p50 %6.2f  p95 %6.2f" % tuple(torch.quantile(x.float(), torch.tensor([0.05, 0.5, 0.95], device=x.device)).tolist())


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    dev = "cuda:0"
    torch.manual_seed(0)
    print("[verify] HANDOVER_PROB=%g  N=%d  ACTION_RATE_FIXED=%s  JV_NOISE=%r" % (
        PROB, N, os.environ["MICRODUCK_ACTION_RATE_FIXED"], JV), flush=True)
    env = build(N, dev)
    robot = env.scene["robot"]
    servo_idx = [i for i, n in enumerate(robot.joint_names) if not n.startswith("passive_")]
    home = robot.data.default_joint_pos[0, servo_idx].detach().float()
    pool = json.loads(Path(os.environ["MICRODUCK_HANDOVER_STATES"]).read_text(encoding="utf-8"))
    pj = torch.tensor([e["joints"] for e in pool], device=dev)
    pl = torch.tensor([e["last"] for e in pool], device=dev)
    res = dict(prob=PROB, n=N, resets=[])
    at = getattr(env.event_manager, "active_terms", None)
    if isinstance(at, dict):
        names = list(at.get("reset", []))
    elif isinstance(at, list) and at:
        names = list(at[0])
    else:
        names = "?"
    print("  env: %d 个, 步长 %.3f s, reset 事件: %s" % (env.num_envs, env.step_dt, names), flush=True)
    for rnd in range(3):
        env.reset()
        obs = env.observation_manager.compute(update_history=True)
        o = obs["actor"]
        v = robot.data.root_link_lin_vel_b[:, 0]
        is_ho = v > 0.05
        g = o[:, 3:6]
        fwd = torch.rad2deg(torch.asin(g[:, 0].clamp(-1, 1)))[is_ho]
        lat = torch.rad2deg(torch.asin(g[:, 1].clamp(-1, 1)))[is_ho]
        qabs = o[is_ho][:, 6:20].to(torch.float32) + home.unsqueeze(0)
        dmin = torch.cdist(qabs, pj.to(torch.float32)).min(1).values
        last = o[:, 34:48]
        buf = env.action_manager._action
        same = torch.allclose(last, buf.to(last.dtype), atol=1e-6)
        nz = (last[is_ho][:, LEGT].abs().amax(1) > 1e-3).float().mean().item()
        qd = o[is_ho][:, 20:34]
        r = dict(reset=rnd, ho_frac=float(is_ho.float().mean()), v_fwd=pct(v[is_ho]), lean_fwd=pct(fwd), lean_lat=pct(lat),
                 pool_dist=pct(dmin), near_pool_frac=float((dmin < 0.25).float().mean()), last_nonzero_frac=nz,
                 last_equals_action_buffer=bool(same), last_leg_max=pct(last[is_ho][:, LEGT].abs().amax(1)), qd_std=float(qd.std()),
                 z=pct(robot.data.root_link_pos_w[is_ho][:, 2] - env.scene.env_origins[is_ho][:, 2]),
                 v_in_range_frac=float(((v >= VMIN) & (v <= VMAX + 1e-4)).float().mean()),
                 pitch_rate_deg=pct(torch.rad2deg(robot.data.root_link_ang_vel_b[is_ho][:, 1])))
        res["resets"].append(r)
        print("  重置 %d: 交接态占比 %.0f%% (%d 个); 全部 env 里前向速度落在 [%.2f, %.2f] 的占 %.0f%%" % (
            rnd, 100 * r["ho_frac"], int(is_ho.sum()), VMIN, VMAX, 100 * r["v_in_range_frac"]), flush=True)
        for k in ("v_fwd", "lean_fwd", "lean_lat", "pool_dist", "last_leg_max", "z", "pitch_rate_deg"):
            print("     %-13s %s" % (k, r[k]), flush=True)
        print("     关节角贴着真机池 (最近邻 <0.25 rad) 的占比 %.0f%%; 上一拍动作非零 %.0f%%; 关节速度观测 std %.2f rad/s; 观测 last_action == 动作缓冲区: %s" % (
            100 * r["near_pool_frac"], 100 * nz, r["qd_std"], r["last_equals_action_buffer"]), flush=True)

    # ---- 交接电池 (基线 / 候选): 在役 stand 策略 或 VERIFY_HO_ONNX 指定的候选 ----
    path = ONNX or str(hg.STAND)
    net = hg.Net(dg.DualOnnxMLP(path, dev), home, home, dev)
    print("  策略: %s" % path, flush=True)
    env.reset()
    obs = env.observation_manager.compute(update_history=True)
    v0 = robot.data.root_link_lin_vel_b[:, 0].clone()
    is_ho = v0 > 0.05
    t0 = tilt_of(robot).clone()
    T = 75
    A, TH = [], []
    for t in range(T):
        a = net.act(obs["actor"])
        A.append(a.clone())
        obs, *_ = env.step(a)
        TH.append(tilt_of(robot).clone())
    A, TH = torch.stack(A), torch.stack(TH)
    fell = dg.fell_metric(TH, env.step_dt)
    A60 = A[::3]
    chat = torch.abs(torch.diff(A60[:9], dim=0))[:, :, LEGT].mean(dim=(0, 2))
    maxt = TH.max(0).values
    vend = robot.data.root_link_lin_vel_b[:, 0].clone()
    for name, m in (("交接态", is_ho), ("其它桶", ~is_ho)):
        if not bool(m.any()):
            continue
        rec = dict(n=int(m.sum()), fell_pct=round(100 * fell[m].float().mean().item(), 1),
                   chat_p50=round(chat[m].median().item(), 3), chat_flip_pct=round(100 * (chat[m] > 0.5).float().mean().item(), 1),
                   max_tilt_p50=round(maxt[m].median().item(), 1), init_tilt_p50=round(t0[m].median().item(), 1),
                   final_tilt_p50=round(TH[-1][m].median().item(), 1), final_speed_p50=round(vend[m].median().item(), 3),
                   max_abs_a=round(A[:, m][:, :, LEGT].abs().max().item(), 2))
        res["battery_" + name] = rec
        print("  [%s, %s n=%d] 摔 %.1f%%  抖动中位 %.3f  翻转(>0.5) %.1f%%  最大倾角中位 %.1f°  起始倾角中位 %.1f°  末尾倾角中位 %.1f°  末尾前速中位 %.2f m/s  1.5 s 内腿动作最大 %.2f rad" % (
            "在役 stand 策略" if not ONNX else "候选 " + STEM, name, rec["n"], rec["fell_pct"], rec["chat_p50"], rec["chat_flip_pct"], rec["max_tilt_p50"], rec["init_tilt_p50"],
            rec["final_tilt_p50"], rec["final_speed_p50"], rec["max_abs_a"]), flush=True)
    res["jv_noise"] = JV
    res["onnx"] = path
    res["onnx_sha256"] = hashlib.sha256(Path(path).read_bytes()).hexdigest()
    res["policy"] = STEM
    res["timestamp"] = __import__("time").strftime("%Y-%m-%d %H:%M:%S")
    txt = json.dumps(res, ensure_ascii=False, indent=1)
    # 文件名: 候选 → handover_battery_<存点>_<噪声>_<prob>_<n>.json (队列4 按这个名字读); 在役件基线 → verify_handover_reset_<噪声>_<prob>_<n>.json
    # (2026-12-14 09:25 更正: 第一次改候选输出时只改了打印用的 tag, 文件名前缀没改, 写成了 verify_handover_reset_handover_battery_*.json)
    fname = ("handover_battery_%s_%s_%g_%d.json" % (STEM, JVTAG, PROB, N)) if ONNX else ("verify_handover_reset_%s_%g_%d.json" % (JVTAG, PROB, N))
    (OUT / fname).write_text(txt, encoding="utf-8")
    print("[verify] 写出 %s" % fname, flush=True)


if __name__ == "__main__":
    main()
