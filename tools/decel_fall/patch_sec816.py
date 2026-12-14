#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""补丁 (2026-12-14 09:55): 给 patch_journal_sec8.py 追加 §8.16 (上机前的仿真预检: v3 倾角闸门太紧 → 固件 v4; run17s 首存点)
+ README 三处 (在训行 / 待做 ① / 步态站立行)。可重复执行。
守则 §1: 落盘执行; 锚点 assert; 备份; py_compile; 打完 grep 复核。反斜杠: 目标源码里 r"" 块内要的是单个反斜杠, 这里全部用原始字符串写。
用法: python patch_sec816.py   然后 python patch_journal_sec8.py
"""
import py_compile
import shutil
import sys
from datetime import datetime
from pathlib import Path

P = Path(r"E:\duck_work\decel_fall\patch_journal_sec8.py")
BS = chr(92)
ESC_N = BS + "n"


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    s = P.read_text(encoding="utf-8")
    if "SEC816" in s:
        print("已经打过, 不重复")
        return
    bak = P.with_name(P.name + ".bak-sec816-" + datetime.now().strftime("%Y%m%d-%H%M%S"))
    shutil.copy2(P, bak)

    def rep(old, new):
        nonlocal s
        assert s.count(old) == 1, "锚点应恰好 1 次: %r (%d)" % (old[:50], s.count(old))
        s = s.replace(old, new)

    anchor = ('SEC8 = SEC8.replace("<!-- SEC8-END -->", "' + ESC_N + '" + SEC815.rstrip("' + ESC_N + '") + "' + ESC_N + '<!-- SEC8-END -->")\n')
    rep(anchor, anchor + 'SEC816 = r"""' + SEC816_BODY.rstrip("\n") + '\n"""\n'
        'SEC8 = SEC8.replace("<!-- SEC8-END -->", "' + ESC_N + '" + SEC816.rstrip("' + ESC_N + '") + "' + ESC_N + '<!-- SEC8-END -->")\n')
    wr = 'R.write_text("' + ESC_N + '".join(lines), encoding="utf-8")\nprint("README patched")\n'
    rep(wr, README_SRC + wr)

    P.write_text(s, encoding="utf-8")
    py_compile.compile(str(P), doraise=True)
    c = P.read_text(encoding="utf-8")
    for key in ("SEC816", "### 8.16 ", "robotd_d382445a_dwell_axes_calm", "ROBOTD_STANDING_DWELL_CALM_TICKS", "release_probe.py",
                "299 过 / 24 败 / 8 忽略", "r17s_250", "先标定"):
        assert key in c, key
    assert c.count("SEC8 = SEC8.replace(") == 9, c.count("SEC8 = SEC8.replace(")
    print("已打补丁: %s (备份 %s)" % (P, bak.name))


SEC816_BODY = r'''### 8.16 09:30–09:55：上机前的仿真预检——"回中后 walk 站定侧倾 ≈3.8°"，v3 的倾角闸门会把 92–95% 的松杆挡到兜底 → 固件 v4；run17s 首存点

**(1) 仿真松杆探针**（`decel_fall/release_probe.py`：在役走线复合体 comp0，标称舵机，N=128；指令 vx 行驶 4 s 后归零 5 s；步长 0.02 s）：

| 松杆后第几拍 | 站直（前倾、侧倾都 ≤3°） | 腿动作 ≤0.45 | 前倾° p5 / 50 / 95 | 侧倾° p5 / 50 / 95 | 前速 p50 (m/s) |
|---|---|---|---|---|---|
| 1（vx=0.4） | 45% | 16% | −4.7 / −0.4 / 2.8 | −4.8 / 0.0 / 4.8 | 0.28 |
| 5 | 32% | 71% | −4.3 / 1.0 / 5.6 | −2.9 / 2.6 / 7.2 | 0.21 |
| 25（0.5 s） | 8% | 66% | −6.0 / −1.1 / 7.6 | 1.9 / 5.0 / 10.9 | 0.12 |
| 50（1 s） | 8% | 85% | −4.0 / 0.0 / 7.2 | 1.8 / 3.9 / 9.0 | 0.00 |
| 100（2 s） | 5% | 91% | −2.3 / 0.6 / 2.8 | 2.8 / 3.8 / 5.1 | 0.00 |
| 250（5 s） | 5% | 93% | −2.6 / 0.6 / 2.3 | 2.7 / 3.7 / 4.8 | 0.00 |

vx=0.2 那一档同形：站直占比 52% → 45%（第 5 拍）→ 6%（第 25 拍）→ 6%（第 250 拍）；侧倾在第 100 拍 3.0 / 3.8 / 4.7°；腿动作 ≤0.45 的占比 96%。
读出来的四件事：
- **腿动作降得快**：回中后 0.1 s 就有 71%（vx=0.4）/ 96%（vx=0.2）降到 0.45 以下，2 s 后 91–95%；250 拍内一直没降下来的 0%。
- **前倾会回来**，但前 1 s 有一次向前的晃（p95 在 0.5 s 时 +7.6°，2 s 才收到 +2.8°；1 s 内最大前倾 p95 12.8°，vx=0.4）。
- **站定后躯干稳定地偏向一侧**：侧倾中位 +3.7–3.8°（p5 2.7、p95 4.8），两个速度档一样，前倾中位 +0.6°。所以"两面都 ≤3°"在第 25 拍以后只有 5–8% 的 env 满足 ——
  **v3 的倾角闸门（8.14）在仿真里会把 92–95% 的松杆一直挡到 250 拍兜底**，等于没有闸门（8.14 列的风险 ① 成立）。
- 首次"站直"的拍数中位是 1–3，但站直之后 1 s 内保持站直的占比中位只有 12–14% —— 回中后躯干还在摆，**某一拍恰好过零不等于停稳**。
- walk 自己带零指令撑 5 s：松杆期间摔 5.5%（vx=0.4）/ 1.6%（vx=0.2）；前速 1 s 内衰减到 0。
口径提醒：仿真走线比真机慢、姿态不同（8.9）；这些数字说明的是闸门逻辑的问题，不是真机预测。

**(2) 真机对照**（`walk_lean_stats.py`，黑匣子 policy=="walk" 的 8753 帧 ≈ 8.8 分钟）：前倾 p5 / 50 / 95 = −2.8 / −0.1 / +3.6°；**侧倾 −4.9 / +0.9 / +6.6°**；
|侧倾| >3° 的帧占 45%，>6° 占 10%，两面都 ≤3° 只占 49%；各事件文件行驶段侧倾中位 0–1°（行驶时不偏一侧）。
真机"回中后 walk 带零指令"的站定姿态**没有数据**（旧固件回中当拍就切 stand）—— 只能上机量（见 (5)）。

**(3) 闸门变体在真机 104 次交接上的表现**（`gate_variants.py`；"放行" = 松杆那一拍就满足条件，可以交给 stand 槽）：

| 放行条件 | 挡掉（摔 / 全部） | 放过（摔 / 没摔） | 放过去的摔率 |
|---|---|---|---|
| 无（旧规则） | 0 / 0 | 8 / 96 | 7.7% |
| 两面 ≤3°（v3） | 7 / 67 | 1 / 36 | 2.7% |
| 前倾 ≤3°（只管往前） | 6 / 16 | 2 / 86 | 2.3% |
| **前倾 ≤3° 且 侧倾 ≤6°** | **7 / 32** | **1 / 71** | **1.4%** |
| 前倾 ≤3° 且 侧倾 ≤8° | 7 / 22 | 1 / 81 | 1.2% |
| 前倾 ≤4° 且 侧倾 ≤6° | 5 / 24 | 3 / 77 | 3.8% |
| 侧倾 ≤6°（只管侧倾） | 2 / 17 | 6 / 81 | 6.9% |

侧倾放到 6° 挡住的摔一样多（7/8），放行的没摔交接从 36 次增加到 71 次；前倾不能放到 4°。
摔的 8 次逐一（前倾 / 侧倾）：6 次前倾 ≥3°（3.1–5.1°，其中 1 次还带 8.4° 侧倾），1 次侧倾 9.5°，1 次前倾 1.6° / 侧倾 2.0°（两面闸门都放过它）。

**(4) 固件 v4**（补丁 `decel_fall/patch_fw_v4.py` + `patch_fw_v4b.py`；改前备份 `robotd/src/*.bak-v4-20261214-094327`，v3 源码另存 `fw_backup_20261214/src_v3/`）：
- **是什么**：在 v3 的 dwell + 动作闸门 + 倾角闸门上，① 倾角闸门前倾、侧倾分开设阈值，前倾只挡"往前栽"；② 闸门要**连续若干拍**都满足才交。
- **配置**（都只在 dwell > 0 时起作用；不设新变量时与 v3 行为完全相同）：
  `ROBOTD_STANDING_DWELL_FWD_DEG`（前倾上限，单向；0 = 该轴用旧的对称闸门）、`ROBOTD_STANDING_DWELL_LAT_DEG`（侧倾上限，双向；0 = 同上）、
  `ROBOTD_STANDING_DWELL_CALM_TICKS`（连续稳定拍数；0 = 1 拍，即 v3）。`ROBOTD_STANDING_DWELL_TILT_DEG` 保留为"没单独设的那个轴"的对称闸门。
- **实现**（`robotd/src/control.rs`）：`trunk_upright` → `trunk_within(gravity, fwd_deg, fwd_one_sided, lat_deg)`；
  `standing_after_dwell(…, calm_needed, &mut calm_run)`：`calm_run` 在"有闸门 且 本拍稳 且 摇杆在带内"时累加，否则清 0，`calm_run ≥ calm_needed`（0 按 1）才算闸门打开；
  `Controller` 新字段 `standing_dwell_fwd_deg` / `standing_dwell_lat_deg` / `standing_dwell_calm_ticks` / `stand_calm_ticks`（getter / setter / carry_over / reset 清计数），
  `lean_gate()` 给出每个轴实际生效的阈值。`main.rs`：三个环境变量、解析、启动日志那一行带上 `standing_dwell_fwd_deg=… standing_dwell_lat_deg=… standing_dwell_calm_ticks=…`。
- **测试**（测试机，`decel_fall/fw_v4_vm.log`）：新增 6 个测试（其中 `trunk_within_measures_each_lean` 替换了 v3 的 `trunk_upright` 测试，净增 5 个），全过 —— 纯逻辑
  `trunk_within_measures_each_lean`（对称 / 分轴 / 单轴 / 非法重力）、`a_gate_needs_calm_ticks_in_a_row`；端到端（`--ignored`）`a_calm_run_hands_over_only_after_calm_ticks_in_a_row`、`per_axis_lean_gates_hold_only_what_they_are_set_to`（侧倾 4° 过、前倾 4° 挡、后仰 4° 放）；解析 2 个。
  原有 dwell / 闸门测试按新签名机械更新（21 处调用）后原样通过 = 不设新变量时行为不变；setter / carry_over 端到端测试补了 v4 字段的断言。
  过滤 `control::tests`：13 过 / 8 忽略，`--ignored` 8 过；`standing_dwell_tests`：11 过。
  **全套回归：299 过 / 24 败 / 8 忽略**（v3 296 / 24 / 6），**24 个失败名单逐名与基线相同**（`diff /root/fail_base.txt /root/fail_v4.txt` 为空）。
  第一次跑测试链时测试代码有一处编译错（闭包要改 sensors 没声明 mut），改掉后重跑。
- **交叉编译**：14 s，1 条弃用链接选项警告 → `E:/duck_work/fw_backup_20261214/robotd_d382445a_dwell_axes_calm`，6794160 字节，sha256
  `d382445abe05f198d818d44e0dbe26d4c2eff5256e76b02dbb74e12240b681f0`，AArch64 ELF，与构建产物逐字节相同；内含三个新环境变量名（v3 二进制里 0 处）。v1 / v2 / v3 三个文件保留。
- **未上机，部署必须用户在场。**

**(5) 上机顺序（修订，替换 8.14 的 A/B/C）**——先量再定阈值：
- **第 0 步 · 标定**：v4 二进制 + `ROBOTD_STANDING_DWELL_TICKS=250`、不设任何闸门 → 摇杆回中后 walk 接着控满 5 s 再交。≥ 30 次松杆（慢 / 中 / 快），黑匣子 v4 + v5 记录。
  要量的是真机版 (1)：回中后 walk 多快停住、腿动作多快降下来、站定姿态的前倾 / 侧倾是多少、5 s 内摔几次。
  **这一步有风险**：walk 可能原地踏步 5 s，也可能像仿真那样 5% 左右的快速松杆会摔 —— 清空场地、先软垫、电压 ≥ 7.8 V、用户在场。
  若"walk 自己撑 5 s"的摔率不低于旧规则（8/104），"停稳再交"这个前提在真机上就不成立，要改方向。
- **第 1 步 · 定阈值**：用标定数据按 (3) 的口径选 `FWD_DEG` / `LAT_DEG` / `ACTION_MAX` / `TICKS` / `CALM_TICKS`，目标是 ≥ 80% 的松杆在 1–1.5 s 内交出去。草案：`TICKS=25`、`FWD_DEG=3`、`LAT_DEG=6`、`CALM_TICKS=10`、`ACTION_MAX=0.45`。
- **第 2 步 · 对照**：旧规则（基线 8/104）对 闸门规则，每条件 ≥ 60 次松杆（含高速），`handover_feats.py --from <上机时间> --tag <条件>` 出同口径摔率表。
- **回退**：删 drop-in 重启 = 新二进制的默认 = 原规则；要回旧二进制用部署前的备份。

**(6) run17s 首存点**（09:44:52 落盘，队列 4 09:46:58–09:48:15 评）：
- **真机输入开环**（主判据）：摔的 **6/8** 翻转（在役件 8/8；热启动源 r17n_500 8/8），抖动中位 0.72（在役件 1.03），9 帧 |a| 最大中位 2.20；没摔的 3/96 翻转（在役件 17/96）。**门 ≤ 1/8 未过。**
- **交接电池**（256 env，从真机交接姿态出发 1.5 s）：训练噪声 摔 0.4% / 翻转 30.1% / 抖动 0.404（在役件 13.3% / 61.3% / 0.564）；有色 σ4·τ150ms 0.4% / 25.0% / 0.387（8.2% / 55.1% / 0.522）；无额外噪声 0.0% / 31.6% / 0.411（2.0% / 47.7% / 0.486）。
  仿真里的翻转率减半、摔几乎没了 —— 训练在按设计起作用；真机输入上的翻转从 8/8 到 6/8，还差得远。环路门结果待出。训练第 293 迭代时平均奖励 54.3（只做健康监测）。
- 同一轮里 r17r_500：真机输入开环 6/8，交接电池翻转 70–73%（比在役件差）→ r 线收口。
'''

README_SRC = r'''# ---- 2026-12-14 09:55 (§8.16): 仿真预检 → 固件 v4; 上机顺序改为先标定; run17s 首存点 (放在最后, 覆盖前面同一行的改写) ----
replace_sub(
    "| 步态/站立（kissqy 自训模型） |",
    "自动评 run17s（交接态重置池，09:20 开训，§8.15）/ run17q",
    "自动评 run17s（交接态重置池，09:20 开训，§8.15；**首存点 250**：真机输入开环 摔的 6/8 翻转 —— 未过 ≤ 1/8 的门；交接电池翻转 30% / 25% / 32% 对在役件 61% / 55% / 48%，§8.16 (6)）/ run17q",
    optional=True)
replace_sub(
    "| 步态/站立（kissqy 自训模型） |",
    "鸭子开机后做 全速率记录 + dwell/倾角/动作闸门对照（每条件 ≥60 次松杆）+ 舵机阶跃；",
    "鸭子开机后做 全速率记录 + 舵机阶跃 + **先标定再对照**（§8.16：仿真里回中后 walk 站定侧倾 ≈3.8°，v3 的“两面 ≤3°”闸门会把 92–95% 的松杆挡到 5 s 兜底 → "
    "**固件 v4**：前倾 3° 单向 / 侧倾 6° / 连续稳定拍数，`fw_backup_20261214\\robotd_d382445a_dwell_axes_calm`，未上机）；",
    optional=True)
replace_line(
    "  - 🔄 在训（12-14）：",
    r"  - 🔄 在训（12-14）：**run17s**（09:20 起，1500 迭代、每 250 存点；热启动 r17n@500；`E:\duck_work\launch_run17s.py`）—— **交接态重置池**：每次重置 25% 的 env 从"
    r"“真机松杆那一拍”出发（104 次真机交接的姿态 / 重力 / walk 上一拍动作 + 差商估的关节速度、倾角变化率、触地高度；根线速度 U(0.05, 0.6) m/s），"
    r"动作变化率惩罚从第 0 拍固定 −0.6，关节速度观测噪声 AR(1) σ∈U(1,8)·τ∈U(5,250 ms) 保持；不加增益 / 延迟随机化（启动证据见 12-14 记录 §8.15）。"
    r"**首存点 250（§8.16）**：真机输入开环 摔的 6/8 翻转（门 ≤ 1/8，未过；在役件 8/8），交接电池翻转 30% / 25% / 32%（在役件 61% / 55% / 48%），等 500 及以后的存点。"
    r"**已停**：run17k（06:07）、run17m（07:35）、run17q（08:54，1233 迭代）、run17r（09:17，831 迭代；r17r_250 环路门链摔 66.7% 未过，r17r_500 真机输入 6/8、交接电池翻转 70–73%）"
    r"—— k/m/n/q/r 的存点没有一个过得了环路门，在真机输入上都照样翻转 4–8/8。"
    r"**自动评测队列 4**：`E:\duck_work\decel_fall\queue4_eval.py`（等落盘 → 导 ONNX → **真机输入开环翻转 + 交接电池（三种噪声）** → 13 变体探针 → 两张表都过才回放 + 起身；"
    r"run17s 优先，run17q / run17r 只评盘上已有的存点；进度 `decel_fall\q4.log`，改脚本后重启不会清掉历史）。run17p（阻尼维度）不启动。")
replace_line(
    "  - 待做：① ",
    r"  - 待做：① **固件“停稳再交”上机（主解法，修订见 §8.16 (5)）**：v4 二进制 `fw_backup_20261214\robotd_d382445a_dwell_axes_calm`（v1/v2/v3 保留），**未上机，部署必须用户在场**；"
    r"顺序 = **第 0 步 标定**：`ROBOTD_STANDING_DWELL_TICKS=250`、不设闸门 → walk 带零指令控满 5 s，≥ 30 次松杆（慢 / 中 / 快），量真机的“回中后多快停稳、站定姿态的前倾 / 侧倾、5 s 内摔几次”"
    r"（有风险：可能原地踏步或摔 → 清场地、软垫、电压 ≥ 7.8 V）→ **第 1 步 定阈值**（草案 `TICKS=25`、`FWD_DEG=3`、`LAT_DEG=6`、`CALM_TICKS=10`、`ACTION_MAX=0.45`，目标 ≥ 80% 的松杆 1–1.5 s 内交出）"
    r"→ **第 2 步 对照**：旧规则（基线 8/104）对闸门规则，每条件 ≥ 60 次松杆（含高速），`handover_feats.py --from <上机时间> --tag <条件>`"
    r" ② 鸭子开机后按 12-14 记录 §7.6/§8.8/§8.9/§8.13 实测，**优先全速率录一次高速松杆**（黑匣子 v4 + v5：`中控页面/calib-panel/patch_blackbox_v5.py`："
    r"订阅 hz=0 不抽稀、记 `loop.ticks`、同一拍去重；本机副本已验证，未上机）——量真实的关节速度观测、陀螺/重力振动、`applied_target_filters`/缩放/电压适配配置、"
    r"舵机 RAM 50 实际 P；单关节阶跃标定 ③ **重训 run17s（09:20 起，§8.15/§8.16）**：验收只认行为 —— (a) 真机输入门 `handover_openloop_cand.py` 在 8 次真机摔的交接输入上翻转 ≤ 1/8"
    r"（在役件 8/8，r17s_250 6/8）；(b) 交接电池（`verify_handover_reset.py`，256 env 从交接态出发 1.5 s）在役件基线：训练噪声 摔 13.3% / 翻转 61%，"
    r"有色 σ4·τ150ms 8.2% / 55%，无额外噪声 2.0% / 48%（r17s_250：0.4% / 30%，0.4% / 25%，0.0% / 32%）；(c) 仿真门照旧（环路 7 变体 + 白噪声 4 变体链摔 ≤5%/接手 ≤10%、回放 ≤15%、起身两档 ≥70%）。"
    r"队列 4 自动跑 (a)(b)(c)，结果 `decel_fall\q4.log`。三条都过才谈上机，且上机必须用户在场。run17q / run17r 已停。"
    r" ④ 走线：真机稳定，暂不动 ⑤ `acceptance_pipeline.py` 是走线专用，StandUp 存点用 `decel_fall\stand_slot_verdict.py`")
'''

if __name__ == "__main__":
    main()
