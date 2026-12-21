#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""探针 (2026-12-22; 离屏渲染): 验收判“真实网格里白色外壳渲染成中灰带黑斑 (疑似阴影贴图自阴影)” —— 找原因、试修法。
      同一帧 (斜视躺 / 斜视站) × 多种阴影 / 曝光设置, 每格给鸭子像素的亮度统计 (分割渲染取鸭子掩膜), 拼成一张对比图。
      V0 现状 | V1 关阴影 | V2 阴影贴图 8192 | V3 shadowclip 0.5 | V4 shadowclip 2 | V5 shadowscale 0.5 | V6 灯拉近到 2 m
      | V7 现状 + 环境光 .45 头灯 .40 | V8 关阴影 + 环境光 .45 头灯 .40
用法: python decel_fall\fk_probe28.py   → sessions/fk_3d/_probe28.png"""
import json
import sys
from pathlib import Path

import mujoco
import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bb_fk_render as fr  # noqa: E402
import bb_fk_view as fv  # noqa: E402

HERE = Path(__file__).resolve().parent
SH = mujoco.mjtRndFlag.mjRND_SHADOW


def lum(img):
    a = np.asarray(img, dtype=np.float64)
    return 0.299 * a[..., 0] + 0.587 * a[..., 1] + 0.114 * a[..., 2]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    fk = HERE / "sessions" / "fk_3d" / "blackbox_1220"
    z = np.load(fk / "fk_frames.npz", allow_pickle=False)
    meta = json.loads(str(z["meta"]))
    fv.IDX.update({n: i for i, n in enumerate(meta["body_names"])})
    fv.VB[:] = [b for b in fv.VB_ORDER if b in meta["visual_boxes"]]
    i0, i1 = fv.pick_window(z, "12-20 00:35:07", 5.0)
    frames = fv.build(z, meta, i0, i1)
    yaw = np.radians(z["yaw"][i0:i1].astype(np.float64))
    A = fr.rz(-(yaw[np.isfinite(yaw)][0]))
    pts = np.concatenate([np.vstack(f["boxes"]) for f in frames if f["ok"]])
    i_stand = int(np.argmin([abs(f["wall"] - fv.parse_t("12-20 00:35:07.0", 2026)) if f["ok"] else 9 for f in frames]))
    W, H = 640, 400
    az, el = 125.0, 12.0
    m, data = fr.build_scene(meta)
    c, dist = fr.auto_camera(pts, W, H, float(m.vis.global_.fovy))
    lid = m.light("fk_light").id
    fid = m.geom("fk_floor").id
    fr.aim_light(m, c, az)
    cam = mujoco.MjvCamera()
    mujoco.mjv_defaultCamera(cam)
    cam.lookat[:] = c
    cam.distance = dist
    cam.azimuth, cam.elevation = az, el
    ren = mujoco.Renderer(m, height=H, width=W)
    base = dict(shadowsize=4096, shadowclip=1.0, shadowscale=1.0, diff=0.50, amb=0.25, head=0.25, shadow=1, dist=fr.LIGHT_DIST)
    variants = [
        ("V0 现状", {}),
        ("V1 关阴影", dict(shadow=0)),
        ("V2 阴影贴图 8192", dict(shadowsize=8192)),
        ("V3 shadowclip 0.5", dict(shadowclip=0.5)),
        ("V4 shadowclip 2", dict(shadowclip=2.0)),
        ("V5 shadowscale 0.5", dict(shadowscale=0.5)),
        ("V6 灯拉近 2 m", dict(dist=2.0)),
        ("V7 现状 + 环 .45 头灯 .40", dict(amb=0.45, head=0.40)),
        ("V8 关阴影 + 环 .45 头灯 .40", dict(shadow=0, amb=0.45, head=0.40)),
    ]
    rows = [("斜视 躺 (末帧)", len(frames) - 1), ("斜视 站 (00:35:07.0)", i_stand)]
    CW, CH = 560, 370
    out = Image.new("RGB", (CW * len(rows), 30 + CH * len(variants)), (255, 255, 255))
    dr = ImageDraw.Draw(out)
    for k, (rname, _) in enumerate(rows):
        dr.text((CW * k + 8, 8), rname, fill=(20, 20, 20), font=fv.font(14))
    stats = {}
    for r, (name, v) in enumerate(variants):
        p = dict(base)
        p.update(v)
        m.vis.quality.shadowsize = p["shadowsize"]
        m.vis.map.shadowclip = p["shadowclip"]
        m.vis.map.shadowscale = p["shadowscale"]
        m.light_diffuse[lid] = [p["diff"]] * 3
        m.light_ambient[lid] = [p["amb"]] * 3
        m.vis.headlight.diffuse[:] = [p["head"]] * 3
        fr.LIGHT_DIST = p["dist"]
        fr.aim_light(m, c, az)
        for k, (_, i) in enumerate(rows):
            data.qpos[:] = fr.frame_qpos(z, i0 + i, A)
            mujoco.mj_forward(m, data)
            ren.update_scene(data, camera=cam)
            ren.scene.flags[SH] = p["shadow"]
            img = Image.fromarray(ren.render())
            ren.update_scene(data, camera=cam)
            ren.enable_segmentation_rendering()
            seg = ren.render()
            ren.disable_segmentation_rendering()
            duck = (seg[:, :, 1] == int(mujoco.mjtObj.mjOBJ_GEOM)) & (seg[:, :, 0] != fid) & (seg[:, :, 0] >= 0)
            floor = (seg[:, :, 1] == int(mujoco.mjtObj.mjOBJ_GEOM)) & (seg[:, :, 0] == fid)
            L = lum(img)
            dv = L[duck]
            ys, xs = np.where(duck)
            key = (r, k)
            stats[key] = (float(dv.mean()), float(np.percentile(dv, 10)), float(np.percentile(dv, 50)), float(np.percentile(dv, 90)),
                          float((dv < 60).mean()), float((dv > 200).mean()), float(L[floor].mean()))
            x0, x1, y0, y1 = max(0, xs.min() - 16), min(W, xs.max() + 16), max(0, ys.min() - 16), min(H, ys.max() + 16)
            crop = img.crop((x0, y0, x1, y1))
            s = min((CW - 8) / crop.width, (CH - 8) / crop.height)
            crop = crop.resize((int(crop.width * s), int(crop.height * s)), Image.LANCZOS)
            cell = Image.new("RGB", (CW, CH), (255, 255, 255))
            cell.paste(crop, ((CW - crop.width) // 2, 40 + (CH - 48 - crop.height) // 2))
            cd = ImageDraw.Draw(cell)
            cd.text((6, 3), name, fill=(20, 20, 20), font=fv.font(13))
            cd.text((6, 20), "鸭子 均值 %.0f  p10 %.0f  中位 %.0f  p90 %.0f  |  <60 占 %.0f%%  >200 占 %.0f%%  |  地面均值 %.0f" % stats[key], fill=(60, 60, 60), font=fv.font(12))
            out.paste(cell, (CW * k, 30 + CH * r))
        print("%-28s" % name + "   ".join("  |  %s: 鸭子 均值 %.0f p10 %.0f 中位 %.0f p90 %.0f  <60 %.0f%%  >200 %.0f%%  地面 %.0f" % ((rows[k][0],) + stats[(r, k)]) for k in range(len(rows))))
    ren.close()
    pth = HERE / "sessions" / "fk_3d" / "_probe28.png"
    out.save(pth)
    print("已写出", pth, out.size)
    return 0


if __name__ == "__main__":
    sys.exit(main())
