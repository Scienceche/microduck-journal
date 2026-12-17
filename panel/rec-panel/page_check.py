#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""录音台页面的离线自检 (2026-12-18 01:05): ① 抽出页面里的 <script> 交给 node --check 查语法; ② 用真实 wav 走一遍服务端的判定。

为什么要单独做: 12-17 第一版页面就是一处 JS 语法错误让所有按钮失效, 而我当时没在真实浏览器里点就交付了;
12-18 01:02 改结果行时又少写了一个右括号 —— 语法检查必须是部署前的固定一步, 不能只靠肉眼。
用法: python page_check.py <rec_button.py> [<wav> ...]     (wav 是录音台落盘的、已去直流的文件; 不给 wav 就只查语法)"""
import array
import importlib.util
import os
import re
import subprocess
import sys
import tempfile
import wave


def load(path):
    spec = importlib.util.spec_from_file_location("rec_button", path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def chunk_log(path, frames):
    """按录音台的块大小 (100 ms) 重算每块的左右峰值 —— 与 reader() 里的 lv 一致 (落盘的 wav 已去直流)。"""
    with wave.open(path, "rb") as w:
        n = w.getnframes()
        a = array.array("h", w.readframes(n))
    return [[max(abs(v) for v in a[i:i + frames * 2:2]), max(abs(v) for v in a[i + 1:i + frames * 2:2])]
            for i in range(0, len(a) - frames * 2 + 1, frames * 2)]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    m = load(sys.argv[1])
    js = re.search(r"<script>(.*)</script>", m.PAGE, re.S).group(1)
    p = tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8")
    p.write(js)
    p.close()
    r = subprocess.run(["node", "--check", p.name], capture_output=True, text=True)
    os.unlink(p.name)
    print("① 页面脚本语法 (node --check):", "OK" if r.returncode == 0 else "FAIL\n" + r.stderr)
    for fn in sys.argv[2:]:
        st = m.wav_stats(fn, m.dyn_stats(chunk_log(fn, m.FRAMES)))
        d = st["dyn"] or {}
        print("② %-24s %5.1f s  峰值 %5d/%-5d  削顶 %4.1f%%  底噪 %s dBFS  高出底噪 %s dB  → %s" % (
            st["name"], st["sec"], st["peak"][0], st["peak"][1], st["clip_pct"], d.get("floor"), d.get("above"), st["verdict"]))
    return 0 if r.returncode == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
