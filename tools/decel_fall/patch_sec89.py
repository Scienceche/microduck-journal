#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""补丁 (2026-12-14 07:45): 给 patch_journal_sec8.py 追加 §8.9 + README 换线说明 + 表格纳入 r17r / 更多存点。

为什么要打在"补丁脚本"上: 队列 4 每评完一个存点就重跑 patch_journal_sec8.py (第八节整节替换 + README 行替换),
  只改日志/README 本体会被下一次刷新冲掉。本脚本改的是那个脚本, 可重复执行 (已打过则直接返回)。
守则 §1: 落盘 .py 执行; 每处锚点 assert 恰好 1 次; 备份; py_compile; 打完 grep 复核。
用法: python patch_sec89.py   然后 python patch_journal_sec8.py 刷新日志与 README
"""
import py_compile
import shutil
import sys
from datetime import datetime
from pathlib import Path

P = Path(r"E:\duck_work\decel_fall\patch_journal_sec8.py")


def main():
    s = P.read_text(encoding="utf-8")
    if "SEC89" in s:
        print("已经打过, 不重复:", P)
        return
    bak = P.with_name(P.name + ".bak-sec89-" + datetime.now().strftime("%Y%m%d-%H%M%S"))
    shutil.copy2(P, bak)

    def rep(old, new):
        nonlocal s
        assert s.count(old) == 1, "锚点应恰好 1 次: %r (%d)" % (old[:50], s.count(old))
        s = s.replace(old, new)

    # ① 候选表纳入 r17r
    rep('''    files += sorted([("r17n", p) for p in VD.glob("verdict_r17n_*.json")], key=lambda t: int(t[1].stem.split("_")[-1]))
''',
        '''    files += sorted([("r17n", p) for p in VD.glob("verdict_r17n_*.json")], key=lambda t: int(t[1].stem.split("_")[-1]))
    files += sorted([("r17r", p) for p in VD.glob("verdict_r17r_*.json")], key=lambda t: int(t[1].stem.split("_")[-1]))
''')
    # ② 噪声维表: 列按"已有 verdict 的存点"动态生成
    rep('''    cols = [("在役", "deployed"), ("r17k_250", "r17k_250"), ("r17m_250", "r17m_250"),
            ("r17n_500<br>(只做噪声随机化)", "r17n_500"), ("r17q_250<br>(三维随机化)", "r17q_250")]
''',
        '''    cols = [("在役", "deployed")]
    for stem, note in (("r17k_250", "仅增益"), ("r17m_250", "增益+延迟"), ("r17m_500", "增益+延迟"),
                       ("r17n_500", "只做噪声随机化"), ("r17q_250", "三维·从在役权重"), ("r17q_500", "三维·从在役权重"),
                       ("r17q_750", "三维·从在役权重"), ("r17q_1000", "三维·从在役权重"),
                       ("r17r_250", "三维·从 r17n@500"), ("r17r_500", "三维·从 r17n@500"),
                       ("r17r_750", "三维·从 r17n@500"), ("r17r_1000", "三维·从 r17n@500")):
        if (VD / ("verdict_%s.json" % stem)).is_file():
            cols.append(("%s<br>(%s)" % (stem, note), stem))
''')
    # ③ 第八节: run17m 那一条改成"已停", 并在节尾追加 §8.9
    rep('''<!-- SEC8-END -->
"""

s = J.read_text(encoding="utf-8")
''',
        '''<!-- SEC8-END -->
"""
_run17m_old = '- **run17m 继续跑**（作为"不做噪声随机化"的对照，看后续存点会不会自己变得不怕噪声）。'
assert SEC8.count(_run17m_old) == 1, "8.8 run17m 条目锚点"
SEC8 = SEC8.replace(_run17m_old, '- **run17m** 作为"不做噪声随机化"的对照跑到 07:35 停（迭代 1600；存点 250–1500 保留，'
                    '看 500/750/1000 会不会自己变得不怕噪声）。原因与新线见 8.9。')
SEC89 = r"""### 8.9 07:00–07:40：r17q_250 仍怕噪声；回放 + 噪声复现不了真机的摔；静站抖动来源未定；换线 run17r

