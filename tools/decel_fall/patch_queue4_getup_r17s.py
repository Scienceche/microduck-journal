#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""队列4 补丁 (2026-12-14 10:26): run17s 的存点不管环路门过没过, 都量起身两档。可重复执行。
为什么: stand 槽的本职是摔倒后起身; run17s 用交接态重置训练, 站得再稳、起不了身也不能上机。原来只有环路门和噪声门都过才跑起身,
  而"环路 7 变体全过"连在役件都做不到 (kp×3.2、延迟 12 步两档在役件就摔 44–98%), 结果没有一个候选量过起身。
改法: evaluate() 里, r17s* 存点在探针之后直接跑 stand_slot_verdict.py getup (两档: 标称 / kp×2 + 延迟 12) 并刷新 verdict。
"""
import py_compile
import shutil
import sys
from datetime import datetime
from pathlib import Path

P = Path(r"E:\duck_work\decel_fall\queue4_eval.py")
OLD = '''    if not (main_ok and noise_ok):
        log("%s 环路门未全过 → 不跑回放/起身; verdict=%s" % (stem, v.get("verdict")))
        return
'''
NEW = '''    if stem.startswith("r17s"):
        # 2026-12-14 10:26: stand 槽的本职是起身 —— run17s 的存点不管环路门过没过都量起身两档
        gpu_wait(stem)
        sh([PY, str(DF / "stand_slot_verdict.py"), "getup", "--onnx", str(onnx), "--ckpt", str(ckpt)], lg)
        summarize(stem, onnx, ckpt, lg)
        v = verdict_of(stem)
        log("%s 起身两档 (不等环路门): %s" % (
            stem, {k: (x.get("getup_success_pct"), x.get("stand_end_pct"), x.get("pass_")) for k, x in (v.get("getup") or {}).items()}))
    if not (main_ok and noise_ok):
        log("%s 环路门未全过 → 不跑回放/起身; verdict=%s" % (stem, v.get("verdict")))
        return
'''


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    s = P.read_text(encoding="utf-8")
    if "起身两档 (不等环路门)" in s:
        print("已打过, 不重复")
        return
    assert s.count(OLD) == 1, s.count(OLD)
    bak = P.with_name(P.name + ".bak-getup-" + datetime.now().strftime("%Y%m%d-%H%M%S"))
    shutil.copy2(P, bak)
    P.write_text(s.replace(OLD, NEW), encoding="utf-8")
    py_compile.compile(str(P), doraise=True)
    assert P.read_text(encoding="utf-8").count("起身两档 (不等环路门)") == 1
    print("已打补丁: %s (备份 %s)" % (P, bak.name))


if __name__ == "__main__":
    main()
