# HAT 板音频硬件深查（批次 ASE01187-C1）

> 2026-12-17 定稿，来源：C1 原理图 PDF 第 6 页（Audio）+ 打样 POS.csv + 打样 BOM CSV
> + D1 网表交叉比对 + Pollen README Audio setup。所有位号/数值有文件出处（§9）。
> 引用数值时勿凭记忆；改数值前先重看图纸。

## 1. 音频链路全图

```
MK1 板载MEMS咪(LinkMems, C7587901, +3V3供电, C11 100n去耦)
    └─ pin1 OUT ─C10(1µF)─→ U2 MIC2R/LINE2R (pin16)         [ALSA "Mic3R"]

J2 外接麦端子(Wago-2)          J9 外接麦端子(Wago-2)
  pin1=GND                       pin1=GND
  pin2=信号+偏置                 pin2=信号+偏置
    ├─ 10k 上拉 → +5V 轨           ├─ 10k 上拉 → +5V 轨
    └─ C41(1µF) → U2 MIC1LP(10)   └─ C40(1µF) → U2 MIC1RP(12)
              [ALSA "Line1L"]               [ALSA "Line1R"]

U2 = TLV320AIC3104IRHBR (VQFN-32, I²C 地址 0x18, ALSA 卡名 aic3104)
     MCLK ← Y1 12MHz 振荡器；I2S(12S/WCLK/BCLK/DIN/DOUT) ↔ Radxa Zero 3W
     MICBIAS(pin15) ─R7(0R)→ MIC2L/MICDET(pin14)；TP2 = MICBIAS 测试点
     LEFT_LOP / RIGHT_LOP → U1 PAM8406D (SOIC-16 D类功放)
       └─FB2/FB3 磁珠 → J1 喇叭端子(Wago-2, BTL差分, "5W LS", C8/C9 220nF 对地)
```

要点：
- **J1 两脚是功放 BTL 差分输出**，喇叭直接跨接两脚，**不接 GND**。
- 外接麦偏置来自 +5V 轨（C42/C43 1µF 滤波），**不是** MICBIAS 脚——MICBIAS 只喂 MICDET 检测。
- 板载咪与外接咪是**并存的两路输入**，软件里切换，互不占用。

## 2. J2/J9 端子与偏置电路（C1 实测图纸）

| 项 | C1（本机） | D1（对比） |
|---|---|---|
| 端子形式 | Wago 2059-302 免螺丝按压式 | 可锁螺丝端子（DB125） |
| pin1 | GND | GND |
| pin2 偏置 | **10k 上拉直拉 +5V**（打样 BOM：R22/R23 同在 10k 行） | 4k7，且经 R42(1k) 从 +5V 串入 |
| 信号耦合 | C41/C40 = 1µF → MIC1LP/MIC1RP | 相同 |
| 可选偏置 | R36/R37 = DNP-1M（默认不贴） | 相同 |

两线驻极体（如 6027）接 C1 端子的工作点：5V 经 10k，咪头 FET 电流约 0.3~0.5mA →
工作电压约 1.5~2V，在驻极体 1~10V 规格内，兼容。

⚠️ 未决细节：R22/R23 与 J2/J9 的精确对应，C1 图纸视觉读图（R23↔J2/C41、R22↔J9/C40）
与 D1 网表（R22↔J2、R23↔J9）相反。两颗同为 10k 无功能差异；真要换电阻时以万用表实测为准。
**电容对应是确定的**：J2→C41→MIC1LP（左），J9→C40→MIC1RP（右），两次独立渲染 + D1 网表一致。

## 3. 全板接口适用性矩阵（麦克风视角）

| 设备 | 接哪 | 行不行 | 原因 |
|---|---|---|---|
| 两线驻极体咪头（6027 等） | **J2 / J9** | ✅ 设计用途 | 端子自带 plug-in power 偏置 |
| 三端模拟 MEMS（VDD/OUT/GND 模块） | J2/J9 + Qwiic 取电 | ⚠️ 可行 | Qwiic(J5~J8) 有 3V3；OUT 需隔直电容进 pin2，别顶坏偏置网络 |
| I2S 数字麦（INMP441 类） | 无处可接 | ❌ | I2S 只存在于 codec↔SoC 之间，板上没有暴露的 I2S 输入 |
| PDM 数字麦 | 无处可接 | ❌ | 同上 |
| 带运放的麦模块（line 级输出） | J2/J9 | ⚠️ 不建议 | 偏置会与模块输出冲突；要接需隔直+评估，不如换无源咪 |
| USB 声卡 | Radxa USB 口 | ✅ 备选方案 | 不走 HAT，适合开发期快速验证/多通道需求 |
| 其它端子：J13/J14(舵机TTL)、J3/J11(RS485)、J5~J8(Qwiic)、2×20 排座 | — | ❌ | 都不是模拟音频口 |

