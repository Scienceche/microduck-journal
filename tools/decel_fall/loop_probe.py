#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""环路增益探针 (2026-12-14): 为什么同一个 stand 策略, 仿真里闭环稳定、真机上自激振荡?

真机事实 (黑匣子, 采样间隔实测 60ms):
  - 静站: 目标抖动 std(Δa)=0.15-0.21, 自相关 ρ1 为负 (-0.12~-0.25) → 弱的交替振荡;
  - 高速行走中松杆: stand 槽第一帧起目标正负交替翻转, 0.4s 内涨到 ±1rad, 之后才摔 → 自激振荡被激发到饱和;
  - 电压不区分摔/不摔 (7.20 vs 7.25V); 外源噪声要对上静站幅度只需 σ≈2, 那个量级仿真里摔不出来。
假说: "策略 × 舵机 × 速度观测延迟" 这个闭环在真机上稳定裕度不够。仿真与真机可能不同的环节:
  jv_lag  速度观测延迟 (训练=1拍 20ms; 真机 = 舵机内部测速窗 + 总线读 + robotd 再延一拍, 可能 2-3 拍)
  vscale  速度观测尺度 (固件按 50 步/秒/格 换算, 若单位不符会整体放大/缩小)
  kp      舵机位置环增益 (仿真 kp_fw=5.0 来自社区辨识, 非本机辨识; 训练里没有 kp 随机化)
  act_lag 执行器动作延迟 (仿真 3-6 个物理步 = 15-30ms)
每个变体量: ① 静站抖动同口径 (60ms 采样: std(Δa), ρ1..ρ3, 关节角 std, 倾角)
            ② 接手包线 + 交接链摔率 (decel_capture_gate.run 原样)
