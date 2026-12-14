#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""修复中控台(:8090)「训练台」空白页(2026-12-14)。
根因: 训练场 sim_bridge.py 是电脑侧工具(读 E:\\duck_work 的 checkpoint/训练日志,
内嵌仿真), 监听电脑:8096; 而 iframe 写死了鸭子自己的 IP(192.168.31.96:8096)——
指错了门, 永远空白。
修法: iframe 指向电脑(192.168.31.243:8096), 上方加说明(训练场在电脑上跑,
如何启动)。守则纪律: 备份 → assert 锚点 → 替换 → grep 复核; 幂等。
"""
import shutil
import time
from pathlib import Path

SRC = Path("/opt/duck-calib/duck_console.py")
raw = SRC.read_text(encoding="utf-8")
assert "192.168.31.243:8096" not in raw, "补丁已存在, 拒绝重复打"

BAD = '<iframe src="http://DUCK:8096"></iframe>'
assert raw.count(BAD) == 1, "iframe 锚点不唯一: %d" % raw.count(BAD)
GOOD = ('<div class="dim" style="margin-bottom:8px">训练场运行在<b>电脑</b>上：'
        '电脑执行 <code>python E:/duck_work/sim_bridge.py</code> 后本页可用；'
        '显示最新 checkpoint 的仿真步进与训练曲线（自动跟随最新一次训练日志）。</div>\n'
        '<iframe src="http://192.168.31.243:8096"></iframe>')

out = raw.replace(BAD, GOOD)
ts = time.strftime("%Y%m%d-%H%M%S")
bak = "%s.bak-trainfix-%s" % (SRC, ts)
shutil.copy2(SRC, bak)
tmp = str(SRC) + ".new"
with open(tmp, "w", encoding="utf-8") as f:
    f.write(out)
    f.flush()
    import os as _os
    _os.fsync(f.fileno())
import os as _os
_os.replace(tmp, SRC)

back = SRC.read_text(encoding="utf-8")
assert "192.168.31.243:8096" in back and BAD not in back
print("OK 训练台 iframe 已指向电脑; 备份:", bak)
