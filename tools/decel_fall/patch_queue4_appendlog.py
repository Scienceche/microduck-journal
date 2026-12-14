#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""队列4 补丁 (2026-12-14 09:33): q4.log 改成追加, 不再每次启动清空。可重复执行。
为什么: queue4_eval.py 启动时 write_text 覆盖 q4.log —— 09:01 的 r17r_250 结果、09:21 的 r17q_750 开环结果都被后一次重启抹掉了
  (明细还在 q4_<存点>.log 和 verdicts/*.json 里, 但总览日志断了)。重启是常态 (改脚本 / OOM 后), 总览日志应该连续。
"""
import py_compile
import shutil
import sys
from datetime import datetime
from pathlib import Path

P = Path(r"E:\duck_work\decel_fall\queue4_eval.py")
OLD = '''    MASTER.write_text("=== 队列4 启动 %s ===\\n" % time.strftime("%Y-%m-%d %H:%M:%S"), encoding="utf-8")
'''
NEW = '''    log("=== 队列4 (重)启动 %s ===" % time.strftime("%Y-%m-%d %H:%M:%S"))   # 2026-12-14 09:33: 改成追加 (原来是 write_text 清空, 重启会抹掉历史)
'''


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    s = P.read_text(encoding="utf-8")
    if "(重)启动" in s:
        print("已打过, 不重复")
        return
    assert s.count(OLD) == 1, s.count(OLD)
    bak = P.with_name(P.name + ".bak-appendlog-" + datetime.now().strftime("%Y%m%d-%H%M%S"))
    shutil.copy2(P, bak)
    P.write_text(s.replace(OLD, NEW), encoding="utf-8")
    py_compile.compile(str(P), doraise=True)
    t = P.read_text(encoding="utf-8")
    assert NEW in t and "MASTER.write_text" not in t
    print("已打补丁: %s (备份 %s)" % (P, bak.name))


if __name__ == "__main__":
    main()
