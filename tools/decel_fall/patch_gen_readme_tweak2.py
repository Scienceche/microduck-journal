#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""patch_journal_sec8.py 小修 (2026-12-14 12:29): README「🔄 在训」行的 run17s 部分——训练跑完 (model_1499.pt 落盘) 后自动带上"已跑完"。可重复执行。
做法: 与 RUN17T_ON 同一套路, 在生成脚本里按文件是否存在切换文字。那一行原本是几段 r"…" 隐式拼接, 中间插不进条件表达式,
  所以把"存点结果…"那一段从隐式拼接改成显式 + 拼接 (文字不变)。
锚点: "…§8.15）。"" + 换行 + 下一行开头 'r"存点结果（§8.16/§8.17）：' —— 这两句连在一起只在 §8.17 那块里出现一次 (§8.15 那块的后一句是"首存点 250")。"""
import py_compile
import shutil
import sys
from datetime import datetime
from pathlib import Path

P = Path(r"E:\duck_work\decel_fall\patch_journal_sec8.py")
TAIL1 = '保持；不加增益 / 延迟随机化（启动证据见 12-14 记录 §8.15）。"\n'
HEAD2 = '    r"存点结果（§8.16/§8.17）：'
OLD = TAIL1 + HEAD2
NEW = (TAIL1[:-1]
       + ' + (r"**12:24 跑完 1500 迭代（EXIT=0），最后存点 `model_1499.pt`（迭代号 0–1499）。**" if RUN17S_DONE else "")\n'
       + '    + r"存点结果（§8.16/§8.17）：')
DEF_OLD = 'RUN17T_ON = Path(r"E:\\duck_work\\train_run17t.log").is_file()\n'
DEF_NEW = DEF_OLD + ('RUN17S_DONE = (Path(r"E:\\duck_work\\microduck_rl\\logs\\rsl_rl\\microduck_stand\\2026-12-14_09-20-28_microduck_stand")'
                     ' / "model_1499.pt").is_file()      # 2026-12-14 12:29: 训练跑满后最后的存点名是 model_1499.pt\n')


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    s = P.read_text(encoding="utf-8")
    if "RUN17S_DONE" in s:
        print("已打过, 不重复")
        return
    assert s.count(OLD) == 1, ("锚点", s.count(OLD))
    assert s.count(DEF_OLD) == 1, ("DEF", s.count(DEF_OLD))
    s = s.replace(OLD, NEW).replace(DEF_OLD, DEF_NEW)
    assert s.index("RUN17S_DONE =") < s.index("if RUN17S_DONE else")      # 先定义后使用
    bak = P.with_name(P.name + ".bak-readmetweak2-" + datetime.now().strftime("%Y%m%d-%H%M%S"))
    shutil.copy2(P, bak)
    P.write_text(s, encoding="utf-8")
    py_compile.compile(str(P), doraise=True)
    t = P.read_text(encoding="utf-8")
    assert t.count("RUN17S_DONE") == 2
    print("已打补丁: %s (备份 %s)" % (P, bak.name))


if __name__ == "__main__":
    main()
