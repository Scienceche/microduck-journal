#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""只读: 把 handover_openloop_cand.json 的全部口径 (自滚 / 第0帧上一拍=0 / 速度与陀螺置0) 列成表, 并逐次列出真机摔的 8 次交接。
用法: python show_openloop_detail.py [模型名过滤子串]
"""
import json
import sys
from pathlib import Path

OUT = Path(r"E:\duck_work\decel_fall")
j = json.loads((OUT / "handover_openloop_cand.json").read_text(encoding="utf-8"))
want = sys.argv[1] if len(sys.argv) > 1 else ""


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    print("生成时间 %s; 翻转阈值 %s; 交接 %d 次 (摔 %d / 没摔 %d)" % (
        j["timestamp"], j["flip_threshold"], len(j["handovers"]),
        sum(1 for h in j["handovers"] if h["cls"] == "减速摔"), sum(1 for h in j["handovers"] if h["cls"] == "没摔")))
    print("\n%-16s %-6s | %-26s | %-26s | %-14s" % ("模型", "类别", "自滚: |a0| / 9帧|a|max / 抖动 / 翻转", "第0帧上一拍=0: 抖动 / 翻转", "速度陀螺置0: 抖动"))
    for name, v in j["models"].items():
        if want and want not in name:
            continue
        for c in ("减速摔", "没摔"):
            d = v[c]
            print("%-16s %-6s | %5.2f  %5.2f  %5.2f  %2d/%-3d          | %5.2f  %2d/%-3d            | %5.2f" % (
                name[:16], c, d["a0"], d["amax"], d["chat"], d["flip"], d["n"], d["chat_zerolast"], d["flip_zerolast"], d["n"], d["chat_novel"]))


if __name__ == "__main__":
    main()
