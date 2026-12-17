#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""板载 MEMS (MK1) 路由探针 (2026-12-18 01:20 写, 在鸭子上跑): MK1 接 codec 的 MIC2R/LINE2R 脚 → 内核寄存器 23 (LINE2R_2_RADC_CTRL, 默认 0x78 未接通)。
12-18 00:10 的路由扫描只试了寄存器 17/18 的位, 没试 23 —— 这里补上。

做法: 每种接法录 4 s, 第 1.0 s 起喇叭放 3 s 440 Hz 嘟声, 报告每声道 底噪 / 嘟声段 RMS (去直流) / 440 Hz 相对两侧频率的功率比。
参照组 REF = J2/J9 接通: 如果连外接咪头都录不到自家喇叭的嘟声, MEMS 那几组就说明不了问题 (写进结论)。
纪律 (12-18 00:20 的教训): 寄存器号和值一律带 0x; 开头核对已知寄存器读回值; finally 里重跑开机初始化 + 录音路由。"""
import array
import math
import subprocess
import sys
import time
import wave

BUS, ADDR = 10, 0x18
SR = 48000
KNOWN = {"0x12": "0xff", "0x03": "0xa1"}
L1, R1, L2, R2 = "0x13", "0x16", "0x14", "0x17"       # 19 LINE1L→左ADC (J2); 22 LINE1R→右ADC (J9); 20 LINE2L→左ADC; 23 LINE2R→右ADC (MK1)
CFGS = [
    ("REF  J2/J9 接通 (19=74, 22=74)", {L1: "0x74", R1: "0x74", L2: "0x78", R2: "0x78"}),
    ("CTRL 全部断开 (ADC 上电 7C)", {L1: "0x7C", R1: "0x7C", L2: "0x78", R2: "0x78"}),
    ("MK1-R 23=74 LINE2R→右ADC", {L1: "0x7C", R1: "0x7C", L2: "0x78", R2: "0x74"}),
    ("MK1-L 20=74 LINE2L→左ADC", {L1: "0x7C", R1: "0x7C", L2: "0x74", R2: "0x78"}),
]


def wr(reg, val):
    assert reg.startswith("0x") and val.startswith("0x"), "寄存器号和值都必须带 0x 前缀: %s %s" % (reg, val)
    subprocess.run(["i2cset", "-y", str(BUS), hex(ADDR), reg, val], check=True)


def rd(reg):
    assert reg.startswith("0x")
    return subprocess.run(["i2cget", "-y", str(BUS), hex(ADDR), reg], capture_output=True, text=True).stdout.strip()


def restore(reason):
    print("--- 恢复 (%s): 重跑开机初始化 + 录音路由 ---" % reason)
    subprocess.run(["python3", "/root/audio/tlv320_init.py", "10", "-6"], check=True)
    subprocess.run(["bash", "/root/mic_route.sh", "on"], check=True)
    print("回读:", " ".join("%s=%s" % (r, rd(r)) for r in ("0x03", "0x0F", "0x10", L1, R1, L2, R2)))


def rec(name):
    fn = "/root/mems_%s.wav" % name
    p = subprocess.Popen(["arecord", "-q", "-D", "hw:0,0", "-f", "S16_LE", "-r", str(SR), "-c", "2", "-d", "4", fn])
    time.sleep(1.0)
    subprocess.run(["aplay", "-q", "-D", "hw:0,0", "-f", "S16_LE", "-r", str(SR), "-c", "2", "/root/beep.wav"])
    p.wait()
    w = wave.open(fn, "rb")
    a = array.array("h", w.readframes(w.getnframes()))
    w.close()
    out = []
    for c in (0, 1):
        col = [float(v) for v in a[c::2]]
        m = sum(col) / len(col)
        out.append([v - m for v in col])
    subprocess.run(["rm", "-f", fn])
    return out


def rms(x):
    return math.sqrt(sum(v * v for v in x) / max(1, len(x)))


def db(v):
    return -99.0 if v <= 0 else 20.0 * math.log10(v / 32767.0)


def goertzel(x, f):
    k = int(0.5 + len(x) * f / float(SR))
    c = 2.0 * math.cos(2.0 * math.pi * k / len(x))
    s1 = s2 = 0.0
    for v in x:
        s0 = float(v) + c * s1 - s2
        s2, s1 = s1, s0
    return s1 * s1 + s2 * s2 - c * s1 * s2


def tone_db(x):
    """440 Hz 功率相对两侧 (300 / 600 Hz) 较大者, dB。> 15 dB 基本可判定录到了嘟声。"""
    seg = x[int(1.3 * SR):int(2.3 * SR)]
    p = goertzel(seg, 440.0)
    q = max(goertzel(seg, 300.0), goertzel(seg, 600.0))
    return 10.0 * math.log10(p / q) if q > 0 and p > 0 else -99.0


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    got = {r: rd(r) for r in KNOWN}
    bad = {r: (v, KNOWN[r]) for r, v in got.items() if v.lower() != KNOWN[r]}
    if bad:
        print("自检不过, 什么都不动: 读回 %s, 应为 %s" % (got, KNOWN))
        return 1
    print("自检通过。起始读回:", " ".join("%s=%s" % (r, rd(r)) for r in (L1, R1, L2, R2, "0x0F")))
    print("%-34s | %-36s | %-36s" % ("接法", "左: 底噪 / 嘟声 dBFS / 440Hz比", "右: 底噪 / 嘟声 dBFS / 440Hz比"))
    try:
        for name, regs in CFGS:
            for r, v in regs.items():
                wr(r, v)
            time.sleep(0.3)
            l, r = rec(name.split()[0])
            cells = []
            for x in (l, r):
                cells.append("%6.1f / %6.1f  %+5.1f dB" % (db(rms(x[:int(0.8 * SR)])), db(rms(x[int(1.2 * SR):int(3.4 * SR)])), tone_db(x)))
            print("%-34s | %s | %s" % (name, cells[0], cells[1]), flush=True)
    finally:
        restore("探针结束")
    return 0


if __name__ == "__main__":
    sys.exit(main())
