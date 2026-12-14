#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""给日志生成器 patch_journal_sec8.py 加 §8.21（2026-12-14 深夜：鸭子第一次上机）+ README 对应改写（2026-12-14 23:47 写）。
两处插入: ① SEC820 的插入语句之后插入 SEC821 的定义与插入语句; ② README 的 R.write_text 之前加 replace_sub 步骤。
可重复执行 (生成器里已有 SEC821 就跳过); 锚点 assert 恰好 1 次; 备份生成器。"""
import py_compile
import shutil
import sys
from datetime import datetime
from pathlib import Path

G = Path(r"E:\duck_work\decel_fall\patch_journal_sec8.py")

ANCHOR_J = 'SEC8 = SEC8.replace("<!-- SEC8-END -->", "\\n" + SEC820.rstrip("\\n") + "\\n<!-- SEC8-END -->")\n'
GEN_J = r'''
SEC821 = r"""### 8.21 22:49–23:50：鸭子上电 —— 第一次上机：只读基线、黑匣子 v4→v5 上机、会话抽头、现役固件同场记录（低电量）；“松手落在起步段最危险”

**(1) 只读基线（22:49–22:57；`decel_fall/duck_readonly_probe.py`；`deploy_verify.py` 8/8 PASS）**
- 开机 22:47；robotd / padd / btd / mediad / duck-blackbox / duck-calib / duck-console 全 active；15 舵机在线、反馈新鲜；mode=motion、phase=control；
  walk 槽 f8015443… 哈希链 manifest=runtime=实际、task 契约一致、HOME −0.335。
- 现役二进制 `/opt/robot/feetech-ft5-r5/robotd`：6772480 字节、11-26 07:47、sha256 `843362f8a3b4…5288dea`、`robotd 0.15.1`（= `E:\duck_work\robotd_prev_target_20261126_843362f8`）；
  drop-in 只有 `zzzz-r17-0151.conf`（没有 standing-dwell）。stand 槽 38342156…。`[policy] mode="walk"`、`action_scale 0.6`、`standing_action_scale 1.0`、`[safety] limp_fall=false`。
- 电压：仪表盘口径（15 舵机平均，`duck_console.py:400`）7.95 V；最低舵机 7.60 V。
- 日志原行：`seated boot detected — will stand up via the sitstand policy deviation="0.78"`、`policy loaded mode="walk" walk=/opt/robot/feetech-ft5-r5/models/f8015443…/policy.onnx`；
  空载 8 分钟里 3 条 `bus read failed error=bus transaction failed: Feetech telemetry cycle too slow; IMU sample now older than 50 ms consecutive=1`（换固件前就有，记下，没查）。
- 手柄：`Gamepad /dev/input/event4 (Xbox 360 Controller (GameSir Nova 2 Lite)) connected`。

**(2) 黑匣子现状 → v4 → v5（23:00–23:01）**
- 现状是 v3（journal 原行 `[blackbox] v3 record: robot.state 订阅 20Hz + 30s 环形缓冲`；文件 md5 `0e4e5561…` = `ota/duck_blackbox.py`，14479 字节）。
  数据目录里 50 个文件全是今晚开机后 9 分钟里落的 stuck 小事件（趴着时 fall → stuck 每 10–40 s 一个，把 50 个的上限占满），机上 12-13/14 的真事件已被挤掉 ——
  本地 `decel_fall/raw/` 留有 63 个（36 fall / 17 recover / 9 brownout / 1 stuck），没有丢。**上机期间要隔一段 pull 一次，或者以后把上限调大（没改）。**
