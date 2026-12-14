#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""诊断 (2026-12-14 10:30, 只读, CPU): 候选 stand 网络在"真机摔的交接帧"上为什么还翻转? 逐个输入分量做反事实。

已有事实 (handover_openloop_cand.json): r17s_500 在没摔的交接上最平静 (抖动 0.14, 翻转 4/96), 但摔的交接仍 6/8 (抖动 0.77);
  把关节速度和陀螺置 0 也不变 (0.78) —— 翻转不是速度类输入带来的。剩下: 关节角轨迹、重力轨迹、自滚的上一拍动作。
做法: 同一批 104 次交接, 同一重建口径 (直接用 handover_openloop_cand 的函数), 只换其中一路输入:
  V0 自滚 (全用记录)                      —— 基准
  V1 速度/陀螺置 0
  V2 关节角固定在第 0 帧 (重力/陀螺仍用记录)   —— 翻转消失 = 是"记录里腿在乱动"引起的
  V3 重力固定在第 0 帧 (关节角/速度仍用记录)   —— 翻转消失 = 是"记录里身子越倾越厉害"引起的
  V4 全部固定在第 0 帧 (静态输入)            —— 静态输入还翻 = 网络自己在做逐帧来回开关 (与输入变化无关)
  V5 全固定 + 第 0 帧上一拍 = 0
另把第一次摔的交接逐帧动作打出来 (腿 5 关节), 看是哪个关节在来回翻。
用法: python openloop_why_flip.py [模型名, 逗号分隔; 默认 deployed(在役),r17s_500]
"""
import sys
from pathlib import Path

import numpy as np

DF = Path(r"E:\duck_work\decel_fall")
sys.path.insert(0, str(DF))
import handover_openloop_cand as hoc  # noqa: E402


def obs_mix(fs, i, k, last, hold_q, hold_g, vel_on, gyro_on):
    """第 k 帧的观测; hold_q / hold_g 为真时关节角 / 重力取第 0 帧。"""
    q_src = fs[i] if hold_q else fs[i + k]
    g_src = fs[i] if hold_g else fs[i + k]
    fr = dict(q_src)
    fr["gx"], fr["gy"] = g_src["gx"], g_src["gy"]
    prev = fs[i + k - 1]
    if hold_q:
        prev = dict(prev, q=q_src["q"])
    gprev = dict(prev, gx=(fs[i - 1] if hold_g else prev)["gx"], gy=(fs[i - 1] if hold_g else prev)["gy"])
    return hoc.obs_at([gprev, fr], 1, last, vel_on, gyro_on)


def run(net, hs, hold_q=False, hold_g=False, vel_on=True, gyro_on=True, zero_last=False):
    out = []
    for h in hs:
        fs, i = h["fs"], h["i"]
        A = np.zeros((hoc.K, 14))
        for k in range(hoc.K):
            last = (np.zeros(14) if zero_last else h["last0"]) if k == 0 else A[k - 1]
            A[k] = net(obs_mix(fs, i, k, last, hold_q, hold_g, vel_on, gyro_on)[None, :])[0]
        d = np.abs(np.diff(A, axis=0))[:, hoc.LEGT]           # d[k] = 第 k+1 帧 - 第 k 帧
        out.append(dict(chat=float(d.mean()), c3=float(d[:3].mean()), c1=float(d[0].mean()), A=A, cls=h["cls"], ev=h["ev"],
                        tf=h["tilt_fwd"], tl=h["tilt_lat"]))
    return out


VARIANTS = [
    ("V0 自滚(全用记录)", {}),
    ("V1 速度/陀螺置0", dict(vel_on=False, gyro_on=False)),
    ("V2 关节角固定第0帧", dict(hold_q=True)),
    ("V3 重力固定第0帧", dict(hold_g=True)),
    ("V4 全固定第0帧", dict(hold_q=True, hold_g=True, vel_on=False, gyro_on=True)),
    ("V5 全固定+上一拍=0", dict(hold_q=True, hold_g=True, vel_on=False, gyro_on=True, zero_last=True)),
]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    names = (sys.argv[1].split(",") if len(sys.argv) > 1 else ["deployed(在役)", "r17s_500"])
    hs = hoc.handovers()
    nf = [h for h in hs if h["cls"] == "减速摔"]
    nn = [h for h in hs if h["cls"] == "没摔"]
    paths = {p.stem: p for p in sorted(hoc.CAND.glob("r17*.onnx"))}
    for name in names:
        path = hoc.DEPLOYED if name.startswith("deployed") else paths[name]
        net = hoc.Net(path)
        print("\n===== %s" % name)
        # 两列口径: "9 帧" = 原口径 (交接后 0.5 s 的平均, 含记录里上代网络自己翻出来的后果); "前 3 帧" ≈ 0.2 s, 记录还没被带偏之前
        print("%-22s | 摔 9帧: 中位 / 均值 / 翻转 | 摔 前3帧: 中位 / 翻转 | 没摔 9帧: 中位 / 翻转 | 没摔 前3帧: 中位 / 翻转" % "反事实")
        base = None
        for vn, kw in VARIANTS:
            r = run(net, hs, **kw)
            if vn.startswith("V0"):
                base = r
            cf = [x["chat"] for x in r if x["cls"] == "减速摔"]
            cn = [x["chat"] for x in r if x["cls"] == "没摔"]
            f3 = [x["c3"] for x in r if x["cls"] == "减速摔"]
            n3 = [x["c3"] for x in r if x["cls"] == "没摔"]
            print("%-22s | %5.2f / %5.2f / %d/8 | %5.2f / %d/8 | %5.2f / %2d/96 | %5.2f / %2d/96" % (
                vn, np.median(cf), np.mean(cf), sum(x > hoc.FLIP for x in cf),
                np.median(f3), sum(x > hoc.FLIP for x in f3),
                np.median(cn), sum(x > hoc.FLIP for x in cn), np.median(n3), sum(x > hoc.FLIP for x in n3)))
        print("  摔的 8 次逐条 (前倾/侧倾/交接帧倾角 + 各反事实抖动):")
        print("    %-20s %6s %6s %6s | %s" % ("事件", "前倾°", "侧倾°", "倾角°", "  ".join(v[0][:2] for v in VARIANTS)))
        for h in nf:
            vals = []
            for vn, kw in VARIANTS:
                r = run(net, [h], **kw)[0]
                vals.append("%4.2f%s" % (r["chat"], "*" if r["chat"] > hoc.FLIP else " "))
            print("    %-20s %6.1f %6.1f %6.1f | %s" % (h["ev"], h["tilt_fwd"], h["tilt_lat"], h["tilt"], "  ".join(vals)))
        # 第一次摔的交接逐帧动作 (腿 5 关节: 左髋俯仰/左膝/左踝/右髋俯仰/右膝)
        r = run(net, [nf[0]], **VARIANTS[0][1])[0]
        print("  逐帧动作 (%s, V0 自滚; 行=帧, 列=左髋俯仰 左膝 左踝 右髋俯仰 右膝):" % nf[0]["ev"])
        for k, row in enumerate(r["A"]):
            print("    %d  %s" % (k, "  ".join("%6.2f" % row[j] for j in hoc.LEGT)))


if __name__ == "__main__":
    main()
