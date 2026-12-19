#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""在役 stand 网络在静站工作点上的线性化: 对“上一拍动作”14 维的雅可比 J_a 的特征值 (2026-12-20; 只读, CPU)。
为什么: 消融 (stand_obs_replay.py) 是开环的 —— 各路输入都带着同一个 5.7 Hz, 分不清“纹波靠策略自身的逐拍递推维持”
      还是“靠传感通道 (头的真实运动 → 关节角 / 速度) 一圈圈喂回来”。策略是 a_t = f(传感_t, a_{t-1}); 只看 a_{t-1} → a_t
      的线性映射 J_a, 特征值 z = λ: |λ| 接近 1、幅角 θ ≈ 2πf/50 的复特征对 = 策略内部一个频率 f 的自持模态 (传感通道冻结也在,
      输入滤波没用); |λ| 明显小于 1 = 上一拍动作自己撑不住, 每圈都要传感反馈补能量 (滤传感输入才可能有用)。
做法: 每个静站段沿真实轨迹每隔 step 帧取一帧观测, 中心差分求 14×61 雅可比 (eps = 1e-3), 段内平均;
      J_a = J[:, 34:48] 的特征值按 |λ| 排序; 再列 head_yaw 那一行在各输入上最大的几项。
用法: python decel_fall\stand_policy_jacobian.py <黑匣子目录> [--min-sec 15] [--step 5]"""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import stand_head_twitch as sht  # noqa: E402
import stand_obs_replay as sor  # noqa: E402

FS = 50.0
DEG = 180.0 / np.pi
OBS = ["gyro x", "gyro y", "gyro z", "grav x", "grav y", "grav z"] + ["q " + n for n in sor.PN] \
    + ["v " + n for n in sor.PN] + ["a-1 " + n for n in sor.PN] + ["cmd %d" % i for i in range(13)]   # 共 61 维
HY = 7


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    src = args[0]
    step = int(sys.argv[sys.argv.index("--step") + 1]) if "--step" in sys.argv else 5
    import onnxruntime as ort
    so = ort.SessionOptions()
    so.intra_op_num_threads = 2
    sess = ort.InferenceSession(str(sor.DEPLOYED), so, providers=["CPUExecutionProvider"])
    iname = sess.get_inputs()[0].name

    def f(o):
        return sess.run(None, {iname: o[None].astype(np.float32)})[0][0].astype(np.float64)

    def eigs(Ja):
        w = np.linalg.eigvals(Ja)
        return sorted((complex(z) for z in w), key=lambda z: -abs(z))

    def desc(z):
        if abs(z.imag) < 1e-9:
            return "实数 λ = %+.3f" % z.real
        return "λ = %.3f∠%+.3f rad → %.2f Hz" % (abs(z), np.angle(z), abs(np.angle(z)) / (2 * np.pi) * FS)

    n_files, n_frames, fs = sht.load([src])
    sts = sht.standing_stretches(fs)
    index = {round(fr["wall"], 4): i for i, fr in enumerate(fs)}
    eps = 1e-3
    import time
    pooled = []
    print("网络 %s; 静站段 %d 段 (≥%g s); 每帧中心差分 eps = %g" % (sor.DEPLOYED.parent.name[:8], len(sts), sht.min_sec(), eps))
    for n, s in enumerate(sts):
        i0 = index[round(s[0]["wall"], 4)]
        if i0 == 0:
            continue
        B = sor.build(s, fs[i0 - 1])
        O = sor.obs_from(B, lambda key, x: x)
        Js = []
        for i in range(50, len(s), step):            # 跳过段首 1 s
            o = O[i]
            J = np.zeros((14, 61))
            for k in range(61):
                op, om = o.copy(), o.copy()
                op[k] += eps
                om[k] -= eps
                J[:, k] = (f(op) - f(om)) / (2 * eps)
            Js.append(J)
        Ja_all = np.array([J[:, 34:48] for J in Js])
        J = np.mean(Js, axis=0)
        pooled.append(J)
        spread = float(np.abs(Ja_all - J[:, 34:48]).max())
        print()
        print("段 %d  %s  %.0f s  雅可比 %d 帧; 沿轨迹 J_a 的最大起伏 %.3f (相对下面特征值的大小看线性程度)" % (
            n + 1, time.strftime("%m-%d %H:%M:%S", time.localtime(s[0]["wall"])), len(s) * 0.02, len(Js), spread))
        w = eigs(J[:, 34:48])
        print("  J_a (上一拍动作 → 本拍动作) 特征值, 按 |λ| 排序:")
        for z in w[:6]:
            print("     " + desc(z) + "   |λ| = %.3f" % abs(z))
        d = np.diag(J[:, 34:48])
        print("  对角 (自保持系数 a_i,t-1 → a_i,t): " + "  ".join("%s %+.2f" % (sor.PN[i], d[i]) for i in (7, 8, 6, 5, 2, 3, 4, 12, 13)))
        row = J[HY]
        top = np.argsort(-np.abs(row))[:10]
        print("  head_yaw 动作对各输入的偏导 (|J| 最大的 10 项): " + ", ".join("%s %+.2f" % (OBS[k], row[k]) for k in top))
        # 只看传感通道时 head_yaw 行的最大项
        sens = np.argsort(-np.abs(row[:34]))[:5]
        print("  其中传感通道 (0–33) 里最大 5 项: " + ", ".join("%s %+.2f" % (OBS[k], row[k]) for k in sens))
    J = np.mean(pooled, axis=0)
    print()
    print("跨段平均的 J_a 特征值:")
    for z in eigs(J[:, 34:48])[:6]:
        print("     " + desc(z) + "   |λ| = %.3f" % abs(z))
    row = J[HY]
    top = np.argsort(-np.abs(row))[:10]
    print("  跨段平均: head_yaw 动作对各输入的偏导 (|J| 最大的 10 项): " + ", ".join("%s %+.2f" % (OBS[k], row[k]) for k in top))
    return 0


if __name__ == "__main__":
    sys.exit(main())
