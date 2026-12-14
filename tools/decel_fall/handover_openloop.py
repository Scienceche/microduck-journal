#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""真机交接开环核对 (2026-12-14, 只读, CPU): 把在役 stand 网络喂"真机每一帧重建的观测", 与黑匣子记下的目标比。

为什么要做: 仿真回放里, stand 策略交接后 0.5 s 的目标抖动对"真机摔的"和"真机没摔的"状态都是 Δa 0.5–0.7
  (replay_mirror.log 02:55), 而真机上没摔的交接只有 0.17、摔的 0.85 —— 仿真回放的交接头 0.5 s 对两类状态给出同样的乱抖,
  与真机"139 次平静、11 次翻转"不符。所以"从真机摔的状态出发, 仿真里也不摔"这个否定结论要打折扣。
  这里绕开仿真动力学, 只问策略本身: 给它真机那一帧的 (关节角, 关节速度, 重力, 陀螺, 上一拍动作), 它算出来的目标
  是不是黑匣子记的那个? 哪一路输入把输出推向翻转?

黑匣子现状 (v0–v3, 订阅 hz=20, 实测 60–80 ms 一帧; 63 个事件, 全是 12-13 22:05–23:34 的): 每帧只有
  wall/phase/mode/policy/gx/gy/tilt/imu_ok/fallen/q[14]/tg[14]/V_min —— 没记 关节速度 / 陀螺 / 右踝 / 原始动作 / 指令。
重建口径:
  关节角   q wire 序 → 训练序 (嘴在 wire 9, 训练序 9 是右髋偏航; 训练序 13 = 右踝, 没记 → mirror = -左踝)
  关节速度 Δq/帧间隔: backward = (q[k]-q[k-1])/dt; central = (q[k+1]-q[k-1])/(2dt) (离线核对才用得上后一帧); zero
  重力     (gx, gy, -sqrt(1-gx²-gy²))  —— 与 real_state_replay.py 同一口径
  陀螺     g_b = Rᵀ(0,0,-1) → dg_b/dt = -ω × g_b → g_z≈-1 时 ωx≈d(gy)/dt, ωy≈d(gx)/dt (偏航角速度未知, 取 0); 或全 0
  上一拍动作 记录反馈: k=0 用 walk 最后一拍的原始输出; k≥1 用上一帧记下的 stand 原始输出
            原始动作 = (tg-HOME)·V/7.4 —— 两个契约都是 action_scale 1.0、action_filter 关闭、上一拍动作 = 网络原始输出;
            电压适配 scale_mult = 7.4/clamp(V,6,9.5) (robotd/src/main.rs:3705)
  指令     全 0 (twist 回中; 头/身姿指令没记, 按训练口径 0)
