#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""imu_build 迁移扫替: C:/imu_build 与 C:\\imu_build → E 盘等价物。
范围: E:\\imu_build 内全部 *.py + E:\\duck_work\\watch_status.py(活监控, 读 status.json)。
2026-12-12 迁移用, 归档于 microduck-journal/tools/migration/。"""
import glob
import os

PAIRS = [
    (b"C:\\\\imu_build", b"E:\\\\imu_build"),  # 转义写法(若有)
    (b"C:\\imu_build",  b"E:\\imu_build"),    # 反斜杠
    (b"C:/imu_build",    b"E:/imu_build"),    # 正斜杠
    (b"/c/imu_build",    b"/e/imu_build"),    # MSYS
]

targets = sorted(glob.glob(r"E:\imu_build\*.py"))
targets.append(r"E:\duck_work\watch_status.py")
targets = [t for t in targets if os.path.isfile(t)]
print("扫描 %d 个文件" % len(targets))

changed_files = changed_total = 0
for path in targets:
    raw = open(path, "rb").read()
    new, n = raw, 0
    for old, repl in PAIRS:
        c = new.count(old)
        if c:
            new = new.replace(old, repl)
            n += c
    if n:
        open(path, "wb").write(new)
        changed_files += 1
        changed_total += n
        print("  %3d 处  %s" % (n, path))
print("\n共 %d 文件 %d 处" % (changed_files, changed_total))
assert changed_total > 0, "零替换, 范围不对"

leftover = 0
for path in targets:
    raw = open(path, "rb").read()
    for old, _ in PAIRS:
        if raw.count(old):
            leftover += raw.count(old)
            print("残留!", path)
assert leftover == 0
print("OK 复核干净")
