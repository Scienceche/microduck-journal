#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""补丁 (2026-12-14 07:30): 环路探针加「重力向量 / 陀螺 观测噪声」两个旋钮 + 只测静站的变体开关。

为什么: 到现在为止"真机静站抖动的激励"只按关节速度观测噪声 σ≈2.5 对过幅度 (12-14 记录 8.2/8.3),
  但真机这一路的来源没实测, 速度槽也不是唯一候选 —— 腿在抖 (关节角 std 0.02-0.03 rad) 躯干就在振,
  IMU 的重力向量/陀螺看到的是**真实振动**, 两条通道都能把策略输出抖起来。
  两个问题要分开答:  ① 只给重力/陀螺加噪, 要多大的 σ 才对上真机静站抖动 (0.15-0.21)?
                    ② 这个 σ 在物理上是否合理 (重力 σ0.05 ≈ 3° 抖动; 陀螺 σ0.3 ≈ 6Hz 下 ±0.8° 振幅)。
  若合理的 σ 就能对上 → 训练随机化与验收门都必须把 IMU 两路也包进去, 只做速度噪声不够。
改动:
  decel_capture_gate.py  OPT 加 gv (重力观测白噪声 std); WrappedNet.act 给观测 [3:6] 加噪。
  loop_probe.py          GV/AV 两个列表; chatter()/gate() 写进 cg.OPT; 新变体; co=True 只跑静站 (省时间)。
守则: 落盘 .py 执行; 每处锚点 assert 次数; 备份; py_compile; 打完 grep 复核。
用法: python patch_imu_noise_opt.py
"""
import py_compile
import shutil
import sys
from datetime import datetime
from pathlib import Path

CG = Path(r"E:\duck_work\microduck_rl\scripts\decel_capture_gate.py")
LP = Path(r"E:\duck_work\decel_fall\loop_probe.py")
STAMP = datetime.now().strftime("%Y%m%d-%H%M%S")


def apply(path, edits):
    s = path.read_text(encoding="utf-8")
    bak = path.with_name(path.name + ".bak-imu-" + STAMP)
    shutil.copy2(path, bak)
    for old, new, n in edits:
        assert s.count(old) == n, "锚点应恰好 %d 次: %r (%d)" % (n, old[:60], s.count(old))
        s = s.replace(old, new)
    path.write_text(s, encoding="utf-8")
    py_compile.compile(str(path), doraise=True)
    return bak


CG_EDITS = [
    ('''OPT = dict(jv=0.0, av=0.0, alpha=None, carry=True, ou_tau=0.0, prop=0.0)  # --jv-noise/--av-noise/--legs-alpha/--zero-last/--ou-tau/--prop-frac
''',
     '''OPT = dict(jv=0.0, av=0.0, gv=0.0, alpha=None, carry=True, ou_tau=0.0, prop=0.0)  # --jv-noise/--av-noise/--legs-alpha/--zero-last/--ou-tau/--prop-frac
# gv (2026-12-14): 重力向量观测 [3:6] 的白噪声 std —— 真机静站抖动的激励可能来自 IMU 通道而不只是速度槽; 0 = 不加 (原行为)
''', 1),
    ('''        if OPT["av"] > 0:
            o[:, 0:3] += torch.randn_like(o[:, 0:3]) * OPT["av"]
''',
     '''        if OPT["av"] > 0:
            o[:, 0:3] += torch.randn_like(o[:, 0:3]) * OPT["av"]
        if OPT.get("gv", 0.0) > 0:   # 重力向量观测白噪声 (2026-12-14); 观测序: 陀螺 0:3, 重力 3:6
            o[:, 3:6] += torch.randn_like(o[:, 3:6]) * OPT["gv"]
''', 1),
]

LP_EDITS = [
    ('''OUTAU = [0.0]   # 速度观测噪声的 AR(1) 相关时间(s); 0 = 白噪声 (2026-12-14)
''',
     '''OUTAU = [0.0]   # 速度观测噪声的 AR(1) 相关时间(s); 0 = 白噪声 (2026-12-14)
GV = [0.0]       # 重力向量观测白噪声 std (2026-12-14, 变体参数 gv); 0 = 不加
AV = [0.0]       # 陀螺(角速度)观测白噪声 std rad/s (2026-12-14, 变体参数 av); 0 = 不加
''', 1),
    ('''cg.OPT.update(jv=JV[0], av=0.0, alpha=None, carry=True, ou_tau=OUTAU[0], prop=0.0)''',
     '''cg.OPT.update(jv=JV[0], av=AV[0], gv=GV[0], alpha=None, carry=True, ou_tau=OUTAU[0], prop=0.0)''', 2),
    ('''    ("速度观测有色噪声 σ4·τ150ms + 舵机 kp ×1.3", dict(jv=4.0, ou_tau=0.15, kp=1.3)),
]
''',
     '''    ("速度观测有色噪声 σ4·τ150ms + 舵机 kp ×1.3", dict(jv=4.0, ou_tau=0.15, kp=1.3)),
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
''', 1),
    ('''        OUTAU[0] = v.get("ou_tau", 0.0)
        c = chatter()
        cap, boost = gate()
''',
     '''        OUTAU[0] = v.get("ou_tau", 0.0)
        GV[0] = v.get("gv", 0.0)
        AV[0] = v.get("av", 0.0)
        c = chatter()
        cap, boost = gate() if not v.get("co") else ([], [])      # co=True: 只测静站 (交接链留给真正的验收变体)
''', 1),
]


def main():
    s = CG.read_text(encoding="utf-8")
    assert 'gv=0.0' not in s, "decel_capture_gate.py 已经打过 gv"
    b1 = apply(CG, CG_EDITS)
    b2 = apply(LP, LP_EDITS)
    c1 = CG.read_text(encoding="utf-8")
    assert c1.count('OPT.get("gv", 0.0) > 0') == 1 and c1.count("o[:, 3:6] += torch.randn_like(o[:, 3:6]) * OPT") == 1
    c2 = LP.read_text(encoding="utf-8")
    for key in ("GV = [0.0]", "AV = [0.0]", "av=AV[0], gv=GV[0]", "重力观测噪声 σ0.05", "陀螺观测噪声 σ0.3", 'GV[0] = v.get("gv", 0.0)', 'gate() if not v.get("co") else ([], [])'):
        assert key in c2, key
    print("已打补丁: %s (备份 %s); %s (备份 %s)" % (CG, b1.name, LP, b2.name))


if __name__ == "__main__":
    sys.exit(main())
