#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""补丁 (2026-12-14 08:20): sync.sh 纳入"减速摔专项"脚本, 并把固件源码目录里的本地 .bak 备份挡在库外。

为什么: 12-14 的记录 (§6–§8) 引用的诊断/探针/队列/回放脚本全在 E:/duck_work/decel_fall 和 launch_run17*.py,
  而 sync.sh 的清单是 11 月定的, 一个都没收 —— 换台机器按记录复现不了。
  另外 sync_tree 是整目录 cp -r, robotd/src 里改固件前留的 control.rs.bak-* / main.rs.bak-* 会跟着进库 (之前从未入库, 0 个)。
守则 §1: 落盘执行; 锚点 assert; 备份; 打完 grep 复核; bash -n 语法检查。可重复执行。
"""
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

P = Path(r"E:\c1349\复刻microduck\microduck-journal\sync.sh")


def main():
    s = P.read_text(encoding="utf-8")
    if "tools/decel_fall" in s:
        print("已打过, 不重复")
        return
    bak = P.with_name(P.name + ".bak-20261214-" + datetime.now().strftime("%H%M%S"))
    shutil.copy2(P, bak)

    def rep(old, new):
        nonlocal s
        assert s.count(old) == 1, "锚点应恰好 1 次: %r (%d)" % (old[:50], s.count(old))
        s = s.replace(old, new)

    rep('    [ -f "E:/duck_work/$f" ] && cp -f "E:/duck_work/$f" tools/tests/\ndone\n',
        '    [ -f "E:/duck_work/$f" ] && cp -f "E:/duck_work/$f" tools/tests/\ndone\n'
        '# 减速摔专项（2026-12-14 加：decel_fall 的诊断/探针/队列/回放脚本 + run17 系列启动脚本，12-14 记录 §6–§8 引用的都在这）\n'
        'mkdir -p tools/decel_fall\n'
        'cp -f E:/duck_work/decel_fall/*.py tools/decel_fall/ 2>/dev/null\n'
        'for f in E:/duck_work/launch_run17*.py; do\n'
        '    [ -f "$f" ] && cp -f "$f" tools/eval/\n'
        'done\n')
    rep('find . -name "*.pyc" -delete 2>/dev/null\n',
        'find . -name "*.pyc" -delete 2>/dev/null\n'
        '# 改固件前留的本地备份（*.rs.bak-*）不入库（2026-12-14）\n'
        'find firmware/scienceche -name "*.rs.bak-*" -delete 2>/dev/null\n')

    P.write_bytes(s.replace("\r\n", "\n").encode("utf-8"))     # bash 脚本必须 LF
    c = P.read_text(encoding="utf-8")
    for key in ("tools/decel_fall", "launch_run17*.py", '-name "*.rs.bak-*" -delete'):
        assert key in c, key
    assert "\r" not in c, "CRLF 混入"
    r = subprocess.run(["bash", "-n", str(P)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    print("已打补丁: %s (备份 %s; bash -n 通过)" % (P, bak.name))


if __name__ == "__main__":
    sys.exit(main())
