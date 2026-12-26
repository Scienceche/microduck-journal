#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""在鸭子上跑 (2026-12-25): 给 /root 下还没有降噪版的原始录音逐个生成 <名字>.clean.wav (调 voice_enh)。
只读原始文件; 已有的 .clean.wav 默认不动, 加 --force 才重算 (12-25 单音门限 / 增益上限 / 限幅器改了之后用过一次)。
用法: python3 enhance_existing.py [--force] [名字过滤子串]"""
import glob
import os
import sys
import time

sys.path.insert(0, "/root")
import voice_enh as ve  # noqa: E402


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    args = [a for a in sys.argv[1:] if a != "--force"]
    force = "--force" in sys.argv[1:]
    flt = args[0] if args else ""
    fs = sorted(glob.glob("/root/mic_rec_*.wav"))
    for f in fs:
        if f.endswith(".clean.wav") or flt not in os.path.basename(f) or (not force and os.path.isfile(f[:-4] + ".clean.wav")):
            continue
        t0 = time.time()
        sr, x = ve.read_wav(f)
        y, rep = ve.enhance_stereo(sr, x)
        tmp = f[:-4] + ".clean.tmp.wav"
        ve.write_wav(tmp, sr, y, stereo=True)
        os.replace(tmp, f[:-4] + ".clean.wav")
        print("%-24s %5.1f s → %-30s 用 %s | 信噪比 %s → %s dB | 底噪 %s → %s dBFS | 用时 %.1f s" % (
            os.path.basename(f), len(x) / sr, os.path.basename(f[:-4] + ".clean.wav"), rep["ch"], rep["snr_before_db"], rep["snr_after_db"],
            rep["noise_before_dbfs"], rep["noise_after_dbfs"], time.time() - t0))
    return 0


if __name__ == "__main__":
    sys.exit(main())
