#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""补丁 (2026-12-14 07:58): 给 patch_journal_sec8.py 追加 §8.10 (固件 standing dwell) + README 待做行状态更新。
打在补丁脚本上是为了不被队列的周期刷新冲掉 (同 patch_sec89.py)。可重复执行。
守则 §1: 落盘 .py 执行; 每处锚点 assert 恰好 1 次; 备份; py_compile; 打完 grep 复核。反斜杠一律用 chr(92) 拼。
用法: python patch_sec810.py   然后 python patch_journal_sec8.py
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
    if "SEC810" in s:
        print("已经打过, 不重复:", P)
        return
    bak = P.with_name(P.name + ".bak-sec810-" + datetime.now().strftime("%Y%m%d-%H%M%S"))
    shutil.copy2(P, bak)

    def rep(old, new):
        nonlocal s
        assert s.count(old) == 1, "锚点应恰好 1 次: %r (%d)" % (old[:50], s.count(old))
        s = s.replace(old, new)

    # ① §8.9 (7) 末句: "待实现" → "已实现, 见 8.10"
    rep("并行候选：固件\"停稳再交\"（松杆后先让 velstand 自己刹车，静止后再交给 stand 槽）——待实现，需真机对照。",
        "并行候选：固件\"停稳再交\"（松杆后先让 velstand 自己刹车，静止后再交给 stand 槽）——07:55 已实现并测过，见 8.10，待真机对照。")

    # ② 在 SEC89 之后追加 §8.10
    anchor = ('SEC8 = SEC8.replace("<!-- SEC8-END -->", "' + ESC_N + '" + SEC89.rstrip("' + ESC_N + '") + "' + ESC_N + '<!-- SEC8-END -->")\n')
    sec810 = anchor + 'SEC810 = r"""### 8.10 07:40–07:55：固件"停稳再交"（standing dwell）——已实现、已测、已交叉编译，**未上机**\n' + SEC810_BODY + '\n"""\n' \
             'SEC8 = SEC8.replace("<!-- SEC8-END -->", "' + ESC_N + '" + SEC810.rstrip("' + ESC_N + '") + "' + ESC_N + '<!-- SEC8-END -->")\n'
    rep(anchor, sec810)

    # ③ README 待做行: 固件状态
    rep("——固件待实现 ④ 走线",
        "——固件已实现并测过（10 个单测 + 全套回归失败名单不变；aarch64 二进制 `fw_backup_20261214" + BS + "robotd_3cd1fb97_dwell`，**未上机**，见 §8.10）④ 走线")

    P.write_text(s, encoding="utf-8")
    py_compile.compile(str(P), doraise=True)
    c = P.read_text(encoding="utf-8")
    for key in ("SEC810", "### 8.10 ", "robotd_3cd1fb97_dwell", "见 8.10，待真机对照"):
        assert key in c, key
    print("已打补丁: %s (备份 %s)" % (P, bak.name))


