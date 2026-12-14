#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""补丁(2026-12-14 run17n): 起身线 actor 的关节速度观测噪声支持 AR(1) 有色噪声。

改动对象: microduck_rl/src/mjlab_microduck/tasks/microduck_standup_env_cfg.py
  在 joint_vel 延迟配置之后插入一段环境变量开关 MICRODUCK_JV_NOISE="σmin,σmax,τmin,τmax"。
  不设该变量 → 代码路径与以前完全相同(仍是白噪声 ±0.25), 零影响。
证据链/为什么: 见 tasks/colored_noise.py 头注释 与 调试记录 2026-12-14 §6.5-6.7。
守则: 落盘 .py 执行; assert 替换真的发生; 备份原件; 打完 grep 复核。
"""
import shutil
import sys
from datetime import datetime
from pathlib import Path

TARGET = Path(r"E:\duck_work\microduck_rl\src\mjlab_microduck\tasks\microduck_standup_env_cfg.py")

ANCHOR = '''    cfg.observations["actor"].terms["joint_vel"].delay_min_lag = 1
    cfg.observations["actor"].terms["joint_vel"].delay_max_lag = 1
    cfg.observations["actor"].terms["joint_vel"].delay_update_period = 0
'''

INSERT = '''
    # 2026-12-14 run17n: 关节速度观测改有色噪声 (证据链见 colored_noise.py 头注释)。
    # 为什么: 真机 stand 槽静站时目标抖动 std(Δa)=0.28-0.30, 同一 ONNX 在仿真干净观测下
    # 只有 0.03 → 输入被网络放大; 有色噪声 σ≈4 rad/s·τ=150ms 是目前唯一能在仿真里复现
    # 真机松杆前栽的输入扰动 (scripts/decel_capture_gate.py: 同方差白噪声只摔 6-9%,
    # 有色 31-44%)。原白噪声 ±0.25 (std 0.14) 比真机等效噪声小一个数量级以上。
    # 真机 σ/τ 尚未实测 (黑匣子不记 velocities) → 训练时按区间随机化对冲。
    # MICRODUCK_JV_NOISE="σmin,σmax,τmin,τmax" (rad/s, s); 不设则与以前完全相同。
    _jvn = os.environ.get("MICRODUCK_JV_NOISE", "")
    if _jvn:
        from mjlab_microduck.tasks.colored_noise import Ar1NoiseCfg

        _s0, _s1, _t0, _t1 = (float(v) for v in _jvn.split(","))
        cfg.observations["actor"].terms["joint_vel"].noise = Ar1NoiseCfg(
            sigma_range=(_s0, _s1), tau_range=(_t0, _t1)
        )
        print("[mdp] run17n: actor joint_vel obs noise = AR(1) colored, sigma U(%g,%g) rad/s, tau U(%g,%g) s"
              % (_s0, _s1, _t0, _t1))
'''


def main():
    raw = TARGET.read_bytes()
    eol = b"\r\n" if b"\r\n" in raw else b"\n"
    text = raw.decode("utf-8")
    if "\r\n" in text:
        assert eol == b"\r\n"
        text = text.replace("\r\n", "\n")

    assert "MICRODUCK_JV_NOISE" not in text, "补丁已经打过(或文件里已有该开关), 拒绝重复打"
    n_anchor = text.count(ANCHOR)
    assert n_anchor == 1, "锚点应恰好出现 1 次, 实际 %d 次" % n_anchor

    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    backup = TARGET.with_suffix(TARGET.suffix + ".bak-jvnoise-" + stamp)
    shutil.copy2(TARGET, backup)
    assert backup.is_file() and backup.read_bytes() == raw, "备份失败"

    new_text = text.replace(ANCHOR, ANCHOR + INSERT)
    assert new_text != text
    assert new_text.count(ANCHOR) == 1
    # 断言: 新代码行恰好各出现一次
    for needle in ('os.environ.get("MICRODUCK_JV_NOISE", "")',
                   "cfg.observations[\"actor\"].terms[\"joint_vel\"].noise = Ar1NoiseCfg(",
                   "[mdp] run17n: actor joint_vel obs noise"):
        assert new_text.count(needle) == 1, "新代码应恰好 1 次: %r → %d" % (needle, new_text.count(needle))
    # 断言: 原白噪声行仍在(不设变量时的原路径), 且 critic 组的 joint_vel 没被碰
    assert text.count('cfg.observations["actor"].terms["joint_vel"].noise       = Unoise(n_min=-0.25, n_max=0.25)') == 1
    assert new_text.count('cfg.observations["critic"].terms["joint_vel"].noise') == text.count('cfg.observations["critic"].terms["joint_vel"].noise')
    # 行数只增不变(除插入块外逐行相同)
    old_lines, new_lines = text.split("\n"), new_text.split("\n")
    added = len(INSERT.split("\n")) - 1
    assert len(new_lines) == len(old_lines) + added, (len(old_lines), len(new_lines), added)

    TARGET.write_bytes(new_text.replace("\n", eol.decode()).encode("utf-8"))
    print("已打补丁:", TARGET)
    print("备份    :", backup)
    print("新增行数:", added, " 行尾:", repr(eol))


if __name__ == "__main__":
    sys.exit(main())
