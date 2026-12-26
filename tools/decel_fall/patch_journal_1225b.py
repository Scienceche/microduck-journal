#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""补丁 (2026-12-25, 第二份): 同晚 00:38 的蓝牙芯片卡死 (现状) 补进 12-25 记录 §七 / README / gamepad-doctor 技能。
幂等规则同 patch_journal_1225.py。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from patch_journal_1225 import RECORD, README, SKILL, patch  # noqa: E402

SEC7 = """
## 七、同晚第二件事：00:38 蓝牙芯片卡死（01:00 时的现状，和闩锁无关）

重启后手柄 00:27:54 回连，闲置 10 分钟后 00:37:54 断开 → 芯片卡死（12-21/22 记录里那个病），到 01:00 没恢复：

| 时间 | 证据 | 出处 |
|---|---|---|
| 00:27:54 | `GameSir Xbox bridge active: /dev/input/event5 -> Xbox 360 Controller` | gamesir-xboxd |
| 00:37:54–55 | `GameSir disconnected; waiting for it to return` → 1 秒后 `hci0: Opcode 0x0c1a failed: -110`、`command 0x0c1a tx timeout`（本次开机共 11 条） | gamesir-xboxd / 内核 |
| 00:38:15 | 看门狗：`L2 FAILED 1 in a row: no answer in 5s (wedge signature)` | bt-watchdog |
| 00:39:05 | 看门狗自动软试：`soft recovery #1: systemctl restart aic-bluetooth.service` | bt-watchdog |
| 00:40:05–35 | `systemctl rc=124 TIMEOUT`；`aic-bluetooth.service: State 'stop-sigterm' timed out. Killing process 1216 (hciattach) with signal SIGKILL`；随后 `Started` | bt-watchdog / systemd |
| 00:40:39 | `hci0: Opcode 0x1003 failed: -110`（HCI Reset 都没回）→ `hciconfig`: hci0 `DOWN`；`hcitool`: `Invalid device: Network is down`；`bluetoothctl show`: `No default controller available` | 内核 / hciconfig / hcitool |
| 00:41:11 起 | 看门狗告警 `[bt-noauto] controller not answering (rc=1 Invalid device: Network is down) but this is not the wedge shape`，之后每 20 秒 `L2 FAILED n in a row`；01:00 `/run/bt-watchdog.state`：`state=failing`、`fails_in_a_row=36`、`reattachs_this_boot=1` | bt-watchdog |

要点：① 这是 12-22 加固后**第一次实测**——看门狗 21 秒认出卡死、自动软试了一次，但**软试没救回来**（12-22 那三次软试后 HCI 至少恢复应答，
这次连 HCI Reset 都超时，hci0 掉成 DOWN）；② 看门狗把软试后的状态判成 “not the wedge shape”、不再动手（`[bt-noauto]`）——
**别被这句话带偏，一样是芯片卡死**，看门狗这句判型要改（已记进 README 待办）；③ 中控台 `/api/status` 此时仍报 `pad: connected`（已知误报）；
④ 处置不变：**只能断电重启，由用户来做**（01:00 时策略关着 `policy=false`、仪表盘 7.30 V —— 是断电的好时机，顺便充电）。
"""

OLD_ROW_TAIL = "修 padd（Y 退出时补发解除）还没做，见待办 |"
NEW_ROW_TAIL = ("修 padd（Y 退出时补发解除）还没做，见待办。 **同晚 00:38 蓝牙芯片卡死（01:00 时的现状）**：重启后手柄 00:27:54 回连、"
                "闲置 10 分钟断开即卡死；看门狗 21 秒认出 `wedge signature` 并自动软试一次，**软试失败**（`aic-bluetooth.service` 停 90 秒被 SIGKILL、"
                "HCI Reset `-110`、hci0 掉成 `DOWN`），之后看门狗改报 `not the wedge shape` / `[bt-noauto]` 不再动手 —— 一样只能断电重启（12-25 记录 §七） |")
OLD_TODO1 = "**这条 12-22 没验证，鸭子没电关机了**）"       # 首次运行断言拦下: 漏了加粗标记 (README 没被写坏, 断言在落盘之前)
NEW_TODO1 = (OLD_TODO1 + "；**12-25 实测（12-25 摇杆没反应记录 §七）**：加固后手柄能连能开（00:11:10、00:27:54 两次回连，遥控正常），"
             "芯片卡死照旧复发（闲置断开后 1 秒），看门狗 21 秒认出并软试一次但**没救回来**（hci0 掉成 DOWN，比 12-22 那三次更糟）；"
             "看门狗对软试后的状态报 `not the wedge shape`、不再动手 —— 这句判型要改（软试后 hci0 DOWN + `No default controller available` 也算卡死终态，"
             "只需告警“断电重启”）；中控台 `pad: connected` 照旧误报")
OLD_SK = "一直持续到重启；手柄能否回连未验证。不行就断电重启。软试前先 `touch /run/bt-watchdog.paused`，免得看门狗同时动手。\n"
NEW_SK = OLD_SK + """   **12-25 实测变体**：手柄闲置断开（00:37:54）→ 1 秒后 `0x0c1a` 超时 → 看门狗 21 秒认出 `wedge signature`、自动软试一次：
   `aic-bluetooth.service` 停不下来（90 秒超时、SIGKILL `hciattach`），重挂后 `HCI Reset (0x1003) failed: -110`，**hci0 掉成 `DOWN`**
   （原始 HCI 读报 `Invalid device: Network is down`、`bluetoothctl show` 报 `No default controller available`）。之后看门狗的告警文字变成
   “not the wedge shape … no automatic action”（`[bt-noauto]`）—— **别被这句话带偏：一样是芯片卡死**，处置不变（断电重启）。
   中控台 `/api/status` 此时仍显示 `pad: connected`（已知误报）。
"""


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    print("== 记录 §七")
    t = RECORD.read_bytes().decode("utf-8")
    if "## 七、同晚第二件事" in t:
        assert t.endswith(SEC7), "§七 已存在但结尾不一致"
        print("  已存在, 跳过")
    else:
        assert t.endswith("\n") and "## 六、本次用的工具" in t
        RECORD.write_bytes((t + SEC7).encode("utf-8"))
        assert RECORD.read_bytes().decode("utf-8").endswith(SEC7)
        print("  已追加")
    print("== README")
    patch(README, [(OLD_ROW_TAIL, NEW_ROW_TAIL, "同晚 00:38 蓝牙芯片卡死（01:00 时的现状）"),
                   (OLD_TODO1, NEW_TODO1, "12-25 实测（12-25 摇杆没反应记录 §七）")], crlf=True)
    print("== 技能")
    patch(SKILL, [(OLD_SK, NEW_SK, "**12-25 实测变体**：手柄闲置断开")], crlf=False)
    print("完成")
    return 0


if __name__ == "__main__":
    sys.exit(main())
