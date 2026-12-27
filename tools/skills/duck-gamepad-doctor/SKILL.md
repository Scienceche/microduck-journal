---
name: duck-gamepad-doctor
description: 鸭子手柄（GameSir T4n Lite / GameSir-Nova Lite）蓝牙配对、输入绑定、开机竞态、AIC8800 蓝牙卡死急救专家。当用户报告手柄连不上、配对失败、按了没反应、padd 不响应、蓝牙芯片卡死、HID 无数据时使用。含 2026-11-15 六小时实战全部经验，以及 2026-12-21/22 的芯片卡死归因与看门狗 v2、2026-12-25 的身体姿态闩锁（摇杆不走、按键正常，不用重启）。
---

# 鸭子手柄急救专家

> 基于 2026-11-15 六小时实战（从"手柄无效"到"完整链路恢复"）；**2026-12-22 按 12-21 手柄服务体检的结论修订**
> （节点编号判断、芯片卡死的识别与恢复、看门狗现状）。
> 硬件: Radxa Zero 3W + AIC8800 蓝牙 + GameSir-Nova Lite
> 关键文档: `microduck-journal/docs/调试记录-2026-11-15-蓝牙手柄.md`、`…/调试记录-2026-12-21-手柄服务体检.md`、
> `…/调试记录-2026-12-22-手柄链路加固.md`（第 0–3 步的证据、回退路径、实验结论）

## 先分清四种“没反应”

| 是哪一种 | 一条命令判出来 | 处置 |
|---|---|---|
| 手柄休眠（正常） | `bluetoothctl info 99:16:56:C3:54:4F \| grep Connected` → `Connected: no` | 闲置约 10 分钟自动休眠。短按 HOME 唤醒，自己回连（12-21 实测 34 秒） |
| **芯片卡死**（服务级故障，最常见） | `timeout 5 hcitool -i hci0 cmd 0x04 0x0001 </dev/null \| grep -c "HCI Event"` → `0` | 见“芯片卡死”一节：**只能断电重启** |
| padd 绑错节点（11-15 桥补丁后已根治，极少见） | `journalctl -u padd -b -g "pad connected" -o cat --no-pager \| tail -1` | 驱动的必须是 `"Xbox 360 Controller"`。**按名字判断，不按编号** |
| **身体姿态闩锁卡住**（按键好使、只有摇杆不走；12-25 实证，官方 padd / robotd 自带的坑） | `journalctl -u padd -b -g "mode" -o cat --no-pager \| tail -2` → `mode=BodyPose` 后面跟 `mode=Head`（B 进身体姿态、Y 退出）；黑匣子里 `d.cmd` / `d.eff` 不为零而 `policy` 一直是 `stand` | **不用重启**：摇杆回中 → 按一下 B（进身体姿态）→ 再按一下 B（退出）。**退出身体姿态用 B，别用 Y** |

**别信这些“活着”的假象**（12-21 芯片卡死时它们全都是正常的）：`systemctl is-active` 全 active、`hciconfig hci0` 的
`UP RUNNING`（内核标志位）、`bluetoothctl show / info`（bluetoothd 的缓存）、中控台手柄卡
（读 `bluetoothctl devices Connected`，适配器没了时会**误报 connected**，12-22 实测）。
反过来，**`btmgmt` 也不能当“坏了”的判据**：12-22 对照实验，干净开机的健康栈上 `btmgmt info / version / commands`
也全部 6 秒无输出（停掉 pad-reconnect、btd 后一样），芯片卡死时它反而秒回。脚本里别裸调它（pad-reconnect v2 开机
就卡死在 `btmgmt bondable on`）。

## 快速诊断流程

### 1. 手柄按了没反应

```bash
# ① 芯片活不活（唯一的真判据：原始 HCI 读，5 秒内有回包才是活的）
timeout 5 hcitool -i hci0 cmd 0x04 0x0001 </dev/null | grep -c "HCI Event"     # 1=活 0=卡死
cat /run/bt-watchdog.state                                                     # 看门狗的状态 / 重挂次数
journalctl -k -b --no-pager | grep -c 'tx timeout'                             # 本次开机的命令超时行数

# ② padd 在驱动哪个设备（按名字）
journalctl -u padd -b -g "pad connected" -o cat --no-pager | tail -1            # pad connected — driving pad="Xbox 360 Controller"
PADD_PID=$(systemctl show padd -p MainPID --value)
ls -la /proc/$PADD_PID/fd | grep input
for e in /sys/class/input/event*; do echo "$e: $(cat $e/device/name)"; done     # 节点号 → 设备名（名字在 device/name 下）
```

