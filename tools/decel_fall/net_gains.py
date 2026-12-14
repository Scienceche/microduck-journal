#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""stand 策略的反馈增益表 (2026-12-14, 只读): 输出对各观测块的敏感度。

用途: 自激振荡假说下, 量化"速度反馈有多猛"—— ∂a/∂关节速度 的对角项就是策略的阻尼增益 k_d,
      ∂a/∂上一拍动作 的对角项是"自我延续/自我反转"系数。比较在役件与候选(噪声训练)。
静站工作点: 角速度 0, 重力 (0,0,-1), 关节位置=HOME, 速度 0, 上一拍动作 0, 指令 0。
用法: python net_gains.py [onnx ...]   (不给参数 = 只算在役部署包)
"""
import sys
from pathlib import Path

import torch

RL = Path(r"E:\duck_work\microduck_rl")
sys.path.insert(0, r"E:\duck_work\bam")
sys.path.insert(0, str(RL / "src"))
sys.path.insert(0, str(RL / "scripts"))
import decel_gate as dg  # noqa: E402
import decel_handover_gate as hg  # noqa: E402

DEV = "cuda:0"
NAMES = ["L髋偏航", "L髋侧摆", "L髋俯仰", "L膝", "L踝", "颈俯仰", "头俯仰", "头偏航", "头侧摆",
         "R髋偏航", "R髋侧摆", "R髋俯仰", "R膝", "R踝"]
LEG = [2, 3, 4, 11, 12, 13]


def jacobian(fn, x0, sl, eps=1e-2):
    """∂a/∂x[sl], 中心差分 → [14, len(sl)]"""
    cols = []
    a0 = fn(x0)
    for j in range(sl.start, sl.stop):
        xp = x0.clone(); xp[0, j] += eps
        xm = x0.clone(); xm[0, j] -= eps
        cols.append(((fn(xp) - fn(xm)) / (2 * eps))[0])
    return torch.stack(cols, 1).cpu()


def report(path, tag):
    fn = dg.DualOnnxMLP(str(path), DEV)
    x0 = torch.zeros(1, 61, device=DEV)
    x0[0, 5] = -1.0
    with torch.no_grad():
        a0 = fn(x0)[0].cpu()
        Kv = jacobian(fn, x0, slice(20, 34))       # 对关节速度 (rad/s)
        Ka = jacobian(fn, x0, slice(34, 48))       # 对上一拍动作
        Kq = jacobian(fn, x0, slice(6, 20))        # 对关节位置
        Kg = jacobian(fn, x0, slice(3, 6))         # 对重力方向 (≈ 弧度)
        Kw = jacobian(fn, x0, slice(0, 3))         # 对角速度
    print("== %s ==  静站工作点输出 a0(rad): %s" % (tag, " ".join("%+.3f" % v for v in a0[LEG])))
    print("   %-8s %10s %10s %10s %10s | %8s %8s" % ("关节", "∂a/∂v", "∂a/∂a_prev", "∂a/∂q", "∂a/∂倾角", "|Kv|行", "|Ka|行"))
    for j in LEG:
        print("   %-8s %+10.3f %+10.3f %+10.3f %+10.3f | %8.2f %8.2f" % (
            NAMES[j], Kv[j, j].item(), Ka[j, j].item(), Kq[j, j].item(), Kg[j, 1].item(),
            Kv[j].norm().item(), Ka[j].norm().item()))
    off_v = (Kv - torch.diag(torch.diag(Kv)))[LEG][:, LEG]
    print("   腿部子块: 速度对角均值 %+.3f, 上一拍动作对角均值 %+.3f, 速度块谱范数 %.2f, 动作块谱范数 %.2f, 速度非对角最大 %.2f" % (
        sum(Kv[j, j].item() for j in LEG) / len(LEG), sum(Ka[j, j].item() for j in LEG) / len(LEG),
        Kv[LEG][:, LEG].norm().item(), Ka[LEG][:, LEG].norm().item(), off_v.abs().max()))
    # 交接工况: 取事件 220911 帧 -1 (行走最后一帧) 的黑匣子实测, 构造 stand 网络第一帧的输入。
    # robotd 的 last_action 是各网络共用的"原始输出"(walk 网络相对 walk-HOME), 而 stand 网络自己的
    # 上一拍动作应是相对 stand-HOME 的 —— 两套 HOME 在髋俯仰/踝上差 ~0.12 rad。
    HW = torch.tensor([0, -0.0873, -0.4579, -0.0049, 0.453, 0.3491, 0.3491, 0, 0, 0, 0.0873, 0.4579, 0.0049, -0.453], device=DEV)
    HS = torch.tensor([0, -0.0873, -0.3350, -0.0049, 0.3315, 0.3491, 0.3491, 0, 0, 0, 0.0873, 0.3350, 0.0049, -0.3315], device=DEV)
    a_bb = torch.zeros(14, device=DEV)
    a_bb[2], a_bb[3], a_bb[4], a_bb[11], a_bb[12] = 0.30, -0.30, 0.06, 0.16, 0.08      # tg - HOME_stand (实测)
    q_abs = HS.clone()
    q_abs[2], q_abs[3], q_abs[4] = -0.356, -0.104, 0.338                               # 实测 q (左腿)
    last_same = a_bb                                   # 若 robotd 按各网络约定换算过
    last_raw = HS + a_bb - HW                          # 真机实际: 共用的 walk 原始输出
    print("   上一拍动作: 同约定 %s | 真机共用原始值 %s" % (
        " ".join("%+.2f" % v for v in last_same[LEG].cpu()), " ".join("%+.2f" % v for v in last_raw[LEG].cpu())))
    with torch.no_grad():
        def run(last, vel):
            x = x0.clone()
            x[0, 6:20] = q_abs - HS
            x[0, 34:48] = last
            x[0, 20:34] = vel
            return fn(x)[0].cpu()
        a_same = run(last_same, torch.zeros(14, device=DEV))
        a_raw = run(last_raw, torch.zeros(14, device=DEV))
        a_raw_v = run(last_raw, 3.0 * torch.sign(a_bb) * (a_bb != 0))                    # 关节正朝上一拍目标方向运动
        a_raw_vb = run(last_raw, -3.0 * torch.sign(a_bb) * (a_bb != 0))                  # 反方向
    fmt = lambda t: " ".join("%+.2f" % v for v in t[LEG])
    print("   stand 网第一帧输出(L髋,L膝,L踝,R髋,R膝,R踝):")
    print("     上一拍同约定、速度 0          → %s" % fmt(a_same))
    print("     上一拍真机原始值、速度 0      → %s" % fmt(a_raw))
    print("     上一拍真机原始值、速度 +3rad/s → %s" % fmt(a_raw_v))
    print("     上一拍真机原始值、速度 -3rad/s → %s" % fmt(a_raw_vb))
    print("     真机实测第一帧(事件220911)      -0.36  +0.53  -0.37  -0.35  +0.39  (右踝未记录)")


if __name__ == "__main__":
    args = sys.argv[1:] or [str(hg.STAND)]
    for p in args:
        report(p, Path(p).stem[:48])
