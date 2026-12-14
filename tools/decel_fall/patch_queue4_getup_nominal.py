#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""队列4 补丁 (2026-12-14 11:19): run17s / run17t 的存点只量"标称档"起身; "增益×2 + 延迟 12 步"那一档只留给入围存点手工量。可重复执行。

为什么: 起身电池一档 ≈ 13 分钟 (64 env × 6 批), 两档 26 分钟; run17s + run17t 共 12 个存点 = 5 小时, 全压在队列里。
  且第二档 (kp×2 + 延迟 12 步) 超出真机实测范围 (增益 ≲1.6×、延迟 ≲6 步), 在役件自己在这一档起身只有 0–8%
  (verdicts/getup_2026-12-01_00-18-11_model_750_kp2_lag12.json) —— 它是"余量", 不是"资格"。
改法: getup 调用加 --cond nominal; 日志写明"标称档"。全流程那段 (两张表都过之后的 getup) 不动。
"""
import py_compile
import shutil
import sys
from datetime import datetime
from pathlib import Path

P = Path(r"E:\duck_work\decel_fall\queue4_eval.py")
OLD = '''        sh([PY, str(DF / "stand_slot_verdict.py"), "getup", "--onnx", str(onnx), "--ckpt", str(ckpt)], lg)
        summarize(stem, onnx, ckpt, lg)
        v = verdict_of(stem)
        log("%s 起身两档 (不等环路门): %s" % (
'''
NEW = '''        # 2026-12-14 11:19: 只量标称档 (一档 13 分钟); kp×2 + 延迟 12 步那一档超出真机范围、在役件自己也只有 0–8%, 留给入围存点手工量
        sh([PY, str(DF / "stand_slot_verdict.py"), "getup", "--cond", "nominal", "--onnx", str(onnx), "--ckpt", str(ckpt)], lg)
        summarize(stem, onnx, ckpt, lg)
        v = verdict_of(stem)
        log("%s 起身 (标称档, 不等环路门): %s" % (
'''


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    s = P.read_text(encoding="utf-8")
    if "起身 (标称档, 不等环路门)" in s:
        print("已打过, 不重复")
        return
    assert s.count(OLD) == 1, s.count(OLD)
    bak = P.with_name(P.name + ".bak-getupnom-" + datetime.now().strftime("%Y%m%d-%H%M%S"))
    shutil.copy2(P, bak)
    P.write_text(s.replace(OLD, NEW), encoding="utf-8")
    py_compile.compile(str(P), doraise=True)
    t = P.read_text(encoding="utf-8")
    assert t.count('"getup", "--cond", "nominal", "--onnx"') == 1 and t.count("起身 (标称档, 不等环路门)") == 1
    print("已打补丁: %s (备份 %s)" % (P, bak.name))


if __name__ == "__main__":
    main()
