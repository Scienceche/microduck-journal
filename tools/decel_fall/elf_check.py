# -*- coding: utf-8 -*-
"""只读: 核对一个文件是不是 AArch64 ELF (11-26 教训: 编译通过不等于链接成功, 要看二进制头)。用法: python elf_check.py <文件>"""
import hashlib
import sys
from pathlib import Path
p = Path(sys.argv[1])
b = p.read_bytes()
out = ["size=%d sha256=%s" % (len(b), hashlib.sha256(b).hexdigest()),
       "magic=%r class=%d endian=%d e_type=%d e_machine=0x%04x (%s)" % (
           b[:4], b[4], b[5], int.from_bytes(b[16:18], "little"), int.from_bytes(b[18:20], "little"),
           "AArch64" if b[18:20] == b"\xb7\x00" else "NOT aarch64"),
       "has symbol text 'standing dwell' = %s" % (b"standing dwell" in b)]
Path(r"E:\duck_work\decel_fall\elf_check.out.txt").write_text("\n".join(out), encoding="utf-8")
print("ok")
