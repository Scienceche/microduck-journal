#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""补丁 (2026-12-22, 幂等): aruco_track.py 加 --print <目录>: 生成可直接打印的码 (600 dpi、带留白、带 100 mm 校验尺)。
为什么: 真机验收要两张尺寸准确的纸码; 尺寸印错多少, 位置就错多少。打印时选“实际大小 / 100%”, 印完用尺量校验尺是不是 100 mm。
备份: aruco_track.py.bak-1222-print
用法: python decel_fall\patch_track_1222d.py"""
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TARGET = HERE / "aruco_track.py"

REPL = [
    ("def main():\n    sys.stdout.reconfigure(encoding=\"utf-8\")\n    ap = argparse.ArgumentParser(description=\"ArUco 动捕: 固定机位视频 → 鸭子码的世界系轨迹\")\n",
     '''def print_markers(a):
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
        W = max(n + 2 * pad, int(round(110 * mm)))
        page = np.full((H, W), 255, np.uint8)
        page[pad:pad + n, pad:pad + n] = img
        x0, y0 = pad, n + 2 * pad + int(round(8 * mm))          # 校验尺: 100 mm 横线, 每 10 mm 一道竖刻度
        cv2.line(page, (x0, y0), (x0 + int(round(100 * mm)), y0), 0, 6)
        for k in range(11):
            x = x0 + int(round(k * 10 * mm))
            cv2.line(page, (x, y0 - int(round(4 * mm))), (x, y0 + int(round(4 * mm))), 0, 4)
        cv2.putText(page, "id %d  %s  %.0f mm (黑框外缘)   |--- 100 mm ---|" % (mid, a.dict, side), (x0, y0 - int(round(7 * mm))),
                    cv2.FONT_HERSHEY_SIMPLEX, 1.6, 0, 4, cv2.LINE_AA)
        p = out / ("aruco_%s_id%d_%.0fmm_600dpi.png" % (a.dict, mid, side))
        cv2.imencode(".png", page)[1].tofile(str(p))
        print("已写出 %s (%d x %d px; 码 %d px = %.1f mm @600 dpi)" % (p, W, H, n, n / mm))
    print("打印时选“实际大小 / 不缩放”; 印完用尺量校验尺, 不是 100 mm 就按比例改 --marker-mm / --ref-mm (或重印)。")
    return 0


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="ArUco 动捕: 固定机位视频 → 鸭子码的世界系轨迹")
'''),
    ('    ap.add_argument("--estimate-focal", default=None, help="改做焦距估计: 给一张码正对镜头的照片")\n',
     '    ap.add_argument("--estimate-focal", default=None, help="改做焦距估计: 给一张码正对镜头的照片 (从同设置的视频里截一帧)")\n'
     '    ap.add_argument("--print", default=None, help="改做打印: 把鸭子码和参考码按给定尺寸生成到这个目录 (600 dpi png)")\n'),
    ("    if a.estimate_focal:\n        return estimate_focal(a)\n", "    if a.estimate_focal:\n        return estimate_focal(a)\n    if a.print:\n        return print_markers(a)\n"),
    ("  aruco_track.py --estimate-focal <图片> --dist-m 1.0 [--marker-mm 60]",
     "  aruco_track.py --estimate-focal <图片> --dist-m 1.0 [--marker-mm 60]\n"
     "  aruco_track.py --print <目录> [--marker-mm 60 --ref-mm 120 --id 0 --ref-id 1]      生成可打印的码 (带 100 mm 校验尺)"),
]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    s = TARGET.read_text(encoding="utf-8")
    b = TARGET.with_name(TARGET.name + ".bak-1222-print")
    if "def print_markers(" in s:
        print("aruco_track.py: 已经打过, 跳过")
        return 0
    for old, new in REPL:
        if new in s:
            continue
        n = s.count(old)
        assert n == 1, "待替换文本出现 %d 次 (应为 1): %r" % (n, old[:60])
        if not b.exists():
            shutil.copy2(TARGET, b)
            assert b.exists(), "备份没写成"
        s = s.replace(old, new)
    TARGET.write_text(s, encoding="utf-8")
    print("aruco_track.py: 加了 --print (%d 处); 备份: %s" % (len(REPL), b.name))
    return 0


if __name__ == "__main__":
    sys.exit(main())
