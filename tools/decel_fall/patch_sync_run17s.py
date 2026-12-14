#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""sync.sh 补丁 (2026-12-14 09:45): 把 run17s 的输入件 E:/duck_work/handover_states.json (真机交接状态池, 42 KB) 也收进 tools/decel_fall/。可重复执行。

为什么: 12-14 记录 §8.15 的训练配方依赖它 (set_handover_state 的 states_file); 池子由 make_handover_states.py + handover_pool_calib.py 生成,
  里面有真机 104 次松杆那一拍的关节角 / 重力 / walk 上一拍动作 + 差商估的速度, 没有任何密钥 / 口令。
守则 §1: 落盘执行; 锚点 assert 恰好 1 次; 备份; bash -n; 打完 grep 复核。
"""
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

P = Path(r"E:\c1349\复刻microduck\microduck-journal\sync.sh")
OLD = "cp -f E:/duck_work/decel_fall/*.py tools/decel_fall/ 2>/dev/null\n"
NEW = OLD + ("# run17s 的输入件: 真机交接状态池 (12-14 记录 §8.15; make_handover_states.py + handover_pool_calib.py 生成)\n"
             "cp -f E:/duck_work/handover_states.json tools/decel_fall/ 2>/dev/null\n")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    raw = P.read_bytes()
    crlf = b"\r\n" in raw
    s = raw.decode("utf-8").replace("\r\n", "\n")
    if "cp -f E:/duck_work/handover_states.json tools/decel_fall/" in s:
        print("已打过, 不重复")
        return
    assert s.count(OLD) == 1, s.count(OLD)
    bak = P.with_name(P.name + ".bak-run17s-" + datetime.now().strftime("%Y%m%d-%H%M%S"))
    shutil.copy2(P, bak)
    s = s.replace(OLD, NEW)
    out = s.replace("\n", "\r\n") if crlf else s
    P.write_bytes(out.encode("utf-8"))
    t = P.read_bytes().decode("utf-8")
    assert t.count("cp -f E:/duck_work/handover_states.json tools/decel_fall/") == 1
    assert (b"\r\n" in P.read_bytes()) == crlf
    r = subprocess.run(["bash", "-n", str(P)], capture_output=True, text=True)
    print("bash -n rc=%d %s" % (r.returncode, r.stderr.strip()[:200]))
    assert r.returncode == 0
    print("已打补丁: %s (备份 %s)" % (P, bak.name))


if __name__ == "__main__":
    main()
