#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""重建 run17u 补丁的"原始版本"备份 (2026-12-14 18:09): microduck_standup_env_cfg.py 的原始备份被第二次运行覆盖了 (见 patch_run17u_dedupe.py)。

做法: 现有备份 microduck_standup_env_cfg.py.bak-run17u-20261214-180736 是"打过一次"的版本; 把那一处插入 (A3_NEW 比 A3_OLD 多出来的部分) 去掉,
  就是补丁之前的原文 → 另存为 microduck_standup_env_cfg.py.bak-run17u-20261214-180736-original.py。可重复执行 (已存在且内容相同就不动)。
回退路径 (run17u 补丁): mdp.py ← mdp.py.bak-run17u-20261214-180735; microduck_standup_env_cfg.py ← …-180736-original.py。
"""
import py_compile
import sys
from pathlib import Path

DF = Path(r"E:\duck_work\decel_fall")
sys.path.insert(0, str(DF))
import patch_run17u_env as pe  # noqa: E402

SRC = pe.CFG.with_name(pe.CFG.name + ".bak-run17u-20261214-180736")
DST = pe.CFG.with_name(pe.CFG.name + ".bak-run17u-20261214-180736-original.py")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ins = pe.A3_NEW[len(pe.A3_OLD):]
    s = SRC.read_text(encoding="utf-8")
    assert s.count(ins) == 1, ("备份里的插入应恰好一份", s.count(ins))
    for w in ("run17u", "handover_lurch", "LURCH"):            # 备份里所有与本补丁有关的文字都在这一份插入里
        assert s.count(w) == ins.count(w), (w, s.count(w), ins.count(w))
    orig = s.replace(ins, "")
    assert "handover_lurch" not in orig and "LURCH" not in orig and "run17u" not in orig and orig.count(pe.A3_OLD) == 1
    compile(orig, str(DST), "exec")
    if DST.exists():
        assert DST.read_text(encoding="utf-8") == orig, "已有的原始备份与重建结果不一致"
        print("原始备份已存在且一致: %s" % DST.name)
        return
    DST.write_text(orig, encoding="utf-8")
    py_compile.compile(str(DST), doraise=True)
    assert DST.read_text(encoding="utf-8") == orig
    print("已重建原始备份: %s (%d 行; 比打过一次的版本少 %d 行)" % (DST.name, orig.count("\n"), ins.count("\n")))


if __name__ == "__main__":
    main()