## 4. 两线驻极体接线 SOP（以 6027 为例）

6027 规格：6.0×2.7mm、-25dB(≈56mV/Pa) 高灵敏、IP67、200mm 引线、ZH1.25 2pin 端子。
"25DB 高信噪比"是商品文案拼接——信噪比要向厂家要规格书确认（典型 60~70dB）。

1. **ZH1.25 端子用不上**（Wago 是按压孔）：剪端子，剥线 6~8mm，多股线**捻紧后镀锡**，
   否则按压端子里散丝接触不良。
2. **极性**：驻极体通金属外壳的那根线 = GND → pin1；另一根 → pin2。
   插前 30 秒验证：断电蜂鸣档，一个表笔点板上已知 GND（J13 的 GND 脚、USB 壳），
   另一个量端子两个脚的焊盘——**响的是 pin1=GND**；pin2 隔着 1µF 和 10k，不会响。
   反接风险：反向偏置可能损伤咪头内 JFET，别带电试插。
3. **走线**：10k 偏置源阻抗高，200mm 引线对舵机噪声敏感——**远离舵机动力线**、越短越好。
4. **IP67 前提**：防水靠正面透声膜+安装密封，开孔按厂家图纸，装歪会从缝进水。
5. IP67 咪头别贴着 MK1 的进声孔装，会互相挡声/堵孔。

## 5. 物理位置（打样 POS.csv，KiCad 坐标，原点在 2×20 排座侧）

| 位号 | X (mm) | Y (mm) | 说明 |
|---|---|---|---|
| J1 | 36.76 | -21.70 | 喇叭 |
| J2 | 46.10 | -21.65 | 麦·左 |
| J9 | 52.50 | -21.65 | 麦·右 |
| MK1 | 59.86 | -11.70 | 板载 MEMS（注意别堵进声孔） |
| TP2 | 58.60 | -18.60 | MICBIAS 测试点 |

三个端子沿 y≈-21.7 一排（板 65.0×30.9mm，即排座对侧板边内 ~9mm）。
间距：J1↔J2 9.3mm，J2↔J9 6.4mm。**实物辨认法：喇叭线已占用的那个是 J1，
空着的两个是 J2/J9；离 MK1/音频区近的空位是 J9。**

## 6. 软件配置（鸭子端）

> ⚠️ 下面是 **Pollen 官方方案**（`tlv320aic3104.dtbo` + `aic3104-init.sh` + amixer）。
> **复刻机不是这么搭的**：走自建 `hat-audio.dtbo`（dummy codec），`hw:0,0`，**没有 mixer**，寄存器靠用户态脚本写 ——
> 实际配置和实测见 §10。在复刻机上照抄本节的 `amixer -c 1` / `aic3104-init.sh` 会把能用的初始化盖掉（12-17 已发生）。

启动链：`tlv320aic3104.dtbo` overlay + `aic3104-init.sh`（PLL 12MHz→48kHz），
官方建议做成 systemd 服务。设备树/脚本本地副本：`references/d1-reference/`。

```bash
# 接 J9（右）时：
amixer -c 1 set 'Right PGA Mixer Mic3R' off   # 关板载 MEMS 咪
amixer -c 1 set 'Right PGA Mixer Line1R' on   # 开 J9 通路
# 接 J2 则用：'Left PGA Mixer Line1L' on （建议同时 off 掉另一路 Line1 防串扰）
amixer -c 1 set 'PGA' 20                       # 增益起点，太高会饱和（README 原话）
arecord -D hw:1,0 -f S16_LE -r 48000 -d 5 test.wav   # 卡号以 aplay -l / arecord -l 为准
sox test.wav -n stat                           # 看两声道电平
```

**已知怪癖**（Pollen README §6 官方承认，暂无 workaround）：录音可能只出在
**第二声道**且回放音量很低。判定电平用 `sox` 看两个声道；进语音识别前按需提取单声道。

## 7. 验收流程（AGENTS.md 风格：证据 = 录音文件 + sox 输出，不是"我感觉有声音"）

1. **静态**：舵机断电（或策略不驱动）。录 5s 拍手/说话 → `sox stat` 电平正常、波形非平线 → 接线正确。
2. **动态**：舵机上电、鸭子动起来再录 10s → 回放听底噪/PWM 尖啸。
   不合格 → 重新走线（远离动力线、缩短引线）；仍不行 → 换屏蔽线，或考虑 USB 声卡方案。
