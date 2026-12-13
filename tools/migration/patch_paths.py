#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""路径扫替: 把 E:\\duck_work 及工作区活件里的 C:\\duck_work 绝对路径替换为 E:\\duck_work。
覆盖四种写法: 反斜杠/双反斜杠(JSON、py源码转义)/正斜杠/MSYS 风格。
范围(只动活件, 不进 git 仓库内部, 不改历史 journal 文档):
  - E:\\duck_work 根下的 *.cmd *.py *.json *.txt
  - E:\\duck_work\\ota\\ 下全部上述扩展(递归)
  - E:\\duck_work\\kissqy-firmware\\.cargo\\config.toml (构建配置, 单独点名)
  - 工作区: microduck-journal/sync.sh 与 复刻microduck/AGENTS.md (速查表)
2026-12-12 迁移用, 用后归档于 microduck-journal/tools/migration/。"""
import glob
import os
import sys

DUCK = r"E:\duck_work"
WORKSPACE = r"E:\c1349\复刻microduck"

# (bytes 旧, bytes 新); 注意 python bytes 字面量里 \\\\ 才是文件里的两个反斜杠
PAIRS = [
    (b"C:\\\\duck_work", b"E:\\\\duck_work"),  # 文件里是 C:\\duck_work (转义写法)
    (b"C:\\duck_work",  b"E:\\duck_work"),     # 文件里是 C:\duck_work
    (b"C:/duck_work",    b"E:/duck_work"),     # 文件里是 C:/duck_work
    (b"/c/duck_work",    b"/e/duck_work"),     # MSYS/Git Bash 风格
]

targets = []
for ext in ("*.cmd", "*.py", "*.json", "*.txt"):
    targets += glob.glob(os.path.join(DUCK, ext))
    targets += glob.glob(os.path.join(DUCK, "ota", "**", ext), recursive=True)
targets.append(os.path.join(DUCK, "kissqy-firmware", ".cargo", "config.toml"))
targets.append(os.path.join(WORKSPACE, "microduck-journal", "sync.sh"))
targets.append(os.path.join(WORKSPACE, "AGENTS.md"))

# 去重 + 排序, 保持输出可读
targets = sorted(set(t for t in targets if os.path.isfile(t)))
print("扫描 %d 个文件" % len(targets))

changed_files = 0
changed_total = 0
for path in targets:
    with open(path, "rb") as f:
        raw = f.read()
    new = raw
    n = 0
    for old, repl in PAIRS:
        c = new.count(old)
        if c:
            new = new.replace(old, repl)
            n += c
    if n:
        with open(path, "wb") as f:
            f.write(new)
        changed_files += 1
        changed_total += n
        print("  %4d 处  %s" % (n, os.path.relpath(path, DUCK if path.startswith(DUCK) else WORKSPACE)))

print("\n共改 %d 个文件, %d 处引用" % (changed_files, changed_total))
assert changed_total > 0, "一个引用都没替换到, 范围或写法肯定不对"

# 复核: 全部目标文件里不应再有任何 C: 盘 duck_work 引用
leftover = 0
for path in targets:
    raw = open(path, "rb").read()
    for old, _ in PAIRS:
        c = raw.count(old)
        if c:
            leftover += c
            print("残留!", path, old, c)
assert leftover == 0, "仍有 %d 处残留" % leftover
print("OK 复核干净: 全部活件已指向 E:\\duck_work")
