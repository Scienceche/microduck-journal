#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""patch_journal_sec8.py 小修 (2026-12-14 18:28): §8.20 (3) 轨迹那一句的"判摔率"改成与下面全量筛选表同一批数 (screen_base), 免得正文和表对不上; (6) 的目标区间写准。可重复执行。

两次同种子运行 (handover_tilt_trace_base.log 与 screen_base) 的判摔率差 1–2 个 env (GPU 非确定性), 正文以表里那一次为准并注明。
"""
import py_compile
import shutil
import sys
from datetime import datetime
from pathlib import Path

P = Path(r"E:\duck_work\decel_fall\patch_journal_sec8.py")
EDITS = [
    ("交接后最大倾角 >45° 的比例：在役件 9.4%（判摔 2.3%）、r17q_750 47.3%（判摔 0.4%）、r17t_750 48.8%（0%）、r17t_1250 19.1%（0%）、r17t_1499 29.7%（0.4%）、run17s_1499 3.1%（0.8%）。",
     "交接后最大倾角 >45° 的比例：在役件 9.4%（判摔 1.6%）、r17q_750 47.3%（0.4%）、r17t_750 48.8%（0.8%）、r17t_1250 19.1%（0.0%）、r17t_1499 29.7%（0.4%）、run17s_1499 3.1%（0.0%）"
     "（同种子跑两次会差 1–2 个 env，这里与下面的表是同一次）。"),
    ("目标 ≤ run17s（3–9%）", "目标 ≤ run17s（2.7–9.4%）"),
]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    s = P.read_text(encoding="utf-8")
    todo = [(o, n) for o, n in EDITS if o in s]
    for _o, n in EDITS:
        assert n in s or (_o, n) in todo, "锚点找不到: %r" % n[:30]
    if not todo:
        print("已打过, 不重复")
        return
    for old, new in todo:
        assert s.count(old) == 1, (old[:30], s.count(old))
        s = s.replace(old, new)
    bak = P.with_name(P.name + ".bak-sec820fix-" + datetime.now().strftime("%Y%m%d-%H%M%S"))
    shutil.copy2(P, bak)
    P.write_text(s, encoding="utf-8")
    py_compile.compile(str(P), doraise=True)
    t = P.read_text(encoding="utf-8")
    assert all(t.count(n) == 1 for _o, n in EDITS)
    print("已打补丁: %s (备份 %s; %d 处)" % (P, bak.name, len(todo)))


if __name__ == "__main__":
    main()
