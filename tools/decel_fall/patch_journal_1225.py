#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""补丁 (2026-12-25): 把“摇杆没反应 = 身体姿态闩锁”的结论落进记录 / README / gamepad-doctor 技能。
幂等: 每处替换先看“新串已在不在”, 在了就跳过; 不在就断言旧串恰好出现 1 次再换; 换完回读断言。
保持原文件的换行 (README 是 CRLF, SKILL.md 是 LF)。备份在 decel_fall\_journal_bak_1225\ (仓库外)。"""
import sys
from pathlib import Path

J = Path(r"E:\c1349\复刻microduck\microduck-journal")
RECORD = J / "docs" / "调试记录-2026-12-25-摇杆没反应-身体姿态闩锁.md"
README = J / "README.md"
SKILL = Path(r"E:\c1349\复刻microduck\.agents\skills\duck-gamepad-doctor\SKILL.md")


def patch(path, edits, crlf):
    """edits = [(old, new), ...]; new 里已经含有 old 的“扩展”型编辑也适用 (按 old 定位, 整段换成 new)。"""
    text = path.read_bytes().decode("utf-8")
    assert ("\r\n" in text) == crlf or path == SKILL, (path, "换行符与预期不符")
    if crlf:
        assert "\n" not in text.replace("\r\n", ""), (path, "混用换行")
    for e in edits:
        old, new = e[0], e[1]
        # marker = “已打过”的判据。默认用新串; 后一份补丁还会接着改同一行时, 要给一个两份补丁前后都在的稳定子串
        marker = e[2] if len(e) > 2 else new
        if crlf:
            old, new, marker = old.replace("\n", "\r\n"), new.replace("\n", "\r\n"), marker.replace("\n", "\r\n")
        nested = old in new            # “插入型”编辑: 新串本身包含旧串
        if marker in text:
            print("  跳过(已打过): %s | %s" % (path.name, old[:28].replace("\r\n", " ")))
            continue
        assert text.count(old) == 1, (path.name, text.count(old), old[:40])
        text = text.replace(old, new)
        assert marker in text and (nested or old not in text), (path.name, "替换后回读失败", old[:40])
        print("  已替换: %s | %s" % (path.name, old[:28].replace("\r\n", " ")))
    path.write_bytes(text.encode("utf-8"))
    back = path.read_bytes().decode("utf-8")
    for e in edits:
        old, new = e[0], e[1]
        marker = e[2] if len(e) > 2 else new
        if crlf:
            old, new, marker = old.replace("\n", "\r\n"), new.replace("\n", "\r\n"), marker.replace("\n", "\r\n")
        assert marker in back and ((old in new) or old not in back), (path.name, "落盘后回读失败")
    return len(edits)


RECORD_TEXT = """# 2026-12-25 手柄摇杆没反应（按键都正常）—— 身体姿态闩锁

> 00:30 用户报：手柄用了一阵，**推摇杆鸭子不走，其它按键都好使**。00:30–00:50 取证，全程只读，
> 没碰鸭子上的任何服务。结论：**不是手柄 / 蓝牙 / 桥，是 robotd 里的“身体姿态激活”标志卡住了**（官方原版就有的坑）。

## 一、结论

1. 按 **B** 进身体姿态模式，之后按 **Y** 切去头部模式 —— padd **只在“按 B 退出身体姿态”时**才给 robotd 发“解除”，按 Y 退出不发。
2. robotd 里这个标志**没有超时**（intents.rs:143 “Unstamped”），一直保持激活。
3. 激活期间 robotd **把速度指令强制归零、强制用站立网络**（control.rs `Sit::Up` 分支：`if body_active { c.twist = [0;3] }`，
   `|| (body_active && self.policy.has_standing())`）—— 所以推杆没用，而技能 / 坐下起身 / Start 走的是别的通道，照常好使。
4. 整机重启清掉了（robotd 重启 = 意图清零）。**下次不用重启**：摇杆回中 → 按一下 B（进身体姿态）→ 再按一下 B（退出）。

## 二、证据链

