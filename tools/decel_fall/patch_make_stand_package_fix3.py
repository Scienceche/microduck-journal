#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""make_stand_package.py 第三处小修 (2026-12-15 01:20): 回读自检与脚本自己的输出互相矛盾。

脚本把模板包的哈希写进 manifest.json 的 model_origin.template_package (出处, 应该留), 回读时却断言 manifest.json 里不能出现模板哈希
→ 每次都 AssertionError "manifest.json 里还留着模板的哈希" (01:18 实跑)。这个脚本 12-14 写成后没有一次跑通过。
改法: manifest.json 只要求模板哈希恰好出现在 template_package 这一处; 其余两个文件照旧不许出现。
哈希链的断言 (manifest.onnx_sha256 == runtime.model_sha256 == info.onnx_sha256 == 文件实际哈希 == 目录名) 不动。可重复执行。"""
import py_compile
import shutil
import sys
from datetime import datetime
from pathlib import Path

P = Path(r"E:\duck_work\decel_fall\make_stand_package.py")
OLD = '''    for f in ("manifest.json", "deployment-runtime.json", "model-info.json"):
        assert old not in (dst / f).read_text(encoding="utf-8"), "%s 里还留着模板的哈希" % f
'''
NEW = '''    for f in ("deployment-runtime.json", "model-info.json"):
        assert old not in (dst / f).read_text(encoding="utf-8"), "%s 里还留着模板的哈希" % f
    mt = (dst / "manifest.json").read_text(encoding="utf-8")
    # manifest.json 里模板哈希只应出现在 model_origin.template_package (出处) 这一处
    assert mt.count(old) == 1 and ('"template_package": "%s"' % old) in mt, "manifest.json 里模板哈希应只在 template_package 一处, 实际 %d 处" % mt.count(old)
'''


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    s = P.read_text(encoding="utf-8")
    if "model_origin.template_package (出处)" in s:
        print("已打过, 不重复")
        return
    assert s.count(OLD) == 1, "锚点应恰好 1 次, 实际 %d 次 —— 未做任何修改" % s.count(OLD)
    bak = P.with_name(P.name + ".bak-fix3-" + datetime.now().strftime("%Y%m%d-%H%M%S"))
    shutil.copy2(P, bak)
    P.write_text(s.replace(OLD, NEW), encoding="utf-8")
    py_compile.compile(str(P), doraise=True)
    t = P.read_text(encoding="utf-8")
    assert t.count(NEW) == 1
    print("已打补丁: %s (备份 %s)" % (P.name, bak.name))


if __name__ == "__main__":
    main()
