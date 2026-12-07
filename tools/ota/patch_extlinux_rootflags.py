#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""给 /boot/extlinux/extlinux.conf 的 append 行加 rootflags=data=journal,commit=5。
断言唯一命中; 备份; 原子落盘(tmp+fsync+replace+目录fsync); 读回复核。"""
import os
import shutil
import time

CONF = "/boot/extlinux/extlinux.conf"
ADD = " rootflags=data=journal,commit=5"

orig = open(CONF, "rb").read()
assert b"\xff" not in orig, "extlinux.conf 自身已损坏, 中止"
text = orig.decode("utf-8")
APPEND = "  append root=UUID=34d3c17e-5271-473f-acb6-7f5d55b3bb28 rootwait rw console=tty1 consoleblank=0 cma=256M"
assert text.count(APPEND) == 1, "append 行不唯一: %d" % text.count(APPEND)
assert "rootflags" not in text, "已有 rootflags, 不重复加"
new_text = text.replace(APPEND, APPEND + ADD)
new = new_text.encode("utf-8")
assert new.count(b"rootflags=data=journal,commit=5") == 1

ts = time.strftime("%Y%m%d-%H%M%S")
bak = CONF + ".bak-journal-%s" % ts
shutil.copy2(CONF, bak)
assert open(bak, "rb").read() == orig

tmp = CONF + ".new"
with open(tmp, "wb") as f:
    f.write(new)
    f.flush()
    os.fsync(f.fileno())
os.replace(tmp, CONF)
dfd = os.open(os.path.dirname(CONF), os.O_RDONLY | os.O_DIRECTORY)
try:
    os.fsync(dfd)
finally:
    os.close(dfd)

back = open(CONF, "rb").read()
assert back == new and b"\xff" not in back
print("OK append 行已加 rootflags=data=journal,commit=5; 备份:", bak)
