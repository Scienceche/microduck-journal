#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""队列4 补丁 (2026-12-14 11:08): 把 run17t (r17q_750 热启动 + 交接态重置池 + 增益/延迟/噪声随机化, 调试记录 §8.17 (6)) 纳入自动评测。可重复执行。

改法:
  ① RUNS 加 "r17t": 目录名点火后写在 E:\duck_work\run17t_dir.txt; 没点火时指向一个不存在的目录 (下面的判断都靠 is_dir())。
  ② ORDER: r17t 的 6 个存点排在 run17s 之后、旧存点之前; 没点火时不排 (否则队列会一直等)。
  ③ pending_r17s(): run17s 优先, 其次 run17t; 返回 (存点名, 迭代, run)。主循环插队处跟着改。
  ④ 起身两档: r17s* / r17t* 存点不管环路门过没过都量。
守则 §1: 落盘执行; 锚点 assert; 备份; py_compile; 回读 grep。打完要重启队列才生效 (探针按变体断点续跑, 最多损失一个变体)。
"""
import py_compile
import shutil
import sys
from datetime import datetime
from pathlib import Path

P = Path(r"E:\duck_work\decel_fall\queue4_eval.py")
EDITS = [
    ('''    "r17s": LOGS / "2026-12-14_09-20-28_microduck_stand",   # run17s (launch_run17s.py): r17n@500 热启动 + 交接态重置池 + 动作变化率惩罚固定
}
''', '''    "r17s": LOGS / "2026-12-14_09-20-28_microduck_stand",   # run17s (launch_run17s.py): r17n@500 热启动 + 交接态重置池 + 动作变化率惩罚固定
    # run17t (launch_run17t.py, 2026-12-14 11:08): r17q_750 热启动 + 交接态重置池 + 增益/延迟/噪声随机化 (调试记录 §8.17 (6))。
    # 目录名点火后写在 run17t_dir.txt; 没点火时指向一个不存在的目录 —— 下面所有判断都靠 is_dir()。
    "r17t": ((LOGS / (RL.parent / "run17t_dir.txt").read_text(encoding="utf-8").strip()) if (RL.parent / "run17t_dir.txt").is_file()
             else LOGS / "__run17t_not_started__"),
}
'''),
    ('''ORDER = [("r17s", 250), ("r17s", 500), ("r17s", 750), ("r17s", 1000), ("r17s", 1250), ("r17s", 1500),
''', '''# 2026-12-14 11:08: run17t 的存点排在 run17s 之后、旧存点之前; 没点火时不排 (否则队列会一直等它)。
ORDER = [("r17s", 250), ("r17s", 500), ("r17s", 750), ("r17s", 1000), ("r17s", 1250), ("r17s", 1500)] + \\
    ([("r17t", it) for it in (250, 500, 750, 1000, 1250, 1500)] if RUNS["r17t"].is_dir() else []) + [
'''),
    ('''    if stem.startswith("r17s"):
        # 2026-12-14 10:26: stand 槽的本职是起身''', '''    if stem.startswith(("r17s", "r17t")):
        # 2026-12-14 10:26: stand 槽的本职是起身'''),
    ('''def pending_r17s():
    """盘上已有、还没评完的 run17s 存点里最早的一个; 没有就 None。
    2026-12-14 09:55: run17s 是主线, 主循环每一步都先看它 —— 否则落在两轮之间的存点要等好几个小时才轮到。"""
    for it in (250, 500, 750, 1000, 1250, 1500):
        stem = "r17s_%d" % it
        if noise_done(stem) and verdict_of(stem).get("probe", {}).get("complete"):
            continue
        if (RUNS["r17s"] / ("model_%d.pt" % it)).is_file():
            return stem, it
    return None
''', '''def pending_r17s():
    """盘上已有、还没评完的 run17s / run17t 存点里最早的一个 (run17s 优先); 没有就 None。返回 (存点名, 迭代, run)。
    2026-12-14 09:55: run17s 是主线, 主循环每一步都先看它 —— 否则落在两轮之间的存点要等好几个小时才轮到。
    2026-12-14 11:08: run17t (调试记录 §8.17 (6)) 同样插队。"""
    for run in ("r17s", "r17t"):
        if not RUNS[run].is_dir():
            continue
        for it in (250, 500, 750, 1000, 1250, 1500):
            stem = "%s_%d" % (run, it)
            if noise_done(stem) and verdict_of(stem).get("probe", {}).get("complete"):
                continue
            if (RUNS[run] / ("model_%d.pt" % it)).is_file():
                return stem, it, run
    return None
'''),
    ('''            if first and first != ("r17%s_%d" % (run[-1], it), it) and PRE_TRIED.get(first[0], 0) < PRE_TRIES:
                PRE_TRIED[first[0]] = PRE_TRIED.get(first[0], 0) + 1
                log("run17s 有还没评的存点 → 先评 %s (第 %d 次插队)" % (first[0], PRE_TRIED[first[0]]))
                wait_stable(RUNS["r17s"] / ("model_%d.pt" % first[1]))
                evaluate(first[0], "r17s", first[1])
''', '''            if first and first[0] != "r17%s_%d" % (run[-1], it) and PRE_TRIED.get(first[0], 0) < PRE_TRIES:
                PRE_TRIED[first[0]] = PRE_TRIED.get(first[0], 0) + 1
                log("%s 有还没评的存点 → 先评 %s (第 %d 次插队)" % (first[2], first[0], PRE_TRIED[first[0]]))
                wait_stable(RUNS[first[2]] / ("model_%d.pt" % first[1]))
                evaluate(first[0], first[2], first[1])
'''),
]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    s = P.read_text(encoding="utf-8")
    if "run17t_dir.txt" in s:
        print("已打过, 不重复")
        return
    for old, new in EDITS:
        assert s.count(old) == 1, "锚点应恰好 1 次: %r (%d)" % (old[:60], s.count(old))
        s = s.replace(old, new)
    bak = P.with_name(P.name + ".bak-r17t-" + datetime.now().strftime("%Y%m%d-%H%M%S"))
    shutil.copy2(P, bak)
    P.write_text(s, encoding="utf-8")
    py_compile.compile(str(P), doraise=True)
    t = P.read_text(encoding="utf-8")
    for k in ('"r17t": ((', 'if RUNS["r17t"].is_dir() else [])', 'stem.startswith(("r17s", "r17t"))', 'return stem, it, run', 'evaluate(first[0], first[2], first[1])'):
        assert t.count(k) == 1, k
    assert 'first != ("r17%s_%d"' not in t
    print("已打补丁: %s (备份 %s)" % (P, bak.name))


if __name__ == "__main__":
    main()
