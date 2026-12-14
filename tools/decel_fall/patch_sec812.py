#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""补丁 (2026-12-14 08:15): 给 patch_journal_sec8.py 追加 §8.12 (固件 v2: dwell + 动作闸门) + README 待做 ③ 状态更新。

打在补丁脚本上是为了不让队列的周期刷新把它冲掉 (同 patch_sec810.py)。可重复执行。
守则 §1: 落盘 .py 执行; 每个锚点 assert 恰好 1 次; 备份; py_compile; 打完 grep 复核。反斜杠一律用 chr(92) 拼。
用法: python patch_sec812.py   然后 python patch_journal_sec8.py
"""
import py_compile
import shutil
import sys
from datetime import datetime
from pathlib import Path

P = Path(r"E:\duck_work\decel_fall\patch_journal_sec8.py")
BS = chr(92)
ESC_N = BS + "n"          # 目标源码里的两个字符: 反斜杠 + n


def main():
    s = P.read_text(encoding="utf-8")
    if "SEC812" in s:
        print("已经打过, 不重复:", P)
        return
    bak = P.with_name(P.name + ".bak-sec812-" + datetime.now().strftime("%Y%m%d-%H%M%S"))
    shutil.copy2(P, bak)

    def rep(old, new):
        nonlocal s
        assert s.count(old) == 1, "锚点应恰好 1 次: %r (%d)" % (old[:50], s.count(old))
        s = s.replace(old, new)

    n_replace = s.count("SEC8 = SEC8.replace(")      # 打补丁前的次数 (原本就有 4 处, 不是 3 处 —— 08:15 首跑时把这里数错了, 断言误报)

    # ① §8.9 (7) 末句: v1 → v1 + v2
    rep("——07:55 已实现并测过，见 8.10，待真机对照。",
        "——07:55 已实现并测过（v1，见 8.10；08:05 又加了动作闸门 v2，见 8.12），待真机对照。")

    # ② §8.11 (3): "再考虑…的版本" → 已实现
    rep('再考虑"动作小于阈值才交接 + 最长兜底"的版本。',
        '就用"动作小于阈值才交接 + 最长兜底"的版本 —— 08:05 已实现（v2，见 8.12）。')

    # ③ SEC812 追加在 SEC811 之后
    anchor = ('SEC8 = SEC8.replace("<!-- SEC8-END -->", "' + ESC_N + '" + SEC811.rstrip("' + ESC_N + '") + "' + ESC_N + '<!-- SEC8-END -->")\n')
    sec812 = anchor + 'SEC812 = r"""' + SEC812_BODY + '"""\n' \
             'SEC8 = SEC8.replace("<!-- SEC8-END -->", "' + ESC_N + '" + SEC812.rstrip("' + ESC_N + '") + "' + ESC_N + '<!-- SEC8-END -->")\n'
    rep(anchor, sec812)

    # ④ README 待做 ③: 固件状态
    old = ("——固件已实现并测过（10 个单测 + 全套回归失败名单不变；aarch64 二进制 `fw_backup_20261214" + BS + "robotd_3cd1fb97_dwell`，**未上机**，见 §8.10）")
    new = ("——固件已实现并测过（v1 dwell：10 个单测；v2 dwell + 动作闸门 `ROBOTD_STANDING_DWELL_ACTION_MAX`：再 +6 个，"
           "全套回归 291 过 / 24 败 / 5 忽略、失败名单不变；aarch64 二进制 `fw_backup_20261214" + BS + "robotd_3cd1fb97_dwell`（v1）、"
           "`fw_backup_20261214" + BS + "robotd_89c8db44_dwell_gate`（v2），**未上机**，见 §8.10/§8.12）")
    rep(old, new)

    P.write_text(s, encoding="utf-8")
    py_compile.compile(str(P), doraise=True)
    c = P.read_text(encoding="utf-8")
    for key in ("SEC812", "### 8.12 ", "robotd_89c8db44_dwell_gate", "291 过 / 24 败 / 5 忽略", "ROBOTD_STANDING_DWELL_ACTION_MAX",
                "08:05 已实现（v2，见 8.12）", "再 +6 个"):
        assert key in c, key
    assert c.count("SEC8 = SEC8.replace(") == n_replace + 1, (n_replace, c.count("SEC8 = SEC8.replace("))
    print("已打补丁: %s (备份 %s)" % (P, bak.name))


SEC812_BODY = r'''### 8.12 08:00–08:12：固件 v2 = dwell + "动作闸门"（walk 自己的动作没降下来就不交，最长兜底 5 s）——已实现、已测、已交叉编译，**未上机**

**为什么加**：8.11 的统计说摔的是"大动作相位"的交接；v1 的 dwell 是固定等 N 拍，摇杆回中后第 25 拍不管 walk 的动作多大都交。
v2 多一个条件：**walk 网络最后一拍输出的腿部动作（腿部 10 个槽位 [0–4, 9–13] 的 |action| 最大值，rad）≤ 闸门值** 才交；
动作一直不降，则摇杆连续回中满 250 拍（5 s）后兜底交接（不会永远不交）。

- **配置**：环境变量 `ROBOTD_STANDING_DWELL_ACTION_MAX`（rad；不设 / 空 / 0 = 不用闸门；非法值记一条 warn 并按 0 处理）。
  **闸门只在 dwell > 0 时起作用**（dwell = 0 仍是原规则当拍即切 —— 有意的：闸门不单独改变原行为）。
  启动时 journal 那一行变成
  `standing dwell: walk keeps a centred stick this many ticks before stand takes over (0 = prototype rule); action gate: walk's largest leg action must be at or under this (0 = none)`，
  带 `standing_dwell_ticks=… standing_dwell_action_max=…`。
- **闸门值怎么定（判据先校准）**：8.11 的分箱用的是黑匣子里的"目标 − walk HOME"：<0.5 rad 的 52 次交接 0 摔、0.5–0.7 rad 的 60 次 3 摔，
  所以起点取 **0.45**。但固件闸门量的是网络原始输出 `last_action`（各网络共用的那份），它与黑匣子里的"目标"之间隔着 walk 槽的目标滤波，
  两者差多少**没有数据** —— 上机第一轮就用 v5 黑匣子对一下"交接那一拍的腿部目标幅度"，再调 0.45。
- **实现**（`robotd/src/control.rs`）：`standing_after_dwell()` 多两个入参 `action_ok / gate`；闸门关着时 `band_ticks` 继续累加（供 250 拍兜底用），
  闸门开着不会让交接早于 dwell。`LEG_ACTION_SLOTS = [0,1,2,3,4,9,10,11,12,13]`（头/嘴的槽位不参与）。
  `Controller` 加 `standing_dwell_action_max` 字段（`carry_over` 带过去，`reset` 不清设置）、`set_standing_dwell_action_max()`（非有限值 / ≤0 → 0.0）、
  `standing_dwell_action_max()`。`main.rs`：`parse_standing_dwell_action_max()`（有限且 ≥0 才认），`try_controller` 里设置并打日志。
- **改前备份（v1 状态）**：`robotd/src/control.rs.bak-gate-20261214-080702`、`main.rs.bak-gate-20261214-080702`
  （测试机 `/root/kissqy-firmware/robotd/src/*.bak-gate-20261214-080829`）。v2 的三个源文件本机与测试机 md5 一致：
  control `3c9c21a9…`、main `e1e005ea…`、`standing_dwell_tests.rs` `8b1a2d0a…`。
- **测试（测试机）**：v2 新增 6 个，**6/6 通过**。
  纯逻辑 2 个：`action_gate_holds_walk_until_its_own_output_calms`（动作大于闸门 → 继续 walk；动作降到闸门下且 dwell 已满 → 交）、
  `action_gate_does_not_shorten_the_dwell`；解析 3 个：`gate_unset_or_blank_is_no_gate_and_zero_is_no_gate`、
  `gate_takes_a_plain_non_negative_number`、`gate_rejects_what_cannot_be_meant`（`-0.5 / NaN / inf / -inf / 0.45rad / big / 1e400` 都不认）；
  真网络端到端 1 个（`--ignored`）：`an_action_gate_holds_walk_until_its_own_output_calms`
  （dwell=2、闸门=0.5；每拍把 `last_action[3]`（腿）置 2.0 → 第 1–4 拍都是 walk（前 2 拍靠 dwell、后 2 拍靠闸门）；
  换成 `last_action[6]`（头）= 2.0、腿为 0 → 当拍交 stand）。
  过滤词 `gate`：5 过 / 1 忽略，`--ignored` 1 过；过滤词 `dwell`：12 过 / 2 忽略，`--ignored` 2 过。
  全套回归 `cargo test -p robotd --bin robotd -- --test-threads=1`：**291 过 / 24 败 / 5 忽略**（v1 是 286 / 24 / 4，基线 278 / 24 / 2）；
  **24 个失败名单逐名相同**（`diff /root/fail_base.txt /root/fail_dwell2.txt` 为空）。累计新增 16 个（10 + 6），全过。
- **交叉编译**：`cargo build --locked --release -p robotd --target aarch64-unknown-linux-gnu`（增量 16.3 s，1 条弃用链接选项警告）→
  `E:\duck_work\fw_backup_20261214\robotd_89c8db44_dwell_gate`，6795952 字节，sha256
  `89c8db44d6f1134eb0ca02ae265008c597175cd6b870b55a5c847d1e8a555461`，AArch64 ELF（`decel_fall/elf_check.py`），与构建产物逐字节相同（`cmp`）；
  内含 `ROBOTD_STANDING_DWELL_ACTION_MAX` 和上面那条日志串（`grep -a -c` 各 1 处），v1 二进制里没有这个变量名（0 处）—— 两个文件确实是不同版本。
  v1 保留：`fw_backup_20261214\robotd_3cd1fb97_dwell`（6791792 字节，sha256 `3cd1fb97…`）。
- **未上机，部署必须用户在场。** 上机顺序（草案）：A = v2 二进制 + 只设 `ROBOTD_STANDING_DWELL_TICKS=25`（行为应与 v1 相同）→
  B = 再加 `ROBOTD_STANDING_DWELL_ACTION_MAX=0.45`。每轮 journal 核对两个数值，黑匣子全速率录"行驶 → 松杆"，
  看策略槽位时间线 walk×N → stand 里的 N，以及交接那一拍的腿部目标幅度。
  若 N 顶到 250，说明 walk 在零指令下动作不降、闸门形同虚设 —— 那就改思路（问题在 walk 槽零指令原地踏步，不在交接规则）。
  **回退**：删 drop-in 重启 = 新二进制的默认 = 原规则；要回旧二进制用部署前的备份。
- **如实预期**：v2 与 v1 一样只治"交接时机"，不改变 stand 槽静站时的共振；闸门值来自 60 ms 黑匣子的"目标"统计，未经真机校准。
  仿真里在役策略在这种交接下本来就不摔（8.11 (2)），所以这一项的收益**只能在真机上量**。
'''

if __name__ == "__main__":
    sys.exit(main())
