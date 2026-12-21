#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""FK 重建结果 → 用训练仓库 MJCF 的真实网格渲染 (2026-12-21 写; 只读; 离屏渲染 / 交互窗口)。
为什么: bb_fk_view.py 的“方块鸭”是手写 2D 画布的简化画法 (只求看清姿态); 重建本身一直用的是训练仓库的 MJCF
      (bb_fk_replay.py, robot_groundcontact.xml)。要看真实外形就直接让 MuJoCo 画它自己的模型 —— 外壳、舵机、轴承、
      脚垫、材质都在模型里 (可视网格约 50 万三角面, 38 种材质), 不另建任何东西。
      (用户 2026-12-21: “训练仓库里的 MJCF 模型不行吗” —— 行, 这里把画面也换成它。)
出什么: 动图 (webp + gif) + 关键帧条带 (png); --viewer 改开 MuJoCo 交互窗口循环播放 (鼠标转视角 / 滚轮缩放, 关窗退出)。
口径: 画面 = 真实网格; 高度 / 倾角 / 支撑点仍是运动学重建 (与方块版同一份 fk_frames.npz, 同一条标签)。
      事件窗口间断处: 动图停 0.9 s 并标红。robot_groundcontact.xml 是纯机器人文件 (没有地面 / 灯光 / 天空),
      这里的地面棋盘格、灯光、天空渐变是本脚本临时加的, 不改模型文件。
渲染限制 (2026-12-22 实测, fk_probe16–27): 这个 MuJoCo 版本的离屏渲染在本机上, 相机仰角 ≥16° 时整张画面会被地面盖住
      (鸭子像被地面染透、脚下没阴影; 分割渲染里鸭子像素从 1 万掉到 0, 地面像素涨到 4 倍)。跟灯光 / 开关 / 抗锯齿 / 地面画法都无关;
      调大近平面只是把问题推后, 还会裁掉近处地面。所以: 相机仰角一律 ≤12° (预设都是), 近平面保持默认,
      每次出图前跑 depth_selfcheck (地面在第 1 组: 画地面 / 关掉地面两种分割渲染比鸭子像素数), 不过就报错停下。交互窗口里也别把视角抬高。
阴影 (2026-12-22 实测, fk_probe28): 同一个渲染器的阴影贴图会把鸭子自己打花 (白色外壳大半被误判成阴影), 调阴影贴图参数没用。
      所以离屏出图是“画两遍再合成”: 鸭子像素不开阴影, 地面像素拿两遍的比值当接触阴影 (见 render_frame)。交互窗口只能关阴影。
用法:
  python decel_fall\bb_fk_render.py <fk_输出目录> [--at "MM-DD HH:MM:SS"] [--sec 5] [--fps 20] [--view side|iso|front]
        [--az 90 --el 12 --dist 0.6] [--width 640 --height 400] [--stem side]
  python decel_fall\bb_fk_render.py <fk_输出目录> --viewer [--at ...] [--speed 0.5] [--grab xx.png]
