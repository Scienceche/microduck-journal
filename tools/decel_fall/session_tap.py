#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""会话抽头的 PC 端开关 + 拉数 (2026-12-14 23:10; 配合鸭子上的 decel_fall/release_tap.py):
  python session_tap.py start <会话名>    上传并启动抽头 (已在跑则拒绝, 先 stop)
  python session_tap.py stop              停抽头 (SIGTERM, 缓冲落盘), 打印末尾日志
  python session_tap.py status            抽头在不在跑、最新几片、心跳、磁盘、电压 (平均 = 中控台仪表盘口径 / 最低舵机)
  python session_tap.py pull <会话名>     把这个会话的抽头分片拉到 decel_fall/sessions/<会话名>/tap/,
                                          会话时间窗内黑匣子自己的事件 (摔 / 恢复 / stuck, 带 journal 上下文) 拉到 …/blackbox/
                                          只拉本地没有的文件; 拉完打印帧数 / 帧率 / 流中断。
电压规则 (守则 §6): 平均电压 < 7.8 V 不做高电流动作 —— status 里两个口径都给, 由用户看着定。
"""
import gzip
import json
import subprocess
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

SSH = ["ssh", "-i", r"C:\Users\c1349\.ssh\id_ed25519_duck", "-o", "ConnectTimeout=10",
       "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=accept-new", "root@192.168.31.96"]
SCP = ["scp", "-i", r"C:\Users\c1349\.ssh\id_ed25519_duck", "-o", "ConnectTimeout=10", "-o", "BatchMode=yes"]
DF = Path(r"E:\duck_work\decel_fall")
SESS = DF / "sessions"
REMOTE_TAP = "/opt/duck/blackbox/release_tap.py"
REMOTE_DIR = "/root/blackbox/tap"


def duck(cmd, timeout=60):
    r = subprocess.run(SSH + [cmd], capture_output=True, text=True, encoding="utf-8", timeout=timeout)
    return r.returncode, (r.stdout or "").strip(), (r.stderr or "").strip()


def alive():
    rc, out, _ = duck("pgrep -f 'python3 /opt/duck/blackbox/[r]elease_tap.py' || true")
    return [int(x) for x in out.split() if x.isdigit()]


def volts():
    rc, out, _ = duck("""python3 -c "
import socket, json
s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM); s.settimeout(6); s.connect('/run/robotd.sock')
s.sendall((json.dumps({'jsonrpc':'2.0','id':1,'method':'robot.busStatus'})+'\\n').encode())
d = json.loads(s.makefile().readline())['result']
vs = [j.get('volts') for j in (d.get('native') or {}).get('joints') or [] if j.get('volts')]
print(json.dumps({'avg': round(sum(vs)/len(vs), 2) if vs else None, 'min': min(vs) if vs else None, 'mode': d.get('mode'), 'phase': d.get('phase'), 'policy_enabled': d.get('policy_enabled')}))" """, timeout=30)
    try:
        return json.loads(out.strip().splitlines()[-1])
    except Exception as e:
        return {"error": "%s / %s" % (str(e)[:60], out[:80])}


def cmd_start(tag):
    assert tag and all(c.isalnum() or c in "-_" for c in tag), "会话名只用字母数字和 -_"
    if alive():
        print("抽头已在跑 (pid %s), 先 stop" % alive())
        return 1
    r = subprocess.run(SCP + [str(DF / "release_tap.py"), "root@192.168.31.96:" + REMOTE_TAP],
                       capture_output=True, text=True, timeout=60)
    if r.returncode != 0:
        print("上传失败:", (r.stderr or "")[:200])
        return 1
    rc, out, err = duck("python3 -m py_compile %s && echo COMPILE_OK" % REMOTE_TAP)
    if "COMPILE_OK" not in out:
        print("鸭子端编译失败:", out[:200], err[:300])
        return 1
    t0 = time.time()
    rc, out, err = duck("setsid nohup python3 %s %s >> /root/blackbox/tap.log 2>&1 < /dev/null & echo started pid=$!" % (REMOTE_TAP, tag))
    time.sleep(2.5)
    pids = alive()
    print("%s  %s  pid %s" % (out, ("运行中" if pids else "没起来!"), pids))
    rc, out, _ = duck("tail -n 3 /root/blackbox/tap.log")
    print(out)
    (SESS / tag).mkdir(parents=True, exist_ok=True)
    (SESS / tag / "start_wall.txt").write_text(str(t0), encoding="utf-8")
    return 0 if pids else 1


