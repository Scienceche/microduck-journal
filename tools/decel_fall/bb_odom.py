#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""腿部运动学里程计 (Step 2; 2026-12-21 写; 只读, CPU): 在 bb_fk_replay 的正运动学上接“支撑脚触地 + 位移积分”,
输出带漂移标记的躯干水平位移估计。

原理 (平地、脚不打滑的假设下成立):
  • 第 k 帧脚相对躯干的位置 a[k] = R[k]·p_foot(trunk 系), R 是 IMU 给的躯干朝向。脚踩住不动时它在世界里不动,
    所以躯干位移 = −(a[k] − a[k−1])。
  • “脚上的点”取踝关节中心 (跟脚刚性连接的点), 不取脚底面上的点 (第三版, 2026-12-21):
      第一版取“最低顶点”: 脚一翻转最低顶点在四个角之间跳, 一跳半个脚长 —— 行走段里 ±1.5 m/s 的离群点全是它;
      第二版取“脚底低点加权重心”: 参考点随脚的俯仰在脚底面上滑动 —— 脚只要俯仰 1°, 重心就挪约 8 mm,
        可脚是踩住不动的, 这 8 mm 是假的 (实测同一帧合并增量 −20 mm, 两只脚按踝各算只有 −1.7 / +9.4 mm)。
      踝是刚体上的点: 脚平放踩住时它在世界里不动。绕脚尖 / 脚跟翻转时踝沿弧线动, 水平误差 = 臂长 × (1 − cos φ):
      脚尖离踝 34 mm、脚跟 20 mm → 翻 20° 误差 2 mm, 翻 40° 误差 8 mm, 比重心法小一个量级。
  • 前进量是**下界**: 支撑脚若向后打滑 (踩不住), 鸭子实际走得比里程计远; 只有支撑脚被带着向前滑 (被推 / 下坡) 才会高估。
  • 哪只脚踩住: 脚最低点离“全机最低点”不超过 TOUCH (1 mm) 算触地; 且要连续三帧都触地才拿它算位移
    (刚落地那一两拍脚还在动: 第一版阈值 4 mm, 落地前 2.6 mm 高、还在以摆动速度前移的帧被当成踩住了)。
  • 两只脚都能用时各算一遍取平均, 两个结果差超过 SLIP_EPS 记“打滑 / 翻脚” —— 这是里程计唯一能自查打滑的地方。
  • 没有可用支撑脚的帧 (腾空、换脚没有双脚支撑期)、两脚结果矛盾超过 SLIP_EPS 的打滑帧、单帧 >15 mm 的超限帧 (打滑 / 被搬动):
    位移不取值, 用同一段内前后最近两个可信增量插值, 打 SWITCH / SLIP / INTERP 标记。时间断开 (>0.5 s) 两侧的帧不相减 (NEWSEG)。
  • 躯干 / 头 / 小腿触地 (摔倒、翻滚): 打 BODY 标记, 该段作废。

口径 (必须记住):
  • 这是**估计, 不是真值**。会漂: 打滑、脚底变形、关节角误差、地面不平都会累积; 航向取 IMU 的 yaw, 没有磁力计, 也会慢漂。
    路程 (path) 不受航向漂移影响, 位移向量 (x, y) 受。动捕只用来标定漂移量级, 不进这个脚本。
  • 高度 h 与触地判定沿用 bb_fk_replay 的运动学重建口径 (最低触点贴水平地面)。
  • 漂移等级和“不确定半径”目前是**先验规则** (百分比、阈值都是经验值), 等 ArUco 动捕数据回来再校准。
  • 黑匣子 wall 时间戳有抖动 (记录器有时攒几拍再打戳, 见 fk_rate_probe.py): 位移积分按帧累加不受影响,
    但速度用规整时间 t_reg 算; 事件文件重叠区“触发晚的文件优先”, 同一时刻只留一份 (fk_overlap_probe.py)。

输出 (--out 目录, 默认 <源目录>/odom):
  odom.npz / odom.csv   逐帧: wall, t_reg, x, y, h, yaw, 策略, eff twist, 触地, 位移增量, 标记, 段号, 漂移等级
  odom_summary.txt      分段统计 + 静站段零漂自检 + 行走段对标 eff 速度 (含舵机跟随 / 策略停发诊断)
  odom_path.png         最长行走段: 俯视轨迹 / 分箱速度对标 / 支撑时间线

用法:
  python decel_fall\bb_odom.py <黑匣子事件目录> [--out <目录>] [--from "MM-DD HH:MM:SS"] [--to "MM-DD HH:MM:SS"]
        [--model robot_groundcontact.xml] [--min-stand-sec 15] [--no-fig]
