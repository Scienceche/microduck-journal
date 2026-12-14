#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""补丁 (2026-12-14 09:40): 给 patch_journal_sec8.py 追加 §8.15 (run17s: 交接态重置池; 环境自检抓到的错; 在役策略交接基线; run17q/r 停)
+ README 三处 (在训行 / 待做 ③ / 步态站立行)。可重复执行。
守则 §1: 落盘执行; 锚点 assert; 备份; py_compile; 打完 grep 复核。反斜杠: 目标源码里 r"" 块内要的是单个反斜杠, 这里全部用原始字符串写。
用法: python patch_sec815.py   然后 python patch_journal_sec8.py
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
    if "SEC815" in s:
        print("已经打过, 不重复")
        return
    bak = P.with_name(P.name + ".bak-sec815-" + datetime.now().strftime("%Y%m%d-%H%M%S"))
    shutil.copy2(P, bak)

    def rep(old, new):
        nonlocal s
        assert s.count(old) == 1, "锚点应恰好 1 次: %r (%d)" % (old[:50], s.count(old))
        s = s.replace(old, new)

    # §8.15
    anchor = ('SEC8 = SEC8.replace("<!-- SEC8-END -->", "' + ESC_N + '" + SEC814.rstrip("' + ESC_N + '") + "' + ESC_N + '<!-- SEC8-END -->")\n')
    rep(anchor, anchor + 'SEC815 = r"""' + SEC815_BODY.rstrip("\n") + '\n"""\n'
        'SEC8 = SEC8.replace("<!-- SEC8-END -->", "' + ESC_N + '" + SEC815.rstrip("' + ESC_N + '") + "' + ESC_N + '<!-- SEC8-END -->")\n')

    # README: 放在最后 (覆盖前面所有对同一行的改写)
    wr = 'R.write_text("' + ESC_N + '".join(lines), encoding="utf-8")\nprint("README patched")\n'
    rep(wr, README_SRC + wr)

    P.write_text(s, encoding="utf-8")
    py_compile.compile(str(P), doraise=True)
    c = P.read_text(encoding="utf-8")
    for key in ("SEC815", "### 8.15 ", "patch_run17s_env2.py", "handover_battery", "2026-12-14_09-20-28_microduck_stand",
                "翻转 ≤ 1/8", "run17s（09:20 起"):
        assert key in c, key
    assert c.count("SEC8 = SEC8.replace(") == 8, c.count("SEC8 = SEC8.replace(")
    assert "VERIFY_HO_ONNX" in c
    print("已打补丁: %s (备份 %s)" % (P, bak.name))


