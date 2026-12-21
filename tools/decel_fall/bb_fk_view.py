#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""FK 重建结果的可视化 (Step 1 附; 2026-12-21 写; 只读, CPU): 可交互回放页 (单文件 HTML) + 动图 (GIF) + 关键帧条带 (PNG)。
输入: bb_fk_replay.py 写出的 fk_frames.npz / fk_meta.json。
骨架怎么画 (“方块鸭”): 每个 body 画一个盒 = 该 body 全部网格的包围盒 (fk_meta.json 的 visual_boxes; 躯干黄, 头浅黄, 脚橙,
      舵机壳灰); 腿和脖子再加 body 原点连线; 踝 → 脚最低点、头原点 → 嘴尖各一条橙色短线。
      注意画图用的是 visual_boxes 不是 boxes: 后者只含碰撞网格, 躯干的碰撞网格是藏在外壳里的薄板, 画出来形状不对。
      触地 / 高度判定仍以碰撞网格为准 (bb_fk_replay.py)。
世界系: 重力对齐, 水平位置以躯干为原点 (本文件里没有水平位移); 为了好读, 把回放窗口第一帧的 IMU yaw 转到 +x (鸭头朝右)。
口径提醒: 这是运动学重建 (q15 + IMU 朝向 + MJCF), 腾空时高度被低估 —— 页面上一直写着。
用法:
  python decel_fall\bb_fk_view.py <fk_输出目录> [--at "MM-DD HH:MM:SS"] [--sec 6] [--no-html] [--no-gif] [--fps 20]
        (--at 不给: 自动挑机身高度变化最大的那一段)
