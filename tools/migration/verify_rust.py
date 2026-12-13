#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Rust 工具链迁移校验: .cargo 与 .rustup 两棵树, 数量/字节/抽样哈希。
2026-12-12 迁移用, 归档于 microduck-journal/tools/migration/。"""
import hashlib
import os

PAIRS = [
    (r"C:\Users\c1349\.cargo",   r"E:\rust\cargo"),
    (r"C:\Users\c1349\.rustup",  r"E:\rust\rustup"),
]

def walk(root):
    files = {}
    total = 0
    for dirpath, dirnames, filenames in os.walk(root):
        for name in filenames:
            p = os.path.join(dirpath, name)
            rel = os.path.relpath(p, root)
            try:
                sz = os.path.getsize(p)
            except OSError:
                print("SKIP(不可读, 常为权限):", rel)
                continue
            files[rel] = sz
            total += sz
    return files, total

all_ok = True
for src, dst in PAIRS:
    s_files, s_total = walk(src)
    d_files, d_total = walk(dst)
    print("%s -> %s" % (src, dst))
    print("  源:   %d 文件, %.1f MB" % (len(s_files), s_total / 1e6))
    print("  目标: %d 文件, %.1f MB" % (len(d_files), d_total / 1e6))
    missing = [f for f in s_files if f not in d_files]
    extra = [f for f in d_files if f not in s_files]
    mismatch = [f for f in s_files if f in d_files and s_files[f] != d_files[f]]
    assert not missing, "%s 目标缺 %d 个: %s" % (dst, len(missing), missing[:5])
    assert not mismatch, "%s 大小不符 %d 个: %s" % (dst, len(mismatch), mismatch[:5])
    assert not extra, "%s 目标多 %d 个: %s" % (dst, len(extra), extra[:5])
    print("  数量/大小一致")

# 抽样哈希: 构建/解析链的关键件
samples = [
    (r"C:\Users\c1349\.cargo", r"E:\rust\cargo", r"bin\cargo.exe"),
    (r"C:\Users\c1349\.cargo", r"E:\rust\cargo", r"bin\rustup.exe"),
    (r"C:\Users\c1349\.rustup", r"E:\rust\rustup",
     r"toolchains\stable-x86_64-pc-windows-msvc\bin\rustc.exe"),
    (r"C:\Users\c1349\.rustup", r"E:\rust\rustup",
     r"toolchains\stable-x86_64-pc-windows-msvc\lib\rustlib\x86_64-pc-windows-msvc\bin\llvm-ar.exe"),
    (r"C:\Users\c1349\.rustup", r"E:\rust\rustup", r"settings.toml"),
]
for s_root, d_root, rel in samples:
    a = os.path.join(s_root, rel)
    b = os.path.join(d_root, rel)
    assert os.path.isfile(a) and os.path.isfile(b), "抽样缺失: " + rel
    ha = hashlib.sha256(open(a, "rb").read()).hexdigest()
    hb = hashlib.sha256(open(b, "rb").read()).hexdigest()
    assert ha == hb, "哈希不符: " + rel
    print("sha256 一致: %-60s %s" % (rel[rel.rfind("\\") + 1:], ha[:16]))

print("\nOK 两棵树校验全过, 可以切换环境变量并删源")