SEC815_BODY = r'''### 8.15 08:55–09:40：训练侧新方案 run17s（交接态重置池）——环境自检抓到自己写的两处错；run17q / run17r 停；在役策略的交接基线

**(1) 重训线收口**：r17r_250 的仿真门 09:01 出结果——环路 7/7 变体链摔最高 66.7%、接手最高 66.7% → 未过；
噪声维白噪声链摔最高 47.9%、接手最高 12.5% → 未过。至此 k / m / n / q / r 五条线的存点没有一个过得了环路门
（n 线 r17n_500 在标称下 0/0，但增益 ×2 下 22.9/20.8%、延迟 12 步 87.5/79.2%），而且在同一批真机输入上都照样翻转 4–8/8（8.13 (3)）。
**run17q 停在 1233 迭代（08:54；存点 250/500/750/1000 保留），run17r 停在 831 迭代（09:14 前后；存点 250/500/750 保留）**，卡让给 run17s。

**(2) run17s 是什么**（`E:/duck_work/launch_run17s.py`；日志目录 `logs/rsl_rl/microduck_stand/2026-12-14_09-20-28_microduck_stand`；1500 迭代、每 250 存点）：
- 热启动 r17n_500（噪声鲁棒性已在权重里），噪声随机化保持（AR(1) σ∈U(1,8) rad/s、τ∈U(5,250 ms)）；**不加**增益 / 延迟随机化。
- **交接态重置池**（`mdp.py` 新 reset 事件 `set_handover_state`，`MICRODUCK_HANDOVER_PROB=0.25`）：每次重置 25% 的 env 从"真机松杆那一拍"出发——
  70% 用真机池 `E:/duck_work/handover_states.json`（104 次去重交接的姿态 + 重力 + walk 最后一拍的原始动作；摔的 8 次重复 3 遍 = 120 条），
  30% 参数化（HOME + 噪声、前倾 U(0,10°) / 后仰 ≤2°、侧倾 ±4°、随机腿动作）。池里的条目另带三样**由数据估出来**的量（判据先校准）：
  - 关节速度：交接帧前后两帧中心差商（`handover_qd_stats.py`），腿部 rms 1.08 rad/s（摔的 1.56、没摔的 1.03；p90 1.83、最大 4.27）；
    安静站立帧同样差商的"噪声底" rms 0.93（含 stand 槽自己的目标抖动）。左 / 右髋俯仰相关 +0.81、两膝 +0.77 —— 两腿同向，不是交替迈步。
  - 躯干倾角变化率（`handover_rate_stats.py`）：摔的 8 次前倾 +17°/s（中位；p25 5.7、p75 26.0），没摔的 −5°/s（p25 −16.7、p75 7.3）；
    但安静站立帧的稳健 σ 已有 14.7°/s、交接帧 19.4°/s —— 散布里按标准差约 76% 是噪声（按方差 57%），摔 / 没摔那 22°/s 的差约 3 个标准误（n=8）。只当分布用。
  - 出生高度：正运动学算"最低的脚正好触地"（`handover_pool_calib.py`）：0.111–0.119 m（HOME 姿态算出来 0.116，与现有站立出生高度 0.11–0.12 对上，修正量 −1 mm）；
    触地时另一只脚离地中位 2.6 mm（p95 7.7 mm）→ **真机交接基本是双脚支撑的蹲姿，不是单脚高抬的迈步**。
  根线速度黑匣子没记，随机 U(0.05, 0.6) m/s（走线指令上限 0.4）。上一拍动作 = walk 最后一拍。
- **动作变化率惩罚**从第 0 拍固定 −0.6（`MICRODUCK_ACTION_RATE_FIXED=-0.6`；原课程 −0.1 → −1.0 @1500 迭代）。

**(3) 环境自检抓到的错**（`decel_fall/verify_handover_reset.py` + `debug_handover_reset.py`；第一版补丁 `patch_run17s_env.py`，修正是 `patch_run17s_env2.py` / `3` / `4`）：
- ① **qvel 槽位算错**：这个模型每个舵机关节后面跟一个 `passive_*backlash` 铰链，根是自由关节——qpos 占 7、qvel 占 6，铰链的 qvel 槽 = qpos 槽 − 1；
  我写成 −7，把 N(0,2) rad/s 的关节速度盖到了根的 6 个速度槽上。逐步记录（每个 reset 事件之后读一次 `sim.qvel`）定位：速度是在 `set_handover_state` 这一步变的，
  之后各步（action_manager.reset / write_data_to_sim / forward / sense）都不再动。**作废**：第一版自检里"交接态 env 前向速度 p50 0.77 / p95 3 m/s、一半 ≤0.05"
  和"在役策略从交接态出发摔 42%、翻转 81%"（起点根速度其实是 ±2 m/s 乱数）。
- ② **上一拍动作被冲掉**：mjlab 的 `reset()` 先跑 reset 事件，之后 `_reset_idx` 调 `action_manager.reset()` 把 `_action` / `_prev_action` 清 0——事件里直接写等于没写
  （第一版自检里"观测 last_action == 动作缓冲区: True"但两者都是 0）。改成事件把动作存在 env 上，给 `action_manager.reset` 套一层，清 0 之后再写回。
- 第二版自己带进来的两处：断言里用了还没赋值的变量（`UnboundLocalError`，第三次自检时暴露）；cfg 里参数化俯仰角速度上限沿用了旧默认 15°/s
  （第一次启动 09:18 的日志是 `pitch_rate=[-25,15]`，改默认值后 09:20 重启，日志 `[-25,30]`；09:18 那个目录只有 model_0，作废）。

**(4) 修后自检**（prob=1.0，N=256，重置 3 次；`verify_handover_reset.log`）：交接态占比 100%；前向速度全部落在 [0.05, 0.60]（p50 0.30–0.33、p95 0.57），
速度方向与机体系 x 的 cos ≥ 0.98；关节角贴真机池（最近邻 <0.25 rad）89–93%；上一拍动作非零 100%（腿最大 |a| 中位 0.41–0.44），`观测 last_action == 动作缓冲区`；
两脚 site 离地 −0.01…+0.01 m。prob=0.25 时交接态 24–29%。

**(5) 在役策略的交接基线**（同一套起点，256 env，1.5 s；"翻转" = 交接后 0.5 s 内腿部目标逐帧 |Δa| 均值 > 0.5；"摔" = 倾角 >45° 持续 0.5 s）：

| 关节速度观测噪声 | 摔 | 翻转 | 抖动中位 | 最大倾角中位 | 末尾倾角中位 |
|---|---|---|---|---|---|
| 训练噪声 AR(1) σ∈U(1,8) | 13.3% | 61.3% | 0.564 | 39.1° | 7.1° |
| 有色 σ4·τ150ms（最能复现真机前栽的那档，§6.6） | 8.2% | 55.1% | 0.522 | 15.9° | 5.6° |
| 无额外噪声 | 2.0% | 47.7% | 0.486 | 10.3° | 1.7° |

真机基线是 104 次松杆摔 8 次（7.7%）。仿真摔率随噪声档位变（2–13%），"仿真复现不了真机的摔"（8.9）没变；能和真机对上的是**翻转**这一列——
在役件在真机输入上开环 8/8 翻转（8.13），这里 48–61%。单批 256 env：摔率标准误约 ±2%，翻转率约 ±3%。
（上一轮 8.13 的候选翻转表是在真机输入上做的开环测试，和这张表的口径不同：那张表是主判据，这张表是训练侧的代理。）

**(6) 启动证据**（`train_run17s.log`，守则 §5）：第 14 行 `[mdp] run17s: set_handover_state active, prob=0.25 states=… v=[0.05,0.6] lean<=10 deg pitch_rate=[-25,30] roll_rate<=30 deg/s qd_std=1`；
第 15 行 `[mdp] run17s: action_rate_l2 weight fixed at -0.6 from step 0`；第 12 行 `[mdp] run17n: actor joint_vel obs noise = AR(1) colored, sigma U(1,8) rad/s, tau U(0.005,0.25) s`；
第 328–329 行 `Loading model checkpoint from: …2026-12-14_02-18-07_microduck_stand/model_500.pt` + `WARM START … common_step_counter 12024 → 0, iteration → 0 (curricula restart; weights/normalizer/optimizer kept)`；
没有 run17k / run17m 行。`params/env.yaml`：`set_handover_state` prob 0.25 / real_frac 0.7 / v 0.05–0.6 / pitch_rate −25…30；`action_rate_weight` = [{step 0, weight −0.6}]，`action_rate_l2.weight` −0.6。
第 20 迭代：平均奖励 39.4、回合长 300（课程从 0 重启，不能和 run17r 后期的 53.8 直接比；奖励只做健康监测）。约 4 s/迭代 → 预计 11:05 跑完，第一个存点 250 约 09:38。

**(7) 验收（只认行为）与队列 4 的改动**（`decel_fall/patch_queue4_run17s.py`，09:21 重启）：
- (a) **真机输入门**：`handover_openloop_cand.py` 在 8 次真机摔的交接输入上翻转 ≤ 1/8（在役件 8/8，k/m/n/q/r 的存点 4–8/8）。
- (b) **交接电池**：`verify_handover_reset.py`（`VERIFY_HO_ONNX=<候选>`）三种噪声下的摔率 / 翻转率，与 (5) 的表比；结果 `decel_fall/handover_battery_<存点>_<噪声>_1_256.json`。
- (c) 仿真门照旧：环路 7 变体 + 白噪声 4 变体链摔 ≤5% / 接手 ≤10%、回放 ≤15%、起身两档 ≥70%。
队列 4 现在对**每个**候选都先跑 (a)(b) 再跑 13 变体探针，结果写 `decel_fall/q4.log`；run17s 的存点排最前，run17q / run17r 只评盘上已有的存点。
第一个跑完 (a) 的是 r17q_750：摔的 4/8 翻转（未过）。小瑕疵：09:22 那一轮 (b) 的结果文件名前缀写错（`verify_handover_reset_handover_battery_*.json`），09:30 已改，只影响 r17q_750 这一个存点的三条记录。

**(8) 如实预期**：
- 交接态里只有姿态和重力是真机实测；关节速度、倾角变化率是 20 Hz 差商估的（噪声占大头），根线速度是随机数。它教给网络的是"从这样的分布出发别翻转、别摔"，不是复现那 104 次交接。
- 重训**不代替**固件 v3 上机对照（8.14）：固件闸门管"尽量不把正在前倾的鸭子交出去"，run17s 管"交出去也接得住"，两者叠加。鸭子没开机，两者都还没在真机上验证。
- 若 run17s 的存点在 (a) 上仍是 4–8/8：说明问题不在"没见过这种起点"，下一步应转向输入侧（真机关节速度 / 重力观测的真实噪声谱，要等全速率记录），而不是继续加迭代。
'''

