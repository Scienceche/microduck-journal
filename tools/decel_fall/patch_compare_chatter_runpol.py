#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""补丁(2026-12-14): compare_chatter.py 的分段归类 bug。

bug: 段结束flush时用 cur_pol(结束那一帧的策略名)归类。后果:
     - 真正"stand 槽安静站立"的段, 只要鸭子随后开始走(cur_pol 变 walk) → 被记进 walk_runs;
     - "walk 槽行走"的段, 在松杆切 stand 的那一帧结束(cur_pol 变 stand) → 被记进 stand_runs。
     所以原先打印的"stand 槽 安静站立 std(Δa)=0.28-0.30, ρ1≈+0.4"实际主要是行走帧+摔倒前帧。
     修正后(acf_calib.py ①, 段内策略=stand): std(Δa)=0.15-0.21, ρ1 为负(-0.12~-0.25)。
修法: 记录段内策略 run_pol, flush 时按它归类。守则: 落盘 .py、assert 替换发生、备份、grep。
"""
import shutil
import sys
from datetime import datetime
from pathlib import Path

TARGET = Path(r"E:\duck_work\decel_fall\compare_chatter.py")

OLD_INIT = "    cur_pol, since_switch, run = None, 999, []\n"
NEW_INIT = "    cur_pol, since_switch, run, run_pol = None, 999, [], None   # run_pol = 段内策略(修复归类 bug)\n"
OLD_APPEND = "            run.append([tg[k] - HOME_S.get(k, 0.0) for k, _ in LEG])\n"
NEW_APPEND = (OLD_APPEND +
              "            run_pol = pol   # 2026-12-14: 归属按\"段内\"的策略, 不是\"段结束那一帧\"的策略\n")
OLD_FLUSH_A = "            if len(run) >= 20:\n                (stand_runs if cur_pol == \"stand\" else walk_runs).append(run)\n"
NEW_FLUSH_A = "            if len(run) >= 20:\n                (stand_runs if run_pol == \"stand\" else walk_runs).append(run)\n"
OLD_FLUSH_B = "    if len(run) >= 20:\n        (stand_runs if cur_pol == \"stand\" else walk_runs).append(run)\n"
NEW_FLUSH_B = "    if len(run) >= 20:\n        (stand_runs if run_pol == \"stand\" else walk_runs).append(run)\n"


def main():
    raw = TARGET.read_bytes()
    crlf = b"\r\n" in raw
    text = raw.decode("utf-8").replace("\r\n", "\n")
    assert "run_pol" not in text, "补丁已打过"
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    backup = TARGET.with_suffix(TARGET.suffix + ".bak-runpol-" + stamp)
    shutil.copy2(TARGET, backup)
    assert backup.read_bytes() == raw
    new = text
    for old, rep in ((OLD_INIT, NEW_INIT), (OLD_APPEND, NEW_APPEND), (OLD_FLUSH_A, NEW_FLUSH_A), (OLD_FLUSH_B, NEW_FLUSH_B)):
        n = new.count(old)
        assert n == 1, "锚点应恰好 1 次, 实际 %d: %r" % (n, old[:50])
        new = new.replace(old, rep)
    assert new.count("run_pol") == 5, new.count("run_pol")   # 初始化行 2 处(代码+注释) + 追加 1 + 两处 flush
    assert "stand_runs if cur_pol" not in new, "旧归类仍在"
    TARGET.write_bytes((new.replace("\n", "\r\n") if crlf else new).encode("utf-8"))
    print("已打补丁:", TARGET, "备份:", backup)


if __name__ == "__main__":
    sys.exit(main())