**(1) r17q_250 全 13 变体评完 → 未过**（`verdicts/verdict_r17q_250.json`）。环路主表比在役件好（kp×2.0 链摔 0/2.1%、
延迟 12 步 33.3/29.2%、kp×3.2 18.8/10.4%），但噪声维白噪声 4 变体链摔最大 50.0%、接手最大 37.5%（在役 0% / 6.2%）；
σ2.5 单独 45.8/50.0%。**从在役权重出发的 r17k_250 / r17m_250 / r17q_250 在 250 迭代都怕噪声**；只有噪声范围更宽的
r17n_500（σ∈U(1,8)·τ∈U(0.03,0.25)）站得住（σ2.5 链摔 0/0%、kp×1.3 下 0/2.1%），但没有增益/延迟裕度
（kp×2.0 27.1/10.4%、延迟 12 步 87.5/79.2%）。

> 有色噪声 σ4·τ150ms 两档对谁都摔 80–90%，**不是候选的问题**：`decel_capture_gate.run` 里行驶段的 walk 复合体（comp0）
> 与 standslot 都是 WrappedNet、共用同一份 OPT，行驶段被加了同样的噪声，不切槽也摔 81–100%（§6.6）。这两档量的是
> walk 槽的噪声敏感性，所以只算余量、不进门（白噪声 σ2.5 下在役件链摔 0% → 行驶段没问题）。

**(2) 回放 + 噪声：仿真复现不了真机的摔**（`real_state_replay.py --jv 2.5`，补丁 `patch_replay_noise.py`；
`replay_noise_deployed_v05.log`、`noise_deployed_jv2.5_s1_summary.json`）。11 次真机减速摔的交接状态，
v_fwd 0.5 m/s × 关节速度 ×1/2/3，σ2.5 白噪声、标称舵机 → 仿真摔 **0% / 0% / 9.1%**，倾角中位 9–12°
（真机 0.3–0.84 s 内全摔）；没摔的 139 次交接 → 仿真 0.7–4.3%。

- 结论：**在最接近真机的仿真条件下，同一个策略从真机摔倒的同一状态出发并不摔** —— 仿真还缺真机交接时的某个触发条件。
  "σ2.5 + kp×1.3"这组"真机条件"只对上了静站（幅度 + 频率），对不上失败。
- 因此验收门（环路 / 噪声 / 回放）是**代理指标**（"对一大片扰动都稳"），不等于"真机不摔"；最终以真机行为评测为准。
  §6.3 当时据仿真否定的"停稳再交"（松杆后先让 velstand 自己刹车）也要重新算数：那个仿真复现不了真机的失败。

**(3) 静站抖动的来源没定：重力观测噪声同样能对上**（`loop_probe.py` 新变体，补丁 `patch_imu_noise_opt.py`，
`imu_noise_calib.log`；在役策略、标称舵机、单通道白噪声、只测静站）：

| 通道 / σ | 静站 std(Δa)（左髋/膝/踝/右髋/右膝） | 关节角 std |
|---|---|---|
| 重力 0.01 | 0.04 | 0.005 |
| 重力 0.02 | 0.05–0.07 | 0.005 |
| **重力 0.05（≈3°）** | **0.14–0.18** | 0.015–0.022 |
| 重力 0.10 | 0.42–0.63 | 0.08–0.12 |
| 陀螺 0.3 rad/s | 0.05–0.09 | — |
| 陀螺 1.0 rad/s | 0.12–0.21 | 0.01–0.02 |
| （8.2）关节速度 2.5 rad/s | 0.15–0.23 | 0.02–0.04 |
| **真机** | **0.153–0.212** | **0.021–0.029** |

8.3 的"真机速度观测噪声 ≈2.5"只是两种等效解释之一。腿在抖（关节角 std 0.02–0.03 rad）躯干就在振，
重力向量/陀螺看到的是**真实振动**而不是传感器噪声。所以**没有**给训练加"重力观测噪声随机化"：那会让策略忽略真实的
倾角变化（倾角反馈是平衡主环）。要分清只能上机录全速率的 关节速度 + 陀螺 + 重力。

**(4) 真机减速摔逐帧**（`show_fall_handover.py`，看了 4 次）：stand 槽第 1–2 帧起输出每帧正负翻转，相邻帧 |Δ| 0.4–1.3 rad
（60 ms 采样），实际关节角只跟着动 ±0.1 rad；倾角每帧涨 4–7°，0.3–0.5 s 后过 45°。一次右髋俯仰原始输出冲到 **4.80 rad**
（下一帧 4.16）；一次 V_min 在翻转开始那一帧 7.20 → **6.20 V**。同一事件里没摔的那次交接只翻 3 帧
（|Δ| 0.32/0.52/0.27）就收住。交接时倾角 3.8–9.6°；松杆前 walk 槽目标本身就在大幅摆（步态摆动相，|Δ| 0.4–0.86/帧）。