| # | 证据 | 出处 |
|---|---|---|
| 1 | 蓝牙链路健康：看门狗 `state=ok`、手柄 00:11:10 连上桥、无 `tx timeout` | `padd` / `gamesir-xboxd` / bt-watchdog journal |
| 2 | 按键都到得了 robotd：roulade 00:18:11、坐下 00:18:24、roulade 00:21:38/40、起身 00:21:43、坐下/起身 00:26:15/16、踢腿 00:26:44–46 | robotd journal + 黑匣子事件里的 journal 快照 |
| 3 | **摇杆指令也到得了 robotd**：00:26:17.78–19.31 / 19.53–21.29 / 40.15–42.33 三段，`d.cmd`（= `move.requested`，padd 发来原样存下的）幅值 0.20–0.31，50 Hz 逐帧在变（真摇杆的动态，不是别人的零星写入） | `bb_cmd_eff.py` 对 `sessions\\s7_pad_stick_1225\\late` |
| 4 | **策略实际拿到的指令也不为零**：同三段 `d.eff`（= `move.applied`，deadman 门控 + 平滑之后）0.18–0.29，没有一帧被清零 → 不是 deadman、不是 limp-fall | 同上 |
| 5 | 但这三段里 `policy` 全程 `stand`（倾角约 2°、`fallen=false`）；**对照**：当晚另外 31 段推杆（00:17:36–00:18:11 等）都是 1–3 帧内切 `walk` | `bb_cmd_runs.py --all` |
| 6 | padd 模式日志：`00:21:23 mode mode=BodyPose` → `00:21:26 mode mode=Head`（B 进、Y 出）。之后 journal 止于 00:24:01（硬断电丢尾段，见 README 待办），Head→Drive 那一行和后面的按键都没留下 | `journalctl -u padd -b -1` |
| 7 | 排除法：`eff ≠ 0` + 标签 `stand` + 未 fallen + 坐标 `Sit::Up`，按 control.rs 只剩 `body_active == true` 一条路（fallen 会标 `stand_fallen`；不驱动会标 `held`；技能标技能名） | robotd/src/control.rs:908–953 |
| 8 | 读的源码就是鸭子上的二进制：`padd/src/main.rs` sha256 `42e334cf…` = `BUILD.json` 的 `padd_source_sha256`；鸭子 `/opt/robot/feetech-ft5-r5/padd` sha256 `356ed712…` = `ELF-CHECK.json` | 本机核对 |
| 9 | 官方原版同样：参考仓库 `robotd/src/control.rs:599–603`、`padd/src/main.rs:878–881` | 参考仓库 Microduck-kissqy |

源码位置（工作副本 `E:\\duck_work\\kissqy-firmware`）：

- `padd/src/main.rs:888–900` B 键：`leaving = mode == BodyPose` → 只有这时发 `RobotPose{active:false}`。
- `padd/src/main.rs:876–883` Y 键（`attitude` 为 None 的分支）：`mode = if Head {Drive} else {Head}` —— 从 BodyPose 切到 Head，**不发解除、不置 `pose_reset_pending`**。
- `padd/src/main.rs:525–539` `PadInput::reset`（手柄重连）：`pose_reset_pending |= mode == BodyPose` —— 重连时若已不在身体姿态模式，同样不解除。
- `robotd/src/intents.rs:143` 身体姿态意图 “Unstamped”（无 deadman）；`main.rs:5009–5014` `robot.pose` 原样存。

当晚时间线（上一段开机）：23:46:33 开机 → 00:10:23 mediad（手机驾驶页）发 `robot.init` 站起 → 00:17:36–00:18:11 推杆正常走路 → 00:18:12 翻跟头 →
00:21:23 **B** → 00:21:26 **Y** → 00:21:38/40 翻跟头 ×2（坐着起翻）→ 摔 → 起身恢复 00:21:46 →（00:24:01 后 journal 丢失）→
00:26:15/16 坐下/起身 → **00:26:17–42 推杆三段不走** → 00:26:44–46 踢腿正常 → 00:26:48 摔 → 约 00:27:40 重启。
全程低压（仪表盘 7.35–7.76 V，最低舵机 6.8–7.2 V），但**电压不是判别项**：能走的 00:17–00:18 和不能走的 00:26 最低舵机电压相同（7.0–7.2 V）。

## 三、处置

- **再遇到（不用重启、不用碰服务）**：摇杆回中 → 按一下 **B**（进身体姿态；这一下摇杆别偏，偏了身体会跟着摆）→ 再按一下 **B**（退出，这时 padd 才发解除）。
- **预防**：退出身体姿态用 **B**，别用 **Y**。
- 长相类似但不是它：padd 停在头部模式（最后一条 `mode=Head`）时左摇杆只动头、鸭子不走 —— 再按 Y 回驾驶模式；这种情况黑匣子 `d.cmd` 应为 0。

