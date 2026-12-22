#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""里程计 vs ArUco 动捕 比对 (Step 2 的验收工具; 2026-12-22 写; 只读): 同一段行走, 腿部里程计 (bb_odom.py) 和外部动捕 (aruco_track.py) 各算一遍, 对时后放在一起看。
为什么: 里程计的前进量在物理上是下界 (支撑脚向后打滑时鸭子实际走得更远), 它自己分不清“没走出去”和“在打滑”; 只有外部参考能给真值。
      这里只负责把两条轨迹对齐、量差, **不替人下“合格 / 不合格”的结论** —— 判据要等看过几场的分布再定 (守则 §4)。

【对时】视频和黑匣子没有共同的时钟。做法: 给个大概 (--t0 视频第 0 帧的墙钟时间, 或 --offset 视频比里程计第一帧晚多少秒),
      在 ±--search 秒内逐帧 (步长 = 视频一帧) 平移, 取“两条速度曲线相关系数”最大的那个平移。黑匣子时间戳有抖动、事件窗口有洞,
      所以不能逐帧配对, 只能靠波形对齐。相关不到 0.5 就直接报错 (对齐不可信); 重叠不到“最长重叠一半”的候选不参与 (只对上一小段时一个起步沿就能凑出高相关)。
【比什么】(都在“初始朝向系”里: 各自以对上的第一帧为原点、那一帧的朝向为 +x)
      路程比 = 里程计路程 / 动捕路程 (只在动着的时间格上累加; 路程 = 速度 × 时间格) + 逐秒速度比; 朝向: IMU yaw 的变化 vs 动捕 yaw 的变化, 差值的线性项 = IMU 航向漂移 (°/min),
      **只在两边都不转的时间格上拟合** (转的时候对时差几毫秒就是零点几度, 会被当成漂移)。
      位置: 两条轨迹的逐时刻距离 (RMS / 最大 / 终点), 并除以路程做归一。
【速度 / 噪声】速度 = 前后各 --dt 秒 (默认 0.25) 内位置的局部直线拟合斜率 (对匀速无偏、不累加噪声; 两头 / 丢帧边缘自动单边)。
      画轨迹图和算位置差时动捕位置先按 --smooth 秒 (默认 0.3) 做局部直线平滑; 同时报告两边原始位置的抖动量。