**正确**: padd 日志最后一行是 `driving pad="Xbox 360 Controller"`；它打开的节点名是 `Xbox 360 Controller (GameSir Nova 2 Lite)`。
**错误**: 日志显示 padd 驱动的是 `GameSir-Nova Lite`（原始节点）。

⚠️ **节点编号每次开机都会变，不要按编号判断。** 12-21 那次开机虚拟 Xbox 就是 `event4`（物理手柄连上时是 event5 /
event6）；11-15 那天虚拟节点是 `event6`。旧文档写的“应看到 event6、只看到 event4 就是错的”已过期——照它做会在链路
正常时去重启 padd。11-15 的桥补丁让虚拟节点在桥启动时就建好（padd 之后才启动），这个竞态已经根治；12-21 实测 padd
开机后 0 次重启照常工作。

**padd 确实绑错了才修**（padd 重启 = 指令中断 = 松杆交接，鸭子必须站稳、策略关着）:
```bash
systemctl restart padd
```

### 1b. 摇杆不走、按键都好使（12-25 实证：身体姿态闩锁）

**签名**: 推杆鸭子不走；技能 / 坐下起身 / Start 都正常；黑匣子里 `d.cmd`（`move.requested`）、`d.eff`（`move.applied`）不为零（0.2–0.3）而 `policy` 一直是 `stand`。
padd 日志最后两条模式是 `mode=BodyPose` → `mode=Head`（按 B 进了身体姿态、又按 Y 退出）。

**原因**: padd 只在“按 B 退出身体姿态”时给 robotd 发解除，按 Y 退出不发；robotd 里“身体姿态激活”没有超时，
激活期间**强制速度指令归零 + 强制站立网络**（官方原版就这样，`robotd/src/control.rs` 的 `Sit::Up` 分支）。

**处置（不用重启、不碰服务）**: 摇杆回中 → 按一下 B（进身体姿态；这一下摇杆别偏，偏了身体会跟着摆）→ 再按一下 B（退出）。
**预防**: 退出身体姿态用 B，别用 Y。修法见 `…/调试记录-2026-12-25-摇杆没反应-身体姿态闩锁.md` §四（没做）。

长相类似但不是它：padd 停在头部模式（最后一条 `mode=Head`）时左摇杆只动头、不走 —— 再按 Y 回驾驶模式，这时黑匣子 `d.cmd` 应为 0。
11-16 那次“摇杆几乎无效”是桥的轴映射坏了（`d.cmd` 为 0 或极小），和这次（`d.cmd` 正常、被强制归零）用 `d.cmd` 一分就开。

### 2. 芯片卡死（手柄断开后再也连不上）

**签名**: 手柄断开后几秒内，内核出现 `hci0: command 0x0c1a tx timeout` / `Opcode 0x0c1a failed: -110`
（随后往往是 `0x0408`、`0x2041`、裸的 `command tx timeout`），同时上面的原始 HCI 读 5 秒无回包。

**多常见**: 桥日志里手柄中途断开 17 次，10 次之后同一分钟内开始超时（11-06 起，12-21 统计，是下限）。

**当前恢复步骤（准确说法，12-21/22 验证）**:
1. **唯一验证过的恢复 = 断电重启**，由用户来做（鸭子若正站着开策略，先坐好/卸力）。重启后开手柄 / 短按 HOME 即可连回。
2. **不要**手动跑 `/usr/local/bin/bt-reset.sh`：裸 `hciattach`（守则禁用）；12-22 已去掉 `bt-watchdog.sh` 里的 reboot 分支。
3. **不要** `systemctl restart bluetooth`：12-22 实测它会连带重启 `aic-bluetooth.service`（unit 的 `Requires=`），hci0 掉成 `DOWN`。
4. 可以“软试”一次: `systemctl restart aic-bluetooth.service`（`/usr/bin/aic-bluetooth` = `hciattach -r` 硬件复位 + 重挂）。
   12-22 三次实测：之后原始 HCI 恢复应答、bluetoothd 重新看到适配器，**但栈是半好的**——btd 的 GATT 注册成功、
   也进了 serving，只有 BLE 广播注册被拒（btd 每 5 秒报 `BLE bring-up failed`，内核 `Opcode 0x2036 failed: -16`），
   一直持续到重启；手柄能否回连未验证。不行就断电重启。软试前先 `touch /run/bt-watchdog.paused`，免得看门狗同时动手。
   **12-25 实测变体**：手柄闲置断开（00:37:54）→ 1 秒后 `0x0c1a` 超时 → 看门狗 21 秒认出 `wedge signature`、自动软试一次：
   `aic-bluetooth.service` 停不下来（90 秒超时、SIGKILL `hciattach`），重挂后 `HCI Reset (0x1003) failed: -110`，**hci0 掉成 `DOWN`**
   （原始 HCI 读报 `Invalid device: Network is down`、`bluetoothctl show` 报 `No default controller available`）。之后看门狗的告警文字变成
   “not the wedge shape … no automatic action”（`[bt-noauto]`）—— **别被这句话带偏：一样是芯片卡死**，处置不变（断电重启）。
   中控台 `/api/status` 此时仍显示 `pad: connected`（已知误报）。