产物: <目录>\fk_render_<stem>.webp / .gif / _strip.png"""
import argparse
import json
import math
import os
import sys
import time
from pathlib import Path

import mujoco
import numpy as np
from scipy.ndimage import gaussian_filter
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bb_fk_view as fv  # noqa: E402

VIEWS = {"side": (90.0, 12.0), "iso": (125.0, 12.0), "front": (180.0, 8.0)}   # MuJoCo 相机 (方位角°, 仰角°): az=90 → 鸭头朝右 (同方块版侧面)
ZNEAR = 0.01                                                                 # 近平面 = ZNEAR × extent。保持默认: 调大只会把“地面盖住鸭子”推后, 还会裁掉近处地面 (fk_probe27)
FLOOR_GROUP = 1                                                              # 地面所在的几何体组: 必须在 0–2 组 (默认只开这三组; 模型自己用 2 / 3 组), 自检时关掉它当参照
Q14 = [0, 1, 2, 3, 4, 5, 6, 7, 8, 10, 11, 12, 13, 14]                          # 黑匣子线序 (含嘴) → 模型 14 个铰链
GAP_HOLD = 0.9                                                                # 事件窗口间断处停留 (s)
LIGHT_DAZ, LIGHT_EL, LIGHT_DIST = 40.0, 35.0, 10.0                            # 主光: 方位 = 相机方位 +40°, 仰角 35°, 离注视点 10 m (光锥内不衰减 ≈ 平行光)
                                                                            #       (fk_probe25: 仰角 50° 时大头把身子全挡在阴影里, 鸭子整体偏暗; 35° + 从另一侧打光最清楚)
LIGHT_DIFFUSE, LIGHT_AMBIENT, HEADLIGHT = 0.50, 0.45, 0.40                     # 曝光 (fk_probe28 V8 组: 环境光 / 头灯提上来白壳才是白的; 12-22 之前是 .50/.25/.25, 鸭子整体偏暗)
SHADOW_K = 0.75                                                             # 合成接触阴影的强度: 被影子盖住的地面最暗压到亮处的 1−SHADOW_K (25%)


def rz(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, -s, 0.0], [s, c, 0.0], [0.0, 0.0, 1.0]])


def build_scene(meta):
    """训练仓库的 MJCF 原样加载, 只往 worldbody 里加地面 / 灯光 / 天空 (渲染用, 不参与碰撞)。"""
    mjT, mjB, mjG = mujoco.mjtTexture, mujoco.mjtBuiltin, mujoco.mjtGeom
    spec = mujoco.MjSpec.from_file(meta["model"])
    sky = spec.add_texture()
    sky.name = "fk_sky"
    sky.type = mjT.mjTEXTURE_SKYBOX
    sky.builtin = mjB.mjBUILTIN_GRADIENT
    sky.rgb1 = [0.985, 0.99, 1.0]
    sky.rgb2 = [0.80, 0.82, 0.86]
    sky.width = sky.height = 256
    grid = spec.add_texture()
    grid.name = "fk_grid"
    grid.type = mjT.mjTEXTURE_2D
    grid.builtin = mjB.mjBUILTIN_CHECKER
    grid.rgb1 = [0.77, 0.775, 0.78]         # 地面亮度: 曝光 (环境光 .45 / 头灯 .40) 下这两个颜色出来约 160 / 148, 白色外壳 (~220) 站得出来, 影子也看得见
    grid.rgb2 = [0.70, 0.71, 0.72]          # (12-22 前是 0.96 / 0.875, 配旧的暗曝光; 换曝光后地面发白 198, 跟白壳分不开)
    grid.width = grid.height = 64
    mat = spec.add_material()
    mat.name = "fk_floor_mat"
    mat.textures[mujoco.mjtTextureRole.mjTEXROLE_RGB] = "fk_grid"
    mat.texrepeat = [10.0, 10.0]          # texuniform: 每 1 m 重复 10 次 → 10 cm 一格 (侧视掠射角下 5 cm 的格子会糊成一片)
    mat.texuniform = True
    fl = spec.worldbody.add_geom()
    fl.name = "fk_floor"
    fl.type = mjG.mjGEOM_PLANE
    fl.size = [2.0, 2.0, 0.05]
    fl.material = "fk_floor_mat"
    fl.contype = fl.conaffinity = 0
    fl.group = FLOOR_GROUP                                             # 单独一组: 深度自检时要能只把地面藏起来
    lg = spec.worldbody.add_light()
    lg.name = "fk_light"
    lg.pos = [3.0, -6.0, 7.4]              # 占位: 渲染前由 aim_light() 按相机方位摆 (这个版本的 MjsLight 没有 directional; 离得远 + 光锥内不衰减 ≈ 平行光)
    lg.dir = [-0.3, 0.6, -0.74]
    lg.cutoff = 90.0
    lg.exponent = 0.0
    lg.diffuse = [LIGHT_DIFFUSE] * 3
    lg.ambient = [LIGHT_AMBIENT] * 3
    lg.castshadow = True
    spec.visual.quality.offsamples = 4    # 离屏渲染 4 倍抗锯齿 (斜视时棋盘格的摩尔纹)
    m = spec.compile()
    m.vis.global_.offwidth, m.vis.global_.offheight = 1920, 1080   # 离屏帧缓冲默认 640×480, 不够大时 Renderer 直接报错
    m.geom_contype[:] = 0                 # 只做运动学 + 渲染: 高度 / 触地点已由 bb_fk_replay 用碰撞网格算好, 这里不算碰撞
    m.geom_conaffinity[:] = 0
    m.vis.headlight.diffuse[:] = [HEADLIGHT] * 3   # 头灯跟着相机走。注意它会被并进 0 号灯, 所以也在阴影贴图的管辖内 (影子里连头灯一起没)
    fid = m.geom("fk_floor").id                                            # 地面是第 0 个 geom (worldbody 的排在最前), 断言时按 id 排除
    assert all(int(m.geom_group[i]) != FLOOR_GROUP for i in range(m.ngeom) if i != fid), "模型的几何体已经用了第 %d 组, 换一个 FLOOR_GROUP" % FLOOR_GROUP
    m.vis.map.znear = ZNEAR                     # 显式写出, 见常量说明
    return m, mujoco.MjData(m)


def aim_light(m, lookat, az_cam):
    """主光摆到“相机方位角 + LIGHT_DAZ、仰角 LIGHT_EL、离注视点 LIGHT_DIST 米”, 照向注视点: 阴影始终落在鸭子侧后方, 画面里看得见。
    """
    a = math.radians(az_cam + LIGHT_DAZ)
    L = np.array([math.cos(a) * math.cos(math.radians(LIGHT_EL)), math.sin(a) * math.cos(math.radians(LIGHT_EL)), math.sin(math.radians(LIGHT_EL))])
    lid = m.light("fk_light").id
    m.light_pos[lid] = np.asarray(lookat, dtype=np.float64) + LIGHT_DIST * L
    m.light_dir[lid] = -L


SHADOW = mujoco.mjtRndFlag.mjRND_SHADOW


def render_frame(ren, m, data, cam, qpos):
    """摆好一帧 → 离屏渲染成 PIL 图。画两遍再合成 (2026-12-22, fk_probe28)。
    这个版本在本机上阴影贴图会把鸭子自己打花 (白色外壳大半被误判成阴影), 调阴影贴图参数没用; 可地面上那条接触阴影是对的。
    所以: 鸭子像素取“不开阴影”那一遍 (干净的明暗); 地面 / 天空像素用两遍的比值当接触阴影, 按 SHADOW_K 压暗。"""
    data.qpos[:] = qpos
    mujoco.mj_forward(m, data)
    ren.update_scene(data, camera=cam)
    ren.scene.flags[SHADOW] = 1
    sh = np.asarray(ren.render(), dtype=np.float64)
    ren.update_scene(data, camera=cam)
    ren.scene.flags[SHADOW] = 0
    out = np.asarray(ren.render(), dtype=np.float64)
    ren.update_scene(data, camera=cam)
    ren.enable_segmentation_rendering()
    seg = ren.render()
    ren.disable_segmentation_rendering()
    fid = m.geom("fk_floor").id
    duck = (seg[:, :, 1] == int(mujoco.mjtObj.mjOBJ_GEOM)) & (seg[:, :, 0] != fid) & (seg[:, :, 0] >= 0)
    s = np.clip(sh / np.maximum(out, 1.0), 0.0, 1.0).min(axis=2)          # 这格地面被影子压到亮处的几成 (没影子 = 1; 天空两遍一样也是 1)
    s[duck] = 1.0                                                         # 鸭子身上的比值没有意义 (那一遍它自己就是花的), 糊之前先当成“没影子”, 免得往轮廓外渗黑边
    s = gaussian_filter(s, 1.5)                                          # 影边柔化: 阴影贴图的有效分辨率不高, 不糊的话边是一级 ~4 px 的锯齿
    out *= np.where(duck, 1.0, 1.0 - SHADOW_K * (1.0 - s))[:, :, None]
    return Image.fromarray(np.clip(np.rint(out), 0, 255).astype(np.uint8))


def nonground_pixels(ren, data, cam, floor_id, opt=None):
    """分割渲染: 数“不是地面”的像素 (分割图每像素给 (物体 id, 物体类型))。"""
    ren.update_scene(data, camera=cam, scene_option=opt)
    ren.enable_segmentation_rendering()
    seg = ren.render()
    ren.disable_segmentation_rendering()
    return int(((seg[:, :, 1] == int(mujoco.mjtObj.mjOBJ_GEOM)) & (seg[:, :, 0] != floor_id) & (seg[:, :, 0] >= 0)).sum())


def depth_selfcheck(ren, m, data, cam, qpos, min_ratio=0.9):
    """深度自检: 地面画出来时鸭子的像素数, 必须基本等于把地面藏起来时的像素数。
    这个版本的渲染器在本机上相机一抬高深度就失准 —— 地面会把鸭子的像素“抢走”, 画面上鸭子像被地面颜色染透、脚下没阴影
    (fk_probe16: 仰角 22° 时非地面像素从 1 万掉到 6 个)。调灯光 / 开关 / 地面画法都没用, 只有近平面和相机仰角有用。
    返回比值; 低于 min_ratio 时调用方应当停下。"""
    data.qpos[:] = qpos
    mujoco.mj_forward(m, data)
    fid = m.geom("fk_floor").id
    n_floor = nonground_pixels(ren, data, cam, fid)
    opt = mujoco.MjvOption()
    opt.geomgroup[FLOOR_GROUP] = 0
    n_bare = nonground_pixels(ren, data, cam, fid, opt)
    return n_floor / max(1, n_bare), n_floor, n_bare


def frame_qpos(z, i, A):
    """第 i 帧 → qpos: 躯干放在 (0, 0, h), 朝向 = 窗口首帧对齐 (A) × IMU 四元数, 14 个铰链取黑匣子 q15。"""
    q = np.zeros(21)
    q[0:3] = [0.0, 0.0, float(z["h"][i])]
    quat = np.zeros(4)
    mujoco.mju_mat2Quat(quat, np.asarray(A @ np.asarray(z["R"][i], dtype=np.float64)).reshape(9))
    q[3:7] = quat
    q[7:] = z["q15"][i][Q14]
    return q


def auto_camera(pts, W, H, fovy):
    """按窗口内所有包围盒角点定注视点和距离: 整只鸭 (含地面) 留 8% 边距落在画面里, 相机方位任意都不切。"""
    lo, hi = pts.min(0), pts.max(0)
    c = (lo + hi) / 2
    t = math.tan(math.radians(fovy) / 2)
    need_h = (0.5 * (hi[2] - lo[2]) * 1.02) / t
    need_w = (0.5 * math.hypot(hi[0] - lo[0], hi[1] - lo[1]) * 1.02) / t / (W / H)
    return c, max(need_h, need_w) + 0.3 * math.hypot(hi[0] - lo[0], hi[1] - lo[1])


def find_viewer_hwnd():
    """本进程的 MuJoCo 交互窗口句柄 (GLFW 窗口); 找不到返回 None。只给 --grab 自查截图用。"""
    import ctypes
    from ctypes import wintypes
    u = ctypes.windll.user32
    for name, args in (("IsWindowVisible", [wintypes.HWND]), ("GetClassNameW", [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]),
                       ("GetWindowThreadProcessId", [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)])):
        getattr(u, name).argtypes = args                    # 不写 argtypes 时句柄按 32 位 int 传, 高位非零会 OverflowError
    found = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def cb(h, _):
        pid = wintypes.DWORD()
        u.GetWindowThreadProcessId(h, ctypes.byref(pid))
        if pid.value == os.getpid() and u.IsWindowVisible(h):
            buf = ctypes.create_unicode_buffer(256)
            u.GetClassNameW(h, buf, 256)
            if "GLFW" in buf.value:
                found.append(h)
        return True

    u.EnumWindows(cb, 0)
    return found[0] if found else None


def capture_window(hwnd):
    """PrintWindow(PW_RENDERFULLCONTENT) 把窗口内容截成 PIL 图: 窗口在别的窗口后面也能截, 不抢前台。"""
    import ctypes
    from ctypes import wintypes
    u, g = ctypes.windll.user32, ctypes.windll.gdi32
    u.GetWindowDC.restype = wintypes.HDC
    g.CreateCompatibleDC.restype = wintypes.HDC
    g.CreateCompatibleBitmap.restype = wintypes.HBITMAP
    g.SelectObject.restype = wintypes.HGDIOBJ
    u.PrintWindow.restype = wintypes.BOOL
    u.PrintWindow.argtypes = [wintypes.HWND, wintypes.HDC, wintypes.UINT]
    u.GetWindowDC.argtypes = [wintypes.HWND]
    u.GetClientRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    u.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
    g.CreateCompatibleBitmap.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int]
    g.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
    g.DeleteObject.argtypes = [wintypes.HGDIOBJ]
    g.DeleteDC.argtypes = [wintypes.HDC]
    r = wintypes.RECT()
    u.GetClientRect(hwnd, ctypes.byref(r))
    w, h = r.right, r.bottom
    if w <= 0 or h <= 0:
        return None

    class BMI(ctypes.Structure):
        _fields_ = [("biSize", wintypes.DWORD), ("biWidth", ctypes.c_long), ("biHeight", ctypes.c_long), ("biPlanes", wintypes.WORD),
                    ("biBitCount", wintypes.WORD), ("biCompression", wintypes.DWORD), ("biSizeImage", wintypes.DWORD),
                    ("biXPelsPerMeter", ctypes.c_long), ("biYPelsPerMeter", ctypes.c_long), ("biClrUsed", wintypes.DWORD),
                    ("biClrImportant", wintypes.DWORD)]

    hdc = u.GetWindowDC(hwnd)
    mem = g.CreateCompatibleDC(hdc)
    bmp = g.CreateCompatibleBitmap(hdc, w, h)
    g.SelectObject(mem, bmp)
    try:
        if not u.PrintWindow(hwnd, mem, 2):            # 2 = PW_RENDERFULLCONTENT
            return None
        bmi = BMI(ctypes.sizeof(BMI), w, -h, 1, 32, 0, 0, 0, 0, 0, 0)
        g.GetDIBits.argtypes = [wintypes.HDC, wintypes.HBITMAP, wintypes.UINT, wintypes.UINT, ctypes.c_void_p,
                                ctypes.POINTER(BMI), wintypes.UINT]
        buf = ctypes.create_string_buffer(w * h * 4)
        if g.GetDIBits(mem, bmp, 0, h, buf, ctypes.byref(bmi), 0) != h:
            return None
        arr = np.frombuffer(buf, dtype=np.uint8).reshape(h, w, 4)
        return Image.fromarray(np.ascontiguousarray(arr[:, :, :3][:, :, ::-1]))   # BGRA → RGB
    finally:
        g.DeleteObject(bmp)
        g.DeleteDC(mem)
        u.ReleaseDC(hwnd, hdc)


def run_viewer(m, data, cam, qs, frames, speed, grab):
    import mujoco.viewer as mv
    n = len(qs)
    grabbed = False
    with mv.launch_passive(m, data) as viewer:
        viewer.cam.type = mujoco.mjtCamera.mjCAMERA_FREE
        viewer.cam.lookat[:] = cam.lookat
        viewer.cam.distance = cam.distance
        viewer.cam.azimuth = cam.azimuth
        viewer.cam.elevation = cam.elevation
        i = 0
        while viewer.is_running():
            data.qpos[:] = qs[i]
            mujoco.mj_forward(m, data)
            aim_light(m, cam.lookat, viewer.cam.azimuth)     # 用户转视角时灯跟着走
            viewer.scene.flags[SHADOW] = 0                   # 交互窗口做不了合成: 关阴影, 否则鸭子被阴影贴图打花 (见 render_frame)
            viewer.sync()
            if grab and i >= 25 and not grabbed:      # 自查: 播 25 帧后把窗口内容截下来 (PrintWindow, 不抢前台), 然后退出
                time.sleep(1.0)
                h = find_viewer_hwnd()
                img = capture_window(h) if h else None
                if img is not None:
                    img.save(grab)
                    print("已截取交互窗口 →", grab, img.size)
                else:
                    print("没截到交互窗口")
                grabbed = True
                break
            nxt = (i + 1) % n
            dt = 0.02 if frames[nxt]["gap"] else max(0.0, frames[nxt]["wall"] - frames[i]["wall"])
            time.sleep(dt / max(1e-3, speed) + (GAP_HOLD if frames[nxt]["gap"] else 0.0))
            i = nxt
    return 0


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="FK 重建结果 → MuJoCo 真实网格渲染 (训练仓库 MJCF)")
    ap.add_argument("dir")
    ap.add_argument("--at", default=None, help='"MM-DD HH:MM:SS" 或 "HH:MM:SS"; 不给则自动挑高度变化最大的一段')
    ap.add_argument("--sec", type=float, default=5.0)
    ap.add_argument("--fps", type=float, default=20.0)
    ap.add_argument("--view", choices=sorted(VIEWS), default="side")
    ap.add_argument("--az", type=float, default=None, help="相机方位角 (度), 覆盖 --view")
    ap.add_argument("--el", type=float, default=None, help="相机仰角 (度), 覆盖 --view")
    ap.add_argument("--dist", type=float, default=None, help="相机距离 (m); 默认按窗口内包围盒自动取")
    ap.add_argument("--width", type=int, default=640)
    ap.add_argument("--height", type=int, default=400)
    ap.add_argument("--stem", default=None, help="输出文件名后缀, 默认 = --view")
    ap.add_argument("--viewer", action="store_true", help="改开 MuJoCo 交互窗口循环播放 (鼠标转视角 / 滚轮缩放; 关窗退出; 窗口里没有接触阴影)")
    ap.add_argument("--speed", type=float, default=0.5, help="--viewer 播放倍速 (数据 50 Hz)")
    ap.add_argument("--grab", default=None, help="自查用: --viewer 播到第 25 帧时把窗口客户区存成这个 png 然后退出")
    a = ap.parse_args()
    d = Path(a.dir)
    z = np.load(d / "fk_frames.npz", allow_pickle=False)
    meta = json.loads(str(z["meta"]))
    fv.IDX.clear()
    fv.IDX.update({n: i for i, n in enumerate(meta["body_names"])})
    fv.VB[:] = [b for b in fv.VB_ORDER if b in meta["visual_boxes"]]
    i0, i1 = fv.pick_window(z, a.at, a.sec)
    frames = fv.build(z, meta, i0, i1)
    yaw = np.radians(z["yaw"][i0:i1].astype(np.float64))      # npz 存的是度
    fin = np.isfinite(yaw)
    A = rz(-(yaw[fin][0] if fin.any() else 0.0))          # 与 fv.build 同一个首帧对齐: 世界系绕 z 转到鸭头朝 +x
    m, data = build_scene(meta)
    qs, last = [], None
    for t, f in enumerate(frames):
        if f["ok"] and np.isfinite(z["h"][i0 + t]):
            last = frame_qpos(z, i0 + t, A)
        qs.append(last)
    first = next(q for q in qs if q is not None)
    qs = [q if q is not None else first for q in qs]

    az, el = VIEWS[a.view]
    if a.az is not None:
        az = a.az
    if a.el is not None:
        el = a.el
    pts = np.concatenate([np.vstack(f["boxes"]) for f in frames if f["ok"]])
    c, dist = auto_camera(pts, a.width, a.height, float(m.vis.global_.fovy))
    if a.dist:
        dist = a.dist
    cam = mujoco.MjvCamera()
    mujoco.mjv_defaultCamera(cam)
    cam.type = mujoco.mjtCamera.mjCAMERA_FREE
    cam.lookat[:] = c
    cam.distance = dist
    cam.azimuth = az
    cam.elevation = el
    aim_light(m, c, az)
    t0 = time.strftime("%m-%d %H:%M:%S", time.localtime(frames[0]["wall"]))
    print("窗口 %s 起, %d 帧; 模型 %s; 相机 方位 %.0f° 仰角 %.0f° 距离 %.2f m" % (
        t0, len(frames), Path(meta["model"]).name, az, el, dist))
    if a.viewer:
        return run_viewer(m, data, cam, qs, frames, a.speed, a.grab)

    dt = float(np.median(np.diff(z["wall"])))
    step = max(1, int(round((1 / dt) / a.fps)))
    idx = list(range(0, len(frames), step))
    if idx[-1] != len(frames) - 1:
        idx.append(len(frames) - 1)
    ren = mujoco.Renderer(m, height=a.height, width=a.width)
    pick = np.linspace(0, len(frames) - 1, 6).round().astype(int)        # 与方块版条带 (bb_fk_view.py) 同样 6 帧: 标签时间是同一帧
    check = sorted(set(idx) | {int(j) for j in pick})                     # 要出的每一帧都查: 会不会触发深度问题跟姿势有关 (2026-12-22 实测)
    ratio, n_floor, n_bare = min((depth_selfcheck(ren, m, data, cam, qs[i]) for i in check), key=lambda t: t[0])
    print("深度自检 (%d 帧, 取最差): 鸭子像素 画地面 %d / 不画地面 %d (比 %.2f%s)" % (
        len(check), n_floor, n_bare, ratio, "" if ratio >= 0.9 else "  ← 不合格"))
    if ratio < 0.9:
        raise SystemExit("深度自检没过 (比 %.2f < 0.9): 这个相机 (方位 %.0f° 仰角 %.0f° 距离 %.2f m) 下渲染器的深度失准, 地面会把鸭子盖掉。"
                         "把仰角降到 12° 以下 (或把距离拉近) 再试; 原因见 depth_selfcheck 的说明。" % (ratio, az, el, dist))
    imgs = []
    for i in idx:
        img = render_frame(ren, m, data, cam, qs[i])
        fv.draw_label(img, frames[i])
        imgs.append(img)
    durs = []
    for k in range(len(idx)):
        hold = any(frames[j]["gap"] for j in range(idx[k - 1] + 1, idx[k] + 1)) if k else False
        durs.append(int(1000 * GAP_HOLD) if hold else int(round(1000 * step * dt)))
    stem = d / ("fk_render_" + (a.stem or a.view))
    imgs[0].save(str(stem) + ".webp", save_all=True, append_images=imgs[1:], duration=durs, loop=0, quality=88, method=4)
    imgs[0].save(str(stem) + ".gif", save_all=True, append_images=imgs[1:], duration=durs, loop=0)
    W, H = a.width, a.height
    strip = Image.new("RGB", (3 * W, 2 * H + 26), (255, 255, 255))
    have = {i: im for i, im in zip(idx, imgs)}
    for k, j in enumerate(pick):
        im = have.get(int(j))
        if im is None:                                                   # 抽帧没抽到的那几帧单独补渲
            im = render_frame(ren, m, data, cam, qs[int(j)])
            fv.draw_label(im, frames[int(j)])
        strip.paste(im, (W * (k % 3), 26 + H * (k // 3)))
    dr = ImageDraw.Draw(strip)
    dr.text((10, 4), "MuJoCo 真实网格渲染 · 模型 %s（训练仓库）· 相机 方位 %.0f° 仰角 %.0f° · 高度 / 倾角 / 支撑点为运动学重建" % (
        Path(meta["model"]).name, az, el), fill=(30, 32, 38), font=fv.font(15))
    strip.save(str(stem) + "_strip.png")
    for p, nf in ((str(stem) + ".webp", len(imgs)), (str(stem) + ".gif", len(imgs)), (str(stem) + "_strip.png", len(pick))):
        print("已写出 %s（%d 帧, %.0f KB）" % (p, nf, Path(p).stat().st_size / 1024))
    return 0


if __name__ == "__main__":
    sys.exit(main())
