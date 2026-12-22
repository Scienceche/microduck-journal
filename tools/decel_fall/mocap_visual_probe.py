#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""探针 (2026-12-22): 从自测的复核视频 track_draw.mp4 里抽几帧, 存成能看的图 (整帧缩小 + 码附近放大), 交视觉验收用。
用法: E:\duck_work\aruco_venv\Scripts\python.exe decel_fall\mocap_visual_probe.py [帧号 ...]   (默认 100 150 199 260)
产物: sessions\mocap_selftest\_vis_full_<帧>.png (960×540) 和 _vis_crops.png (各帧鸭子码 / 参考码附近放大 4 倍拼图)"""
import csv
import sys
from pathlib import Path

import cv2
import numpy as np

OUT = Path(__file__).resolve().parent / "sessions" / "mocap_selftest"


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    frames = [int(a) for a in sys.argv[1:]] or [100, 150, 199, 260]
    cap = cv2.VideoCapture(str(OUT / "track_draw.mp4"))
    rows = np.genfromtxt(OUT / "track_true.csv", delimiter=",", names=True, dtype=None, encoding="utf-8")
    tiles = []
    for n in frames:
        cap.set(cv2.CAP_PROP_POS_FRAMES, n)
        ok, img = cap.read()
        assert ok, "读不到第 %d 帧" % n
        cv2.imencode(".png", cv2.resize(img, None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA))[1].tofile(str(OUT / ("_vis_full_%d.png" % n)))
        # 画面里找绿色 / 红色的标注太绕, 直接从真值投影拿位置: 用 csv 里同一帧的 x,y 反推不到像素, 所以这里改用标注色块定位鸭子码
        r = rows[n]
        print("帧 %d: ok=%d x=%.3f y=%.3f yaw=%.1f branch=%s rule=%s" % (n, r["ok"], r["x_m"], r["y_m"], r["yaw_deg"], r["n_sol"], r["rule"]))
    cap.release()
    # 放大图: 用原视频 + 真值投影定位 (和 aruco_selftest 同一套投影), 每帧裁鸭子码和参考码附近 240×240 放大 3 倍
    import importlib.util
    spec = importlib.util.spec_from_file_location("st", Path(__file__).resolve().parent / "aruco_selftest.py")
    st = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(st)
    R, t = st.camera()
    cap = cv2.VideoCapture(str(OUT / "track_draw.mp4"))
    for n in frames:
        cap.set(cv2.CAP_PROP_POS_FRAMES, n)
        ok, img = cap.read()
        tt = st.T_VIDEO0 + n / st.FPS
        p, psi = st.traj(tt)
        uvd, _ = st.project(p[None, :], R, t)
        uvr, _ = st.project(np.zeros((1, 3)), R, t)
        for (uv, name) in ((uvd[0], "duck"), (uvr[0], "ref")):
            x0, y0 = int(round(uv[0])) - 120, int(round(uv[1])) - 120
            crop = img[max(0, y0):y0 + 240, max(0, x0):x0 + 240]
            crop = cv2.copyMakeBorder(crop, max(0, -y0), max(0, y0 + 240 - img.shape[0]), max(0, -x0), max(0, x0 + 240 - img.shape[1]), cv2.BORDER_CONSTANT, value=(40, 40, 40))
            big = cv2.resize(crop, None, fx=3, fy=3, interpolation=cv2.INTER_NEAREST)
            cv2.putText(big, "frame %d  %s  truth yaw %.1f" % (n, name, psi), (8, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 0), 2)
            tiles.append(big)
    cap.release()
    sheet = np.vstack([np.hstack(tiles[i:i + 2]) for i in range(0, len(tiles), 2)])
    cv2.imencode(".png", sheet)[1].tofile(str(OUT / "_vis_crops.png"))
    print("已写出 %s 和 _vis_full_<帧>.png" % (OUT / "_vis_crops.png"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
