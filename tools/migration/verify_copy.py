#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""迁移校验: 对比 C:\\duck_work 与 E:\\duck_work 两棵树, 文件数/字节数/抽样哈希三项全过才放行删源。
2026-12-12 迁移用, 用后归档于 microduck-journal/tools/migration/。"""
import hashlib
import os
import sys

SRC = r"C:\duck_work"
DST = r"E:\duck_work"

def walk(root):
    """返回 ({相对路径: 大小}, 总字节, 断链集合)。断链 = stat 不到的 NTFS 符号链接
    (sysroot 里 17 个 tar 解包死链, robocopy 落成 0 字节占位, 功能等价)。"""
    files = {}
    dangling = set()
    total = 0
    for dirpath, dirnames, filenames in os.walk(root):
        for name in filenames:
            p = os.path.join(dirpath, name)
            rel = os.path.relpath(p, root)
            try:
                sz = os.path.getsize(p)
            except OSError:
                dangling.add(rel)
                continue
            files[rel] = sz
            total += sz
    return files, total, dangling

src_files, src_total, src_dangling = walk(SRC)
dst_files, dst_total, _ = walk(DST)

print("源: %d 个文件, %.3f GB (断链 %d 个)" % (len(src_files), src_total / 1e9, len(src_dangling)))
print("目标: %d 个文件, %.3f GB" % (len(dst_files), dst_total / 1e9))

missing = [f for f in src_files if f not in dst_files]
extra = [f for f in dst_files if f not in src_files]
size_mismatch = [f for f in src_files if f in dst_files and src_files[f] != dst_files[f]]
assert not missing, "目标缺 %d 个文件, 例如: %s" % (len(missing), missing[:5])
assert not size_mismatch, "大小不符 %d 个, 例如: %s" % (len(size_mismatch), size_mismatch[:5])

# 已知差异两类(sysroot 的 tar 解包产物):
# A) 17 个断链文件符号链接(.so 开发链接, 目标从一开始就不存在): 源侧不可 stat,
#    robocopy 在目标侧落成 0 字节占位 —— 功能等价(本来就不可用), 逐个核对为 0 字节。
dangling_placeholders = [f for f in extra if f in src_dangling]
assert len(src_dangling) == 17, "断链数不是 17, 形态和预期不同: %d" % len(src_dangling)
assert sorted(dangling_placeholders) == sorted(src_dangling), (
    "断链占位不完全: %s" % [f for f in src_dangling if f not in dangling_placeholders])
for rel in src_dangling:
    assert dst_files.get(rel) == 0, "断链 %s 在目标侧应为 0 字节占位" % rel
print("A类: 断链占位 17/17 一致(均为 0 字节)")

# B) libffi-dev 是唯一一个目录符号链接: 源侧 walk(followlinks=False) 看不见其内部 20 个
#    文件, robocopy 跟随链接把它们拷成了实体目录。对每个多出文件回源侧逐个核对存在+等大
#    +哈希一致, 证明内容确实来自源。
import hashlib
linked = sorted(f for f in extra if f not in src_dangling)
print("B类: 目录链接内文件 %d 个, 逐个回源核对:" % len(linked))
for rel in linked:
    a = os.path.join(SRC, rel)
    b = os.path.join(DST, rel)
    assert os.path.isfile(a), "源侧竟无此文件: " + rel
    assert os.path.getsize(a) == dst_files[rel], "大小不符: " + rel
    ha = hashlib.sha256(open(a, "rb").read()).hexdigest()
    hb = hashlib.sha256(open(b, "rb").read()).hexdigest()
    assert ha == hb, "哈希不符: " + rel
    print("  一致:", rel[:72])

# 抽样哈希: 挑 6 个代表性文件(构建产物/工具链/模型/脚本/校验物), 逐字节一致才算过
samples = [
    r"kissqy-firmware\target\aarch64-unknown-linux-gnu\release\mediad",
    r"zig-windows-x86_64-0.13.0\zig.exe",
    r"pkgconf\pkg-config.exe",
    r"duck-aarch64-sysroot\usr\lib\aarch64-linux-gnu\libglib-2.0.so.0.8400.4",
    r"ota\index.html.bak-official-20261212",
    r"ota\ota_gate.py",
]
for rel in samples:
    a = os.path.join(SRC, rel)
    b = os.path.join(DST, rel)
    assert os.path.isfile(a) and os.path.isfile(b), "抽样文件缺失: " + rel
    ha = hashlib.sha256(open(a, "rb").read()).hexdigest()
    hb = hashlib.sha256(open(b, "rb").read()).hexdigest()
    assert ha == hb, "哈希不符: " + rel
    print("sha256 一致:", rel[:60], "=>", ha[:16])

print("\nOK 三项校验全过(数量/字节/抽样哈希), 可以删除源目录")
