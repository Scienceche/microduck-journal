#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""输入路由扫描 (2026-12-18 00:10 写, 00:25 改正版; 在鸭子上跑, stdlib): 7 种接法 × (喇叭放 440 Hz 嘟声 + 录音), 看哪种能录到嘟声。

为什么要做: J2/J9 录到的左右声道相关系数 1.00000、喇叭放声录不到。要分开两件事:
  (a) “接入位”极性是不是我理解的那样 (内核语义: bit3=0 接通 Line1, bit2=1 ADC 上电);
  (b) 外接咪头本身有没有在工作。
做法: 板载 MEMS 是一颗已知好的声学传感器 (MK1 → MIC2R 脚 = 内核寄存器 17/18 那一组), 拿它当尺子:
  能录到喇叭的嘟声 = 极性理解对、ADC 通路好; 再看 Line1 (寄存器 19/22) 两种极性下 J2/J9 有没有声学响应。
每个接法: 写寄存器 → 录 4 s, 第 1.0 s 起喇叭放 3 s 嘟声 → 每声道 底噪 RMS / 嘟声段 RMS / 440 Hz 对两侧频率的功率比。

已发生 (00:20 第一版): 寄存器号写成 "13" 不带 0x, i2c-tools 按十进制解析 → 写到了 0x0D/0x10/0x0B/0x0C (采样率分频、右 PGA 音量、PLL),
  紧接着 arecord -d 3.6 报错崩溃、没走到恢复 —— codec 被写乱后靠重跑 tlv320_init.py 复位。所以这版:
  - 寄存器号一律带 0x;  -d 取整;  开头先核对两个已知寄存器的读回值, 不对就不动任何东西;
  - 结束用 try/finally 重跑 /root/audio/tlv320_init.py + mic_route.sh on (不只是“写回去”)。"""
import array
import math
import subprocess
import sys
import time
import wave

BUS, ADDR = 10, 0x18
SR = 48000
KNOWN = {"0x12": "0xff", "0x03": "0xa1"}       # 18 号 (LINE1R→左ADC) 默认 0xFF; PLL 控制 = 开机初始化写的 0xA1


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
    print("回读:", " ".join("%s=%s" % (r, rd(r)) for r in ("0x03", "0x0B", "0x0D", "0x10", "0x11", "0x12", "0x13", "0x16")))


def rec(name, beep):
    fn = "/root/sweep_%s.wav" % name
    p = subprocess.Popen(["arecord", "-q", "-D", "hw:0,0", "-f", "S16_LE", "-r", str(SR), "-c", "2", "-d", "4", fn])
    if beep:
        time.sleep(1.0)
        subprocess.run(["aplay", "-q", "-D", "hw:0,0", "-f", "S16_LE", "-r", str(SR), "-c", "2", "/root/beep.wav"])
    p.wait()
    return fn


def load(fn):
    w = wave.open(fn, "rb")
    a = array.array("h", w.readframes(w.getnframes()))
    w.close()
    return a[0::2], a[1::2]


def rms(x):
    return math.sqrt(sum(float(v) * v for v in x) / max(1, len(x)))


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


L1, MEMS_L, MEMS_R = "0x13", "0x11", "0x12"     # 19: LINE1L→左ADC (J2);  22: LINE1R→右ADC (J9);  17/18: MIC3L/R→左/右ADC (板载 MEMS 在 MIC3R = MK1)
# 基线用 0x7C (ADC 上电 + Line1 断开)。00:28 第一轮扫描里 C/D/E/F 用了 0x78 —— 那会连 ADC 一起断电 (录到纯零), 板载咪的测试因此无效。
Q = {"0x13": "0x7C", "0x16": "0x7C"}             # J2/J9 断开, 双 ADC 上电
CFGS = [
    ("A2 J2/J9 接通(19=74,22=74), 不放声", {"0x13": "0x74", "0x16": "0x74", MEMS_L: "0xff", MEMS_R: "0xff"}, False),
    ("B  J2/J9 断开(19=7C,22=7C), 放嘟声", dict(Q, **{MEMS_L: "0xff", MEMS_R: "0xff"}), True),
    ("M1 J2/J9 断开, 板载咪→右ADC bit0(18=FE), 放嘟声", dict(Q, **{MEMS_L: "0xff", MEMS_R: "0xfe"}), True),
    ("M2 J2/J9 断开, 板载咪→右ADC bit4(18=EF), 放嘟声", dict(Q, **{MEMS_L: "0xff", MEMS_R: "0xef"}), True),
    ("M3 J2/J9 断开, 板载咪→左(17=FE)+右(18=FE), 放嘟声", dict(Q, **{MEMS_L: "0xfe", MEMS_R: "0xfe"}), True),
    ("A3 J2/J9 接通(19=74,22=74), 放嘟声", {"0x13": "0x74", "0x16": "0x74", MEMS_L: "0xff", MEMS_R: "0xff"}, True),
]


def ac(x):
    m = sum(float(v) for v in x) / max(1, len(x))
    return [v - m for v in x], m


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    got = {r: rd(r) for r in KNOWN}
    bad = {r: (v, KNOWN[r]) for r, v in got.items() if v.lower() != KNOWN[r]}
    if bad:
        print("自检不过, 什么都不动: 读回 %s, 应为 %s" % (got, KNOWN))
        return 1
    print("自检通过 (寄存器地址按十六进制解析正确)。起始读回:", " ".join("%s=%s" % (r, rd(r)) for r in ("0x13", "0x16", MEMS_L, MEMS_R)))
    print("%-50s | %-38s | %-38s" % ("接法", "左声道  直流 / 底噪·嘟声(去直流) dBFS / 440Hz比", "右声道  直流 / 底噪·嘟声(去直流) dBFS / 440Hz比"))
    try:
        for name, regs, beep in CFGS:
            for r, v in regs.items():
                wr(r, v)
            time.sleep(0.3)
            fn = rec(name.split()[0], beep)
            l0, r0 = load(fn)
            l, dl = ac(l0)
            r, dr = ac(r0)
            fl, tl = db(rms(l[:int(0.8 * SR)])), db(rms(l[int(1.2 * SR):int(3.4 * SR)]))
            fr, tr = db(rms(r[:int(0.8 * SR)])), db(rms(r[int(1.2 * SR):int(3.4 * SR)]))
            print("%-50s | %7.0f  %6.1f·%6.1f   %+5.1f dB          | %7.0f  %6.1f·%6.1f   %+5.1f dB" % (
                name, dl, fl, tl, tone_db(l), dr, fr, tr, tone_db(r)), flush=True)
    finally:
        restore("扫描结束或中途出错")


if __name__ == "__main__":
    sys.exit(main())
