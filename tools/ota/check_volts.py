#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""只读查询鸭子 15 个舵机当前电压与平均/最低值。"""
import json
import subprocess

SSH = ["ssh", "-i", r"C:\Users\c1349\.ssh\id_ed25519_duck",
       "-o", "ConnectTimeout=15", "-o", "StrictHostKeyChecking=no", "root@192.168.31.96"]

cmd = (
    "python3 -c \"import socket,json;"
    "s=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM);s.settimeout(6);"
    "s.connect('/run/robotd.sock');"
    "s.sendall((json.dumps({'jsonrpc':'2.0','id':1,'method':'robot.busStatus'})+'\\n').encode());"
    "d=json.loads(s.makefile().readline())['result'];"
    "js=(d.get('native') or {}).get('joints') or [];"
    "print(json.dumps([{'id':j.get('id'),'v':j.get('volts'),'t':j.get('temp_c'),'p':d.get('policy_enabled')} for j in js]))\""
)
r = subprocess.run(SSH + [cmd], capture_output=True, text=True, timeout=20)
assert r.returncode == 0, r.stderr
rows = json.loads(r.stdout.strip().splitlines()[-1])
vs = [x["v"] for x in rows if x["v"] is not None]
print("avg=%.2fV min=%.2fV max=%.2fV" % (sum(vs) / len(vs), min(vs), max(vs)))
for x in sorted(rows, key=lambda r: (r["v"] or 99, r["id"])):
    print("  id=%2d  %.2fV  %sC" % (x["id"], x["v"] or 0, x["t"]))
