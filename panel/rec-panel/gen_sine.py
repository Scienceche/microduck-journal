#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""鸭子端生成测试音 (stdlib): 440 Hz 正弦 3 秒, 立体声 16bit 48k, 幅度 0.4。用法: python3 gen_sine.py out.wav"""
import math
import struct
import sys
import wave

out, sr, dur, f, a = sys.argv[1], 48000, float(sys.argv[2]) if len(sys.argv) > 2 else 3.0, 440.0, 0.4
w = wave.open(out, "wb")
w.setnchannels(2)
w.setsampwidth(2)
w.setframerate(sr)
frames = bytearray()
for i in range(int(sr * dur)):
    v = int(a * 32767 * math.sin(2 * math.pi * f * i / sr) * (1.0 if (i // sr) % 2 == 0 else 0.6))
    frames += struct.pack("<hh", v, v)
w.writeframes(bytes(frames))
w.close()
print("OK", out)
