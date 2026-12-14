#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""补丁 2(2026-12-14 run17k): kp 随机化改用"每 env 一个标量"的采样函数。

原 mdp.randomize_delayed_actuator_gains 对 14 个关节各采一个因子再取均值 —— 为 ±15% 窄范围设计;
范围一宽, 均值分布就缩成"中点 ± 范围/13"的窄带((0.8,3.0) → 1.9±0.17), 两端采不到。
换 actuator_gain_dr.randomize_kp_scalar_per_env(接口一致)。只在设了 MICRODUCK_KP_RANGE 时替换模块属性。
守则: 落盘 .py 执行; assert; 备份; grep。
"""
import shutil
import sys
from datetime import datetime
from pathlib import Path

TARGET = Path(r"E:\duck_work\microduck_rl\src\mjlab_microduck\tasks\microduck_standup_env_cfg.py")
OLD = '    print("[mdp] run17k: actuator kp randomization ON, range=%s (kd unchanged)" % (KP_RANDOMIZATION_RANGE,))\n'
NEW = (
    '    # 原函数对 14 个关节各采一个因子再取均值 —— 为 ±15% 窄范围设计; 范围一宽, 均值分布就缩成\n'
    '    # "中点 ± 范围/13"的窄带((0.8,3.0) → 1.9±0.17), 两端采不到。换成"每 env 一个标量", 让范围真正均匀覆盖。\n'
    '    import mjlab_microduck.tasks.actuator_gain_dr as _gain_dr\n'
    '    microduck_mdp.randomize_delayed_actuator_gains = _gain_dr.randomize_kp_scalar_per_env\n'
    '    print("[mdp] run17k: actuator kp randomization ON (per-env scalar), range=%s (kd unchanged)" % (KP_RANDOMIZATION_RANGE,))\n'
)


def main():
    raw = TARGET.read_bytes()
    crlf = b"\r\n" in raw
    text = raw.decode("utf-8").replace("\r\n", "\n")
    assert text.count(OLD) == 1, "锚点应恰好 1 次, 实际 %d" % text.count(OLD)
    assert "actuator_gain_dr" not in text, "补丁 2 已打过"
    assert 'from mjlab_microduck.tasks import mdp as microduck_mdp' in text
    new = text.replace(OLD, NEW)
    assert new.count("microduck_mdp.randomize_delayed_actuator_gains = _gain_dr.randomize_kp_scalar_per_env") == 1
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    backup = TARGET.with_suffix(TARGET.suffix + ".bak-kpdr2-" + stamp)
    shutil.copy2(TARGET, backup)
    assert backup.read_bytes() == raw
    TARGET.write_bytes((new.replace("\n", "\r\n") if crlf else new).encode("utf-8"))
    print("已打补丁2:", TARGET, "备份:", backup)


if __name__ == "__main__":
    sys.exit(main())
