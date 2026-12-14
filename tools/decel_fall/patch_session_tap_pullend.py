#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""session_tap.py 小修 (2026-12-15 01:35): pull 选黑匣子事件时只设了起点、没设终点。

已发生: 12-15 01:29 拉 s2 (抽头 23:27:50–23:31:41) 时, 鸭子今天 00:57 重新上电后产生的 34 个事件 (00:58–01:23)
也被拷进了 sessions\s2_baseline_oldrule\blackbox —— 工具打印"黑匣子事件 37 个", 我据此向用户报了"同窗口 37 个 (摔 18 / 欠压 8)",
实际 s2 窗口内只有 3 个 (摔 2 / 欠压 1), 其余 34 个是今天凌晨另一段的。handover_real 把两段混着数 (s2: 28 次交接)。
改法: 终点 = 最后一个抽头分片的起始时刻 + 分片时长 (30 s) + 5 s 余量。已混进去的文件本脚本不动 (另行清理)。可重复执行。"""
import py_compile
import shutil
import sys
from datetime import datetime, timedelta
from pathlib import Path

P = Path(r"E:\duck_work\decel_fall\session_tap.py")
OLD_0 = "import subprocess\nimport sys\nimport time\n"
NEW_0 = "import subprocess\nimport sys\nimport time\nfrom datetime import datetime, timedelta\n"
OLD_1 = '''    names = [p.name for p in taps]
    t_first, t_last = names[0][3:18], names[-1][3:18]        # YYYYMMDD-HHMMSS
    rc, out, _ = duck("cd /root/blackbox && ls ev_*.json.gz 2>/dev/null | grep -v '_tap-' || true")
    want = []
    for nm in out.split():
        ts = nm[3:18]
        if t_first <= ts <= time.strftime("%Y%m%d-%H%M%S", time.localtime(time.time() + 120)):
'''
NEW_1 = '''    names = [p.name for p in taps]
    t_first, t_last = names[0][3:18], names[-1][3:18]        # YYYYMMDD-HHMMSS
    # 2026-12-15 01:35: 终点 = 最后一个分片的起始时刻 + 分片时长 30 s (release_tap.py 的 CHUNK_S) + 5 s 余量。
    # 原来的上界是"现在 + 120 s" —— 鸭子后来重新上电再跑出来的事件也会被拷进旧会话 (已发生: s2 混进了次日的 34 个事件)。
    t_end = (datetime.strptime(t_last, "%Y%m%d-%H%M%S") + timedelta(seconds=35)).strftime("%Y%m%d-%H%M%S")
    rc, out, _ = duck("cd /root/blackbox && ls ev_*.json.gz 2>/dev/null | grep -v '_tap-' || true")
    want = []
    for nm in out.split():
        ts = nm[3:18]
        if t_first <= ts <= t_end:
'''
OLD_2 = '''    print("会话 %s  窗口 %s → %s" % (tag, t_first, t_last))
'''
NEW_2 = '''    print("会话 %s  窗口 %s → %s (黑匣子事件收到 %s 为止)" % (tag, t_first, t_last, t_end[9:]))
'''


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    s = P.read_text(encoding="utf-8")
    if "t_end = (datetime.strptime(t_last" in s:
        print("已打过, 不重复")
        return
    for old in (OLD_0, OLD_1, OLD_2):
        assert s.count(old) == 1, "锚点应恰好 1 次 (%.50r), 实际 %d 次 —— 未做任何修改" % (old, s.count(old))
    bak = P.with_name(P.name + ".bak-pullend-" + datetime.now().strftime("%Y%m%d-%H%M%S"))
    shutil.copy2(P, bak)
    s = s.replace(OLD_0, NEW_0).replace(OLD_1, NEW_1).replace(OLD_2, NEW_2)
    P.write_text(s, encoding="utf-8")
    py_compile.compile(str(P), doraise=True)
    t = P.read_text(encoding="utf-8")
    assert t.count("t_end = (datetime.strptime(t_last") == 1 and "time.time() + 120" not in t and "from datetime import datetime, timedelta" in t
    print("已打补丁: %s (备份 %s)" % (P.name, bak.name))


if __name__ == "__main__":
    main()