真机参照写在 REAL 里。只读仿真, 不改任何训练文件。
"""
import copy
import dataclasses
import gc  # 2026-12-14 17:52: 每个变体跑完彻底放掉上一个环境 (循环引用, 光 del 不释放)
import json
import sys
import time
from pathlib import Path

import numpy as np
import torch

RL = Path(r"E:\duck_work\microduck_rl")
sys.path.insert(0, r"E:\duck_work\bam")
sys.path.insert(0, str(RL / "src"))
sys.path.insert(0, str(RL / "scripts"))
import decel_capture_gate as cg  # noqa: E402
import decel_gate as dg  # noqa: E402
import decel_handover_gate as hg  # noqa: E402

vb = cg.vb
OUT = Path(r"E:\duck_work\decel_fall")
DEV = "cuda:0"
LEG_COLS = [2, 3, 4, 11, 12]
NAMES = ["L髋俯仰", "L膝", "L踝", "R髋俯仰", "R膝"]
# 真机 stand 槽静站 (41 段, 60ms 采样): std(Δa) / ρ1..ρ3(L髋) / 关节角 std / 倾角中位
REAL = dict(dstd=[0.212, 0.175, 0.210, 0.197, 0.153],
            rho=[-0.22, +0.05, +0.18, -0.15, +0.04, +0.06],
            qstd=[0.0269, 0.0248, 0.0260, 0.0287, 0.0211], tilt=1.9)
REAL_HANDOVER = "交接后0.5s |Δa|: 没摔 0.19-0.24 / 摔 0.70-0.88; 164 次交接里真减速摔约占少数"
VSCALE = [1.0]   # 用列表包一层, 供子类读取
ONNX = [None]    # 候选 stand 策略 ONNX; None = 在役部署包
STEM = ["deployed"]
DEFAULT_ACT_LAG = (3, 6)   # 训练默认的执行器动作延迟 (物理步); 2026-12-14 10:24 起 build_env_over 拿它断言"没请求延迟的变体不能带延迟"
JV = [0.0]      # 速度观测白噪声 std(rad/s), 变体参数 jv 设置; 训练自带噪声是 ±0.25 均匀
OUTAU = [0.0]   # 速度观测噪声的 AR(1) 相关时间(s); 0 = 白噪声 (2026-12-14)
GV = [0.0]       # 重力向量观测白噪声 std (2026-12-14, 变体参数 gv); 0 = 不加
AV = [0.0]       # 陀螺(角速度)观测白噪声 std rad/s (2026-12-14, 变体参数 av); 0 = 不加


def build_env_over(num_envs, device, seed, jv_lag=None, act_lag=None, kp=None, q_lag=None, kd=None, fric=None):
    """与 velstand_bench.build_env 相同, 仅多三处覆盖 (None = 不改)。"""
    cfg = vb.make_microduck_velstand_env_cfg(play=False, rough=False)
    cfg = vb.make_backlash_variant(cfg, vb.MICRODUCK_ALLCOLLISIONS_BACKLASH_ROBOT_CFG)
    # 2026-12-14 10:24: 下面的覆盖一律只动这一份拷贝。原来的写法里 `art.actuators = new` 改到的是各次建环境共用的机器人配置对象,
    # 带指令延迟的变体跑过之后, 同一进程里后面的变体都继承了 (12, 12) 的延迟 —— 候选的"噪声维"因此全是在多带 12 步延迟下测的。
    cfg = copy.deepcopy(cfg)
    cfg.scene.num_envs = num_envs
    cfg.seed = seed
    cfg.episode_length_s = 1e5
    for k in ("fallen_too_long", "time_out", "fell_over"):
        cfg.terminations.pop(k, None)
    for k in ("push_robot", "topple_push"):
        cfg.events.pop(k, None)
    for k in ("prone_init_prob", "fell_over_disable", "terrain_levels"):
        cfg.curriculum.pop(k, None)
    for k in [k for k, c in cfg.curriculum.items() if (c.params or {}).get("event_name") in ("push_robot", "topple_push")]:
        cfg.curriculum.pop(k)
    cfg.events["random_prone_init"].params.update(prone_prob=0.0, crouch_prob=0.0)
    if fric is not None:
        _fev = cfg.events.get("randomize_joint_friction")
        assert _fev is not None and "scale_range" in _fev.params, "找不到 randomize_joint_friction 事件"
        _lo, _hi = _fev.params["scale_range"]
        _fev.params["scale_range"] = (_lo * fric, _hi * fric)      # 干摩擦预算整体 × fric (每次 reset 仍带 ±10% DR)
    for c in cfg.commands.values():
        c.resampling_time_range = (1e6, 1e6)
    if q_lag is not None:
        tq = cfg.observations["actor"].terms["joint_pos"]
        tq.delay_min_lag = tq.delay_max_lag = int(q_lag)
    if jv_lag is not None:
        t = cfg.observations["actor"].terms["joint_vel"]
        t.delay_min_lag = t.delay_max_lag = int(jv_lag)
    if act_lag is not None:
        # 执行器配置挂在 cfg.scene.entities["robot"].articulation.actuators (EntityCfg 本身没有 actuators 字段)
        ent = cfg.scene.entities["robot"]
        art = ent.articulation
        new = tuple(dataclasses.replace(a, delay_min_lag=int(act_lag[0]), delay_max_lag=int(act_lag[1])) for a in art.actuators)
        try:
            art.actuators = new
        except dataclasses.FrozenInstanceError:
            cfg.scene.entities["robot"] = dataclasses.replace(ent, articulation=dataclasses.replace(art, actuators=new))
    env = vb.ManagerBasedRlEnv(cfg=cfg, device=device)
    env.common_step_counter = 10**9
    if kp is not None or kd is not None or fric is not None:
        hit = 0
        for a in env.scene["robot"].actuators:
            if getattr(a, "kp_scale", None) is not None:
                if kp is not None:
                    a.kp_scale[:] = kp
                    a.default_kp_scale[:] = kp
                if kd is not None:
                    a.kd_scale[:] = kd
                    a.default_kd_scale[:] = kd
                if fric is not None and getattr(a, "friction_scale", None) is not None:
                    a.friction_scale[:] = fric
                    a.default_friction_scale[:] = fric
                hit += 1
        assert hit >= 1, "没找到带 kp_scale 的执行器"
    # 落盘核对: 覆盖真的生效了
    om = env.observation_manager
    k = om._group_obs_term_names["actor"].index("joint_vel")
    term = om._group_obs_term_cfgs["actor"][k]
    a0 = env.scene["robot"].actuators[0]
    kq = om._group_obs_term_names["actor"].index("joint_pos")
    eff = dict(q_lag=(om._group_obs_term_cfgs["actor"][kq].delay_min_lag, om._group_obs_term_cfgs["actor"][kq].delay_max_lag), jv_lag=(term.delay_min_lag, term.delay_max_lag), kp=float(a0.kp_scale.flatten()[0]), kd=float(a0.kd_scale.flatten()[0]),
               fric=tuple(round(float(x), 3) for x in cfg.events["randomize_joint_friction"].params["scale_range"])
               if "randomize_joint_friction" in cfg.events else None,
               act_lag=(getattr(a0.cfg, "delay_min_lag", None), getattr(a0.cfg, "delay_max_lag", None)))
    # 落盘核对升级成断言: 生效参数必须就是请求的 (没请求 = 训练默认)。已发生一次静默泄漏, 不能再靠人眼看日志。
    want_lag = tuple(int(v) for v in act_lag) if act_lag is not None else DEFAULT_ACT_LAG
    assert tuple(eff["act_lag"]) == want_lag, "执行器延迟没按请求生效: 要 %s, 实际 %s (%s)" % (want_lag, eff["act_lag"], eff)
    if kp is not None:
        assert abs(float(eff["kp"]) - float(kp)) < 1e-5, "舵机增益没按请求生效: 要 %s, 实际 %s" % (kp, eff)
    return env, eff


CUR = dict(jv_lag=None, act_lag=None, kp=None, q_lag=None, kd=None, fric=None)


def build(num_envs, device, seed):
    env, eff = build_env_over(num_envs, device, seed, CUR["jv_lag"], CUR["act_lag"], CUR["kp"], CUR["q_lag"], CUR["kd"], CUR["fric"])
    print("      [env] 生效参数: %s" % eff, flush=True)
    return env


class ScaledNet(cg.WrappedNet):
    def act(self, obs, ids, fresh=False):
        if VSCALE[0] != 1.0:
            obs = obs.clone()
            obs[:, 20:34] = obs[:, 20:34] * VSCALE[0]
        return super().act(obs, ids, fresh)


cg.vb.build_env = build
cg.WrappedNet = ScaledNet


def acf(x, lags):
    x = x - x.mean(0, keepdims=True)
    v = (x * x).mean(0)
    return np.stack([(x[:-l] * x[l:]).mean(0) / np.maximum(v, 1e-12) for l in range(1, lags + 1)])


def chatter(n=96, T=300, seed=1):
    torch.manual_seed(seed)
    _, home_stand, _ = hg.contract_home(hg.STAND_SHA)
    env = vb.build_env(n, DEV, 0)
    bench = cg.vb.Bench(env)
    servo_idx = [i for i, nm in enumerate(bench.robot.joint_names) if not nm.startswith("passive_")]
    home_env = bench.robot.data.default_joint_pos[0, servo_idx].detach().float().cpu()
    net = cg.WrappedNet(hg.Net(dg.DualOnnxMLP(ONNX[0] or str(hg.STAND), DEV), home_stand, home_env, DEV), n)
    cg.OPT.update(jv=JV[0], av=AV[0], gv=GV[0], alpha=None, carry=True, ou_tau=OUTAU[0], prop=0.0)     # JV/OUTAU: 速度观测噪声 std / 相关时间 (2026-12-14)
    ids = torch.arange(n, device=DEV)
    zero3, body = torch.zeros(n, 3, device=DEV), torch.zeros(n, 6, device=DEV)
    env.reset()
    bench.set_commands(zero3, body)
    obs = bench.refresh_obs()
    acts, qs, tl = [], [], []
    for _ in range(T):
        a = net.act(obs["actor"], ids)
        acts.append(a.clone())
        obs, *_ = env.step(a)
        bench.set_commands(zero3, body)
        qs.append(bench.robot.data.joint_pos[:, servo_idx].clone())
        tl.append(bench.state()["tilt"].clone())
    A = torch.stack(acts)[60:].cpu().numpy()[:, :, LEG_COLS]                 # [T', N, 5] 丢前 1.2s
    Q = (torch.stack(qs)[60:] - home_env.to(DEV)[None, None, :]).cpu().numpy()[:, :, LEG_COLS]
    i60 = np.arange(0, A.shape[0], 3)                                        # 60ms 采样 = 每 3 拍
    A60, Q60 = A[i60], Q[i60]
    rho = np.array([acf(A60[:, e], 6) for e in range(n)]).mean(0)            # [6, 5]
    d = np.array([np.diff(A60[:, e], axis=0).std(0) for e in range(n)]).mean(0)
    qsd = np.array([Q60[:, e].std(0) for e in range(n)]).mean(0)
    t = torch.stack(tl)[60:]
    del env, bench
    gc.collect()            # 2026-12-14 17:52: 同上, 循环引用要 gc 才放
    torch.cuda.empty_cache()
    return dict(dstd=[round(float(x), 3) for x in d], rho=[round(float(x), 2) for x in rho[:, 0]],
                qstd=[round(float(x), 3) for x in qsd], tilt=round(float(t.median()), 2))


def gate(seed=1, n_per=48, tag="lp", split=1):
    """交接链 + 接手包线 (decel_capture_gate.run)。split>1: 分片顺序跑再按摔的个数相加 —— 重变体 (全部 env 倒地,
    接触点暴增) 一次跑完会把 16G 卡挤爆 (2026-12-14 每个候选都撞一次), 拆开峰值显存减半, 统计量不变。"""
    cg.OPT.update(jv=JV[0], av=AV[0], gv=GV[0], alpha=None, carry=True, ou_tau=OUTAU[0], prop=0.0)
    cg.V0S = [0.2, 0.3, 0.4, 0.5]
    cg.STAND_ONNX = ONNX[0]
    full = tag + ("_" + STEM[0] if ONNX[0] else "")   # cg.run 原样用传入的 tag 命名: capture_gate_<tag>_seed<N>.json
    assert n_per % split == 0, (n_per, split)
    sub = n_per // split
    cap_n = boost_n = None
    for part in range(split):
        sd = seed + 1000 * part                      # 各片种子错开, 结果文件互不覆盖
        cg.run(sd, sub, full)
        d = json.loads((OUT / ("capture_gate_%s_seed%d.json" % (full, sd))).read_text(encoding="utf-8"))
        cap_i = [round(r["fell_pct"] * sub / 100) for r in d["results"] if "CAP standslot" in r["name"]]
        boost_i = [round(r["fell_pct"] * sub / 100) for r in d["results"] if "切stand槽" in r["name"]]
        if cap_n is None:
            cap_n, boost_n = cap_i, boost_i
        else:
            assert len(cap_i) == len(cap_n) and len(boost_i) == len(boost_n), "各片结果行数不一致"
            cap_n = [a + b for a, b in zip(cap_n, cap_i)]
            boost_n = [a + b for a, b in zip(boost_n, boost_i)]
        # 2026-12-14 17:52: 每跑完一片就回收。已发生: 同一进程里连跑到第 10 个变体时建环境报 Warp CUDA error 2: out of memory
        # (verdicts/probe__diag_r17t_1499.fail-175023.log)。cg.run 结尾只有 del + empty_cache, 循环引用不 gc 不释放。
        gc.collect()
        torch.cuda.empty_cache()
        _free, _tot = torch.cuda.mem_get_info()
        print("      [mem] 第 %d 片跑完: torch 已保留 %.0f MB, 显存空闲 %.0f / %.0f MB" % (
            part + 1, torch.cuda.memory_reserved() / 2**20, _free / 2**20, _tot / 2**20), flush=True)
    total = sub * split
    cap = [round(100.0 * x / total, 1) for x in cap_n]
    boost = [round(100.0 * x / total, 1) for x in boost_n]
    return cap, boost


VARIANTS = [
    ("base 训练口径", dict()),
    ("速度观测延迟 2 拍", dict(jv_lag=2)),
    ("速度观测延迟 3 拍", dict(jv_lag=3)),
    ("速度观测 ×0.5", dict(vscale=0.5)),
    ("速度观测 ×1.5", dict(vscale=1.5)),
    ("速度观测 ×2.0", dict(vscale=2.0)),
    ("舵机 kp ×0.7", dict(kp=0.7)),
    ("舵机 kp ×1.3", dict(kp=1.3)),
    ("舵机 kp ×1.6", dict(kp=1.6)),
    ("舵机 kp ×2.0", dict(kp=2.0)),
    ("舵机 kp ×3.2", dict(kp=3.2)),
    ("舵机 kp ×6.4", dict(kp=6.4)),
    ("位置观测延迟 1 拍", dict(q_lag=1)),
    ("执行器延迟 0-1 步", dict(act_lag=(0, 1))),
    ("执行器延迟 6-12 步", dict(act_lag=(6, 12))),
    # 2026-12-14 追加: 常数延迟(act_lag=(L,L) → 采样器每步只能采到 L) 与"增益 × 延迟"组合。
    # 依据: "执行器延迟 6-12 步"单独就复现真机静站抖动与交接链摔 → 延迟是第二条失稳通路, 候选要两维都过。
    ("指令延迟常数 6 步", dict(act_lag=(6, 6))),
    ("指令延迟常数 9 步", dict(act_lag=(9, 9))),
    ("指令延迟常数 12 步", dict(act_lag=(12, 12), split=2)),
    ("舵机 kp ×2.0 + 延迟常数 12", dict(kp=2.0, act_lag=(12, 12), split=2)),
    ("舵机 kp ×3.2 + 延迟常数 12", dict(kp=3.2, act_lag=(12, 12), split=2)),
    ("舵机 kp ×2.0 + 延迟抖动 6-12", dict(kp=2.0, act_lag=(6, 12))),
    # 2026-12-14 追加: 阻尼维度。真机静站 stand 槽目标有 ≈6Hz 持续振荡(walk 槽没有); 纯比例舵机+腿惯量是
    # 小阻尼共振环节, 策略的位置反馈会把它激起来 —— 真机等效阻尼可能比模型低。kd=反电动势阻尼, fric=干摩擦预算。
    ("反电动势阻尼 ×0.5", dict(kd=0.5)),
    ("反电动势阻尼 ×0.25", dict(kd=0.25)),
    ("干摩擦 ×0.5", dict(fric=0.5)),
    ("干摩擦 ×0.25", dict(fric=0.25)),
    ("干摩擦 ×0.1", dict(fric=0.1)),
    # 2026-12-14 追加: 速度观测噪声维(见 patch_noise_axis.py 依据)。真机静站抖动 ≈ 标称 + σ2.5; 候选要在同样激励下也不摔。
    ("速度观测噪声 σ2.5", dict(jv=2.5)),
    ("速度观测噪声 σ2.5 + 舵机 kp ×1.3", dict(jv=2.5, kp=1.3)),
    ("速度观测噪声 σ2.5 + 舵机 kp ×2.0", dict(jv=2.5, kp=2.0)),
    ("速度观测噪声 σ2.5 + 延迟常数 12", dict(jv=2.5, act_lag=(12, 12), split=2)),
    # 2026-12-14 再加: 有色噪声(§6.6 辨识里最能复现真机松杆前栽的输入扰动)。r17k_250 在白噪声 σ2.5 下链摔 62-73%(在役件 0%)。
    ("速度观测有色噪声 σ4·τ150ms", dict(jv=4.0, ou_tau=0.15)),
    ("速度观测有色噪声 σ4·τ150ms + 舵机 kp ×1.3", dict(jv=4.0, ou_tau=0.15, kp=1.3)),
    # 2026-12-14 再加: IMU 两路观测噪声 (只测静站, co=True)。真机静站抖动的激励来源没实测 —— 腿在抖躯干就在振,
    # 重力向量/陀螺看到的是真实振动。先问"多大的 σ 能对上真机 0.15-0.21", 再看这个 σ 物理上是否合理。
    ("重力观测噪声 σ0.01", dict(gv=0.01, co=True)),
    ("重力观测噪声 σ0.02", dict(gv=0.02, co=True)),
    ("重力观测噪声 σ0.05", dict(gv=0.05, co=True)),
    ("重力观测噪声 σ0.10", dict(gv=0.10, co=True)),
    ("陀螺观测噪声 σ0.1", dict(av=0.1, co=True)),
    ("陀螺观测噪声 σ0.3", dict(av=0.3, co=True)),
    ("陀螺观测噪声 σ1.0", dict(av=1.0, co=True)),
]
NOISE_NAMES = [n for n, v in VARIANTS if "jv" in v]


def main():
    only = None
    if "--onnx" in sys.argv:       # --onnx <路径> 后面还能跟一个位置参数(变体过滤); 以前这种情况过滤被丢掉, 15 个变体全跑
        i = sys.argv.index("--onnx")
        ONNX[0] = str(Path(sys.argv[i + 1]).resolve())
        STEM[0] = Path(ONNX[0]).stem[:40]
        rest = sys.argv[1:i] + sys.argv[i + 2:]
        print("候选 stand 策略:", ONNX[0], flush=True)
    else:
        rest = sys.argv[1:]
    if rest:
        only = rest[0]
    t0 = time.time()
    print("真机参照 静站(60ms): std(Δa) %s | ρ1..ρ6(L髋) %s | 关节角 std %s | 倾角 %.1f°" % (
        REAL["dstd"], REAL["rho"], REAL["qstd"], REAL["tilt"]), flush=True)
    print("真机参照 交接: %s" % REAL_HANDOVER, flush=True)
    rows = []
    prev = {}
    jf = OUT / ("loop_probe%s.json" % ("_" + STEM[0] if ONNX[0] else ""))
    if jf.is_file():      # 断点续跑: 与上次已完成的变体合并
        prev = {r["name"]: r for r in json.loads(jf.read_text(encoding="utf-8"))["rows"]}
        print("沿用已完成的变体: %s" % list(prev), flush=True)
    for name, v in VARIANTS:
        if only and not any((name == o[1:]) if o.startswith("=") else (o in name) for o in only.split(",")):
            continue
        if only and name in prev:
            rows.append(prev[name])
            continue
        CUR.update(jv_lag=v.get("jv_lag"), act_lag=v.get("act_lag"), kp=v.get("kp"), q_lag=v.get("q_lag"),
                   kd=v.get("kd"), fric=v.get("fric"))
        VSCALE[0] = v.get("vscale", 1.0)
        JV[0] = v.get("jv", 0.0)
        OUTAU[0] = v.get("ou_tau", 0.0)
        GV[0] = v.get("gv", 0.0)
        AV[0] = v.get("av", 0.0)
        c = chatter()
        cap, boost = gate(split=v.get("split", 1)) if not v.get("co") else ([], [])   # co=True: 只测静站; split=2: 重变体分片防 OOM
        prev[name] = dict(name=name, **v, chatter=c, cap_fell=cap, boost_switch_fell=boost)
        rows.append(prev[name])
        print("%-18s 静站 std(Δa) %s | ρ1..ρ3 %s | q std %s | 倾角 %4.1f° | 接手摔%% %s | 交接链摔%% %s  (%.0fs)" % (
            name, "/".join("%.2f" % x for x in c["dstd"]), " ".join("%+.2f" % x for x in c["rho"][:3]),
            "/".join("%.3f" % x for x in c["qstd"][:3]), c["tilt"], cap, boost, time.time() - t0), flush=True)
        order = [n for n, _ in VARIANTS]
        merged = [prev[n] for n in order if n in prev]
        jf.write_text(json.dumps(dict(real=REAL, real_handover=REAL_HANDOVER, onnx=ONNX[0], rows=merged),
                                                   ensure_ascii=False, indent=1), encoding="utf-8")
    print("已写", OUT / "loop_probe.json", flush=True)


if __name__ == "__main__":
    main()
