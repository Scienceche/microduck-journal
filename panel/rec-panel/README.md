# rec-panel — 录音台（HAT 咪头 J2 / J9）

2026-12-17/18 建立。调试记录：`docs/调试记录-2026-12-17-18-喇叭咪头接入与录音台进中控台.md`；
**2026-12-25 v4（录完自动降噪）**：`docs/调试记录-2026-12-25-录音杂音-拆风扇后底噪归因与录音台降噪.md`。
中控台（:8090）的「🎙️ 录音台」页签用 iframe 嵌入本页（:8088）；手机可直接开 `http://<鸭子IP>:8088`。

| 文件 | 鸭子上的位置 | 作用 |
|---|---|---|
| `rec_button.py` | `/root/rec_button.py` | 录音台页面 + API（端口 8088；**v4 起要系统 numpy + 同目录 `voice_enh.py`**，缺 numpy 时仍能录音）。四态判定：没信号 / 削顶 / 只有底噪 / 有声音（v4：降噪完成后按测得信噪比 ≥ 6 dB 改判，小声说话不再被判成“只有底噪”）。**v4 新增**：① 起流前读路由寄存器，原来断开（开机后第一次）就写 on 后等 0.6 s（ADC 上电瞬变实测直流 +10775 码）；② 去直流改成有状态的一阶跟踪（不再“每 100 ms 减块均值”留台阶）；③ 录完后台自动降噪 → `<名字>.clean.wav`，页面给「回放（已降噪）」「原始（对比）」两键和前后指标；④ 列表按时间新的在前。鸭子上的回退备份：`/root/rec_button.py.bak-v4-20261225-015849`（= v3） |
| `voice_enh.py` | `/root/voice_enh.py` | 录音降噪（只用 numpy）：选声道（J2/J9 里信噪比高的）→ 去尖脉冲 → 带限 55 Hz–7.2 kHz → 稳态单音陷波 → log-MMSE → 停顿软门 → 归一化。鸭子耗时约 3 s / 11 s 录音。`python3 voice_enh.py --selftest` 用合成信号校准判据；命令行 `voice_enh.py <in.wav> <out.wav> [--report r.json]`。**12-25 02:32（u 版）**：单音检出门限 8 → 6.5 dB（J9 上那条 2 kHz 单音的突出度只有 7.7–8.1 dB）；增益上限分“有说话 +36 / 只有底噪 +24 dB”；硬削改成峰值限幅器 `limit()`；report 多 `cap_db`、`limit_db`。**改了算法之后**：先 `systemctl restart rec-button`（服务启动时才 import 模块），再 `python3 /root/enhance_existing.py --force` 重算已有降噪版 |
| `enh_eval.py` | 只在电脑（numpy + scipy + matplotlib） | 用 voice_enh 处理一批真录音，打印 底噪 / 说话 / 信噪比 前后对比，出 `*.clean.wav` 和前后频谱图 |
| `tone_scan.py` / `noise_char.py` | 只在电脑（scipy） | 底噪里的稳定单音普查（`--selftest` 先用已知单音校准）/ 底噪性质（分频段、左右相干、调制谱、峭度） |
| `settle_probe.py` | 在鸭子上跑 | 起录瞬间探针：路由 off→on、重写 on、空闲后起流、流进行中才上电 四种情形，20 ms 一块看直流（结论见 12-25 记录 §三） |
| `bench_duck.py` / `cpufreq_probe.c` | 在鸭子上跑 | numpy 基本操作耗时基准 / 用已知周期数的循环量实际主频（结论见 12-25 记录 §五） |
| `test_rec_button.py` | 只在电脑（numpy） | v4 的功能测试：直流跟踪与逐样本递推一致、无块边界台阶、reader 吃假数据流 → wav + 自动降噪、HTTP 接口与失败路径、无 numpy 旧路径 |
| `test_page_logic.js` | 只在电脑（node） | 页面徽章 / 降噪状态文案的离线判据测试（badge 各情形 + enhText 三态 + 转义） |
| `v4_phone_top.png` / `v4_phone_bottom.png` / `v4_desktop_top.png` | — | v4 真实页面截图（12-25，子代理视觉验收两轮通过） |
| `enh_before_after_233003.png` | — | 用户 12-24 说话录音降噪前后频谱图 + 帧电平 |
| `enhance_existing.py` | `/root/enhance_existing.py` | 在鸭子上给原始录音批量生成降噪版（已有的默认跳过，`--force` 重算；先写临时文件再换名，不会被页面读到半个文件） |
| `accept_probe.py` | 只在电脑（numpy） | 用户验收录音细查：说话帧功率前后、分频段、降噪版里剩的窄线、单音在安静 / 说话帧的电平。参数：原始、降噪版、录音台报告的 `gain_db` |
| `limit_probe2.py` | 只在电脑（numpy） | 把限幅器单独跑一遍，逐 10 ms 看它自己的增益曲线（不和降噪器的帧增益混在一起） |
| `enh_eval_u.json` / `enh_before_after_021648.png` | — | 12-25 02:30 u 版的评测结果（5 段参考 + 用户 3 段）/ 用户录音 `021648` 降噪前后频谱图 |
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

部署：改完先 `python page_check.py rec_button.py`、`python test_rec_button.py`、`node test_page_logic.js rec_button.py`，
先 `cp -p /root/rec_button.py /root/rec_button.py.bak-<标记>` 留回退，再 `scp rec_button.py voice_enh.py root@<鸭子>:/root/`，
`sha256sum` 核对两边一致，`systemctl restart rec-button`（日志应有 `rec_button v4 on :8088 numpy=True voice_enh=True`），
最后跑一遍 `cdp_*.mjs` 并看截图。无头 Chrome 跑页面自带自检：
`chrome --headless=new --disable-gpu --user-data-dir=<临时目录> --virtual-time-budget=60000 --dump-dom "http://<鸭子>:8088/?selftest=1"`，
在输出的 `<pre id=selftest>` 里看 `conn=ok … enh={…"state":"done"…} … playing=true … err=""`。

工作副本在 `E:\duck_work\audio\`（12-17/18/19/20）和 `E:\duck_work\audio_duck_1225\`（12-25；含录音 wav、探针输出、截图，不入库）。
**新文件要放进本目录（中控页面/rec-panel）才会被 sync.sh 带进仓库** —— 只放仓库目录 `microduck-journal/panel/rec-panel/` 的话，
下次 sync 会整目录镜像覆盖、直接丢掉（12-26 就这么丢过一次）。改了运行文件要拷回本目录再同步。

相关红线：不要重配 codec 的 PLL（恢复 = 重跑 `python3 /root/audio/tlv320_init.py 10 -6`）；
i2c-tools 的寄存器号和值必须带 `0x`；改页面脚本先过 `node --check`。
