#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""补丁 (2026-12-22, 幂等): mocap_compare.py 求速度改成“局部直线拟合取斜率” (vel_lin), 不再“平滑后差分”。
为什么: ① 差分在序列两头 / 丢帧边缘只剩一步可差 (33 ms), 噪声放大十几倍 —— 自测比对图末尾两条速度曲线一起翘到 0.16 / 0.23 m/s (真值 0.105 / 0.15);
      ② 先平滑再差分时, 丢帧边缘的线性拟合要外推, 把晃动同步的深度噪声放大到 ±10 mm, 末尾 0.3 s 假速度 +0.05 m/s。
      直接对原始位置拟合斜率: 对匀速无偏, 两头 / 丢帧边缘自动变成单边拟合 (仍用满 --dt 的跨度)。位置平滑只留给画图、位置差、抖动统计。
备份: mocap_compare.py.bak-1222-vellin
用法: python decel_fall\patch_compare_1222g.py"""
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TARGET = HERE / "mocap_compare.py"

OLD_SPEED = '''def speed(t, p, dt):
    """在时刻 t 上的速度模长 (m/s): 用前后各 dt 秒的位置差分; 端点单边。"""
    v = np.full(len(t), np.nan)
    for i in range(len(t)):
        lo = np.searchsorted(t, t[i] - dt, side="left")
        hi = np.searchsorted(t, t[i] + dt, side="right") - 1
        if hi <= lo:
            continue
        if hi == i and i > 0:
            lo, hi = i - 1, i
        elif lo == i and i + 1 < len(t):
            lo, hi = i, i + 1
        v[i] = np.linalg.norm(p[hi] - p[lo]) / (t[hi] - t[lo])
    return v
'''

NEW_SPEED = '''def vel_lin(t, x, win):
    """逐时刻的速度向量 (单位 / 秒): 对前后各 win 秒里的样本做最小二乘直线拟合, 取斜率。
    为什么不“先平滑再差分”: 差分在序列两头 / 丢帧边缘只剩一步可差 (33 ms), 噪声放大十几倍; 平滑在这些地方要外推, 也放大噪声。
    直接拟合斜率对匀速无偏, 两头 / 丢帧边缘自动变成单边拟合 (仍用满 win 的跨度)。
    位置为 NaN 的样本不进窗口; 自己是 NaN 或窗口里不足 3 个有效样本 → 输出 NaN。"""
    t = np.asarray(t, dtype=np.float64)
    x = np.asarray(x, dtype=np.float64)
    out = np.full(x.shape, np.nan)
    ok = np.isfinite(x).all(axis=1)
    j0 = j1 = 0
    for i in range(len(t)):
        while t[i] - t[j0] > win:
            j0 += 1
        while j1 + 1 < len(t) and t[j1 + 1] - t[i] <= win:
            j1 += 1
        idx = np.flatnonzero(ok[j0:j1 + 1]) + j0
        if len(idx) < 3 or not ok[i]:
            continue
        tw = t[idx]
        tc = tw - tw.mean()
        den = float(tc @ tc)
        if den <= 0.0:
            continue
        out[i] = (tc @ (x[idx] - x[idx].mean(axis=0))) / den
    return out


def speed(t, p, dt):
    """速度模长 (m/s) = vel_lin 的模长。"""
    return np.linalg.norm(vel_lin(t, p, dt), axis=1)
'''

REPL = [
    (OLD_SPEED, NEW_SPEED),
    ("    # 动捕: 只留检到的帧; 位置平滑后求速度\n", "    # 动捕: 只留检到的帧; 速度直接在原始位置上拟合 (平滑只给画图 / 位置差 / 抖动统计用)\n"),
    ("    ms = smooth_lin(mt, mxy, a.smooth)\n    mv = speed(mt, ms, a.dt)\n", "    ms = smooth_lin(mt, mxy, a.smooth)\n    mv = speed(mt, mxy, a.dt)\n"),
    ("    mm = np.array([np.interp(tg, mt, ms[:, 0]), np.interp(tg, mt, ms[:, 1])]).T            # 动捕 (已平滑)\n",
     "    mm = np.array([np.interp(tg, mt, ms[:, 0]), np.interp(tg, mt, ms[:, 1])]).T            # 动捕 (已平滑, 画图 / 位置差用)\n"
     "    mraw = np.array([np.interp(tg, mt, mxy[:, 0]), np.interp(tg, mt, mxy[:, 1])]).T       # 动捕原始位置 (求速度用)\n"),
    ("    # 路程 = 速度 × 时间格累加。不逐格累加位移: 位置只要有毫米级噪声, 逐格累加就把噪声全算成路程 (30 Hz 下 1 mm 噪声 ≈ 30 mm/s 的假路程)\n"
     "    vo, vm = speed(tg, mo, a.dt), speed(tg, mm, a.dt)\n",
     "    # 路程 = 速度 × 时间格累加。不逐格累加位移: 位置只要有毫米级噪声, 逐格累加就把噪声全算成路程 (30 Hz 下 1 mm 噪声 ≈ 30 mm/s 的假路程)\n"
     "    vo, vm = speed(tg, mo, a.dt), speed(tg, mraw, a.dt)\n"),
    ("【动捕噪声】位置先做 --smooth 秒 (默认 0.3) 的滑动平均再求速度 / 路程 (不平滑的话噪声会被累加进路程); 同时报告原始位置的抖动量。\n",
     "【速度 / 噪声】速度 = 前后各 --dt 秒 (默认 0.25) 内位置的局部直线拟合斜率 (对匀速无偏、不累加噪声; 两头 / 丢帧边缘自动单边)。\n"
     "      画轨迹图和算位置差时动捕位置先按 --smooth 秒 (默认 0.3) 做局部直线平滑; 同时报告两边原始位置的抖动量。\n"),
    ("      路程比 = 里程计路程 / 动捕路程 (整段 + 逐秒速度比; 路程 = 速度 × 时间格累加); 朝向: IMU yaw 的变化 vs 动捕 yaw 的变化, 差值的线性项 = IMU 航向漂移 (°/min),\n",
     "      路程比 = 里程计路程 / 动捕路程 (只在动着的时间格上累加; 路程 = 速度 × 时间格) + 逐秒速度比; 朝向: IMU yaw 的变化 vs 动捕 yaw 的变化, 差值的线性项 = IMU 航向漂移 (°/min),\n"),
    ("        [--out <前缀>] [--smooth 0.3]      (有 --offset 时不用 --t0)\n",
     "        [--out <前缀>] [--smooth 0.3] [--dt 0.25] [--dump x.npz]      (有 --offset 时不用 --t0)\n"),
    ("      所以不能逐帧配对, 只能靠波形对齐。相关不到 0.5 就直接报错 (对齐不可信)。\n",
     "      所以不能逐帧配对, 只能靠波形对齐。相关不到 0.5 就直接报错 (对齐不可信); 重叠不到“最长重叠一半”的候选不参与 (只对上一小段时一个起步沿就能凑出高相关)。\n"),
    ('    ap.add_argument("--smooth", type=float, default=0.3, help="动捕位置滑动平均窗口 (秒)")\n',
     '    ap.add_argument("--smooth", type=float, default=0.3, help="画图 / 算位置差时动捕位置的局部直线平滑窗口 (秒)")\n'),
    ('    ap.add_argument("--dt", type=float, default=0.25, help="求速度用的前后间隔 (秒)")\n',
     '    ap.add_argument("--dt", type=float, default=0.25, help="求速度用的局部直线拟合的半窗口 (秒)")\n'),
]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    s = TARGET.read_text(encoding="utf-8")
    b = TARGET.with_name(TARGET.name + ".bak-1222-vellin")
    if "def vel_lin(" in s:
        print("mocap_compare.py: 已经打过, 跳过")
        return 0
    assert s.count(OLD_SPEED) == 1, "旧的 speed 函数体找不到 (被改过?)"
    if not b.exists():
        shutil.copy2(TARGET, b)
        assert b.exists(), "备份没写成"
    for old, new in [(OLD_SPEED, NEW_SPEED)] + REPL:
        if new in s:
            continue
        n = s.count(old)
        assert n == 1, "待替换文本出现 %d 次 (应为 1): %r" % (n, old[:60])
        s = s.replace(old, new)
    TARGET.write_text(s, encoding="utf-8")
    print("mocap_compare.py: 速度改成 vel_lin (%d 处); 备份: %s" % (1 + len(REPL), b.name))
    return 0


if __name__ == "__main__":
    sys.exit(main())
