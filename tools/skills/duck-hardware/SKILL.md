---
name: duck-hardware
description: 鸭子硬件资料索引 + HAT 板速查。当用户提到 HAT 板、电路板、麦克风/咪头、喇叭/扬声器、录音/放音/音频、声卡、codec（TLV320/AIC3104）、功放（PAM8406）、J1/J2/J9/Wago 端子、HAT 版本（A1/B1/C1/D1）、BMI088、LSM6DSV16X、IMU 板/imu_to_servo/imu_to_dxl/imu_to_ttl/STM32G031、VL53L5CX/ToF、LED/灯珠/灯带/WS2812/SK6812/点灯、banana_pcb、dxl_hub、接线/接口/"能不能接/接哪个口"、Gerber/打样/BOM/原理图/PCB/KiCad，或任何要查硬件图纸、器件身份、物理位置的问题时使用。先查本 skill 已固化的结论，禁止重新下载调研已查过的事实。
---

# 鸭子硬件速查（duck-hardware）

> 2026-12-17 建档。本 skill 固化的是"查证过的事实"（有文件/实测出处），不是记忆——
> 引用时给用户指出证据文件。没查过的新问题按第 5 节的工具链自己查，查完**把结论补进本 skill**。

## 0. 高频快查（直接引用，勿重新调研）

| 问题 | 答案 |
|---|---|
| **HAT 是哪一版？** | **C1，批次 ASE01187-C1**（Wago 按压端子、BMI088）。不是 D1！证据见第 2 节 |
| **外接麦克风接哪？** | **只有 J2 / J9**（三个 2 位 Wago 端子中空着的两个）。**J1 是喇叭（功放输出），接咪会烧** |
| **J2/J9 脚定义？** | pin1=GND，pin2=信号+偏置（C1 上 10k 上拉到 +5V，专为两线驻极体设计） |
| **软件开哪路？** | 通路对应：板载咪=`Mic3R`，J9=`Line1R`，J2=`Line1L`。官方 amixer 命令在 `references/hat-audio.md` §6；**复刻机没有 mixer**，用 `mic_route.sh on` 写寄存器（12-18 实测 J2=左、J9=右；板载 MEMS 无输出），见 §10 |
| **HAT 板载 IMU？** | BMI088（0x19/0x68 应答，贴了但软件不用）——**不是在用的那块 IMU 板** |
| **在用的 IMU 板是哪块？** | 躯干上的 **imu_to_dxl** = OSHWhub `imu_to_servo` 团购打样版（2026-11-16 用户确认主力板）：克隆 STM32G031F8P6 + LSM6DSV16X + SN74LVC2G241，飞特协议总线从机 **ID 200 @1Mbps**。⚠️ 板上**现在跑的是官方 FT6 IMU 固件**（11-19 读身份字实证；刷入时间 journal 无记录）；`make g031-dxl` 是 10 月的自研固件线。身份/判型/已知坑/踩坑时间线 → `references/imu-board.md`；首板排查/刷固件 → `imu-board-doctor` skill |
| **LED/灯珠（SK6812/WS2812）接哪？** | **HAT 无任何灯接口**；需主控侧加驱动件，推荐 USB 小板方案 → 读 `references/led-add-on.md` |
| **I²C 总线？** | `/dev/i2c-10`（hat_i2c_main）：0x18 codec / 0x19+0x68 BMI088 / 0x29 ToF / 0x50 无应答(EEPROM DNP 正常) |
| **录音有杂音 / 开头“噗”？** | 拆风扇后底噪仍是 −40 dBFS（宽带 + 2 kHz 单音，随开机变频率）；**J2 比 J9 吵 14 dB、舵机带电时有尖脉冲（J2 拾电干扰），而喇叭放的是 J2**；开头“噗”= 开机后第一次录音的 ADC 上电瞬变（+10775 码）。12-25 起录音台 v4 录完自动降噪（信噪比 9.7 → 36 dB）。见 `references/hat-audio.md` §11 |

**头号教训**：对实物下结论前必须核对图纸版本。本地更新的 KiCad 工程是 D1，
实物是 C1——曾发生"拿 D1 图纸误判 C1 实物、把好板判坏"（详见
`硬件资料/头部HAT板实测说明.md` 第一节）。音频偏置电阻就是版本差异之一（C1=10k，D1=4k7+R42）。
IMU 板同理：`imu_to_dxl` 与 `imu_to_ttl` 是两块不同的板，刷错固件 ping 永远无应答。

## 1. 硬件资料目录地图（`硬件资料/`）

| 路径 | 内容 | 何时读 |
|---|---|---|
| `头部HAT板实测说明.md` | **HAT 实物身份权威文档**：C1 版本鉴定、I²C 实测拓扑、BMI088 读取脚本要点、版本教训 | 任何 HAT 器件身份/地址问题 |
| `官方HAT-production/` | **C1 打样全套**（批次 ASE01187-C1）：原理图 PDF、PCB PDF、Gerber、BOM、贴片坐标 POS.csv | 对实物查元件/网络/坐标，一律以这里为准 |
| `HAT-电源修复方案.md` | 【已作废留档】电源曾疑故障，后证实是 IMU 板固件发包撞 Radxa 上电窗口，v2.4 静默修复 | 查电源/上电卡死历史 |
| `喇叭资料/` | 喇叭规格书、频响曲线、外形尺寸图（jpg） | 换喇叭/音量问题 |
| `VL53L5CX资料/` | ST 官方 ToF 文档、驱动、例程 | ToF 开发 |
| `banana_pcb/` | banana 转接板 KiCad 工程 | 改板时 |
| `dxl_hub设计文件/` | dxl_hub v0.3 KiCad 工程（Gerber 在上级）；3 口无源分线板，**备用**（在用的 4 路总线口在 IMU 板上） | 舵机分线板问题 |
| `imu-to-ttl/hardware/imu_to_servo-orig/` | **在用 IMU 板的原始工程文件**。⚠️ 目录名 `imu-to-ttl` 是历史名，里面装的是 `imu_to_servo`（= imu_to_dxl），别被名字带偏。journal 里有镜像：`microduck-journal/hardware/imu-to-ttl/imu_to_servo-orig/` | 改 IMU 板 / 查图纸 |
| `电池托架/` | battery_cage v4~v7 STL + 安装脚本 | 电池安装 |
| `recorder/` | analyze.py + install_recorder.py | 录音分析 |
| `pose_drafts/` | 头部姿态脚本 | 姿态调试 |
| `标定/` | （空目录） | — |