SEC810_BODY = r'''
**是什么**：`robotd/src/control.rs` 的 walk → stand 交接规则加一个可选项。默认 0 = 原规则逐拍不变（指令大小 ≤0.05 的当拍就切 stand 槽）。
设成 N > 0 时，**只有"walk → stand"这一种交接**会等：摇杆回中后 walk 网络先带着零指令跑 N 拍（velstand 自己刹车），第 N+1 拍才交给 stand 槽；
期间摇杆再动就取消并重新计数。其它进入 stand 槽的路径（使能时静置、摔倒恢复 `stand_fallen`、技能结束、起坐结束、B 键身姿模式）一律不等。

- **配置**：环境变量 `ROBOTD_STANDING_DWELL_TICKS`（50 Hz，50 = 1 s；上限 250；非法值记一条 warn 并按 0 处理）。
  启动时 journal 里有一行 `standing dwell: walk keeps a centred stick this many ticks before stand takes over (0 = prototype rule)`，带生效值。
- **为什么不只是改配置**：`[safety] limp_fall = true` 也会让零指令不再选中 stand 槽（源码注释 "Zero twist continues walking; the stand slot is
  reserved for fallen recovery"），但那等于**永远不交**，还连带打开倒地卸力。仿真里（`handover_gate_seed1.json`，在役策略，每组 32 env）：
  "全程复合体、永不切"静站 8.5 s 摔 **40.6%**（A 组 vx=0）、行驶 34–59%；"松杆后 0.5 s / 1.0 s 再切 stand 槽"都是 **0%**（D 组，vx 0.3/0.4）；
  "松杆即切" 0%（B 组）。所以取"短 dwell"，不取"永不交"。
- **实现**：`standing_after_dwell()` 纯函数（决策 + 计数）；`Controller` 加两个私有字段 `standing_dwell_ticks / stand_band_ticks` 和
  `set_standing_dwell_ticks()`（钳到 250）、`standing_dwell_ticks()`；`carry_over` 带过去，`reset` 清计数不清设置。
  `main.rs`：`parse_standing_dwell()` 读环境变量，`try_controller` 里设置并打日志。新测试模块 `robotd/src/standing_dwell_tests.rs`。
- **改前备份**：`robotd/src/control.rs.bak-dwell-20261214-074212`、`main.rs.bak-dwell-20261214-074212`
  （与测试机 `/root/kissqy-firmware/robotd/src/*.bak-dwell-20261214-074535` 同哈希：control a1f42da8…、main bb03ba93…）。
- **测试（测试机 openEuler 192.168.183.131，Rust 1.99.1，ORT 1.28；`/root/run_dwell_tests.sh`、`/root/run_full_dwell.sh`）**：
  - 新增 10 个，**10/10 通过**（`/root/dwell_tests.log`）。纯逻辑 5 个：`no_dwell_hands_over_at_once`、
    `dwell_keeps_walk_for_exactly_dwell_ticks`、`dwell_restarts_when_the_stick_moves_again`、
    `dwell_never_delays_an_entry_that_was_not_walking`、`dwell_counter_saturates_instead_of_wrapping`；环境变量解析 3 个：
    `unset_or_blank_means_off`、`a_tick_count_is_taken_as_asked`、`anything_else_is_unreadable_rather_than_guessed`；
    真网络端到端 2 个（`--ignored` 下跑）：`a_dwell_keeps_walk_on_a_centred_stick_then_hands_over_to_stand`
    （标签序列 walk×3 → stand；中途动摇杆重新计数；B 键身姿模式不等）、
    `dwell_setting_is_clamped_and_carries_over_but_a_half_served_dwell_does_not`。
  - 全套回归 `cargo test -p robotd --bin robotd -- --test-threads=1`：**286 过 / 24 败 / 4 忽略**，基线 **278 / 24 / 2**；
    **24 个失败名单逐名相同**（`diff /root/fail_base.txt /root/fail_dwell.txt` 为空，都是 11-26 已知的历史遗留）。
    多出来的 8 个通过 + 2 个忽略就是新增测试（`/root/robotd_full_dwell.log`）。
  - 本机 Windows 编不过 `duck-ipc-proto`（`libc::clock_gettime` 仅 Linux），robotd 的测试一直是在测试机上跑的；上传后逐文件核过 md5。
- **交叉编译**：`cargo build --locked --release -p robotd --target aarch64-unknown-linux-gnu`（1m14s，仅 1 条弃用链接选项警告）→
  `E:\duck_work\fw_backup_20261214\robotd_3cd1fb97_dwell`，6791792 字节，sha256
  `3cd1fb9738e9386e23128c8327e555b64adb13c87e9ca04c14c1ff3ba5f366ca`，ELF 头 e_machine=0xb7（AArch64），含 "standing dwell" 日志串
  （`decel_fall/elf_check.py`）。上一个产物另存 `E:\duck_work\robotd_prev_target_20261126_843362f8`（sha256 843362f8…，6772480 字节）。
- **未上机，部署必须用户在场。** 上机步骤（草案）：
  ① 只读基线：现役二进制哈希、`robotd.toml`、`robot.health` / `busStatus`；② 备份现役二进制；③ 放新二进制 + drop-in
  `/etc/systemd/system/robotd.service.d/standing-dwell.conf`（`[Service]` + `Environment=ROBOTD_STANDING_DWELL_TICKS=25`，即 0.5 s）；
  ④ `systemctl daemon-reload && systemctl restart robotd`，journal 里核对上面那一行与数值 25；⑤ 黑匣子全速率录"行驶 → 松杆"：
  策略槽位时间线应是 walk × 25 拍 → stand，对比摔率与抖动；⑥ 好 再试 50。
  **回退**：删 drop-in 重启 = 行为与新二进制的默认一致（原规则）；要回到旧二进制就用 ② 的备份。
- **如实预期**：dwell 期间是 walk 复合体带着零指令在跑，它在真机上零指令静站的表现**没有数据**（仿真里长期静站不稳）；
  所以先 0.5 s、场地清空、电压 ≥7.8 V。这一项治的是"把还在往前冲的鸭子交给起身策略"这个交接本身，
  不改变 stand 槽静站时的 6.11 Hz 共振 —— 那个仍靠重训候选，或等实测后再定。
'''

if __name__ == "__main__":
    sys.exit(main())