- 打补丁（鸭子 `/root/bbpatch/`；脚本 = `中控页面/calib-panel/patch_blackbox_v4.py` → `patch_blackbox_v5.py`，两处副本 md5 一致）：
  备份 `/opt/duck/blackbox/duck_blackbox.py.bak-v4-20261214-230037`（打之前，14479 字节）、`…bak-v5-20261214-230037`（v4，17378 字节）；
  落盘复核：`loop_diag` 1 处、`"params": {"hz": 0}` 1 处、`HZ = 60` 1 处、同拍去重 1 处、`v5 record` 1 处，py_compile 过。
  机上文件 md5 `041ad639…` = 本地 `decel_fall/bbtest/duck_blackbox.py` 把 CRLF 换成 LF 之后的 md5（本地那份 434 行是 CRLF —— Windows 下 `write_text` 写出来的，多 434 字节）。
- 重启 `duck-blackbox.service`（23:01:01），journal 原行：
  `[blackbox] v5 record: robot.state 订阅不抽稀(每个控制拍一帧) + 30s 环形缓冲 + 环路诊断全量观测(v4) + 同一拍去重(v5)`。
  `runtime_cfg.json` 第一次落盘：`voltage_adapt: true`、`voltage_scale_mult 0.9357`、`nominal_voltage 7.4`、walk / stand 的 `action_scale` 0.6 / 1.0、`head_lowpass 0.5`、`legs_lowpass 0.7`、`homed false`。进程内存 20.8 MB（上限 80 MB）。
- **现役固件的帧里没有 `loop.ticks`**：`robot.state` 的 `loop` 只有 `hz` / `missed`。探针按 hz=0 订阅 2 s 收到 101 帧（50.5 Hz）；字段：`joints` / `targets` / `velocities` 各 15、
  `imu.gyro` / `imu.quat`、`move.requested` / `move.applied`、`t_ns`；`currents_ma` 没发布。所以 **v5 的同一拍去重在换固件 v4 之前不生效**（当前源码 `main.rs` 的 `LoopHealth` 才有
  `ticks / last_tick_age_ms / target_hz`）；流里确实有重复推送（warmup 8694 帧里 21 次同拍）。
- 回退：`cp -p /opt/duck/blackbox/duck_blackbox.py.bak-v4-20261214-230037 /opt/duck/blackbox/duck_blackbox.py && systemctl restart duck-blackbox`。

**(3) 会话抽头（`decel_fall/release_tap.py` → 鸭子 `/opt/duck/blackbox/`；PC 端 `decel_fall/session_tap.py start|stop|status|pull`）**
- 为什么：黑匣子只在摔 / 欠压时落盘，没摔的松杆不记；标定要的恰恰是没摔的那几十次。抽头只订阅 `robot.state`（hz=0），按黑匣子 v5 的帧格式每 30 s 落一片到
  `/root/blackbox/tap/`，不删旧文件；同拍去重有 `loop.ticks` 用它、没有就用 `t_ns`（`t_ns` = robotd 启动以来的纳秒）。不发任何控制指令，不碰黑匣子服务。
- 自检（会话 `warmup`，23:03–23:06，8673 帧；`tap_check.py`）：`t_ns` 相邻差 p1 / p50 / p99 = 18.98 / 20.08 / 21.09 ms（没有丢拍）；`d.v` 15、`d.gyro` 3、`d.quat` 4、`d.cmd` 3、`d.eff` 3 都有值；
  `wall`（收到时刻）有 7 个 >100 ms 的卡顿（最大 1.6 s，黑匣子落盘时抢 CPU）—— **分析一律按 `tn` 排时间，不用 `wall`**。
- 会话目录 `decel_fall/sessions/<会话名>/{tap,blackbox}/`：`warmup`（自检）、`s1_baseline_oldrule`（23:07:58–23:14:19，12 片 19006 帧，零断流）、
  `s2_baseline_oldrule`（23:27:50 起；鸭子随后关机，片还在机上，下次开机 `session_tap.py pull s2_baseline_oldrule`）。同一个会话名不要跨重启用（`t_ns` 重启后从 0 起）。