5. 历史上 rfkill 弹跳、重载 `hci_uart` / `aic8800_btlpm`、冷重启都没救回来的那晚（11-08）也有过——芯片卡死没有必成的软恢复。

### 3. 配对失败 → 交互式会话配对

**三要素**（缺一不可）:
1. `hcitool scan` 发现设备（bluetoothctl scan 看不到经典蓝牙！）
2. `hcitool cc <MAC>` 先建 ACL（让设备进入 bluetoothctl 数据库）
3. **交互式 bluetoothctl 会话**（agent NoInputNoOutput + pair 同进程）

**配对网页**: `http://192.168.31.96:8086`（鸭子端 bt-pair-page 服务）

**手动配对脚本**: 鸭子 `/opt/duck-calib/bt_pair_proper.py`

**手机 App 的认证 PIN（btd，与手柄配对无关）**: 本机没跑 configd、也没有 `robotctl` —— 是自建 `configd-pin-stub.service`（`/opt/duck/ota/configd_pin_stub.py`）在 `/run/configd.sock` 上应答 btd 的 `system.pairingPin`，**每次请求现读 `/etc/robot/pairing-pin`**。
换 PIN = 原子改写该文件（0600 root:root 保留），**立即生效、不用重启任何服务**；换完连 socket 问一次验证应答（新旧值都不打印）。
已配对的手柄不受影响（配对走链路密钥，PIN 只有手机 App 认证用）。2026-12-27 实测，出处：12-25 录音记录 §10.5。

## 绝对禁止的操作

| 操作 | 后果 |
|---|---|
| 任何自动 / 代理发起的 `reboot` | **鸭子若正开着策略站着，重启 = 卸力摔倒**。看门狗 v2 永不 reboot；代理也不许 |
| 自动 `systemctl restart padd` / `gamesir-xboxd` | 指令中断 = 松杆交接（有摔车风险）；只有确认 padd 绑错、且鸭子站稳策略关时由人来做 |
| `systemctl restart bluetooth` | 连带重启 aic-bluetooth，hci0 掉成 `DOWN` 直到重启（12-22 实测） |
| `/usr/local/bin/bt-reset.sh` | 裸 `hciattach`，UART 状态脏，SDP/L2CAP 持续失败 |
| `bluetoothctl remove <MAC>` 删有效配对 | AIC8800 可能永远无法重新认证 |
| `Privacy = device` 写入 main.conf | 部分板子加密失败、适配器崩溃 |
| 手柄恢复出厂（A+B+X+Y+HOME）| MAC 漂移 + bond 槽位残留 + 模式混乱 |
| `hciattach` 手动重启（不带 -r） | UART 状态脏，SDP/L2CAP 持续失败 |
| 脚本里裸调 `btmgmt`，或拿它的输出当健康判据 | 12-22 实测它在健康栈上也会挂住（见上），芯片卡死时反而秒回；pad-reconnect v2 开机因此卡死 |

## 看门狗现状（2026-12-22 起）

| 服务 | 做什么 | 不做什么 |
|---|---|---|
| `bt-watchdog` = `/root/bt_watchdog.py` v2（`/etc/systemd/system/bt-watchdog.service`） | 每 20 秒原始 HCI 读探活；连续 3 次无应答（且适配器仍 powered、没被 rfkill 手动关）→ `systemctl restart aic-bluetooth.service` 重挂一次，之后每 45 轮再试，每次开机最多 3 次；其余只告警（`journalctl -t bt-watchdog`、状态文件 `/run/bt-watchdog.state`）。状态值：`ok` / `boot-grace` / `failing` / `dead`（芯片不应答）/ `degraded-bluez` / `degraded-ble`（重挂后的半好状态）/ `paused` | reboot、重启 bluetooth / padd / gamesir-xboxd、rfkill 弹跳、裸 hciattach |
| `pad-reconnect` = `/usr/local/bin/pad_reconnect.sh` v3 | 等 hci0 出现再进循环；手柄断开后寻呼最多 3 次 | 适配器断电循环、重启 padd / gamesir-xboxd |

