# rec-panel — 录音台（HAT 咪头 J2 / J9）

2026-12-17/18 建立。调试记录：`docs/调试记录-2026-12-17-18-喇叭咪头接入与录音台进中控台.md`。
中控台（:8090）的「🎙️ 录音台」页签用 iframe 嵌入本页（:8088）；手机可直接开 `http://<鸭子IP>:8088`。

| 文件 | 鸭子上的位置 | 作用 |
|---|---|---|
| `rec_button.py` | `/root/rec_button.py` | 录音台页面 + API（stdlib，端口 8088）。录完给四态判定：没信号 / 削顶 / 只有底噪 / 有声音，并显示左右各高出底噪多少 dB |
| `rec-button.service` | `/etc/systemd/system/rec-button.service` | 开机自启。**不要加 `After=tlv320-gain.service`**（它排在 multi-user.target 之后，会成排序环，开机时 systemd 直接删掉本单元的启动任务 —— 12-18 晚第一次真实开机就是这么没起来的，23:39 去掉 `After=` 重装；旧 unit 备份 `rec-button.service.bak-cycle-20261218`）。改完 unit 后下一次真实重启要核对：日志 `ordering cycle` 0 行、`systemctl is-active rec-button` = active |
| `mic_route.sh` | `/root/mic_route.sh` | 录音路由 `mic_route.sh on\|off`：reg 0x13/0x16 = 0x74，PGA 12 dB（0x18）。回退备份 `/root/mic_route.sh.bak-pga20-20261218` |
| `page_check.py` | 只在电脑 | **部署前必跑**：抽出页面脚本交给 `node --check`；给了 wav 就用真实录音走一遍服务端判定 |
| `cdp_phone_test.mjs` | 只在电脑 | 真实点击验收：手机视口 390×760 的独立页（录音 → 停止 → 回放），出 4 张截图 |
| `cdp_console_rec_test.mjs` | 只在电脑 | 真实点击验收：桌面视口中控台 → 切「🎙️ 录音台」→ 在 iframe 里录音 / 停止 / 回放，查脚本报错、横向溢出、数字拆行 |
| `wav_env.py` / `wav_spec.py` / `wav_lr.py` / `wav_raw_env.py` / `wav_peaks.py` / `wav_pairs.py` / `wav_spikes.py` | 只在电脑（numpy） | 录音分析：包络、频谱、左右是否同源、原始直流、精确谱线、逐段左右对照、尖峰宽度 |
| `adc_stats.py` | `/root/adc_stats.py` | 原始采样的直流 / 交流统计（在鸭子上跑，只要 numpy） |
| `mic_sweep.py` | `/root/mic_sweep.py` | 输入路由扫描（try/finally 里重跑开机初始化） |
| `mems_probe.py` | `/root/mems_probe.py` | 板载 MEMS（MK1）路由探针：寄存器 20 / 23 两条路径 + 全断开对照（结论：MK1 没有输出） |
| `tlv320aic3x.h` | — | vendor 内核的 codec 寄存器编号头文件副本（GPL-2.0，查寄存器编号用） |
| `gen_sine.py` | 只在电脑 | 生成 440 Hz 测试音（鸭子 `/root/beep.wav` 3 s、`/root/beep10.wav` 10 s） |

部署：改完先 `python page_check.py rec_button.py`，再 `scp rec_button.py root@<鸭子>:/root/`，
`sha256sum` 核对两边一致，`systemctl restart rec-button`，最后跑一遍 `cdp_*.mjs` 并看截图。

工作副本在 `E:\duck_work\audio\`（含录音 wav 与截图，不入库）。改了运行文件要拷回本目录再同步。

相关红线：不要重配 codec 的 PLL（恢复 = 重跑 `python3 /root/audio/tlv320_init.py 10 -6`）；
i2c-tools 的寄存器号和值必须带 `0x`；改页面脚本先过 `node --check`。
