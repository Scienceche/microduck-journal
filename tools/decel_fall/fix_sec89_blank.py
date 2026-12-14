#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""§8.9 标题前补一个空行 (2026-12-14, 纯排版; 可重复执行)。
教训: 这个补丁的第一版用 shell heredoc 写, 源码里的 "\\\\n" 落盘成了 "\\n" (换行转义) 导致锚点找不到 ——
守则 §1 说得对, 补丁脚本一律用写文件工具落盘。这里用 chr(92) 拼反斜杠, 不依赖任何转义。"""
import py_compile
from pathlib import Path

P = Path(r"E:\duck_work\decel_fall\patch_journal_sec8.py")
ESC_N = chr(92) + "n"                                # 目标源码里的两个字符: 反斜杠 + n
s = P.read_text(encoding="utf-8")
old = 'SEC8 = SEC8.replace("<!-- SEC8-END -->", SEC89.rstrip("' + ESC_N + '") + "' + ESC_N + '<!-- SEC8-END -->")'
new = 'SEC8 = SEC8.replace("<!-- SEC8-END -->", "' + ESC_N + '" + SEC89.rstrip("' + ESC_N + '") + "' + ESC_N + '<!-- SEC8-END -->")'
if old in s:
    assert s.count(old) == 1
    s = s.replace(old, new)
    P.write_text(s, encoding="utf-8")
    print("已补空行")
else:
    assert new in s, "锚点找不到"
    print("已补过")
py_compile.compile(str(P), doraise=True)