3. 录音测试也守 AGENTS.md 电气红线：**电池 <7.8V 不做高电流动作测试**。
4. **声学刺激别用鸭子自己的嘟声**（12-18 实测）：外接咪头接通时嘟声期间电平不升（−35.8 对底噪 −36.3 dBFS），
   而“全部断开”时 −86 dBFS 处仍测得到 440 Hz 线 —— 那是 codec 内部 DAC→ADC 的电气串音。声学证据只认**人说话的录音**。
5. 复刻机上的现成工具：中控台（:8090）「🎙️ 录音台」页签（或 `http://<鸭子IP>:8088`），录完直接给
   “没信号 / 削顶 / 只有底噪 / 有声音”和“左右各高出底噪多少 dB”。阈值来自实测：纯风扇约 1 dB、说话 ≥ 7 dB，6 dB 为界。

## 8. 双麦备注

J2/J9 两路偏置独立，可各插一颗 6027 做左右双麦/粗略声向。
但"只出第二声道"怪癖未解，双麦上马前先单颗验通每一路。

**复刻机 12-18 实测**：两路都出声，**J2 = 左声道、J9 = 右声道**（对着 J2 说话只有左声道升、对着 J9 只有右声道升，
另一路停在底噪），“只出第二声道”的怪癖没有出现 —— 很可能只是官方驱动那套 amixer 路由没配对，不是硬件问题。

## 9. 证据链（引用出处）

| 事实 | 出处 |
|---|---|
| 批次 ASE01187-C1、BOM 料号（10k 行含 R22/R23、Wago-2×3、BMI088、MK1=C7587901） | `硬件资料/官方HAT-production/HAT-BOM-嘉立创.csv`、`ASE01187-C1_..._BOM.csv` |
| J2/J9 pin 定义、10k→+5V 偏置、C40/C41 耦合、MK1 通路、TP2=MICBIAS | `ASE01187-C1_..._SCH.pdf` 第 6 页（Audio），2026-12-17 两轮高清渲染视觉读图 |
| 端子/MK1/TP2 物理坐标 | `ASE01187-C1_..._POS.csv` |
| I²C 实测（0x18/0x19/0x68/0x29 应答，0x50/0x6A 无应答属正常） | `硬件资料/头部HAT板实测说明.md`（2026-11-26 定稿） |
| ALSA 命令、PGA 增益建议、第二声道怪癖 | `references/d1-reference/README-D1.md` §Audio setup（Pollen 官方） |
| D1 差异（4k7+R42、LSM6DSV16XTR、螺丝端子） | `references/d1-reference/`（Pollen main=2026-12-16 状态：audio.kicad_sch、D1 .kicad_pcb 网表、Releases 表） |
| 设备树/初始化脚本 | `references/d1-reference/tlv320aic3104.dts`、`aic3104-init.sh` |
| replica 选型勘误（NP-F550、HAT 关键器件表） | `references/replica-BOM.md`（fanhao375/microduck-replica master） |
| 复刻机软件栈与寄存器实测（dummy codec、`hw:0,0`、上电 / 接通位、PGA、reg 0x0C、MK1 无输出、嘟声串音） | `docs/调试记录-2026-12-17-18-喇叭咪头接入与录音台进中控台.md`；工具 `panel/rec-panel/`（含内核头 `tlv320aic3x.h` 副本） |

## 10. 复刻机实测（2026-12-17/18，C1 批次 + 自建 dummy-codec 方案）

> 来源：调试记录 `docs/调试记录-2026-12-17-18-喇叭咪头接入与录音台进中控台.md`。每条都有寄存器读回或录音文件对应。

### 10.1 软件栈（与 §6 的官方方案不同）

| 项 | 本机 |
|---|---|
| overlay | `/boot/dtb/rockchip/overlay/hat-audio.dtbo`（源 `/root/overlays/hat-audio.dts`）：`rockchip,dummy-codec` + simple-audio-card "HATTLV320"，CPU 侧 i2s3 为主 |
| 录音 | `arecord -D hw:0,0 -f S16_LE -r 48000 -c 2 …`（卡 0；**没有 mixer 控件**，`amixer` 无用） |
| 放音 | `aplay -D hw:0,0 -f S16_LE -r 48000 -c 2 <wav>`（喇叭接 J1，用户 12-17 确认能听到） |
| 初始化 | 开机 `tlv320-gain.service` → `python3 /root/audio/tlv320_init.py 10 -6`（BCLK-PLL 方案）。**不要重配 PLL**；写乱了就重跑它 |
| 录音路由 | `bash /root/mic_route.sh on`（见 10.2）；`off` 回默认 |
| I²C | bus 10（`/dev/i2c-10`，位敲），codec 0x18。**寄存器号和值必须带 `0x`**（i2c-tools 不带就按十进制解析）；读回 reg 0x0B 偶尔是 0xc1（位敲总线毛刺） |
| 噪声来源 | 头部风扇（内核里没有 PWM / 测速节点，不能软件调速）：1–3 kHz 宽带 + 5–7 Hz 抖动；50 Hz 工频线只占全带功率 2% |

