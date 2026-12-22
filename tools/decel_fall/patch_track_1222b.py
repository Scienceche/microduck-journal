#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""补丁 (2026-12-22, 幂等): aruco_track.py 支持镜头畸变系数 (--intrinsics 的 JSON 里可带 "dist"), 并把焦距估计的用法说清楚。
为什么: 手机广角有桶形畸变 (画面边缘几个到十几个像素), 码不在正中时位置会偏; 之前只读了 K、解位姿时不传畸变。
      另外: 手机录像常开防抖 (裁切放大), 录像的有效焦距和拍照的不一样 —— 焦距要从“同设置录的视频里截的一帧”上量, 不是从照片上量。
备份: aruco_track.py.bak-1222-dist
用法: python decel_fall\patch_track_1222b.py"""
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TARGET = HERE / "aruco_track.py"

REPL = [
    ("def reproj_err(obj, pts, K, rvec, tvec):\n    proj, _ = cv2.projectPoints(obj, rvec, tvec, K, None)\n",
     "def reproj_err(obj, pts, K, dist, rvec, tvec):\n    proj, _ = cv2.projectPoints(obj, rvec, tvec, K, dist)\n"),
    ("def pose_all(obj, pts, K):\n", "def pose_all(obj, pts, K, dist=None):\n"),
    ("    res = cv2.solvePnPGeneric(obj, pts, K, None, flags=cv2.SOLVEPNP_IPPE)\n",
     "    res = cv2.solvePnPGeneric(obj, pts, K, dist, flags=cv2.SOLVEPNP_IPPE)\n"),
    ("        ok, rv, tv = cv2.solvePnP(obj, pts, K, None, rv, tv, True, cv2.SOLVEPNP_ITERATIVE)\n",
     "        ok, rv, tv = cv2.solvePnP(obj, pts, K, dist, rv, tv, True, cv2.SOLVEPNP_ITERATIVE)\n"),
    ("            sols.append((rv, tv, reproj_err(obj, pts, K, rv, tv)))\n",
     "            sols.append((rv, tv, reproj_err(obj, pts, K, dist, rv, tv)))\n"),
    ("def intrinsics(a, W, H):\n    if a.intrinsics:\n        k = json.loads(Path(a.intrinsics).read_text(encoding=\"utf-8\"))\n        K = np.array(k[\"K\"], dtype=np.float64).reshape(3, 3)\n",
     "def intrinsics(a, W, H):\n    \"\"\"→ (K, dist)。dist = 畸变系数 (k1, k2, p1, p2[, k3]), 没给就是 None。\"\"\"\n    dist = None\n    if a.intrinsics:\n        k = json.loads(Path(a.intrinsics).read_text(encoding=\"utf-8\"))\n        K = np.array(k[\"K\"], dtype=np.float64).reshape(3, 3)\n"
     "        if k.get(\"dist\"):\n            dist = np.array([float(v) for v in k[\"dist\"]], dtype=np.float64)\n"),
    ("        K = np.array([[f, 0, a.cx if a.cx is not None else W / 2.0], [0, f, a.cy if a.cy is not None else H / 2.0], [0, 0, 1]], dtype=np.float64)\n    return K\n",
     "        K = np.array([[f, 0, a.cx if a.cx is not None else W / 2.0], [0, f, a.cy if a.cy is not None else H / 2.0], [0, 0, 1]], dtype=np.float64)\n    return K, dist\n"),
    ("    K = intrinsics(a, W, H)\n", "    K, dist = intrinsics(a, W, H)\n"),
    ("                d = pose_all(obj_d, corners[int(np.where(ids == a.id)[0][0])].reshape(4, 2).astype(np.float64), K)\n",
     "                d = pose_all(obj_d, corners[int(np.where(ids == a.id)[0][0])].reshape(4, 2).astype(np.float64), K, dist)\n"),
    ("                r = pose_all(obj_r, corners[int(np.where(ids == a.ref_id)[0][0])].reshape(4, 2).astype(np.float64), K)\n",
     "                r = pose_all(obj_r, corners[int(np.where(ids == a.ref_id)[0][0])].reshape(4, 2).astype(np.float64), K, dist)\n"),
    ("                        cv2.drawFrameAxes(vis, K, None, sol[0][0], sol[0][1], ",
     "                        cv2.drawFrameAxes(vis, K, dist, sol[0][0], sol[0][1], "),
    ("    ap.add_argument(\"--intrinsics\", default=None, help='JSON: {\"K\": [[fx,0,cx],[0,fy,cy],[0,0,1]]}')\n",
     "    ap.add_argument(\"--intrinsics\", default=None, help='JSON: {\"K\": [[fx,0,cx],[0,fy,cy],[0,0,1]], \"dist\": [k1,k2,p1,p2]}  (dist 可省)')\n"),
    ("                K=K.tolist(), focal_px=float(K[0, 0]), focal_source=",
     "                K=K.tolist(), dist=None if dist is None else dist.tolist(), focal_px=float(K[0, 0]), focal_source="),
    ("    \"\"\"一张图: 码正对镜头、距离已知 → 焦距 = 码在图上的边长(px) × 距离 / 码边长。\"\"\"\n",
     "    \"\"\"一张图: 码正对镜头、距离已知 → 焦距 = 码在图上的边长(px) × 距离 / 码边长。\n"
     "    图要用“和正式录像同一套设置录的视频里截的一帧”: 手机录像常开防抖 (画面被裁切放大), 录像的有效焦距和拍照的不一样。\"\"\"\n"),
    ("  • 相机内参: 默认按水平视场角 --hfov-deg 63° 估一个焦距 (手机主摄 / 网络摄像头量级)。**焦距差 10% 会带来厘米级误差** (自测: 鸭子离参考码\n"
     "    0.9 m 时最大 70 mm, 朝向偏 0.6–1.6°), 正式录之前用 --estimate-focal 量一次: 把码正对镜头放在已知距离 --dist-m 处拍一张。\n",
     "  • 相机内参: 默认按水平视场角 --hfov-deg 63° 估一个焦距 (手机主摄 / 网络摄像头量级)。**焦距差 10% 会带来厘米级误差** (自测: 鸭子离参考码\n"
     "    0.9 m 时最大 70 mm, 朝向偏 0.6–1.6°), 正式录之前用 --estimate-focal 量一次: 用**同一套录像设置**把码正对镜头放在已知距离 --dist-m 处录一段,\n"
     "    截一帧来量 (手机录像的防抖会裁切放大画面, 拍照量出来的焦距不能直接用)。量完拿正式录像跑一遍, 看“相机在世界系里的高度”和实际架的高度\n"
     "    差多少 (自测: 焦距多给 10%, 1.50 m 的相机读成 1.64 m, 码的高度 0.121 读成 0.112) —— 差得多就是焦距不对。\n"),
]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    s = TARGET.read_text(encoding="utf-8")
    b = TARGET.with_name(TARGET.name + ".bak-1222-dist")
    changed = []
    for old, new in REPL:
        if new in s:
            continue
        n = s.count(old)
        assert n == 1, "待替换文本出现 %d 次 (应为 1): %r" % (n, old[:60])
        if not b.exists():
            shutil.copy2(TARGET, b)
            assert b.exists(), "备份没写成"
        s = s.replace(old, new)
        changed.append(old.strip()[:34])
    if changed:
        TARGET.write_text(s, encoding="utf-8")
    print("aruco_track.py:", "；".join(changed) if changed else "已经是最新, 跳过", "| 备份:", b.name if b.exists() else "无 (还没改过)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
