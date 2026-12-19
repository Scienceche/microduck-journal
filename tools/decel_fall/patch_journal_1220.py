#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""12-20 复盘的 README 补记 (2026-12-20 00:25 写): 只往「步态/站立」状态行追加一格 (带自己的标记, 与 sec8/sec9/1219 的追加互不覆盖)。
用法: python decel_fall\patch_journal_1220.py"""
import shutil
import sys
from datetime import datetime
from pathlib import Path

JR = Path(r"E:\c1349\复刻microduck\microduck-journal")
R = JR / "README.md"
BAK = Path(r"E:\duck_work\decel_fall\journal_bak")
MARK = "12-20 复盘（12-19 下午黑匣子；12-20 记录）"   # 必须是 CELL 里实际出现的子串 (第一版把常量少写了"；12-20 记录", 回读断言恒假)
CELL = (
    " **12-20 复盘（12-19 下午黑匣子；12-20 记录）**：下午实际被遥控 13:05–13:18 与 13:34 前后两段（没开抽头，交接分母丢失）；"
    "49 事件 = fall 20 / recover 6 / brownout 10 / stuck 13，全在低压区（最低舵机 5.9–7.4 V，brownout×10）→ 不算基线。"
    "**3 起松杆交接栽**（13:07:41 / 13:11:55 / 13:34:20，0.3–0.8 s 内 6–13°→60°+，最低舵机 6.3 / 5.9 / 6.7 V）："
    "13:11:55 又见“推杆 0.75 s 就松”；**13:34:20 交接那一拍前倾 1.6°、侧倾 −0.6°——v4 草案姿态闸门（3°/6°）全放行，只有腿速 / 动作幅度类判据可能拦**。"
    "起身 6/6 自恢复。下次上机先 `session_tap.py start`。"
)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ts = datetime.now()
    BAK.mkdir(exist_ok=True)
    shutil.copy2(R, BAK / (R.name + ".bak-" + ts.strftime("%Y%m%d-%H%M%S")))
    s = R.read_text(encoding="utf-8")
    if MARK in s:
        print("已在, 跳过")
        return 0
    idx = [i for i, l in enumerate(s.split("\n")) if l.startswith("| 步态/站立（kissqy 自训模型） |")]
    assert len(idx) == 1, "步态/站立行锚点 (%d)" % len(idx)
    line = s.split("\n")[idx[0]]
    assert line.endswith(" |") and MARK not in line
    lines = s.split("\n")
    lines[idx[0]] = line[:-2].rstrip() + CELL + " |"
    s = "\n".join(lines)
    R.write_text(s, encoding="utf-8")
    t = R.read_text(encoding="utf-8")
    assert t.count(MARK) == 1 and t.count("| 步态/站立（kissqy 自训模型） |") == 1
    assert "\a" not in t and "\f" not in t and "\v" not in t and "\b" not in t
    print("README 步态/站立行已追加 12-20 复盘一格")
    return 0


if __name__ == "__main__":
    sys.exit(main())
