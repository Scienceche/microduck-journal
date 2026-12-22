#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""补丁 (2026-12-22, 幂等): mocap_compare.py 的对时 —— 重叠太短的候选不参与; 最优解和次高相关差不多时明确警告。
为什么: 自测里真偏移 2.5 s (整段 10 s 都重叠, 相关 0.95), 假偏移 8.5 s 只重叠 4 s (里程计的第二段直走正好对上视频第一段的起步沿), 相关反而 0.99,
      旧逻辑只看相关系数就选了假的。重叠不到“最长重叠的一半”的候选不该赢。csv/json 里对时结果多带 overlap_s。
备份: mocap_compare.py.bak-1222-align
用法: python decel_fall\patch_compare_1222d.py"""
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TARGET = HERE / "mocap_compare.py"

REPL = [
    ("    corr = np.full(len(cands), np.nan)\n    for k, S in enumerate(cands):\n"
     "        tt = ow - float(ow[0]) - S\n        m = (tt >= mt[0]) & (tt <= mt[-1]) & np.isfinite(ov)\n        if m.sum() < 30:\n            continue\n",
     "    corr = np.full(len(cands), np.nan)\n    used = np.zeros(len(cands), dtype=int)            # 每个候选平移下参与相关的里程计帧数\n"
     "    for k, S in enumerate(cands):\n"
     "        tt = ow - float(ow[0]) - S\n        m = (tt >= mt[0]) & (tt <= mt[-1]) & np.isfinite(ov)\n        used[k] = int(m.sum())\n        if m.sum() < 30:\n            continue\n"),
    ('    assert np.isfinite(corr).any(), "搜索范围里没有重叠: 检查 --t0 / --offset"\n',
     '    assert np.isfinite(corr).any(), "搜索范围里没有重叠: 检查 --t0 / --offset"\n'
     '    # 重叠不到“最长重叠的一半”的候选不参与: 只对上一小段时, 一个起步沿就能凑出 0.99 的相关\n'
     '    # (自测: 真偏移 2.5 s 相关 0.95, 假偏移 8.5 s 只重叠 4 s 却 0.99)\n'
     '    corr[used < max(30, 0.5 * float(used.max()))] = np.nan\n'),
    ('    c_best = float(corr[kbest])\n',
     '    c_best = float(corr[kbest])\n'
     '    if c_far > c_best - 0.05:\n'
     '        print("⚠ 离最优解 1 s 以外还有相关 %.2f 的候选 (最优 %.2f): 对时可能有歧义 —— 用 --draw 的复核视频或 --from/--to 缩小范围再确认" % (c_far, c_best))\n'),
    ('        align=dict(offset_s=S, corr=c_best, corr_outside_1s=c_far, search_s=a.search, grid_step_s=step),\n',
     '        align=dict(offset_s=S, corr=c_best, corr_outside_1s=c_far, search_s=a.search, grid_step_s=step, overlap_odom_samples=int(used[kbest])),\n'),
]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    s = TARGET.read_text(encoding="utf-8")
    b = TARGET.with_name(TARGET.name + ".bak-1222-align")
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
    print("mocap_compare.py:", "；".join(changed) if changed else "已经是最新, 跳过", "| 备份:", b.name if b.exists() else "无 (还没改过)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
