#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""stand_slot_verdict.py 小补丁 (2026-12-14 17:36): 探针进程 rc!=0 时, 把这一次的日志另存一份, 不让重试的日志盖掉它。可重复执行。

为什么: 12:44 起几乎每个存点的第一次环路探针都 rc=1 (已有 9/13 变体), 等 90s 重试就过。
  日志文件每次都是 "w" 方式重开, 第一次失败的报错原文一直没留住 —— 到现在不知道是哪一句报的错。
改法: cmd_probe 里 rc!=0 时复制成 probe_<名>.fail-<时分秒>.log, 并把日志最后 25 行打到自己的 stdout
  (队列 4 会把它收进 q4_<存点>.log)。只加分支, 不改已有行为。
守则 §1: 落盘执行; 锚点 assert; 备份; py_compile; 回读 grep。队列每一步都是重新起这个脚本的子进程, 下一次调用就生效。
"""
import py_compile
import shutil
import sys
from datetime import datetime
from pathlib import Path

P = Path(r"E:\duck_work\decel_fall\stand_slot_verdict.py")
OLD = ('    rc = run([PY, str(DF / "loop_probe.py")] + arg, log, cwd=str(DF), env=BASEENV)\n'
       '    print("probe rc=%d 日志 %s" % (rc, log))\n'
       '    return rc\n')
NEW = OLD[:-len('    return rc\n')] + (
    '    if rc != 0:\n'
    '        # 2026-12-14 17:36: 失败的这一次另存 —— 重试会以 "w" 重开同一个日志, 报错原文一直被盖掉 (12:44 起几乎每个存点第一次都 rc=1)\n'
    '        keep = log.with_name("%s.fail-%s.log" % (log.stem, time.strftime("%H%M%S")))\n'
    '        shutil.copy2(log, keep)\n'
    '        print("probe 失败日志另存 %s" % keep)\n'
    '        try:\n'
    '            tail = log.read_text(encoding="utf-8", errors="replace").splitlines()[-25:]\n'
    '        except OSError as e:\n'
    '            tail = ["(读失败日志出错: %r)" % e]\n'
    '        for ln in tail:\n'
    '            print("  | " + ln[:300])\n'
    '    return rc\n')


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    s = P.read_text(encoding="utf-8")
    if OLD not in s:
        assert NEW in s and "fail-%s.log" in s, "锚点找不到"
        print("已打过, 不重复")
        return
    assert s.count(OLD) == 1, s.count(OLD)
    assert s.count("def cmd_probe(") == 1
    assert "import shutil\n" in s and "import time\n" in s          # 新分支用到, 文件头本来就有
    bak = P.with_name(P.name + ".bak-keepfail-" + datetime.now().strftime("%Y%m%d-%H%M%S"))
    shutil.copy2(P, bak)
    P.write_text(s.replace(OLD, NEW), encoding="utf-8")
    py_compile.compile(str(P), doraise=True)
    t = P.read_text(encoding="utf-8")
    assert t.count("if rc != 0:") == 1 and t.count(".fail-%s.log") == 1 and t.count("return rc") >= 1
    i = t.index("def cmd_probe(")
    assert t.index("if rc != 0:", i) < t.index("def cmd_replay(")   # 分支落在 cmd_probe 里面
    print("已打补丁: %s (备份 %s)" % (P, bak.name))


if __name__ == "__main__":
    main()