**(4) 电压与断电下线**（守则 §6）
- 仪表盘口径：22:49 空载 7.95 V → 23:08 空载 7.87 V → 23:12 站立 + 策略开 7.56 V（最低舵机 7.30）→ 23:13 7.39 V（7.1）→ 23:27:59（第二次开机后）7.25 V（6.8）。23:12:40 黑匣子落 brownout 事件（V=7.30）。
- 23:14:20–23:15:00 之间整机断电：上一次开机的 journal 没有任何关机记录（`Power-Off / Shutting down` 0 条），抽头 23:14:19 那一片没写满；用户 23:23:31 重新上电。两次挣扎时最低舵机电压 6.9 / 6.4 V。
  是不是低压保护掉电分不清（用户关开关也没有关机记录）。
- 我在 23:12、23:16、23:28 三次向用户报了电压并建议停下充电；s1 这一段（约 6 分钟）是用户决定继续做的。**所以 s1 的数据是低电量数据，只作“记录链路通了 + 机制佐证”，不当同场基线用。**
  下次上机前：充满电（建议仪表盘口径 ≥ 8.2 V），< 7.8 V 不开工。

**(5) s1：现役固件（回中后 2–3 拍交给 stand）、低电量，19 次松杆交接栽 2 次**（`handover_real.py` → `handover_real_s1_oldrule.txt` / `.json`；时间线 `session_timeline.py`；逐帧 `session_trace.py`）
- 单位：一次 walk→stand 交接，之前 3 s 内推过杆且这一推 ≥ 0.3 s，交接那一拍倾角 ≤ 30°；不算带边来回 6 次、交接时已栽 1 次、同一次松杆里的反复切换 2 次。
  结局窗口 = 交接后 1.5 s，到记录断开 / 技能开始 / 下一次交接为止。
- **19 次里 2 次栽（>30°）= 10.5%，两次都倒地**；越过 30° 的时刻 0.54 / 0.78 s。没栽的 17 次最大倾角 p50 7.2°、最大 10.1°。
  回中 → 交接 间隔 p5 / 中位 / p95 = 80 / 120 / 462 ms（现役固件不是“当拍”，是回中后 2–3 拍）。
- 交接那一拍的中位数（栽 2 ｜ 没栽 17）：前倾 2.38° ｜ 0.40°；前 0.1 s 最大前倾 3.67 ｜ 1.09；腿目标跳变均值 0.29 ｜ 0.14 rad；walk 腿动作 0.49 ｜ 0.28；
  **腿关节速度 rms 3.86 ｜ 1.28 rad/s**；这一推 0.75 ｜ 1.92 s；摇杆幅度 0.28 ｜ 0.25（请求指令，满杆 ≈ 0.31）。
- 腿速分档：交接前一拍腿速 rms > 2.5 rad/s 的 4 次里栽 2（都倒），≤ 2.5 的 15 次里 0（Fisher 双侧 p ≈ 0.03；n 小，只当佐证）。

**(6) 第一次摔的全速率轨迹（23:10:42.96 交接；`session_trace.py s1_baseline_oldrule 23:10:41.5 23:10:48.5 3`）**
- 推杆 0.6 s（摇杆 0.28）→ 回中 → 第 3 拍交给 stand（前倾 1.1°，但腿还在动：腿速 rms 4.47 rad/s、腿目标每拍还在变 0.53 rad）。
- 交接后躯干在 6° 左右稳了 0.55 s；23:10:43.63–43.81 的 0.18 s 里前倾从 10° 到 55°（陀螺 y 峰值 8.47 rad/s）；43.8–45.0 在 43–71° 之间来回 1.2 s（最低舵机电压掉到 6.7 V）；
  **45.07 回到 6°**，稳到 45.9；46.08–46.27 再次前栽到 62°，之后在 34–78° 里出不来，46.45 固件判 `stand_fallen`。
- 第二次摔（23:11:13.16 交接：前倾 3.7°、腿速 3.25 rad/s）：0.54 s 后到 30°，用户 0.52 s 时去推杆（推那一刻已 30°），侧翻到 115°。
- 读法：与 §8.13 / §8.20 一致 —— 交接那一拍腿还在大幅摆动 + 躯干前倾 → 0.5–0.8 s 内前栽。这次多看到一层：真机会“栽到 70° 又救回来站 1 秒”，但救回是暂时的。

