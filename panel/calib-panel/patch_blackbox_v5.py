#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""补丁: 黑匣子 v5 —— 全速率订阅 + 同一拍去重 (2026-12-14)。在 v4 (patch_blackbox_v4.py) 之后打。

为什么: v4 补齐了观测字段, 但订阅仍是 hz=20 —— 服务端按 20ms 控制拍节流(main.rs RobotSubscribe:
  decimate = 1/hz, 到点才发), 实测落成 60ms 一帧。后果(12-14 记录 §8.2/§8.4):
  - 60ms 采样的奈奎斯特 8.33Hz: 真机静站的 6.11Hz 线无法与 10.56 / 22.78Hz 的混叠像区分;
  - 流卡住时同一拍被反复推送, 黑匣子照单全收(旧帧), 41 段"静站"里 10 段是旧帧。
改动(三处, 都是新增/改常量, 老键不动):
  ① 订阅 params.hz: 20 → 0 (协议: 0/缺省 = 不抽稀, 每个控制拍一帧 = 50Hz)
  ② HZ 常量 20 → 60: 只用于环形缓冲按帧数估长(PRE_S*HZ), 60 留余量; 事件文件约 1.3MB/个, 50 个封顶约 67MB
  ③ 帧内 d.loop 多记 ticks / last_tick_age_ms / target_hz; loop.ticks 与上一帧相同 = 同一拍被重复推送 → 丢弃不记
     (旧帧在源头去掉; 帧间 ticks 差 > 1 仍能看出流中断)
用法: python patch_blackbox_v5.py <duck_blackbox.py 路径>   (先打 v4; 鸭子离线时先在副本上验证)
守则: 落盘 .py 执行; 每处锚点 assert 恰好 1 次; 备份; py_compile; 打完 grep 复核。
"""
import py_compile
import shutil
import sys
from datetime import datetime
from pathlib import Path

EDITS = [
    # ① 订阅不抽稀
    ('''                      "params": {"hz": HZ}}) + "\\n"
''',
     '''                      "params": {"hz": 0}}) + "\\n"   # v5: 0 = 不抽稀(每个控制拍一帧); HZ 只用于环形缓冲估长
'''),
    # ② 环形缓冲估长
    ('''HZ = 20                 # 订阅帧率(服务端节流, 与中控台一致)
''',
     '''HZ = 60                 # v5: 环形缓冲按帧数估长用(PRE_S*HZ); 订阅本身不抽稀(见 state_frames), 实际 50Hz
'''),
    # ③a loop 字段
    ('''        "loop": {k: lp.get(k) for k in ("hz", "missed", "inferred", "saturated",
                                        "diff_norm_mean", "elapsed_ms_max") if k in lp} or None,
''',
     '''        "loop": {k: lp.get(k) for k in ("hz", "missed", "inferred", "saturated",
                                        "diff_norm_mean", "elapsed_ms_max",
                                        "ticks", "last_tick_age_ms", "target_hz") if k in lp} or None,   # v5: ticks 用来认出同一拍
'''),
    # ③b 同一拍重复推送 → 丢弃
    ('''        safety = f.get("safety") or {}
        g = safety.get("gravity")
        tilt = tilt_from_gravity(g)
        fallen = bool(safety.get("fallen"))
        # 顶层 move/policy(11-12 发现 movement 键不存在, 顶帧有 move/policy)
''',
     '''        # v5: 旧帧去重 —— robot.state 流卡住时会把同一拍(loop.ticks 不变)反复推送, 只记第一次。
        # 上游没有 loop.ticks 时(旧版 robotd)不去重。帧间 ticks 差 > 1 仍能在数据里看出流中断。
        _ticks = (f.get("loop") or {}).get("ticks")
        if _ticks is not None and _ticks == last_ticks:
            continue
        last_ticks = _ticks
        safety = f.get("safety") or {}
        g = safety.get("gravity")
        tilt = tilt_from_gravity(g)
        fallen = bool(safety.get("fallen"))
        # 顶层 move/policy(11-12 发现 movement 键不存在, 顶帧有 move/policy)
'''),
    ('''    rearmed = True
    evt_meta = None

    print("[blackbox] v4 record: robot.state 订阅 %dHz + %ds 环形缓冲 + 环路诊断全量观测(v4)" % (HZ, PRE_S), flush=True)
''',
     '''    rearmed = True
    evt_meta = None
    last_ticks = None      # v5: 上一帧的 loop.ticks

    print("[blackbox] v5 record: robot.state 订阅不抽稀(每个控制拍一帧) + %ds 环形缓冲 + 环路诊断全量观测(v4) + 同一拍去重(v5)" % PRE_S, flush=True)
'''),
]


def main():
    assert len(sys.argv) == 2, __doc__
    p = Path(sys.argv[1])
    s = p.read_text(encoding="utf-8")
    assert "loop_diag" in s, "先打 v4 补丁(patch_blackbox_v4.py)"
    if "v5 record" in s:
        print("已经是 v5, 不重复打:", p)
        return
    bak = p.with_name(p.name + ".bak-v5-" + datetime.now().strftime("%Y%m%d-%H%M%S"))
    shutil.copy2(p, bak)
    for old, new in EDITS:
        assert s.count(old) == 1, "锚点应恰好 1 次: %r (%d)" % (old[:50], s.count(old))
        s = s.replace(old, new)
    p.write_text(s, encoding="utf-8")
    py_compile.compile(str(p), doraise=True)
    chk = p.read_text(encoding="utf-8")
    for key in ('"params": {"hz": 0}', "HZ = 60 ", '"ticks", "last_tick_age_ms", "target_hz"', "_ticks == last_ticks", "v5 record"):
        assert key in chk, key
    print("已打 v5: %s (备份 %s)" % (p, bak.name))


if __name__ == "__main__":
    main()