**(5) 换线**：run17m（对照，存点 250–1500 保留）07:35 停；**run17r** 07:35 起（`E:\\duck_work\\launch_run17r.py`，
目录 `2026-12-14_07-35-14_microduck_stand`）：热启动 **r17n@500**（噪声鲁棒性已经在权重里），训练中噪声随机化继续开
σ∈U(1,8)·τ∈U(0.005,0.25) s（= run17n 的范围，τ 下限放到白噪声），同时加 增益 U(0.8,3.0)× + 延迟 {3..12} 步。
校验 `verify_jv_noise.py on`（`VERIFY_JV_SPEC="1.0,8.0,0.005,0.25" VERIFY_JV_WITH_GAIN_DELAY=1`）：σ∈(1,8)、τ∈(0.005,0.25)、
kp_scale 0.81–3.00、延迟 3–12、新息 std 1.000、延迟对齐 0，全过（`verify_jv_on_r.log`）。启动证据：三行开关
（`[mdp] run17k: kp range=(0.8, 3.0)`、`[mdp] run17m: delay range=(3, 12) steps`、`[mdp] run17n: sigma U(1,8) rad/s, tau U(0.005,0.25) s`）、
`Loading model checkpoint from: …2026-12-14_02-18-07…model_500.pt`、`Patch 5: WARM START … iteration → 0`；
`params/env.yaml`：`sigma_range (1.0, 8.0)`、`tau_range (0.005, 0.25)`、执行器 `delay 3–12 / hold 1.0`、`randomize_kp_scalar_per_env`。
队列 4 加入 r17r 存点并重排（`patch_queue4_r17r.py`；run17k 不再等）。

**(6) 官方配置对照**（`kissqy-firmware/deploy/robotd.toml` `[policy]`）：官方 walk 模式默认 `walk = velstand.onnx`
（"walks on a twist, **stands still at zero command**"）、`stand = "none"`；v155 设计文档："Stand remains none, zero-speed hold
uses Walk"。**"松杆即切 stand 槽"是本机部署了起身策略（run16）才有的交接**（`control.rs` Sit::Up 分支：指令大小 ≤0.05 → 下一拍
切 Net::Stand，无滞回/延时）。另：官方给 standing 的 `standing_gain_ratio = 0.8` 在 Feetech 上不生效（`FeetechIo::set_gain`
不写寄存器，§7.3 已核）；`voltage_adapt = true`、`nominal_voltage = 7.4` 是默认值（6.2 V 时动作缩放 ×1.19）。

