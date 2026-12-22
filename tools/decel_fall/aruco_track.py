#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""ArUco 动捕 (Step 2 里程计的外部标定; 2026-12-22 写; 只读): 一段固定机位的视频 → 鸭子身上那个码逐帧的世界系位置和朝向。
为什么: 腿部里程计 (bb_odom.py) 给出的前进量只是下界, 行走速度只有指令的 0.54–0.83 倍 —— 要分清“鸭子没走出去”还是“支撑脚向后打滑”,
      得有一个不依赖鸭子的外部位置参考。ArUco 码零硬件: 打印两张纸、一台手机 / 摄像头。

【怎么摆 (口径, 都要满足)】
  • 参考码 (--ref-id, 默认 1): 平贴在地面上、码面朝上, 放在鸭子活动范围旁边、全程在画面里。**世界坐标系就是它**: 码的 x 轴 = 世界 +x,
    码的 y 轴 = 世界 +y (都在地面里), 码面法线 = 竖直向上。整段里相机和参考码都不能动 (脚本会取全程中位当相机位姿)。
    离鸭子活动的路线近一点: 焦距有偏差时, 误差 = 偏差比例 × “鸭子到参考码的距离”。
  • 鸭子码 (--id, 默认 0): 贴在躯干上 (不要贴头上 —— 头会自己转)。**码的 x 轴对准鸭头方向**; 平贴朝上 (默认按这种处理) 或竖贴在侧面都行。
    码原点不在躯干轴上时用 --lever-mm 给出“躯干中心在码坐标系里的坐标”, 输出的就是躯干中心的轨迹 (默认 0 = 就是码原点)。
  • 相机要架高、俯角 ≥ 30° (合成视频自测: 俯角 36° 时 80 mm 的码在 2.2 m 处是 47×44 px, 位置 RMS 9 mm)。俯角越低, 平贴的码越扁, 越分不清姿态。
  • 相机内参: 默认按水平视场角 --hfov-deg 63° 估一个焦距 (手机主摄 / 网络摄像头量级)。**焦距差 10% 会带来厘米级误差** (自测: 鸭子离参考码
    0.9 m 时最大 70 mm, 朝向偏 0.6–1.6°), 正式录之前用 --estimate-focal 量一次: 用**同一套录像设置**把码正对镜头放在已知距离 --dist-m 处录一段,
    截一帧来量 (手机录像的防抖会裁切放大画面, 拍照量出来的焦距不能直接用)。量完拿正式录像跑一遍, 看“相机在世界系里的高度”和实际架的高度
    差多少 (自测: 焦距多给 10%, 1.50 m 的相机读成 1.64 m, 码的高度 0.121 读成 0.112) —— 差得多就是焦距不对。

【平面位姿的镜像解 (2026-12-22 自测查出来的)】一张平面码只有 4 个角点, 解位姿时有一个和真解几乎一样贴合的“镜像解”:
      位置基本不变, 朝向差 100° 以上 (自测 260 帧里 1 帧, 重投影误差反而更小)。只看误差挑不出来。这里的处理:
      参考码 = 全程取中位 + 把离群的候选拔掉; 鸭子码 = ① 码面法线在 世界系 里朝上的那个 (--normal up, 默认; 竖贴的码要给 --normal none)
      → ② 和上一帧连续的 → ③ 重投影误差最小的。csv 的 branch / rule 两列记了每帧用的是哪个解、哪条规则。

【输出】<out>.csv: frame, t_s (从视频第 0 帧起), ok, x_m, y_m, z_m (世界系, 米), yaw_deg (码 x 轴在地面上的投影的方向, 逆时针为正),
      pitch_deg (码 x 轴抬起的角度), roll_deg (码法线偏离竖直的角度), reproj_px, n_sol (候选解个数), branch (选了第几个, 0 = 误差最小), rule,
      ref_reproj_px, n_det
      <out>.json: 视频路径 / fps / 帧数 / 内参 / 码尺寸 / 杠杆 / 字典 / 参考码位姿 / 创建时间 —— 比对脚本和记录都要引用
      --draw xx.mp4: 把检测到的码框 / 坐标轴 / 编号画上去另存一段, 肉眼复核有没有丢检
