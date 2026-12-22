#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""合成视频自测 (2026-12-22 写): aruco_track.py + mocap_compare.py 在没有真机的情况下先证明“算得对”。
做什么:
  ⓪ 旋转 / 四元数 / 欧拉角 / PnP 小函数的数值自检 (随机旋转往返、四元数平均、已知姿态的欧拉角、无噪声角点的 PnP 复原)。
  ① 用已知的相机内参和已知的轨迹, 合成一段 1920×1080 / 30 fps 的视频: 地上一张不动的参考码, 鸭子码 (平贴朝上, 离地 0.12 m) 按
     “站立 → 直走 0.8 m → 原地转 90° → 再直走 0.45 m” 运动, 带一点起伏和晃动, 中间有三段被挡住; 加噪声、轻微模糊、再过一遍 mp4 压缩。
  ② 用 aruco_track.py 跟踪这段视频, 和真值逐帧比。**合格线在看结果之前就按精度预算定好** (不是先跑再拍):
       角点亚像素误差按 0.15 px 算 → 距离误差 ≈ 0.15 px / 码在图上的边长 (px) × 距离; 朝向误差 ≈ 0.15 px × √2 / 长边 (px)。
       脚本用真值投影算出这两个预算, 要求 RMS < 2 × 预算、最大 < 5 × 预算。
  ③ 故意把焦距给错 10% 再跑一遍, 量出“焦距不准会带来多大误差” (只报告, 不判定)。
  ④ 用真值造一份假的 odom.npz (位移 ×0.70 模拟“支撑脚打滑、里程计只量到七成”, 航向加漂移, 位置带 1.5 mm 白噪声, 比视频早 2.5 s 开始),
     跑 mocap_compare.py: 应当对出 2.5 s 的偏移、0.70 的路程比、给进去的航向漂移。漂移给 +6 °/min 和 0 各跑一次 (0 那次用来看估计的底噪)。
       漂移的合格线按“折合到整段的度数”算 (整段 < 1°): 10 s 的片子本来就分辨不了几 °/min —— 朝向有 0.3° 的系统偏差时, 10 s 就是 1.8 °/min。
  ⑤ --estimate-focal: 合成一张“码正对镜头、距离 1 m”的图, 应当量回真焦距 (±1%)。
  ⑥ --lever-mm (躯干中心不在码原点上) 和 --start/--end (只处理一段): 输出应当和整段的结果对得上。
环境: aruco_venv (opencv + numpy + matplotlib):  E:\duck_work\aruco_venv\Scripts\python.exe decel_fall\aruco_selftest.py [--cam-z 1.5] [--tag 名字] [--no-compare]
     --cam-z 换相机高度 (俯角跟着变), 配合 --tag 把产物放到子目录; --no-compare 只做跟踪 (扫相机高度用)
