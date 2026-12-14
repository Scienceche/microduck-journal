# -*- coding: utf-8 -*-
"""补丁(2026-12-14): sim_obs_decomp.py
  ① 变体扩成 标定网格: 舵机 kp {1.0,1.3,1.6} × 关节速度观测白噪声 {0.25,1.0,2.5,4.0} rad/s (训练噪声 ±0.25)
  ② 增加"真机同口径"统计: 60ms 抽取、30 帧窗(步长 10)、Hann 周期图跨窗平均 → 峰频/占比/显著度 + ACF ρ1..6
     (与 spec_probe.py 真机侧完全相同的算法), 用来和真机黑匣子的数对。
  ③ 增益矩阵分解只对 base / kp1.3 / base_noisefree 三个变体做(要算 ONNX 增益, CPU 较慢)。
"""
from pathlib import Path
p = Path(r"E:\duck_work\decel_fall\sim_obs_decomp.py")
s = p.read_text(encoding="utf-8")
bak = p.with_suffix(".py.bak-grid")
if not bak.exists():
    bak.write_text(s, encoding="utf-8")

old = '''VARIANTS = [
    ("base", dict(), 2.5),
    ("kp1.3", dict(kp=1.3), 2.5),
    ("base_noisefree", dict(), 0.0),
]
'''
new = '''VARIANTS = [
    ("base", dict(), 2.5),
    ("kp1.3", dict(kp=1.3), 2.5),
    ("base_noisefree", dict(), 0.0),
] + [("grid_kp%g_n%g" % (k, n), dict(kp=k), n) for k in (1.0, 1.3, 1.6) for n in (0.25, 1.0, 2.5, 4.0)]
DECOMP = ("base", "kp1.3", "base_noisefree")
REAL60 = {"a_L髋": dict(peak=6.11, share=0.21, prom=5.8, std=0.1965, rho=[-0.34, 0.01, 0.16, -0.2, 0.05, -0.0]),
          "q_L髋": dict(peak=6.11, share=0.17, prom=4.0, std=0.0414, rho=[0.08, 0.07, 0.19, -0.11, 0.07, 0.02]),
          "gx": dict(peak=0.56, share=0.26, prom=11.2, std=0.0475), "gy": dict(std=0.0313)}


def window_stats(OBS, ACT):
    """真机同口径: 60ms 抽取(stride 3), 30 帧窗(步长 10 帧), 每窗去均值+Hann 周期图, 跨窗平均。"""
    S = slice(60, 300)
    X50 = np.concatenate([ACT[S][:, :, [2, 4]], OBS[S][:, :, 6 + 2:6 + 3], OBS[S][:, :, 3:5]], axis=2)   # a_L髋, a_L踝, q_L髋(相对), gx, gy
    X = X50[::3]                                                      # [80, n, 5]
    T = X.shape[0]
    wins = []
    for s0 in range(0, T - 30 + 1, 10):
        wins.append(X[s0:s0 + 30])
    Wn = np.stack(wins)                                               # [w, 30, n, 5]
    w = np.hanning(30)
    f = np.fft.rfftfreq(30, 0.06)
    P = np.zeros((len(f), 5))
    R = np.zeros((6, 5))
    for wi in range(Wn.shape[0]):
        for e in range(Wn.shape[2]):
            x = Wn[wi, :, e, :]
            x = x - x.mean(0, keepdims=True)
            P += np.abs(np.fft.rfft(x * w[:, None], axis=0)) ** 2 / (30 * (w ** 2).sum())
            v = np.maximum((x * x).mean(0), 1e-30)
            for l in range(6):
                R[l] += (x[:-l - 1] * x[l + 1:]).mean(0) / v
    P /= Wn.shape[0] * Wn.shape[2]
    R /= Wn.shape[0] * Wn.shape[2]
    out = {}
    for k, nm in enumerate(("a_L髋", "a_L踝", "q_L髋", "gx", "gy")):
        m = P[:, k]
        i = int(np.argmax(m[1:]) + 1)
        tot = m[1:].sum()
        out[nm] = dict(peak_hz=round(float(f[i]), 2), peak_share=round(float(m[i] / tot), 3) if tot > 0 else 0.0,
                       prominence=round(float(m[i] / max(np.median(m[1:]), 1e-30)), 1),
                       std=round(float(X.reshape(-1, 5)[:, k].std()), 4), rho=[round(float(v), 2) for v in R[:, k]])
    return out


def stat_line(tag, d):
    a, q, g = d["a_L髋"], d["q_L髋"], d["gx"]
    return "%-22s a_L髋 峰 %5.2f 占比 %.2f 显著 %4.1f std %.4f ρ %s | q_L髋 峰 %5.2f 占比 %.2f 显著 %4.1f std %.4f | gx std %.4f" % (
        tag, a["peak_hz"], a["peak_share"], a["prominence"], a["std"], " ".join("%+.2f" % x for x in a["rho"]),
        q["peak_hz"], q["peak_share"], q["prominence"], q["std"], g["std"])
'''
assert s.count(old) == 1
s = s.replace(old, new)

old2 = '''        d = np.load(OUT / (name + ".npz"))
        res[name] = dict(variant=v, noise=noise, **analyze(name, d["obs"].astype(np.float64), d["act"].astype(np.float64)))
        res[name]["secs"] = round(time.time() - t0)
        jf.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print("已写", jf)
'''
new2 = '''        d = np.load(OUT / (name + ".npz"))
        ws = window_stats(d["obs"].astype(np.float64), d["act"].astype(np.float64))
        row = dict(variant=v, noise=noise, window60=ws)
        if name in DECOMP:
            row.update(analyze(name, d["obs"].astype(np.float64), d["act"].astype(np.float64)))
        res[name] = row
        res[name]["secs"] = round(time.time() - t0)
        jf.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
        print("   [60ms/30帧 真机同口径] " + stat_line(name, ws))
    print("\n【真机同口径对照】")
    print(stat_line("真机", REAL60))
    print("已写", jf)
'''
assert s.count(old2) == 1
s = s.replace(old2, new2)
p.write_text(s, encoding="utf-8")
print("patched")
