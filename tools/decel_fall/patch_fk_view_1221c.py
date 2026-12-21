#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""补丁 (2026-12-21, 幂等): 间断提示改成“片段号 + 间断后 1 s 内持续提醒”。
为什么: 上一版只在间断后的第一帧标 (50 Hz 下闪 20 ms), 动图抽帧后根本看不见; 条带图取的 6 帧也正好绕开了那一帧。
改法: 每帧带 seg / nseg (第几个事件窗口片段), 多片段时标签常显“段 k/n”; 间断提示保留 1 s。曲线断线仍按间断帧。
备份: bb_fk_view.py.bak-1221-seg
用法: python decel_fall\patch_fk_view_1221c.py"""
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PAIRS = [
    ("    big = 3.0 * float(np.median(np.diff(w))) if len(w) > 2 else np.inf\n    for t in range(i1 - i0):\n        boxes = []",
     "    big = 3.0 * float(np.median(np.diff(w))) if len(w) > 2 else np.inf\n"
     "    gap = np.where(np.isfinite(gap) & (gap > big), gap, 0.0)   # 只在间断后的第一帧非 0\n"
     "    seg = 1 + np.cumsum(gap > 0)                                # 片段号: 每个事件窗口一段\n"
     "    recent = np.zeros(len(w))                                   # 间断后 1 s 内一直提醒 (否则提示只闪一帧, 动图里看不见)\n"
     "    b0 = None\n"
     "    for t in range(len(w)):\n"
     "        if gap[t] > 0:\n"
     "            b0 = t\n"
     "        if b0 is not None and w[t] - w[b0] < 1.0:\n"
     "            recent[t] = gap[b0]\n"
     "    for t in range(i1 - i0):\n        boxes = []"),
    ("                           gap=(float(gap[t]) if np.isfinite(gap[t]) and gap[t] > big else 0.0),",
     "                           gap=float(gap[t]), recent=float(recent[t]), seg=int(seg[t]), nseg=int(seg[-1]),"),
    ("    if F.get(\"gap\"):                                  # 间断帧: 电压让位给间断提示 (640 px 宽的画面放不下两样)\n        return base",
     "    if F.get(\"nseg\", 1) > 1:\n        base += \"   段 %d/%d\" % (F[\"seg\"], F[\"nseg\"])\n"
     "    if F.get(\"recent\"):                               # 间断后 1 s 内: 电压让位给间断提示 (640 px 宽的画面放不下两样)\n        return base"),
    ("    warn = \"⚠ 间断 %.0f s\" % F[\"gap\"] if F.get(\"gap\") else \"\"",
     "    warn = \"⚠ 间断 %.0f s\" % F[\"recent\"] if F.get(\"recent\") else \"\""),
    ("                         gap=round(f[\"gap\"], 2))",
     "                         gap=round(f[\"gap\"], 2), recent=round(f[\"recent\"], 2), seg=f[\"seg\"], nseg=f[\"nseg\"])"),
    ("    if (f.gap > 0) { txt += \"   ⚠ 距上一帧 \" + f.gap.toFixed(0) + \" s (事件窗口间断)\"; }",
     "    if (f.nseg > 1) { txt += \"   片段 \" + f.seg + \"/\" + f.nseg; }\n"
     "    if (f.recent > 0) { txt += \"   ⚠ 距上一段 \" + f.recent.toFixed(0) + \" s (事件窗口间断)\"; }"),
]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    p = HERE / "bb_fk_view.py"
    s = p.read_text(encoding="utf-8")
    if all(new in s for _, new in PAIRS):
        print("bb_fk_view.py: 已经打过, 跳过")
        return 0
    bak = HERE / "bb_fk_view.py.bak-1221-seg"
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