## 四、修法（没做，等用户发话）

padd 的 Y 键处理里，从 `Mode::BodyPose` 切走时置 `input.pose_reset_pending = true`（循环开头 811–825 行会统一发一次 `robot.pose active=false`），
补一条单测（BodyPose → 按 Y → 断言待发解除）。要重编 padd、换二进制、`systemctl restart padd`（**只能人来做**：指令中断 = 松杆交接，鸭子要站稳、策略关着）。
可选：黑匣子 v5 帧里记下 `pose.active`（这次是靠排除法才定到它）。

## 五、教训

- “按键好使、摇杆不走” 至少两种，**先用黑匣子 `d.cmd` 分开**：11-16 那次是桥的轴映射坏了（指令到不了 / 幅值被压到死区以下，`d.cmd` 为 0 或极小）；
  这次是指令到了却被 robotd 强制归零（`d.cmd` 正常、策略恒 `stand`）。两种都别先怀疑蓝牙芯片。
- padd **不逐拍记日志**，模式切换只有 `mode` 一行；journal 一丢尾段就只剩黑匣子能说话 —— 取证顺序：黑匣子 `d.cmd`/`d.eff` → robotd journal 快照 → padd `mode` 行。

## 六、本次用的工具（都在 `E:\\duck_work\\decel_fall\\`，只读）

- `bb_pad_probe.py <事件目录> [--journal-only]`：事件 meta + 事件里带的 journal 行 + 逐 0.5 s 时间线。
- `bb_cmd_runs.py <事件目录> [--all]`：找出每一段“摇杆指令不为零”，看段内策略切没切 `walk`。
- `bb_cmd_eff.py <事件目录> [--from HH:MM:SS --to HH:MM:SS]`：`d.cmd`（请求）对 `d.eff`（实际）。
- 数据：`sessions\\s7_pad_stick_1225\\{blackbox,late,now}\\`（12-24 23:27 → 12-25 00:34 的黑匣子事件）。
"""


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    print("== 记录")
    if RECORD.exists():
        assert RECORD.read_bytes().decode("utf-8").startswith(RECORD_TEXT), "记录已存在但开头与本补丁不一致"   # §七 由 patch_journal_1225b.py 追加
        print("  已存在, 开头一致, 跳过")
    else:
        RECORD.write_bytes(RECORD_TEXT.encode("utf-8"))
        assert RECORD.read_bytes().decode("utf-8") == RECORD_TEXT
        print("  已写入 %s" % RECORD.name)

    print("== README")
    old_head1, new_head1 = "## 当前状态（2026-12-22）", "## 当前状态（2026-12-25）"
    old_head2, new_head2 = "## 待办事项（2026-12-22，每次同步时更新）", "## 待办事项（2026-12-25，每次同步时更新）"
    old_row = "（唯一不过的是电池 7.13 V，当时已提醒充电） |"
    new_row = ("（唯一不过的是电池 7.13 V，当时已提醒充电）。 **12-25 01:00 追加：查清一种新的“按键好使、摇杆不走”——身体姿态闩锁，不是蓝牙**"
               "（12-25 摇杆没反应记录）：按 B 进身体姿态后按 Y 退出，padd 不发解除，robotd 的“身体姿态激活”没有超时，期间**强制速度指令归零 + 强制站立网络**"
               "（官方原版就这样；读的 padd 源码与鸭子上的二进制哈希对得上）。证据：黑匣子 `d.cmd` / `d.eff` 0.2–0.3 而策略恒为 `stand`，"
               "当晚另外 31 段推杆都是 1–3 帧切 `walk`。**再遇到不用重启**：摇杆回中，按两下 B。修 padd（Y 退出时补发解除）还没做，见待办 |")
    old_todo = "- [ ] **手柄链路收尾（12-22 加固后，第 0–3 步已完成，见 12-22 手柄链路加固记录）**"
    new_todo = ("- [ ] **padd 修复：按 Y 退出身体姿态时不解除闩锁（12-25 摇杆没反应记录 §四）——要重编 padd + 重启 padd（用户在场、鸭子站稳、策略关）**："
                "`padd/src/main.rs` Y 处理的 `None =>` 分支里，从 `Mode::BodyPose` 切走时置 `input.pose_reset_pending = true`（循环开头会统一发一次 "
                "`robot.pose active=false`），补一条单测（BodyPose → 按 Y → 断言待发解除）；重编后更新 `BUILD.json` / `ELF-CHECK.json` 里的哈希，备份旧 padd 再替换，"
                "`systemctl restart padd` 由人来做。可选：黑匣子 v5 帧里记下 `pose.active`。临时办法已写进 duck-gamepad-doctor 技能（第四种“没反应”）\n" + old_todo)
    patch(README, [(old_head1, new_head1), (old_head2, new_head2), (old_row, new_row, "12-25 01:00 追加：查清一种新的"),
                   (old_todo, new_todo, "- [ ] **padd 修复：按 Y 退出身体姿态时不解除闩锁")], crlf=True)

    print("== 技能")
    old_h = "## 先分清三种“没反应”"
    new_h = "## 先分清四种“没反应”"
    old_r = "| padd 绑错节点（11-15 桥补丁后已根治，极少见） | `journalctl -u padd -b -g \"pad connected\" -o cat --no-pager \\| tail -1` | 驱动的必须是 `\"Xbox 360 Controller\"`。**按名字判断，不按编号** |"
    new_r = old_r + ("\n| **身体姿态闩锁卡住**（按键好使、只有摇杆不走；12-25 实证，官方 padd / robotd 自带的坑） | "
                     "`journalctl -u padd -b -g \"mode\" -o cat --no-pager \\| tail -2` → `mode=BodyPose` 后面跟 `mode=Head`（B 进身体姿态、Y 退出）；"
                     "黑匣子里 `d.cmd` / `d.eff` 不为零而 `policy` 一直是 `stand` | **不用重启**：摇杆回中 → 按一下 B（进身体姿态）→ 再按一下 B（退出）。"
                     "**退出身体姿态用 B，别用 Y** |")
    old_d = "以及 2026-12-21/22 的芯片卡死归因与看门狗 v2。"
    new_d = "以及 2026-12-21/22 的芯片卡死归因与看门狗 v2、2026-12-25 的身体姿态闩锁（摇杆不走、按键正常，不用重启）。"
    old_s = "**padd 确实绑错了才修**（padd 重启 = 指令中断 = 松杆交接，鸭子必须站稳、策略关着）:\n```bash\nsystemctl restart padd\n```\n"
    new_s = old_s + """
