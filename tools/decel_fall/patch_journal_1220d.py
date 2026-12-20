#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""12-20 roulade 考据的 README 补记 (2026-12-20 02:05 写): 往「步态/站立」状态行再追加一格 (标记 MARKD, 与 1220b 的追加互不覆盖)。
用法: python decel_fall\patch_journal_1220d.py   (-W error; 先备份; 幂等)"""
import shutil
import sys
from datetime import datetime
from pathlib import Path

JR = Path(r"E:\c1349\复刻microduck\microduck-journal")
R = JR / "README.md"
BAK = Path(r"E:\duck_work\decel_fall\journal_bak")
MARKD = "12-20 roulade 考据"
CELL = (
    " **12-20 roulade 考据**：翻跟头 = 官方 RL 策略（episodic 1.0 s、chain true，按住 X 链发，窗口 150 ms）；"
    "在役模型 = 官方配方 `pollen-robotics/microduck_rl@8d0db749` 经 Training Studio 重训（10000 轮，2026-10-07，"
    "sha 目录 `59e15d7b…`）；黑匣子口径：`policy=roulade` 的 fall 事件 ≠ 真摔（翻滚本体扫过倾角阈值）。"
    "详见 12-20 roulade 记录。"
)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ts = datetime.now()
    BAK.mkdir(exist_ok=True)
    shutil.copy2(R, BAK / (R.name + ".bak-" + ts.strftime("%Y%m%d-%H%M%S")))
    raw = R.read_bytes()
    crlf = b"\r\n" in raw
    s = raw.decode("utf-8").replace("\r\n", "\n")
    if MARKD in s:
        print("已在, 跳过")
        return 0
    lines = s.split("\n")
    idx = [i for i, l in enumerate(lines) if l.startswith("| 步态/站立（kissqy 自训模型） |")]
    assert len(idx) == 1, "锚点 %d" % len(idx)
    line = lines[idx[0]]
    assert line.rstrip().endswith("|") and MARKD not in line
    lines[idx[0]] = line.rstrip()[:-1].rstrip() + CELL + " |"
    s2 = "\n".join(lines)
    assert not any(ch in s2 for ch in "\a\b\f\v")
    R.write_bytes((s2.replace("\n", "\r\n") if crlf else s2).encode("utf-8"))
    t = R.read_bytes().decode("utf-8").replace("\r\n", "\n")
    assert t.count(MARKD) == 1 and t.count("| 步态/站立（kissqy 自训模型） |") == 1
    print("README 步态/站立行已追加 roulade 考据一格")
    return 0


if __name__ == "__main__":
    sys.exit(main())
