#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""补丁 (2026-12-14 08:52): 修 patch_journal_sec8.py 自己的不可重复执行问题 (§8.13 补丁引入的)。

现象: 第二次运行时在 README 段断言失败 —— "README 子串找不到(且未替换过): 候选 run17k/run17m 训练中，验收"。
原因: §8.13 补丁在脚本末尾用 replace_line 把 "步态/站立" 整行重写了, 而脚本前面对同一行还有两条不带 optional 的 replace_sub
  (它们要么找到旧子串、要么要求新子串在行里; 整行被重写后两者都不在 → 断言失败)。队列每个存点评完都会跑这个脚本刷新表格,
  不修的话 README 以后不会再更新。
改法: 这两条 replace_sub 加 optional=True (找不到旧子串就跳过) —— 该行本来就由末尾的 replace_line 整行生成, 它们只是历史步骤。
可重复执行。守则 §1。
"""
import py_compile
import shutil
import sys
from datetime import datetime
from pathlib import Path

P = Path(r"E:\duck_work\decel_fall\patch_journal_sec8.py")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    s = P.read_text(encoding="utf-8")
    if "候选 run17m/run17q 训练中（run17k 已停），验收\",\n    optional=True)" in s:
        print("已打过, 不重复")
        return
    bak = P.with_name(P.name + ".bak-idem2-" + datetime.now().strftime("%Y%m%d-%H%M%S"))
    shutil.copy2(P, bak)

    def rep(old, new):
        nonlocal s
        assert s.count(old) == 1, "锚点应恰好 1 次: %r (%d)" % (old[:50], s.count(old))
        s = s.replace(old, new)

    rep('    "候选 run17m/run17q 训练中（run17k 已停），验收")\n',
        '    "候选 run17m/run17q 训练中（run17k 已停），验收",\n    optional=True)      # 2026-12-14 08:52: 该行已由末尾的 replace_line 整行重写, 这里只是历史步骤\n')
    rep('    "（在役件 0%）；只做噪声随机化的 r17n_500 不怕噪声但增益 ×2 下 21–23% → 三维必须一起做。走线在真机上是稳的")\n',
        '    "（在役件 0%）；只做噪声随机化的 r17n_500 不怕噪声但增益 ×2 下 21–23% → 三维必须一起做。走线在真机上是稳的",\n    optional=True)\n')
    P.write_text(s, encoding="utf-8")
    py_compile.compile(str(P), doraise=True)
    print("已打补丁: %s (备份 %s)" % (P, bak.name))


if __name__ == "__main__":
    main()
