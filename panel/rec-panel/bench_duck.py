# -*- coding: utf-8 -*-
"""探针 (2026-12-25, 只读): 鸭子上 numpy 基本操作的耗时, 用来决定 voice_enh 提速怎么改 (不凭感觉)。"""
import sys
import time

import numpy as np


def tm(f, n=5):
    f()
    t = time.perf_counter()
    for _ in range(n):
        f()
    return (time.perf_counter() - t) / n


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    print("numpy", np.__version__)
    M, K = 2103, 513
    a = np.random.rand(M, K)
    at = np.ascontiguousarray(a.T)
    b = a.astype(np.float32)
    bt = np.ascontiguousarray(b.T)
    print("cumsum f64 (2103,513) axis0         %6.1f ms" % (tm(lambda: np.cumsum(a, axis=0)) * 1e3))
    print("cumsum f64 转置成 (513,2103) axis1  %6.1f ms" % (tm(lambda: np.cumsum(at, axis=1)) * 1e3))
    print("  其中 ascontiguousarray(a.T)        %6.1f ms" % (tm(lambda: np.ascontiguousarray(a.T)) * 1e3))
    print("cumsum f32 axis0                    %6.1f ms" % (tm(lambda: np.cumsum(b, axis=0)) * 1e3))
    print("cumsum f32 转置 axis1               %6.1f ms" % (tm(lambda: np.cumsum(bt, axis=1)) * 1e3))
    c = np.random.rand(513)
    for name, f in (("除法 513", lambda: c / c), ("log10 513", lambda: np.log10(c)), ("exp 513", lambda: np.exp(c)), ("interp 513", lambda: np.interp(c, c, c)),
                    ("clip 513", lambda: np.clip(c, 0.1, 0.9)), ("maximum 513", lambda: np.maximum(c, 0.5)), ("take 513", lambda: c[c.astype(np.int64) % 513]),
                    ("标量×数组", lambda: 0.5 * c), ("empty 513", lambda: np.empty(513)), ("empty_like 513", lambda: np.empty_like(c))):
        print("  %-10s %7.1f us" % (name, tm(f, 2000) * 1e6))
    print("rfft (2102,1024)  %6.1f ms" % (tm(lambda: np.fft.rfft(a[:, :1024], axis=1), 3) * 1e3))
    print("irfft (2102,513)  %6.1f ms" % (tm(lambda: np.fft.irfft(a, 1024, axis=1), 3) * 1e3))
    print("abs**2 (2102,513) %6.1f ms" % (tm(lambda: np.abs(a.astype(np.complex128)) ** 2) * 1e3))
    return 0


if __name__ == "__main__":
    sys.exit(main())
