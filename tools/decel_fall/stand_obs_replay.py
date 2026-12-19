#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""静站时“头为什么抖”的开环回放 + 观测消融 (2026-12-20 写; 只读, CPU)。

问题: 用户问“运动模式站着的时候头一直左右微抖, 是不是观测数据没滤波”。黑匣子里策略给头的指令 tg 本身就在大幅摆动
      (stand_head_twitch.py), 所以要问的是: 策略是对哪一路输入做出这样的反应。
做法: 对每个静站段, 用黑匣子 v5 帧里的**真实通道**重建 61 维观测 (陀螺 d.gyro、重力 gx/gy、关节角 q15、舵机速度 d.v 延后一拍
      = 固件 delay_velocity、上一拍动作 = 上一帧记录的指令反算、指令块全 0), 喂在役 stand 网络 (38342156…/policy.onnx):
      ① 校验: 预测动作 对 记录动作 的相关 / 误差 —— 重建口径成立才往下做;
      ② 消融: 逐路把一个输入块换成“平滑后的”或“置零”, 看预测的头 / 腿动作抖动还剩多少、变化多少。
      这是开环 (关节角等仍是真机记录值), 量的是“各路输入的高频成分直接驱动多少指令抖动”, 不是闭环预测。
      旧工具 handover_openloop_cand.obs_at 是黑匣子 v4 时代的近似 (没有陀螺, 用重力差分且 x 轴符号反、z 轴为 0; 右踝用 −左踝顶替),
      分析头不能用, 这里按固件 duck-control/src/obs.rs 的布局重建。
