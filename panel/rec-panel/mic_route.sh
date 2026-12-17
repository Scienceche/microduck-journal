#!/bin/bash
# 在 /root/audio/tlv320_init.py (BCLK-PLL 时钟方案) 之上叠加/撤销 J2+J9 录音路由。
# 只动路由/PGA 寄存器 —— 不碰 PLL、不做软复位 (2026-12-17 教训: 按 MCLK 方案重配 PLL 会把时钟搞死)。
# reg0x13=LINE1L_2_LADC_CTRL, reg0x16=LINE1R_2_RADC_CTRL: bit2=1 ADC 上电, bit3=0 接通 Line1 (见下方 2026-12-17 23:55 更正)
# reg0x0F/0x10 = 左右 PGA 音量: 值=2×dB, bit7=静音
BUS=10
i2cget -y $BUS 0x18 0x00 >/dev/null || { echo "FAIL: codec 无应答"; exit 1; }
case "$1" in
  # bit2 = ADC 上电 (1 = 开) —— 2026-12-17 23:55 更正: 之前按"反逻辑"写 0x00, 实际是把两个 ADC 断了电, 所有录音恒零;
  #   对照官方 aic3104-init.sh 注释: "0x16=0x7C Right ADC power up" / "0x13=0x78 Left ADC power down"。bit3=0 = Line1 接入(单端), bit6:4 保持芯片默认 111。
  # PGA 2026-12-18 00:50 由 20 dB (0x28) 降到 12 dB (0x18)。证据链:
  #   用户正常说话的录音 mic_rec_002338: 峰值 -2.6 dBFS, 叠在 ADC 的信号平方律直流上 (20 dB 时左 +11720), 正向只剩 0.4 dB 就削顶;
  #   实测 (adc_stats.py) 20 dB 直流 11727/6908、交流 RMS 1665/1519 → 12 dB 直流 1125/1196、交流 529/509。
  #   底噪 (风扇/干扰) 是外部进来的, 降 PGA 不损失信噪比; 代价只是录出来的电平低 8 dB。
  #   回退: cp /root/mic_route.sh.bak-pga20-20261218 /root/mic_route.sh
  on)  R13=0x74; R16=0x74; PGA=0x18 ;;   # Line1L/R→PGA 接通, 双 ADC 上电, PGA 12 dB
  off) R13=0x78; R16=0x78; PGA=0x00 ;;   # 回芯片默认: Line1 断, PGA 0 dB
  *) echo "用法: $0 on|off"; exit 1 ;;
esac
i2cset -y $BUS 0x18 0x13 $R13
i2cset -y $BUS 0x18 0x16 $R16
i2cset -y $BUS 0x18 0x0F $PGA
i2cset -y $BUS 0x18 0x10 $PGA
echo "OK mic $1 (0x13=$R13 0x16=$R16 PGA=$PGA)"
