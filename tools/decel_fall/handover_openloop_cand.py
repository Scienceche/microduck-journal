#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""候选策略 × 真机交接帧 开环测试 (2026-12-14, 只读, CPU)。接 handover_openloop.py。

handover_openloop.py 的结论: 用黑匣子重建观测喂在役 stand 网络, 平静站立段 预测-记录 误差中位 0.010 rad (动作幅度 0.027) ——
  重建口径成立; 真机摔的交接, 模型同样输出 ±0.5–1.5 rad 的逐帧翻转 (预测抖动 0.9–1.0, 记录 0.93); 没摔的交接同样平静
  (预测 0.19–0.20, 记录 0.20)。即"翻转"是策略对"交接那一刻输入"的反应, 不依赖仿真动力学。
本脚本把同一批真机输入喂给各候选: 谁在"让在役件翻转的真机状态"上也翻转, 谁平静。这是唯一一个用真机输入做的候选对照,
  不经过仿真 —— 仿真链路测试复现不了真机的摔 (§8.9), 这个能复现"在役件会翻转"。
口径:
  逐次交接去重 (同一拍出现在多个事件文件里, 按 wall 时间戳去重); 交接帧倾角 ≥45° 的 (已经倒了) 不计。
  每帧观测 = 真机关节角 + 重力; 关节速度/陀螺用重建值 (backward 差分); 上一拍动作 第0帧 = walk 最后一拍原始输出,
  之后 = 候选自己上一帧的输出 (自滚; 关节角仍用真机记录值 —— 所以这是"对同一输入的反应", 不是闭环预测)。
  指标 (腿部 5 关节: 左髋俯仰/左膝/左踝/右髋俯仰/右膝): a0 = 第0帧 |动作| 最大; 抖动 = 9 帧 (≈0.5 s) 内相邻帧 |Δa| 均值;
  翻转 = 抖动 > 0.5 (在役件: 没摔 ≈0.16–0.20, 摔 ≈0.8–0.93)。
  另跑 "第0帧上一拍动作置 0" 的反事实 (对应固件"切网络时清上一拍动作")。