产物: <目录>\fk_replay.html / fk_replay.gif / fk_replay_strip.png"""
import argparse
import itertools
import json
import math
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

LEGS = (["trunk_base", "yaw2roll", "hip_l", "upper_leg_left", "leg", "ankle_left"],
        ["trunk_base", "bearing_roll", "hip_l_2", "upper_leg_right", "leg_2", "ankle_right"])
NECK = ["trunk_base", "neck", "neck_pitch", "yaw_roll_motion", "jaw_soft"]
FACES = ((0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3))   # x− x+ y− y+ z− z+
FACE_AXIS = ((0, -1), (0, 1), (1, -1), (1, 1), (2, -1), (2, 1))
BODY_FILL, BODY_LINE, FOOT_FILL, FOOT_LINE = (247, 201, 72), (107, 79, 0), (239, 143, 42), (110, 54, 0)
HEAD_FILL, HEAD_LINE = (252, 224, 128), (150, 118, 28)    # 头比躯干浅一档: 躺倒时两块黄盒挨在一起要分得开 (2026-12-21)
GREY, GREY_LINE = (178, 183, 192), (70, 74, 82)
BG, GRID, LIMB, JOINT, TEXT, TRACE = (246, 247, 249), (205, 210, 218), (44, 48, 56), (16, 18, 22), (30, 32, 38), (31, 111, 219)
LIGHT = np.array([0.35, -0.55, 0.76])
LIGHT /= np.linalg.norm(LIGHT)
IDX = {}                                   # body 名 → 序号 (main 里填)
VB_ORDER = ("trunk_base", "jaw_soft", "ankle_left", "ankle_right")   # 画成盒子的 body (用 visual_boxes); 其余画连线
VB = []                                    # main 里按 visual_boxes 的键填
GAP_MIN = 0.5                              # 帧间隔超过它才算“事件窗口间断” (更短的只是相邻事件文件之间丢了零点几秒)


def box_style(b):
    """body 名 → (填充色, 描边色): 躯干黄, 头浅黄, 脚橙, 其余 (舵机壳等) 灰。"""
    if b.startswith("ankle"):
        return FOOT_FILL, FOOT_LINE
    if b == "jaw_soft":
        return HEAD_FILL, HEAD_LINE
    if b == "trunk_base":
        return BODY_FILL, BODY_LINE
    return GREY, GREY_LINE


def shade(base, k):
    return tuple(int(min(255, v * k)) for v in base)


def parse_t(s, year):
    for fmt in ("%m-%d %H:%M:%S.%f", "%H:%M:%S.%f", "%m-%d %H:%M:%S", "%H:%M:%S"):
        try:
            return time.mktime(time.strptime("%d %s" % (year, s), "%Y " + fmt))
        except ValueError:
            pass
    raise SystemExit("时间格式不对: %r" % s)


def pick_window(z, at, sec):
    wall, h = z["wall"], z["h"]
    dt = float(np.median(np.diff(wall)))
    n = max(2, int(round(sec / dt)))
    if at:
        t = parse_t(at, time.localtime(wall[0]).tm_year)
        c = int(np.argmin(np.abs(wall - t)))
        i0 = int(np.clip(c - n // 2, 0, max(0, len(h) - n)))
    else:
        best, i0 = (-1, -1.0), 0                          # (−间断数, 高度变化): 先要数据连续, 再要变化大
        for s in range(0, max(1, len(h) - n), 10):
            seg = h[s:s + n]
            if np.isfinite(seg).sum() < n // 2:
                continue
            ngap = int((np.diff(wall[s:s + n].astype(np.float64)) > max(GAP_MIN, 3 * dt)).sum())
            r = float(np.nanmax(seg) - np.nanmin(seg))
            if (-ngap, r) > best:
                best, i0 = (-ngap, r), s
    return i0, min(i0 + n, len(h))


def build(z, meta, i0, i1):
    """窗口内的帧 → 已做“首帧朝向对齐”的场景数据 (Python 画图与网页共用同一份)。"""
    names = meta["body_names"]
    yaw = np.radians(z["yaw"][i0:i1])          # npz 存的是度
    y0 = yaw[np.isfinite(yaw)][0] if np.isfinite(yaw).any() else 0.0
    a = -y0
    A = np.array([[math.cos(a), -math.sin(a), 0.0], [math.sin(a), math.cos(a), 0.0], [0.0, 0.0, 1.0]])
    pos = z["pos_bodies"][i0:i1].astype(np.float64)
    ok = np.isfinite(pos[:, 0, 0])
    pos = np.where(ok[:, None, None], pos, 0.0) @ A.T
    rot = z["rot_bodies"][i0:i1].astype(np.float64)
    rot = np.einsum("ij,tbjk->tbik", A, np.where(ok[:, None, None, None], rot, np.eye(3)[None, None]))
    mouth = np.where(ok[:, None], z["mouth"][i0:i1], 0.0) @ A.T
    feet = np.where(ok[:, None, None], z["foot_low"][i0:i1], 0.0) @ A.T
    signs = np.array(list(itertools.product((-1, 1), repeat=3)), dtype=np.float64)
    frames = []
    w = z["wall"][i0:i1].astype(np.float64)
    gap = np.concatenate([[np.nan], np.diff(w)])       # 距上一帧的间隔; 事件窗口之间会很大 (回放里必须标出来)
    big = max(GAP_MIN, 3.0 * float(np.median(np.diff(w)))) if len(w) > 2 else np.inf   # GAP_MIN 以下只算丢帧
    gap = np.where(np.isfinite(gap) & (gap > big), gap, 0.0)   # 只在间断后的第一帧非 0
    seg = 1 + np.cumsum(gap > 0)                                # 片段号: 每个事件窗口一段
    recent = np.zeros(len(w))                                   # 间断后 1 s 内一直提醒 (否则提示只闪一帧, 动图里看不见)
    b0 = None
    for t in range(len(w)):
        if gap[t] > 0:
            b0 = t
        if b0 is not None and w[t] - w[b0] < 1.0:
            recent[t] = gap[b0]
    for t in range(i1 - i0):
        boxes = []
        for b in VB:
            c, hf = np.array(meta["visual_boxes"][b]["center"]), np.array(meta["visual_boxes"][b]["half"])
            local = c + signs * hf
            boxes.append(pos[t, IDX[b]] + local @ rot[t, IDX[b]].T)
        sb = int(z["support_body"][i0 + t])
        frames.append(dict(ok=bool(ok[t]), pos=pos[t], rot=rot[t], boxes=boxes, mouth=mouth[t], feet=feet[t],
                           h=float(z["h"][i0 + t]), tilt=float(z["tilt_fk"][i0 + t]), policy=str(z["policy"][i0 + t]),
                           support=names[sb] if sb >= 0 else "-", wall=float(z["wall"][i0 + t]),
                           gap=float(gap[t]), recent=float(recent[t]), seg=int(seg[t]), nseg=int(seg[-1]),
                           vmin=float(z["V_min"][i0 + t]) if np.isfinite(z["V_min"][i0 + t]) else float("nan")))
    return frames


class Cam:
    """theta = 相机方位角 (度; −90 = 从鸭子右侧看, 头朝右; 0 = 正面), pitch = 仰角, dist = 距离, f = 焦距 (像素), zc = 注视高度,
    dy = 主点下移 (像素): 画面中心往下挪, 顶部留给标签条; dx = 画面水平平移 (像素, 自动取景用)。"""

    def __init__(self, theta=-90.0, pitch=15.0, dist=0.62, f=1500.0, zc=0.125, dy=0.0, W=960, H=540):
        th, p = math.radians(theta), math.radians(pitch)
        self.X = np.array([-math.sin(th), math.cos(th), 0.0])
        yd = np.array([math.cos(th), math.sin(th), 0.0])
        self.Yd = math.cos(p) * yd + math.sin(p) * np.array([0.0, 0.0, 1.0])
        self.Z = -math.sin(p) * yd + math.cos(p) * np.array([0.0, 0.0, 1.0])
        self.dist, self.f, self.target, self.W, self.H, self.dy = dist, f, np.array([0.0, 0.0, zc]), W, H, dy
        self.dx = 0.0

    def project(self, P):
        P = np.atleast_2d(np.asarray(P, dtype=np.float64)) - self.target
        X, Y, Z = P @ self.X, P @ self.Yd, P @ self.Z
        s = self.f / (self.dist - Y)
        return np.stack([self.W / 2 + self.dx + s * X, self.H / 2 + self.dy - s * Z, self.dist - Y], axis=1)


def fit_cam(cam, P, margin=12, top=42):
    """自动取景 (2026-12-22; 验收: 条带第 6 格躺倒时脚盒子被画面底边裁掉)。P[K,3] = 窗口内所有帧要画的点 (已做首帧对齐)。
    先缩放让它们都落进 [margin, W−margin] × [top, H−margin] (top 让出标签条), 再用 dx / dy 把内容居中。
    两遍投影: 第一遍定缩放, 第二遍定中心。返回同一个 cam。"""
    P = P[np.isfinite(P).all(axis=1)]
    if len(P) < 2:
        return cam
    p = cam.project(P)[:, :2]
    k = min((cam.W - 2 * margin) / max(1e-6, p[:, 0].max() - p[:, 0].min()),
            (cam.H - margin - top) / max(1e-6, p[:, 1].max() - p[:, 1].min())) * 0.97
    cam.f = float(np.clip(cam.f * k, 80.0, 6000.0))
    p = cam.project(P)[:, :2]
    cam.dx += cam.W / 2 - 0.5 * (p[:, 0].min() + p[:, 0].max())
    cam.dy += 0.5 * (top + cam.H - margin) - 0.5 * (p[:, 1].min() + p[:, 1].max())
    return cam


_FONT = None


def font(size=15):
    global _FONT
    if _FONT is None or _FONT.size != size:
        _FONT = None
        for p in (r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\simhei.ttf"):
            if Path(p).exists():
                _FONT = ImageFont.truetype(p, size)
                break
        if _FONT is None:
            _FONT = ImageFont.load_default()
    return _FONT


def fmt_gap(g):
    return "%.1f s" % g if g < 10.0 else "%.0f s" % g


def label_text(F):
    base = "%s   策略 %s   支撑 %s   h = %s   倾角 %.1f°" % (
        time.strftime("%H:%M:%S", time.localtime(F["wall"])), F["policy"], F["support"],
        ("%.1f mm" % (1000 * F["h"])) if F["ok"] else "—", F["tilt"])
    if F.get("nseg", 1) > 1:                          # 多片段: 电压让位给片段号 (640 px 宽的画面放不下)
        return base + "   段 %d/%d" % (F["seg"], F["nseg"])
    if F.get("recent"):                               # 间断后 1 s 内: 电压让位给间断提示 (640 px 宽的画面放不下两样)
        return base
    return base + "   最低电压 %s" % (("%.2f V" % F["vmin"]) if F["ok"] and np.isfinite(F["vmin"]) else "—")


def draw(img, F, cam):
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, img.width, img.height], fill=BG)
    for v in np.arange(-0.30, 0.30 + 1e-9, 0.05):                         # 地面网格 (z = 0)
        for a, b in (([-0.30, v, 0.0], [0.30, v, 0.0]), ([v, -0.30, 0.0], [v, 0.30, 0.0])):
            p = cam.project(np.array([a, b]))
            d.line([tuple(p[0, :2]), tuple(p[1, :2])], fill=GRID, width=1)
    items = []
    if F["ok"]:
        for b, corners in zip(VB, F["boxes"]):
            fill, line = box_style(b)
            R = F["rot"][IDX[b]]
            pc = cam.project(corners)
            for f, (ax, sg) in zip(FACES, FACE_AXIS):
                k = 0.72 + 0.28 * max(0.0, float(R[:, ax] * sg @ LIGHT))
                items.append((float(pc[list(f), 2].mean()), "face", [tuple(pc[i, :2]) for i in f], shade(fill, k), line))
        segs = []
        for chain in (LEGS[0], LEGS[1], NECK):
            pts = [F["pos"][IDX[n]] for n in chain]
            segs += [(pts[i], pts[i + 1], LIMB, 4) for i in range(len(pts) - 1)]
        segs += [(F["pos"][IDX["ankle_left"]], F["feet"][0], FOOT_LINE, 6),
                 (F["pos"][IDX["ankle_right"]], F["feet"][1], FOOT_LINE, 6),
                 (F["pos"][IDX["jaw_soft"]], F["mouth"], FOOT_LINE, 6)]
        for a, b, col, w in segs:
            p = cam.project(np.array([a, b]))
            items.append((float(p[:, 2].mean()), "seg", [tuple(p[0, :2]), tuple(p[1, :2])], col, w))
        for n in [x for c in (LEGS[0], LEGS[1], NECK[1:]) for x in c]:
            p = cam.project(F["pos"][IDX[n]])[0]
            items.append((float(p[2]), "dot", tuple(p[:2]), JOINT, 7))
        for depth, kind, pts, col, w in sorted(items, key=lambda it: -it[0]):
            if kind == "face":
                d.polygon(pts, fill=col, outline=w)
            elif kind == "seg":
                d.line(pts, fill=col, width=w)
            else:
                x, y = pts
                d.ellipse([x - 4, y - 4, x + 4, y + 4], fill=col)
    draw_label(img, F)
    return img


def draw_label(img, F):
    """左上角标签条 (方块回放与真实网格渲染共用): 时间 / 策略 / 支撑 / 机身高度 / 倾角 / 片段号; 间断后 1 s 内加浅红底提示。"""
    d = ImageDraw.Draw(img)
    fnt = font()
    txt = label_text(F) if F["ok"] else "%s   IMU 没有有效四元数" % time.strftime("%H:%M:%S", time.localtime(F["wall"]))
    warn = "间断 %s" % fmt_gap(F["recent"]) if F.get("recent") else ""
    d.rectangle([8, 8, 8 + d.textlength(txt + warn, font=fnt) + 30, 34], fill=(255, 255, 255))
    d.text((15, 12), txt, fill=TEXT, font=fnt)
    if warn:                                        # 浅红底 + 红字 (⚠ 在雅黑里是空方框, 不用符号)
        x0 = 15 + d.textlength(txt, font=fnt) + 4
        d.rectangle([x0, 9, x0 + d.textlength(warn, font=fnt) + 10, 33], fill=(253, 224, 224))
        d.text((x0 + 5, 12), warn, fill=(176, 24, 24), font=fnt)
    return txt + warn


def chart_values(frames):
    h = np.array([f["h"] if f["ok"] else np.nan for f in frames]) * 1000.0
    t = np.array([f["tilt"] if f["ok"] else np.nan for f in frames])
    hmin, hmax = float(np.nanmin(h)), float(np.nanmax(h))
    pad = max(5.0, 0.12 * (hmax - hmin))
    lo, hi = min(hmin - pad, 105.0), max(hmax + pad, 125.0)
    return h, t, lo, hi


HTML_HEAD = r"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><title>FK 3D 骨架回放</title>
<style>
body{margin:0;background:#eceef1;color:#1e2026;font:14px/1.5 "Microsoft YaHei",system-ui,sans-serif}
#wrap{width:980px;margin:10px auto}
h1{font-size:16px;margin:0 0 6px}
.note{font-size:12px;color:#5a5f69;margin:0 0 8px}
canvas{display:block;background:#f6f7f9;border:1px solid #c9ced6;border-radius:4px}
#c3d{width:960px;height:540px;cursor:grab}
#chart{width:960px;height:150px;margin-top:6px}
#real{display:block;width:960px;margin-top:6px;border:1px solid #c9ced6;border-radius:4px;background:#fff}
#ctl{height:40px;margin-top:8px;display:flex;align-items:center;gap:10px}
#ctl button,#ctl select{height:30px;font-size:13px;flex:0 0 auto}
#seek{flex:1 1 auto;min-width:200px}
#ro{width:380px;font-size:13px;white-space:nowrap;flex:0 0 auto}
#views{min-height:30px;margin-top:4px;display:flex;gap:8px;align-items:center;flex-wrap:wrap}
#views > span:first-child{flex:0 0 auto;white-space:nowrap}
#views button{height:26px;font-size:12px;flex:0 0 auto;white-space:nowrap;padding:0 10px}
#meta{font-size:12px;color:#5a5f69;flex:1 1 420px;min-width:0;word-break:keep-all}   /* keep-all: 中文不在词中间断行 (12-22 实测“机身高|度”被拆开) */
</style></head><body><div id="wrap">
<h1>黑匣子 → 全身 3D 姿态（运动学重建）</h1>
<p class="note">拖动旋转视角，滚轮缩放。每个方块 = 该部件全部网格的包围盒（躯干黄，头浅黄，脚橙，舵机壳灰）。位置由 q15 + IMU 朝向 + MJCF 正运动学重建，<b>不是直测</b>：水平位置以躯干为原点，高度 = 最低触点贴地时躯干离地的高度（腾空时会被低估）。世界系 yaw 取自 IMU，窗口首帧朝向对齐到 +x。</p>
<canvas id="c3d" width="960" height="540"></canvas>
<canvas id="chart" width="960" height="150"></canvas>
<!--REAL-->
<div id="ctl">
<button id="play">暂停</button>
<select id="speed"><option value="0.1">0.1×</option><option value="0.25">0.25×</option><option value="0.5" selected>0.5×</option><option value="1">1×</option></select>
<input id="seek" type="range" min="0" value="0" step="1">
<span id="ro"></span>
</div>
<div id="views"><span>视角：</span><button data-v="side">侧面</button><button data-v="front">正面</button><button data-v="top">俯视</button><button data-v="iso">斜 45°</button>
<span id="meta"></span></div>
</div>
<script>
var __FK__ = """
HTML_TAIL = r""";
(function(){
"use strict";
var D = __FK__, F = D.frames, N = F.length;
var cv = document.getElementById("c3d"), ctx = cv.getContext("2d");
var cc = document.getElementById("chart"), g2 = cc.getContext("2d");
var cam = {theta:-90, pitch:15, dist:0.62, f:860, zc:0.165, dy:24, dx:0};
var st = {i:0, playing:true, speed:0.5, last:0};
var W = 960, H = 540, CW = 960, CH = 150;
var B = null;
function basis(){ var th = cam.theta * Math.PI / 180, p = cam.pitch * Math.PI / 180;
  var ct = Math.cos(th), sn = Math.sin(th), cp = Math.cos(p), sp = Math.sin(p);
  B = {X:[-sn, ct, 0], Y:[cp*ct, cp*sn, sp], Z:[-sp*ct, -sp*sn, cp]}; }
function proj(pts){
  var out = [], i, q, x, y, z, X, Y, Z, s;
  for (i = 0; i < pts.length; i++) { q = pts[i];
    x = q[0]; y = q[1]; z = q[2] - cam.zc;
    X = B.X[0]*x + B.X[1]*y + B.X[2]*z; Y = B.Y[0]*x + B.Y[1]*y + B.Y[2]*z; Z = B.Z[0]*x + B.Z[1]*y + B.Z[2]*z;
    s = cam.f / (cam.dist - Y);
    out.push([W/2 + cam.dx + s*X, H/2 + cam.dy - s*Z, cam.dist - Y]); }
  return out; }
function hexs(c){ return "rgb(" + c[0] + "," + c[1] + "," + c[2] + ")"; }
function shade(c, k){ return [Math.min(255, Math.round(c[0]*k)), Math.min(255, Math.round(c[1]*k)), Math.min(255, Math.round(c[2]*k))]; }
var FACES = [[0,1,3,2],[4,6,7,5],[0,4,5,1],[2,3,7,6],[0,2,6,4],[1,5,7,3]];
var AXIS = [[0,-1],[0,1],[1,-1],[1,1],[2,-1],[2,1]];
var SG = [[-1,-1,-1],[-1,-1,1],[-1,1,-1],[-1,1,1],[1,-1,-1],[1,-1,1],[1,1,-1],[1,1,1]];
var FL = [110,54,0], LIMB = [44,48,56], GRID = [205,210,218];
var LIGHT = [0.35,-0.55,0.76];
function fmtTime(w){ var d = new Date(w*1000); return ("0"+d.getHours()).slice(-2)+":"+("0"+d.getMinutes()).slice(-2)+":"+("0"+d.getSeconds()).slice(-2); }
function draw3d(){
  var f = F[st.i], it = [], i, j, k, p, v;
  ctx.fillStyle = "#f6f7f9"; ctx.fillRect(0,0,W,H);
  for (v = -0.30; v <= 0.3001; v += 0.05) {
    ctx.strokeStyle = hexs(GRID);
    p = proj([[-0.30, v, 0],[0.30, v, 0]]); ctx.beginPath(); ctx.moveTo(p[0][0],p[0][1]); ctx.lineTo(p[1][0],p[1][1]); ctx.stroke();
    p = proj([[v, -0.30, 0],[v, 0.30, 0]]); ctx.beginPath(); ctx.moveTo(p[0][0],p[0][1]); ctx.lineTo(p[1][0],p[1][1]); ctx.stroke(); }
  var txt;
  if (f.ok) {
    var bx, p0, R, pc, n, kk, dep, cs, s, lx, ly, lz, fill, line;
    for (j = 0; j < D.boxes.length; j++) {
      bx = D.boxes[j]; p0 = f.pos[bx.b]; R = f.rot[j]; cs = [];
      for (k = 0; k < 8; k++) { s = SG[k]; lx = bx.c[0] + s[0]*bx.h[0]; ly = bx.c[1] + s[1]*bx.h[1]; lz = bx.c[2] + s[2]*bx.h[2];
        cs.push([p0[0] + R[0]*lx + R[1]*ly + R[2]*lz, p0[1] + R[3]*lx + R[4]*ly + R[5]*lz, p0[2] + R[6]*lx + R[7]*ly + R[8]*lz]); }
      pc = proj(cs);
      for (k = 0; k < 6; k++) {
        n = [R[AXIS[k][0]]*AXIS[k][1], R[AXIS[k][0]+3]*AXIS[k][1], R[AXIS[k][0]+6]*AXIS[k][1]];
        kk = 0.72 + 0.28*Math.max(0, n[0]*LIGHT[0]+n[1]*LIGHT[1]+n[2]*LIGHT[2]);
        dep = (pc[FACES[k][0]][2] + pc[FACES[k][1]][2] + pc[FACES[k][2]][2] + pc[FACES[k][3]][2]) / 4;
        it.push([dep, 0, [pc[FACES[k][0]], pc[FACES[k][1]], pc[FACES[k][2]], pc[FACES[k][3]]], shade(bx.fill, kk), hexs(bx.line), 1.5]); } }
    for (j = 0; j < D.chains.length; j++) { var ch = D.chains[j], pts = [];
      for (k = 0; k < ch.length; k++) pts.push(f.pos[ch[k]]);
      for (k = 0; k < pts.length - 1; k++) { p = proj([pts[k], pts[k+1]]); it.push([(p[0][2]+p[1][2])/2, 1, [p[0], p[1]], hexs(LIMB), null, 4]); } }
    for (j = 0; j < D.joints.length; j++) { p = proj([f.pos[D.joints[j]]]); it.push([p[0][2], 2, [p[0]], hexs(LIMB), null, 4]); }
    for (j = 0; j < D.extra.length; j++) { p = proj([f.pos[D.extra[j][0]], f[D.extra[j][1]]]); it.push([(p[0][2]+p[1][2])/2, 1, [p[0], p[1]], hexs(FL), null, 6]); }
    it.sort(function(u, w){ return w[0] - u[0]; });
    for (j = 0; j < it.length; j++) {
      if (it[j][1] === 0) { ctx.fillStyle = hexs(it[j][3]); ctx.strokeStyle = it[j][4]; ctx.lineWidth = it[j][5]; ctx.beginPath();
        ctx.moveTo(it[j][2][0][0], it[j][2][0][1]); for (k = 1; k < 4; k++) ctx.lineTo(it[j][2][k][0], it[j][2][k][1]); ctx.closePath(); ctx.fill(); ctx.stroke(); }
      else if (it[j][1] === 1) { ctx.strokeStyle = it[j][3]; ctx.lineWidth = it[j][5]; ctx.beginPath(); ctx.moveTo(it[j][2][0][0], it[j][2][0][1]); ctx.lineTo(it[j][2][1][0], it[j][2][1][1]); ctx.stroke(); }
      else { ctx.fillStyle = it[j][3]; ctx.beginPath(); ctx.arc(it[j][2][0][0], it[j][2][0][1], 4, 0, 6.2832); ctx.fill(); } }
    txt = fmtTime(f.wall) + "   策略 " + f.policy + "   支撑 " + f.support + "   h = " + (1000*f.h).toFixed(1) + " mm   倾角 " + f.tilt.toFixed(1) + "°";
    if (f.nseg > 1) { txt += "   片段 " + f.seg + "/" + f.nseg; }
    if (f.recent > 0) { txt += "   ⚠ 距上一段 " + (f.recent < 10 ? f.recent.toFixed(1) : f.recent.toFixed(0)) + " s (事件窗口间断)"; }
  } else { txt = fmtTime(f.wall) + "   这一帧 IMU 没有有效四元数"; }
  ctx.font = "14px 'Microsoft YaHei', sans-serif";
  ctx.fillStyle = "rgba(255,255,255,0.92)"; ctx.fillRect(8, 8, ctx.measureText(txt).width + 14, 26);
  ctx.fillStyle = (f.ok ? "#1e2026" : "#a33"); ctx.fillText(txt, 15, 27);
}
function drawChart(){
  var lo = D.chart.lo, hi = D.chart.hi, i, x, y, started;
  g2.fillStyle = "#ffffff"; g2.fillRect(0,0,CW,CH);
  var TOP = 24;   // 图区顶边: 上方 0…20 px 留给图例 (12-22 实测图例白底盖住了右端的高度曲线)
  var X = function(i){ return 70 + (CW-90)*i/Math.max(1,N-1); }, Y = function(v){ return TOP + (CH-28-TOP)*(1-(v-lo)/(hi-lo)); };
  g2.strokeStyle = "#e1e4e9"; g2.font = "12px sans-serif"; g2.fillStyle = "#555"; g2.lineWidth = 1;
  [lo,(lo+hi)/2,hi].forEach(function(v){ g2.beginPath(); g2.moveTo(70,Y(v)); g2.lineTo(CW-20,Y(v)); g2.stroke(); g2.fillText(v.toFixed(0)+" mm", 8, Y(v)+4); });
  g2.strokeStyle = "#969aa2"; g2.beginPath(); started = false;
  for (i = 0; i < N; i++) { if (D.chart.tilt[i] === null || F[i].gap > 0) { started = false; continue; } y = Y(lo + (hi-lo)*D.chart.tilt[i]/180); if (!started) { g2.moveTo(X(i), y); started = true; } else g2.lineTo(X(i), y); }
  g2.stroke();
  g2.strokeStyle = "#1f6fdb"; g2.lineWidth = 2; g2.beginPath(); started = false;
  for (i = 0; i < N; i++) { if (D.chart.h[i] === null || F[i].gap > 0) { started = false; continue; } if (!started) { g2.moveTo(X(i), Y(D.chart.h[i])); started = true; } else g2.lineTo(X(i), Y(D.chart.h[i])); }
  g2.stroke(); g2.lineWidth = 1;
  g2.strokeStyle = "#c0392b"; g2.fillStyle = "#c0392b"; g2.setLineDash([4,4]);
  // 间断标签: 垫白底 (别让灰色倾角曲线从字上划过, 验收意见)。
  // 两个间断挨得近时 (12-20: 第 194/195 帧只差 3 px) 白底会互相盖字 → 横向重叠的标签归成一簇,
  // 簇内按时间先后自上而下每行一个 (行距 18 px, 最下面一行是 CH−36); 先画完全部白底再画字
  var labs = [], lbl, lx, ly, lw, a, c0;
  for (i = 1; i < N; i++) { if (F[i].gap > 0) { x = X(i); g2.beginPath(); g2.moveTo(x, TOP); g2.lineTo(x, CH-22); g2.stroke(); g2.setLineDash([]);
    lbl = "间断 " + (F[i].gap < 10 ? F[i].gap.toFixed(1) : F[i].gap.toFixed(0)) + " s"; lx = x > CW - 110 ? x - 78 : x + 4; lw = g2.measureText(lbl).width;
    labs.push([lx, lbl, lw, 0]); } }
  for (a = 0, c0 = 0; a <= labs.length; a++) {                       // 簇 = 时间上相邻且横向重叠的连续标签
    if (a < labs.length && a > c0 && labs[a][0] < labs[a-1][0] + labs[a-1][2] + 6 && labs[a-1][0] < labs[a][0] + labs[a][2] + 6) { continue; }
    for (i = c0; i < a; i++) { labs[i][3] = (a - c0 - 1) - (i - c0); }   // 行号 0 = 最下面; 簇内先出现的在上
    c0 = a; }
  for (a = 0; a < labs.length; a++) { g2.fillStyle = "#ffffff"; g2.fillRect(labs[a][0] - 3, CH - 48 - 18 * labs[a][3], labs[a][2] + 6, 15); }
  for (a = 0; a < labs.length; a++) { lx = labs[a][0]; lbl = labs[a][1]; ly = CH - 36 - 18 * labs[a][3];
    g2.fillStyle = "#c0392b"; g2.fillText(lbl, lx, ly); }
  g2.setLineDash([4,4]);
  g2.setLineDash([]);
  x = X(st.i); g2.strokeStyle = "#dc3c3c"; g2.beginPath(); g2.moveTo(x, TOP); g2.lineTo(x, CH-22); g2.stroke();   // 从图区顶边画起, 不穿过上方的图例
  g2.fillStyle = "#dc3c3c"; g2.fillText(fmtTime(F[st.i].wall), Math.min(x+4, CW-70), CH-8);
  var lg = "蓝: 机身高度 (mm)    灰: 倾角 (0–180° 映射到同一纵轴)    红线: 当前帧", lw = g2.measureText(lg).width;   // 图例在图区上方的独立一行 (12-22 改: 垫白底压在图上会盖住右端的高度曲线)
  g2.fillStyle = "#787c84"; g2.fillText(lg, CW - 20 - lw, 14);
}
function framePts(f){   // 这一帧要画的所有点: 盒子角点 / 关节 / 脚 / 嘴
  var all = [], j, k, bx, p0, R, s, lx, ly, lz;
  for (j = 0; j < D.boxes.length; j++) { bx = D.boxes[j]; p0 = f.pos[bx.b]; R = f.rot[j];
    for (k = 0; k < 8; k++) { s = SG[k]; lx = bx.c[0] + s[0]*bx.h[0]; ly = bx.c[1] + s[1]*bx.h[1]; lz = bx.c[2] + s[2]*bx.h[2];
      all.push([p0[0] + R[0]*lx + R[1]*ly + R[2]*lz, p0[1] + R[3]*lx + R[4]*ly + R[5]*lz, p0[2] + R[6]*lx + R[7]*ly + R[8]*lz]); } }
  for (j = 0; j < D.joints.length; j++) { all.push(f.pos[D.joints[j]]); }
  for (j = 0; j < D.extra.length; j++) { all.push(f.pos[D.extra[j][0]]); all.push(f[D.extra[j][1]]); }
  return all; }
function extents(){   // 窗口内所有帧投到画面上的范围 [x最小, x最大, y最小, y最大]
  var m = 1e9, M = -1e9, n = 1e9, Nn = -1e9, i, j, p;
  for (i = 0; i < N; i++) { if (!F[i].ok) { continue; } p = proj(framePts(F[i]));
    for (j = 0; j < p.length; j++) { if (p[j][0] < m) { m = p[j][0]; } if (p[j][0] > M) { M = p[j][0]; } if (p[j][1] < n) { n = p[j][1]; } if (p[j][1] > Nn) { Nn = p[j][1]; } } }
  return [m, M, n, Nn]; }
function fitView(){   // 自动取景 (2026-12-22; 验收: 斜视预设下右脚盒子的底角贴着画布底边): 罩住窗口内所有帧, 四周留 10 px, 顶部让出标签条 (46 px)
  basis();
  var e = extents(); if (e[0] > e[1]) { return; }
  cam.f = Math.max(200, Math.min(4000, cam.f * Math.min((W - 20) / Math.max(1, e[1] - e[0]), (H - 56) / Math.max(1, e[3] - e[2])) * 0.96)); basis();
  e = extents();
  cam.dx += W / 2 - (e[0] + e[1]) / 2; cam.dy += (46 + H - 10) / 2 - (e[2] + e[3]) / 2; basis();
}
function show(){
  draw3d(); drawChart();
  document.getElementById("seek").value = String(st.i);
  var f = F[st.i];
  document.getElementById("ro").textContent = f.ok ? ("帧 " + st.i + "/" + N + "   h " + (1000*f.h).toFixed(1) + " mm   倾角 " + f.tilt.toFixed(1) + "°   支撑 " + f.support) : ("帧 " + st.i + "/" + N + "   IMU 无效");
}
function loop(now){
  requestAnimationFrame(loop);
  if (!st.playing) { st.last = 0; return; }
  if (!st.last) st.last = now;
  var nadv = Math.floor((now - st.last) * st.speed / 20);
  if (nadv >= 1) { st.i = (st.i + nadv) % N; st.last += nadv * 20 / st.speed; show(); }
}
document.getElementById("play").onclick = function(){ st.playing = !st.playing; this.textContent = st.playing ? "暂停" : "播放"; st.last = 0; };
document.getElementById("speed").onchange = function(){ st.speed = parseFloat(this.value); st.last = 0; };
document.getElementById("seek").oninput = function(){ st.i = parseInt(this.value, 10); show(); };
var views = {side:[-90,15,0.62], front:[0,10,0.62], top:[-90,88,0.62], iso:[-135,22,0.74]};   // [方位角, 仰角, 距离]   // iso 仰角 22°: 30° 时躺倒帧的脚会被画布底边切掉 (2026-12-21 实拍)
Array.prototype.forEach.call(document.querySelectorAll("#views button"), function(b){ b.onclick = function(){ var v = views[b.getAttribute("data-v")];
  cam.theta = v[0]; cam.pitch = v[1]; cam.dist = v[2]; cam.f = 860; cam.dx = 0; cam.dy = 24; fitView(); show(); }; });   // 点预设: 回到默认焦距再自动取景
var drag = null;
cv.onmousedown = function(e){ drag = [e.clientX, e.clientY, cam.theta, cam.pitch]; cv.style.cursor = "grabbing"; };
window.onmousemove = function(e){ if (!drag) return; cam.theta = drag[2] + (e.clientX - drag[0]) * 0.4; cam.pitch = Math.max(-5, Math.min(89, drag[3] - (e.clientY - drag[1]) * 0.3)); basis(); show(); };
window.onmouseup = function(){ drag = null; cv.style.cursor = "grab"; };
cv.onwheel = function(e){ e.preventDefault(); cam.dist = Math.max(0.25, Math.min(2.0, cam.dist * (1 + (e.deltaY > 0 ? 0.1 : -0.1)))); show(); };
document.getElementById("seek").max = String(N - 1);
document.getElementById("meta").textContent = D.caption;
fitView(); show(); requestAnimationFrame(loop);
})();
</script></body></html>
"""


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="FK 重建结果 → 回放页 / 动图 / 关键帧条带")
    ap.add_argument("dir")
    ap.add_argument("--at", default=None, help='"MM-DD HH:MM:SS" 或 "HH:MM:SS"; 不给则自动挑高度变化最大的一段')
    ap.add_argument("--sec", type=float, default=6.0)
    ap.add_argument("--fps", type=float, default=20.0)
    ap.add_argument("--no-html", action="store_true")
    ap.add_argument("--no-gif", action="store_true")
    ap.add_argument("--real", default=None, help="同目录 bb_fk_render.py 的输出后缀; 给了就把真实网格动图 fk_render_<后缀>.gif 嵌进页面")
    ap.add_argument("--stem", default="fk_replay", help="输出文件名主干: <stem>.html / .gif / _strip.png")
    args = ap.parse_args()
    d = Path(args.dir)
    z = np.load(d / "fk_frames.npz", allow_pickle=False)
    meta = json.loads(str(z["meta"]))
    IDX.clear()
    IDX.update({n: i for i, n in enumerate(meta["body_names"])})
    VB[:] = [b for b in VB_ORDER if b in meta["visual_boxes"]]
    i0, i1 = pick_window(z, args.at, args.sec)
    frames = build(z, meta, i0, i1)
    dt = float(np.median(np.diff(z["wall"])))
    hs = np.array([f["h"] for f in frames if f["ok"]])
    t0 = time.strftime("%m-%d %H:%M:%S", time.localtime(frames[0]["wall"]))
    gaps = [f["gap"] for f in frames if f["gap"]]
    span = "共 %.1f s" % (frames[-1]["wall"] - frames[0]["wall"])
    if gaps:
        span += "（含 %d 处事件窗口间断，最长 %s；间断处回放不连贯）" % (len(gaps), fmt_gap(max(gaps)))
    cap = "窗口 %s 起 %s，%d 帧（%.0f Hz）；机身高度\u00a0%.1f\u2011%.1f\u00a0mm；模型 %s" % (     # 这一段别被折行拆开 (验收意见)
        t0, span, len(frames), 1 / dt, 1000 * hs.min(), 1000 * hs.max(), Path(meta["model"]).name)
    print(cap)
    if not args.no_html:
        h, t, lo, hi = chart_values(frames)
        data = dict(
            caption=cap,
            chains=[[IDX[n] for n in c] for c in (LEGS[0], LEGS[1], NECK)],
            joints=[IDX[n] for n in LEGS[0][1:] + LEGS[1][1:] + NECK[1:]],
            extra=[[IDX["ankle_left"], "feet0"], [IDX["ankle_right"], "feet1"], [IDX["jaw_soft"], "mouth"]],
            boxes=[dict(b=IDX[b], c=meta["visual_boxes"][b]["center"], h=meta["visual_boxes"][b]["half"], fill=list(box_style(b)[0]), line=list(box_style(b)[1]))
                   for b in VB],
            chart=dict(lo=lo, hi=hi, h=[None if not np.isfinite(v) else round(float(v), 2) for v in h],
                       tilt=[None if not np.isfinite(v) else round(float(v), 2) for v in t]),
            frames=[dict(ok=f["ok"], pos=[[round(float(v), 4) for v in p] for p in f["pos"]],
                         rot=[[round(float(v), 4) for v in f["rot"][IDX[b]].reshape(9)] for b in VB],
                         mouth=[round(float(v), 4) for v in f["mouth"]], feet0=[round(float(v), 4) for v in f["feet"][0]],
                         feet1=[round(float(v), 4) for v in f["feet"][1]],
                         h=round(f["h"], 5), tilt=round(f["tilt"], 2), policy=f["policy"], support=f["support"], wall=round(f["wall"], 3),
                         gap=round(f["gap"], 2), recent=round(f["recent"], 2), seg=f["seg"], nseg=f["nseg"])
                   for f in frames])
        real = ""
        if args.real:
            real = ('<p class="note" style="margin-top:8px">真实网格渲染（MuJoCo 画训练仓库的 MJCF；事件窗口间断处停 0.9 s）：'
                    '<a href="fk_render_%s.webp">fk_render_%s.webp</a></p>'
                    '<img id="real" src="fk_render_%s.gif" alt="fk_render_%s.gif 不在同目录: 先跑 bb_fk_render.py --stem %s">'
                    % (args.real, args.real, args.real, args.real, args.real))
        html = (HTML_HEAD + json.dumps(data, ensure_ascii=False, separators=(",", ":")) + HTML_TAIL).replace("<!--REAL-->", real)
        (d / (args.stem + ".html")).write_text(html, encoding="utf-8")
        print("已写出 %s（%.0f KB）" % (d / (args.stem + ".html"), len(html.encode("utf-8")) / 1024))
    if not args.no_gif:
        step = max(1, int(round((1 / dt) / args.fps)))
        # 取景要罩住整只鸭: 站直时头顶在约 0.28–0.30 m, 标签条又占掉顶部 34 px —— 画面可见范围约 −0.05…0.31 m
        # (2026-12-21 改; 前两版 f=1000 / f=760, zc=0.125 都把头切在了画面外)
        cam = Cam(W=640, H=400, f=620, zc=0.165, dy=18)
        # 自动取景 (2026-12-22 改; 手调的 f=620 在躺倒帧把脚盒子裁在画面外): 罩住窗口内每一帧的盒子角点 / 关节 / 脚 / 嘴
        P = np.vstack([np.vstack([np.vstack(f["boxes"]), f["pos"], f["feet"], f["mouth"][None]]) for f in frames if f["ok"]])
        fit_cam(cam, P)
        pp = cam.project(P)[:, :2]
        assert pp[:, 0].min() >= 8 and pp[:, 0].max() <= 632 and pp[:, 1].min() >= 36 and pp[:, 1].max() <= 392, "自动取景没罩住: x %.0f…%.0f, y %.0f…%.0f" % (
            pp[:, 0].min(), pp[:, 0].max(), pp[:, 1].min(), pp[:, 1].max())
        print("自动取景: f=%.0f dx=%+.0f dy=%+.0f; 内容 x %.0f…%.0f, y %.0f…%.0f px" % (cam.f, cam.dx, cam.dy, pp[:, 0].min(), pp[:, 0].max(), pp[:, 1].min(), pp[:, 1].max()))
        imgs = []
        for i in range(0, len(frames), step):
            imgs.append(draw(Image.new("RGB", (640, 400)), frames[i], cam))
        imgs[0].save(d / (args.stem + ".gif"), save_all=True, append_images=imgs[1:], duration=int(1000 * step * dt), loop=0)
        print("已写出 %s（%d 帧）" % (d / (args.stem + ".gif"), len(imgs)))
        strip = Image.new("RGB", (640 * 3, 400 * 2), (255, 255, 255))
        for k, i in enumerate(np.linspace(0, len(frames) - 1, 6).round().astype(int)):
            strip.paste(draw(Image.new("RGB", (640, 400)), frames[int(i)], cam), (640 * (k % 3), 400 * (k // 3)))
        strip.save(d / (args.stem + "_strip.png"))
        print("已写出 %s" % (d / (args.stem + "_strip.png")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
