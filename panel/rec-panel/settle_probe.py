#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""探针 (2026-12-25, 在鸭子上跑): 之前录音开头 0.3 s 的直流漂移是什么条件触发的。每种情形起流后 0–0.8 s, 20 ms 一块的直流。
  S3  开机后第一次录音: 路由 off, 写 on, 立刻起流
  S2  紧接着: 重写 on, 立刻起流 (录音台平时点录音的顺序)
  S1  路由已是 on, 空闲 45 s 后起流 (不重写)
  S4  路由 off, 先起流, 0.3 s 后写 on, 流继续到 3 s —— 看是不是整条流都没数据; 然后立刻重起一条流
跑完留在 on。不放声音。"""
import array
import subprocess
import sys
import time

SR, CH, B = 48000, 2, 960


def route(s):
    r = subprocess.run(["bash", "/root/mic_route.sh", s], capture_output=True, timeout=10)
    return r.stdout.decode("utf-8", "replace").strip()


def capture(sec, at=None, cmd="on"):
    p = subprocess.Popen(["arecord", "-D", "hw:0,0", "-f", "S16_LE", "-r", str(SR), "-c", str(CH), "-t", "raw"],
                         stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    need = int(sec * SR) * CH * 2
    buf = b""
    done = at is None
    while len(buf) < need:
        b = p.stdout.read(need - len(buf))
        if not b:
            break
        buf += b
        if not done and len(buf) >= int(at * SR) * CH * 2:
            done = True
            route(cmd)
    p.terminate()
    p.stdout.close()
    p.wait(timeout=5)
    return array.array("h", buf)


def show(tag, a, nb=40, step=1):
    m = len(a) // (B * CH)
    dc = [[0.0, 0.0] for _ in range(m)]
    ac = [[0.0, 0.0] for _ in range(m)]
    for i in range(m):
        blk = a[2 * i * B: 2 * (i + 1) * B]
        for c in (0, 1):
            col = blk[c::2]
            mu = sum(col) / float(len(col))
            dc[i][c] = mu
            ac[i][c] = (sum((v - mu) ** 2 for v in col) / len(col)) ** 0.5
    k = min(nb, m)
    idx = list(range(0, k, step))
    print("== %s  (共 %.1f s, %d 块; 全段直流均值 L %+.0f R %+.0f)" % (tag, len(a) / float(SR * CH), m, sum(d[0] for d in dc) / m, sum(d[1] for d in dc) / m))
    print("   时间(s)  : " + " ".join("%6.0f" % ((i * 20 + 10) / 1000.0) for i in idx))
    print("   直流 L   : " + " ".join("%+6.0f" % dc[i][0] for i in idx))
    print("   直流 R   : " + " ".join("%+6.0f" % dc[i][1] for i in idx))
    print("   交流RMS L: " + " ".join("%6.0f" % ac[i][0] for i in idx))
    print("   交流RMS R: " + " ".join("%6.0f" % ac[i][1] for i in idx))


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    # 2026-12-25 01:49 鸭子刚重启 (用户换电池): 路由是断开的 (0x13=0x78, PGA 0x80 静音) —— 先做“开机后第一次录音”
    print("起手 0x13=%s 0x0F=%s" % tuple(subprocess.run(["i2cget", "-y", "10", "0x18", r], capture_output=True, text=True).stdout.strip() for r in ("0x13", "0x0F")))
    print("   [%s]" % route("on"))
    show("S3 开机后第一次录音: off → 写 on → 立刻起流", capture(1.5))
    print("   重写: [%s]" % route("on"))
    show("S2 紧接着重写 on 后立刻起流 (平时点录音的顺序)", capture(1.5))
    time.sleep(45)
    show("S1 路由已是 on, 空闲 45 s 后起流 (不重写)", capture(1.5))
    print("   [%s]" % route("off"))
    time.sleep(1)
    show("S4 off → 先起流, 0.3 s 后写 on, 流到 3 s (每 100 ms 一格)", capture(3.0, 0.3), nb=150, step=5)
    show("S4b 紧接着重起一条流 (不重写)", capture(1.0))
    route("on")
    return 0


if __name__ == "__main__":
    sys.exit(main())