对照 (判据先校准): 交接后 ≥1.5 s 的平静站立段 —— 重建口径若连平静站立都复现不了, 交接处的结论就不成立。
输出 handover_openloop.json / .txt。不占 GPU (onnxruntime CPU)。
"""
import gzip
import hashlib
import json
import sys
from pathlib import Path

import numpy as np

RAW = Path(r"E:\duck_work\decel_fall\raw")
OUT = Path(r"E:\duck_work\decel_fall")
STAND = Path(r"E:\duck_work\pkg_build\models\38342156636d037d3a6023debea4f0f5e12884ab587fa5c33757014464be0cba\policy.onnx")
HOME_S = np.array([0, -0.0873, -0.3350, -0.0049, 0.3315, 0.3491, 0.3491, 0, 0, 0, 0.0873, 0.3350, 0.0049, -0.3315])
HOME_W = np.array([0, -0.0873, -0.4579, -0.0049, 0.453, 0.3491, 0.3491, 0, 0, 0, 0.0873, 0.4579, 0.0049, -0.453])
# wire 序的 HOME (黑匣子 q/tg 是 wire 序: 嘴在 9, 右腿四个关节在 10..13 = 训练序 9..12, 右踝没记)
HOME_W_WIRE = HOME_W[[0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 9, 10, 11, 12]]
HOME_S_WIRE = HOME_S[[0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 9, 10, 11, 12]]
BB2TR = {0: 0, 1: 1, 2: 2, 3: 3, 4: 4, 5: 5, 6: 6, 7: 7, 8: 8, 10: 9, 11: 10, 12: 11, 13: 12}   # wire → 训练序
LEGT = [2, 3, 4, 11, 12]        # 训练序: 左髋俯仰/左膝/左踝/右髋俯仰/右膝 (右踝 13 没记, 不评)
SKILLS = ("roulad", "kick", "ground", "sit", "pick", "spin", "swizzle", "crouch")
NOMINAL_V = 7.4
K = 9                           # 交接后 9 帧 ≈ 0.5 s


def vfac(v):
    """电压适配的倒数: 原始动作 = (tg - HOME) · vfac."""
    v = NOMINAL_V if not v else float(v)
    return min(max(v, 6.0), 9.5) / NOMINAL_V


def w2t(x14):
    """wire 序 14 维 → 训练序 14 维 (输入已减过各自的 HOME)。训练序 13 = 右踝没记, 取 -左踝。"""
    t = np.zeros(14)
    for b, s in BB2TR.items():
        t[s] = x14[b]
    t[13] = -x14[4]
    return t


class Net:
    def __init__(self, path):
        import onnxruntime as ort
        so = ort.SessionOptions()
        so.intra_op_num_threads = 2
        self.s = ort.InferenceSession(str(path), so, providers=["CPUExecutionProvider"])
        self.name = self.s.get_inputs()[0].name

    def __call__(self, obs):
        return self.s.run(None, {self.name: np.asarray(obs, dtype=np.float32)})[0]


def load():
    evs = []
    for p in sorted(RAW.glob("ev_*.json.gz")):
        fs = json.loads(gzip.open(p, "rb").read().decode("utf-8"))["frames"]
        evs.append((p.name[3:22], fs))
    return evs


def frame_ok(f):
    q, tg = f.get("q"), f.get("tg")
    return bool(q) and len(q) >= 14 and bool(tg) and len(tg) >= 14 and f.get("gx") is not None and f.get("gy") is not None


def block(fs, m0, m1):
    """取帧 m0..m1 (含) 的原始量; 任何一帧缺字段就返回 None。"""
    if m0 < 0 or m1 >= len(fs):
        return None
    B = {}
    for m in range(m0, m1 + 1):
        f = fs[m]
        if not frame_ok(f):
            return None
        B[m] = dict(q=np.array(f["q"], dtype=np.float64), tg=np.array(f["tg"], dtype=np.float64), gx=f["gx"], gy=f["gy"],
                    v=vfac(f.get("V_min")), wall=f.get("wall"), tilt=f.get("tilt"), policy=str(f.get("policy") or ""))
    return B


def dts(B, m, span=1):
    """帧 m-span → m+span 的时间; 超出合理范围就按 0.06·span。"""
    if (m - span) not in B or (m + span) not in B:
        return 0.06 * span
    lo, hi = B[m - span].get("wall"), B[m + span].get("wall")
    dt = (hi - lo) if (lo and hi) else 0.06 * span
    return dt if 0.03 * span < dt < 0.2 * span else 0.06 * span


def inputs(B, m, vel_kind, gyro_on, last):
    """帧 m 的观测 (训练序 61 维)。last = 上一拍动作 (训练序)。"""
    q_rel = w2t(B[m]["q"]) - HOME_S
    if vel_kind == "zero":
        qd = np.zeros(14)
    elif vel_kind == "backward":
        qd = (B[m]["q"] - B[m - 1]["q"]) / dts(B, m, 1)
    else:
        qd = (B[m + 1]["q"] - B[m - 1]["q"]) / dts(B, m, 2)
    gx, gy = B[m]["gx"], B[m]["gy"]
    g = np.array([gx, gy, -np.sqrt(max(1e-6, 1.0 - gx * gx - gy * gy))])
    om = np.zeros(3)
    if gyro_on:
        if vel_kind == "central":                       # 陀螺与速度用同一种差分, 保持口径一致
            dx = (B[m + 1]["gx"] - B[m - 1]["gx"]) / dts(B, m, 2)
            dy = (B[m + 1]["gy"] - B[m - 1]["gy"]) / dts(B, m, 2)
        else:
            dx = (gx - B[m - 1]["gx"]) / dts(B, m, 1)
            dy = (gy - B[m - 1]["gy"]) / dts(B, m, 1)
        om = np.array([dy, dx, 0.0])
    o = np.zeros(61)
    o[0:3], o[3:6], o[6:20], o[20:34], o[34:48] = om, g, q_rel, w2t(qd), last
    return o


def classify(fs, i):
    for k in range(20):
        if i + k >= len(fs):
            break
        pol = str(fs[i + k].get("policy") or "")
        if any(s in pol for s in SKILLS):
            return "技能"
        t = fs[i + k].get("tilt")
        if t is not None and t > 45:
            return "减速摔"
    return "没摔"


def handovers(net, evs, vel_kind, gyro_on, fb="rec"):
    """每次 walk→stand 交接: 逐帧预测 P[K,14] 与记录 R[K,14] (训练序原始动作)。fb: rec = 上一拍用记录值; self = 用模型自己上一帧的输出。"""
    rows = []
    for name, fs in evs:
        for i in range(2, len(fs) - K - 3):
            if fs[i].get("policy") != "stand" or fs[i - 1].get("policy") != "walk":
                continue
            B = block(fs, i - 2, i + K + 1)
            if B is None or "fallen" in B[i]["policy"]:
                continue
            P = np.zeros((K, 14))
            R = np.zeros((K, 14))
            for k in range(K):
                m = i + k
                if fb == "self" and k > 0:
                    last = P[k - 1]
                elif k == 0:
                    last = w2t((B[i - 1]["tg"] - HOME_W_WIRE) * B[i - 1]["v"])
                else:
                    last = w2t((B[m - 1]["tg"] - HOME_S_WIRE) * B[m - 1]["v"])
                P[k] = net(inputs(B, m, vel_kind, gyro_on, last)[None, :])[0]
                R[k] = w2t((B[m]["tg"] - HOME_S_WIRE) * B[m]["v"])
            rows.append(dict(ev=name, i=i, cls=classify(fs, i), P=P, R=R, tilt=B[i]["tilt"],
                             last0=w2t((B[i - 1]["tg"] - HOME_W_WIRE) * B[i - 1]["v"]), B0=(fs, i)))
    return rows


def calm_frames(net, evs, vel_kind, gyro_on):
    """对照: 同一段里交接后 ≥25 帧 (≥1.5 s) 且一直是 stand 的帧, 上一拍动作 = 上一帧记录值。"""
    out = []
    for name, fs in evs:
        run = 0
        for m in range(len(fs) - 2):
            pol = str(fs[m].get("policy") or "")
            run = run + 1 if pol == "stand" else 0
            if pol != "stand" or run < 26 or not frame_ok(fs[m - 1]) or not frame_ok(fs[m + 1]):
                continue
            B = block(fs, m - 1, m + 1)
            if B is None:
                continue
            last = w2t((B[m - 1]["tg"] - HOME_S_WIRE) * B[m - 1]["v"])
            p = net(inputs(B, m, vel_kind, gyro_on, last)[None, :])[0]
            r = w2t((B[m]["tg"] - HOME_S_WIRE) * B[m]["v"])
            out.append((p, r))
    return out


def med(x):
    x = np.asarray(x, dtype=np.float64)
    return float(np.median(x)) if len(x) else float("nan")


def report(tag, rows, calm):
    d = dict(calm_n=len(calm), calm_err=med([np.abs(p - r)[LEGT].mean() for p, r in calm]),
             calm_amp=med([np.abs(r)[LEGT].mean() for p, r in calm]))
    print("\n===== %s   交接 %d 次; 平静站立对照 %d 帧: 腿 |预测-记录| 中位 %.3f rad (记录动作幅度中位 %.3f)" % (
        tag, len(rows), len(calm), d["calm_err"], d["calm_amp"]))
    for c in ("减速摔", "没摔"):
        rs = [r for r in rows if r["cls"] == c]
        if not rs:
            continue
        e0 = med([np.abs(r["P"][0] - r["R"][0])[LEGT].mean() for r in rs])
        e9 = med([np.abs(r["P"] - r["R"])[:, LEGT].mean() for r in rs])
        mr = med([np.abs(r["R"][0])[LEGT].max() for r in rs])
        mp = med([np.abs(r["P"][0])[LEGT].max() for r in rs])
        cr = med([np.abs(np.diff(r["R"], axis=0))[:, LEGT].mean() for r in rs])
        cp = med([np.abs(np.diff(r["P"], axis=0))[:, LEGT].mean() for r in rs])
        print("  [%s n=%d] 第0帧: |误差| %.3f  记录腿|a|max %.3f  预测腿|a|max %.3f | 9帧: |误差| %.3f  记录抖动 %.3f  预测抖动 %.3f" % (
            c, len(rs), e0, mr, mp, e9, cr, cp))
        d[c] = dict(n=len(rs), e0=e0, max_rec0=mr, max_pred0=mp, e9=e9, chat_rec=cr, chat_pred=cp)
    return d


def ablation(net, rows, vel_kind, gyro_on):
    """第0帧各路输入的贡献: 把某一路换掉, 预测的第0帧腿动作变多少 (相对完整重建)。"""
    out = {}
    for c in ("减速摔", "没摔"):
        acc = {"上一拍动作→0": [], "关节速度→0": [], "陀螺→0": [], "重力→(0,0,-1)": []}
        for r in rows:
            if r["cls"] != c:
                continue
            fs, i = r["B0"]
            B = block(fs, i - 2, i + 2)
            full = inputs(B, i, vel_kind, gyro_on, r["last0"])
            base = net(full[None, :])[0][LEGT]
            for name, o in (("上一拍动作→0", None), ("关节速度→0", None), ("陀螺→0", None), ("重力→(0,0,-1)", None)):
                o = full.copy()
                if name == "上一拍动作→0":
                    o[34:48] = 0.0
                elif name == "关节速度→0":
                    o[20:34] = 0.0
                elif name == "陀螺→0":
                    o[0:3] = 0.0
                else:
                    o[3:6] = (0.0, 0.0, -1.0)
                acc[name].append(float(np.abs(net(o[None, :])[0][LEGT] - base).mean()))
        out[c] = {k: med(v) for k, v in acc.items()}
    return out


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    sha = hashlib.sha256(STAND.read_bytes()).hexdigest()
    assert sha == STAND.parent.name, "在役 stand ONNX 哈希与部署目录名不一致"
    net = Net(STAND)
    evs = load()
    print("在役 stand ONNX sha256 %s… (与部署目录名一致); 事件 %d 个" % (sha[:16], len(evs)))
    res = {}
    for vel_kind in ("backward", "central", "zero"):
        for gyro_on in (True, False):
            tag = "速度=%s 陀螺=%s" % (vel_kind, "重力导数" if gyro_on else "0")
            res[tag] = report(tag, handovers(net, evs, vel_kind, gyro_on), calm_frames(net, evs, vel_kind, gyro_on))

    # 口径定下来之后 (取平静站立对照误差最小的一档) 看细节
    best = min(res, key=lambda t: res[t]["calm_err"])
    vel_kind = "central" if "central" in best else ("backward" if "backward" in best else "zero")
    gyro_on = "重力导数" in best
    rows = handovers(net, evs, vel_kind, gyro_on)
    self_rows = handovers(net, evs, vel_kind, gyro_on, fb="self")
    print("\n===== 取 '%s' 看细节" % best)
    print("  第0帧各路输入的贡献 (换掉后预测腿动作的平均变化, 中位 rad):")
    for c, d in ablation(net, rows, vel_kind, gyro_on).items():
        print("    [%s] %s" % (c, "  ".join("%s %.3f" % kv for kv in d.items())))
    print("  上一拍动作改用模型自己的输出 (自滚, 关节角仍用真机):")
    for c in ("减速摔", "没摔"):
        a = [r for r in rows if r["cls"] == c]
        b = [r for r in self_rows if r["cls"] == c]
        print("    [%s n=%d] 9帧腿|误差| 记录反馈 %.3f → 自滚 %.3f; 预测抖动 %.3f → %.3f (记录 %.3f)" % (
            c, len(a), med([np.abs(r["P"] - r["R"])[:, LEGT].mean() for r in a]), med([np.abs(r["P"] - r["R"])[:, LEGT].mean() for r in b]),
            med([np.abs(np.diff(r["P"], axis=0))[:, LEGT].mean() for r in a]), med([np.abs(np.diff(r["P"], axis=0))[:, LEGT].mean() for r in b]),
            med([np.abs(np.diff(r["R"], axis=0))[:, LEGT].mean() for r in a])))
    print("  减速摔逐次: 9 帧的 右膝(训练序12) 记录 / 预测;  左髋俯仰(2) 记录 / 预测")
    for r in rows:
        if r["cls"] != "减速摔":
            continue
        print("    %s 倾角%.1f° last0腿 %s" % (r["ev"], r["tilt"] or 0, np.round(np.abs(r["last0"][LEGT]), 2)))
        print("      右膝 R %s" % np.round(r["R"][:, 12], 2))
        print("          P %s" % np.round(r["P"][:, 12], 2))
        print("      左髋 R %s" % np.round(r["R"][:, 2], 2))
        print("          P %s" % np.round(r["P"][:, 2], 2))
    (OUT / "handover_openloop.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
