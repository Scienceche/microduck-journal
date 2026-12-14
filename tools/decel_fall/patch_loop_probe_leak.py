#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""环路探针补丁 (2026-12-14 10:24): 修 build_env_over 里"指令延迟覆盖泄漏给后面变体"的错, 并把落盘核对升级成断言。可重复执行。

现象 (show_probe_params.py / verdicts/probe_r17s_250.log): 同一进程里带 act_lag 的变体跑过之后, 后面没显式设延迟的变体, 建环境时
  生效参数里 act_lag 仍是 (12, 12)。r17s_250 的"速度观测噪声 σ2.5"因此摔 75%, 而新一轮进程里最先跑的"σ2.5 + kp×1.3"摔 0%。
原因: `art.actuators = new` 改的是 cfg.scene.entities["robot"].articulation —— 它是各次建环境共用的机器人配置对象 (模块级常量
  MICRODUCK_ALLCOLLISIONS_BACKLASH_ROBOT_CFG 那条链上的), 于是延迟被一直带着。kp 是建好环境后写进执行器实例的, 不泄漏。
后果: 13 变体一次跑的候选, 噪声维 6 行里有 5 行 (除"σ2.5 + 延迟常数 12") 实际都多带了 12 步指令延迟; 单独起进程跑噪声维的参照件
  (在役件、r17n_500), 白噪声 3 行是干净的, 两行有色噪声带延迟。"在役件 0% vs 候选 45–75%"不是同一条件下的对比 → 噪声维全部作废重测。
改法: ① cfg 在任何覆盖之前 deepcopy 一份 (所有覆盖只动这一份); ② 建完环境后断言 生效 act_lag == 请求值 (没请求 = 训练默认 (3, 6)), kp 同。
守则 §1: 落盘执行; 锚点 assert 恰好 1 次; 备份; py_compile; 打完 grep 复核。验证: verify_probe_leak.py。
"""
import py_compile
import shutil
import sys
from datetime import datetime
from pathlib import Path

P = Path(r"E:\duck_work\decel_fall\loop_probe.py")
EDITS = [
    ("import dataclasses\nimport json\n", "import copy\nimport dataclasses\nimport json\n"),
    ('''STEM = ["deployed"]
''', '''STEM = ["deployed"]
DEFAULT_ACT_LAG = (3, 6)   # 训练默认的执行器动作延迟 (物理步); 2026-12-14 10:24 起 build_env_over 拿它断言"没请求延迟的变体不能带延迟"
'''),
    ('''    cfg = vb.make_backlash_variant(cfg, vb.MICRODUCK_ALLCOLLISIONS_BACKLASH_ROBOT_CFG)
    cfg.scene.num_envs = num_envs
''', '''    cfg = vb.make_backlash_variant(cfg, vb.MICRODUCK_ALLCOLLISIONS_BACKLASH_ROBOT_CFG)
    # 2026-12-14 10:24: 下面的覆盖一律只动这一份拷贝。原来的写法里 `art.actuators = new` 改到的是各次建环境共用的机器人配置对象,
    # 带指令延迟的变体跑过之后, 同一进程里后面的变体都继承了 (12, 12) 的延迟 —— 候选的"噪声维"因此全是在多带 12 步延迟下测的。
    cfg = copy.deepcopy(cfg)
    cfg.scene.num_envs = num_envs
'''),
    ('''    return env, eff
''', '''    # 落盘核对升级成断言: 生效参数必须就是请求的 (没请求 = 训练默认)。已发生一次静默泄漏, 不能再靠人眼看日志。
    want_lag = tuple(int(v) for v in act_lag) if act_lag is not None else DEFAULT_ACT_LAG
    assert tuple(eff["act_lag"]) == want_lag, "执行器延迟没按请求生效: 要 %s, 实际 %s (%s)" % (want_lag, eff["act_lag"], eff)
    if kp is not None:
        assert abs(float(eff["kp"]) - float(kp)) < 1e-5, "舵机增益没按请求生效: 要 %s, 实际 %s" % (kp, eff)
    return env, eff
'''),
]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    s = P.read_text(encoding="utf-8")
    if "DEFAULT_ACT_LAG" in s:
        print("已打过, 不重复")
        return
    for old, new in EDITS:
        assert s.count(old) == 1, "锚点应恰好 1 次: %r (%d)" % (old[:50], s.count(old))
        s = s.replace(old, new)
    bak = P.with_name(P.name + ".bak-leak-" + datetime.now().strftime("%Y%m%d-%H%M%S"))
    shutil.copy2(P, bak)
    P.write_text(s, encoding="utf-8")
    py_compile.compile(str(P), doraise=True)
    t = P.read_text(encoding="utf-8")
    for k in ("import copy", "DEFAULT_ACT_LAG = (3, 6)", "cfg = copy.deepcopy(cfg)", 'assert tuple(eff["act_lag"]) == want_lag'):
        assert k in t, k
    print("已打补丁: %s (备份 %s)" % (P, bak.name))


if __name__ == "__main__":
    main()
