#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""把最长的几个静站段画出来: 头颈指令 tg / 实际位置 q、回放预测、陀螺、重力、舵机速度 (2026-12-20; 只读, CPU)。
为什么: 数值表说明不了形态 —— 头的摆动是正弦式的闭环振荡、还是随机抖、还是分段的“换姿势”, 要看图。
用法: python decel_fall\stand_head_plot.py <黑匣子目录> <输出 png> [画几段=3] [每段最多秒数=12]
"""
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
import stand_head_twitch as sht  # noqa: E402
import stand_obs_replay as sor  # noqa: E402

DEG = 180.0 / np.pi


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    src, out = args[0], Path(args[1])
    n_seg = int(args[2]) if len(args) > 2 else 3
    max_s = float(args[3]) if len(args) > 3 else 12.0
    import onnxruntime as ort
    so = ort.SessionOptions()
    so.intra_op_num_threads = 2
    sess = ort.InferenceSession(str(sor.DEPLOYED), so, providers=["CPUExecutionProvider"])
    iname = sess.get_inputs()[0].name
    n_files, n_frames, fs = sht.load([src])
    sts = sorted(sht.standing_stretches(fs), key=lambda s: s[0]["wall"])
    index = {round(f["wall"], 4): i for i, f in enumerate(fs)}
    sts = [s for s in sts if len(s) >= 100][-n_seg:]
    n = max(len(s) for s in sts)
    n = min(n, int(max_s / 0.02))
    # --zoom T0 T1: 只画每段内 [T0, T1) 秒 (看清 5.7 Hz 的纹波: 指令领先位置几帧)
    z0 = int(float(sys.argv[sys.argv.index("--zoom") + 1]) / 0.02) if "--zoom" in sys.argv else 0
    z1 = int(float(sys.argv[sys.argv.index("--zoom") + 2]) / 0.02) if "--zoom" in sys.argv else None
    if z1 is not None:
        n = z1 - z0
    fig, ax = plt.subplots(6, len(sts), figsize=(7.2 * len(sts), 13.5), squeeze=False, sharex="col")
    plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei"]
    plt.rcParams["axes.unicode_minus"] = False
    for c, s in enumerate(sts):
        i0 = index[round(s[z0]["wall"], 4)]
        s2 = s[z0:z0 + n]
        B = sor.build(s2, fs[i0 - 1])
        pred = np.array([sess.run(None, {iname: sor.obs_from(B, lambda key, x: x)[i:i + 1]})[0][0] for i in range(len(s2))])
        t = np.arange(len(s2)) * 0.02
        vf = np.array([sor.vfac(f.get("V_min")) for f in s2])
        import time
        title = "段 %s  %.0f s  最低电压 %.2f V" % (time.strftime("%H:%M:%S", time.localtime(s2[0]["wall"])), len(s2) * 0.02, min(f.get("V_min") or 9 for f in s2))
        # 行 1: 头偏航 指令(度) 与 位置(度) —— 相对 HOME
        a = ax[0][c]
        a.plot(t, (B["act"][:, 7] / vf) * DEG, lw=0.9, color="#d62728", label="策略指令 head_yaw (相对 HOME)")
        a.plot(t, B["pos"][:, 7] * DEG, lw=0.9, color="#1f77b4", label="实际位置 head_yaw")
        a.plot(t, (pred[:, 7] / vf) * DEG, lw=0.7, color="#7f7f7f", alpha=0.8, label="回放预测 (同输入喂网络)")
        a.set_title(title + "  — head_yaw", fontsize=10)
        a.legend(fontsize=7, loc="upper right")
        a.axhline(4, color="k", lw=0.5, ls="--")
        a.axhline(-4, color="k", lw=0.5, ls="--")
        a.text(0.01, 0.96, "虚线 = 训练时 head_yaw 指令范围 ±4°", transform=a.transAxes, fontsize=7, va="top")
        a.set_ylabel("度")
        a.grid(alpha=0.3)
        # 行 2: 头俯仰
        a = ax[1][c]
        a.plot(t, (B["act"][:, 6] / vf) * DEG, lw=0.9, color="#d62728", label="指令 head_pitch")
        a.plot(t, B["pos"][:, 6] * DEG, lw=0.9, color="#1f77b4", label="位置 head_pitch")
        a.plot(t, (pred[:, 6] / vf) * DEG, lw=0.7, color="#7f7f7f", alpha=0.8, label="回放预测")
        a.set_title("head_pitch", fontsize=10)
        a.set_ylabel("度")
        a.grid(alpha=0.3)
        # 行 3: 颈
        a = ax[2][c]
        a.plot(t, (B["act"][:, 5] / vf) * DEG, lw=0.9, color="#d62728", label="指令 neck_pitch")
        a.plot(t, B["pos"][:, 5] * DEG, lw=0.9, color="#1f77b4", label="位置 neck_pitch")
        a.plot(t, (pred[:, 5] / vf) * DEG, lw=0.7, color="#7f7f7f", alpha=0.8, label="回放预测")
        a.set_title("neck_pitch", fontsize=10)
        a.set_ylabel("度")
        a.grid(alpha=0.3)
        # 行 4: 陀螺 z / 重力 y
        a = ax[3][c]
        a.plot(t, B["gyro"][:, 2], lw=0.9, color="#2ca02c", label="陀螺 z (偏航角速度) rad/s")
        a.plot(t, B["gyro"][:, 0], lw=0.7, color="#9467bd", alpha=0.7, label="陀螺 x (俯仰角速度)")
        a2 = a.twinx()
        a2.plot(t, B["grav"][:, 1], lw=0.9, color="#ff7f0e", label="重力 y (左右倾)")
        a2.set_ylabel("重力 y", color="#ff7f0e")
        a.set_title("陀螺 / 重力", fontsize=10)
        a.set_ylabel("rad/s")
        a.grid(alpha=0.3)
        a.legend(fontsize=7, loc="upper left")
        # 行 5: 头的舵机速度 与 位置差商
        a = ax[4][c]
        a.plot(t, B["vel"][:, 7], lw=0.8, color="#d62728", label="舵机回报速度 head_yaw")
        a.plot(t, np.gradient(B["pos"][:, 7]) / 0.02, lw=0.8, color="#1f77b4", alpha=0.7, label="位置差商 head_yaw")
        a.plot(t, B["vel"][:, 2], lw=0.8, color="#8c564b", alpha=0.7, label="舵机回报速度 L_hip_pitch")
        a.set_title("关节速度 (策略的输入之一; 舵机回报值量化步长 0.0767)", fontsize=10)
        a.set_ylabel("rad/s")
        a.grid(alpha=0.3)
        a.legend(fontsize=7)
        # 行 6: 腿 指令 vs 位置
        a = ax[5][c]
        a.plot(t, (B["act"][:, 2] / vf) * DEG, lw=0.9, color="#d62728", label="指令 L_hip_pitch")
        a.plot(t, B["pos"][:, 2] * DEG, lw=0.9, color="#1f77b4", label="位置 L_hip_pitch")
        a.plot(t, (B["act"][:, 12] / vf) * DEG, lw=0.9, color="#e377c2", alpha=0.8, label="指令 R_hip_pitch")
        a.plot(t, B["pos"][:, 12] * DEG, lw=0.9, color="#17becf", alpha=0.8, label="位置 R_hip_pitch")
        a.plot(t, (pred[:, 2] / vf) * DEG, lw=0.7, color="#7f7f7f", alpha=0.8, label="回放预测 L_hip_pitch")
        a.set_title("腿 (对照)", fontsize=10)
        a.set_ylabel("度")
        a.set_xlabel("静站段内时间 s")
        a.grid(alpha=0.3)
        a.legend(fontsize=7, ncol=2)
    fig.tight_layout()
    fig.savefig(out, dpi=110)
    print("已画: %s  (%d 段 × %.0f s)" % (out, len(sts), n * 0.02))
    return 0


if __name__ == "__main__":
    sys.exit(main())
