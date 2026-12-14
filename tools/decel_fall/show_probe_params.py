#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""核对环路探针每个变体实际生效的参数 (只读, CPU): decel_fall/verdicts/probe_<存点>.log 里每个变体都有 "[env] 生效参数" 一行。

为什么要查 (2026-12-14 10:25): r17s_250 的"速度观测噪声 σ2.5"单变量 摔 75%, 而"σ2.5 + 舵机 kp×1.3" 摔 0% —— 不合常理。
  翻日志发现: 同一个进程里, 带指令延迟的变体跑过之后, 后面的变体生效参数里 act_lag 仍是 (12, 12) ——
  loop_probe.build_env_over 里 `art.actuators = new` 改的是共享的机器人配置对象, 延迟覆盖泄漏给了后面的变体。
用法: python show_probe_params.py [<存点>…]   (不给就列全部 probe_*.log)
"""
import ast
import re
import sys
from pathlib import Path

VD = Path(r"E:\duck_work\decel_fall\verdicts")
PAT_ENV = re.compile(r"\[env\] 生效参数: (\{.*\})")
PAT_LINE = re.compile(r"^(.*?) (?:静站|.*?std\(Δa\)).*?(\d+s\)\s*)$")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    stems = sys.argv[1:] or sorted(p.stem[len("probe_"):] for p in VD.glob("probe_*.log"))
    for stem in stems:
        p = VD / ("probe_%s.log" % stem)
        if not p.is_file():
            print("%s: 没有 probe 日志" % stem)
            continue
        print("===== %s" % stem)
        n = 0
        for line in p.read_text(encoding="utf-8", errors="replace").split("\n"):
            m = PAT_ENV.search(line)
            if not m:
                continue
            n += 1
            try:
                eff = ast.literal_eval(m.group(1))
            except Exception:
                eff = {}
            print("  第 %2d 次建环境: kp %s  act_lag %s  q_lag %s  jv_lag %s" % (
                n, eff.get("kp"), eff.get("act_lag"), eff.get("q_lag"), eff.get("jv_lag")))


if __name__ == "__main__":
    main()
