#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""patch_journal_1220b.py 的纠错 (2026-12-20 01:12 写): 1220b 把“12-20 更正”那一条插错了位置 ——
锚点“这一类判据可能拦住。”在摘要第 4 条里, 不在 13:34:20 小节里 (小节里的句子是“…可能拦（ACTION_MAX …）”),
结果更正说明落进了摘要的编号列表中间。这里把它挪到 13:34:20 小节末条 (“…能不能拦要回放验证）。”) 之后。幂等。
用法: python decel_fall\patch_journal_1220c.py   (-W error)"""
import shutil
import sys
from datetime import datetime
from pathlib import Path

REVIEW = Path(r"E:\c1349\复刻microduck\microduck-journal\docs\调试记录-2026-12-20-下午遥控黑匣子复盘.md")
BAK = Path(r"E:\duck_work\decel_fall\journal_bak")
BULLET = "- **12-20 更正**：本小节原题写"
TARGET = "能不能拦要回放验证）。"


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    raw = REVIEW.read_bytes()
    crlf = b"\r\n" in raw
    lines = raw.decode("utf-8").replace("\r\n", "\n").split("\n")
    ib = [i for i, l in enumerate(lines) if l.startswith(BULLET)]
    it = [i for i, l in enumerate(lines) if TARGET in l]
    assert len(ib) == 1 and len(it) == 1, "更正条 %d 处, 目标条 %d 处 (都应为 1)" % (len(ib), len(it))
    if ib[0] == it[0] + 1:
        print("已在正确位置, 跳过")
        return 0
    shutil.copy2(REVIEW, BAK / (REVIEW.name + ".bak-" + datetime.now().strftime("%Y%m%d-%H%M%S")))
    line = lines.pop(ib[0])
    it = [i for i, l in enumerate(lines) if TARGET in l]
    assert len(it) == 1
    assert not lines[it[0] + 1].startswith(BULLET)
    lines.insert(it[0] + 1, line)
    assert not any(ch in line for ch in "\a\b\f\v")
    REVIEW.write_bytes(("\n".join(lines)).replace("\n", "\r\n" if crlf else "\n").encode("utf-8"))
    t = REVIEW.read_bytes().decode("utf-8").replace("\r\n", "\n").split("\n")
    k = [i for i, l in enumerate(t) if l.startswith(BULLET)]
    assert len(k) == 1 and TARGET in t[k[0] - 1] and "### 13:34:20" in "\n".join(t[max(0, k[0] - 12):k[0]])
    print("已挪到 13:34:20 小节末条之后 (第 %d 行)" % (k[0] + 1))
    for i in range(k[0] - 3, k[0] + 3):
        print("%4d %s" % (i + 1, t[i][:90]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