用法: python decel_fall\stand_obs_replay.py <黑匣子目录> [--net policy.onnx]
关节序 (固件 policy_joints = wire 序去掉嘴 idx 9): 0-4 左腿, 5 neck_pitch, 6 head_pitch, 7 head_yaw, 8 head_roll, 9-13 右腿 (yaw, roll, pitch, knee, ankle)。
"""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import stand_head_twitch as sht  # noqa: E402

DEPLOYED = Path(r"E:\duck_work\pkg_build\models\38342156636d037d3a6023debea4f0f5e12884ab587fa5c33757014464be0cba\policy.onnx")
P = [0, 1, 2, 3, 4, 5, 6, 7, 8, 10, 11, 12, 13, 14]        # wire 15 → 策略 14 (去嘴)
HOME15 = np.array([0, -0.0873, -0.3350, -0.0049, 0.3315, 0.3491, 0.3491, 0, 0, 0.0, 0, 0.0873, 0.3350, 0.0049, -0.3315])
HOME = HOME15[P]
PN = [sht.NAMES[i] for i in P]                              # 策略序的关节名
HEAD = [5, 6, 7, 8]
NOMINAL_V = 7.4


def vfac(v):
    v = NOMINAL_V if not v else float(v)
    return min(max(v, 6.0), 9.5) / NOMINAL_V


def smooth(a, n):
    """居中滑动平均 (n 帧); n<=1 原样返回。"""
    if n <= 1:
        return a
    k = np.ones(n) / n
    pad = n // 2
    out = np.empty_like(a)
    for j in range(a.shape[1]):
        out[:, j] = np.convolve(np.pad(a[:, j], (pad, n - 1 - pad), mode="edge"), k, mode="valid")
    return out


def build(s, pre):
    """一段静站 → 各输入块。pre = 段前那一帧 (给延后一拍的舵机速度用)。"""
    fr = [pre] + s
    q15 = np.array([f["q15"] for f in fr], dtype=np.float64)
    tg15 = np.array([f["tg15"] for f in fr], dtype=np.float64)
    v15 = np.array([f["d"]["v"] for f in fr], dtype=np.float64)
    gy = np.array([f["d"]["gyro"] for f in fr], dtype=np.float64)
    gx = np.array([f["gx"] for f in fr], dtype=np.float64)
    gyy = np.array([f["gy"] for f in fr], dtype=np.float64)
    vf = np.array([vfac(f.get("V_min")) for f in fr])
    n = len(s)
    B = {}
    B["gyro"] = gy[1:]
    B["grav"] = np.stack([gx[1:], gyy[1:], -np.sqrt(np.maximum(1e-6, 1 - gx[1:] ** 2 - gyy[1:] ** 2))], axis=1)
    B["pos"] = (q15[1:] - HOME15)[:, P]
    B["vel"] = v15[:-1][:, P]                              # 延后一拍 (固件 delay_velocity)
    a = ((tg15 - HOME15) * vf[:, None])[:, P]              # 记录的原始动作 (反算)
    B["act"] = a[1:]
    B["last"] = a[:-1]
    t = np.array([f["wall"] for f in fr])[1:]
    B["dt"] = float(np.median(np.diff(t)))
    return B


def obs_from(B, mod):
    o = np.zeros((len(B["act"]), 61), dtype=np.float32)
    o[:, 0:3] = mod("gyro", B["gyro"])
    o[:, 3:6] = mod("grav", B["grav"])
    o[:, 6:20] = mod("pos", B["pos"])
    o[:, 20:34] = mod("vel", B["vel"])
    o[:, 34:48] = mod("last", B["last"])
    return o


def stats(pred, rec, j):
    p, r = pred[:, j], rec[:, j]
    if r.std() == 0:
        return float("nan"), float("nan"), float("nan")
    c = float(np.corrcoef(p, r)[0, 1]) if p.std() > 0 else float("nan")
    return float(p.std() / r.std()), c, float(np.sqrt(np.mean((p - r) ** 2)) / r.std())


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    net_path = DEPLOYED
    if "--net" in sys.argv:
        net_path = Path(sys.argv[sys.argv.index("--net") + 1])
    import onnxruntime as ort
    so = ort.SessionOptions()
    so.intra_op_num_threads = 2
    sess = ort.InferenceSession(str(net_path), so, providers=["CPUExecutionProvider"])
    iname = sess.get_inputs()[0].name

    def run(o):
        # 导出的 ONNX 批大小固定为 1 ([1,61] → [1,14]), 只能逐帧推理
        out = np.empty((len(o), 14), dtype=np.float64)
        for i in range(len(o)):
            out[i] = sess.run(None, {iname: o[i:i + 1]})[0][0]
        return out

    n_files, n_frames, fs = sht.load(args)
    sts = sht.standing_stretches(fs)
    index = {round(f["wall"], 4): i for i, f in enumerate(fs)}
    keep = [s for s in sts if len(s) >= 100]              # ≥ 2 s
    data = []
    for s in keep:
        i0 = index[round(s[0]["wall"], 4)]
        if i0 == 0:
            continue
        data.append((s, build(s, fs[i0 - 1])))
    tot = sum(len(s) for s, _ in data) * 0.02
    print("网络 %s; 静站段 %d 段 / %.1f s; 帧间隔中位 %.1f ms" % (net_path.parent.name[:8], len(data), tot, 1000 * np.median([B["dt"] for _, B in data])))
    # 陀螺静态偏置 (每段均值): 静站时真值应为 0
    for n, (s, B) in enumerate(data):
        g = B["gyro"].mean(axis=0)
        print("  段 %2d 陀螺均值 x %+.3f  y %+.3f  z %+.3f rad/s   重力均值 x %+.4f  y %+.4f   (训练噪声: 陀螺 ±0.03, 重力 ±0.01)" % (
            n + 1, g[0], g[1], g[2], B["grav"][:, 0].mean(), B["grav"][:, 1].mean()))

    # ---------- ① 校验: 原样回放 ----------
    variants = {
        "原样回放": {},
        "陀螺置零": {"gyro": ("zero", 0)},
        "陀螺平滑 0.32s": {"gyro": ("smooth", 16)},
        "重力平滑 0.32s": {"grav": ("smooth", 16)},
        "重力置零": {"grav": ("zero", 0)},
        "舵机速度置零": {"vel": ("zero", 0)},
        "舵机速度→位置差商": {"vel": ("fd", 0)},
        "舵机速度平滑 0.32s": {"vel": ("smooth", 16)},
        "关节角平滑 0.32s": {"pos": ("smooth", 16)},
        "上一拍动作置零": {"last": ("zero", 0)},
        # 12-20 补: 整机都在同一个频率上动, 单路平滑后其余各路仍带着同一个 5.7 Hz —— 所以要看
        # “四路传感通道全平滑、只留上一拍动作”时纹波还在不在 (在 = 靠策略自身逐拍递推维持; 没了 = 靠传感通道的高频成分驱动)
        "全部传感通道平滑": {"gyro": ("smooth", 16), "grav": ("smooth", 16), "vel": ("smooth", 16), "pos": ("smooth", 16)},
        "仅上一拍动作平滑": {"last": ("smooth", 16)},
        "全平滑": {"gyro": ("smooth", 16), "grav": ("smooth", 16), "vel": ("smooth", 16), "pos": ("smooth", 16), "last": ("smooth", 16)},
        # 12-20 再补: 彻底冻结成段均值 (零波动)。配合雅可比特征值 (stand_policy_jacobian.py: |λ| ≤ 0.43, 上一拍动作自己撑不住振荡)
        # 判断纹波是不是必须由传感通道的波动 (头的真实运动 → 关节角 / 速度) 一圈圈喂回来
        "传感通道全冻结为均值": {"gyro": ("mean", 0), "grav": ("mean", 0), "vel": ("mean", 0), "pos": ("mean", 0)},
        "上一拍动作冻结为均值": {"last": ("mean", 0)},
    }
    res = {k: [] for k in variants}                        # 每段一行 (拼接后的数组)
    recs = []
    for s, B in data:
        rec = B["act"]
        recs.append(rec)
        q = B["pos"]
        for name, mods in variants.items():
            def mod(key, x, mods=mods, B=B, q=q):
                if key not in mods:
                    return x
                how, n = mods[key]
                if how == "zero":
                    return np.zeros_like(x)
                if how == "smooth":
                    return smooth(x, n)
                if how == "fd":                             # 位置差商 (中心差分), 步长用记录的帧间隔
                    d = np.gradient(q, axis=0) / B["dt"]
                    return d
                if how == "mean":                           # 冻结成该段均值: 波动全部去掉 (16 帧平滑在 5.7 Hz 仍残留约一成)
                    return np.broadcast_to(x.mean(axis=0), x.shape).copy()
                return x
            res[name].append(run(obs_from(B, mod)))
    # 各段的直流偏置不同 (姿势 / 头的偏角), 合并前逐段去均值 —— 只看段内的抖动; 不去均值的话相关系数会被段间差异淹没
    # (12-20 第一次就这么出过错: 合并 σ 0.042、相关 −0.14, 而逐段是 σ 0.003–0.025、相关 0.91–0.99)
    R = {k: np.concatenate([a - a.mean(axis=0) for a in v]) for k, v in res.items()}
    REC = np.concatenate([a - a.mean(axis=0) for a in recs])
    show = [7, 6, 5, 8] + [2, 3, 4, 11, 12, 13]            # 头颈 4 + 左腿 3 + 右腿 3
    print()
    print("① 校验: 原样回放 预测动作 vs 记录动作   (幅度比 = 预测σ/记录σ; 相关; 误差 = rms(预测−记录)/记录σ)")
    print("  %-14s %8s | %8s %8s %8s" % ("关节", "记录σ", "幅度比", "相关", "误差"))
    for j in show:
        a, c, e = stats(R["原样回放"], REC, j)
        print("  %-14s %8.4f | %8.2f %8.2f %8.2f%s" % (PN[j], REC[:, j].std(), a, c, e, "  ← 头" if j in HEAD else ""))

    # ---------- ② 消融 ----------
    print()
    print("② 消融: 把一路输入换掉后, 预测动作的抖动 (相对原样回放: σ 比; 与原样的差 rms/σ; 与记录的相关)")
    hdr = "  %-20s" % "变体"
    for j in show:
        hdr += " | %s" % PN[j]
    print(hdr)
    for name in variants:
        line = "  %-20s" % name
        for j in show:
            p0, p = R["原样回放"][:, j], R[name][:, j]
            s0 = p0.std()
            ratio = p.std() / s0 if s0 > 0 else float("nan")
            diff = np.sqrt(np.mean((p - p0) ** 2)) / s0 if s0 > 0 else float("nan")
            c = np.corrcoef(p, REC[:, j])[0, 1] if p.std() > 0 else float("nan")
            line += " | %.2f/%.2f/%+.2f" % (ratio, diff, c)
        print(line)
    print("  (每格 = σ比 / 与原样的差 / 与记录的相关)")

    # ---------- ⑥ 只看 5–7 Hz 频带 (头抖所在): 每段各自去均值、带通后再比 ----------
    # 总 σ 里混着慢漂移和别的频率, 会把“带内纹波还剩多少”冲淡; 这里只回答这一个问题
    def bp(x, lo=5.0, hi=7.0):
        X = np.fft.rfft(x - x.mean(axis=0), axis=0)
        f = np.fft.rfftfreq(len(x), 0.02)
        X[(f < lo) | (f > hi)] = 0
        return np.fft.irfft(X, n=len(x), axis=0)

    RB = {k: np.concatenate([bp(a) for a in v]) for k, v in res.items()}
    RECB = np.concatenate([bp(a) for a in recs])
    print()
    print("⑥ 只看 5–7 Hz 频带: 各变体预测动作的带内 σ / 记录动作的带内 σ, 以及带内相关")
    print("  %-22s" % "变体" + "".join(" | %-22s" % PN[j] for j in [7, 6, 5, 8, 2, 3, 4, 12, 13]))
    for name in variants:
        line = "  %-22s" % name
        for j in [7, 6, 5, 8, 2, 3, 4, 12, 13]:
            p, r = RB[name][:, j], RECB[:, j]
            ratio = p.std() / r.std() if r.std() > 0 else float("nan")
            c = float(np.corrcoef(p, r)[0, 1]) if p.std() > 0 and r.std() > 0 else float("nan")
            line += " | %5.2f  相关 %+.2f   " % (ratio, c)
        print(line)
    print("  记录动作的带内 σ: " + "  ".join("%s %.4f" % (PN[j], RECB[:, j].std()) for j in [7, 6, 5, 8, 2, 3, 4, 12, 13]))

    # ---------- ③ 记录的头动作与各输入通道的线性相关 (每段去均值后合并) ----------
    print()
    print("③ 记录的头动作 与 各输入通道 的线性相关 (|r| 最大的前 6 路; 每段去均值)")
    cols, names = [], []
    G = np.concatenate([B["gyro"] for _, B in data])
    Gr = np.concatenate([B["grav"][:, :2] for _, B in data])      # 重力 z 与 x, y 冗余 (单位向量)
    V = np.concatenate([B["vel"] for _, B in data])
    Q = np.concatenate([B["pos"] for _, B in data])
    A = REC
    def dm(a):
        out, k0 = a.copy(), 0
        for s, _ in data:
            n = len(s)
            out[k0:k0 + n] -= out[k0:k0 + n].mean(axis=0)
            k0 += n
        return out
    G, Gr, V, Q, A = dm(G), dm(Gr), dm(V), dm(Q), dm(A)
    X = np.concatenate([G, Gr, V, Q], axis=1)
    nm = ["gyro x", "gyro y", "gyro z", "grav x", "grav y"] + ["v " + PN[j] for j in range(14)] + ["q " + PN[j] for j in range(14)]
    for j in [7, 6, 5]:
        r = np.array([abs(np.corrcoef(X[:, k], A[:, j])[0, 1]) if X[:, k].std() > 0 else 0 for k in range(X.shape[1])])
        top = np.argsort(-r)[:6]
        print("  动作[%s]: " % PN[j] + ", ".join("%s %+.2f" % (nm[k], np.corrcoef(X[:, k], A[:, j])[0, 1]) for k in top))
    # ---------- ④ 输入通道自己的抖动量 (静站段内, 去掉段均值) ----------
    print()
    print("④ 静站时各输入通道自己的波动 (段内标准差) 与训练时的噪声范围对照")
    tr = {"gyro x": 0.03, "gyro y": 0.03, "gyro z": 0.03, "grav x": 0.01, "grav y": 0.01}
    for k in range(5):
        print("  %-8s σ %.4f  p2–p98 ±%.4f   训练噪声 ±%s" % (nm[k], X[:, k].std(), (np.percentile(X[:, k], 98) - np.percentile(X[:, k], 2)) / 2, tr[nm[k]]))
    for j in [7, 6, 5, 8, 2, 3, 4, 11, 12, 13]:
        v, qq = X[:, 5 + j], X[:, 19 + j]
        print("  v[%-11s] σ %.4f  |  q[%s] σ %.4f   训练噪声: 速度 ±0.25, 角度 ±0.001" % (PN[j], v.std(), PN[j], qq.std()))
    # ---------- ⑤ 逐段的回放质量 (头的复现是不是在某些段特别好 / 特别差) + 时间对齐检查 ----------
    print()
    print("⑤ 逐段: 记录σ / 回放相关 —— head_yaw, head_pitch, L_hip_pitch; 以及 head_yaw 的最好时间对齐 (记录动作平移 k 帧后与预测的相关)")
    k0 = 0
    for n, (s, _) in enumerate(data):
        m = len(s)
        row = "  段 %2d  %4.1f s " % (n + 1, m * 0.02)
        for j in (7, 6, 2):
            p, r = R["原样回放"][k0:k0 + m, j], REC[k0:k0 + m, j]
            c = np.corrcoef(p, r)[0, 1] if p.std() > 0 and r.std() > 0 else float("nan")
            row += " | %s σ %.3f r %+.2f" % (PN[j][:9], r.std(), c)
        p, r = R["原样回放"][k0:k0 + m, 7], REC[k0:k0 + m, 7]

        def lagcorr(k):
            x, y = (p[:m - k], r[k:]) if k >= 0 else (p[-k:], r[:m + k])
            return float(np.corrcoef(x, y)[0, 1]) if x.std() > 0 and y.std() > 0 else float("nan")
        best = max(((lagcorr(k), k) for k in range(-3, 4)), key=lambda z: (0 if z[0] == z[0] else -9, z[0] if z[0] == z[0] else 0))
        row += " | head_yaw 对齐 %+.2f@%+d 帧" % best
        print(row)
        k0 += m
    return 0


if __name__ == "__main__":
    sys.exit(main())