**(7) 两晚合起来：松手落在走线“起步段”最危险**（`push_bins.py` → `push_bins.txt`；历史 = `handover_real.py --tag legacy` → `handover_real_legacy.txt`）

| 这一推推了多久 | 历史黑匣子（12-13，112 次交接） | 今晚 s1（19 次） |
|---|---|---|
| < 0.8 s | 13 次，栽 3（23%） | 3 次，栽 1 |
| 0.8–1.2 s | 19 次，栽 5（26%） | 3 次，栽 1 |
| 1.2–2.0 s | 16 次，栽 1（6%） | 5 次，栽 0 |
| ≥ 2.0 s | 64 次，栽 4（6%） | 8 次，栽 0 |
| **< 1.2 s 合计** | **32 次，栽 8 = 25%** | **6 次，栽 2 = 33%** |
| **≥ 1.2 s 合计** | **80 次，栽 5 = 6.2%** | **13 次，栽 0** |

交接那一拍的前倾（历史）：≤ 0° 60 次栽 1（2%）；0–3° 36 次栽 5（14%）；≥ 3° 16 次栽 7（44%）。腿动作（历史）：< 0.3 49 次栽 1（2%）；0.3–0.4 27 次栽 4（15%）；≥ 0.4 36 次栽 8（22%）。
- 历史数据按交接重数：112 次里 13 次栽（11.6%，全倒）—— 与早先的“104 次里 8 次 0.6 s 内摔 + 5 次 1.1–1.3 s”一致，没有被低估。
- 推断（数据相关，不是因果证明）：走线策略起步的头 1 s 是前冲 + 第一步大摆（今晚轨迹里 walk 起步那一拍陀螺 y 1.2 rad/s、腿目标每拍变 0.3–0.6 rad）；
  这时松手，交给 stand 的是“躯干正往前、腿正抬起”的鸭子。
- 马上能用的：**推杆别一点就松，推满 1.5–2 s 再回中**（操作侧，零成本）；固件侧仍然是“停稳再交”（dwell + 前倾 / 腿动作闸门）。

**(8) 出数工具改了两轮，中间差点报错一个数**（`release_real.py` v2 / v3 / v3b / v3c；新写 `handover_real.py` 三版 + 小修 1–7）
- `release_real.py` 按“回中”数：第一版要求摇杆一拍之内从 >0.10 跳到 ≤0.05，实测摇杆是慢慢回来的（0.31 → 0.26 → 0.00），41 次里只有 5 次接上了交接 → 改滞回状态机（v3）；
  又发现“回中”这个单位本身不对（同一次交接被数 3–4 遍，另有十几次摇杆只回到 0.05–0.10、固件根本没交接）。
- 改成以交接为单位。第一版把“1.5 s 内又推了杆”的截断 → 摔的正好都在被截断的那批里（用户看见栽了会去推杆）；第二版加“离上一次交接不到 1.5 s 不另算” → 漏掉两次摔
  （23:06:07、23:34:17：松杆 → 站稳 → 1 秒后又一推一松，第二次交接后面就摔）；第三版每次交接都算、结局算到下一次交接为止。
- **差点报错的数**：第三版在历史数据上报“112 次交接 21 次栽（18.8%）”，我一度以为早先的 8/104 是低估。逐条看轨迹（`diag_fall_vs_handover.py`、`diag_fall_missed.py`、`diag_window_short.py`）：
  多出来的 12 次是松杆后 0.6–0.8 s 用户按了 X 键（策略名变成 `roulade`），倾角是技能自己翻出来的。结局窗口改成在技能开始处截断后回到 13 次。
  **教训同守则 §4：换一个统计口径，先拿已知答案的数据对一遍再用。**