调试: `touch /run/bt-watchdog.paused` 让它只观察；演练判定链（不动真芯片）:
`BTW_PROBE_HCI=hci9 BTW_DRYRUN=1 BTW_INTERVAL=3 BTW_GRACE=1 BTW_FAILS=2 BTW_SPACING=1 BTW_MAX=2 BTW_STATE=/run/bt-watchdog.test.state python3 /root/bt_watchdog.py`

回退: `/root/bt_watchdog.py.bak-1110-20261222`（11-10 原件，自带未加闸门的 T3 reboot，**别直接恢复运行**）、
`/root/bt_watchdog.py.bak-v2-20261222`（换成 v2 之前那份）、`bt-watchdog.service.bak-shell-20261222`（指向已去掉 reboot 的 shell 版）、
`/usr/local/bin/bt-watchdog.sh.bak-noreboot-20261222`（原始 shell 版，含 reboot）、`/usr/local/bin/pad_reconnect.sh.bak-v2-20261222`。
（`.bak-v2-l4btmgmt-…`、`.bak-v2-l4b-…` 是 v2 当晚的两个中间版本，判据有误，不用。）

**对看门狗的正确预期**：能发现、能软试、失败告警；**不能自愈**——软复位在这块板上没有一次成功记录，最终恢复靠断电重启。

## AIC8800 已知怪癖

1. **MAC 地址漂移**: 同一手柄可能以 C3:54:4F / C4:54:4F / C8:54:4F 出现
   - C3:54:4F = 正常 Android 模式（经典蓝牙）
   - C4:54:4F = Pro Controller 模式（BLE，恢复出厂后）
   - C8:54:4F = OTA 模式（BLE，配对残留）
2. **bluetoothctl scan 不拾取经典蓝牙设备** → 用 `hcitool scan`
3. **假死窗口**: 偶发 `ACL packet for unknown handle`
4. **bond 槽位**: GameSir 只有一个 → 先配手机再删才能释放
5. **手柄断开后约六成概率芯片卡死**（HCI 命令无应答，见上）；分水岭没查出来，USB 蓝牙 dongle 在 README 待办里

## 输入链路架构

```
物理手柄(GameSir-Nova Lite)
  → 蓝牙 HID → /dev/input/eventN，设备名 "GameSir-Nova Lite"（另有 "…Consumer Control" 节点；被桥独占）
  → gamesir-xboxd 桥 → /dev/input/eventM，设备名 "Xbox 360 Controller (GameSir Nova 2 Lite)"（/devices/virtual/…）
  → padd → /run/robotd.sock → robotd
```

**关键**: padd 必须驱动**名字是 "Xbox 360 Controller" 的那个虚拟节点**，不是名字是 "GameSir-Nova Lite" 的物理节点。
N / M 每次开机都不一样。

## 桥补丁（虚拟节点持久化）

位置: 鸭子 `/root/patch_gamesir_persistent_uinput.py`
备份: `/usr/local/sbin/gamesir-xboxd.bak-persistent-20261115`

效果: 虚拟 Xbox 节点在桥启动时创建、进程存活期间不销毁。
OTA 覆盖桥后需重跑补丁脚本。

## 蓝牙配置（当前生效）

| 文件 | 设置 | 值 |
|---|---|---|
| /etc/bluetooth/input.conf | UserspaceHID | **false**（内核 hidp 路径）|
| /etc/bluetooth/input.conf | ClassicBondedOnly | **false**（允许无加密 HID）|
| /etc/bluetooth/main.conf | AlwaysPairable | **true** |
| /etc/udev/rules.d/99-aic8800-uart.rules | ttyS 电源 | **on**（防休眠死锁）|

## 服务清单

| 服务 | 功能 | 状态 |
|---|---|---|
| bt-pair-page (:8086) | 配对网页 | 开机自启 |
| bt-watchdog | 原始 HCI 探活 + 重挂软试 + 告警（v2，永不 reboot） | 开机自启 |
| pad-reconnect | 等 hci0 → 监测断连 → 寻呼（v3） | 开机自启 |
| gamesir-xboxd (修补版) | 物理手柄 → 虚拟 Xbox 桥 | 开机自启 |
| padd | 虚拟 Xbox → robotd 控制 | 开机自启 |