### 10.2 寄存器（编号出自 vendor 内核 `tlv320aic3x.h`；语义为实测）

| 寄存器 | 内核名 | 取值 / 语义 |
|---|---|---|
| 0x13 (19) | LINE1L_2_LADC_CTRL | **0x74 = 接通 Line1L（J2）+ ADC 上电**；0x78 = 断开 + ADC 断电（录到精确零）；0x7C = 断开 + ADC 上电 |
| 0x16 (22) | LINE1R_2_RADC_CTRL | 同上，对应 J9。**bit2 = 1 ADC 上电，bit3 = 0 接通**（按“反逻辑”写 0x00 = 整晚全零，12-17 已发生） |
| 0x0F / 0x10 (15 / 16) | 左 / 右 ADC PGA | 值 = 2×dB，bit7 静音。现用 **0x18（12 dB）**；20 dB 时用户正常说话只剩 0.4 dB 削顶余量 |
| 0x0C (12) | CODEC_DFILT_CTRL | 写 0x20 或 0x10：第二路（右 / J9）直流 → 0，第一路不变。位含义没有权威出处，**未启用** |
| 0x14 / 0x17 (20 / 23) | LINE2L / LINE2R → 左 / 右 ADC | 默认 0x78（未接通）。MK1 在 LINE2R 引脚：写 0x74 接通后电平仍是 −87 dBFS（= 全断开，ADC 本底）→ **板载 MEMS 没有输出** |
| 0x11 / 0x12 (17 / 18) | MIC3LR → 左 / 右 ADC（数据手册里同一引脚叫 MIC2L/MIC2R） | 默认 0xFF；试过 bit0 / bit4 也没信号 |

`mic_route.sh on` 实际写的四条：`i2cset -y 10 0x18 0x13 0x74`、`0x16 0x74`、`0x0F 0x18`、`0x10 0x18`。

### 10.3 实测现象（改音频前先知道）

- **ADC 的直流随信号功率增长**：直流 ≈ 4×10⁻³ × 交流RMS²（20 dB 时左 +11720、12 dB 时 1125、0 dB 时 187，三个增益点都符合同一条平方律）。
  C41 1µF 隔直，直流过不来 —— 是 ADC 一级的偶次失真，**不是接线漏电**。录音台写盘前按 100 ms 块去掉直流。
- **低增益档非线性**：PGA 0x00 时右声道交流 RMS 只剩 12（左 252），0x18 / 0x28 时左右相等（506 / 510、1512 / 1407），
  两轮一致到个位 —— 是确定性行为，不是接触不良。机理未解释，不影响 12 dB 下的使用。
- **电平参考（PGA 12 dB）**：只有风扇时左右 RMS 都是 −35.6 dBFS（100 ms 块峰值约 1500）；对咪头说话高出底噪 7–17 dB；
  近距离大声说话峰值约 −2 dBFS，无削顶。
- **嘟声串音**：J2 / J9 全断开时仍能测到自家喇叭 440 Hz 嘟声（约 −88 dBFS，DAC → ADC 电气串音）。

### 10.4 工具与部署

- 录音台：`/root/rec_button.py`，服务 `rec-button.service`（:8088，开机自启）。**unit 不能写 `After=tlv320-gain.service`** ——
  它是 `After=multi-user.target` 的，会成排序环，开机时 systemd 直接删掉录音台的启动任务（12-18 晚已踩；修后仍待一次真实重启确认）；
  中控台（:8090）「🎙️ 录音台」页签用 iframe 嵌入（补丁 `panel/calib-panel/patch_duck_console_rec.py`）。
- 部署录音台前必跑 `python panel/rec-panel/page_check.py rec_button.py`（页面脚本 `node --check` + 用真实录音走一遍判定），
  部署后用 `cdp_phone_test.mjs` / `cdp_console_rec_test.mjs` 真实点击并看截图。
- 分析脚本（`wav_*.py`、`adc_stats.py`、`mic_sweep.py`、`mems_probe.py`）都在 `panel/rec-panel/`。
