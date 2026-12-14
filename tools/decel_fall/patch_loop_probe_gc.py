#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""loop_probe.py 小补丁 (2026-12-14 17:53): 每个变体跑完后 gc.collect() + empty_cache(), 并把显存余量打进日志。可重复执行。

为什么: 12:44 起几乎每个存点的第一次探针都在第 10 个变体 (σ2.5 + kp×2.0) 建环境时报
  "Warp CUDA error 2: out of memory" → RuntimeError: Failed to allocate 353894400 bytes on device 'cuda:0'
  (证据: verdicts/probe__diag_r17t_1499.fail-175023.log, 17:50 用 r17t_1499 的副本从头复现, 9 个变体完成后出事)。
  队列只能等 90 s 重试 (重试是新进程, 剩 4 个变体, 显存够 → 过), 每个存点多花约 4.5 分钟。结果文件没被污染 (出事的变体没写盘)。
原因: cg.run / chatter 结尾只有 del + torch.cuda.empty_cache(); 环境对象 (env ↔ 各 manager ↔ scene) 之间是循环引用,
  不 gc.collect() 不会释放 → 同一进程里前面变体的显存越积越多, 到建 576 个 env 的那一份数组时不够。
改法: gate() 每片跑完、chatter() 结尾各加 gc.collect() (empty_cache 原有); gate() 里再打一行 [mem] (torch 已保留 / 显存空闲)。
守则 §1: 落盘执行; 锚点 assert; 备份; py_compile; 回读 grep。队列每次探针都是新起子进程, 下一个存点起生效。
"""
import py_compile
import shutil
import sys
from datetime import datetime
from pathlib import Path

P = Path(r"E:\duck_work\decel_fall\loop_probe.py")
EDITS = [
    ("import copy\nimport dataclasses\nimport json\n",
     "import copy\nimport dataclasses\nimport gc  # 2026-12-14 17:53: 每个变体跑完彻底放掉上一个环境 (循环引用, 光 del 不释放)\nimport json\n"),
    ("            boost_n = [a + b for a, b in zip(boost_n, boost_i)]\n    total = sub * split\n",
     "            boost_n = [a + b for a, b in zip(boost_n, boost_i)]\n"
     "        # 2026-12-14 17:53: 每跑完一片就回收。已发生: 同一进程里连跑到第 10 个变体时建环境报 Warp CUDA error 2: out of memory\n"
     "        # (verdicts/probe__diag_r17t_1499.fail-175023.log)。cg.run 结尾只有 del + empty_cache, 循环引用不 gc 不释放。\n"
     "        gc.collect()\n"
     "        torch.cuda.empty_cache()\n"
     "        _free, _tot = torch.cuda.mem_get_info()\n"
     "        print(\"      [mem] 第 %d 片跑完: torch 已保留 %.0f MB, 显存空闲 %.0f / %.0f MB\" % (\n"
     "            part + 1, torch.cuda.memory_reserved() / 2**20, _free / 2**20, _tot / 2**20), flush=True)\n"
     "    total = sub * split\n"),
    ("    del env, bench\n    torch.cuda.empty_cache()\n",
     "    del env, bench\n    gc.collect()            # 2026-12-14 17:53: 同上, 循环引用要 gc 才放\n    torch.cuda.empty_cache()\n"),
]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    s = P.read_text(encoding="utf-8")
    for old, new in EDITS:                       # 每条: 旧串在 → 待打; 旧串不在且新串在 → 已打过; 都不在 → 锚点坏了
        assert (old in s) or (new in s), "锚点找不到: %r" % old[:40]
    todo = [(o, n) for o, n in EDITS if o in s]
    if not todo:
        print("已打过, 不重复")
        return
    for old, new in todo:
        assert s.count(old) == 1, ("锚点应恰好一次", old[:40], s.count(old))
        s = s.replace(old, new, 1)
    for _o, n in EDITS:
        assert s.count(n) == 1, ("补丁后应恰好一次", n[:50], s.count(n))
    bak = P.with_name(P.name + ".bak-gc-" + datetime.now().strftime("%Y%m%d-%H%M%S"))
    shutil.copy2(P, bak)
    P.write_text(s, encoding="utf-8")
    py_compile.compile(str(P), doraise=True)
    t = P.read_text(encoding="utf-8")
    assert t.count("gc.collect()") == 2 and t.count("[mem]") == 1 and t.count("import gc") == 1
    assert t.index("import gc") < t.index("gc.collect()") < t.index("total = sub * split")
    print("已打补丁: %s (备份 %s; %d 处)" % (P, bak.name, len(todo)))


if __name__ == "__main__":
    main()