- 回归：`release_real.py --legacy-smoke` 在旧数据上仍是 115 次回中 / 8 次摔 / 跳变 0.19 / 0.41 / 抖动 0.23。

**(9) 队列 5 到 23:39 的进度**（`decel_fall/q5.log`；表见 8.20 (6)）：r17u_250 … 1499 的实测范围内环路已出（链摔最大 4.2–10.4%、接手最大 2.1–12.5%），起身标称档最低 92.2–95.3%（1499 在跑）；
r17v 六个存点的重项排在后面，约 01:30 出完。

**(10) 下一步（不变，只多了三条前置）**：充满电（仪表盘 ≥ 8.2 V）→ 开机后 `session_tap.py start s3_<条件名>` → 第 0 步标定（固件 v4 + `ROBOTD_STANDING_DWELL_TICKS=250`，需用户点头）→ 定阈值 → 2×2 对照。
三条前置：① 用户操作：每次推满 1.5–2 s 再松（另留一组“一点就松”的当对照，不要混在一起）；② 现役固件下抽头用 `t_ns` 去重，换固件 v4 后自动改用 `loop.ticks`；
③ 上机期间隔一段 `session_tap.py pull` 一次，免得 stuck 小事件把黑匣子的 50 个上限挤满。
"""
SEC8 = SEC8.replace("<!-- SEC8-END -->", "\n" + SEC821.rstrip("\n") + "\n<!-- SEC8-END -->")
'''

ANCHOR_R = 'R.write_text("\\n".join(lines), encoding="utf-8")\nprint("README patched")'
GEN_R = r'''
# ---- 2026-12-14 23:47 (§8.21): 鸭子第一次上机 (放在最后) ----
replace_sub(
    "  - 待做：① ",
    "**未上机，部署必须用户在场**；顺序 = **第 0 步 标定**：",
    "**未上机，部署必须用户在场**（12-14 深夜第一次上机记录见 §8.21：黑匣子 v4→v5 已上机、会话抽头已建、现役固件同场 19 次交接栽 2 次 —— 低电量下做的，不算基线；"
    r"出数改用 `decel_fall\handover_real.py --raw decel_fall\sessions\<会话>\tap --raw …\blackbox --tag <条件> --rows`，以交接为单位）；顺序 = **第 0 步 标定**：")
replace_sub(
    "  - 待做：① ",
    r"出数 `decel_fall\release_real.py --from <上机时间> --tag <条件>`",
    r"出数 `decel_fall\release_real.py --raw … --dwell 250 --tag <条件>`（量 dwell 那一段）")
replace_sub(
    "  - 待做：① ",
    r"② 鸭子开机后按 12-14 记录 §7.6/§8.8/§8.9/§8.13 实测，**优先全速率录一次高速松杆**（黑匣子 v4 + v5：`中控页面/calib-panel/patch_blackbox_v5.py`：订阅 hz=0 不抽稀、记 `loop.ticks`、同一拍去重；本机副本已验证，未上机）",
    "**黑匣子 v4 + v5 已于 12-14 23:00 上机**（§8.21 (2)；现役固件 843362f8 的帧里没有 `loop.ticks`，v5 的同一拍去重在换固件 v4 之前不生效，会话抽头改用 `t_ns`）；"
    "全速率记录已拿到（s1：19006 帧，含两次松杆后摔倒的 20 ms 轨迹）")
replace_sub(
    "  - 待做：① ",
    "评测队列 4 已于 18:04 停（§8.20）；run17u / run17v 的存点按新主指标重写评测流程后再评。上机必须用户在场。",
    "评测队列 4 已于 18:04 停；run17u / run17v 已跑完，存点由队列 5（`decel_fall\\queue5_eval.py`，进度 `decel_fall\\q5.log`）按新主指标评，结果见 §8.20 (6) 的表。"
    "**12-14 深夜追加（§8.21）：上机前先充满电（今晚空载 7.95 V，站立开策略 7.56 → 7.25 V，23:14 整机断电无关机记录）；**"
    "**操作侧马上能用的一条：推杆别一点就松，推满 1.5–2 s 再回中 —— 两晚合计推杆不到 1.2 s 就松手 栽 25%（历史 8/32）对 6%（5/80）。**上机必须用户在场。")
replace_sub(
    "| 电源 |",
    "充电器 8.07V 假满电疑问待查",
    "充电器 8.07V 假满电疑问待查；**12-14 深夜（§8.21 (4)）：这块电池空载仪表盘口径 7.95 V，站起并开策略 7.56 V，几分钟后 7.39 → 7.25 V（最低舵机 6.8 V）；"
    "23:14:20–23:15:00 整机断电、日志无任何关机记录 —— 上机前先充满（建议仪表盘 ≥ 8.2 V），< 7.8 V 不开工**")
replace_sub(
    "| 步态/站立（kissqy 自训模型） |",
    '**run17u / run17v 在训**（从 run17s_1499 出发加增益 / 延迟随机化 + 训练里“栽一下 = 摔”）。',
    @@TAIL_NEW@@)
'''


TAIL_OLD = '**run17u / run17v 在训**（从 run17s_1499 出发加增益 / 延迟随机化 + 训练里“栽一下 = 摔”）。'
TAIL_NEW = ('**run17u / run17v 已跑完**（从 run17s_1499 出发加增益 / 延迟随机化 + 训练里“栽一下 = 摔”；存点由队列 5 评，§8.20 (6)）。'
            "**12-14 深夜第一次上机（§8.21）**：黑匣子 v4→v5 上机 + 会话抽头（50 Hz、20 ms 一帧，带关节速度 / 陀螺 / 摇杆指令）；现役固件同场 19 次松杆交接栽 2 次"
            "（低电量，不算基线）；第一次摔的全速率轨迹：交接时腿速 rms 4.5 rad/s，稳 0.55 s 后 0.18 s 内前栽到 55°，救回到 6° 站 1 秒，再栽倒地。"
            "**两晚合计：推杆不到 1.2 s 就松手 栽 25%（8/32）对 ≥ 1.2 s 的 6%（5/80）；交接那一拍前倾 ≥ 3° 栽 44%（7/16）。**固件 v4 仍未上机。")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    s = G.read_text(encoding="utf-8")
    if "SEC821 = r" in s:
        print("已打过, 不重复")
        return
    for a in (ANCHOR_J, ANCHOR_R):
        assert s.count(a) == 1, "锚点应恰好 1 次 (%.50r), 实际 %d 次 —— 未做任何修改" % (a, s.count(a))
    # 生成器里原有的那一步 (步态行) 的"新文字"末尾要跟着改, 否则重跑时它的断言 (新文字还在行里) 会失败
    assert s.count(TAIL_OLD) == 1, "步态行旧尾巴应恰好 1 次, 实际 %d 次" % s.count(TAIL_OLD)
    gen_r = GEN_R.replace("@@TAIL_NEW@@", repr(TAIL_NEW))
    bak = G.with_name(G.name + ".bak-sec821-" + datetime.now().strftime("%Y%m%d-%H%M%S"))
    shutil.copy2(G, bak)
    s = s.replace(TAIL_OLD, TAIL_NEW)
    s = s.replace(ANCHOR_J, ANCHOR_J + GEN_J).replace(ANCHOR_R, gen_r.lstrip("\n") + "\n" + ANCHOR_R)
    G.write_text(s, encoding="utf-8")
    py_compile.compile(str(G), doraise=True)
    t = G.read_text(encoding="utf-8")
    assert t.count("SEC821 = r") == 1 and t.count('SEC821.rstrip("\\n")') == 1 and t.count(TAIL_NEW) == 2, "落盘复核失败"
    print("已打补丁: %s (备份 %s)" % (G.name, bak.name))


if __name__ == "__main__":
    main()
