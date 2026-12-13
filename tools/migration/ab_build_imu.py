#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""imu_build 迁移的 A/B 确定性验证:
1) 校验 xpack 13.2.1 工具链拷贝(数量/字节/抽样哈希/可执行性);
2) 用 Makefile g031-dxl 的原样 gcc 命令行(journal 2026-10-09 史实: 本机无 make,
   一直就是手抄命令行编), 在 C:\\imu_build 与 E:\\imu_build 各编一份 imu_to_dxl.elf;
3) 两份 ELF 哈希比对: 处方无 -g、无 __FILE__ 绝对路径预期, 应逐字节一致 =>
   位置无关性证明, 通过才允许删 C:\\imu_build。
2026-12-12 迁移用, 归档于 microduck-journal/tools/migration/。"""
import hashlib
import os
import subprocess
import sys

XPACK13_SRC = r"C:\xpack-arm-none-eabi-gcc-13.2.1-1.1"
XPACK13_DST = r"E:\duck_work\xpack-arm-none-eabi-gcc-13.2.1-1.1"
GCC = r"E:\duck_work\xpack-arm-none-eabi-gcc-15.2.1-1.1\bin\arm-none-eabi-gcc.exe"
SIZE = r"E:\duck_work\xpack-arm-none-eabi-gcc-15.2.1-1.1\bin\arm-none-eabi-size.exe"

# ── 1. xpack 13.2.1 拷贝校验 ─────────────────────────────────────────────
def walk(root):
    out = {}
    for dp, dn, fn in os.walk(root):
        for n in fn:
            p = os.path.join(dp, n)
            out[os.path.relpath(p, root)] = os.path.getsize(p)
    return out

s13, d13 = walk(XPACK13_SRC), walk(XPACK13_DST)
print("xpack13 源 %d / 目标 %d 文件" % (len(s13), len(d13)))
assert set(s13) == set(d13), ("缺:", sorted(set(s13) - set(d13))[:3],
                              "多:", sorted(set(d13) - set(s13))[:3])
assert all(s13[k] == d13[k] for k in s13)
for rel in [r"bin\arm-none-eabi-gcc.exe", r"arm-none-eabi\include\stdio.h"]:
    a = hashlib.sha256(open(os.path.join(XPACK13_SRC, rel), "rb").read()).hexdigest()
    b = hashlib.sha256(open(os.path.join(XPACK13_DST, rel), "rb").read()).hexdigest()
    assert a == b, "哈希不符: " + rel
print("xpack13 校验过(数量/大小/抽样哈希)")

# 旧工具链在新位置可执行(版本号能答)
r = subprocess.run([os.path.join(XPACK13_DST, "bin", "arm-none-eabi-gcc.exe"), "--version"],
                   capture_output=True, text=True)
assert r.returncode == 0 and "13.2.1" in r.stdout, r.stdout[:100]
print("xpack13 E盘可执行:", r.stdout.splitlines()[0])

# ── 2. A/B 构建: Makefile g031-dxl 原样命令行 ───────────────────────────
SRCS = [
    "src/main.c", "src/ft_slave.c", "src/half_float.c", "src/imu_pack.c",
    "src/control_table.c", "src/lsm6dsv16x.c",
    "platform/stm32g031/board_g031.c", "platform/stm32g031/syscalls.c",
    "platform/stm32g031/startup_stm32g031xx.s",
]
CMD = [GCC, "-std=c11", "-Wall", "-Wextra", "-O2", "-mcpu=cortex-m0plus", "-mthumb",
       "-DMD_PLATFORM_STM32G031=1", "-DMD_BUS_DE=1",
       "-ffunction-sections", "-fdata-sections", "-nostartfiles",
       "-specs=nano.specs",
       "-Tplatform/stm32g031/STM32G031F8Px_FLASH.ld",
       "-Iinclude"] + SRCS + [
       "-Wl,--gc-sections", "-lc", "-lm", "-lgcc"]

def build(root, tag):
    out = os.path.join(root, "build_ab_" + tag)
    os.makedirs(out, exist_ok=True)
    cmd = CMD + ["-Wl,-Map=" + os.path.join(out, "imu_to_dxl.map"),
                 "-o", os.path.join(out, "imu_to_dxl.elf")]
    r = subprocess.run(cmd, cwd=root, capture_output=True, text=True)
    if r.returncode != 0:
        print(r.stdout[-2000:]); print(r.stderr[-2000:])
        raise SystemExit("A(%s) 编译失败" % tag)
    assert not r.stdout.strip(), "预期零警告输出, 有: " + r.stdout[:300]
    sz = subprocess.run([SIZE, os.path.join(out, "imu_to_dxl.elf")],
                        capture_output=True, text=True)
    assert sz.returncode == 0
    elf = os.path.join(out, "imu_to_dxl.elf")
    h = hashlib.sha256(open(elf, "rb").read()).hexdigest()
    print("[%s] %s" % (tag, sz.stdout.strip().splitlines()[-1]))
    print("[%s] sha256 %s" % (tag, h[:32]))
    return h

ha = build(r"C:\imu_build", "C盘")
hb = build(r"E:\imu_build", "E盘")
print("\nC盘 == E盘 :", ha == hb)
assert ha == hb, "两盘产物不一致! 差异原因待查(是否嵌路径), 不得删源"
print("OK A/B 逐字节一致 —— imu_build 位置无关性证明成立, 可删 C:\\imu_build")