**(7) 仍未解决 / 如实预期**：仿真缺的那个真机触发条件还不知道是什么（候选：大信号下舵机比模型更硬或更快、低电压大电流
跌落 + 电压适配把动作放大、舵机内部滤波/速率限幅、IMU 真实振动、地面摩擦）。在它被量出来之前，重训只能给"更宽的裕度"，
不能保证真机不摔。上机清单不变（7.6 / 8.8），最高优先级是全速率录一次高速松杆（v4 + v5 黑匣子）。
并行候选：固件"停稳再交"（松杆后先让 velstand 自己刹车，静止后再交给 stand 槽）——待实现，需真机对照。"""
SEC8 = SEC8.replace("<!-- SEC8-END -->", SEC89.rstrip("\\n") + "\\n<!-- SEC8-END -->")

s = J.read_text(encoding="utf-8")
''')

    # ④ README: 两张状态行各追加一句 (在各自的 replace_sub 链之后)
    rep('''replace_line(
    "  - ✅ 现状：走线模型已补 828g",
''',
        '''def append_line(prefix, addition):
    """给某一行追加一句 (可重复: 已含该句则不动)。"""
    idx = [i for i, l in enumerate(lines) if l.startswith(prefix)]
    assert len(idx) == 1, "README 锚点不唯一/找不到: %s (%d)" % (prefix[:30], len(idx))
    if addition not in lines[idx[0]]:
        lines[idx[0]] = lines[idx[0]] + addition


append_line(
    "| 仿真保真 |",
    " **12-14 07:30 追加（§8.9）**：把 11 次真机减速摔的交接状态放回仿真 + σ2.5 噪声 + 标称舵机 → 在役策略摔 0–9%（真机 11/11）"
    "——仿真复现不了真机的摔，验收门只是代理指标；重力观测噪声 σ0.05 也能对上静站抖动，\\"速度噪声≈2.5\\" 不是定论。")
append_line(
    "| 步态/站立（kissqy 自训模型） |",
    " **换线（12-14 07:35）**：r17q_250 仍怕噪声（白噪声链摔 max 50%）→ run17m 停、**run17r** 从 r17n@500（不怕噪声）热启动再加"
    "增益/延迟随机化（§8.9）。官方默认 `stand = \\"none\\"`（velstand 自己站），\\"松杆即切 stand 槽\\"是本机部署了起身策略才有的交接。")
replace_line(
    "  - ✅ 现状：走线模型已补 828g",
''')
    # ⑤ README 在训 / 待做两行整体替换
    i0 = s.index('replace_line(\n    "  - 🔄 在训（12-14）："')
    i1 = s.index('replace_line(\n    "  - 待做：① "')
    i2 = s.index('replace_line(\n    "  - 未解：walk 槽契约 HOME"')
    assert i0 < i1 < i2
    new_train = r'''replace_line(
    "  - 🔄 在训（12-14）：",
    r"  - 🔄 在训（12-14）：**run17r**（07:35 起，热启动 r17n@500 + 舵机增益 0.8–3.0× + 每 env 常数指令延迟 3–12 步 + 关节速度观测噪声 AR(1) σ∈U(1,8)·τ∈U(5,250 ms)；"
    r"`E:\duck_work\launch_run17r.py`，校验 `decel_fall\verify_jv_on_r.log` 全过）、**run17q**（06:08 起，从在役权重出发的三维随机化，噪声范围 σ∈U(0.25,4)·τ∈U(5,150 ms)；"
    r"250 存点仍怕噪声，看后续存点）；各 3000 迭代、每 250 存点。**已停**：run17k（06:07）、run17m（07:35，对照线，存点 250–1500 保留）。"
    r"**自动评测队列 4**：`E:\duck_work\decel_fall\queue4_eval.py`（等落盘 → 导 ONNX → 13 变体探针 → 两张表都过才回放+起身；"
    r"进度 `decel_fall\q4.log`、结果 `decel_fall\verdicts\verdict_*.json`，评完自动刷新 12-14 记录 §8.7）。run17p（阻尼维度）不启动。")
'''
    new_todo = r'''replace_line(
    "  - 待做：① ",
    r"  - 待做：① 等队列 4 出各存点结果（r17q / r17r 优先，r17m 500–1500 作对照）。候选须 环路 7 变体 + 噪声维白噪声 4 变体（速度观测噪声 σ2.5，单独/叠加增益 ×1.3、×2.0、延迟常数 12）"
    r"链摔 ≤5%/接手 ≤10%、回放 ≤15%、起身两档 ≥70% 才谈上机（有色噪声 σ4·τ150ms 两变体只算余量：行驶段 walk 复合体同样被加噪，量的是 walk 槽）"
    r" ② 鸭子开机后按 12-14 记录 §7.6/§8.8/§8.9 实测，**优先全速率录一次高速松杆**（黑匣子 v4 + v5：`中控页面/calib-panel/patch_blackbox_v5.py`："
    r"订阅 hz=0 不抽稀、记 `loop.ticks`、同一拍去重；本机副本已验证，未上机）——量真实的关节速度观测噪声、陀螺/重力振动、`applied_target_filters`/缩放/电压适配配置、"
    r"舵机 RAM 50 实际 P；单关节阶跃标定 ③ 真机对照项：松杆\"停稳再交\"（先让 velstand 自己刹车，静止后再交给 stand 槽；官方默认 `stand=none` 就是 velstand 自己站）"
    r"——固件待实现 ④ 走线：真机稳定，暂不动 ⑤ `acceptance_pipeline.py` 是走线专用，StandUp 存点用 `decel_fall\stand_slot_verdict.py`")
'''
    s = s[:i0] + new_train + new_todo + s[i2:]
    P.write_text(s, encoding="utf-8")
    py_compile.compile(str(P), doraise=True)
    c = P.read_text(encoding="utf-8")
    for key in ("SEC89", '("r17r", p) for p in VD.glob("verdict_r17r_*.json")', "def append_line", "run17r**（07:35 起", "停稳再交", "### 8.9 "):
        assert key in c, key
    print("已打补丁: %s (备份 %s)" % (P, bak.name))


if __name__ == "__main__":
    sys.exit(main())