"""
import argparse
import csv
import gzip
import json
import re
import sys
import time
from pathlib import Path

import mujoco
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bb_fk_replay as fkr  # noqa: E402
import stand_head_twitch as sht  # noqa: E402

TOUCH = 0.001          # m: 脚最低点离全机最低点不超过它算触地
GROUND = 0.005         # m: 两只脚最低点都在这个高度以内算“双脚着地” (行走段诊断用)
SLIP_EPS = 0.008       # m/帧: 双脚各算一遍的位移差超过它记打滑
TERR_EPS = 0.015       # m/帧: 有可用支撑脚时躯干高度一帧跳过它, 记“地面不平 / 判定异常”
MAX_STEP = 0.015       # m/帧: 躯干相对踩住的脚一帧挪过它 (= 0.75 m/s; 指令最快 0.3 m/s) 不当真: 打滑 / 被搬动 / 缺帧, 改用插值
                       #       校准 (12-20 全程): 合并步长 p99 6.0 mm, p99.9 14.5 mm → 取 p99.9
GAP_MIN = 0.5          # s: 帧间隔超过它分段 (与回放页一致)
TICK = 0.020           # s: 记录器名义帧间隔 (时间规整的最小间隔)
NEAR = 0.015           # s: 与已收样本相差不到它的新帧不收 (事件文件重叠区)
PRIOR_RATE = 0.03      # 先验: 路程的 3% (腿部运动学里程计在平地上的常见量级, 待动捕校准)
KNEE = (3, 13)         # wire 线序里的两个膝

(F_NEWSEG, F_SUP2, F_SUP1, F_NONE, F_BODY, F_SLIP, F_SWITCH, F_NOIMU, F_TERR, F_INTERP, F_FROZEN) = (1 << i for i in range(11))
FLAG_NAMES = (("NEWSEG", F_NEWSEG), ("SUP2", F_SUP2), ("SUP1", F_SUP1), ("NONE", F_NONE), ("BODY", F_BODY),
              ("SLIP", F_SLIP), ("SWITCH", F_SWITCH), ("INTERP", F_INTERP), ("NOIMU", F_NOIMU), ("TERR", F_TERR), ("FROZEN", F_FROZEN))
NAME_RE = re.compile(r"ev_(\d{8})-(\d{6})_(\d+)_(\w+)\.json\.gz$")


def load_files(paths):
    files = []
    for p in paths:
        if Path(p).is_dir():
            files += sorted(Path(p).glob("**/*.json.gz"))
        else:
            import glob
            files += [Path(x) for x in sorted(glob.glob(p))]
    out = []
    for fn in sorted(set(files)):
        try:
            j = json.loads(gzip.open(fn, "rb").read().decode("utf-8"))
        except Exception:  # noqa: BLE001
            continue
        fr = j.get("frames") if isinstance(j, dict) else None
        if not fr:
            continue
        fr = [f for f in fr if f.get("wall") is not None and f.get("q15") is not None and f.get("tg15") is not None
              and isinstance(f.get("d"), dict) and f["d"].get("quat") is not None]
        if not fr:
            continue
        trig = (j.get("meta") or {}).get("t_trigger_wall")
        out.append([float(trig) if trig is not None else float(fr[-1]["wall"]), fn.name, fr])
    return out


def merge(files):
    """事件文件重叠区“触发晚的优先”: 触发时间从晚到早收帧, 与已收样本相差不到 NEAR 的不收。返回按时间排好的帧和来源文件名。"""
    files.sort(key=lambda t: -t[0])
    acc = np.zeros(0)
    fs, src = [], []
    for _, name, fr in files:
        w = np.array([f["wall"] for f in fr], dtype=np.float64)
        keep = np.zeros(len(w), dtype=bool)
        for n, x in enumerate(w):
            i = int(np.searchsorted(acc, x))
            lo = acc[i - 1] if i > 0 else -np.inf
            hi = acc[i] if i < len(acc) else np.inf
            keep[n] = not (x - lo < NEAR or hi - x < NEAR)
        if keep.any():
            fs += [f for f, k in zip(fr, keep) if k]
            src += [name] * int(keep.sum())
            acc = np.sort(np.concatenate([acc, w[keep]]))
    order = np.argsort([f["wall"] for f in fs], kind="stable")
    return [fs[i] for i in order], [src[i] for i in order]


def regularize_time(wall):
    """t_reg: 同一段内相邻帧至少隔 TICK (记录器攒几拍一起打戳时 wall 几乎相同), 但不比 wall 晚过 0.1 s; 段首取 wall。"""
    t = np.array(wall, dtype=np.float64)
    for k in range(1, len(t)):
        if wall[k] - wall[k - 1] < GAP_MIN:
            t[k] = min(max(wall[k], t[k - 1] + TICK), wall[k] + 0.1)
    return t


def integrate(c, zrel, h, body_low, t_reg):
    """逐帧位移积分。c[T,2,3] 脚上的刚性点 (踝中心; trunk 在原点、世界轴), zrel[T,2] 脚最低点离地高度, h[T] 躯干高度,
    body_low[T] 全机最低点不在脚上, t_reg[T] 规整时间 (间隔超过 GAP_MIN 的两帧不相减)。
    返回 …, stepf[T,2,2] 每只脚各自算的增量 (不可用的帧为 0, 能不能用看 ok)。"""
    T = len(h)
    touch = zrel <= TOUCH
    ok = np.zeros((T, 2), dtype=bool)            # 这一帧可以拿这只脚算“上一帧→这一帧”的位移: 连续三帧触地
    for k in range(2, T):
        ok[k] = touch[k - 2] & touch[k - 1] & touch[k]
    step = np.zeros((T, 2))
    stepf = np.zeros((T, 2, 2))
    flag = np.zeros(T, dtype=np.int64)
    ncom = np.zeros(T, dtype=np.int64)
    incons = np.full(T, np.nan)
    good = np.zeros(T, dtype=bool)               # 这一帧的增量可信: 有可用支撑, 且不是打滑 / 超限 (插值只从这些帧取值)
    newseg = np.zeros(T, dtype=bool)
    newseg[0] = True
    newseg[1:] = np.diff(t_reg) > GAP_MIN
    for k in range(T):
        if not np.isfinite(h[k]):
            flag[k] |= F_NOIMU
            continue
        if body_low[k]:
            flag[k] |= F_BODY
        if touch[k].sum() == 0 and not body_low[k]:
            flag[k] |= F_NONE
        if newseg[k] or not np.isfinite(h[k - 1]) or np.any(~np.isfinite(c[k])) or np.any(~np.isfinite(c[k - 1])):
            flag[k] |= F_NEWSEG | F_SWITCH
            continue
        com = np.where(ok[k])[0]
        if len(com) == 0:
            flag[k] |= F_SWITCH
            continue
        ncom[k] = len(com)
        flag[k] |= F_SUP2 if len(com) == 2 else F_SUP1
        d = c[k, com, :2] - c[k - 1, com, :2]
        stepf[k, com] = -d
        if len(com) == 2:
            e = float(np.linalg.norm(d[0] - d[1]))
            incons[k] = e
            if e > SLIP_EPS:
                flag[k] |= F_SLIP
        step[k] = -d.mean(axis=0)
        if abs(h[k] - h[k - 1]) > TERR_EPS:
            flag[k] |= F_TERR
        if np.linalg.norm(step[k]) > MAX_STEP:   # 一帧里躯干相对踩住的脚挪不了这么远: 被搬动 / 起跳 / 缺帧
            flag[k] |= F_SWITCH | F_TERR
        good[k] = (flag[k] & (F_SLIP | F_SWITCH)) == 0
    # 换脚 / 腾空 / 打滑 / 超限帧: 用同一段内前后最近的可信增量 (各找 5 帧, 不跨时间断口) 插值
    for k in np.where((flag & F_SWITCH) != 0)[0]:
        if flag[k] & F_NEWSEG:
            continue
        a = next((j for j in range(k - 1, max(-1, k - 6), -1) if good[j]), None)
        b = next((j for j in range(k + 1, min(T, k + 6)) if good[j]), None)
        if a is not None and b is not None:
            step[k] = 0.5 * (step[a] + step[b])
            flag[k] |= F_INTERP
        elif a is not None or b is not None:          # 只有一侧可信: 用那一侧 (原始值不可信, 不能留)
            step[k] = step[a if a is not None else b]
            flag[k] |= F_INTERP
        elif ncom[k] > 0:                            # 打滑 / 超限帧两侧都没有可信帧: 置 0
            step[k] = 0.0
    xy = np.cumsum(step, axis=0)
    return touch, ok, step, xy, flag, ncom, incons, stepf, good


def segments(t_reg, flag):
    """段号: 帧间隔超过 GAP_MIN、新段标记或 IMU 无效处断开。"""
    seg = np.zeros(len(t_reg), dtype=np.int64)
    s = 0
    for k in range(1, len(t_reg)):
        if t_reg[k] - t_reg[k - 1] > GAP_MIN or (flag[k - 1] & F_NOIMU) or (flag[k] & F_NOIMU) or (flag[k] & F_NEWSEG):
            s += 1
        seg[k] = s
    return seg


def classify(mask, step, flag, ncom, incons, noise):
    """一段的漂移等级与不确定半径 (先验规则, 待动捕校准)。"""
    n = int(mask.sum())
    raw = np.linalg.norm(step[mask], axis=1)
    path = float(np.maximum(raw - noise, 0.0).sum())        # 扣掉静站噪声底 (每帧)
    if n < 25:
        return "invalid", path, float("inf"), dict(n=n, sup=0.0, slip=0.0, body=0.0, switch=0.0)
    sup = float((ncom[mask] > 0).mean())
    slip = float(((flag[mask] & F_SLIP) != 0).mean())
    body = float(((flag[mask] & F_BODY) != 0).mean())
    switch = float(((flag[mask] & F_SWITCH) != 0).mean())
    v = path / max(1e-9, n * TICK)
    unc = PRIOR_RATE * path + switch * n * v * TICK + float(np.nansum(incons[mask]))
    if body > 0.05 or sup < 0.80:
        grade = "invalid"
    elif sup < 0.95 or slip > 0.02:
        grade = "suspect"
    else:
        grade = "ok"
    return grade, path, unc, dict(n=n, sup=sup, slip=slip, body=body, switch=switch)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="腿部运动学里程计 (在 FK 上接支撑脚触地 + 位移积分)")
    ap.add_argument("src", nargs="+")
    ap.add_argument("--out", default=None)
    ap.add_argument("--model", default=str(fkr.MODEL_DEFAULT))
    ap.add_argument("--from", dest="t_from", default=None)
    ap.add_argument("--to", dest="t_to", default=None)
    ap.add_argument("--min-stand-sec", type=float, default=15.0)
    ap.add_argument("--no-fig", action="store_true")
    a = ap.parse_args()
    out = Path(a.out) if a.out else (Path(a.src[0]) if Path(a.src[0]).is_dir() else Path(a.src[0]).parent)
    out = out / "odom"
    out.mkdir(parents=True, exist_ok=True)

    sk = fkr.Skeleton(a.model)
    assert sk.validate(fkr.sor.HOME15[fkr.P]) < 1e-9, "网格顶点坐标约定自检没过"
    files = load_files(a.src)
    fs, src = merge(files)
    n_raw = sum(len(f[2]) for f in files)
    if a.t_from or a.t_to:
        year = time.localtime(fs[0]["wall"]).tm_year
        lo = fkr.parse_t(a.t_from, year) if a.t_from else -np.inf
        hi = fkr.parse_t(a.t_to, year) if a.t_to else np.inf
        keep = [i for i, f in enumerate(fs) if lo <= f["wall"] <= hi]
        fs, src = [fs[i] for i in keep], [src[i] for i in keep]
    T = len(fs)
    if T < 10:
        raise SystemExit("帧太少 (%d)" % T)
    foot_names = [sk.cname[sk.cg.index(g)] for g in sk.foot_g]
    assert "left" in foot_names[0] and "right" in foot_names[1], "脚的顺序不是 左, 右: %s" % foot_names
    foot_body = {sk.cbody[sk.cg.index(g)] for g in sk.foot_g}
    ankle_bid = [sk.cbody[sk.cg.index(g)] for g in sk.foot_g]         # 脚所在的 body = 踝 ( ankle_left / ankle_right )
    assert all(sk.body_names[b] == n for b, n in zip(ankle_bid, fkr.FOOT_BODIES)), "脚所在 body 不是踝: %s" % [sk.body_names[b] for b in ankle_bid]

    wall = np.array([f["wall"] for f in fs], dtype=np.float64)
    t_reg = regularize_time(wall)
    h = np.full(T, np.nan)
    yaw = np.full(T, np.nan)
    tilt = np.full(T, np.nan)
    c_ = np.full((T, 2, 3), np.nan)
    zrel = np.full((T, 2), np.nan)
    body_low = np.zeros(T, dtype=bool)
    q15 = np.array([f["q15"] for f in fs], dtype=np.float64)
    tg15 = np.array([f["tg15"] for f in fs], dtype=np.float64)
    policy = np.array([str(f.get("policy")) for f in fs])
    eff = np.array([(f["d"].get("eff") or [np.nan] * 3) for f in fs], dtype=np.float64)
    vmin = np.array([f.get("V_min") if f.get("V_min") is not None else np.nan for f in fs], dtype=np.float64)
    m, d = sk.m, sk.d
    for i, f in enumerate(fs):
        r = sk.step(q15[i][fkr.P], f["d"]["quat"])
        if r is None:
            continue
        h[i] = -r["low"][2]
        _, _, yaw[i] = np.degrees(fkr.euler_zyx(r["R"]))      # 存度 (CSV 列名 yaw_deg); 下面的 yaw_un 再转回弧度
        tilt[i] = np.degrees(np.arccos(np.clip(r["R"][2, 2], -1.0, 1.0)))
        for j, g in enumerate(sk.foot_g):
            Rg = d.geom_xmat[g].reshape(3, 3)
            v = sk.hull[sk.cg.index(g)] @ Rg.T + d.geom_xpos[g]        # 脚底凸包顶点, 世界轴、trunk 在原点
            zrel[i, j] = float(v[:, 2].min()) - r["low"][2]            # 这只脚最低点离地高度, 只用来判触地
        for j, bid in enumerate(ankle_bid):
            c_[i, j] = r["xpos"][bid]                                     # 踝关节中心 (刚体上的点), 世界轴、trunk 在原点
        body_low[i] = sk.cbody[r["kmin"]] not in foot_body
    touch, okf, step, xy, flag, ncom, incons, stepf, good = integrate(c_, zrel, h, body_low, t_reg)
    seg = segments(t_reg, flag)
    dt = np.diff(t_reg, prepend=t_reg[0] - TICK)
    yaw_un = np.unwrap(np.radians(yaw))          # yaw 是度 (2026-12-21 之前这里是弧度又转了一次: 朝向过 ±180° 的那场整个算反)
    hd = yaw_un
    fwd = (step[:, 0] * np.cos(hd) + step[:, 1] * np.sin(hd)) / np.where(dt > 1e-3, dt, np.nan)
    lat = (-step[:, 0] * np.sin(hd) + step[:, 1] * np.cos(hd)) / np.where(dt > 1e-3, dt, np.nan)
    L = np.linalg.norm(step, axis=1)
    # 策略“停发”: 相邻两帧 14 个关节目标的最大变化 < 0.2°
    dtg = np.abs(np.diff(tg15[:, fkr.P], axis=0, prepend=tg15[:1, fkr.P])).max(axis=1)
    flag[dtg < np.radians(0.2)] |= F_FROZEN

    # 噪声底: 策略 stand 且摇杆为 0 的帧, 每帧步长的中位数 (判据先从分布里量出来, 再拿去扣路程)
    calm = (policy == "stand") & (np.nan_to_num(np.abs(eff).max(axis=1), nan=9.0) < 0.01) & (ncom > 0)
    noise = float(np.median(L[calm])) if calm.sum() > 100 else 0.0

    lines = []
    grades = np.array(["invalid"] * T, dtype=object)
    unc = np.full(T, np.inf)
    seg_tab = []
    for s in range(int(seg.max()) + 1):
        mseg = seg == s
        g, path, u, st = classify(mseg, step, flag, ncom, incons, noise)
        grades[mseg] = g
        unc[mseg] = u
        if st["n"] >= 25:
            seg_tab.append((s, mseg, g, path, u, st))
    lines.append("腿部运动学里程计  %s  (%d 个文件, 原始帧 %d, 去重后 %d 帧; 模型 %s)" % (
        time.strftime("%Y-%m-%d %H:%M:%S"), len(files), n_raw, T, Path(a.model).name))
    lines.append("口径: 估计不是真值, 会漂; 路程不受航向漂移影响, 位移向量受; 漂移等级与不确定半径为先验规则, 待 ArUco 动捕校准。")
    lines.append("      前进量是下界: 支撑脚若向后打滑 (踩不住), 鸭子实际走得比里程计远; 只有支撑脚被带着向前滑 (被推 / 下坡) 才会高估。")
    lines.append("      时间断开 (帧间隔 >%.1f s) 两侧不相减; 打滑帧 / 单帧超 %.0f mm 的帧不取值, 用同段前后可信帧插值 (INTERP 标记)。" % (GAP_MIN, 1000 * MAX_STEP))
    lines.append("阈值: 触地 %.1f mm (连续 3 帧), 打滑 %.0f mm/帧, 高度跳变 %.0f mm/帧, 分段间隔 %.1f s, 先验漂移 %.0f%% 路程; 脚上的点 = 踝中心 (刚体点)" % (
        1000 * TOUCH, 1000 * SLIP_EPS, 1000 * TERR_EPS, GAP_MIN, 100 * PRIOR_RATE))
    lines.append("噪声底 (策略 stand / 摇杆 0 的 %d 帧, 每帧步长中位数): %.3f mm/帧 = %.2f mm/s —— 下面的路程已按帧扣掉它" % (
        int(calm.sum()), 1000 * noise, 1000 * noise / TICK))
    lines.append("")
    lines.append("分段 (≥0.5 s): 共 %d 段, 覆盖 %d / %d 帧" % (len(seg_tab), int(sum(st["n"] for _, _, _, _, _, st in seg_tab)), T))
    lines.append("  段  起(时:分:秒)    时长   策略(主要)        路程    净位移   等级     有支撑  打滑  触身  插值   不确定半径")
    for s, mseg, g, p, u, st in seg_tab:
        k = np.where(mseg)[0]
        net = float(np.linalg.norm(xy[k[-1]] - xy[k[0]]))
        pol = "/".join(sorted(set(policy[k]))[:3])
        lines.append("  %3d  %s  %6.1f s  %-16s %6.3f m  %6.3f m  %-8s %5.1f%%  %4.1f%%  %4.1f%%  %4.1f%%  %s" % (
            s, time.strftime("%H:%M:%S", time.localtime(wall[k[0]])), t_reg[k[-1]] - t_reg[k[0]], pol[:16], p, net, g,
            100 * st["sup"], 100 * st["slip"], 100 * st["body"], 100 * st["switch"], ("%.2f m" % u) if np.isfinite(u) else "∞"))
    cnt = {n: int(((flag & b) != 0).sum()) for n, b in FLAG_NAMES}
    lines.append("")
    lines.append("标记帧数: " + ", ".join("%s %d" % (n, cnt[n]) for n, b in FLAG_NAMES))
    fin = incons[np.isfinite(incons)]
    lines.append("双脚都可用时两脚各自算出的位移差 (打滑指标, 阈值 %.0f mm/帧): 中位 %.2f mm, p95 %.2f, p99 %.2f, p99.9 %.2f, 最大 %.2f mm (n=%d); 超过阈值的 %d 帧" % (
        1000 * SLIP_EPS, 1000 * np.median(fin) if len(fin) else 0, *(1000 * np.percentile(fin, [95, 99, 99.9]) if len(fin) else (0, 0, 0)),
        1000 * fin.max() if len(fin) else 0, len(fin), int((fin > SLIP_EPS).sum())))

    # 静站段零漂自检
    idx = {id(f): i for i, f in enumerate(fs)}
    stands = sht.standing_stretches(fs, min_len=a.min_stand_sec)
    lines.append("")
    lines.append("静站段零漂自检 (策略 stand / 摇杆 0 / 倾角<10°, ≥%g s): 应当几乎不动 —— 这里的漂移就是里程计的噪声底" % a.min_stand_sec)
    nets, noises, yd = [], [], []
    for st in stands:
        k = np.array([idx[id(f)] for f in st])
        if len(k) < 10 or len(np.unique(seg[k])) > 1:
            continue
        dur = t_reg[k[-1]] - t_reg[k[0]]
        net = float(np.linalg.norm(xy[k[-1]] - xy[k[0]]))
        raw = float(L[k].sum())
        nets.append(net)
        noises.append(raw / dur)
        yd.append(np.degrees(yaw_un[k[-1]] - yaw_un[k[0]]) / dur * 60.0)
        lines.append("  %s  %5.1f s  净漂移 %5.1f mm  抖动路程 %.1f mm (%.2f mm/s)  双脚可用 %5.1f%%  打滑标记 %d 帧" % (
            time.strftime("%m-%d %H:%M:%S", time.localtime(wall[k[0]])), dur, 1000 * net, 1000 * raw, 1000 * raw / dur,
            100 * float((ncom[k] == 2).mean()), int(((flag[k] & F_SLIP) != 0).sum())))
    if nets:
        lines.append("  合计 %d 段: 净漂移中位 %.1f mm, 最大 %.1f mm; 抖动速度中位 %.2f mm/s" % (
            len(nets), 1000 * np.median(nets), 1000 * np.max(nets), 1000 * np.median(noises)))
        lines.append("航向漂移 (同上静站段 IMU yaw 变化率): 中位 %+.2f°/min, 范围 %+.2f … %+.2f°/min (位移向量按这个速度转偏; 路程不受影响)" % (
            np.median(yd), np.min(yd), np.max(yd)))
    else:
        lines.append("  (没有 ≥%g s 的静站段)" % a.min_stand_sec)

    # 行走段对标
    lines.append("")
    lines.append("行走段对标 (里程计 vs 生效 twist d.eff; 只看 |指令转向| < 0.2 rad/s 的帧, 0.5 s 分箱): 偏差既可能是里程计漂 (脚打滑), 也可能是鸭子没走出去")
    walks = []
    k0 = None
    for k in range(T + 1):
        on = k < T and policy[k] == "walk" and np.isfinite(h[k])
        if on and k0 is None:
            k0 = k
        if (not on) and k0 is not None:
            if k - k0 >= 250 and len(np.unique(seg[k0:k])) == 1:
                walks.append(np.arange(k0, k))
            k0 = None
    walks.sort(key=lambda k: -len(k))
    bin_tab = []
    for k in walks[:6]:
        dur = t_reg[k[-1]] - t_reg[k[0]]
        straight = np.abs(eff[k, 2]) < 0.2
        knee_lag = np.degrees(np.abs(tg15[k][:, KNEE] - q15[k][:, KNEE])).max(axis=1)
        swing = (np.nanmax(zrel[k], axis=1) > 0.005)          # 有一只脚离地超过 5 mm = 在迈步
        stepping = knee_lag > 10.0
        path = float(np.maximum(L[k] - noise, 0).sum())
        kk = k[straight]
        okm = np.isfinite(fwd[kk])
        v_o = float(np.nansum(fwd[kk][okm]) / max(1, okm.sum())) if okm.any() else float("nan")     # 帧平均 (时间加权)
        v_c = float(np.nanmean(eff[kk, 0])) if len(kk) else float("nan")
        # 0.5 s 分箱相关
        bx, by = [], []
        b = 0
        while b < len(kk):
            e = min(len(kk), b + 25)
            if t_reg[kk[e - 1]] - t_reg[kk[b]] > 0.3:
                bx.append(float(np.nanmean(eff[kk[b:e], 0])))
                by.append(float(np.nansum(fwd[kk[b:e]]) / (e - b)))
            b = e
        cc = float(np.corrcoef(bx, by)[0, 1]) if len(bx) > 5 and np.std(bx) > 0 and np.std(by) > 0 else float("nan")
        net = xy[k[-1]] - xy[k[0]]
        bin_tab.append((k, bx, by))
        lines.append("  %s  %5.1f s  路程 %.2f m  净位移 (%+.2f, %+.2f) m  打滑 %d 帧" % (
            time.strftime("%m-%d %H:%M:%S", time.localtime(wall[k[0]])), dur, path, net[0], net[1], int(((flag[k] & F_SLIP) != 0).sum())))
        lines.append("      直线部分 %4.0f 帧: 前进速度 里程计 %.3f / 指令 %.3f m/s (比 %.2f)  侧向 %+.3f  0.5 s 分箱相关 %+.2f (n=%d)" % (
            len(kk), v_o, v_c, v_o / v_c if v_cmd_ok(v_c) else float("nan"), float(np.nanmean(lat[kk])) if len(kk) else float("nan"), cc, len(bx)))
        bothdown = (zrel[k] <= GROUND).all(axis=1)                    # 两只脚最低点都在 5 mm 内: 双脚着地 / 拖步
        lines.append("      在迈步 (有脚离地 >5 mm) 的帧 %4.1f%%   双脚都在地面 5 mm 内的帧 %4.1f%%   膝跟不上 (目标-实际 >10°) 的帧 %4.1f%%   最低电压 %.2f V" % (
            100 * float(swing.mean()), 100 * float(bothdown.mean()), 100 * float(stepping.mean()), float(np.nanmin(vmin[k]))))
    if not walks:
        lines.append("  (没有 ≥5 s 的连续行走段)")

    # 落盘
    np.savez_compressed(out / "odom.npz", wall=wall, t_reg=t_reg, x=xy[:, 0], y=xy[:, 1], h=h, yaw=yaw, yaw_un=yaw_un, tilt=tilt,
                        step=step, stepf=stepf, fwd=fwd, lat=lat, flag=flag, ncom=ncom, incons=incons, touch=touch, okf=okf, good=good, zrel=zrel, body_low=body_low,
                        seg=seg, grade=np.array(grades, dtype=str), unc=unc, policy=policy, eff=eff, V_min=vmin, src=np.array(src), noise=noise,   # dtype=str (12-22): object 数组读的时候必须 allow_pickle=True
                        meta=np.array(json.dumps(dict(model=str(sk.path), sha=sk.sha, touch=TOUCH, slip_eps=SLIP_EPS, terr_eps=TERR_EPS,
                                                       gap_min=GAP_MIN, tick=TICK, prior_rate=PRIOR_RATE, flags=dict(FLAG_NAMES), yaw_unit="deg",
                                                       t_min=float(wall[0]), t_max=float(wall[-1])))))
    with open(out / "odom.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["wall", "time", "t_reg", "x_m", "y_m", "h_m", "yaw_deg", "policy", "eff_vx", "eff_vy", "eff_wz",
                    "left_touch", "right_touch", "n_usable", "body_contact", "step_mm", "fwd_m_s", "lat_m_s", "flags", "seg", "grade", "unc_m"])
        for k in range(T):
            w.writerow(["%.3f" % wall[k], time.strftime("%m-%d %H:%M:%S", time.localtime(wall[k])), "%.3f" % t_reg[k],
                        "%.5f" % xy[k, 0], "%.5f" % xy[k, 1], "%.4f" % h[k] if np.isfinite(h[k]) else "", "%.2f" % yaw[k] if np.isfinite(yaw[k]) else "",
                        policy[k]] + [("%.4f" % v) if np.isfinite(v) else "" for v in eff[k]]
                       + [int(touch[k, 0]), int(touch[k, 1]), int(ncom[k]), int(body_low[k]), "%.2f" % (1000 * L[k]),
                          "%.4f" % fwd[k] if np.isfinite(fwd[k]) else "", "%.4f" % lat[k] if np.isfinite(lat[k]) else "",
                          "|".join(n for n, b in FLAG_NAMES if flag[k] & b), int(seg[k]), grades[k],
                          "%.3f" % unc[k] if np.isfinite(unc[k]) else "inf"])
    (out / "odom_summary.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    for ln in lines:
        print(ln)
    print("已写出: %s  (odom.npz / odom.csv / odom_summary.txt%s)" % (out, "" if a.no_fig or not walks else " / odom_path.png"))

    if a.no_fig or not walks:
        return 0
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.colors import ListedColormap
    plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei"]
    plt.rcParams["axes.unicode_minus"] = False
    k, bx, by = bin_tab[0]
    fig, ax = plt.subplots(1, 3, figsize=(18, 5.8), gridspec_kw=dict(width_ratios=[1.0, 1.15, 1.0]))
    cols = {"ok": "#1f77b4", "suspect": "#e6a700", "invalid": "#d62728"}
    g = grades[k]
    ax[0].plot(1000 * xy[k][:, 0], 1000 * xy[k][:, 1], "-", color="#aaa", lw = 0.8)
    for name in ("ok", "suspect", "invalid"):
        mm = g == name
        if mm.any():
            ax[0].scatter(1000 * xy[k][mm, 0], 1000 * xy[k][mm, 1], s = 5, c = cols[name], label = "里程计估计 (%s)" % name)
    ax[0].plot(1000 * xy[k][0, 0], 1000 * xy[k][0, 1], "o", color = "k", ms = 9, mfc = "none", label = "起点")
    ax[0].plot(1000 * xy[k][-1, 0], 1000 * xy[k][-1, 1], "s", color = "k", ms = 7, label = "终点")
    for j in k[:: max(1, len(k) // 8)]:
        ax[0].annotate("", xy = (1000 * (xy[j, 0] + 0.04 * np.cos(yaw_un[j])), 1000 * (xy[j, 1] + 0.04 * np.sin(yaw_un[j]))),
                       xytext = (1000 * xy[j, 0], 1000 * xy[j, 1]), arrowprops = dict(arrowstyle = "->", color = "#1f1f1f", lw = 0.8))
    ax[0].set_aspect("equal")
    ax[0].set_xlabel("x (mm, IMU 世界系)")
    ax[0].set_ylabel("y (mm)")
    ax[0].set_title("俯视轨迹 %s 起 %.1f s: 箭头 = 机身朝向\n会漂, 不是真值; 等动捕标定" % (
        time.strftime("%m-%d %H:%M:%S", time.localtime(wall[k[0]])), t_reg[k[-1]] - t_reg[k[0]]), fontsize = 10)
    ax[0].grid(True, alpha = 0.3)
    ax[0].legend(fontsize = 8, loc = "best")
    ax[1].plot(np.arange(len(bx)) * 0.5, bx, "-", color = "#777", lw = 1.6, marker = "o", ms = 3, label = "指令前进速度 d.eff[0] (0.5 s 均值)")
    ax[1].plot(np.arange(len(by)) * 0.5, by, "-", color = "#d62728", lw = 1.6, marker = "s", ms = 3, label = "里程计前进速度 (0.5 s 均值)")
    ax[1].axhline(0, color = "#bbb", lw = 0.8)
    ax[1].set_xlabel("直线行走部分的时间 (s, 每 0.5 s 一箱)")
    ax[1].set_ylabel("m/s")
    ax[1].set_title("速度对标 (只取 |指令转向| < 0.2 rad/s 的帧)", fontsize = 10)
    ax[1].grid(True, alpha = 0.3)
    ax[1].legend(fontsize = 8)
    ax2 = ax[2]
    cat = np.full(len(k), 4, dtype=np.int8)                      # 0 双脚 1 单脚 2 打滑 3 插值 4 无支撑 / 触身
    cat[(flag[k] & F_BODY) != 0] = 4
    cat[(flag[k] & F_SLIP) != 0] = 2
    cat[((flag[k] & F_INTERP) != 0) & (cat == 4)] = 3
    cat[(ncom[k] == 1) & (cat == 4)] = 1
    cat[(ncom[k] == 2) & (cat == 4)] = 0
    cmap = ListedColormap(["#08306b", "#6baed6", "#d62728", "#ff9896", "#bbbbbb"])
    ax2.imshow(cat[None, :], aspect = "auto", cmap = cmap, vmin = 0, vmax = 4, interpolation = "nearest",
               extent = [0, len(k), 0, 1], zorder = 0)
    ax2.set_yticks([])
    ax2.set_xlim(0, len(k))
    ax2.set_xlabel("帧")
    ax2.set_title("支撑时间线: 深蓝 双脚可算, 浅蓝 单脚, 红 打滑, 粉 插值, 灰 无支撑/触身", fontsize = 8.5)
    ax3 = ax2.twinx()
    ax3.plot(np.arange(len(k)), 1000 * h[k], color = "#222", lw = 0.9)
    ax3.set_ylabel("机身高度 h (mm)")
    ax3.set_ylim(60, 140)
    fig.tight_layout()
    fig.savefig(out / "odom_path.png", dpi = 110)
    print("已写出 %s" % (out / "odom_path.png"))
    return 0


def v_cmd_ok(v):
    return np.isfinite(v) and v > 1e-3


if __name__ == "__main__":
    sys.exit(main())
