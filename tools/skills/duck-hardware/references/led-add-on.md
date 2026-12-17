# LED / 灯带接入鸭子（SK6812 等可寻址灯珠）

> 2026-12-17 建档。来源：C1 HAT 接口清单（hat-audio.md §3 矩阵同源）+ 本地固件仓库
> 全文检索（kissqy 参考仓库 / duck_work/kissqy-firmware）+ 实测 USB 状态。
> 触发问题：SK6812/WS2812/灯珠/灯带/LED 能不能接、接哪个口、用什么线。

## 0. 快答

**HAT（C1）没有任何能驱动可寻址灯的接口。能接 = 主控侧加驱动件。**
已定稿：ESP32-C3 Super Mini 插 Radxa 的 USB 口，见 §5、§6。

## 1. 为什么 HAT 接不了

- SK6812/WS2812 族 = 单线 NRZ 协议（~800kHz，1.25µs 位时序），需要硬件时序宿主。
- Linux 上 GPIO 软翻转抖动（几十 µs）远超位时序 → "Radxa 软件直接点灯"原理上不成立。
- C1 HAT 对外接口逐个排除：J1/J2/J9 模拟音频；J13/J14 舵机 TTL（VDD_BUS=电池 8.4V）；
  J3/J11 RS485；J5–J8 Qwiic 是 3V3 软 I²C（开漏 100kHz，时序/驱动形式均不符）；
  2×20 排座被 HAT 盖住（SMD 排座，空闲 GPIO 不可达）。

## 2. 方案对比（按省事排序）

| 方案 | 做法 | 适合 | 短板 |
|---|---|---|---|
| **A. USB 灯效小板（推荐）** | Radxa USB 口插 5V MCU 小板（CH552/XIAO/Pro Micro/Super Mini），小板发灯效时序、串口收指令，USB 5V 给灯供电（≤500mA） | ≤十几颗灯珠 | 要写/烧几十行小板固件 |
| B. Qwiic + I²C 灯驱 | PCA9685/LP50xx 模块 + **普通 PWM 型 RGB 珠**（非可寻址）挂 J6/J7/J8 | 纯变色发光 | 用不上 SK6812（可寻址珠无 PWM 输入） |
| C. HAT 排座飞线 | J4 SMD 排座引脚焊出 SPI_MOSI → spidev 波形法；电池独立降压；3.3V 数据需电平匹配（AHCT125 或珠压 ~4V） | 坚持 Radxa 直驱 | 动 HAT、焊接精细、电平/供电都要处理 |

## 3. 供电与协议要点

- **单颗 RGBCW 全白 ≈ 60~100mA@5V**（5 通道全开）。灯带（几十颗）= 1~3A 量级。
- HAT +5V（AP63205，2A）主职喂 Radxa（replica BOM 原话：板上唯一的 5V 降压是给树莓派的）——别挂灯。
- 灯带供电正路：电池 8.4V（可从 J13/J14 VDD_BUS 取）→ 独立小降压（MP1584 类）→ 5V，与主控共地。
- **RGBCW 是 5 通道 40bit/灯**：WS2812 库 24bit、RGBW 库 32bit 都不对；库/固件不认 5 通道帧时
  冷暖白两路不亮或整串错色。WLED/自写时确认 SK6812-RGBCW（5-in-1）支持。
- SK6812 VDD 规格 3.5~5.3V：3.3V 低于下限（短串常能亮但属超规格，降亮度用）；
  电池 8.4V 绝对不可直供。

## 4. 官方设计现状（查证过，不是没有查）

- 官方鸭（kissqy 参考仓库）**无可寻址灯支持**：AMP2.0 版 HAT 新增的只是电源指示绿 LED+1kΩ；
  IMU 板 LED 是状态灯（`hardware/IMU-FIRMWARE.md` §LED）。固件源码全文无 ws2812/sk6812/neopixel。
- Radxa 的 USB 口当前无外设占用：`硬件资料/头部HAT板实测说明.md` §五（2026-11-26 `lsusb`
  只见 root hub）。这只说明没有设备在用，**不等于已验证主机模式**（见 §6）。
  舵机总线走 HAT 串口 `/dev/ttyS2`，非 USB 方案，USB 不冲突。

## 5. 定稿：单珠装头顶（2026-12-17，ESP32-C3 Super Mini 版）

工程落盘在 workspace 根目录 `头灯-SK6812/`（README + platformio.ini + src/main.cpp）：
- 小板：**ESP32-C3 Super Mini**（用户自有；商品页标 CH343P USB 串口、板载 WS2812 占 GPIO8）。
  藏在头部 HAT 旁（HAT 实物在头部，见《头部HAT板实测说明》），3 短线（<10cm）到头顶灯珠，无需穿颈走线。
- 接线：GP6 → DIN；5V 经 1N4148 → VDD（压到约 4.3V，使 3.3V 数据电平 ≥0.7×VDD）；共地。
- **板载 WS2812 与头灯不在同一条数据链上**（一个在 GPIO8，一个在 GP6）——不存在"级联发黑"。
  固件只发头灯这一帧 40bit，并把 GP8 拉低让板载珠保持熄灭。
- 固件：legacy RMT 直发 40bit 五通道帧，25ns/tick（T0H 300ns / T1H 700ns / 周期 1.25µs）；
  **锁 arduino-esp32 2.0.x**（3.x 移除 legacy RMT）。字节序 GRBCW 是未实测的默认猜测，
  `a`~`e` 单通道自检后校准 `chan_order[]`。
- 指令协议 / 验收清单 / 机械装法（透壳柔光 vs 开孔）见该目录 README。

## 6. 连接线与待验证项（2026-12-17）

- **线**：Radxa 与 Super Mini 两端都是 Type-C 母口，需 **USB-C 公对公数据线**。
  - 必须是数据线（带 D+/D-）。超薄 C-C 排线有纯充电版本，插上小板有电但不出串口——
    商品图看不出，下单前确认"USB2.0 / 支持数据传输"。
  - 头型：同头型（横对横 / 竖对竖）适合两板平行贴放；"横弯对竖弯"混合头型需把小板立装
    或让排线拧 90°。长度 15~30cm。
- **待验证：Radxa 的 Type-C 口是否处于 USB 主机模式**。C-C 线靠该口给小板供 VBUS。
  工作区内没有 Radxa 端口布局、也没有主机模式的记录（2026-12-17 grep 无命中）。
  - 判定：插线后 `dmesg | tail -20` 出现 `new high-speed USB device` 并枚举出串口 = 通过。
  - 不通过的备选：改用 Radxa 的 USB 3.0 Type-A 口 + A 转 C 线（Zero 3W 是否带 Type-A 口、
    头内是否够得着，以实物为准），或在设备树把 OTG 口设为 host。
- 串口设备名以实际枚举为准（`ls /dev/ttyUSB* /dev/ttyACM*`）；CH343P 版应为 ttyUSB0。
- USB 口占用：日后若上 FE-URT-2（2026-10-09 调试记录预留）需 micro hub，
  或 Super Mini 改 I²C 从机挂 HAT J6（hat_i2c_j6 实测无外设，3V3 供电），让出 USB 口。
