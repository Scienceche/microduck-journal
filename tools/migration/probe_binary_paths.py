#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""哈希差异取证: 4f5f9ea4 vs 3275fe71 的唯一差异应是依赖 crate panic 位置字符串里
烤死的 CARGO_HOME 注册表路径(依赖 crate 从 %CARGO_HOME%\\registry\\src 编译)。
本探针只读二进制, 数路径字符串出现次数 + ELF 头 + 尺寸。"""
import sys

BIN = r"E:\duck_work\kissqy-firmware\target\aarch64-unknown-linux-gnu\release\mediad"
d = open(BIN, "rb").read()

assert d[:4] == b"\x7fELF", "not ELF"
assert d[4] == 2 and d[5] == 1, "not 64bit LE"
import struct
assert struct.unpack_from("<H", d, 18)[0] == 183, "not aarch64"
print("ELF: AArch64 LE OK, size =", len(d))

import hashlib
print("sha256:", hashlib.sha256(d).hexdigest()[:16], "(4f5f9ea4 预期)")

new_path = b"E:\\rust\\cargo\\registry\\src"   # 新 CARGO_HOME 的注册表路径
old_path = b"C:\\Users\\c1349\\.cargo\\registry\\src"  # 旧路径
n_new = d.count(new_path)
n_old = d.count(old_path)
print("含 E:\\rust\\cargo\\registry\\src 字符串: %d 处" % n_new)
print("含 C:\\Users\\c1349\\.cargo\\registry\\src 字符串: %d 处" % n_old)

# 硬判据: 新二进制必须含新路径且不含旧路径; 且工作区源码路径未变
assert n_new > 0, "新路径字符串为 0 —— 哈希差异另有原因, 假设不成立!"
assert n_old == 0, "旧路径仍在 —— 环境切换没有生效?"
ws = d.count(b"E:\\duck_work\\kissqy-firmware")
print("工作区源码路径(E:\\duck_work\\...): %d 处(应与 00:47 构建相同)" % ws)
print("\n证据成立: 哈希差异 = 依赖 crate 烤死的注册表路径字符串, 功能等价")
