#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""cross-sysroot 的 Windows 版(cargo 上跑不了 sh 脚本里的 ar/pkg-config)。

对 kissqy-firmware/scripts/cross-sysroot.sh 的忠实移植:
  - 从 Debian trixie arm64 拉包索引, 按官方 PACKAGES 清单(显式 19 个)下载 .deb
  - .deb = ar 归档, 用 python 直接拆(data.tar.* 解到 sysroot)
  - 最后打印官方脚本同款的环境导出行
pkg-config 部分: 官方脚本用系统 pkg-config 校验; Windows 没有, 这里跳过校验,
  由 cargo build 阶段的实际编译来证明 sysroot 是否满足(PKG_CONFIG_LIBDIR 指向 sysroot)。
  但 pkg-config 本身 cargo 还是需要的 —— Windows 侧用 pkg-config-lite/巧克力装,
  或者用 vcpkg? 先检查本机是否已有 cargo 能找到的 pkg-config。
"""
import gzip
import io
import os
import shutil
import struct
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
from pathlib import Path

MIRROR = os.environ.get("DUCK_DEBIAN_MIRROR", "http://deb.debian.org/debian")
# 用清华镜像加速(鸭子 apt 一直在用的就是这个)
MIRROR = os.environ.get("DUCK_DEBIAN_MIRROR", "https://mirrors.tuna.tsinghua.edu.cn/debian")
SUITE = "trixie"
ARCH = "arm64"
TRIPLE = "aarch64-linux-gnu"
SYSROOT = Path(os.environ.get("DUCK_SYSROOT", r"E:\duck_work\duck-aarch64-sysroot"))
CACHE = SYSROOT / ".cache"

PACKAGES = """libgstreamer1.0-dev libgstreamer1.0-0
libgstreamer-plugins-base1.0-dev libgstreamer-plugins-base1.0-0
libgstreamer-plugins-bad1.0-dev libgstreamer-plugins-bad1.0-0
libgio-2.0-dev libglib2.0-dev libglib2.0-dev-bin libglib2.0-0t64
libsysprof-capture-4-dev libpcre2-dev libffi-dev liborc-0.4-dev
zlib1g-dev libmount-dev libblkid-dev libselinux1-dev libsepol-dev
libudev-dev libudev1""".split()


def deb_extract(deb_path: Path, dest: Path):
    """解 .deb(ar 格式): 全部成员里找 data.tar.*, 再解 tar 到 dest。"""
    raw = deb_path.read_bytes()
    if not raw.startswith(b"!<arch>\n"):
        raise RuntimeError("不是 ar 归档: %s" % deb_path)
    off = 8
    members = []
    while off < len(raw):
        hdr = raw[off:off + 60]
        if len(hdr) < 60:
            break
        name = hdr[0:16].decode("ascii", "replace").strip()
        size = int(hdr[48:58].decode("ascii", "replace").strip())
        body = raw[off + 60:off + 60 + size]
        members.append((name, body))
        off += 60 + size + (size & 1)  # 2字节对齐填充
    data = None
    for name, body in members:
        if name.startswith("data.tar"):
            data = (name, body)
            break
    if data is None:
        raise RuntimeError("deb 无 data.tar: %s (成员: %s)" % (deb_path, [m[0] for m in members]))
    name, body = data
    stream = io.BytesIO(body)
    if name.endswith(".xz"):
        import lzma
        stream = io.BytesIO(lzma.decompress(body))
    elif name.endswith(".gz"):
        stream = io.BytesIO(gzip.decompress(body))
    with tarfile.open(fileobj=stream, mode="r:") as tf:
        tf.extractall(dest, filter="data")


def fetch_index() -> str:
    CACHE.mkdir(parents=True, exist_ok=True)
    idx = CACHE / "Packages"
    if idx.is_file() and idx.stat().st_size > 0:
        return idx.read_text(encoding="utf-8", errors="replace")
    print("拉取 %s/%s/%s 包索引..." % (MIRROR, SUITE, ARCH))
    url = "%s/dists/%s/main/binary-%s/Packages.gz" % (MIRROR, SUITE, ARCH)
    urllib.request.urlretrieve(url, CACHE / "Packages.gz")
    text = gzip.decompress((CACHE / "Packages.gz").read_bytes()).decode("utf-8", "replace")
    idx.write_text(text, encoding="utf-8")
    return text


def main():
    SYSROOT.mkdir(parents=True, exist_ok=True)
    index = fetch_index()
    # Package: -> Filename: 映射
    want = {}
    cur = None
    for line in index.splitlines():
        if line.startswith("Package: "):
            cur = line.split(" ", 1)[1].strip()
        elif line.startswith("Filename: ") and cur in PACKAGES:
            want[cur] = line.split(" ", 1)[1].strip()
            cur = None
    missing = [p for p in PACKAGES if p not in want]
    if missing:
        print("索引里缺包(改名?):", missing)
        sys.exit(1)

    for pkg in PACKAGES:
        rel = want[pkg]
        deb = CACHE / rel.rsplit("/", 1)[-1]
        if not deb.is_file() or deb.stat().st_size == 0:
            print("下载 %s ..." % pkg)
            urllib.request.urlretrieve("%s/%s" % (MIRROR, rel), deb)
        deb_extract(deb, SYSROOT)
        print("  %s ✓" % pkg)

    print()
    print("sysroot: %s" % SYSROOT)
    print("export 环境变量(给 cargo build 用):")
    print(r'set PKG_CONFIG_SYSROOT_DIR=%s' % SYSROOT)
    print(r'set PKG_CONFIG_LIBDIR=%s\usr\lib\%s\pkgconfig;%s\usr\share\pkgconfig' % (SYSROOT, TRIPLE, SYSROOT))
    print(r'set PKG_CONFIG_ALLOW_CROSS=1')
    print(r'set RUSTFLAGS=-L %s\usr\lib\%s' % (SYSROOT, TRIPLE))


if __name__ == "__main__":
    main()