本 skill 自带补充参考（`references/`）：
- `hat-audio.md` — HAT 音频硬件深查（含全部音频问题）
- `led-add-on.md` — LED/灯带接入方案（SK6812/WS2812，接口排除+方案对比+供电）
- `imu-board.md` — 在用 IMU 板（imu_to_dxl / OSHWhub imu_to_servo）：身份、判型、固件、已知坑
- `replica-BOM.md` / `replica-README.md` — fanhao375/microduck-replica 的 BOM/README 本地副本（2026-12-16 抓取）
- `d1-reference/` — Pollen main 分支（=D1）的图纸/固件参考，**仅作版本对比用，不代表实物**

## 2. HAT 版本鉴定（60 秒定版）

**看三个东西**（按优先级）：
1. production 文件名批次号：`ASE01187-**C1**_...` → 直接定版
2. 打样 BOM：BMI088 → C1 及以前；LSM6DSV16XTR → D1
3. 端子形式：Wago 2059-302 按压式 → C1 及以前；可锁螺丝端子 → D1

**版本差异表**（已核实项）：

| 项 | C1（本机） | D1（Pollen 当前 main） | 对鸭子的实际影响 |
|---|---|---|---|
| 板载 IMU | U11 BMI088（0x19/0x68） | U12 LSM6DSV16XTR（0x6A） | 零（软件不用板载 IMU） |
| RS485 驱动 | SIT3088E | 已换型 | 零（本机走 TTL） |
| 音频端子 | Wago 2059-302 按压 | 螺丝端子 | 接线方式不同 |
| **外接麦偏置** | **R22/R23=10k 直拉 +5V** | 4k7，且经 R42(1k) 串入 | 均兼容驻极体，偏置电流不同 |
| 麦信号路径 | J2→C41→MIC1LP，J9→C40→MIC1RP | 相同 | 无 |

发布时间线：A1 2026-06-03 → B1 06-05 → C1 08-07 → **D1 06-10**（Pollen README Releases 表）。

## 3. 音频/麦克风问题

→ **读 `references/hat-audio.md`**。它包含：音频链路全图、J2/J9 偏置电路详解、
全板接口适用性矩阵（什么设备能接哪/为什么不能）、两线驻极体接线 SOP、
ALSA 配置与已知怪癖（第二声道）、静/动两步验收流程、元件物理坐标。
**录音杂音 / 底噪 / 开头噗声 / 录音台降噪** → 同一文件的 §10（复刻机软件栈与寄存器）、§11（12-25 拆风扇后的底噪归因、
起录瞬变、录音台 v4）；代码与探针在 `microduck-journal/panel/rec-panel/`。

## 3b. IMU 板问题

→ 身份/判型/总线/已知坑读 `references/imu-board.md`。
→ 首板排查、SWD、刷固件、装向校准等动手步骤**走 `imu-board-doctor` skill**
（它的第 0 步先判板型：看 U3 丝印，2G241 = dxl 在用，1G125 = ttl 自制原版）。
⚠️ 该 skill 里的固件基线（自研 `wdt2_fixed_driver.elf`、`make g031-dxl`）是 10 月首板时期的口径；
现在板上跑的是官方 FT6 固件，官方 robotd 也只配这一种。换新板前先定走哪条固件线。

## 4. 机械/装配问题

图解装配手册在 `硬件资料/Microduck机器鸭_图解装配手册.pdf`（用 pdf skill 打开）。
电池是 **NP-F550**（不是 F970，网格文件名有误导，replica-BOM.md 有勘误）。

## 5. 查新问题的工具链（查完回填本 skill）

- **KiCad PCB 网表分析**（任何 .kicad_pcb）：
  `python scripts/parse_pcb_pads.py <pcb> <位号...>` 列元件每个 pad 的网络；
  `python scripts/parse_pcb_nets.py <pcb> <网络号/名>...` 反查网络上所有 pad。
  注意 0402 电阻位号在 C1/D1 间可能不一致，别跨版本引用。
- **原理图 PDF 定位**（C1 全套在 `官方HAT-production/`）：
  用 pymupdf `page.get_text("words")` 拿位号坐标 → `get_pixmap(dpi=500~600, clip=Rect)` 渲染局部高清图 → 视觉模型读连线。
- **下载 GitHub 文件**：本机直连 github 常被重置（ECONNRESET），用镜像
  `https://gh-proxy.com/https://raw.githubusercontent.com/<...>`；仓库级下载单拉文件优于 clone。
- **打样文件速查**：BOM（料号/封装）、POS.csv（元件毫米坐标）、SCH.pdf（图纸）。
- **改本 skill 前先重读文件**：别的会话也在往里回填（如 hat-audio.md §10），别凭记忆改。

## 6. 证据文化

本 workspace 的规矩（AGENTS.md）：每句硬件结论都要能指出一条证据。
本 skill 的事实出处集中在各 reference 文件末尾的证据链一节；
引用时直接给用户文件路径。**新查证的事实必须带着出处回填**，没出处的写"待查"。