【环境】用独立的 aruco_venv 跑 (opencv-python-headless), 不要装进训练环境:
      E:\duck_work\aruco_venv\Scripts\python.exe decel_fall\aruco_track.py <视频> --out <前缀> [...]
【用法】
  aruco_track.py <视频> --out sessions\mocap\xx [--marker-mm 60 --ref-mm 60 --dict 4X4_50 --id 0 --ref-id 1] [--normal up|none]
        [--hfov-deg 63 | --focal-px 1500 | --intrinsics k.json] [--lever-mm 0,0,0] [--start 0 --end 9999] [--draw xx.mp4]
  aruco_track.py --estimate-focal <图片> --dist-m 1.0 [--marker-mm 60]
  aruco_track.py --print <目录> [--marker-mm 60 --ref-mm 120 --id 0 --ref-id 1]      生成可打印的码 (带 100 mm 校验尺)"""
import argparse
import csv
import json
import math
import sys
import time
from pathlib import Path

import cv2
import numpy as np

DICTS = {"4X4_50": "DICT_4X4_50", "4X4_100": "DICT_4X4_100", "5X5_50": "DICT_5X5_50", "6X6_250": "DICT_6X6_250", "7X7_1000": "DICT_7X7_1000"}
NORMAL_DZ = 0.2         # 两个候选解的法线 z 相差不到这个数, “法线朝上”就分不出来 → 退到连续性
CONT_GAP = 1.0          # 上一帧离当前帧超过这么多秒, 就不拿它当连续性依据


def marker_dict(name):
    return cv2.aruco.getPredefinedDictionary(getattr(cv2.aruco, DICTS[name]))


def make_detector(dictionary):
    p = cv2.aruco.DetectorParameters()
    p.cornerRefinementMethod = cv2.aruco.CORNER_REFINE_SUBPIX     # 角点亚像素: 位置精度直接取决于它
    p.cornerRefinementWinSize = 5
    return cv2.aruco.ArucoDetector(dictionary, p)


def obj_points(side):
    """码的四个角在码坐标系里 (米)。顺序 = OpenCV 检测输出的顺序: 左上、右上、右下、左下; 码坐标系 x 向右、y 向下、z 出码面。"""
    h = side / 2.0
    return np.array([[-h, h, 0.0], [h, h, 0.0], [h, -h, 0.0], [-h, -h, 0.0]], dtype=np.float64)


def reproj_err(obj, pts, K, dist, rvec, tvec):
    proj, _ = cv2.projectPoints(obj, rvec, tvec, K, dist)
    return float(np.sqrt(np.mean(np.sum((proj.reshape(-1, 2) - pts) ** 2, axis=1))))


def pose_all(obj, pts, K, dist=None):
    """码 → 相机的全部候选解。平面目标先用 IPPE 出两个解, 每个都拿迭代法抛光。返回 [(rvec, tvec, 误差 px)], 按重投影误差从小到大。"""
    res = cv2.solvePnPGeneric(obj, pts, K, dist, flags=cv2.SOLVEPNP_IPPE)
    sols = []
    for rv, tv in zip(res[1], res[2]):
        ok, rv, tv = cv2.solvePnP(obj, pts, K, dist, rv, tv, True, cv2.SOLVEPNP_ITERATIVE)
        if ok:
            rv, tv = rv.reshape(3), tv.reshape(3)
            sols.append((rv, tv, reproj_err(obj, pts, K, dist, rv, tv)))
    sols.sort(key=lambda s: s[2])
    return sols


def rvec_to_R(rvec):
    R, _ = cv2.Rodrigues(np.asarray(rvec, dtype=np.float64).reshape(3, 1))
    return R


def R_to_quat(R):
    """旋转矩阵 → 单位四元数 (w, x, y, z)。"""
    tr = float(np.trace(R))
    if tr > 0:
        s = math.sqrt(tr + 1.0) * 2
        return np.array([0.25 * s, (R[2, 1] - R[1, 2]) / s, (R[0, 2] - R[2, 0]) / s, (R[1, 0] - R[0, 1]) / s])
    i = int(np.argmax(np.diag(R)))
    j, k = (i + 1) % 3, (i + 2) % 3
    s = math.sqrt(max(1e-300, 1.0 + R[i, i] - R[j, j] - R[k, k])) * 2
    q = np.zeros(4)
    q[0] = (R[k, j] - R[j, k]) / s
    q[i + 1] = 0.25 * s
    q[j + 1] = (R[j, i] + R[i, j]) / s
    q[k + 1] = (R[k, i] + R[i, k]) / s
    return q


def quat_to_R(q):
    w, x, y, z = q / np.linalg.norm(q)
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                     [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])


def mean_quat(qs):
    """一组单位四元数取平均 (Markley: 特征向量法)。先统一半球。"""
    qs = np.array(qs)
    for i in range(1, len(qs)):
        if np.dot(qs[i], qs[0]) < 0:
            qs[i] = -qs[i]
    M = qs.T @ qs
    w, v = np.linalg.eigh(M)
    return v[:, int(np.argmax(w))]


def rot_angle_deg(Ra, Rb):
    return math.degrees(math.acos(max(-1.0, min(1.0, (float(np.trace(Ra.T @ Rb)) - 1.0) / 2.0))))


def euler_of(R):
    """码坐标系相对世界系的朝向 → (yaw, pitch, roll), 度。yaw = 码 x 轴在地面上的投影方向; pitch = 码 x 轴抬起角;
    roll = 码法线 (z 轴) 偏离竖直的角度 (0 = 码面水平朝上, 90 = 码面竖直)。"""
    x = R[:, 0]
    yaw = math.degrees(math.atan2(x[1], x[0]))
    pitch = math.degrees(math.asin(max(-1.0, min(1.0, x[2]))))
    roll = math.degrees(math.acos(max(-1.0, min(1.0, R[2, 2]))))
    return yaw, pitch, roll


def ref_pose(cands):
    """参考码全程不动 → 相机位姿取全程: 先按“误差最小的解”取平均, 再反复挑“离平均最近的候选”重算 (把偶发选到的镜像解换回去)。
    返回 (R_rc 相机→参考码, t_cr 参考码在相机系的平移, 重投影误差中位 px, 换掉的帧数)。"""
    qs_all = [[R_to_quat(rvec_to_R(s[0])) for s in c] for c in cands]
    q = mean_quat([x[0] for x in qs_all])
    chosen = [0] * len(cands)
    for _ in range(3):
        chosen = [int(np.argmax([abs(float(np.dot(qq, q))) for qq in x])) for x in qs_all]
        q = mean_quat([x[k] for x, k in zip(qs_all, chosen)])
    sel = [c[k] for c, k in zip(cands, chosen)]
    return quat_to_R(q), np.median(np.array([s[1] for s in sel]), axis=0), float(np.median([s[2] for s in sel])), int(sum(k != 0 for k in chosen))


def pick_duck(sols, R_rc, prev, normal_up):
    """鸭子码的候选里挑一个。① 法线朝上 (世界系 z 最大) → ② 和上一帧连续 → ③ 重投影误差最小。返回 (下标, 规则名)。"""
    if len(sols) == 1:
        return 0, "only"
    if normal_up:
        zs = [float((R_rc @ rvec_to_R(s[0]))[2, 2]) for s in sols]
        if max(zs) - min(zs) > NORMAL_DZ:
            return int(np.argmax(zs)), "up"
    if prev is not None:
        Rp, tp = prev
        sc = [rot_angle_deg(Rp, rvec_to_R(s[0])) + 1000.0 * float(np.linalg.norm(s[1] - tp)) for s in sols]      # 度 + 毫米
        return int(np.argmin(sc)), "cont"
    return 0, "reproj"


def intrinsics(a, W, H):
    """→ (K, dist)。dist = 畸变系数 (k1, k2, p1, p2[, k3]), 没给就是 None。"""
    dist = None
    if a.intrinsics:
        k = json.loads(Path(a.intrinsics).read_text(encoding="utf-8"))
        K = np.array(k["K"], dtype=np.float64).reshape(3, 3)
        if k.get("dist"):
            dist = np.array([float(v) for v in k["dist"]], dtype=np.float64)
    else:
        f = a.focal_px if a.focal_px else (W / 2.0) / math.tan(math.radians(a.hfov_deg) / 2.0)
        K = np.array([[f, 0, a.cx if a.cx is not None else W / 2.0], [0, f, a.cy if a.cy is not None else H / 2.0], [0, 0, 1]], dtype=np.float64)
    return K, dist


def estimate_focal(a):
    """一张图: 码正对镜头、距离已知 → 焦距 = 码在图上的边长(px) × 距离 / 码边长。
    图要用“和正式录像同一套设置录的视频里截的一帧”: 手机录像常开防抖 (画面被裁切放大), 录像的有效焦距和拍照的不一样。"""
    img = cv2.imdecode(np.fromfile(a.estimate_focal, dtype=np.uint8), cv2.IMREAD_GRAYSCALE)
    assert img is not None, "读不了图片: %s" % a.estimate_focal
    dictionary = marker_dict(a.dict)
    corners, ids, _ = make_detector(dictionary).detectMarkers(img)
    assert ids is not None and a.id in ids.tolist(), "这张图里没检测到 %d 号码" % a.id
    c = corners[int(np.where(ids.reshape(-1) == a.id)[0][0])].reshape(4, 2)
    sides = np.array([np.linalg.norm(c[1] - c[0]), np.linalg.norm(c[2] - c[1]), np.linalg.norm(c[3] - c[2]), np.linalg.norm(c[0] - c[3])])
    f = float(np.median(sides)) * a.dist_m / (a.marker_mm / 1000.0)
    print("图 %dx%d; 码边长 px: %.1f %.1f %.1f %.1f (四边相差 %.1f px, 应接近 0 —— 差得多说明码没正对镜头或有透视)" % (
        img.shape[1], img.shape[0], *sides, float(sides.max() - sides.min())))
    print("估计焦距 ≈ %.0f px (水平视场角 ≈ %.1f°): 录像分辨率相同的话加 --focal-px %.0f; 分辨率不同按宽度比例换算" % (
        f, math.degrees(2 * math.atan(img.shape[1] / 2.0 / f)), f))
    return 0


def print_markers(a):
    """生成可打印的码 (600 dpi): 码 + 25% 留白, 下面画一根 100 mm 的校验尺和几道 10 mm 刻度。边长 = 黑框外缘到外缘。"""
    out = Path(a.print)
    out.mkdir(parents=True, exist_ok=True)
    dictionary = marker_dict(a.dict)
    dpi, mm = 600.0, 600.0 / 25.4                     # 每毫米像素
    for mid, side in ((a.id, a.marker_mm), (a.ref_id, a.ref_mm or a.marker_mm)):
        n = int(round(side * mm))
        img = cv2.resize(cv2.aruco.generateImageMarker(dictionary, mid, 400, borderBits=1), (n, n), interpolation=cv2.INTER_AREA)
        pad = int(round(0.25 * n))
        H = n + 2 * pad + int(round(30 * mm))
        W = max(n + 2 * pad, int(round(100 * mm)) + pad)        # 宽度 = max(码+留白, 校验尺起点 + 100 mm); 120 mm 的码连留白 180 mm, A4 印得下
        page = np.full((H, W), 255, np.uint8)
        page[pad:pad + n, pad:pad + n] = img
        x0, y0 = pad, n + 2 * pad + int(round(8 * mm))          # 校验尺: 100 mm 横线, 每 10 mm 一道竖刻度
        cv2.line(page, (x0, y0), (x0 + int(round(100 * mm)), y0), 0, 6)
        for k in range(11):
            x = x0 + int(round(k * 10 * mm))
            cv2.line(page, (x, y0 - int(round(4 * mm))), (x, y0 + int(round(4 * mm))), 0, 4)
        cv2.putText(page, "id %d  %s  %.0f mm (black border, outer edge)   |<-- 100 mm -->|" % (mid, a.dict, side), (x0, y0 - int(round(7 * mm))),
                    cv2.FONT_HERSHEY_SIMPLEX, 1.6, 0, 4, cv2.LINE_AA)
        p = out / ("aruco_%s_id%d_%.0fmm_600dpi.png" % (a.dict, mid, side))
        cv2.imencode(".png", page)[1].tofile(str(p))
        print("已写出 %s (%d x %d px; 码 %d px = %.1f mm @600 dpi)" % (p, W, H, n, n / mm))
    print("打印时选“实际大小 / 不缩放”; 印完用尺量校验尺, 不是 100 mm 就按比例改 --marker-mm / --ref-mm (或重印)。")
    return 0


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="ArUco 动捕: 固定机位视频 → 鸭子码的世界系轨迹")
    ap.add_argument("video", nargs="?")
    ap.add_argument("--out", default=None, help="输出前缀: <out>.csv / <out>.json")
    ap.add_argument("--dict", default="4X4_50", choices=sorted(DICTS))
    ap.add_argument("--id", type=int, default=0, help="鸭子身上的码编号")
    ap.add_argument("--ref-id", type=int, default=1, help="地上不动的参考码编号")
    ap.add_argument("--marker-mm", type=float, default=60.0, help="鸭子码边长 (毫米)")
    ap.add_argument("--ref-mm", type=float, default=None, help="参考码边长 (毫米), 默认同鸭子码")
    ap.add_argument("--lever-mm", default="0,0,0", help="躯干中心在鸭子码坐标系里的坐标 (毫米, x,y,z; z 出码面)。默认 0: 轨迹就是码原点")
    ap.add_argument("--normal", default="up", choices=("up", "none"), help="鸭子码平贴朝上时 up (默认, 用它排除镜像解); 竖贴在侧面时 none")
    ap.add_argument("--hfov-deg", type=float, default=63.0, help="没给焦距时按水平视场角估")
    ap.add_argument("--focal-px", type=float, default=None)
    ap.add_argument("--cx", type=float, default=None)
    ap.add_argument("--cy", type=float, default=None)
    ap.add_argument("--intrinsics", default=None, help='JSON: {"K": [[fx,0,cx],[0,fy,cy],[0,0,1]], "dist": [k1,k2,p1,p2]}  (dist 可省)')
    ap.add_argument("--start", type=float, default=0.0, help="只处理从第几秒开始")
    ap.add_argument("--end", type=float, default=1e9, help="处理到第几秒")
    ap.add_argument("--draw", default=None, help="把检测框 / 坐标轴 / 编号画上去另存一段视频 (肉眼复核)")
    ap.add_argument("--estimate-focal", default=None, help="改做焦距估计: 给一张码正对镜头的照片 (从同设置的视频里截一帧)")
    ap.add_argument("--print", default=None, help="改做打印: 把鸭子码和参考码按给定尺寸生成到这个目录 (600 dpi png)")
    ap.add_argument("--dist-m", type=float, default=1.0, help="--estimate-focal 用: 拍那张照片时码离镜头多少米")
    a = ap.parse_args()
    if a.estimate_focal:
        return estimate_focal(a)
    if a.print:
        return print_markers(a)
    assert a.video and a.out, "要给 <视频> 和 --out"
    normal_up = a.normal == "up"

    dictionary = marker_dict(a.dict)
    det = make_detector(dictionary)
    cap = cv2.VideoCapture(a.video)
    assert cap.isOpened(), "打不开视频: %s" % a.video
    fps = float(cap.get(cv2.CAP_PROP_FPS)) or 30.0
    W, H = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    n_all = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    K, dist = intrinsics(a, W, H)
    obj_d, obj_r = obj_points(a.marker_mm / 1000.0), obj_points((a.ref_mm or a.marker_mm) / 1000.0)
    lever = np.array([float(v) for v in a.lever_mm.split(",")]) / 1000.0
    assert lever.shape == (3,), "--lever-mm 要三个数"
    print("视频 %s: %dx%d, %.2f fps, 共 %d 帧; 焦距 %.0f px (水平视场角 %.1f°); 码 %d 号 %.0f mm / 参考码 %d 号 %.0f mm" % (
        a.video, W, H, fps, n_all, K[0, 0], math.degrees(2 * math.atan(W / 2.0 / K[0, 0])), a.id, a.marker_mm, a.ref_id, a.ref_mm or a.marker_mm))
    per = []                       # 每帧: [鸭子码候选 或 None, 参考码候选 或 None, 检到的码数, (角点, 编号)]
    i = 0
    t_wall = time.time()
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        t = i / fps
        i += 1
        if t < a.start or t > a.end:
            continue
        corners, ids, _ = det.detectMarkers(frame)
        d = r = None
        n = 0
        if ids is not None:
            ids = ids.reshape(-1)
            n = len(ids)
            if a.id in ids:
                d = pose_all(obj_d, corners[int(np.where(ids == a.id)[0][0])].reshape(4, 2).astype(np.float64), K, dist)
            if a.ref_id in ids:
                r = pose_all(obj_r, corners[int(np.where(ids == a.ref_id)[0][0])].reshape(4, 2).astype(np.float64), K, dist)
        per.append([d, r, n, (corners, ids) if n else None, i - 1])          # 最后一项 = 视频里的帧号
        if i % 300 == 0:
            print("  %d / %d 帧  (%.1f 帧/s)" % (i, n_all, i / max(1e-6, time.time() - t_wall)))
    cap.release()
    n = len(per)

    # 相机位姿: 参考码全程不动, 取全程中位 (逐帧用会让世界系跟着抖)
    refs = [x for x in per if x[1] is not None]
    n_ref = len(refs)
    if n_ref < max(3, 0.2 * n):
        raise SystemExit("参考码 %d 只在 %d 帧里检到 (太少): 检查 --ref-id / 摆放 / 光照" % (a.ref_id, n_ref))
    R_cr, t_cr, ref_err, ref_swapped = ref_pose([x[1] for x in refs])
    R_rc = R_cr.T                                                   # 相机 → 世界 (参考码)
    cam_w = -(R_rc @ t_cr)                                          # 相机在世界系里的位置: 高度应接近实际架的高度

    # 鸭子码逐帧挑解
    rows = []
    prev, k_prev = None, -10 ** 9
    rules = {}
    for d, r, nd, _, kf in per:
        ref_e = "%.2f" % r[0][2] if r else ""
        if d is None:
            rows.append([kf, "%.4f" % (kf / fps), 0] + [""] * 10 + [ref_e, nd])       # 没检到: 位置 / 朝向 / 挑解各列留空
            continue
        b, rule = pick_duck(d, R_rc, prev if (kf - k_prev) / fps <= CONT_GAP else None, normal_up)
        rules[rule] = rules.get(rule, 0) + 1
        prev, k_prev = (rvec_to_R(d[b][0]), d[b][1]), kf
        R_wd = R_rc @ rvec_to_R(d[b][0])
        p = R_rc @ (d[b][1] - t_cr) + R_wd @ lever                  # 躯干中心 (杠杆 = 0 时就是码原点)
        yaw, pitch, roll = euler_of(R_wd)
        rows.append([kf, "%.4f" % (kf / fps), 1, "%.4f" % p[0], "%.4f" % p[1], "%.4f" % p[2], "%.2f" % yaw, "%.2f" % pitch, "%.2f" % roll,
                     "%.2f" % d[b][2], len(d), b, rule, ref_e, nd])
    n_ok = sum(1 for x in rows if x[2] == 1)

    if a.draw:
        byframe = {x[4]: (j, x) for j, x in enumerate(per)}
        cap = cv2.VideoCapture(a.video)
        writer = cv2.VideoWriter(a.draw, cv2.VideoWriter_fourcc(*"mp4v"), fps, (W, H))
        assert writer.isOpened() and cap.isOpened(), "写不了 %s (mp4v) 或读不回视频" % a.draw
        k = 0
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            if k in byframe:
                j, (d, r, nd, ci, _) = byframe[k]
                vis = frame.copy()
                if nd:
                    corners, ids = ci
                    cv2.aruco.drawDetectedMarkers(vis, corners, ids.reshape(-1, 1))
                    for cid in ids.reshape(-1):
                        sol = d if int(cid) == a.id else r
                        cv2.drawFrameAxes(vis, K, dist, sol[0][0], sol[0][1], (a.marker_mm if int(cid) == a.id else (a.ref_mm or a.marker_mm)) / 1000.0 * 0.75, 2)
                row = rows[j]
                col = (0, 140, 0) if row[2] == 1 else (0, 0, 255)
                cv2.putText(vis, "t=%.2fs  duck:%s  ref:%s  n=%d" % (k / fps, "ok" if row[2] == 1 else "MISSING", "ok" if r else "MISSING", nd), (12, 30),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.8, col, 2)
                if row[2] == 1:
                    cv2.putText(vis, "x=%.3f y=%.3f yaw=%.1f  branch=%d (%s)" % (float(row[3]), float(row[4]), float(row[6]), row[11], row[12]), (12, 62),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.7, col, 2)
                writer.write(vis)
            k += 1
        cap.release()
        writer.release()
        print("复核视频已写出 %s (坐标轴用的是选中的那个解)" % a.draw)

    out_csv = a.out + ".csv"
    with open(out_csv, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["frame", "t_s", "ok", "x_m", "y_m", "z_m", "yaw_deg", "pitch_deg", "roll_deg", "reproj_px", "n_sol", "branch", "rule", "ref_reproj_px", "n_det"])
        w.writerows(rows)
    zs = np.array([float(x[5]) for x in rows if x[2] == 1])
    meta = dict(video=str(Path(a.video).resolve()), fps=fps, width=W, height=H, frames=n, ok_frames=n_ok, ref_frames=n_ref, dictionary=a.dict,
                duck_id=a.id, ref_id=a.ref_id, marker_mm=a.marker_mm, ref_mm=a.ref_mm or a.marker_mm, lever_m=lever.tolist(), normal=a.normal,
                K=K.tolist(), dist=None if dist is None else dist.tolist(), focal_px=float(K[0, 0]), focal_source="intrinsics file" if a.intrinsics else ("--focal-px" if a.focal_px else "hfov estimate"),
                camera_in_world=dict(R=R_rc.tolist(), t=t_cr.tolist(), position=cam_w.tolist()),
                ref_median_reproj_px=ref_err, ref_frames_branch1=ref_swapped,
                duck_median_reproj_px=float(np.median([float(x[9]) for x in rows if x[2] == 1])) if n_ok else None,
                duck_branch_counts={b: sum(1 for x in rows if x[2] == 1 and x[11] == b) for b in (0, 1)},
                duck_rule_counts=rules, duck_z_median_m=float(np.median(zs)) if n_ok else None,
                world="参考码坐标系: 码 x 轴 = 世界 +x, 码 y 轴 = 世界 +y (地面内), 码面法线 = 竖直向上; 单位米; yaw = 鸭子码 x 轴在地面上的投影方向 (逆时针为正)",
                created=time.strftime("%Y-%m-%d %H:%M:%S"), start_s=a.start, end_s=min(a.end, n / fps))
    Path(a.out + ".json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    print("处理 %d 帧 (%.1f 帧/s): 鸭子码检到 %d 帧 (%.1f%%), 参考码 %d 帧 (%.1f%%); 鸭码重投影误差中位 %.2f px, 参考码 %.2f px (镜像解换掉 %d 帧)" % (
        n, n / max(1e-6, time.time() - t_wall), n_ok, 100.0 * n_ok / max(1, n), n_ref, 100.0 * n_ref / max(1, n),
        meta["duck_median_reproj_px"] if n_ok else float("nan"), ref_err, ref_swapped))
    print("鸭子码挑解: 按规则 %s; 选了第 2 个解的 %d 帧" % (rules, meta["duck_branch_counts"][1]))
    print("自检: 相机在世界系里的高度 %.2f m (应接近实际架的高度); 鸭子码高度中位 %.3f m" % (cam_w[2], meta["duck_z_median_m"] if n_ok else float("nan")))
    print("已写出 %s / %s.json" % (out_csv, a.out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
