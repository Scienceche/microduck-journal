#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""固件 v4 补丁 b (2026-12-14 09:45): 修 v4 自己带进来的一个测试编译错 —— 端到端测试里的闭包要改 sensors, 得声明成 mut
(E0596, 测试机第一次跑测试链时暴露: decel_fall/fw_v4_vm.log)。可重复执行。同时把 patch_fw_v4.py 的文本改对 (从头打补丁不再遇到)。
"""
import shutil
import sys
from datetime import datetime
from pathlib import Path

P = Path(r"E:\duck_work\kissqy-firmware\robotd\src\control.rs")
G = Path(r"E:\duck_work\decel_fall\patch_fw_v4.py")
OLD = "        let verdict = |controller: &mut Controller, gravity: [f64; 3]| -> String {\n"
NEW = "        let mut verdict = |controller: &mut Controller, gravity: [f64; 3]| -> String {\n"


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    s = P.read_text(encoding="utf-8")
    if NEW in s:
        print("control.rs: 已打过, 不重复")
    else:
        assert s.count(OLD) == 1, s.count(OLD)
        shutil.copy2(P, P.with_name(P.name + ".bak-v4b-" + datetime.now().strftime("%Y%m%d-%H%M%S")))
        P.write_text(s.replace(OLD, NEW), encoding="utf-8")
        print("已打补丁: control.rs")
    g = G.read_text(encoding="utf-8")
    if OLD in g:
        G.write_text(g.replace(OLD, NEW), encoding="utf-8")
        print("已同步: patch_fw_v4.py")
    t = P.read_text(encoding="utf-8")
    assert t.count(NEW) == 1 and OLD not in t
    print("复核通过")


if __name__ == "__main__":
    main()
