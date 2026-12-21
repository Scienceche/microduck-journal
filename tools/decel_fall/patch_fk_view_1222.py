#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""补丁 (2026-12-22, 幂等): bb_fk_view.py —— 子代理视觉验收 (12-21) 提出的问题。
  1. [阻塞] 方块动图 / 条带第 6 格 (躺倒) 脚盒子被画面底边裁掉 → 加自动取景 fit_cam: 先缩放罩住窗口内每一帧的盒子角点 / 关节 / 脚 / 嘴,
     顶部让出标签条, 再用 dx / dy 居中; 取景后断言所有点都在画面内 (不过就报错)。
  2. [应改] 页面斜视预设下右脚盒子底角贴着画布底边 (y=624/625) → 页面同样自动取景 (fitView): 载入时和点预设时各做一次; 拖动 / 滚轮后不做。
  3. [应改] 图表里“间断 N s”被上升的灰色倾角曲线划穿 → 标签垫白底; 图例也垫白底 (红线游标不再压在图例上)。
  4. [小] 说明栏“机身高度 61.8–125.6 mm”被折行拆开 → 这一段用不换行空格 / 不换行连字符。
  5. 加 --stem (输出 <stem>.html / .gif / _strip.png), 之前靠事后改名。
备份: bb_fk_view.py.bak-1222-fit
用法: python decel_fall\patch_fk_view_1222.py"""
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
FIT_CAM = '''def fit_cam(cam, P, margin=12, top=42):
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


'''
JS_FIT = r'''function framePts(f){   // 这一帧要画的所有点: 盒子角点 / 关节 / 脚 / 嘴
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
'''
PAIRS = [
    # Cam: dx
    ('    dy = 主点下移 (像素): 画面中心往下挪, 顶部留给标签条。"""\n',
     '    dy = 主点下移 (像素): 画面中心往下挪, 顶部留给标签条; dx = 画面水平平移 (像素, 自动取景用)。"""\n'),
    ("        self.dist, self.f, self.target, self.W, self.H, self.dy = dist, f, np.array([0.0, 0.0, zc]), W, H, dy\n",
     "        self.dist, self.f, self.target, self.W, self.H, self.dy = dist, f, np.array([0.0, 0.0, zc]), W, H, dy\n        self.dx = 0.0\n"),
    ("        return np.stack([self.W / 2 + s * X, self.H / 2 + self.dy - s * Z, self.dist - Y], axis=1)\n\n\n_FONT = None\n",
     "        return np.stack([self.W / 2 + self.dx + s * X, self.H / 2 + self.dy - s * Z, self.dist - Y], axis=1)\n\n\n" + FIT_CAM + "_FONT = None\n"),
    # --stem
    ('    ap.add_argument("--real", default=None, help="同目录 bb_fk_render.py 的输出后缀; 给了就把真实网格动图 fk_render_<后缀>.gif 嵌进页面")\n',
     '    ap.add_argument("--real", default=None, help="同目录 bb_fk_render.py 的输出后缀; 给了就把真实网格动图 fk_render_<后缀>.gif 嵌进页面")\n'
     '    ap.add_argument("--stem", default="fk_replay", help="输出文件名主干: <stem>.html / .gif / _strip.png")\n'),
    ('        (d / "fk_replay.html").write_text(html, encoding="utf-8")\n        print("已写出 %s（%.0f KB）" % (d / "fk_replay.html", len(html.encode("utf-8")) / 1024))\n',
     '        (d / (args.stem + ".html")).write_text(html, encoding="utf-8")\n        print("已写出 %s（%.0f KB）" % (d / (args.stem + ".html"), len(html.encode("utf-8")) / 1024))\n'),
    # GIF: 自动取景
    ('        cam = Cam(W=640, H=400, f=620, zc=0.165, dy=18)\n        imgs = []\n',
     '        cam = Cam(W=640, H=400, f=620, zc=0.165, dy=18)\n'
     '        # 自动取景 (2026-12-22 改; 手调的 f=620 在躺倒帧把脚盒子裁在画面外): 罩住窗口内每一帧的盒子角点 / 关节 / 脚 / 嘴\n'
     '        P = np.vstack([np.vstack([np.vstack(f["boxes"]), f["pos"], f["feet"], f["mouth"][None]]) for f in frames if f["ok"]])\n'
     '        fit_cam(cam, P)\n'
     '        pp = cam.project(P)[:, :2]\n'
     '        assert pp[:, 0].min() >= 8 and pp[:, 0].max() <= 632 and pp[:, 1].min() >= 36 and pp[:, 1].max() <= 392, "自动取景没罩住: x %.0f…%.0f, y %.0f…%.0f" % (\n'
     '            pp[:, 0].min(), pp[:, 0].max(), pp[:, 1].min(), pp[:, 1].max())\n'
     '        print("自动取景: f=%.0f dx=%+.0f dy=%+.0f; 内容 x %.0f…%.0f, y %.0f…%.0f px" % (cam.f, cam.dx, cam.dy, pp[:, 0].min(), pp[:, 0].max(), pp[:, 1].min(), pp[:, 1].max()))\n'
     '        imgs = []\n'),
    ('        imgs[0].save(d / "fk_replay.gif", save_all=True, append_images=imgs[1:], duration=int(1000 * step * dt), loop=0)\n        print("已写出 %s（%d 帧）" % (d / "fk_replay.gif", len(imgs)))\n',
     '        imgs[0].save(d / (args.stem + ".gif"), save_all=True, append_images=imgs[1:], duration=int(1000 * step * dt), loop=0)\n        print("已写出 %s（%d 帧）" % (d / (args.stem + ".gif"), len(imgs)))\n'),
    ('        strip.save(d / "fk_replay_strip.png")\n        print("已写出 %s" % (d / "fk_replay_strip.png"))\n',
     '        strip.save(d / (args.stem + "_strip.png"))\n        print("已写出 %s" % (d / (args.stem + "_strip.png")))\n'),
    # 说明栏不折行 (不换行空格 U+00A0 / 不换行连字符 U+2011, 写成转义)
    ('    cap = "窗口 %s 起 %s，%d 帧（%.0f Hz）；机身高度 %.1f–%.1f mm；模型 %s" % (\n',
     '    cap = "窗口 %s 起 %s，%d 帧（%.0f Hz）；机身高度\\u00a0%.1f\\u2011%.1f\\u00a0mm；模型 %s" % (     # 这一段别被折行拆开 (验收意见)\n'),
    # JS: cam.dx
    ("var cam = {theta:-90, pitch:15, dist:0.62, f:860, zc:0.165, dy:24};\n", "var cam = {theta:-90, pitch:15, dist:0.62, f:860, zc:0.165, dy:24, dx:0};\n"),
    ("    out.push([W/2 + s*X, H/2 + cam.dy - s*Z, cam.dist - Y]); }\n", "    out.push([W/2 + cam.dx + s*X, H/2 + cam.dy - s*Z, cam.dist - Y]); }\n"),
    # 图例: 垫白底, 最后画
    ("  g2.fillStyle = \"#787c84\"; g2.fillText(\"蓝: 机身高度 (mm)    灰: 倾角 (0–180° 映射到同一纵轴)    红线: 当前帧\", CW-440, 14);\n", ""),
    ("  g2.fillStyle = \"#dc3c3c\"; g2.fillText(fmtTime(F[st.i].wall), Math.min(x+4, CW-70), CH-8);\n}\n",
     "  g2.fillStyle = \"#dc3c3c\"; g2.fillText(fmtTime(F[st.i].wall), Math.min(x+4, CW-70), CH-8);\n"
     "  var lg = \"蓝: 机身高度 (mm)    灰: 倾角 (0–180° 映射到同一纵轴)    红线: 当前帧\", lw = g2.measureText(lg).width;   // 图例最后画 + 白底: 曲线和游标不再压在字上\n"
     "  g2.fillStyle = \"#ffffff\"; g2.fillRect(CW - 26 - lw, 2, lw + 12, 16); g2.fillStyle = \"#787c84\"; g2.fillText(lg, CW - 20 - lw, 14);\n}\n"),
    # 间断标签: 垫白底
    ("    g2.fillText(\"间断 \" + (F[i].gap < 10 ? F[i].gap.toFixed(1) : F[i].gap.toFixed(0)) + \" s\", x > CW - 110 ? x - 74 : x + 4, CH - 36); g2.setLineDash([4,4]); } }\n",
     "    var lbl = \"间断 \" + (F[i].gap < 10 ? F[i].gap.toFixed(1) : F[i].gap.toFixed(0)) + \" s\", lx = x > CW - 110 ? x - 78 : x + 4;\n"
     "    g2.setLineDash([]); g2.fillStyle = \"#ffffff\"; g2.fillRect(lx - 3, CH - 47, g2.measureText(lbl).width + 6, 15);   // 白底: 别让灰色倾角曲线从字上划过 (验收意见)\n"
     "    g2.fillStyle = \"#c0392b\"; g2.fillText(lbl, lx, CH - 36); g2.setLineDash([4,4]); } }\n"),
    # JS: 自动取景
    ("function show(){\n  draw3d(); drawChart();\n", JS_FIT + "function show(){\n  draw3d(); drawChart();\n"),
    ("  cam.theta = v[0]; cam.pitch = v[1]; cam.dist = v[2]; basis(); show(); }; });\n",
     "  cam.theta = v[0]; cam.pitch = v[1]; cam.dist = v[2]; cam.f = 860; cam.dx = 0; cam.dy = 24; fitView(); show(); }; });   // 点预设: 回到默认焦距再自动取景\n"),
    ("basis(); show(); requestAnimationFrame(loop);\n", "fitView(); show(); requestAnimationFrame(loop);\n"),
]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    p = HERE / "bb_fk_view.py"
    s = p.read_text(encoding="utf-8")
    if "def fit_cam(" in s and all(new in s for _, new in PAIRS):
        print("bb_fk_view.py: 已经打过, 跳过")
        return 0
    assert 'yaw = np.radians(z["yaw"][i0:i1])' in s, "先打 patch_units_1221.py"
    bak = HERE / "bb_fk_view.py.bak-1222-fit"
    if not bak.exists():
        shutil.copy2(p, bak)
        assert bak.exists(), "备份没写成"
    for old, new in PAIRS:
        n = s.count(old)
        assert n == 1, "待替换文本出现 %d 次 (应为 1): %r" % (n, old[:70])
        s = s.replace(old, new)
    p.write_text(s, encoding="utf-8")
    print("bb_fk_view.py: 已替换 %d 处, 备份 %s" % (len(PAIRS), bak.name))
    return 0


if __name__ == "__main__":
    sys.exit(main())
