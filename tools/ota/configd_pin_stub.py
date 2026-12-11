#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""duck companion stub: 给官方 btd(手机 App 的 BLE 前门)补齐缺失的门面服务(2026-12-11)。

复刻机只有 robotd —— App 的控制类方法(robot.init/enable/do/health...)都路由到 robotd,
天然可用; 但握手与身份三件套归另外两个守护进程, 缺了 App 连主屏都进不去:
  - updaterd: hello  (版本握手, 恢复路径设计)
  - configd:  system.pairingPin (认证 PIN) + system.info (主屏身份信息)
本进程在两个 unix socket 上各答各的, 其余方法如实返回 method-not-found
(btd 对未知上游的处理是上报错误, 不影响 robotd)。

字段依据 duck-ipc-proto: API_VERSION=40; HelloResult{api_version, daemon_version, revision};
SystemInfoResult{name, serial, uptime_seconds, simulated}(全部 serde default, 可最小化)。
安全: PIN 从 /etc/robot/pairing-pin(0600) 读取, 绝不打印/记录。
"""
import json
import os
import socket
import threading

CONFIG_SOCK = "/run/configd.sock"
UPDATE_SOCK = "/run/updaterd.sock"
PIN_FILE = "/etc/robot/pairing-pin"
NAME = "radxa-zero3"          # 与 BLE 广告名一致
DAEMON_VERSION = "0.15.1"     # kissqy 栈版本


def read_pin():
    with open(PIN_FILE) as f:
        pin = f.read().strip()
    assert len(pin) == 6 and pin.isdigit(), "PIN 文件必须是 6 位数字"
    return pin


def up():
    with open("/proc/uptime") as f:
        return int(float(f.read().split()[0]))


def handle_config(method):
    if method == "system.pairingPin":
        return {"pin": read_pin(), "is_default": False}
    if method == "system.info":
        return {"name": NAME, "serial": None, "uptime_seconds": up(), "simulated": False}
    return None


def handle_update(method):
    if method == "hello":
        return {"api_version": 40, "daemon_version": DAEMON_VERSION, "revision": None}
    return None


def serve(path, handler, label):
    if os.path.exists(path):
        os.unlink(path)
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.bind(path)
    # 官方契约: 这些 socket 是 0660 robot 组 —— btd(非特权, SupplementaryGroups=robot)
    # 就靠这个组进来。stub 以 root 跑, 默认 root:root 会把 btd 挡在外面(Permission denied)。
    import grp
    os.chown(path, -1, grp.getgrnam("robot").gr_gid)
    os.chmod(path, 0o660)
    s.listen(8)
    print(label, "listening on", path, flush=True)
    while True:
        conn, _ = s.accept()
        threading.Thread(target=serve_conn, args=(conn, handler), daemon=True).start()


def serve_conn(conn, handler):
    with conn:
        f = conn.makefile("r")
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                req = json.loads(line)
            except Exception:
                conn.sendall((json.dumps({"jsonrpc": "2.0", "id": None,
                                          "error": {"code": -32700, "message": "parse error"}}) + "\n").encode())
                continue
            rid = req.get("id")
            result = handler(req.get("method", ""))
            if result is None:
                resp = {"jsonrpc": "2.0", "id": rid,
                        "error": {"code": -32601,
                                  "message": "duck companion stub: method not served"}}
            else:
                resp = {"jsonrpc": "2.0", "id": rid, "result": result}
            conn.sendall((json.dumps(resp) + "\n").encode())


if __name__ == "__main__":
    threading.Thread(target=serve, args=(CONFIG_SOCK, handle_config, "configd-stub"), daemon=True).start()
    serve(UPDATE_SOCK, handle_update, "updaterd-stub")