def cmd_stop():
    pids = alive()
    if not pids:
        print("抽头没在跑")
    else:
        duck("pkill -f 'python3 /opt/duck/blackbox/[r]elease_tap.py' || true")
        for _ in range(10):
            time.sleep(0.5)
            if not alive():
                break
        print("已停止" if not alive() else "5 s 内没退 (pid %s), 再 pkill -9" % alive())
    rc, out, _ = duck("tail -n 3 /root/blackbox/tap.log")
    print(out)


def cmd_status():
    pids = alive()
    print("抽头: %s" % ("运行中 pid %s" % pids if pids else "没在跑"))
    rc, out, _ = duck("ls -lt %s 2>/dev/null | head -n 4 | tail -n 3" % REMOTE_DIR)
    print("最新分片:\n" + (out or "  (无)"))
    rc, out, _ = duck("tail -n 2 /root/blackbox/tap.log; echo ---; tail -n 2 /root/blackbox/heartbeat.log; echo ---; df -h /root | tail -n 1")
    print(out)
    v = volts()
    print("电压: 平均 %s V (仪表盘口径) / 最低舵机 %s V | mode=%s phase=%s policy_enabled=%s" % (
        v.get("avg"), v.get("min"), v.get("mode"), v.get("phase"), v.get("policy_enabled")))
    return 0 if pids else 1


def cmd_pull(tag):
    d = SESS / tag
    (d / "tap").mkdir(parents=True, exist_ok=True)
    (d / "blackbox").mkdir(parents=True, exist_ok=True)
    r = subprocess.run(SCP + ["root@192.168.31.96:%s/ev_*_tap-%s.json.gz" % (REMOTE_DIR, tag), str(d / "tap")],
                       capture_output=True, text=True, timeout=600)
    if r.returncode != 0 and "No such file" not in (r.stderr or ""):
        print("拉抽头分片出错:", (r.stderr or "")[:300])
    taps = sorted((d / "tap").glob("ev_*.json.gz"))
    if not taps:
        print("本地没有这个会话的抽头分片:", d / "tap")
        return 1
    names = [p.name for p in taps]
    t_first, t_last = names[0][3:18], names[-1][3:18]        # YYYYMMDD-HHMMSS
    # 2026-12-15 01:35: 终点 = 最后一个分片的起始时刻 + 分片时长 30 s (release_tap.py 的 CHUNK_S) + 5 s 余量。
    # 原来的上界是"现在 + 120 s" —— 鸭子后来重新上电再跑出来的事件也会被拷进旧会话 (已发生: s2 混进了次日的 34 个事件)。
    t_end = (datetime.strptime(t_last, "%Y%m%d-%H%M%S") + timedelta(seconds=35)).strftime("%Y%m%d-%H%M%S")
    rc, out, _ = duck("cd /root/blackbox && ls ev_*.json.gz 2>/dev/null | grep -v '_tap-' || true")
    want = []
    for nm in out.split():
        ts = nm[3:18]
        if t_first <= ts <= t_end:
            if not (d / "blackbox" / nm).is_file():
                want.append(nm)
    for i in range(0, len(want), 40):
        batch = ["root@192.168.31.96:/root/blackbox/" + nm for nm in want[i:i + 40]]
        subprocess.run(SCP + batch + [str(d / "blackbox")], capture_output=True, text=True, timeout=600)
    n, hz, gaps, dups = 0, [], 0, 0
    bad = 0
    for p in taps:
        try:
            m = json.loads(gzip.open(p, "rb").read().decode("utf-8"))["meta"]
            n += m.get("n") or 0
            if m.get("hz") is not None:
                hz.append(m["hz"])
            gaps += len(m.get("gaps") or [])
            dups += m.get("dup_dropped") or 0
        except Exception:
            bad += 1
    bk = sorted((d / "blackbox").glob("ev_*.json.gz"))
    types = {}
    for p in bk:
        k = p.name.split("_")[-1].replace(".json.gz", "")
        types[k] = types.get(k, 0) + 1
    print("会话 %s  窗口 %s → %s (黑匣子事件收到 %s 为止)" % (tag, t_first, t_last, t_end[9:]))
    print("  抽头分片 %d 个 (坏文件 %d): %d 帧, 帧率 %s Hz, 流中断 %d 次, 同拍丢弃 %d" % (
        len(taps), bad, n, ("%.1f–%.1f" % (min(hz), max(hz))) if hz else "?", gaps, dups))
    print("  黑匣子事件 %d 个: %s" % (len(bk), types or "无"))
    print("  目录: %s" % d)
    return 0


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    a = sys.argv[1:]
    if not a:
        print(__doc__)
        return 2
    if a[0] == "start" and len(a) == 2:
        return cmd_start(a[1])
    if a[0] == "stop":
        return cmd_stop()
    if a[0] == "status":
        return cmd_status()
    if a[0] == "pull" and len(a) == 2:
        return cmd_pull(a[1])
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main())