输出 handover_openloop_cand.json / .txt。
"""
import gzip
import json
import sys
from pathlib import Path

import numpy as np

RAW = Path(r"E:\duck_work\decel_fall\raw")
OUT = Path(r"E:\duck_work\decel_fall")
CAND = OUT / "cand"
DEPLOYED = Path(r"E:\duck_work\pkg_build\models\38342156636d037d3a6023debea4f0f5e12884ab587fa5c33757014464be0cba\policy.onnx")
HOME_S = np.array([0, -0.0873, -0.3350, -0.0049, 0.3315, 0.3491, 0.3491, 0, 0, 0, 0.0873, 0.3350, 0.0049, -0.3315])
HOME_W = np.array([0, -0.0873, -0.4579, -0.0049, 0.453, 0.3491, 0.3491, 0, 0, 0, 0.0873, 0.4579, 0.0049, -0.453])
HOME_W_WIRE = HOME_W[[0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 9, 10, 11, 12]]      # 黑匣子 wire 序: 嘴在 9, 右腿在 10..13 = 训练序 9..12
HOME_S_WIRE = HOME_S[[0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 9, 10, 11, 12]]
LEGT = [2, 3, 4, 11, 12]
SKILLS = ("roulad", "kick", "ground", "sit", "pick", "spin", "swizzle", "crouch")
NOMINAL_V, K = 7.4, 9
FLIP = 0.5


def vfac(v):
    v = NOMINAL_V if not v else float(v)
    return min(max(v, 6.0), 9.5) / NOMINAL_V


def w2t(x14):
    t = np.zeros(14)
    t[0:9], t[9:13], t[13] = x14[0:9], x14[10:14], -x14[4]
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


def ok(f):
    q, tg = f.get("q"), f.get("tg")
    return bool(q) and len(q) >= 14 and bool(tg) and len(tg) >= 14 and f.get("gx") is not None and f.get("gy") is not None


def dt(fs, m):
    d = (fs[m]["wall"] - fs[m - 1]["wall"]) if (fs[m].get("wall") and fs[m - 1].get("wall")) else 0.06
    return d if 0.03 < d < 0.2 else 0.06


def obs_at(fs, m, last, vel_on=True, gyro_on=True):
    q, qp = np.array(fs[m]["q"]), np.array(fs[m - 1]["q"])
    qd = (q - qp) / dt(fs, m) if vel_on else np.zeros(14)
    gx, gy = fs[m]["gx"], fs[m]["gy"]
    g = np.array([gx, gy, -np.sqrt(max(1e-6, 1.0 - gx * gx - gy * gy))])
    om = np.zeros(3)
    if gyro_on:
        d = dt(fs, m)
        om = np.array([(gy - fs[m - 1]["gy"]) / d, (gx - fs[m - 1]["gx"]) / d, 0.0])
    o = np.zeros(61)
    o[0:3], o[3:6], o[6:20], o[20:34], o[34:48] = om, g, w2t(q) - HOME_S, w2t(qd), last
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


def handovers():
    """去重后的 walk→stand 交接: 每次保留 (事件名, 帧号, 类别, 倾角, 第0帧上一拍动作)。"""
    seen, hs = set(), []
    for p in sorted(RAW.glob("ev_*.json.gz")):
        fs = json.loads(gzip.open(p, "rb").read().decode("utf-8"))["frames"]
        for i in range(2, len(fs) - K - 3):
            if fs[i].get("policy") != "stand" or fs[i - 1].get("policy") != "walk":
                continue
            if not all(ok(fs[m]) for m in range(i - 1, i + K)):
                continue
            if "fallen" in str(fs[i].get("policy") or ""):
                continue
            key = round(fs[i].get("wall") or -1.0, 2)
            if key in seen:
                continue
            seen.add(key)
            tilt = fs[i].get("tilt")
            cls = classify(fs, i)
            if cls == "技能" or (tilt is not None and tilt >= 45):
                continue
            last0 = w2t((np.array(fs[i - 1]["tg"]) - HOME_W_WIRE) * vfac(fs[i - 1].get("V_min")))
            hs.append(dict(ev=p.name[3:22], i=i, cls=cls, tilt=tilt, last0=last0, fs=fs,
                           tilt_fwd=float(np.degrees(np.arcsin(np.clip(fs[i]["gx"], -1, 1)))),
                           tilt_lat=float(np.degrees(np.arcsin(np.clip(fs[i]["gy"], -1, 1))))))
    return hs


def run(net, hs, zero_last=False, vel_on=True, gyro_on=True):
    out = []
    for h in hs:
        fs, i = h["fs"], h["i"]
        A = np.zeros((K, 14))
        for k in range(K):
            last = (np.zeros(14) if zero_last else h["last0"]) if k == 0 else A[k - 1]
            A[k] = net(obs_at(fs, i + k, last, vel_on, gyro_on)[None, :])[0]
        out.append(dict(a0=float(np.abs(A[0])[LEGT].max()), chat=float(np.abs(np.diff(A, axis=0))[:, LEGT].mean()),
                        amax=float(np.abs(A)[0:, LEGT].max()), cls=h["cls"]))
    return out


def med(x):
    return float(np.median(x)) if len(x) else float("nan")


def line(name, r):
    d = []
    for c in ("减速摔", "没摔"):
        rs = [x for x in r if x["cls"] == c]
        if rs:
            d.append("%s n=%d: 第0帧|a|max %.2f  抖动 %.2f  翻转 %d/%d (%.0f%%)  9帧|a|max中位 %.2f" % (
                c, len(rs), med([x["a0"] for x in rs]), med([x["chat"] for x in rs]), sum(x["chat"] > FLIP for x in rs), len(rs),
                100.0 * sum(x["chat"] > FLIP for x in rs) / len(rs), med([x["amax"] for x in rs])))
    print("  %-30s | %s" % (name, "  ‖  ".join(d)))


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    hs = handovers()
    nf = [h for h in hs if h["cls"] == "减速摔"]
    nn = [h for h in hs if h["cls"] == "没摔"]
    print("去重后的 walk→stand 交接 %d 次: 减速摔 %d / 没摔 %d (技能前交接、交接帧已倾≥45° 的不计)" % (len(hs), len(nf), len(nn)))
    for c, grp in (("减速摔", nf), ("没摔", nn)):
        print("  [%s] 交接帧 前倾(gx) 中位 %.1f°  侧倾(gy) 中位 %.1f°  |gy| 中位 %.1f°; 第0帧上一拍动作腿最大 中位 %.2f" % (
            c, med([h["tilt_fwd"] for h in grp]), med([h["tilt_lat"] for h in grp]), med([abs(h["tilt_lat"]) for h in grp]),
            med([np.abs(h["last0"][LEGT]).max() for h in grp])))
    print("  减速摔逐次: 事件  倾角  前倾  侧倾  上一拍动作腿最大")
    for h in nf:
        print("    %s  %5.1f°  前倾 %5.1f°  侧倾 %5.1f°  last0 %.2f" % (h["ev"], h["tilt"], h["tilt_fwd"], h["tilt_lat"], np.abs(h["last0"][LEGT]).max()))
    models = [("deployed(在役)", DEPLOYED)] + [(p.stem, p) for p in sorted(CAND.glob("r17*.onnx")) if "selfcheck" not in p.name]
    res = {}
    for name, path in models:
        net = Net(path)
        print("\n===== %s" % name)
        r = run(net, hs)
        line("自滚 (上一拍=自己上一帧)", r)
        z = run(net, hs, zero_last=True)
        line("反事实: 第0帧上一拍=0", z)
        r0 = run(net, hs, vel_on=False, gyro_on=False)
        line("稳健性: 速度/陀螺置 0", r0)
        res[name] = {c: dict(n=len([x for x in r if x["cls"] == c]), a0=med([x["a0"] for x in r if x["cls"] == c]), amax=med([x["amax"] for x in r if x["cls"] == c]),
                             chat=med([x["chat"] for x in r if x["cls"] == c]), flip=int(sum(x["chat"] > FLIP for x in r if x["cls"] == c)),
                             chat_zerolast=med([x["chat"] for x in z if x["cls"] == c]),
                             flip_zerolast=int(sum(x["chat"] > FLIP for x in z if x["cls"] == c)),
                             chat_novel=med([x["chat"] for x in r0 if x["cls"] == c]))
                     for c in ("减速摔", "没摔")}
    (OUT / "handover_openloop_cand.json").write_text(json.dumps(dict(
        timestamp=__import__("time").strftime("%Y-%m-%d %H:%M:%S"), flip_threshold=FLIP,
        handovers=[dict(ev=h["ev"], cls=h["cls"], tilt=h["tilt"], tilt_fwd=h["tilt_fwd"], tilt_lat=h["tilt_lat"]) for h in hs],
        models={k: v for k, v in res.items()}), ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
