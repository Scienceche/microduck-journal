#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""自检 (2026-12-22; 只读): 里程计同一份输入连跑两遍, 结果是不是逐位一样 (守则 §4: 同一评测连跑两遍看方差)。
里程计没有随机数, 应当完全一致; 不一致就说明有隐式状态 (排序、字典序、浮点累加顺序) 在作怪。
用法: python decel_fall\odom_rerun_check.py <第一遍 odom 目录> <第二遍 odom 目录>"""
import sys
from pathlib import Path

import numpy as np


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    # allow_pickle=True 只用在这里比较自己刚生成的文件: 2026-12-22 之前 bb_odom.py 把 grade 存成 object 数组, 不允许 pickle 就读不了 (已改成字符串数组)
    a, b = (np.load(Path(p) / "odom.npz", allow_pickle=True) for p in sys.argv[1:3])
    assert sorted(a.files) == sorted(b.files), "两遍的数组集合不同: %s vs %s" % (sorted(a.files), sorted(b.files))
    obj = [k for k in a.files if a[k].dtype.kind == "O"]
    print("object 数组 (读它必须 allow_pickle=True, 应当没有): %s" % (obj or "无"))
    bad = []
    for k in a.files:
        x, y = a[k], b[k]
        same = x.shape == y.shape and (np.array_equal(x, y) if x.dtype.kind in "U S O" else np.array_equal(x, y, equal_nan=(x.dtype.kind == "f")))
        if not same:
            d = np.abs(x.astype(np.float64) - y.astype(np.float64)) if x.shape == y.shape and x.dtype.kind == "f" else None
            bad.append((k, x.shape, y.shape, float(np.nanmax(d)) if d is not None else float("nan")))
        print("  %-10s %-16s %s" % (k, str(x.shape), "一致" if same else "不一致 max|Δ|=%g" % bad[-1][3]))
    ta = (Path(sys.argv[1]) / "odom_summary.txt").read_text(encoding="utf-8").split("\n")
    tb = (Path(sys.argv[2]) / "odom_summary.txt").read_text(encoding="utf-8").split("\n")
    print("汇总文本 (去掉首行时间戳): %s" % ("一致" if ta[1:] == tb[1:] else "不一致"))
    print("结论: %s" % ("两遍逐位一致 (%d 个数组)" % len(a.files) if not bad else "有 %d 个数组不一致: %s" % (len(bad), bad)))
    return 0 if not bad and ta[1:] == tb[1:] else 1


if __name__ == "__main__":
    sys.exit(main())
