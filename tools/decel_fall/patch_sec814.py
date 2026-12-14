#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""补丁 (2026-12-14 09:00): 给 patch_journal_sec8.py 追加 §8.14 (固件 v3: 躯干倾角闸门) + README 待做清单整行重写。可重复执行。
守则 §1: 落盘执行; 锚点 assert; 备份; py_compile; 打完 grep 复核。反斜杠: 目标源码里 r"" 块内要的是单个反斜杠, 这里全部用原始字符串写。
用法: python patch_sec814.py   然后 python patch_journal_sec8.py
"""
import py_compile
import shutil
import sys
from datetime import datetime
from pathlib import Path

P = Path(r"E:\duck_work\decel_fall\patch_journal_sec8.py")
BS = chr(92)
ESC_N = BS + "n"


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    s = P.read_text(encoding="utf-8")
    if "SEC814" in s:
        print("已经打过, 不重复")
        return
    bak = P.with_name(P.name + ".bak-sec814-" + datetime.now().strftime("%Y%m%d-%H%M%S"))
    shutil.copy2(P, bak)

    def rep(old, new):
        nonlocal s
        assert s.count(old) == 1, "锚点应恰好 1 次: %r (%d)" % (old[:50], s.count(old))
        s = s.replace(old, new)

    # §8.13 一处措辞 (中位数是 8 次一起算的)
    rep("摔的 8 次逐条：7 次交接帧前倾 1.6–5.1°（中位 4.1°），另 1 次是侧倾 9.5°；",
        "摔的 8 次逐条：7 次交接帧前倾 1.6–5.1°，另 1 次是侧倾 9.5°（8 次的前倾中位 4.1°）；")

    # §8.14
    anchor = ('SEC8 = SEC8.replace("<!-- SEC8-END -->", "' + ESC_N + '" + SEC813.rstrip("' + ESC_N + '") + "' + ESC_N + '<!-- SEC8-END -->")\n')
    rep(anchor, anchor + 'SEC814 = r"""' + SEC814_BODY.rstrip("\n") + '\n"""\n'
        'SEC8 = SEC8.replace("<!-- SEC8-END -->", "' + ESC_N + '" + SEC814.rstrip("' + ESC_N + '") + "' + ESC_N + '<!-- SEC8-END -->")\n')

    # README: 步态/站立行补 v3; 待做清单整行重写 (放在最后, 覆盖前面那次 replace_line)
    wr = 'R.write_text("' + ESC_N + '".join(lines), encoding="utf-8")\nprint("README patched")\n'
    rep(wr, 'replace_sub(\n    "| 步态/站立（kissqy 自训模型） |",\n    "（v1/v2 已编译未上机，见 §8.10/§8.12）",\n'
        '    "（v1/v2/v3 已编译未上机，见 §8.10/§8.12/§8.14）",\n    optional=True)\n' + TODO_SRC + wr)

    P.write_text(s, encoding="utf-8")
    py_compile.compile(str(P), doraise=True)
    c = P.read_text(encoding="utf-8")
    for key in ("SEC814", "### 8.14 ", "robotd_5b6a0589_dwell_gate_lean", "ROBOTD_STANDING_DWELL_TILT_DEG", "296 过 / 24 败 / 6 忽略",
                "翻转 ≤ 1/8", "（v1/v2/v3 已编译未上机"):
        assert key in c, key
    assert c.count("SEC8 = SEC8.replace(") == 7, c.count("SEC8 = SEC8.replace(")
    print("已打补丁: %s (备份 %s)" % (P, bak.name))


SEC814_BODY = r'''### 8.14 08:40–08:50：固件 v3 = dwell + 动作闸门 + 躯干倾角闸门——已实现、已测、已交叉编译，**未上机**

**是什么**：在 v2 的基础上，"walk → stand"交接再等一个条件：**躯干两个方向的倾角（前倾 = asin(gx)、侧倾 = asin(gy)）都不超过设定度数**。
依据是 8.13 (1)：松杆那一拍前倾 ≥3° 的 16 次摔 6 次（38%），3° 以内的 88 次摔 2 次；"前倾 ≤3° 且侧倾 ≤3°"能挡掉 8 次摔里的 7 次。
和动作闸门一样，只在 dwell > 0 时起作用；最长等到摇杆连续回中满 250 拍（5 s）兜底交接。

- **配置**：环境变量 `ROBOTD_STANDING_DWELL_TILT_DEG`（度；不设 / 空 / 0 = 不用；非法值记一条 warn 并按 0 处理）。
  三个变量一起出现在启动日志那一行里（`standing_dwell_ticks=… standing_dwell_action_max=… standing_dwell_tilt_deg=…`）。
- **实现**（`robotd/src/control.rs`）：纯函数 `trunk_upright(gravity, max_deg)`（重力不是单位方向量 / 非有限值 → 不算站直，宁可多等）；
  `walk_is_calm(action_max, last_leg_absmax, gravity, tilt_deg)` 把"动作闸门 且 倾角闸门"合成一个结论交给 `standing_after_dwell`
  （它的 `action_ok` 参数改名 `calm`，逻辑不变）；`Controller` 加 `standing_dwell_tilt_deg` 字段、`set_standing_dwell_tilt_deg()`、
  `standing_dwell_tilt_deg()`，`carry_over` 带过去。`main.rs`：`STANDING_DWELL_TILT_DEG_ENV`、`parse_standing_dwell_tilt_deg()`、设置、日志。
  另：把 `Sit::Up` 分支里 else 块的缩进理正（旧热修留下的，纯空白；`patch_fw_indent.py` 自检"去掉行首空白后逐行相同"），
  并改掉函数文档里引用的旧统计（"150 次里摔的都在 0.5 rad 以上"是线序错误的版本）。补丁 `patch_fw_lean_gate.py`、`patch_fw_indent.py`。
- **改前备份**（v2 状态）：`control.rs.bak-lean-20261214-084131`、`main.rs.bak-lean-…`、`standing_dwell_tests.rs.bak-lean-…`；
  缩进前 `control.rs.bak-indent-20261214-084731`。测试机同份：`*.bak-lean-20261214-084316`、`*.bak-indent-20261214-084739`。
  v3 三个源文件本机与测试机 md5 一致：control `5dca4d3b…`、main `42eac6ae…`、`standing_dwell_tests.rs` `1e9f3018…`。
- **测试（测试机，最终源码）**：v3 新增 6 个，**6/6 通过**。
  纯逻辑 2 个：`trunk_upright_measures_both_leans`（前 / 后 / 侧倾、NaN、零向量）、`lean_and_action_gates_each_hold_the_handover`；
  解析 3 个：`lean_gate_unset_or_blank…`、`lean_gate_takes_a_plain_non_negative_number_of_degrees`、`lean_gate_rejects_what_cannot_be_meant`；
  真网络端到端 1 个（`--ignored`）：`a_lean_gate_holds_walk_while_the_trunk_leans`（前倾 5° > 闸门 3° → 第 1–4 拍都是 walk；回正 → 当拍交 stand）。
  原 setter / carry_over 端到端测试补了倾角闸门的断言。
  过滤词 `lean`：5 过 / 1 忽略，`--ignored` 1 过；`dwell --ignored` 2 过；`gate --ignored` 2 过。
  全套回归：**296 过 / 24 败 / 6 忽略**（v2 是 291 / 24 / 5，基线 278 / 24 / 2）；**24 个失败名单逐名相同**
  （`diff /root/fail_base.txt /root/fail_dwell3.txt` 为空；日志 `decel_fall/fw_v3_vm2.log`）。累计新增 22 个（10 + 6 + 6），全过。
- **交叉编译**：17 s，1 条弃用链接选项警告 → `E:\duck_work\fw_backup_20261214\robotd_5b6a0589_dwell_gate_lean`，6794448 字节，sha256
  `5b6a058945e5e8c8cd3dba970406b6a1cef16995585fbd26eb4e67eea1299166`，AArch64 ELF，与构建产物逐字节相同；
  内含三个环境变量名和新的日志串；v2 二进制里没有 `ROBOTD_STANDING_DWELL_TILT_DEG`（0 处）。v1、v2 两个文件保留。
- **未上机，部署必须用户在场。** 上机顺序（草案，替换 8.12 的那套）：
  A = v3 二进制 + `ROBOTD_STANDING_DWELL_TICKS=25`（与原规则只差 0.5 s）→ B = 再加 `ROBOTD_STANDING_DWELL_TILT_DEG=3` →
  C = 再加 `ROBOTD_STANDING_DWELL_ACTION_MAX=0.45`。每个条件 ≥ 60 次松杆（含高速松杆），
  用 `handover_feats.py --from <上机时间> --tag <条件>` 出同一口径的摔率表，与基线 8/104 比。
  journal 核对三个数值；黑匣子全速率看 walk×N → stand 里的 N，以及交接那一拍的前倾和腿动作。
  **要盯的风险**：① walk 网络带零指令时会不会原地踏步、站不直 —— 若 N 总是顶到 250，说明闸门形同虚设；
  ② 闸门期间前倾会不会继续变大（walk 也接不住）—— 那就不是交接规则的问题。
  **回退**：删 drop-in 重启 = 新二进制的默认 = 原规则；要回旧二进制用部署前的备份。
- **如实预期**：v3 仍是"交接时机"的修正，不改变 stand 槽静站的共振，也不改变网络对前倾输入的翻转倾向（8.13 (2)(3)）——
  它保证的是尽量不把"正在前倾"的鸭子交给 stand 槽。仿真里"松杆后 0.5 / 1.0 s 再切 → 0% 摔"是 32 env 的佐证，不是证明。
'''

TODO_SRC = r'''replace_line(
    "  - 待做：① ",
    r"  - 待做：① **固件“停稳再交”上机对照（主解法）**：v3 二进制 `fw_backup_20261214\robotd_5b6a0589_dwell_gate_lean`（v1/v2 保留），**未上机，部署必须用户在场**；"
    r"A = `ROBOTD_STANDING_DWELL_TICKS=25` → B = 再加 `ROBOTD_STANDING_DWELL_TILT_DEG=3` → C = 再加 `ROBOTD_STANDING_DWELL_ACTION_MAX=0.45`，"
    r"每个条件 ≥ 60 次松杆（含高速），`handover_feats.py --from <上机时间> --tag <条件>` 出同口径摔率表，与基线 8/104 比（§8.14）"
    r" ② 鸭子开机后按 12-14 记录 §7.6/§8.8/§8.9/§8.13 实测，**优先全速率录一次高速松杆**（黑匣子 v4 + v5：`中控页面/calib-panel/patch_blackbox_v5.py`："
    r"订阅 hz=0 不抽稀、记 `loop.ticks`、同一拍去重；本机副本已验证，未上机）——量真实的关节速度观测、陀螺/重力振动、`applied_target_filters`/缩放/电压适配配置、"
    r"舵机 RAM 50 实际 P；单关节阶跃标定 ③ **重训（降为背景的裕度改进）**：队列 4 继续自动评 run17q / run17r 存点（`decel_fall\q4.log`）；"
    r"仿真门 = 环路 7 变体 + 白噪声 4 变体 链摔 ≤5%/接手 ≤10%、回放 ≤15%、起身两档 ≥70%；**另加一道真机输入门**："
    r"`handover_openloop_cand.py` 在 8 次真机摔的交接输入上翻转 ≤ 1/8（在役件 8/8，现有候选 4–8/8）。"
    r"要让模型自己接得住，待做“交接态重置池（前倾 + 迈步中 + 带速度）+ 从第 0 拍起的动作变化率惩罚”（§8.13 (5)）"
    r" ④ 走线：真机稳定，暂不动 ⑤ `acceptance_pipeline.py` 是走线专用，StandUp 存点用 `decel_fall\stand_slot_verdict.py`")
'''

if __name__ == "__main__":
    main()
