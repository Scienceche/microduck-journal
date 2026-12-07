#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 zzzzz-padd-socket-group.conf 的 sed ExecStartPre 改成条件式:
文件里没有 aic3104 时零写入(常态), 有才修(保留其守卫职责)。
备份 -> 断言替换发生 -> 读回复核 -> daemon-reload。
"""
import shutil
import subprocess
import time

CONF = "/etc/systemd/system/robotd.service.d/zzzzz-padd-socket-group.conf"

OLD = "ExecStartPre=/bin/sh -c 'sed -i \"s/plughw:aic3104/plughw:HATTLV320/\" /etc/robot/feetech-ft5/robotd.toml'"
NEW = "ExecStartPre=/bin/sh -c 'grep -q aic3104 /etc/robot/feetech-ft5/robotd.toml && sed -i \"s/plughw:aic3104/plughw:HATTLV320/\" /etc/robot/feetech-ft5/robotd.toml || true'"

OLD_CMT = "# robotd.toml 刷回 aic3104。此 ExecStartPre 在 robotd 读配置【之前】纠正，\n# 任何外部写手都会在下一次启动被无声修复。若将来换声卡，删除本行即可。"
NEW_CMT = ("# robotd.toml 刷回 aic3104。此 ExecStartPre 在 robotd 读配置【之前】纠正，\n"
           "# 任何外部写手都会在下一次启动被无声修复。若将来换声卡，删除本行即可。\n"
           "# 2026-12-07 改条件式: 无 aic3104 时 grep 短路 => 零文件写入。原因: 无条件\n"
           "# sed -i 每次启动全文件重写, 是掉电擦白(0xFF)事故的放大器(11-20/24/12-07 三次)。")

orig = open(CONF, "rb").read()
assert b"\xff" not in orig
text = orig.decode("utf-8")
assert text.count(OLD) == 1, "sed 行不唯一或不存在: %d" % text.count(OLD)
assert text.count(OLD_CMT) == 1, "注释段不唯一"

text = text.replace(OLD, NEW).replace(OLD_CMT, NEW_CMT)
new = text.encode("utf-8")
assert new.count(b"grep -q aic3104") == 1 and b"\xff" not in new

ts = time.strftime("%Y%m%d-%H%M%S")
bak = CONF + ".bak-cond-%s" % ts
shutil.copy2(CONF, bak)
assert open(bak, "rb").read() == orig, "备份不一致"

tmp = CONF + ".new"
with open(tmp, "wb") as f:
    f.write(new)
    f.flush()
    import os as _os
    _os.fsync(f.fileno())
import os
os.replace(tmp, CONF)
dfd = os.open(os.path.dirname(CONF), os.O_RDONLY | os.O_DIRECTORY)
os.fsync(dfd)
os.close(dfd)

back = open(CONF, "rb").read()
assert back == new and back != orig, "落盘不符"
print("OK 条件式 sed 已落盘; 备份:", bak)
subprocess.run(["systemctl", "daemon-reload"], check=True)
out = subprocess.run(["systemctl", "cat", "robotd"], capture_output=True, text=True, check=True).stdout
lines = [l for l in out.splitlines() if "ExecStartPre" in l and "config_guard" not in l]
print("有效 ExecStartPre(非清空行):")
for l in lines:
    print("  ", l)
assert any("grep -q aic3104" in l for l in lines), "条件式未生效"
print("OK")
