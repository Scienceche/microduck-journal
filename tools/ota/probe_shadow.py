#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""只读探针: 连续两次读取鸭子 robot.shadowReport(间隔2s) 与 robot.health。"""
import json
import subprocess
import time

SSH = ["ssh", "-i", r"C:\Users\c1349\.ssh\id_ed25519_duck",
       "-o", "ConnectTimeout=15", "-o", "StrictHostKeyChecking=no", "root@192.168.31.96"]


def call_ipc(method):
    cmd = (
        "python3 -c \"import socket,json;"
        "s=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM);s.settimeout(6);"
        "s.connect('/run/robotd.sock');"
        "s.sendall((json.dumps({'jsonrpc':'2.0','id':1,'method':'%s'})+'\\n').encode());"
        "print(json.dumps(json.loads(s.makefile().readline())['result']))\"" % method
    )
    r = subprocess.run(SSH + [cmd], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout.strip().splitlines()[-1])


r1 = call_ipc("robot.shadowReport")
time.sleep(2)
r2 = call_ipc("robot.shadowReport")
h = call_ipc("robot.health")
print("shadowReport #1:", json.dumps(r1, ensure_ascii=False))
print("shadowReport #2:", json.dumps(r2, ensure_ascii=False))
print("health.control_loop:", json.dumps((h or {}).get("control_loop"), ensure_ascii=False))
assert r1.get("active") is True and r2.get("active") is True
assert r2.get("running_secs", 0) > r1.get("running_secs", 0)
print("OK shadow active=true, running_secs %.2f -> %.2f" % (r1["running_secs"], r2["running_secs"]))
