#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""补丁(2026-12-14 run17k): 起身线舵机位置环增益随机化的环境变量开关。

改动对象: microduck_rl/src/mjlab_microduck/tasks/microduck_standup_env_cfg.py
  在 KP/KD 随机化范围常量之后插入: MICRODUCK_KP_RANGE="kmin,kmax"(相对 kp_fw 的倍率) →
  打开 ENABLE_KP_RANDOMIZATION 并改范围。不设该变量 → 与以前完全相同(kp DR 关)。
为什么(证据链见 调试记录 2026-12-14 第七节): 环路探针显示在役 stand 策略是高增益位置反馈
  (踝 ∂a/∂q≈-3.2, 每拍把自身上一拍输出反向 20-27%), 闭环在舵机等效增益 ≈2× 训练模型时开始
  振荡(静站目标抖动 0.10-0.17 ≈ 真机 0.15-0.21), ≈3.2× 时抖动 0.7-0.9 ≈ 真机减速摔实测 0.85。
  训练 BAM(kp_fw=5.0, STS3215 固件模型套 HD1910 参数)来自社区辨识、本机未标定; 原训练 kp DR 是关的。
守则: 落盘 .py 执行; assert 替换真的发生; 备份; grep 复核。
"""
import shutil
import sys
from datetime import datetime
from pathlib import Path

TARGET = Path(r"E:\duck_work\microduck_rl\src\mjlab_microduck\tasks\microduck_standup_env_cfg.py")
ANCHOR = "KD_RANDOMIZATION_RANGE              = (0.9, 1.1)      # unused (kd DR off)\n"
INSERT = '''
# 2026-12-14 run17k: 舵机位置环增益随机化开关 (证据链: decel_fall/loop_probe.py, 调试记录 §7)。
# 为什么: 在役 stand 策略是高增益位置反馈(踝 ∂a/∂q≈-3.2, 每拍把自身上一拍输出反向 20-27%),
# 其闭环在舵机等效增益 ≈2× 训练模型时开始振荡(仿真静站目标抖动 0.10-0.17 ≈ 真机 0.15-0.21),
# ≈3.2× 时抖动 0.7-0.9 ≈ 真机减速摔实测(中位 0.85)。训练 BAM(kp_fw=5.0, STS3215 固件模型套
# HD1910 参数)来自社区辨识、本机未标定, 且真机静站关节角波动是仿真基准的 7 倍。
# 原训练 kp DR 是关的 → 策略无从学会"别依赖高内环增益"。
# MICRODUCK_KP_RANGE="kmin,kmax" (相对 kp_fw 的倍率, 每 env 每回合均匀采); 不设则与以前相同。
_kpr = os.environ.get("MICRODUCK_KP_RANGE", "")
if _kpr:
    ENABLE_KP_RANDOMIZATION = True
    KP_RANDOMIZATION_RANGE = tuple(float(v) for v in _kpr.split(","))
    print("[mdp] run17k: actuator kp randomization ON, range=%s (kd unchanged)" % (KP_RANDOMIZATION_RANGE,))
'''


def main():
    raw = TARGET.read_bytes()
    crlf = b"\r\n" in raw
    text = raw.decode("utf-8").replace("\r\n", "\n")
    assert "MICRODUCK_KP_RANGE" not in text, "补丁已打过, 拒绝重复"
    assert text.count(ANCHOR) == 1, "锚点应恰好 1 次, 实际 %d" % text.count(ANCHOR)
    # 前提: 这两个名字确实是模块级开关(事件注册处读它们)
    assert text.count("ENABLE_KP_RANDOMIZATION or ENABLE_KD_RANDOMIZATION") == 1
    assert text.count("kp_range = KP_RANDOMIZATION_RANGE if ENABLE_KP_RANDOMIZATION else (1.0, 1.0)") == 1
    import re
    assert re.search(r"^ENABLE_KP_RANDOMIZATION\s+=\s+False", text, re.M), "kp DR 当前应为关(默认行为)"
    assert re.search(r"^KD_RANDOMIZATION_RANGE\s+=\s+\(0\.9,\s*1\.1\)", text, re.M)
    assert text.index("KD_RANDOMIZATION_RANGE") < text.index("def make_microduck_standup_env_cfg"), "开关段必须在函数定义之前"

    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    backup = TARGET.with_suffix(TARGET.suffix + ".bak-kpdr-" + stamp)
    shutil.copy2(TARGET, backup)
    assert backup.read_bytes() == raw, "备份失败"

    new = text.replace(ANCHOR, ANCHOR + INSERT)
    for needle in ('os.environ.get("MICRODUCK_KP_RANGE", "")', "ENABLE_KP_RANDOMIZATION = True",
                   "[mdp] run17k: actuator kp randomization ON"):
        assert new.count(needle) == 1, "新代码应恰好 1 次: %r → %d" % (needle, new.count(needle))
    assert len(new.split("\n")) == len(text.split("\n")) + len(INSERT.split("\n")) - 1
    TARGET.write_bytes((new.replace("\n", "\r\n") if crlf else new).encode("utf-8"))
    print("已打补丁:", TARGET)
    print("备份    :", backup)


if __name__ == "__main__":
    sys.exit(main())