### 1b. 摇杆不走、按键都好使（12-25 实证：身体姿态闩锁）

**签名**: 推杆鸭子不走；技能 / 坐下起身 / Start 都正常；黑匣子里 `d.cmd`（`move.requested`）、`d.eff`（`move.applied`）不为零（0.2–0.3）而 `policy` 一直是 `stand`。
padd 日志最后两条模式是 `mode=BodyPose` → `mode=Head`（按 B 进了身体姿态、又按 Y 退出）。

**原因**: padd 只在“按 B 退出身体姿态”时给 robotd 发解除，按 Y 退出不发；robotd 里“身体姿态激活”没有超时，
激活期间**强制速度指令归零 + 强制站立网络**（官方原版就这样，`robotd/src/control.rs` 的 `Sit::Up` 分支）。

**处置（不用重启、不碰服务）**: 摇杆回中 → 按一下 B（进身体姿态；这一下摇杆别偏，偏了身体会跟着摆）→ 再按一下 B（退出）。
**预防**: 退出身体姿态用 B，别用 Y。修法见 `…/调试记录-2026-12-25-摇杆没反应-身体姿态闩锁.md` §四（没做）。

长相类似但不是它：padd 停在头部模式（最后一条 `mode=Head`）时左摇杆只动头、不走 —— 再按 Y 回驾驶模式，这时黑匣子 `d.cmd` 应为 0。
11-16 那次“摇杆几乎无效”是桥的轴映射坏了（`d.cmd` 为 0 或极小），和这次（`d.cmd` 正常、被强制归零）用 `d.cmd` 一分就开。
"""
    patch(SKILL, [(old_h, new_h), (old_r, new_r), (old_d, new_d), (old_s, new_s)], crlf=False)
    print("完成")
    return 0


if __name__ == "__main__":
    sys.exit(main())