README_SRC = r'''# ---- 2026-12-14 09:40 (§8.15): run17s 开训; run17q / run17r 已停; 队列 4 加两道交接行为门 (放在最后, 覆盖前面同一行的改写) ----
replace_line(
    "  - 🔄 在训（12-14）：",
    r"  - 🔄 在训（12-14）：**run17s**（09:20 起，1500 迭代、每 250 存点；热启动 r17n@500；`E:\duck_work\launch_run17s.py`）—— **交接态重置池**：每次重置 25% 的 env 从"
    r"“真机松杆那一拍”出发（104 次真机交接的姿态 / 重力 / walk 上一拍动作 + 差商估的关节速度、倾角变化率、触地高度；根线速度 U(0.05, 0.6) m/s），"
    r"动作变化率惩罚从第 0 拍固定 −0.6，关节速度观测噪声 AR(1) σ∈U(1,8)·τ∈U(5,250 ms) 保持；不加增益 / 延迟随机化（启动证据见 12-14 记录 §8.15）。"
    r"**已停**：run17k（06:07）、run17m（07:35）、run17q（08:54，1233 迭代）、run17r（09:14，831 迭代；r17r_250 环路门链摔 66.7% 未过）"
    r"—— k/m/n/q/r 的存点没有一个过得了环路门，在真机输入上都照样翻转 4–8/8。"
    r"**自动评测队列 4**：`E:\duck_work\decel_fall\queue4_eval.py`（等落盘 → 导 ONNX → **真机输入开环翻转 + 交接电池（三种噪声）** → 13 变体探针 → 两张表都过才回放 + 起身；"
    r"run17s 优先，run17q / run17r 只评盘上已有的存点；进度 `decel_fall\q4.log`）。run17p（阻尼维度）不启动。")
replace_sub(
    "| 步态/站立（kissqy 自训模型） |",
    "队列 4 继续自动评 run17q/run17r 存点（进度 `decel_fall",
    "队列 4（09:21 起每个候选先过“真机输入开环翻转 ≤ 1/8”和“交接电池”两道行为门）自动评 run17s（交接态重置池，09:20 开训，§8.15）/ run17q / run17r 存点（进度 `decel_fall",
    optional=True)
replace_line(
    "  - 待做：① ",
    r"  - 待做：① **固件“停稳再交”上机对照（主解法）**：v3 二进制 `fw_backup_20261214\robotd_5b6a0589_dwell_gate_lean`（v1/v2 保留），**未上机，部署必须用户在场**；"
    r"A = `ROBOTD_STANDING_DWELL_TICKS=25` → B = 再加 `ROBOTD_STANDING_DWELL_TILT_DEG=3` → C = 再加 `ROBOTD_STANDING_DWELL_ACTION_MAX=0.45`，"
    r"每个条件 ≥ 60 次松杆（含高速），`handover_feats.py --from <上机时间> --tag <条件>` 出同口径摔率表，与基线 8/104 比（§8.14）"
    r" ② 鸭子开机后按 12-14 记录 §7.6/§8.8/§8.9/§8.13 实测，**优先全速率录一次高速松杆**（黑匣子 v4 + v5：`中控页面/calib-panel/patch_blackbox_v5.py`："
    r"订阅 hz=0 不抽稀、记 `loop.ticks`、同一拍去重；本机副本已验证，未上机）——量真实的关节速度观测、陀螺/重力振动、`applied_target_filters`/缩放/电压适配配置、"
    r"舵机 RAM 50 实际 P；单关节阶跃标定 ③ **重训 run17s（09:20 起，§8.15）**：验收只认行为 —— (a) 真机输入门 `handover_openloop_cand.py` 在 8 次真机摔的交接输入上翻转 ≤ 1/8"
    r"（在役件 8/8，k/m/n/q/r 的存点 4–8/8）；(b) 交接电池（`verify_handover_reset.py`，256 env 从交接态出发 1.5 s）在役件基线：训练噪声 摔 13.3% / 翻转 61%，"
    r"有色 σ4·τ150ms 8.2% / 55%，无额外噪声 2.0% / 48%；(c) 仿真门照旧（环路 7 变体 + 白噪声 4 变体链摔 ≤5%/接手 ≤10%、回放 ≤15%、起身两档 ≥70%）。"
    r"队列 4 自动跑 (a)(b)(c)，结果 `decel_fall\q4.log`。三条都过才谈上机，且上机必须用户在场。run17q / run17r 已停（没有存点过环路门）。"
    r" ④ 走线：真机稳定，暂不动 ⑤ `acceptance_pipeline.py` 是走线专用，StandUp 存点用 `decel_fall\stand_slot_verdict.py`")
'''

if __name__ == "__main__":
    main()
