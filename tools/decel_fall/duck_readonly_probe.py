#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""只读探针 (2026-12-14 22:58; 在鸭子上跑, 不发任何控制指令, 不写鸭子上的任何文件):
  1. 黑匣子脚本各文件的 md5 / 大小;  黑匣子数据目录里的事件数、占用、最新文件、心跳末尾
  2. robotd.toml 里与行走 / 站立 / 摇杆有关的键 (含 token / key / pin / secret / password 字样的行一律不打印)
  3. robot.busStatus (诊断口) 的非关节目
  4. robot.state 流按 hz=0 订阅 2 s: 帧率、顶层键、v4 / v5 黑匣子要用到的字段在不在
     (velocities / currents_ma / loop.ticks / move.requested / imu.gyro)
  5. 开机以来 robotd / duck-blackbox / padd 日志的关键行
用法 (PC 上): scp 到鸭子 /tmp, 再 ssh python3 /tmp/duck_readonly_probe.py
"""
import hashlib
import json
import socket
import subprocess
import sys
import time
from pathlib import Path

SECRET = ("token", "key", "pin", "secret", "password", "passwd")


def sh(cmd, timeout=25):
    r = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=timeout)
    return (r.stdout + r.stderr).strip()


def section(title):
    print("\n== %s ==" % title)


section("0. 时间 / 运行时长")
print(sh("date '+%Y-%m-%d %H:%M:%S'; uptime"))

section("1. 黑匣子脚本")
for p in sorted(Path("/opt/duck/blackbox").glob("*")):
    if p.is_file():
        print("  %-24s %7d B  md5 %s" % (p.name, p.stat().st_size, hashlib.md5(p.read_bytes()).hexdigest()))
bb = Path("/root/blackbox")
evs = sorted(bb.glob("ev_*.json.gz")) if bb.is_dir() else []
tot = sum(p.stat().st_size for p in evs)
print("  数据目录 %s: 事件文件 %d 个, 共 %.1f MB, 最新 %s" % (
    bb, len(evs), tot / 1e6, evs[-1].name if evs else "-"))
print("  runtime_cfg.json 存在:", (bb / "runtime_cfg.json").is_file())
hb = bb / "heartbeat.log"
if hb.is_file():
    lines = hb.read_text(encoding="utf-8", errors="replace").splitlines()
    print("  heartbeat.log 共 %d 行, 末尾 4 行:" % len(lines))
    for ln in lines[-4:]:
        print("    " + ln[:260])

section("2. robotd.toml 相关键")
toml = Path("/etc/robot/feetech-ft5/robotd.toml")
if toml.is_file():
    sec = ""
    want = ("policy", "control", "safety", "gamepad", "pad", "walk", "stand")
    shown = 0
    for ln in toml.read_text(encoding="utf-8", errors="replace").splitlines():
        s = ln.strip()
        if s.startswith("["):
            sec = s
            continue
        if not s or s.startswith("#"):
            continue
        head = sec.strip("[]").split(".")[0].strip('"')
        if head in want and "=" in s:
            low = s.lower()
            if any(k in low for k in SECRET):
                print("  %s  <含敏感字样, 不打印>" % sec)
                continue
            if len(s) > 170:
                s = s[:170] + " …"
            print("  %-18s %s" % (sec, s))
            shown += 1
    print("  (共显示 %d 行)" % shown)

section("3. robot.busStatus")


def rpc(method, timeout=4.0):
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.settimeout(timeout)
    s.connect("/run/robotd.sock")
    s.sendall((json.dumps({"jsonrpc": "2.0", "id": 1, "method": method}) + "\n").encode())
    line = s.makefile().readline()
    s.close()
    return json.loads(line)


try:
    d = rpc("robot.busStatus").get("result") or {}
    print("  顶层键:", sorted(d.keys()))
    nat = d.get("native") or {}
    js = nat.get("joints") or []
    slim = dict(d)
    slim["native"] = {k: v for k, v in nat.items() if k != "joints"}
    slim["native"]["joints[0]"] = js[0] if js else None
    print("  " + json.dumps(slim, ensure_ascii=False)[:2600])
except Exception as e:
    print("  busStatus 失败:", repr(e)[:200])

section("4. robot.state 流 (hz=0, 2 s)")
try:
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.settimeout(3.0)
    s.connect("/run/robotd.sock")
    s.sendall((json.dumps({"jsonrpc": "2.0", "id": 1, "method": "robot.subscribe",
                           "params": {"hz": 0}}) + "\n").encode())
    reader = s.makefile("rb")
    t_end = time.monotonic() + 2.0
    n, first, ticks, others = 0, None, [], 0
    s.settimeout(1.0)
    while time.monotonic() < t_end:
        try:
            line = reader.readline()
        except Exception:
            break
        if not line:
            break
        try:
            m = json.loads(line)
        except ValueError:
            continue
        if m.get("id") == 1:
            print("  订阅应答:", json.dumps(m, ensure_ascii=False)[:200])
            continue
        if m.get("method") != "robot.state":
            others += 1
            continue
        f = m.get("params") or {}
        n += 1
        if first is None:
            first = f
        t = (f.get("loop") or {}).get("ticks")
        if t is not None:
            ticks.append(t)
    s.close()
    dt = 2.0
    print("  2 s 内 robot.state 帧: %d  → %.1f Hz; 其它消息 %d" % (n, n / dt, others))
    if first is not None:
        print("  顶层键:", sorted(first.keys()))
        lp = first.get("loop") or {}
        print("  loop:", json.dumps(lp, ensure_ascii=False)[:300])
        for k in ("velocities", "currents_ma", "joints", "targets"):
            v = first.get(k)
            print("  %-12s %s" % (k, ("list len %d" % len(v)) if isinstance(v, list) else repr(v)))
        for k in ("imu", "move", "policy", "safety"):
            v = first.get(k)
            if isinstance(v, dict):
                slim = {kk: (vv if not isinstance(vv, (list, dict)) else "<%s len %d>" % (type(vv).__name__, len(vv)))
                        for kk, vv in v.items()}
                print("  %-8s %s" % (k, json.dumps(slim, ensure_ascii=False)[:420]))
            else:
                print("  %-8s %r" % (k, v))
        if len(ticks) >= 2:
            dif = [b - a for a, b in zip(ticks, ticks[1:])]
            print("  loop.ticks: 首 %s 末 %s; 相邻差分布 %s" % (
                ticks[0], ticks[-1], {x: dif.count(x) for x in sorted(set(dif))}))
        else:
            print("  loop.ticks: 帧里没有这个字段 (v5 的同一拍去重不会生效)")
except Exception as e:
    print("  订阅探针失败:", repr(e)[:200])

section("5. 日志关键行 (本次开机)")
print("-- robotd --")
print(sh("journalctl -u robotd -b --no-pager -o short-iso 2>/dev/null | grep -a -i 'policy\\|standing\\|serving\\|homing\\|home\\|panic\\|error\\|warn\\|slot\\|model' | tail -n 18 | cut -c1-230", 40))
print("-- duck-blackbox --")
print(sh("journalctl -u duck-blackbox -b --no-pager -o short-iso 2>/dev/null | tail -n 6 | cut -c1-230", 40))
print("-- padd (手柄) --")
print(sh("journalctl -u padd -b --no-pager -o short-iso 2>/dev/null | tail -n 6 | cut -c1-230", 40))
print("\n探针结束")
sys.exit(0)