【输出】<out>.json (口径、路径、对时结果、全部数字、时间戳) + <out>.png (俯视轨迹 + 速度曲线; 没有 matplotlib 就不出图) + 终端逐秒表
【用法】python decel_fall\mocap_compare.py <odom 目录 (含 odom.npz)> <mocap.csv> --t0 "MM-DD HH:MM:SS" [--search 15] [--from 0 --to 999]
        [--out <前缀>] [--smooth 0.3] [--dt 0.25] [--dump x.npz]      (有 --offset 时不用 --t0)
       训练环境和 aruco_venv 都能跑 (只要 numpy; matplotlib 可选)"""
import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np


def wrap180(a):
    return (np.asarray(a) + 180.0) % 360.0 - 180.0


def rot(deg):
    c, s = np.cos(np.radians(deg)), np.sin(np.radians(deg))
    return np.array([[c, -s], [s, c]])


def smooth_lin(t, x, win):
    """按时间窗口做局部直线拟合, 取拟合值在 t[i] 处的值 (样本不等间隔、窗口偏在一边都行)。win <= 0 原样返回。
    为什么不是窗口平均: 丢帧边缘的窗口只有一边有样本, 对匀速运动的轨迹单边平均会整体滞后 / 超前“半个窗口 × 速度”
    (自测: 0.2 m/s、窗口 0.3 s → 偏 12–15 mm), 插过丢帧段就成了假的减速 + 加速。窗口里不足 3 个样本就原样返回。"""
    if win <= 0 or len(t) < 3:
        return x.copy()
    out = np.array(x, dtype=np.float64, copy=True)
    j0 = j1 = 0
    for i in range(len(t)):
        while t[i] - t[j0] > win / 2:
            j0 += 1
        while j1 + 1 < len(t) and t[j1 + 1] - t[i] <= win / 2:
            j1 += 1
        tw = t[j0:j1 + 1]
        if len(tw) < 3:
            continue
        tc = tw - tw.mean()
        den = float(tc @ tc)
        if den <= 0.0:
            continue
        xs = x[j0:j1 + 1].astype(np.float64)
        b = (tc @ (xs - xs.mean(axis=0))) / den              # 斜率 (每个通道一个)
        out[i] = xs.mean(axis=0) - b * (tw.mean() - t[i])     # 窗口平均时刻的拟合值, 按斜率推回到 t[i]
    return out


def vel_lin(t, x, win):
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


def parse_t(s, year):
    for fmt in ("%m-%d %H:%M:%S.%f", "%H:%M:%S.%f", "%m-%d %H:%M:%S", "%H:%M:%S"):
        try:
            return time.mktime(time.strptime("%d %s" % (year, s), "%Y " + fmt))
        except ValueError:
            pass
    raise SystemExit("时间格式不对: %r" % s)


def load_mocap(p):
    rows = np.genfromtxt(p, delimiter=",", names=True, dtype=None, encoding="utf-8")
    if rows.ndim == 0:
        rows = rows.reshape(1)
    t = rows["t_s"].astype(np.float64)
    ok = rows["ok"].astype(int) > 0
    xy = np.stack([rows["x_m"], rows["y_m"]], axis=1).astype(np.float64)
    yaw = rows["yaw_deg"].astype(np.float64)
    meta = {}
    jp = Path(p).with_suffix(".json")
    if jp.exists():
        meta = json.loads(jp.read_text(encoding="utf-8"))
    return t, ok, xy, yaw, meta


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="里程计 vs ArUco 动捕")
    ap.add_argument("odom")
    ap.add_argument("mocap")
    ap.add_argument("--t0", default=None, help="视频第 0 帧的墙钟时间 (MM-DD HH:MM:SS 或 HH:MM:SS), 只要大概")
    ap.add_argument("--offset", type=float, default=None, help="或者直接给: 视频比里程计第一帧晚多少秒 (可为负)")
    ap.add_argument("--search", type=float, default=15.0, help="在 --t0 / --offset 两侧各搜多少秒")
    ap.add_argument("--from", dest="t_from", type=float, default=None, help="只比视频里这段时间 (秒)")
    ap.add_argument("--to", dest="t_to", type=float, default=None)
    ap.add_argument("--out", default=None, help="输出前缀 (默认 = 动捕 csv 的前缀 + _vs_odom)")
    ap.add_argument("--smooth", type=float, default=0.3, help="画图 / 算位置差时动捕位置的局部直线平滑窗口 (秒)")
    ap.add_argument("--dt", type=float, default=0.25, help="求速度用的局部直线拟合的半窗口 (秒)")
    ap.add_argument("--dump", default=None, help="把公共时间格上的两条轨迹 / 速度 / 朝向存成这个 npz (排查用)")
    ap.add_argument("--move-speed", type=float, default=0.03, help="动捕平滑后速度不低于这个值 (m/s) 的时间格才算“动着”, 路程比只在动着的时间格上算")
    ap.add_argument("--still-rate", type=float, default=5.0, help="两边转速都低于这个值 (°/s) 的时间格才算“静止”, 航向漂移只在静止段上拟合")
    a = ap.parse_args()
    assert a.t0 is not None or a.offset is not None, "要给 --t0 或 --offset"
    od = np.load(Path(a.odom) / "odom.npz", allow_pickle=False)
    ow = od["wall"].astype(np.float64)
    oxy = np.stack([od["x"], od["y"]], axis=1).astype(np.float64)
    # np.unwrap 默认按 2π 为周期, 这里是度数 → 必须给 period=360 (漏了的话: 丢帧处一步转过 >3.14° 就被当成过了一圈, 后面全偏 6.28° —— 自测查出来的)
    oyaw = np.unwrap(od["yaw_un"].astype(np.float64) if "yaw_un" in od.files else od["yaw"].astype(np.float64), period=360.0)
    assert np.all(np.diff(ow) >= 0), "odom.npz 的 wall 不是单调的"
    mt, mok, mxy, myaw, mmeta = load_mocap(a.mocap)
    fps = 1.0 / float(np.median(np.diff(mt)))
    s0 = (parse_t(a.t0, time.localtime(float(ow[0])).tm_year) - float(ow[0])) if a.offset is None else a.offset
    # 动捕: 只留检到的帧; 速度直接在原始位置上拟合 (平滑只给画图 / 位置差 / 抖动统计用)
    mt, mxy, myaw = mt[mok], mxy[mok], myaw[mok]
    assert len(mt) >= 20, "动捕检到的帧太少 (%d)" % len(mt)
    ms = smooth_lin(mt, mxy, a.smooth)
    mv = speed(mt, mxy, a.dt)
    jitter = float(np.sqrt(np.mean(np.sum((mxy - ms) ** 2, axis=1))))
    # 里程计速度 (原始 wall 时间; 有断点的地方不跨过去求)
    ov = speed(ow, oxy, a.dt)

    # ---- 对时: 平移 S (视频比里程计第一帧晚多少秒), 里程计时刻 → 视频时刻 t = w - ow[0] - S ----
    step = 1.0 / fps
    cands = np.arange(s0 - a.search, s0 + a.search + step / 2, step)
    corr = np.full(len(cands), np.nan)
    used = np.zeros(len(cands), dtype=int)            # 每个候选平移下参与相关的里程计帧数
    for k, S in enumerate(cands):
        tt = ow - float(ow[0]) - S
        m = (tt >= mt[0]) & (tt <= mt[-1]) & np.isfinite(ov)
        used[k] = int(m.sum())
        if m.sum() < 30:
            continue
        v2 = np.interp(tt[m], mt, mv)
        c = np.corrcoef(ov[m], v2)[0, 1]
        corr[k] = c if np.isfinite(c) else np.nan
    assert np.isfinite(corr).any(), "搜索范围里没有重叠: 检查 --t0 / --offset"
    # 重叠不到“最长重叠的一半”的候选不参与: 只对上一小段时, 一个起步沿就能凑出 0.99 的相关
    # (自测: 真偏移 2.5 s 相关 0.95, 假偏移 8.5 s 只重叠 4 s 却 0.99)
    corr[used < max(30, 0.5 * float(used.max()))] = np.nan
    kbest = int(np.nanargmax(corr))
    # 抛物线内插到亚帧
    S_best = float(cands[kbest])
    if 0 < kbest < len(cands) - 1 and np.isfinite(corr[kbest - 1: kbest + 2]).all():
        y0, y1, y2 = corr[kbest - 1: kbest + 2]
        den = y0 - 2 * y1 + y2
        if den < 0:
            S_best += 0.5 * (y0 - y2) / den * step
    far = np.where(np.abs(cands - cands[kbest]) > 1.0)[0]
    c_far = float(np.nanmax(corr[far])) if len(far) else float("nan")
    c_best = float(corr[kbest])
    if c_far > c_best - 0.05:
        print("⚠ 离最优解 1 s 以外还有相关 %.2f 的候选 (最优 %.2f): 对时可能有歧义 —— 用 --draw 的复核视频或 --from/--to 缩小范围再确认" % (c_far, c_best))
    print("对时: 视频比里程计第一帧晚 %.3f s (±1 s 外的次高相关 %.2f, 最高 %.2f)" % (S_best, c_far, c_best))
    if c_best < 0.5:
        raise SystemExit("对时不可信 (最高相关 %.2f < 0.5): 检查 --t0, 或者这段几乎没动" % c_best)
    S = S_best

    # ---- 公共时间格: 视频时刻, 每 step; 两边都有定义 ----
    ot = ow - float(ow[0]) - S                                   # 里程计各帧的视频时刻
    lo = max(mt[0], ot[0]) if a.t_from is None else max(a.t_from, mt[0], ot[0])
    hi = min(mt[-1], ot[-1]) if a.t_to is None else min(a.t_to, mt[-1], ot[-1])
    assert hi - lo >= 2.0, "重叠只有 %.1f s, 太短" % (hi - lo)
    tg = np.arange(lo, hi, step)
    mo = np.array([np.interp(tg, ot, oxy[:, 0]), np.interp(tg, ot, oxy[:, 1])]).T          # 里程计在格点上的位置
    # 里程计有断点 (>0.5 s 没帧) 的地方不插值 (跨断点的位移没意义): 标成 NaN
    for i, t in enumerate(tg):
        j = np.searchsorted(ow, t + float(ow[0]) + S)
        if 0 < j < len(ow) and ow[j] - ow[j - 1] > 0.5:
            mo[i] = np.nan
    mm = np.array([np.interp(tg, mt, ms[:, 0]), np.interp(tg, mt, ms[:, 1])]).T            # 动捕 (已平滑, 画图 / 位置差用)
    mraw = np.array([np.interp(tg, mt, mxy[:, 0]), np.interp(tg, mt, mxy[:, 1])]).T       # 动捕原始位置 (求速度用)
    yaw_o = np.interp(tg, ot, oyaw)
    yaw_m = np.unwrap(np.interp(tg, mt, np.unwrap(myaw, period=360.0)), period=360.0)
    good = np.isfinite(mo[:, 0])
    assert good.sum() >= 30, "公共时间格上有效点太少 (%d)" % int(good.sum())
    tg, mo, mm, yaw_o, yaw_m = tg[good], mo[good], mm[good], yaw_o[good], yaw_m[good]
    # 初始朝向系: 第一格为原点, 那一格的朝向为 +x
    mo = (rot(-yaw_o[0]) @ (mo - mo[0]).T).T
    mm = (rot(-yaw_m[0]) @ (mm - mm[0]).T).T
    err = np.linalg.norm(mo - mm, axis=1)
    # 路程 = 速度 × 时间格累加。不逐格累加位移: 位置只要有毫米级噪声, 逐格累加就把噪声全算成路程 (30 Hz 下 1 mm 噪声 ≈ 30 mm/s 的假路程)
    vo, vm = speed(tg, mo, a.dt), speed(tg, mraw, a.dt)
    path_o = float(np.nansum(vo) * step)
    path_m = float(np.nansum(vm) * step)
    # 只在动着的时间格上再算一遍路程 (站着不动时速度是噪声的绝对值, 取模累加会变成假路程; 站立段也不含“量到几成”的信息)
    moving = np.isfinite(vo) & np.isfinite(vm) & (vm >= a.move_speed)
    assert moving.sum() >= 30, "动着的时间格太少 (%d): 这段几乎没走, 量不出路程比" % int(moving.sum())
    path_o_mv = float(np.nansum(vo[moving]) * step)
    path_m_mv = float(np.nansum(vm[moving]) * step)
    dh_o, dh_m = wrap180(yaw_o - yaw_o[0]), wrap180(yaw_m - yaw_m[0])
    herr = wrap180(dh_o - dh_m)
    dur = float(tg[-1] - tg[0])
    # 航向漂移只在“两边都没在转”的格点上拟合。转的时候对时差几毫秒就是零点几度的差 (45°/s × 7 ms = 0.3°), 混进去会被当成漂移
    # (自测: 全样本拟合时 +6 被估成 +8.7、0 被估成 +2.6 °/min)。转速用 0.3 s 平滑后的朝向求导, 免得噪声把静止段也筛掉。
    rate_o = np.abs(np.gradient(smooth_lin(tg, yaw_o, 0.3), tg))
    rate_m = np.abs(np.gradient(smooth_lin(tg, yaw_m, 0.3), tg))
    still = (rate_o < a.still_rate) & (rate_m < a.still_rate)
    drift_all = float(np.polyfit(tg - tg[0], herr, 1)[0] * 60.0) if len(tg) > 10 else float("nan")
    if still.sum() >= 20 and float(np.ptp(tg[still])) >= 3.0:
        drift = float(np.polyfit(tg[still] - tg[still][0], herr[still], 1)[0] * 60.0)
    else:
        drift = float("nan")
    # 逐秒
    bins = np.arange(np.floor(tg[0]), tg[-1], 1.0)
    tab = []
    for b in bins:
        m = (tg >= b) & (tg < b + 1.0) & np.isfinite(vo) & np.isfinite(vm)
        if m.sum() >= 5:
            tab.append(dict(t=float(b), v_odom=float(vo[m].mean()), v_mocap=float(vm[m].mean()), pos_err_m=float(err[m].mean()),
                            yaw_err_deg=float(np.sqrt(np.mean(herr[m] ** 2)))))
    ratios = np.array([r["v_odom"] / r["v_mocap"] for r in tab if r["v_mocap"] > 0.05])
    res = dict(
        created=time.strftime("%Y-%m-%d %H:%M:%S"), odom_dir=str(Path(a.odom).resolve()), mocap_csv=str(Path(a.mocap).resolve()),
        mocap_meta={k: mmeta.get(k) for k in ("video", "fps", "width", "height", "focal_px", "focal_source", "marker_mm", "ok_frames", "frames")},
        definitions=dict(
            offset_s="视频第 0 帧 = 里程计第一帧之后 offset_s 秒 (速度曲线互相关, 步长一帧)", frame="初始朝向系: 各自以重叠段第一格为原点、该格朝向为 +x",
            path_ratio="里程计路程 / 动捕路程 (只在动捕速度 ≥ move_speed 的时间格上累加; 路程 = 速度 × 时间格; 速度 = 前后各 speed_dt_s 秒的位置差分); path_ratio_all_points = 全部时间格上的同一个比值, 含站立段的噪声路程", v_ratio="逐秒平均速度之比 (只统计动捕速度 > 0.05 m/s 的秒)",
            pos_err="两条轨迹在同一时刻的距离 (米)", yaw_err="(IMU yaw 变化) − (动捕 yaw 变化), 度; 线性项 = IMU 航向漂移",
            mocap_smooth_s=a.smooth, speed_dt_s=a.dt, note="里程计前进量是下界; 这里只给数字, 不设合格线"),
        align=dict(offset_s=S, corr=c_best, corr_outside_1s=c_far, search_s=a.search, grid_step_s=step, overlap_odom_samples=int(used[kbest])),
        window=dict(t_from=float(tg[0]), t_to=float(tg[-1]), duration_s=dur, n_grid=int(len(tg))),
        mocap=dict(raw_position_jitter_mm=1000 * jitter, path_m=path_m, speed_mean=float(np.nanmean(vm))),
        odom=dict(path_m=path_o, speed_mean=float(np.nanmean(vo)), raw_position_jitter_mm=1000 * float(np.sqrt(np.mean(np.sum((oxy - smooth_lin(ow, oxy, a.smooth)) ** 2, axis=1))))),
        path_ratio=path_o_mv / path_m_mv if path_m_mv > 0 else float("nan"), path_ratio_all_points=path_o / path_m if path_m > 0 else float("nan"),
        moving=dict(threshold_m_s=a.move_speed, fraction=float(moving.mean()), odom_path_m=path_o_mv, mocap_path_m=path_m_mv),
        v_ratio=dict(mean=float(ratios.mean()) if len(ratios) else float("nan"), std=float(ratios.std()) if len(ratios) else float("nan"), n=int(len(ratios)),
                     min=float(ratios.min()) if len(ratios) else float("nan"), max=float(ratios.max()) if len(ratios) else float("nan")),
        pos_err=dict(rms_m=float(np.sqrt(np.mean(err ** 2))), max_m=float(err.max()), end_m=float(err[-1]), end_over_path=float(err[-1] / path_m) if path_m > 0 else float("nan")),
        yaw=dict(imu_minus_mocap_end_deg=float(herr[-1]), max_abs_deg=float(np.abs(herr).max()),
                 drift_deg_per_min=drift, drift_deg_per_min_all_samples=drift_all,
                 still_fraction=float(still.mean()), still_span_s=float(np.ptp(tg[still])) if still.any() else 0.0, still_rate_deg_per_s=a.still_rate,
                 mocap_total_turn_deg=float(dh_m[-1]), imu_total_turn_deg=float(dh_o[-1])),
        per_second=tab)
    if a.dump:
        np.savez_compressed(a.dump, t=tg, odom_xy=mo, mocap_xy=mm, v_odom=vo, v_mocap=vm, yaw_odom=yaw_o, yaw_mocap=yaw_m, herr=herr,
                           offset_s=S, moving=moving)
        print("已写出 %s" % a.dump)
    out = a.out or (str(Path(a.mocap).with_suffix("")) + "_vs_odom")
    Path(out + ".json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print("窗口: 视频 %.1f–%.1f s (共 %.1f s); 动捕位置抖动 (相对 %.1f s 平滑) %.1f mm" % (tg[0], tg[-1], dur, a.smooth, 1000 * jitter))
    print("路程 (只在动着的时间格上, 动捕速度 ≥ %.2f m/s, 占 %.0f%%): 里程计 %.3f m / 动捕 %.3f m → 比值 %.2f;  逐秒速度比 均值 %.2f ± %.2f (n=%d, 范围 %.2f–%.2f); 全部时间格的比值 %.2f" % (
        a.move_speed, 100 * res["moving"]["fraction"], path_o_mv, path_m_mv, res["path_ratio"], res["v_ratio"]["mean"], res["v_ratio"]["std"], res["v_ratio"]["n"],
        res["v_ratio"]["min"], res["v_ratio"]["max"], res["path_ratio_all_points"]))
    print("位置抖动 (相对 %.1f s 平滑): 里程计 %.1f mm / 动捕 %.1f mm" % (a.smooth, res["odom"]["raw_position_jitter_mm"], 1000 * jitter))
    print("位置差: RMS %.0f mm, 最大 %.0f mm, 终点 %.0f mm (= 路程的 %.1f%%)" % (
        1000 * res["pos_err"]["rms_m"], 1000 * res["pos_err"]["max_m"], 1000 * res["pos_err"]["end_m"], 100 * res["pos_err"]["end_over_path"]))
    print("朝向: 总转向 IMU %.1f° / 动捕 %.1f°; 末点差 %.1f°, 最大 %.1f°; 线性漂移 %+.1f °/min (只在两边都不转的 %.0f%% 时间格上拟合; 全样本拟合 %+.1f)%s" % (
        res["yaw"]["imu_total_turn_deg"], res["yaw"]["mocap_total_turn_deg"], res["yaw"]["imu_minus_mocap_end_deg"], res["yaw"]["max_abs_deg"],
        res["yaw"]["drift_deg_per_min"], 100 * res["yaw"]["still_fraction"], drift_all,
        "" if np.isfinite(drift) else "  [静止段太少 (%.0f%%), 漂移估不出来]" % (100 * res["yaw"]["still_fraction"])))
    print("  视频秒   里程计 m/s   动捕 m/s   比值   位置差 mm   朝向差 °")
    for r in tab:
        print("  %6.0f   %9.3f   %8.3f   %5s   %8.0f   %+7.1f" % (
            r["t"], r["v_odom"], r["v_mocap"], ("%.2f" % (r["v_odom"] / r["v_mocap"])) if r["v_mocap"] > 0.05 else "  —", 1000 * r["pos_err_m"], r["yaw_err_deg"]))
    print("已写出 %s.json" % out)
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except Exception:                                           # 没有 matplotlib 就不出图
        print("(这个环境没有 matplotlib, 不出图)")
        return 0
    plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]     # 图里有中文; 缺字体的环境会掉成方框
    plt.rcParams["axes.unicode_minus"] = False
    fig, ax = plt.subplots(1, 2, figsize=(12, 5))
    ax[0].plot(mm[:, 0], mm[:, 1], "-", lw=2, label="ArUco 动捕")
    ax[0].plot(mo[:, 0], mo[:, 1], "--", lw=1.5, label="腿部里程计")
    for p0, p1 in zip(mm[:: max(1, len(mm) // 12)], mo[:: max(1, len(mo) // 12)]):
        ax[0].plot([p0[0], p1[0]], [p0[1], p1[1]], "-", color="#c0392b", lw=0.6)
    ax[0].plot(mm[0, 0], mm[0, 1], "o", color="k", ms=7, mfc="none", label="起点")
    ax[0].set_aspect("equal")
    ax[0].grid(alpha=0.3)
    ax[0].set_xlabel("x (初始朝向为 +x), m")
    ax[0].set_ylabel("y, m")
    ax[0].set_title("俯视轨迹 (红线 = 同一时刻两条轨迹的差)", fontsize=10)
    ax[0].legend(fontsize=9)
    ax[1].plot(tg, vm, "-", lw=2, label="动捕")
    ax[1].plot(tg, vo, "--", lw=1.5, label="里程计")
    ax[1].set_xlabel("视频时间 (s)")
    ax[1].set_ylabel("速度 (m/s)")
    ax[1].grid(alpha=0.3)
    ax[1].set_title("路程比 %.2f, 逐秒速度比 %.2f ± %.2f, 朝向漂移 %+.1f °/min (估计值, 不是真值判定)" % (
        res["path_ratio"], res["v_ratio"]["mean"], res["v_ratio"]["std"], res["yaw"]["drift_deg_per_min"]), fontsize=10)
    ax[1].legend(fontsize=9)
    fig.tight_layout()
    fig.savefig(out + ".png", dpi=110)
    print("已写出 %s.png" % out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
