#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""make_stand_package.py 第二处小修 (2026-12-15 01:19): fix1 只改了路径变量名, 漏了真正出事的那一行 ——
`onnx.load(str(onnx), ...)` 的实参还是 str(onnx) (此时 onnx 已是模块), 01:18 实跑仍然同一个 OSError。
改成 str(onnx_path)。守则 §1: 补丁后要实跑验证, 不能只看 grep。可重复执行。"""
import py_compile
import shutil
import sys
from datetime import datetime
from pathlib import Path

P = Path(r"E:\duck_work\decel_fall\make_stand_package.py")
OLD = "        g = onnx.load(str(onnx), load_external_data=False).graph\n"
NEW = "        g = onnx.load(str(onnx_path), load_external_data=False).graph\n"


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    s = P.read_text(encoding="utf-8")
    if NEW in s:
        print("已打过, 不重复")
        return
    assert s.count(OLD) == 1, "锚点应恰好 1 次, 实际 %d 次 —— 未做任何修改" % s.count(OLD)
    bak = P.with_name(P.name + ".bak-fix2-" + datetime.now().strftime("%Y%m%d-%H%M%S"))
    shutil.copy2(P, bak)
    P.write_text(s.replace(OLD, NEW), encoding="utf-8")
    py_compile.compile(str(P), doraise=True)
    t = P.read_text(encoding="utf-8")
    assert t.count(NEW) == 1 and "str(onnx)" not in t
    print("已打补丁: %s (备份 %s)" % (P.name, bak.name))


if __name__ == "__main__":
    main()