产物: sessions\mocap_selftest[\<tag>]\synth.mp4 / truth.csv / track_*.csv|json / track_draw.mp4 / fake_odom*\odom.npz / compare*.json|png / selftest.json
退出码: 0 = 全部通过; 1 = 有不通过的"""
import argparse
import csv
import importlib.util
import json
import math
import subprocess
import sys
import time
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
BASE = HERE / "sessions" / "mocap_selftest"
OUT = BASE
W, H, FPS = 1920, 1080, 30.0
F = 1500.0                                   # 真焦距 (px); 水平视场角 ≈ 65°, 相当于手机主摄
CAM_POS, CAM_TGT = np.array([0.40, -1.60, 1.50]), np.array([0.45, 0.30, 0.05])     # 默认: 相机架高 1.5 m, 俯角约 36° (平贴朝上的码才看得全)
T_VIDEO0 = 2.5                               # 视频从假里程计的第 2.5 s 开始, 长 10 s
T_END = 12.5
DUCK_ID, REF_ID, DUCK_MM, REF_MM = 0, 1, 80.0, 120.0
QUIET = 0.25                                 # 码四周留白 (码边长的比例)
OMAP_SCALE, DRIFTS, OMAP_NOISE = 0.70, (6.0, 0.0), 0.0015     # 假里程计: 位移只量到 0.70; 航向漂移 (°/min) 两种; 位置白噪声 σ (米)
CORNER_PX = 0.15                             # 角点亚像素误差 (预算用)
HIDDEN = ((5.2, 5.6), (8.3, 8.45), (11.2, 11.9))            # 鸭子码被挡住的时间段 (假里程计时间轴)
TOL = dict(offset_s=1.0 / FPS, ratio=0.02, drift_over_clip_deg=1.0, lever_mm=0.3, focal_rel=0.01, crop_mm=3.0)
#            对时 < 1 帧; 路程比 ±0.02; 漂移折合整段 < 1°; 杠杆平移 < 0.3 mm (csv 只写到 0.1 mm); 焦距 ±1%; 截段和整段的位置差 < 3 mm


def load(name):
    spec = importlib.util.spec_from_file_location(name, HERE / (name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def Rz(deg):
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    return np.array([[c, -s, 0.0], [s, c, 0.0], [0.0, 0.0, 1.0]])


def traj(t):
    """假里程计时间轴上的轨迹 → (位置 米, 航向 deg)。站立 → 直走 → 转 90° → 再直走。"""
    if t < 3.5:
        p, psi = np.zeros(3), 0.0
    elif t < 7.5:
        p, psi = np.array([0.2 * (t - 3.5), 0.0, 0.0]), 0.0
    elif t < 9.5:
        p, psi = np.array([0.8, 0.0, 0.0]), 90.0 * (t - 7.5) / 2.0
    else:
        p, psi = np.array([0.8, 0.15 * (t - 9.5), 0.0]), 90.0
    moving = 3.5 < t < 7.5 or t > 9.5
    p = p + np.array([0.0, 0.0, 0.12 + (0.003 * math.sin(2 * math.pi * 2.5 * t) if moving else 0.0)])
    return p, psi


def marker_R(psi, t, moving):
    """码的姿态 = 航向 + 一点晃动 (行走时俯仰 ±1.5°、横滚 ±2°)。"""
    w = 1.0 if moving else 0.15
    ph = 2 * math.pi * 2.5 * t
    a, b = math.radians(2) * w * math.sin(ph), math.radians(1.5) * w * math.cos(ph)
    Rx = np.array([[1, 0, 0], [0, math.cos(a), -math.sin(a)], [0, math.sin(a), math.cos(a)]])
    Ry = np.array([[math.cos(b), 0, math.sin(b)], [0, 1, 0], [-math.sin(b), 0, math.cos(b)]])
    return Rz(psi) @ Ry @ Rx


def camera_at(pos, tgt):
    """相机在 pos、看着 tgt → (世界→相机的旋转 R, 相机位置在相机系的平移 t)。相机 x 向右、y 向下、z 向前。"""
    f = tgt - pos
    f = f / np.linalg.norm(f)
    x = np.cross(f, np.array([0.0, 0.0, 1.0]))
    x = x / np.linalg.norm(x)
    y = np.cross(f, x)
    R = np.stack([x, y, f])
    return R, -R @ pos


def camera():
    return camera_at(CAM_POS, CAM_TGT)


def project(P, R, t):
    Pc = (R @ P.T).T + t
    uv = np.stack([F * Pc[:, 0] / Pc[:, 2] + W / 2, F * Pc[:, 1] / Pc[:, 2] + H / 2], axis=1)
    return uv, Pc


def quad_pts(side_m, with_quiet):
    h = side_m / 2.0 * (1 + 2 * QUIET if with_quiet else 1.0)
    return np.array([[-h, h, 0.0], [h, h, 0.0], [h, -h, 0.0], [-h, -h, 0.0]])       # 左上、右上、右下、左下 (= aruco_track.obj_points 的顺序)


def marker_image(dictionary, mid):
    img = cv2.aruco.generateImageMarker(dictionary, mid, 400, borderBits=1)
    n, pad = img.shape[0], int(round(img.shape[0] * QUIET))
    big = np.full((n + 2 * pad, n + 2 * pad), 255, np.uint8)          # 四周留白: 没有留白检测器会把码边界吃掉
    big[pad:pad + n, pad:pad + n] = img
    return big


def render(frame_idx, imgs, R, t, rng):
    tt = T_VIDEO0 + frame_idx / FPS
    p, psi = traj(tt)
    moving = 3.5 < tt < 7.5 or tt > 9.5
    canvas = np.repeat(np.repeat(np.linspace(185, 225, H)[:, None, None], W, axis=1).astype(np.uint8), 3, axis=2)
    for x0 in np.linspace(-0.5, 1.5, 7):                               # 地面纹理: 几条深色胶带
        uv, Pc = project(np.array([[x0, -1.0, 0.0], [x0 + 0.012, -1.0, 0.0], [x0 + 0.012, 1.5, 0.0], [x0, 1.5, 0.0]]), R, t)
        if (Pc[:, 2] > 0).all():
            cv2.fillPoly(canvas, [uv.astype(np.int32)], (150, 150, 150))
    items = [(imgs[REF_ID], np.eye(3), np.zeros(3), REF_MM)]
    hidden = any(a <= tt <= b for a, b in HIDDEN)
    if not hidden:
        items.append((imgs[DUCK_ID], marker_R(psi, tt, moving), p, DUCK_MM))
    for mimg, R_m, t_m, mm in items:
        uv, Pc = project((R_m @ quad_pts(mm / 1000.0, True).T).T + t_m, R, t)
        if not (Pc[:, 2] > 0).all():
            continue
        n = mimg.shape[0]
        src = np.array([[0, 0], [n - 1, 0], [n - 1, n - 1], [0, n - 1]], np.float32)
        Hm = cv2.getPerspectiveTransform(src, uv.astype(np.float32))
        warped = cv2.warpPerspective(mimg, Hm, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=0)
        mask = cv2.warpPerspective(np.full_like(mimg, 255), Hm, (W, H), flags=cv2.INTER_NEAREST, borderMode=cv2.BORDER_CONSTANT, borderValue=0)
        canvas[mask > 0] = cv2.cvtColor(warped, cv2.COLOR_GRAY2RGB)[mask > 0]
    out = cv2.GaussianBlur(canvas, (0, 0), 0.7)                        # 镜头 + 去马赛克的模糊
    out = np.clip(out.astype(np.float64) + rng.normal(0, 2.0, out.shape), 0, 255).astype(np.uint8)
    return out, hidden, p, psi


def focal_image(dictionary, rng):
    """⑤ 用: 80 mm 的码正对镜头、离镜头 1 m、摆在画面正中 → 理论边长 1500 × 0.08 / 1.0 = 120 px。"""
    img = marker_image(dictionary, DUCK_ID)
    n, side = img.shape[0], F * DUCK_MM / 1000.0 * (1 + 2 * QUIET)
    c = np.array([W / 2, H / 2])
    M = cv2.getPerspectiveTransform(np.array([[0, 0], [n - 1, 0], [n - 1, n - 1], [0, n - 1]], np.float32),
                                    np.array([c + [-side / 2, -side / 2], c + [side / 2, -side / 2], c + [side / 2, side / 2], c + [-side / 2, side / 2]], np.float32))
    canvas = np.full((H, W), 205, np.uint8)
    warped = cv2.warpPerspective(img, M, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=205)
    mask = cv2.warpPerspective(np.full_like(img, 255), M, (W, H), flags=cv2.INTER_NEAREST, borderMode=cv2.BORDER_CONSTANT, borderValue=0)
    canvas[mask > 0] = warped[mask > 0]
    out = cv2.GaussianBlur(canvas, (0, 0), 0.7)
    return np.clip(out.astype(np.float64) + rng.normal(0, 2.0, out.shape), 0, 255).astype(np.uint8)


def read_track(p):
    return np.genfromtxt(p, delimiter=",", names=True, dtype=None, encoding="utf-8")


def run(args):
    r = subprocess.run([sys.executable, "-W", "error"] + [str(a) for a in args], capture_output=True, text=True, encoding="utf-8", errors="replace")
    for line in (r.stdout + r.stderr).strip().split("\n"):
        print("    " + line[:220])
    assert r.returncode == 0, "%s 退出码 %d" % (Path(str(args[0])).name, r.returncode)
    return r.stdout


def unit_checks():
    """⓪ 小函数数值自检。返回 {名字: 最大偏差}。"""
    tr = load("aruco_track")
    rng = np.random.default_rng(0)
    worst = 0.0
    for _ in range(3000):                                              # 随机旋转: 矩阵 → 四元数 → 矩阵 → 四元数 往返
        q = rng.normal(size=4)
        q /= np.linalg.norm(q)
        q2 = tr.R_to_quat(tr.quat_to_R(q))
        worst = max(worst, float(np.abs(q2 - (q if np.dot(q, q2) >= 0 else -q)).max()))
    q0 = np.array([math.cos(0.3), 0.0, 0.0, math.sin(0.3)])
    R0 = tr.quat_to_R(q0)
    qs = [tr.R_to_quat(R0 @ tr.quat_to_R(np.r_[1.0, rng.normal(scale=0.02, size=3)])) for _ in range(60)]
    qm = tr.mean_quat(qs)
    mean_err = float(np.linalg.norm(qm - (q0 if np.dot(qm, q0) >= 0 else -q0)))
    assert mean_err <= max(np.linalg.norm(q - (q0 if np.dot(q, q0) >= 0 else -q0)) for q in qs) + 1e-12, "mean_quat 跑到成员范围之外"
    e_flat = tr.euler_of(Rz(-73.0))                                    # 平贴朝上: 只有 yaw
    # 绕码 y 轴转 −30° (右手定则: 这样码 x 轴才是抬起来的; +30° 是 x 轴朝下扎)
    e_tilt = tr.euler_of(tr.quat_to_R(np.array([math.cos(math.radians(15)), 0.0, -math.sin(math.radians(15)), 0.0])))
    assert abs(e_flat[0] + 73.0) < 1e-9 and abs(e_flat[1]) < 1e-9 and abs(e_flat[2]) < 1e-9, "euler_of 平贴: %s" % (e_flat,)
    assert abs(e_tilt[0]) < 1e-9 and abs(e_tilt[1] - 30.0) < 1e-9 and abs(e_tilt[2] - 30.0) < 1e-9, "euler_of 抬 30°: %s" % (e_tilt,)
    K = np.array([[F, 0, W / 2], [0, F, H / 2], [0, 0, 1.0]])
    Rt, tt = tr.quat_to_R(np.r_[1.0, rng.normal(scale=0.3, size=3)]), np.array([0.05, 0.02, 2.0])
    obj = tr.obj_points(0.08)
    pts, _ = cv2.projectPoints(obj, cv2.Rodrigues(Rt)[0], tt, K, None)
    sol = tr.pose_all(obj, pts.reshape(4, 2), K)[0]
    pnp_R = float(np.abs(tr.rvec_to_R(sol[0]) - Rt).max())
    pnp_t = float(np.abs(sol[1] - tt).max())
    # 镜像解的挑法: 相机在 (0.3, −1.6, 1.5) 斜着看一张平铺在原点的码 → 两个解都贴合得上, 只有“法线朝上”那个的朝向是对的
    Rc, tc = camera_at(np.array([0.30, -1.60, 1.50]), np.zeros(3))
    pts2, _ = cv2.projectPoints(obj, cv2.Rodrigues(Rc)[0], tc, K, None)
    sols = tr.pose_all(obj, pts2.reshape(4, 2) + rng.normal(0, 0.3, (4, 2)), K)
    zs = [float((Rc.T @ tr.rvec_to_R(s[0]))[2, 2]) for s in sols]
    bi, rule = tr.pick_duck(sols, Rc.T, None, True)
    yaw_pick = tr.euler_of(Rc.T @ tr.rvec_to_R(sols[bi][0]))[0]
    res = dict(quat_roundtrip_max_abs=worst, mean_quat_err=mean_err, pnp_rot_max_abs=pnp_R, pnp_t_m=pnp_t, pnp_reproj_px=sol[2],
               mirror=dict(n_sol=len(sols), normal_z=[round(z, 3) for z in zs], reproj_px=[round(s[2], 3) for s in sols], rule=rule, yaw_deg=yaw_pick))
    print("⓪ 小函数自检: 旋转↔四元数往返最大偏差 %.1e; 四元数平均偏差 %.1e; 无噪声 PnP 复原 旋转 %.1e / 位置 %.1e m; 镜像解 %d 个 (法线 z %s, 重投影 %s px)" % (
        worst, mean_err, pnp_R, pnp_t, len(sols), ["%+.2f" % z for z in zs], ["%.2f" % s[2] for s in sols]))
    assert worst < 1e-9 and pnp_R < 1e-6 and pnp_t < 1e-9, "小函数自检不过"
    assert len(sols) == 2 and max(zs) > 0.9 and min(zs) < 0.5 and rule == "up" and abs(yaw_pick) < 0.5, "镜像解挑法不对: z=%s rule=%s yaw=%.2f" % (zs, rule, yaw_pick)
    return res


def main():
    global CAM_POS, OUT
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="ArUco 动捕 + 里程计比对 的合成视频自测")
    ap.add_argument("--cam-z", type=float, default=1.5, help="相机高度 (米); 默认 1.5")
    ap.add_argument("--tag", default="", help="产物放到 sessions\\mocap_selftest\\<tag>\\ 下")
    ap.add_argument("--no-compare", action="store_true", help="只做跟踪 (④ 不跑)")
    a = ap.parse_args()
    CAM_POS = np.array([CAM_POS[0], CAM_POS[1], a.cam_z])
    OUT = BASE / a.tag if a.tag else BASE
    OUT.mkdir(parents=True, exist_ok=True)
    summary = dict(created=time.strftime("%Y-%m-%d %H:%M:%S"), cam_z_m=a.cam_z, unit=unit_checks())
    rng = np.random.default_rng(1222)
    dictionary = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50)
    imgs = {DUCK_ID: marker_image(dictionary, DUCK_ID), REF_ID: marker_image(dictionary, REF_ID)}
    R, t = camera()
    n_frames = int(round((T_END - T_VIDEO0) * FPS))
    vw = cv2.VideoWriter(str(OUT / "synth.mp4"), cv2.VideoWriter_fourcc(*"mp4v"), FPS, (W, H))
    assert vw.isOpened(), "写不了 synth.mp4"
    truth, sides = [], []
    for i in range(n_frames):
        frame, hidden, p, psi = render(i, imgs, R, t, rng)
        vw.write(frame)
        truth.append((i, T_VIDEO0 + i / FPS, 0 if hidden else 1, p[0], p[1], p[2], psi))
        uv, Pc = project((marker_R(psi, T_VIDEO0 + i / FPS, True) @ quad_pts(DUCK_MM / 1000.0, False).T).T + p, R, t)
        sides.append([np.linalg.norm(uv[1] - uv[0]), np.linalg.norm(uv[2] - uv[1]), np.linalg.norm(Pc[0])])
    vw.release()
    with open(OUT / "truth.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["frame", "t_odom", "visible", "x_m", "y_m", "z_m", "yaw_deg"])
        w.writerows(truth)
    sides = np.array(sides)
    elev = math.degrees(math.atan2(CAM_POS[2] - 0.12, math.hypot(CAM_POS[0] - 0.4, CAM_POS[1] - 0.3)))
    short, long_ = np.minimum(sides[:, 0], sides[:, 1]), np.maximum(sides[:, 0], sides[:, 1])
    # ---- 精度预算 (看结果之前先定): 距离 ≈ 0.15 px / 短边 px × 距离; 朝向 ≈ 0.15 px × √2 / 长边 px ----
    pos_budget_mm = 1000 * float(np.median(CORNER_PX / short * sides[:, 2]))
    yaw_budget_deg = math.degrees(float(np.median(CORNER_PX * math.sqrt(2) / long_)))
    print("① 合成视频: %s, %d 帧 (%.0f fps), 焦距 %.0f px, 相机 %s → %s (俯角约 %.0f°); 鸭子码 %d 号 %.0f mm (图上长边 %.0f × 短边 %.0f px, 距离 %.1f m); 参考码 %d 号 %.0f mm; 被挡 %d 帧" % (
        OUT / "synth.mp4", n_frames, FPS, F, CAM_POS.tolist(), CAM_TGT.tolist(), elev, DUCK_ID, DUCK_MM, long_.mean(), short.mean(),
        sides[:, 2].mean(), REF_ID, REF_MM, sum(1 for r in truth if not r[2])))
    print("   精度预算 (角点 0.15 px): 位置 %.1f mm → 合格 RMS < %.0f、最大 < %.0f; 朝向 %.2f° → 合格 RMS < %.2f、最大 < %.2f" % (
        pos_budget_mm, 2 * pos_budget_mm, 5 * pos_budget_mm, yaw_budget_deg, 2 * yaw_budget_deg, 5 * yaw_budget_deg))
    tr = HERE / "aruco_track.py"
    truth = np.array(truth)
    for tag, f in (("track_true", F), ("track_f110", F * 1.10)):
        if tag == "track_f110":
            print("③ aruco_track (焦距给错 +10%, 只报告)")
        else:
            print("② aruco_track (焦距给对)")
        args = [tr, OUT / "synth.mp4", "--out", OUT / tag, "--focal-px", f, "--marker-mm", DUCK_MM, "--ref-mm", REF_MM, "--id", DUCK_ID, "--ref-id", REF_ID]
        if tag == "track_true":
            args += ["--draw", OUT / "track_draw.mp4"]
        run(args)
        rows = read_track(OUT / (tag + ".csv"))
        assert len(rows) == n_frames, "csv 行数 %d ≠ 帧数 %d" % (len(rows), n_frames)
        assert np.array_equal(rows["frame"], np.arange(n_frames)), "frame 列不是 0..N-1"
        ok = rows["ok"] > 0
        vis = truth[:, 2] > 0
        dxy = 1000 * np.hypot(rows["x_m"][ok] - truth[ok, 3], rows["y_m"][ok] - truth[ok, 4])
        dz = 1000 * (rows["z_m"][ok] - truth[ok, 5])
        dyaw = (rows["yaw_deg"][ok] - truth[ok, 6] + 180.0) % 360.0 - 180.0
        stat = dict(n_ok=int(ok.sum()), xy_rms_mm=float(np.sqrt(np.mean(dxy ** 2))), xy_p95_mm=float(np.percentile(dxy, 95)), xy_max_mm=float(dxy.max()),
                    z_rms_mm=float(np.sqrt(np.mean(dz ** 2))), yaw_rms_deg=float(np.sqrt(np.mean(dyaw ** 2))), yaw_max_deg=float(np.abs(dyaw).max()),
                    missed_visible=int((vis & ~ok).sum()), false_hits=int((~vis & ok).sum()), reproj_px_median=float(np.median(rows["reproj_px"][ok])),
                    marker_px=[float(long_.mean()), float(short.mean())], elev_deg=elev)
        print("   位置误差: RMS %.1f mm, p95 %.1f, 最大 %.1f; 高度 RMS %.1f mm; 朝向 RMS %.2f°, 最大 %.2f°; 该检到却没检到 %d 帧, 不该有却检到 %d 帧" % (
            stat["xy_rms_mm"], stat["xy_p95_mm"], stat["xy_max_mm"], stat["z_rms_mm"], stat["yaw_rms_deg"], stat["yaw_max_deg"], stat["missed_visible"], stat["false_hits"]))
        if tag == "track_true":
            passed = (stat["xy_rms_mm"] < 2 * pos_budget_mm and stat["xy_max_mm"] < 5 * pos_budget_mm and stat["yaw_rms_deg"] < 2 * yaw_budget_deg
                      and stat["yaw_max_deg"] < 5 * yaw_budget_deg and stat["false_hits"] == 0 and stat["missed_visible"] == 0)
            print("   → %s" % ("通过" if passed else "不通过"))
            summary["track_true"] = dict(stat, pos_budget_mm=pos_budget_mm, yaw_budget_deg=yaw_budget_deg)
            summary["passed"] = dict(track=bool(passed))
        else:
            summary["track_focal_plus_10pct"] = stat
    if a.no_compare:
        (OUT / "selftest.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
        print("总结 (--no-compare): 跟踪 %s" % ("通过" if summary["passed"]["track"] else "不通过"))
        return 0 if summary["passed"]["track"] else 1
    # ⑤ 焦距估计
    cv2.imencode(".png", focal_image(dictionary, rng))[1].tofile(str(OUT / "focal_check.png"))
    print("⑤ --estimate-focal (合成的“码正对镜头 1 m”图, 真焦距 %.0f px)" % F)
    out5 = run([tr, "--estimate-focal", OUT / "focal_check.png", "--dist-m", "1.0", "--marker-mm", DUCK_MM, "--id", DUCK_ID])
    f_est = float([w for w in out5.split() if w.replace(".", "").isdigit() and float(w) > 200][0])
    ok5 = abs(f_est / F - 1.0) < TOL["focal_rel"]
    print("   量回 %.0f px (允许 ±%d%%) → %s" % (f_est, round(100 * TOL["focal_rel"]), "通过" if ok5 else "不通过"))
    summary["focal_estimate_px"] = f_est
    # ⑥ 杠杆 + 截一段
    print("⑥ --lever-mm 40,0,0 (躯干中心在码前方 40 mm) 和 --start 2 --end 4.9")
    run([tr, OUT / "synth.mp4", "--out", OUT / "track_lever", "--focal-px", F, "--marker-mm", DUCK_MM, "--ref-mm", REF_MM, "--id", DUCK_ID, "--ref-id", REF_ID, "--lever-mm", "40,0,0"])
    run([tr, OUT / "synth.mp4", "--out", OUT / "track_crop", "--focal-px", F, "--marker-mm", DUCK_MM, "--ref-mm", REF_MM, "--id", DUCK_ID, "--ref-id", REF_ID, "--start", "2", "--end", "4.9"])
    full = read_track(OUT / "track_true.csv")
    lev = read_track(OUT / "track_lever.csv")
    okL = full["ok"] > 0
    # 期望平移 = 杠杆转到世界系后的水平分量, 用跟踪器自己报的 yaw / pitch 算 (真值 yaw 和测得 yaw 差到 0.9° 时, 40 mm 的杠杆就差 0.65 mm —— 那是朝向噪声, 不是杠杆错)
    cp = np.cos(np.radians(full["pitch_deg"][okL]))
    exp = np.stack([0.04 * cp * np.cos(np.radians(full["yaw_deg"][okL])), 0.04 * cp * np.sin(np.radians(full["yaw_deg"][okL]))], axis=1)
    got = np.stack([lev["x_m"][okL] - full["x_m"][okL], lev["y_m"][okL] - full["y_m"][okL]], axis=1)
    lever_err = float(np.max(np.abs(got - exp))) * 1000
    crop = read_track(OUT / "track_crop.csv")
    k0, k1 = int(round(2 * FPS)), int(math.floor(4.9 * FPS))
    sel = (full["frame"] >= k0) & (full["frame"] <= k1)
    full_sel = full[sel]                                                  # 整段结果里对应的那 88 帧
    okC = crop["ok"] > 0
    assert np.array_equal(crop["frame"], full_sel["frame"]), "截段的帧号和整段对不上"
    crop_err = float(np.max(np.hypot(crop["x_m"][okC] - full_sel["x_m"][okC], crop["y_m"][okC] - full_sel["y_m"][okC]))) * 1000
    ok6 = lever_err < TOL["lever_mm"] and len(crop) == k1 - k0 + 1 and int(crop["frame"][0]) == k0 and int(crop["frame"][-1]) == k1 and crop_err < TOL["crop_mm"]
    print("   杠杆: 输出相对整段平移了 (40 mm × 朝向), 最大偏差 %.2f mm (允许 < %.1f); 截段: %d 行, 帧 %d–%d, 和整段位置最大差 %.2f mm (允许 < %.0f) → %s" % (
        lever_err, TOL["lever_mm"], len(crop), int(crop["frame"][0]), int(crop["frame"][-1]), crop_err, TOL["crop_mm"], "通过" if ok6 else "不通过"))
    summary["lever_max_err_mm"] = lever_err
    summary["crop_max_err_mm"] = crop_err
    summary["passed"]["focal"] = bool(ok5)
    summary["passed"]["lever_crop"] = bool(ok6)
    # ④ 假里程计 + 比对
    cmp_ = HERE / "mocap_compare.py"
    wall0 = time.mktime(time.strptime("2026-12-22 02:00:00", "%Y-%m-%d %H:%M:%S"))
    summary["compare"] = []
    all_ok = summary["passed"]["track"] and ok5 and ok6
    for k, drift in enumerate(DRIFTS):
        od = OUT / ("fake_odom" if k == 0 else "fake_odom_drift0")
        od.mkdir(exist_ok=True)
        t_od = np.sort(np.clip(np.arange(0.0, T_END + 1e-9, 0.02) + rng.normal(0, 0.003, int(T_END / 0.02) + 1), 0.0, T_END))       # 时间戳抖动 ±3 ms
        P = np.array([traj(float(x))[0] for x in t_od])
        psi = np.array([traj(float(x))[1] for x in t_od])
        xy = OMAP_SCALE * (P[:, :2] - P[0, :2]) + rng.normal(0, OMAP_NOISE, (len(t_od), 2))
        yaw_un = psi + drift * (t_od - t_od[0]) / 60.0 + rng.normal(0, 0.15, len(t_od))
        np.savez_compressed(od / "odom.npz", wall=wall0 + t_od, x=xy[:, 0], y=xy[:, 1], yaw=yaw_un % 360.0, yaw_un=yaw_un)
        print("④ mocap_compare (假里程计: 位移 ×%.2f, 航向漂 %+.1f °/min, 位置白噪声 %.1f mm, 比视频早 %.1f s 开始; --t0 故意给晚 3 s)" % (
            OMAP_SCALE, drift, 1000 * OMAP_NOISE, T_VIDEO0))
        out = OUT / ("compare" if k == 0 else "compare_drift0")
        run([cmp_, od, OUT / "track_true.csv", "--t0", time.strftime("%m-%d %H:%M:%S", time.localtime(wall0 + T_VIDEO0 + 3.0)), "--search", "12", "--out", out])
        res = json.loads(Path(str(out) + ".json").read_text(encoding="utf-8"))
        got = dict(offset_s=res["align"]["offset_s"], corr=res["align"]["corr"], ratio=res["path_ratio"], drift_deg_per_min=res["yaw"]["drift_deg_per_min"],
                   window_s=res["window"]["duration_s"])
        over = (got["drift_deg_per_min"] - drift) * got["window_s"] / 60.0          # 漂移估计的误差折合到整段是多少度
        ok4 = abs(got["offset_s"] - T_VIDEO0) < TOL["offset_s"] and abs(got["ratio"] - OMAP_SCALE) < TOL["ratio"] and abs(over) < TOL["drift_over_clip_deg"]
        print("   对时 %.3f s (真值 %.1f, 允许 ±%.3f = 1 帧, 相关 %.2f); 路程比 %.3f (真值 %.2f, 允许 ±%.2f); 航向漂移 %+.2f °/min (真值 %+.1f; 差折合整段 %+.2f°, 允许 < %.1f°) → %s" % (
            got["offset_s"], T_VIDEO0, TOL["offset_s"], got["corr"], got["ratio"], OMAP_SCALE, TOL["ratio"], got["drift_deg_per_min"], drift, over,
            TOL["drift_over_clip_deg"], "通过" if ok4 else "不通过"))
        summary["compare"].append(dict(dir=od.name, expected_offset_s=T_VIDEO0, expected_ratio=OMAP_SCALE, expected_drift=drift, drift_err_over_clip_deg=over, passed=bool(ok4), **got))
        all_ok = all_ok and ok4
    summary["passed"]["compare"] = all(c["passed"] for c in summary["compare"])
    summary["passed"]["all"] = bool(all_ok)
    (OUT / "selftest.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    print("总结: %s; 已写出 %s" % ("全部通过" if all_ok else "有不通过: " + "、".join(k for k, v in summary["passed"].items() if not v), OUT / "selftest.json"))
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
