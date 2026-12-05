#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""volt_watch: 2Hz 记录 (墙钟, /proc/uptime, robotd PID, 总线 V_min/V_avg) 到 SD。
目的: 下次死机时判定 —— 电压塌了没 / robotd 重启了没 / 整机重启了没。
写法: 每行立即 flush+fsync, 死机瞬间前的最后几行尽量落盘。
"""
import json
import os
import socket
import time

LOG = "/root/blackbox/volt_watch.log"


def bus_v():
    try:
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.settimeout(0.8)
        s.connect("/run/robotd.sock")
        s.sendall((json.dumps({"jsonrpc": "2.0", "id": 1, "method": "robot.busStatus"}) + "\n").encode())
        d = json.loads(s.makefile().readline())["result"]
        s.close()
        js = (d.get("native") or {}).get("joints") or []
        vs = [j.get("volts") for j in js if j.get("volts")]
        if not vs:
            return None, None
        return round(min(vs), 2), round(sum(vs) / len(vs), 2)
    except Exception:
        return None, None


def robotd_pid():
    try:
        with open("/run/robotd.pid") as f:
            return f.read().strip()
    except Exception:
        try:
            out = os.popen("pgrep -x robotd | head -n 1").read().strip()
            return out or "?"
        except Exception:
            return "?"


f = open(LOG, "a", buffering=1)
f.write("# volt_watch start wall=%s\n" % time.strftime("%F %T"))
while True:
    up = open("/proc/uptime").read().split()[0]
    vmin, vavg = bus_v()
    f.write("%s up=%s pid=%s vmin=%s vavg=%s\n" % (
        time.strftime("%F %T"), up, robotd_pid(), vmin, vavg))
    os.fsync(f.fileno())
    time.sleep(0.5)
