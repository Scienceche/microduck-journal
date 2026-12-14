#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""make_stand_package.py 小修 (2026-12-15 01:18): 装了 onnx 包的环境里脚本必崩, 从没打到过头。

现象: OSError: [Errno 22] Invalid argument: "<module 'onnx' from ...>"。
原因: main() 开头把候选文件路径存在局部变量 onnx 里 (onnx, ckpt = Path(...), ...); try 块里 `import onnx` 又把同名局部变量
绑成了模块 → str(onnx) 成了模块的 repr。脚本 12-14 17:50 写成后在有 onnx 包的环境里一次都没跑通过 (pkg_build/models 下没有任何候选包)。
改法: 路径变量改名 onnx_path (4 处)。维度检查这段逻辑不动。可重复执行。"""
import py_compile
import shutil
import sys
from datetime import datetime
from pathlib import Path

P = Path(r"E:\duck_work\decel_fall\make_stand_package.py")
PAIRS = [
    ("    onnx, ckpt = Path(args.onnx).resolve(), Path(args.ckpt).resolve()\n    assert onnx.is_file() and ckpt.is_file(), (onnx, ckpt)\n",
     "    onnx_path, ckpt = Path(args.onnx).resolve(), Path(args.ckpt).resolve()      # 不叫 onnx: 下面 try 里 `import onnx` 会把同名局部变量绑成模块\n    assert onnx_path.is_file() and ckpt.is_file(), (onnx_path, ckpt)\n"),
    ("    new = sha256(onnx)\n", "    new = sha256(onnx_path)\n"),
    ("    shutil.copy2(onnx, dst / \"policy.onnx\")\n", "    shutil.copy2(onnx_path, dst / \"policy.onnx\")\n"),
]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    s = P.read_text(encoding="utf-8")
    if "onnx_path, ckpt = " in s:
        print("已打过, 不重复")
        return
    for old, _ in PAIRS:
        assert s.count(old) == 1, "锚点应恰好 1 次 (%.50r), 实际 %d 次 —— 未做任何修改" % (old, s.count(old))
    bak = P.with_name(P.name + ".bak-fix1-" + datetime.now().strftime("%Y%m%d-%H%M%S"))
    shutil.copy2(P, bak)
    for old, new in PAIRS:
        s = s.replace(old, new)
    P.write_text(s, encoding="utf-8")
    py_compile.compile(str(P), doraise=True)
    t = P.read_text(encoding="utf-8")
    for old, new in PAIRS:
        assert t.count(new) == 1, "替换后核对失败: %.50r" % new
    assert "sha256(onnx)" not in t and "copy2(onnx," not in t and "(onnx, ckpt)" not in t
    print("已打补丁: %s (备份 %s)" % (P.name, bak.name))


if __name__ == "__main__":
    main()
