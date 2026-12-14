#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""run17s 环境补丁第三版 (2026-12-14 09:27): 修第二版自己带进来的一个错 —— set_handover_state 里 qvel 布局断言用了还没赋值的 ns
(UnboundLocalError, decel_fall/debug_handover_reset.py 第二次运行时暴露)。改成 6 + 关节总数 (意思相同, 不依赖 ns)。可重复执行。
(patch_run17s_env2.py 的文本已同步改过, 从头打补丁不会再遇到; 这个脚本只修已经打过第二版的文件。)
"""
import py_compile
import shutil
import sys
from datetime import datetime
from pathlib import Path

P = Path(r"E:\duck_work\microduck_rl\src\mjlab_microduck\tasks\mdp.py")
OLD = "    assert _nv == _nq - 1 and _nv == 6 + ns + (len(asset.joint_names) - ns), (\n"
NEW = "    assert _nv == _nq - 1 and _nv == 6 + len(asset.joint_names), (\n"


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    s = P.read_text(encoding="utf-8")
    if NEW in s:
        print("已打过, 不重复")
        return
    assert s.count(OLD) == 1, s.count(OLD)
    bak = P.with_name(P.name + ".bak-run17s3-" + datetime.now().strftime("%Y%m%d-%H%M%S"))
    shutil.copy2(P, bak)
    P.write_text(s.replace(OLD, NEW), encoding="utf-8")
    py_compile.compile(str(P), doraise=True)
    t = P.read_text(encoding="utf-8")
    assert t.count(NEW) == 1 and OLD not in t
    print("已打补丁: %s (备份 %s)" % (P, bak.name))


if __name__ == "__main__":
    main()
