#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""补丁 (2026-12-14 09:05): control.rs `Sit::Up` 分支里 else 块的缩进理正 —— 纯空白改动。

背景: 旧热修 (fallen → stand 网络) 把原来的 if/else 包了一层, else 块里的内容没有跟着缩进一级, 一直留到现在;
  v1–v3 的"停稳再交"代码就长在这个块里。不改行为 (只加前导空格), 改完在测试机重跑全套 + 交叉编译, 保证"测过的源码 = 归档的二进制的源码"。
守则 §1: 落盘执行; 锚点 assert 恰好 1 次; 改前已备份 (*.bak-indent-*); 打完断言"去掉行首空白后逐行相同"。可重复执行。
"""
import shutil
import sys
from datetime import datetime
from pathlib import Path

P = Path(r"E:\duck_work\kissqy-firmware\robotd\src\control.rs")


def main():
    raw = P.read_bytes().decode("utf-8")
    crlf = "\r\n" in raw
    s = raw.replace("\r\n", "\n")
    first = "                    let in_band = self.policy.will_stand(c.twist_magnitude());\n"
    last = "                    }\n                    }\n                }\n            }\n        };\n"
    if "                        let in_band = self.policy.will_stand(c.twist_magnitude());\n" in s:
        print("已打过, 不重复")
        return
    assert s.count(first) == 1, s.count(first)
    assert s.count(last) == 1, s.count(last)
    i = s.index(first)
    j = s.index(last, i)
    block = s[i:j + len("                    }\n")]          # 到 else 块里最后一个 if/else 的收尾 "                    }\n"
    lines = block.split("\n")
    assert lines[-1] == "" and lines[-2] == "                    }", repr(lines[-2])
    new_block = "\n".join(("    " + l) if l else l for l in lines)
    s2 = s[:i] + new_block + s[j + len("                    }\n"):]
    # 自检: 去掉每行行首空白后与改前逐行相同, 行数不变
    a = [l.strip() for l in s.split("\n")]
    b = [l.strip() for l in s2.split("\n")]
    assert a == b and len(s.split("\n")) == len(s2.split("\n")), "不只是空白改动!"
    bak = P.with_name(P.name + ".bak-indent-" + datetime.now().strftime("%Y%m%d-%H%M%S"))
    shutil.copy2(P, bak)
    P.write_bytes((s2.replace("\n", "\r\n") if crlf else s2).encode("utf-8"))
    c = P.read_bytes().decode("utf-8")
    assert c.count("                        let in_band = self.policy.will_stand(c.twist_magnitude());") == 1
    print("已打补丁: %s (备份 %s; 缩进了 %d 行)" % (P, bak.name, len(lines) - 1))


if __name__ == "__main__":
    sys.exit(main())
