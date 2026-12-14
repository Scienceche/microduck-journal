#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""只读 (2026-12-15 02:00): 看一个“每行都很长”的 md 文件里, 工作区版本相对 HEAD 改了什么 —— 每处改动只印“不同的那一小段”。

为什么要它: git diff 对超长行只能整行输出, 几 KB 一行看不过来; Bash 工具里 cut -c 会把中文切成乱码 (12-15 记录 §9.6)。
做法: git show HEAD:<文件> 与工作区文件逐行对齐 (difflib.SequenceMatcher, 按行), 对“替换”的行对再按字符做一次对齐,
  只印每处差异的前后各 --ctx 个字。
用法: python jdiff.py <仓库内相对路径> [--ctx 60] [--max 40]"""
import difflib
import subprocess
import sys
from pathlib import Path


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    rel = sys.argv[1]
    ctx = int(sys.argv[sys.argv.index("--ctx") + 1]) if "--ctx" in sys.argv else 60
    mx = int(sys.argv[sys.argv.index("--max") + 1]) if "--max" in sys.argv else 40
    old = subprocess.run(["git", "show", "HEAD:" + rel], capture_output=True).stdout.decode("utf-8").split("\n")
    new = Path(rel).read_text(encoding="utf-8").split("\n")
    print("HEAD %d 行 → 工作区 %d 行" % (len(old), len(new)))
    n = 0
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, old, new, autojunk=False).get_opcodes():
        if tag == "equal":
            continue
        for k in range(max(i2 - i1, j2 - j1)):
            a = old[i1 + k] if i1 + k < i2 else None
            b = new[j1 + k] if j1 + k < j2 else None
            n += 1
            if n > mx:
                continue
            if a is None:
                print("+%d: %s" % (j1 + k + 1, b[:ctx * 2]))
            elif b is None:
                print("-%d: %s" % (i1 + k + 1, a[:ctx * 2]))
            else:
                p = 0
                while p < min(len(a), len(b)) and a[p] == b[p]:
                    p += 1
                s = 0
                while s < min(len(a), len(b)) - p and a[-1 - s] == b[-1 - s]:
                    s += 1
                print("~%d (第 %d 字起): …%s【%s → %s】%s…  (长度 %d → %d)" % (
                    j1 + k + 1, p, a[max(0, p - ctx):p], a[p:len(a) - s][:ctx * 2], b[p:len(b) - s][:ctx * 2], a[len(a) - s:len(a) - s + ctx], len(a), len(b)))
    print("共 %d 处" % n)


if __name__ == "__main__":
    main()
