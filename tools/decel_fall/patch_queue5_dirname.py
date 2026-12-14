#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""queue5_eval.py 补丁 (2026-12-14 21:06): run_dir 找的文件名错了 —— 启动器 (launch_run17u.py / v) 写的是 run17u_dir.txt / run17v_dir.txt
("run" + 编号), 队列拼的是 "%s_dir.txt" % run = r17u_dir.txt / r17v_dir.txt (少一个 n) → 队列 2.5 小时没找到任何存点 (q5.log 全是"等待中")。
改成两个名字都认 (run17u_dir.txt 优先, r17u_dir.txt 兼容), 免得以后命名再变。可重复执行; 打完要重启队列才生效。"""
import py_compile
import shutil
import sys
from datetime import datetime
from pathlib import Path

P = Path(r"E:\duck_work\decel_fall\queue5_eval.py")
OLD = ('def run_dir(run):\n'
       '    p = DW / ("%s_dir.txt" % run)\n'
       '    name = p.read_text(encoding="utf-8").strip() if p.is_file() else ""\n'
       '    return (LOGS / name) if name else None\n')
NEW = ('def run_dir(run):\n'
       '    # 2026-12-14 21:06: 启动器写的是 run17u_dir.txt ("run"+编号); 原来的 "%s_dir.txt" % run = r17u_dir.txt 少一个 n, 队列因此 2.5h 找不到存点。两个名字都认。\n'
       '    for nm in ("run%s_dir.txt" % run[1:], "%s_dir.txt" % run):\n'
       '        p = DW / nm\n'
       '        if p.is_file():\n'
       '            name = p.read_text(encoding="utf-8").strip()\n'
       '            if name:\n'
       '                return (LOGS / name)\n'
       '    return None\n')


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    s = P.read_text(encoding="utf-8")
    if NEW in s:
        print("已打过, 不重复")
        return
    assert s.count(OLD) == 1, ("锚点", s.count(OLD))
    s = s.replace(OLD, NEW)
    bak = P.with_name(P.name + ".bak-dirname-" + datetime.now().strftime("%Y%m%d-%H%M%S"))
    shutil.copy2(P, bak)
    P.write_text(s, encoding="utf-8")
    py_compile.compile(str(P), doraise=True)
    t = P.read_text(encoding="utf-8")
    assert t.count(NEW) == 1 and '("run%s_dir.txt" % run[1:], "%s_dir.txt" % run)' in t
    print("已打补丁: %s (备份 %s)" % (P, bak.name))


if __name__ == "__main__":
    main()
