#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""补丁 (2026-12-22, 幂等): aruco_track.py 里两处把 csv 的列号数错了 —— “branch / rule”是第 11、12 列, 写成了第 10、11 列
      (复核视频的字幕打成 branch=2 (0), json 里“选了第 2 个解的帧数”实际数的是“候选解个数”)。只影响显示和统计, 不影响轨迹。
备份: aruco_track.py.bak-1222-branchcol
用法: python decel_fall\patch_track_1222c.py"""
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TARGET = HERE / "aruco_track.py"

REPL = [
    ('float(row[6]), row[10], row[11]), (12, 62),', 'float(row[6]), row[11], row[12]), (12, 62),'),
    ('duck_branch_counts={b: sum(1 for x in rows if x[2] == 1 and x[10] == b) for b in (0, 1)},',
     'duck_branch_counts={b: sum(1 for x in rows if x[2] == 1 and x[11] == b) for b in (0, 1)},'),
]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    s = TARGET.read_text(encoding="utf-8")
    b = TARGET.with_name(TARGET.name + ".bak-1222-branchcol")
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
        changed.append(old.strip()[:40])
    if changed:
        TARGET.write_text(s, encoding="utf-8")
    print("aruco_track.py:", "；".join(changed) if changed else "已经是最新, 跳过", "| 备份:", b.name if b.exists() else "无 (还没改过)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
