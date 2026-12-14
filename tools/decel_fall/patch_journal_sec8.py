#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""给 12-14 调试记录补第八节（2026-12-14 04:50–05:45 的分析与结果），并同步 README 的「当前状态」「待办事项」。
可重复执行：第八节整节替换（以 "<!-- SEC8-START -->" … "<!-- SEC8-END -->" 为界）；候选表每次从 verdict JSON 重新生成。
守则 §1：落盘执行、assert 替换真的发生、改前备份、改后 grep 原文件。
"""
import json
import re  # 2026-12-14 18:25 (§8.20): 表函数 / 状态函数要从日志里抓行
import shutil
import time
from pathlib import Path

J = Path(r"E:\c1349\复刻microduck\microduck-journal\docs\调试记录-2026-12-14-run17a启动与中控台手柄卡片.md")
R = Path(r"E:\c1349\复刻microduck\microduck-journal\README.md")
VD = Path(r"E:\duck_work\decel_fall\verdicts")
BAK = Path(r"E:\duck_work\decel_fall\journal_bak")
BAK.mkdir(parents=True, exist_ok=True)
stamp = time.strftime("%Y%m%d-%H%M%S")
for f in (J, R):
    shutil.copy2(f, BAK / (f.name + ".bak-sec8-%s" % stamp))


def cand_table():
    """候选/在役件的验收数值表（从 verdicts/*.json 生成）。"""
    files = [("deployed", VD / "verdict_deployed.json")]
    files += sorted([("r17k", p) for p in VD.glob("verdict_r17k_*.json")], key=lambda t: int(t[1].stem.split("_")[-1]))
    files += sorted([("r17m", p) for p in VD.glob("verdict_r17m_*.json")], key=lambda t: int(t[1].stem.split("_")[-1]))
    files += sorted([("r17q", p) for p in VD.glob("verdict_r17q_*.json")], key=lambda t: int(t[1].stem.split("_")[-1]))
    files += sorted([("r17n", p) for p in VD.glob("verdict_r17n_*.json")], key=lambda t: int(t[1].stem.split("_")[-1]))
    files += sorted([("r17r", p) for p in VD.glob("verdict_r17r_*.json")], key=lambda t: int(t[1].stem.split("_")[-1]))
    files += sorted([("r17s", p) for p in VD.glob("verdict_r17s_*.json")], key=lambda t: int(t[1].stem.split("_")[-1]))
    out = ["| 对象 | 环路变体 | 链摔最大 | 接手摔最大 | 静站抖动最大 | 噪声维 | 噪声·链摔/接手最大 | 回放(减速摔→仿真摔) | 起身 标称 / kp×2+延迟12 | 真机输入开环翻转（摔 8 次 / 没摔 96 次） | 交接电池·训练噪声 摔 / 翻转 | 结论 |",
           "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for tag, p in files:
        if not p.is_file():
            continue
        v = json.loads(p.read_text(encoding="utf-8"))
        pr, pn = v.get("probe") or {}, v.get("probe_noise") or {}
        rp, g = v.get("replay") or {}, v.get("getup") or {}
        gu = lambda c: ("—".join("%g" % x for x in g[c]["getup_success_pct"].values()) + " / 站 %.0f%%" % (g[c]["stand_end_pct"] or 0)) if c in g else "—"
        nz = lambda x: "—" if x is None else x
        stem = tag if tag == "deployed" else "%s_%s" % (tag, p.stem.split("_")[-1])
        ho_ol, ho_bat = handover_cells(stem)
        out.append("| %s | %d/7 | %s%% | %s%% | %s | %d/6 | %s%% / %s%% | %s%% | %s / %s | %s | %s | %s |" % (
            tag + ("" if tag == "deployed" else "@" + p.stem.split("_")[-1]), pr.get("n_variants", 0), nz(pr.get("chain_max_pct")), nz(pr.get("cap_max_pct")),
            nz(pr.get("chatter_max")), pn.get("n_variants", 0), nz(pn.get("chain_max_pct")), nz(pn.get("cap_max_pct")),
            nz(rp.get("max_decel_pct")), gu("nominal"), gu("kp2_lag12"), ho_ol, ho_bat, v.get("verdict")))
    return "\n".join(out)


def handover_cells(stem):
    """两道行为门 (2026-12-14, §8.15 (7)): 真机输入开环翻转 (decel_fall/handover_openloop_cand.json) 与交接电池 (训练噪声; verify_handover_reset.py
    VERIFY_HO_ONNX → handover_battery_<存点>_1.0-8.0_1_256.json; 在役件的基线文件名不同)。没跑过的显示 —。"""
    def _load(p):
        try:
            return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else {}
        except Exception:
            return {}
    ol = _load(VD.parent / "handover_openloop_cand.json").get("models") or {}
    m = ol.get(stem) or (ol.get("deployed(在役)") if stem == "deployed" else None)
    try:
        a = "%d/8 · %d/96" % (m["减速摔"]["flip"], m["没摔"]["flip"])
    except Exception:
        a = "—"
    bf = VD.parent / ("verify_handover_reset_1.0-8.0_1_256.json" if stem == "deployed" else "handover_battery_%s_1.0-8.0_1_256.json" % stem)
    b = _load(bf).get("battery_交接态")
    try:
        c = "%s%% / %s%%" % (b["fell_pct"], b["chat_flip_pct"])
    except Exception:
        c = "—"
    return a, c


def noise_table():
    """噪声维逐变体表（速度观测噪声; 链摔% / 接手摔% / 静站 std(Δa)）。"""
    cols = [("在役", "deployed")]
    for stem, note in (("r17k_250", "仅增益"), ("r17m_250", "增益+延迟"), ("r17m_500", "增益+延迟"),
                       ("r17n_500", "只做噪声随机化"), ("r17q_250", "三维·从在役权重"), ("r17q_500", "三维·从在役权重"),
                       ("r17q_750", "三维·从在役权重"), ("r17q_1000", "三维·从在役权重"),
                       ("r17r_250", "三维·从 r17n@500"), ("r17r_500", "三维·从 r17n@500"),
                       ("r17r_750", "三维·从 r17n@500"), ("r17r_1000", "三维·从 r17n@500"),
                       ("r17s_250", "交接态重置池·从 r17n@500"), ("r17s_500", "交接态重置池·从 r17n@500"),
                       ("r17s_750", "交接态重置池·从 r17n@500"), ("r17s_1000", "交接态重置池·从 r17n@500"),
                       ("r17s_1250", "交接态重置池·从 r17n@500"), ("r17s_1499", "交接态重置池·从 r17n@500")):
        if (VD / ("verdict_%s.json" % stem)).is_file():
            cols.append(("%s<br>(%s)" % (stem, note), stem))
    vs = {c: (json.loads((VD / ("verdict_%s.json" % f)).read_text(encoding="utf-8")) if (VD / ("verdict_%s.json" % f)).is_file() else {}) for c, f in cols}
    names = ["速度观测噪声 σ2.5", "速度观测噪声 σ2.5 + 舵机 kp ×1.3", "速度观测噪声 σ2.5 + 舵机 kp ×2.0", "速度观测噪声 σ2.5 + 延迟常数 12",
             "速度观测有色噪声 σ4·τ150ms", "速度观测有色噪声 σ4·τ150ms + 舵机 kp ×1.3"]
    out = ["| 噪声维（叠加在训练口径上） | " + " | ".join(c for c, _ in cols) + " |", "|---|" + "---|" * len(cols)]
    for nm in names:
        cells = []
        for c, _ in cols:
            r = ((vs[c].get("probe_noise") or {}).get("rows") or {}).get(nm)
            cells.append("链摔 %s / 接手 %s / 抖动 %.2f" % ("·".join("%g" % x for x in r["chain_fell"]), "/".join("%g" % x for x in r["cap_fell"]), max(r["chatter_dstd"])) if r else "（待补）")
        out.append("| %s | %s |" % (nm, " | ".join(cells)))
    return "\n".join(out)


SEC8 = """<!-- SEC8-START -->
## 八、真机失配定量 + 更正 7.3 的"增益≈2×"（同日 04:50–06:15）

> 一句话：真机的舵机等效增益约为模型的 **1.3–1.6 倍**（不是 2 倍），指令延迟不超过训练口径的 6 步；
> 静站抖动的激励主要来自**关节速度观测噪声**（训练 ±0.25 rad/s，真机等效约 2.5）；在役 stand 策略的闭环裕度只有约 1.25–1.5 倍。
> 走线（walk 槽）在真机上是稳的，问题集中在 stand 槽。
> **最重要的教训（8.5）**：只做增益/延迟随机化微调出来的候选，在最接近真机的"速度噪声 σ2.5 + 标称舵机"条件下
> 交接链摔 42–73%（在役件 0%）——速度观测噪声这一维不进训练配方，训出来的策略上真机只会更差。已据此改开 run17q。

### 8.1 走线给真机舵机划了上限（`decel_fall/walk_probe.py` → `walk_probe.json`）

同一走线复合体连续行驶 12 s 的摔率（每档 32 env）：

| 仿真里只改这一项 | 复合体 vx=0.20 | 复合体 vx=0.35 | 仅 walk 分支 vx=0.20 | 仅 walk 分支 vx=0.35 |
|---|---|---|---|---|
| 训练口径 | 0% | 0% | 0% | 0% |
| 舵机增益 ×1.6 | 0% | 0% | 3.1% | 3.1% |
| 舵机增益 ×2.0 | 3.1% | **18.8%** | 28.1% | 59.4% |
| 舵机增益 ×3.2 | 90.6% | 96.9% | 100% | 100% |
| 指令延迟常数 12 步 | **75.0%** | **93.8%** | 81.2% | 87.5% |
| 指令延迟抖动 6–12 步 | 0% | **15.6%** | 12.5% | 15.6% |
| 增益 ×2.0 + 延迟常数 12 | 100% | 100% | 100% | 100% |

- 真机参照：同一 walk 槽**行驶 8.8 分钟（8753 帧、61 段）0 摔**。若真机等效增益是 2 倍，vx=0.35 下每 12 s 摔 18.8%，
  44 个 12 s 一次不摔的概率约 0.0004；延迟常数 12 步同理。延迟抖动 6–12 步（15.6%/12 s）也被排除。
- **结论：真机等效舵机增益 ≲1.6×，等效指令延迟 ≲6 步（≈训练口径 3–6 步）。** 7.3 里"增益≈2× 或延迟≈9–12 步"
  是只按静站抖动**幅度**对齐得出的，两条都不成立于真机；把它们当训练/验收的目标是过头了（但作为裕度要求仍合理，见 8.6）。

### 8.2 静站谱：用"闭环固有频率"判失配（`spec_probe.py` → `spec_probe.json`；`sim_obs_decomp.py` → `spec_obs/decomp.json`）

- 真机（31 段活数据，每段 30 帧=1.8 s，Hann 周期图）：stand 槽目标在 **6.11 Hz** 有一条线（占该通道功率 21%，
  显著度 5.8），关节角同频（占比 17%，显著度 4.0）；目标 std 0.197、关节角 std 0.041、倾角 std 0.048。walk 槽没有这条线。
- 同一在役策略在仿真标称舵机下静站，也有一条锐线，但在 **5.00–5.56 Hz**（无噪声时占比 0.26、显著度 6.6）。
  这是"策略 × 舵机 × 腿"闭环的固有共振，频率比幅度可靠：幅度取决于激励强度，频率取决于环路刚度。

标定网格（60 ms 抽取 + 30 帧窗，与真机完全同口径；在役策略）：

| 舵机 kp | 速度观测噪声 σ (rad/s) | 目标谱峰 | 目标线 占比 / 显著度 | 目标 std | 关节角 std | 倾角 std |
|---|---|---|---|---|---|---|
| 1.0 | 0 | 5.56 Hz | 0.26 / 6.6 | 0.062 | 0.018 | 0.019 |
| 1.0 | 0.25（=训练值） | 5.00 Hz | 0.21 / 4.2 | 0.066 | 0.019 | 0.020 |
| 1.0 | 2.5 | 5.00 Hz | 0.12 / 2.1 | 0.152 | 0.041 | 0.037 |
| 1.0 | 4 | 5.00 Hz | 0.12 / 1.9 | 0.273 | 0.100 | 0.095 |
| 1.3 | 0.25 | **6.11 Hz** | 0.18 / 3.6 | 0.042 | 0.017 | 0.019 |
| 1.3 | 2.5 | 5.00 Hz | 0.14 / 2.6 | 0.129 | 0.037 | 0.030 |
| 1.6 | 2.5 | 5.56 Hz | 0.10 / 1.7 | 0.193 | 0.094 | 0.079 |
| **真机** | ? | **6.11 Hz** | **0.21 / 5.8** | **0.197** | **0.041** | **0.048** |

- **频率只对舵机增益敏感**：kp ×1.3 → 6.11 Hz，与真机一致，也与 8.1 的上限相容。
- **幅度对速度观测噪声敏感**：σ≈2.5 才到真机的 std（σ=0.25 时目标 std 只有 0.07）。
- 其它变体（同一在役策略）：延迟常数 9 / 12 步、反电动势阻尼 ×0.5 / ×0.25、干摩擦 ×0.5 / ×0.25 / ×0.1、增益 ×2.0 / ×3.2
  在仿真里**全部站不住**（目标 std 0.28–1.10，谱峰掉到约 1 Hz 的倒地动作）。真机用同一策略能静站 →
  **"真机阻尼比模型低""真机延迟 9–12 步"都被真机自身的稳定性否证**，`launch_run17p.py`（阻尼维度重训）的动机不成立，不启动。
- **限度（如实）**：没有任何一格能同时复现真机"线又锐又大"——白噪声激励出来的是宽谱，真机更像一个大幅度的窄带
  自持振荡叠在较小的宽带噪声上。黑匣子数据到此为止：60 ms 采样会把 10.56 / 22.78 Hz 混叠成 6.11 Hz
  （`alias_phase_test.py` 三个候选频相位一致性都是 0.2–0.4，无判别力），且没记陀螺和关节速度。要等全速率记录（8.8）。

### 8.3 速度观测噪声：训练 ±0.25 rad/s，真机等效约 2.5（`obs_ablation.py`，未实测）

- 真机关节速度观测 = HD1910 速度寄存器 × 0.0767 rad/s/计数（`hd1910.rs:15`），robotd 再故意延迟一拍（`delay_velocity`，
  与训练 jv_lag=1 一致）。训练噪声是 ±0.25 均匀（std 0.14）。这类寄存器静止时抖几个到几十个计数是常态，噪声大一个量级完全可能。
- 消融（仿真，在役策略，标称舵机；参照 = 无噪声输出 R0，std 0.149/0.123/0.146/0.146/0.109）：置零后输出变化
  重力（倾角）0.11–0.14 ≫ 腿关节位置 0.06–0.12 > 颈+头位置 0.07–0.09 > 速度观测 0.05–0.07 ≈ 陀螺 0.04–0.06。
  策略输出的大头本来就是对倾角的响应。
- 注入回归：速度槽每通道单位白噪声 → 目标的等效增益范数只有 **0.027–0.049 rad/(rad/s)**（5 个腿关节），
  但 14 路叠加：σ=2.5 rad/s → 目标噪声 std 0.07–0.12，与实测的噪声作用（0.08–0.12）吻合。
- `loop_probe.py` 噪声维首格（在役策略、标称舵机、σ2.5）：静站 std(Δa) 0.15–0.23（真机 0.15–0.21），交接链摔 0%，接手摔 0–6%。
  **噪声只激发抖动，不直接摔**；摔来自裕度不足（增益/延迟），这与第七节一致。

### 8.4 方法更正（两条结论作废、三处口径修正）

- **作废**："ONNX 的线性增益矩阵解释不了真机目标振荡，所以有未记录通道在驱动"。同一方法在仿真里对策略**自己**的输出
  也失灵（`sim_obs_decomp.py`：预测是实测的 3.4–11.7 倍、相位差 45–98°）。小信号正弦增益不适用于这个工作点，
  后面一律用消融/注入回归。真机的 6.11 Hz 线因此**没有**"未记录通道"的证据，也没有反证。
- 修正：`real_mode_shape.py` 的幅值估计多乘了 √2（左髋目标 6.1 Hz 幅值是 0.147 rad，不是 0.208）。
- 修正：`servo_freq_probe.py` 的注入估计无效——注入 0.06 rad 小于环路自身 0.14–0.2 的目标振荡，互谱被自然线泄漏污染
  （相邻频点 |H| 在 0.00–1.83 间乱跳）。真机"舵机通路 |H|≈0.16 滞后 162° @6.1 Hz"仍然成立（它是 q/a 的直接比值），
  仿真侧对应量改由 8.2 的幅度比给出：目标/关节角 std 比 仿真 0.23–0.24、真机 0.21，**舵机通路增益量级与模型一致**。
- 修正：黑匣子 `tg`/`q` 是**线序**（`duck-ipc-proto` `JOINT_NAMES`：L 腿 5｜颈/头/嘴 5（嘴=9）｜R 腿 5；黑匣子只存前 14 个，
  **右踝被截掉**），ONNX 观测是契约序（无嘴：R 髋俯仰=11、R 膝=12）。此前各脚本各自用对了，但没有写明。
- 策略自身的 `last_action` 递归（`onnx_poles.py` / `onnx_recurrence.py`）：原点谱半径 0.44；在真机静站帧的工作点上
  中位 0.43、超过 1 的占 2.1%（最大 1.76）；从真机状态只跑递归，62% 收敛、38% 停在非零有界状态，没有发散，
  也没有任何单个输入能单独把谱半径推过 1。不是独立的失稳源，记作背景。

### 8.5 250 迭代存点的环路探针（交接链摔率 %，门槛 ≤5；每档 48 env）

| 变体 | 在役 | r17k_250（仅增益） | r17m_250（增益+延迟） |
|---|---|---|---|
| 训练口径 | 0 / 0 | 0 / 0 | 2.1 / 0 |
| 舵机 kp ×2.0 | 12.5 / 10.4 | 2.1 / 4.2 | 0 / 4.2 |
| 舵机 kp ×3.2 | 43.8 / 35.4 | 20.8 / 29.2 | 14.6 / 16.7 |
| 延迟常数 12 步 | 62.5 / 81.2 | 50.0 / 56.2 | 37.5 / 27.1 |
| kp×2 + 延迟 12 | 89.6 / 95.8 | 77.1 / 81.2 | 47.9 / 35.4 |
| 延迟抖动 6–12 | 8.3 / 20.8 | 10.4 / 18.8 | 4.2 / 8.3 |

run17m 在延迟维上已经优于 run17k 和在役件，但离门槛还远；这才 3000 迭代里的第 250 步。

**噪声维才是分水岭**（同一批存点；速度观测噪声是黑匣子没记、训练只有 ±0.25 的那一维）：

<!-- NOISE-TABLE-START -->
<!-- NOISE-TABLE-END -->

- **只做增益或增益+延迟随机化的候选（r17k_250 / r17m_250）怕噪声**：白噪声 σ2.5 + 标称舵机（最接近真机的条件）下交接链摔
  62.5–72.9% / 47.9–52.1%，在役件 0%。它们的"环路 7 变体"哪怕以后过门，按这个口径上真机也会比在役件更差。
  机制：增益随机化让策略更多依赖速度观测（无噪声抖动 0.04–0.06，在役件 0.03），噪声一进来就被放大。
- **只做噪声随机化的 r17n_500（那一训 03:40 停，存点保留）不怕噪声**：σ2.5 下抖动 0.04–0.06（在役件 0.15–0.23），不摔；
  但叠加增益 ×2.0 就掉到链摔 21–23%——它没有增益/延迟随机化。
- **结论：三维（增益 + 延迟 + 速度观测噪声）必须一起随机化。** 这也解释了 run17n 当时"在 kp×2 下比在役件差"的评价：
  它只做了一维；而 run17k/run17m 做了另外两维、却没做这一维。

### 8.6 验收口径增补：噪声维 + 自动评测队列

- `loop_probe.py` 新增 6 个噪声维变体，`stand_slot_verdict.py` 单列一张"噪声维"表，门槛同环路（链摔 ≤5%、接手 ≤10%）。**分两档**：
  前 4 个（白噪声 σ2.5 单独 / + 增益 ×1.3 / + 增益 ×2.0 / + 延迟常数 12）是主口径——噪声模型已按在役策略对真机校准，后两个带增益/延迟余量；
  后 2 个（有色 σ4·τ150ms 单独 / + 增益 ×1.3）是额外余量。候选过"环路主表 + 白噪声 4 变体"即进入回放/起身；结论写成
  `PASS`（含有色 2 变体）或 `PASS_WHITE`（有色余量未过，上机前要明说）。补丁 `patch_noise_axis3.py`。
- **更正 §6.6**："有色噪声 σ≈4·τ=150ms 是最像真机的扰动"不成立。在役策略在标称舵机下加这个噪声，静站倾角中位 25.7°、
  交接链摔 89.6%、接手 92–98%——而真机用它站得很稳（倾角中位 1.9°，158 次松杆摔 11 次）。白噪声 σ2.5 下在役策略
  静站倾角 1.5°、链摔 0%、接手 0–6%，与真机吻合，所以**真机口径取白噪声 σ≈2.5**。§6.6 当时只拿"摔率"当判据，
  把"静站稳不稳"一起看就分开了。
  依据就是 8.3 与 8.5：只在无噪声口径下过环路门，对真机是乐观的。补丁 `patch_noise_axis.py`、`patch_noise_axis2.py`、
  `patch_noise_fix2/3/4.py`（踩的坑：噪声表从主表字典取数恒空；给 loop_probe 传 4 个位置参数它只认第一个；主表变体数混入噪声行）。
- **自动评测队列** `queue4_eval.py`（后台，06:12 起；取代 `queue3_eval.py`）：先补齐在役件与 r17n_500 的噪声维参照，
  再按存点出现的时间顺序评 r17m / r17q（等存点落盘且大小稳定 → `export_cand.py` 导 ONNX → 13 变体探针 → 两张表都过才回放 + 起身两档），
  等不到的存点 3 小时后跳过。进度 `decel_fall/q4.log`，每存点 `q4_<存点>.log`，结果 `verdicts/verdict_*.json`，评完自动刷新本节表格。
  队列 3 的问题：按固定清单等 run17k 的后续存点，而 run17k 已停 → 会卡死，所以重排。
- **"增益 ×3.2 + 延迟常数 12"这一档连续三次把探针 OOM 掉**（r17k_250 / r17m_250 / r17q_250，`Failed to allocate 188 MB`）：
  该条件下全部 env 倒地，接触点暴增，Warp 的接触数组远大于别的变体，撞上两个训练的瞬时显存峰值就爆。
  对策：`loop_probe` 本来就能断点续跑，队列加了失败重试（4 次，间隔 90 s）和到 17:00 的多轮扫描（没评完的存点下一轮补）
  ——`patch_queue4_retry.py`、`patch_queue4_retry2.py`。另：16G 卡上两个训练 + 一个探针已是上限，再加参照探针会到 15.5 GB
  （06:03 已发生一次，立即停掉），探针一律串行。
- 门槛的定位（判据先校准）：真机落在 kp≈1.3–1.6、延迟≲6 步、速度噪声≈2.5；"增益 ×3.2 + 延迟 12 步"是裕度要求
  （每维约 2 倍余量），不是对真机的估计。若 3000 迭代后只有极端角过不了，按"真机口径 + 1 档余量"另行评估，不悄悄降门槛。

### 8.7 各存点验收数值（由 `patch_journal_sec8.py` 从 verdict JSON 生成；重跑本脚本即刷新）

<!-- Q3-TABLE-START -->
<!-- Q3-TABLE-END -->

### 8.8 训练调整与下一步

- **run17k 06:07 停**（迭代 1128；存点 250/500/750/1000 保留）：增益维它已被 run17m 覆盖，且 250 存点在噪声维上链摔 62–73%。
- **run17m 继续跑**（作为"不做噪声随机化"的对照，看后续存点会不会自己变得不怕噪声）。
- **run17q 06:08 起**（`E:\\duck_work\\launch_run17q.py`，目录 `2026-12-14_06-08-19_microduck_stand`）：run17m 的 增益 U(0.8,3.0)× +
  延迟 {3..12} 步 **+ actor 关节速度观测噪声 AR(1) σ∈U(0.25,4.0) rad/s·τ∈U(5,150) ms**（每 env×维采一次；critic 不加噪）。
  范围把验收的两个噪声条件包在里面。校验 `verify_jv_noise.py on/off`（on = 三个随机化同开：稳态方差、自相关、新息、
  延迟对齐、每拍只加一次、critic 干净、增益/延迟仍在范围，全过）。启动证据：日志三行开关
  （`[mdp] run17k: kp range=(0.8, 3.0)`、`[mdp] run17m: delay range=(3, 12) steps`、`[mdp] run17n: sigma U(0.25,4) tau U(0.005,0.15)`）、
  `Loading model checkpoint from: …2026-12-01_00-18-11…model_750.pt`、`WARM START … iteration → 0`。
- 下一步：等队列 4。候选须 环路 7 变体 + 噪声维白噪声 4 变体 都过（链摔 ≤5% / 接手 ≤10%）、回放 ≤15%、起身两档 ≥70% 才谈上机
  （有色噪声 2 变体是余量，过不过写进结论）。
- 鸭子开机后（补充 7.6）：
   - 黑匣子先打 v4（7.5，全量观测）再打 **v5**（`中控页面/calib-panel/patch_blackbox_v5.py`：订阅 `hz: 0` = 不抽稀、每个控制拍一帧；
     帧内多记 `loop.ticks`；同一拍被重复推送时只记第一次）。v5 已在本机的 v4 副本上打过（5 处锚点各一次、编译通过，
     `decel_fall/bbtest/`），**未上机**。现状是订阅 hz=20，服务端按 20 ms 控制拍节流，实测落成 60 ms 一帧——
     今晚的混叠（10.56 / 22.78 Hz 分不清）和旧帧（41 段"静站"里 10 段）都来自这里。
   - 单关节阶跃/扫频（腿悬空，电压 ≥7.8 V，用户在场）定出等效增益，核对 1.3–1.6×。
   - 录下真实的关节速度观测噪声（8.3 的 ≈2.5 是按抖动幅度反推的）：再决定 run17q 的噪声范围要不要收窄重训。
- 走线暂不动：真机稳定，仿真里 kp≥2 才摔。
<!-- SEC8-END -->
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
（60 ms 采样），实际关节角只跟着动 ±0.1 rad；倾角在交接后头几帧每帧涨 1–4°、后几帧 3–17°，0.3–0.5 s 后过 45°。一次右髋俯仰原始输出冲到 **4.80 rad**
（下一帧 4.16）；一次 V_min 在翻转开始那一帧 7.20 → **6.20 V**。同一事件里没摔的那次交接只翻 3 帧
（|Δ| 0.32/0.52/0.27）就收住。交接时倾角 3.8–9.6°；松杆前 walk 槽目标本身就在大幅摆（步态摆动相，|Δ| 0.4–0.86/帧）。

**(5) 换线**：run17m（对照，存点 250–1500 保留）07:35 停；**run17r** 07:35 起（`E:\duck_work\launch_run17r.py`，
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
并行候选：固件"停稳再交"（松杆后先让 velstand 自己刹车，静止后再交给 stand 槽）——07:55 已实现并测过（v1，见 8.10；08:05 又加了动作闸门 v2，见 8.12），待真机对照。"""
SEC8 = SEC8.replace("<!-- SEC8-END -->", "\n" + SEC89.rstrip("\n") + "\n<!-- SEC8-END -->")
SEC810 = r"""### 8.10 07:40–07:55：固件"停稳再交"（standing dwell）——已实现、已测、已交叉编译，**未上机**

**是什么**：`robotd/src/control.rs` 的 walk → stand 交接规则加一个可选项。默认 0 = 原规则逐拍不变（指令大小 ≤0.05 的当拍就切 stand 槽）。
设成 N > 0 时，**只有"walk → stand"这一种交接**会等：摇杆回中后 walk 网络先带着零指令跑 N 拍（velstand 自己刹车），第 N+1 拍才交给 stand 槽；
期间摇杆再动就取消并重新计数。其它进入 stand 槽的路径（使能时静置、摔倒恢复 `stand_fallen`、技能结束、起坐结束、B 键身姿模式）一律不等。

- **配置**：环境变量 `ROBOTD_STANDING_DWELL_TICKS`（50 Hz，50 = 1 s；上限 250；非法值记一条 warn 并按 0 处理）。
  启动时 journal 里有一行 `standing dwell: walk keeps a centred stick this many ticks before stand takes over (0 = prototype rule)`，带生效值。
- **为什么不只是改配置**：`[safety] limp_fall = true` 也会让零指令不再选中 stand 槽（源码注释 "Zero twist continues walking; the stand slot is
  reserved for fallen recovery"），但那等于**永远不交**，还连带打开倒地卸力。仿真里（`handover_gate_seed1.json`，在役策略，每组 32 env）：
  "全程复合体、永不切"静站 8.5 s 摔 **40.6%**（A 组 vx=0）、行驶 34–59%；"松杆后 0.5 s / 1.0 s 再切 stand 槽"都是 **0%**（D 组，vx 0.3/0.4）；
  "松杆即切" 0%（B 组）。所以取"短 dwell"，不取"永不交"。
- **实现**：`standing_after_dwell()` 纯函数（决策 + 计数）；`Controller` 加两个私有字段 `standing_dwell_ticks / stand_band_ticks` 和
  `set_standing_dwell_ticks()`（钳到 250）、`standing_dwell_ticks()`；`carry_over` 带过去，`reset` 清计数不清设置。
  `main.rs`：`parse_standing_dwell()` 读环境变量，`try_controller` 里设置并打日志。新测试模块 `robotd/src/standing_dwell_tests.rs`。
- **改前备份**：`robotd/src/control.rs.bak-dwell-20261214-074212`、`main.rs.bak-dwell-20261214-074212`
  （与测试机 `/root/kissqy-firmware/robotd/src/*.bak-dwell-20261214-074535` 同哈希：control a1f42da8…、main bb03ba93…）。
- **测试（测试机 openEuler 192.168.183.131，Rust 1.99.1，ORT 1.28；`/root/run_dwell_tests.sh`、`/root/run_full_dwell.sh`）**：
  - 新增 10 个，**10/10 通过**（`/root/dwell_tests.log`）。纯逻辑 5 个：`no_dwell_hands_over_at_once`、
    `dwell_keeps_walk_for_exactly_dwell_ticks`、`dwell_restarts_when_the_stick_moves_again`、
    `dwell_never_delays_an_entry_that_was_not_walking`、`dwell_counter_saturates_instead_of_wrapping`；环境变量解析 3 个：
    `unset_or_blank_means_off`、`a_tick_count_is_taken_as_asked`、`anything_else_is_unreadable_rather_than_guessed`；
    真网络端到端 2 个（`--ignored` 下跑）：`a_dwell_keeps_walk_on_a_centred_stick_then_hands_over_to_stand`
    （标签序列 walk×3 → stand；中途动摇杆重新计数；B 键身姿模式不等）、
    `dwell_setting_is_clamped_and_carries_over_but_a_half_served_dwell_does_not`。
  - 全套回归 `cargo test -p robotd --bin robotd -- --test-threads=1`：**286 过 / 24 败 / 4 忽略**，基线 **278 / 24 / 2**；
    **24 个失败名单逐名相同**（`diff /root/fail_base.txt /root/fail_dwell.txt` 为空，都是 11-26 已知的历史遗留）。
    多出来的 8 个通过 + 2 个忽略就是新增测试（`/root/robotd_full_dwell.log`）。
  - 本机 Windows 编不过 `duck-ipc-proto`（`libc::clock_gettime` 仅 Linux），robotd 的测试一直是在测试机上跑的；上传后逐文件核过 md5。
- **交叉编译**：`cargo build --locked --release -p robotd --target aarch64-unknown-linux-gnu`（1m14s，仅 1 条弃用链接选项警告）→
  `E:\duck_work\fw_backup_20261214\robotd_3cd1fb97_dwell`，6791792 字节，sha256
  `3cd1fb9738e9386e23128c8327e555b64adb13c87e9ca04c14c1ff3ba5f366ca`，ELF 头 e_machine=0xb7（AArch64），含 "standing dwell" 日志串
  （`decel_fall/elf_check.py`）。上一个产物另存 `E:\duck_work\robotd_prev_target_20261126_843362f8`（sha256 843362f8…，6772480 字节）。
- **未上机，部署必须用户在场。** 上机步骤（草案）：
  ① 只读基线：现役二进制哈希、`robotd.toml`、`robot.health` / `busStatus`；② 备份现役二进制；③ 放新二进制 + drop-in
  `/etc/systemd/system/robotd.service.d/standing-dwell.conf`（`[Service]` + `Environment=ROBOTD_STANDING_DWELL_TICKS=25`，即 0.5 s）；
  ④ `systemctl daemon-reload && systemctl restart robotd`，journal 里核对上面那一行与数值 25；⑤ 黑匣子全速率录"行驶 → 松杆"：
  策略槽位时间线应是 walk × 25 拍 → stand，对比摔率与抖动；⑥ 好 再试 50。
  **回退**：删 drop-in 重启 = 行为与新二进制的默认一致（原规则）；要回到旧二进制就用 ② 的备份。
- **如实预期**：dwell 期间是 walk 复合体带着零指令在跑，它在真机上零指令静站的表现**没有数据**（仿真里长期静站不稳）；
  所以先 0.5 s、场地清空、电压 ≥7.8 V。这一项治的是"把还在往前冲的鸭子交给起身策略"这个交接本身，
  不改变 stand 槽静站时的 6.11 Hz 共振 —— 那个仍靠重训候选，或等实测后再定。

"""
SEC8 = SEC8.replace("<!-- SEC8-END -->", "\n" + SEC810.rstrip("\n") + "\n<!-- SEC8-END -->")
SEC811 = r"""### 8.11 08:00–08:10：真机交接统计（第一版；分箱阈值有线序错误，更正见 8.13）——动作越大越容易摔；仿真回放的否定结论已撤回

> **08:45 更正**：本节 (1) 第一版把 HOME 减错了线序（右膝动作多算 0.458 rad、右髋俯仰多算约 0.45 rad），(2) 的"状态不是问题"也不成立。
> 下文已按更正后的数改写；更正的来龙去脉、更准的分界（躯干前倾）和候选对照都在 8.13。

**(1) 真机松杆交接，按"交接那一拍"的条件分箱**（`handover_feats.py` → `handover_feats.txt` / `.json`；
线序腿部 [L髋俯仰, L膝, L踝, R髋俯仰, R膝]，动作 = 目标 − walk HOME，按线序逐槽取 HOME；事件文件互相重叠，同一拍会重复出现，这里是未去重的 150 次）：

| 交接时 walk 最后一拍腿部动作最大值 (rad) | 交接次数 | 摔 |
|---|---|---|
| < 0.5 | 117 | 3（3%）|
| 0.5–0.7 | 28 | 6（21%）|
| 0.7–0.9 | 4 | 1（25%）|
| ≥ 1.1 | 1 | 1（100%）|

按膝关节最大值：<0.3：6/132（5%）；0.3–0.6：4/17（24%）；0.6–0.9：1/1。
其它特征（中位数，摔 vs 没摔）：交接前一拍 walk 目标的帧间变化 0.25 vs 0.17 rad；关节速度（位置差分）腿部 RMS 2.42 vs 1.54 rad/s；
倾角 4.8° vs 3.9°；倾角变化率 +10.1 vs +5.0 °/s；**电压 7.20 vs 7.20 V（不分）**。

- 读法：松杆正好落在步态的大动作相位（摆动腿目标大、关节速度高）时交接，摔率从 3% 升到 20% 以上 —— 方向成立，但不是全部：
  11 次摔里有 3 次发生在小动作时。把两类分开的更准的条件是"松杆那一拍躯干在前倾"（8.13）。
- stand 网络第一帧看到的"上一拍动作"里带着摆动腿的膝动作（更正后：摔的交接腿部最大中位 0.47 rad；第一版写的"≈0.7–1.2 rad"多算了 0.458），
  随即输出大幅正负翻转（§8.9 (4)）—— 但把这个"上一拍动作"清零也挡不住翻转（8.13 (2)）。
- 仿真里 walk 复合体走得慢、动作小（交接链测试里实速 0.1–0.15 m/s），碰不到这种交接相位 —— 这是仿真链路测试复现不了的原因之一。

**(2) 仿真回放：当时的表与结论的撤回**（`real_state_replay.py --last-scale / --gyro-scale`，补丁 `patch_replay_lastscale.py`、`patch_replay_gyroscale.py`；
`replay_dyn_last{1,2,3}.log`、`replay_gyro_{1,-1,2,-2}.log`；每档 158 次真机交接，v_fwd 0.5）。当时的表：

| 仿真里额外做的 | 11 次真机减速摔的状态 → 仿真摔 |
|---|---|
| 关节速度 ×2 / ×5 | 0% / 9.1% |
| ＋ 上一拍动作 ×2 | 0% / 0% |
| ＋ 上一拍动作 ×3 | 0% / 9.1% |
| ＋ 根俯仰角速度 = 真机倾角变化率 ×1 / ×2 | 0% / 9.1% |

没摔的 139 次交接在所有档位里 0–5.8%。当时的结论"差别不在交接那一刻的状态，在真机的环路本体"**不成立**，两条理由：
① 同一批回放里，仿真策略交接后 0.5 s 的目标抖动对"真机摔的"和"真机没摔的"状态都是 0.3–0.73（`replay_mirror.log`），
  而真机没摔的交接只有 0.17 —— 仿真回放的交接头 0.5 s 对谁都乱抖（初始化瞬变），不是真机的样子；
② 回放喂给策略的右腿"上一拍动作"因线序错误偏了 0.08–0.46 rad（`patch_replay_wireorder.py` 已修，旧日志不重跑）。
真机上在役策略从这些状态出发是摔的（8 次摔的交接，开环核对里 8/8 翻转，8.13）—— 状态就是问题。

**(3) 对策的含义**（08:45 改写）：
- 主解法是固件"停稳再交"：松杆后让 walk 网络接着控，等躯干站直、腿的动作降下来再交给 stand 槽（v1/v2 见 8.10/8.12，v3 加倾角闸门见 8.14）。
- 重训：现有各条随机化线在真机摔的输入上同样翻转（8.13 (3)），不解决松杆摔；要让模型自己接得住，需要"交接态重置池 + 动作变化率惩罚"，待做。
- 全速率数据的分析脚本已备好：`analyze_v5.py`（关节速度观测噪声与残差、观测延迟拍数、陀螺/重力/目标谱峰、逐次交接、控制环），
  用已知答案的合成事件冒烟测过（`make_v5_synth.py` → `v5_synth/`）。
"""
SEC8 = SEC8.replace("<!-- SEC8-END -->", "\n" + SEC811.rstrip("\n") + "\n<!-- SEC8-END -->")
SEC812 = r"""### 8.12 08:00–08:12：固件 v2 = dwell + "动作闸门"（walk 自己的动作没降下来就不交，最长兜底 5 s）——已实现、已测、已交叉编译，**未上机**

**为什么加**：8.11 的统计说摔的是"大动作相位"的交接（08:45 更正：方向成立，但更准的分界是"松杆时躯干在前倾"，见 8.13）；v1 的 dwell 是固定等 N 拍，摇杆回中后第 25 拍不管 walk 的动作多大都交。
v2 多一个条件：**walk 网络最后一拍输出的腿部动作（腿部 10 个槽位 [0–4, 9–13] 的 |action| 最大值，rad）≤ 闸门值** 才交；
动作一直不降，则摇杆连续回中满 250 拍（5 s）后兜底交接（不会永远不交）。

- **配置**：环境变量 `ROBOTD_STANDING_DWELL_ACTION_MAX`（rad；不设 / 空 / 0 = 不用闸门；非法值记一条 warn 并按 0 处理）。
  **闸门只在 dwell > 0 时起作用**（dwell = 0 仍是原规则当拍即切 —— 有意的：闸门不单独改变原行为）。
  启动时 journal 那一行变成
  `standing dwell: walk keeps a centred stick this many ticks before stand takes over (0 = prototype rule); action gate: walk's largest leg action must be at or under this (0 = none)`，
  带 `standing_dwell_ticks=… standing_dwell_action_max=…`。
- **闸门值怎么定（判据先校准；08:45 更正）**：8.11 (1) 第一版分箱把 HOME 减错了线序（8.13 (0)）。更正并去重后（104 次交接，8 次摔）：
  walk 最后一拍腿部动作 < 0.3 rad 的 43 次 0 摔；0.3–0.45 的 36 次 4 摔（11%）；0.45–0.6 的 16 次 2 摔；≥ 0.6 的 9 次 2 摔。
  动作闸门单独取 0.45 只能挡住 8 次摔里的 4 次 —— 真正分得开的是躯干前倾，所以又加了 v3 的倾角闸门（8.14）。
  固件闸门量的是网络原始输出 `last_action`；两个契约都是 action_scale 1.0、无目标滤波，原始动作 =（目标 − HOME）·V/7.4，
  与黑匣子统计只差 2–5%，可以当作同一口径。
- **实现**（`robotd/src/control.rs`）：`standing_after_dwell()` 多两个入参 `action_ok / gate`；闸门关着时 `band_ticks` 继续累加（供 250 拍兜底用），
  闸门开着不会让交接早于 dwell。`LEG_ACTION_SLOTS = [0,1,2,3,4,9,10,11,12,13]`（头/嘴的槽位不参与）。
  `Controller` 加 `standing_dwell_action_max` 字段（`carry_over` 带过去，`reset` 不清设置）、`set_standing_dwell_action_max()`（非有限值 / ≤0 → 0.0）、
  `standing_dwell_action_max()`。`main.rs`：`parse_standing_dwell_action_max()`（有限且 ≥0 才认），`try_controller` 里设置并打日志。
- **改前备份（v1 状态）**：`robotd/src/control.rs.bak-gate-20261214-080702`、`main.rs.bak-gate-20261214-080702`
  （测试机 `/root/kissqy-firmware/robotd/src/*.bak-gate-20261214-080829`）。v2 的三个源文件本机与测试机 md5 一致：
  control `3c9c21a9…`、main `e1e005ea…`、`standing_dwell_tests.rs` `8b1a2d0a…`。
- **测试（测试机）**：v2 新增 6 个，**6/6 通过**。
  纯逻辑 2 个：`action_gate_holds_walk_until_its_own_output_calms`（动作大于闸门 → 继续 walk；动作降到闸门下且 dwell 已满 → 交）、
  `action_gate_does_not_shorten_the_dwell`；解析 3 个：`gate_unset_or_blank_is_no_gate_and_zero_is_no_gate`、
  `gate_takes_a_plain_non_negative_number`、`gate_rejects_what_cannot_be_meant`（`-0.5 / NaN / inf / -inf / 0.45rad / big / 1e400` 都不认）；
  真网络端到端 1 个（`--ignored`）：`an_action_gate_holds_walk_until_its_own_output_calms`
  （dwell=2、闸门=0.5；每拍把 `last_action[3]`（腿）置 2.0 → 第 1–4 拍都是 walk（前 2 拍靠 dwell、后 2 拍靠闸门）；
  换成 `last_action[6]`（头）= 2.0、腿为 0 → 当拍交 stand）。
  过滤词 `gate`：5 过 / 1 忽略，`--ignored` 1 过；过滤词 `dwell`：12 过 / 2 忽略，`--ignored` 2 过。
  全套回归 `cargo test -p robotd --bin robotd -- --test-threads=1`：**291 过 / 24 败 / 5 忽略**（v1 是 286 / 24 / 4，基线 278 / 24 / 2）；
  **24 个失败名单逐名相同**（`diff /root/fail_base.txt /root/fail_dwell2.txt` 为空）。累计新增 16 个（10 + 6），全过。
- **交叉编译**：`cargo build --locked --release -p robotd --target aarch64-unknown-linux-gnu`（增量 16.3 s，1 条弃用链接选项警告）→
  `E:\duck_work\fw_backup_20261214\robotd_89c8db44_dwell_gate`，6795952 字节，sha256
  `89c8db44d6f1134eb0ca02ae265008c597175cd6b870b55a5c847d1e8a555461`，AArch64 ELF（`decel_fall/elf_check.py`），与构建产物逐字节相同（`cmp`）；
  内含 `ROBOTD_STANDING_DWELL_ACTION_MAX` 和上面那条日志串（`grep -a -c` 各 1 处），v1 二进制里没有这个变量名（0 处）—— 两个文件确实是不同版本。
  v1 保留：`fw_backup_20261214\robotd_3cd1fb97_dwell`（6791792 字节，sha256 `3cd1fb97…`）。
- **未上机，部署必须用户在场。** 上机顺序（草案）：A = v2 二进制 + 只设 `ROBOTD_STANDING_DWELL_TICKS=25`（行为应与 v1 相同）→
  B = 再加 `ROBOTD_STANDING_DWELL_ACTION_MAX=0.45`。每轮 journal 核对两个数值，黑匣子全速率录"行驶 → 松杆"，
  看策略槽位时间线 walk×N → stand 里的 N，以及交接那一拍的腿部目标幅度。
  若 N 顶到 250，说明 walk 在零指令下动作不降、闸门形同虚设 —— 那就改思路（问题在 walk 槽零指令原地踏步，不在交接规则）。
  **回退**：删 drop-in 重启 = 新二进制的默认 = 原规则；要回旧二进制用部署前的备份。
- **如实预期**：v2 与 v1 一样只治"交接时机"，不改变 stand 槽静站时的共振；闸门值来自 60 ms 黑匣子的"目标"统计，未经真机校准。
  仿真链路/回放复现不了这种交接（8.11 (2) 已撤回，见 8.13 (4)），所以这一项的收益**只能在真机上量**。
"""
SEC8 = SEC8.replace("<!-- SEC8-END -->", "\n" + SEC812.rstrip("\n") + "\n<!-- SEC8-END -->")
SEC813 = r"""### 8.13 08:30–08:45：更正 §8.11；真机交接帧开环核对——松杆时"躯干前倾 ≥3°"是分水岭；重训候选在同一批真机输入上同样翻转

**(0) 更正（我自己的错）**：`handover_feats.py` / `real_state_replay.py` / `show_fall_handover.py` 把**训练序**的 HOME 直接减在 **wire 序**的黑匣子数组上。
黑匣子 q/tg 是 wire 序 `[左腿5, 颈头4, 嘴(9), 右髋偏航(10), 右髋侧摆(11), 右髋俯仰(12), 右膝(13)]`（右踝被 [:14] 截掉），
HOME 是训练序 `[…, 右髋偏航(9), 右髋侧摆(10), 右髋俯仰(11), 右膝(12), 右踝(13)]`（`pkg_build/models/<sha>/deployment-contract.json` 的 `runtime_home_rad`）。
右腿四个关节的 HOME 错了一位：右膝动作整体多算 0.458 rad、右髋俯仰多算约 0.45 rad。帧间差分（抖动、关节速度）不受影响。
已修：`patch_handover_wireorder.py`、`patch_replay_wireorder.py`。§8.11 (1) 的表、§8.12 的闸门值依据、§8.9 (4) 的"≈0.7–1.2 rad 膝动作"（实为 0.25–0.7）以本节为准。
另：事件文件互相重叠，同一拍会出现在多个文件里 —— 去重后是 **104 次松杆交接、8 次摔**（之前报的 150 / 11 含重复）。

**(1) 更正并去重后的统计**（`handover_tilt_gate.py` → `handover_tilt_gate.txt`；按 wall 时间戳去重，交接帧已倾 ≥45° 的不计）：

| 松杆那一拍的条件 | 分箱 | 交接 | 摔 |
|---|---|---|---|
| 躯干前倾（gx>0 = 向前） | < 1.5° | 80 | 1（1%）|
| | 1.5–3° | 8 | 1（12%）|
| | **≥ 3°** | **16** | **6（38%）** |
| walk 最后一拍腿部动作最大 | < 0.3 rad | 43 | 0 |
| | 0.3–0.45 | 36 | 4（11%）|
| | 0.45–0.6 | 16 | 2（12%）|
| | ≥ 0.6 | 9 | 2（22%）|

摔的 8 次逐条：7 次交接帧前倾 1.6–5.1°，另 1 次是侧倾 9.5°（8 次的前倾中位 4.1°）；没摔的 96 次前倾中位 −0.1°。

| 若交接只在满足条件时发生 | 被挡掉的交接 | 其中摔 | 放行 | 放行里摔 |
|---|---|---|---|---|
| 动作 ≤ 0.45 | 25 | 4/8 | 79 | 4 |
| 前倾绝对值 ≤ 3° | 23 | 6/8 | 81 | 2 |
| 前倾绝对值 ≤ 3° 且 侧倾绝对值 ≤ 3° | 67 | 7/8 | 37 | 1 |
| 动作 ≤ 0.45 且 前倾 ≤ 3° 且 侧倾 ≤ 3° | 73 | 7/8 | 31 | 1 |

这是相关，不是因果：交接之后录到的是在役 stand 槽的动作，没法离线模拟"walk 继续跑"会怎样 —— 那一步只能上机对照。

**(2) 开环核对**（`handover_openloop.py` → `handover_openloop.txt` / `.json`；在役 stand ONNX，sha256 38342156… 与部署目录名一致；onnxruntime CPU）：
- **对照先过**：交接后 ≥1.5 s 的平静站立 4802 帧，预测 − 记录 的腿部 |误差| 中位 **0.010 rad**（记录动作幅度中位 0.027）→ 重建口径成立
  （关节顺序、HOME、重力 (gx, gy, −√)、上一拍动作 = 上一拍原始输出、指令 0）。
- 摔的交接：网络同样输出逐帧翻转，预测抖动 0.92–1.01、记录 0.93；没摔的交接：预测 0.19–0.20、记录 0.20（三种速度口径、陀螺开/关都一样）。
- 第 0 帧各路输入换成 0 后预测的变化（中位，摔 vs 没摔）：重力 0.175 vs 0.052；上一拍动作 0.095 vs 0.059；关节速度 0.027 vs 0.015；陀螺 0.016 vs 0.013。
- 反事实"第 0 帧上一拍动作置 0"：摔的 8 次仍然 8/8 翻转（抖动 1.04）→ "walk 的上一拍动作串槽"不是原因，这条假说彻底放下。
- 速度、陀螺都置 0：摔的 6/8 仍翻转 → 主要由 关节角 + 重力 + 网络自身的上一拍递归 决定。

**(3) 候选在同一批真机输入上**（`handover_openloop_cand.py` → `handover_openloop_cand.txt` / `.json`；
自滚 = 上一拍用候选自己上一帧的输出，关节角仍用真机记录值；翻转 = 交接后 9 帧（≈0.5 s）腿部相邻帧 |Δa| 均值 > 0.5）：

| 模型 | 摔的 8 次：翻转 / 第 0 帧腿动作最大 / 抖动 | 没摔的 96 次：翻转 / 抖动 |
|---|---|---|
| 在役 run16@750 | 8/8 / 0.48 / 1.03 | 18/96 / 0.23 |
| r17k_250 | 8/8 / 0.46 / 1.06 | 20/96 / 0.24 |
| r17m_250 | 6/8 / 0.41 / 0.69 | 10/96 / 0.25 |
| r17m_500 | 6/8 / 0.40 / 0.68 | 3/96 / 0.18 |
| r17n_500 | 8/8 / 0.55 / 0.97 | 29/96 / 0.30 |
| r17q_250 | 6/8 / 0.45 / 0.76 | 15/96 / 0.27 |
| r17q_500 | 4/8 / 0.32 / 0.57 | 4/96 / 0.22 |
| r17r_250 | 7/8 / 0.48 / 0.74 | 19/96 / 0.31 |

- **现有各条重训线（增益 / 延迟 / 速度噪声随机化）没有一条改变网络对"松杆时前倾、迈步中"状态的反应。** 它们改善的是静站的耐噪声、耐舵机偏差。
  r17q_500、r17m_500 在没摔的输入上更平静（翻转 4/96、3/96），但它们在噪声维链路上摔 39–58%（§8.7），且在摔的输入上仍翻转 4–6/8。
- 局限（如实）：开环；只有 8 次摔；关节速度和陀螺是重建值；它证明的是"反应类似在役件"，不是"真机一定摔"。

**(4) 对仿真回放结论的更正**：见 8.11 (2)。"差别不在交接那一刻的状态"这句话撤回 —— 状态就是问题（前倾），仿真回放只是复现不了。

**(5) 含义**：
- **主解法改为固件**：松杆后让 walk 网络接着控，等躯干站直（前倾、侧倾都不超过 3°）且腿的动作降下来再交给 stand 槽 —— v1/v2（8.10/8.12）+ v3 倾角闸门（8.14）。
  walk 网络会迈步，是唯一接得住前倾的；真机上 walk 线 8.8 分钟 0 摔（§7）。
- **重训降为背景的裕度改进。** 若要让模型自己接得住，需要"交接态重置池（前倾 + 迈步中 + 带速度）+ 从第 0 拍起的动作变化率惩罚"，
  并用本节的开环翻转率做验收（真机输入、不经过仿真）—— 待做。
- 上机仍需：全速率记录（v4 + v5 黑匣子）+ dwell/闸门对照，每个条件 ≥ 60 次松杆（基线 8/104 ≈ 8%）。
"""
SEC8 = SEC8.replace("<!-- SEC8-END -->", "\n" + SEC813.rstrip("\n") + "\n<!-- SEC8-END -->")
SEC814 = r"""### 8.14 08:40–08:50：固件 v3 = dwell + 动作闸门 + 躯干倾角闸门——已实现、已测、已交叉编译，**未上机**

**是什么**：在 v2 的基础上，"walk → stand"交接再等一个条件：**躯干两个方向的倾角（前倾 = asin(gx)、侧倾 = asin(gy)）都不超过设定度数**。
依据是 8.13 (1)：松杆那一拍前倾 ≥3° 的 16 次摔 6 次（38%），3° 以内的 88 次摔 2 次；"前倾 ≤3° 且侧倾 ≤3°"能挡掉 8 次摔里的 7 次。
和动作闸门一样，只在 dwell > 0 时起作用；最长等到摇杆连续回中满 250 拍（5 s）兜底交接。

- **配置**：环境变量 `ROBOTD_STANDING_DWELL_TILT_DEG`（度；不设 / 空 / 0 = 不用；非法值记一条 warn 并按 0 处理）。
  三个变量一起出现在启动日志那一行里（`standing_dwell_ticks=… standing_dwell_action_max=… standing_dwell_tilt_deg=…`）。
- **实现**（`robotd/src/control.rs`）：纯函数 `trunk_upright(gravity, max_deg)`（重力不是单位方向量 / 非有限值 → 不算站直，宁可多等）；
  `walk_is_calm(action_max, last_leg_absmax, gravity, tilt_deg)` 把"动作闸门 且 倾角闸门"合成一个结论交给 `standing_after_dwell`
  （它的 `action_ok` 参数改名 `calm`，逻辑不变）；`Controller` 加 `standing_dwell_tilt_deg` 字段、`set_standing_dwell_tilt_deg()`、
  `standing_dwell_tilt_deg()`，`carry_over` 带过去。`main.rs`：`STANDING_DWELL_TILT_DEG_ENV`、`parse_standing_dwell_tilt_deg()`、设置、日志。
  另：把 `Sit::Up` 分支里 else 块的缩进理正（旧热修留下的，纯空白；`patch_fw_indent.py` 自检"去掉行首空白后逐行相同"），
  并改掉函数文档里引用的旧统计（"150 次里摔的都在 0.5 rad 以上"是线序错误的版本）。补丁 `patch_fw_lean_gate.py`、`patch_fw_indent.py`。
- **改前备份**（v2 状态）：`control.rs.bak-lean-20261214-084131`、`main.rs.bak-lean-…`、`standing_dwell_tests.rs.bak-lean-…`；
  缩进前 `control.rs.bak-indent-20261214-084731`。测试机同份：`*.bak-lean-20261214-084316`、`*.bak-indent-20261214-084739`。
  v3 三个源文件本机与测试机 md5 一致：control `5dca4d3b…`、main `42eac6ae…`、`standing_dwell_tests.rs` `1e9f3018…`。
- **测试（测试机，最终源码）**：v3 新增 6 个，**6/6 通过**。
  纯逻辑 2 个：`trunk_upright_measures_both_leans`（前 / 后 / 侧倾、NaN、零向量）、`lean_and_action_gates_each_hold_the_handover`；
  解析 3 个：`lean_gate_unset_or_blank…`、`lean_gate_takes_a_plain_non_negative_number_of_degrees`、`lean_gate_rejects_what_cannot_be_meant`；
  真网络端到端 1 个（`--ignored`）：`a_lean_gate_holds_walk_while_the_trunk_leans`（前倾 5° > 闸门 3° → 第 1–4 拍都是 walk；回正 → 当拍交 stand）。
  原 setter / carry_over 端到端测试补了倾角闸门的断言。
  过滤词 `lean`：5 过 / 1 忽略，`--ignored` 1 过；`dwell --ignored` 2 过；`gate --ignored` 2 过。
  全套回归：**296 过 / 24 败 / 6 忽略**（v2 是 291 / 24 / 5，基线 278 / 24 / 2）；**24 个失败名单逐名相同**
  （`diff /root/fail_base.txt /root/fail_dwell3.txt` 为空；日志 `decel_fall/fw_v3_vm2.log`）。累计新增 22 个（10 + 6 + 6），全过。
- **交叉编译**：17 s，1 条弃用链接选项警告 → `E:\duck_work\fw_backup_20261214\robotd_5b6a0589_dwell_gate_lean`，6794448 字节，sha256
  `5b6a058945e5e8c8cd3dba970406b6a1cef16995585fbd26eb4e67eea1299166`，AArch64 ELF，与构建产物逐字节相同；
  内含三个环境变量名和新的日志串；v2 二进制里没有 `ROBOTD_STANDING_DWELL_TILT_DEG`（0 处）。v1、v2 两个文件保留。
- **未上机，部署必须用户在场。** 上机顺序（草案，替换 8.12 的那套）：
  A = v3 二进制 + `ROBOTD_STANDING_DWELL_TICKS=25`（与原规则只差 0.5 s）→ B = 再加 `ROBOTD_STANDING_DWELL_TILT_DEG=3` →
  C = 再加 `ROBOTD_STANDING_DWELL_ACTION_MAX=0.45`。每个条件 ≥ 60 次松杆（含高速松杆），
  用 `handover_feats.py --from <上机时间> --tag <条件>` 出同一口径的摔率表，与基线 8/104 比。
  journal 核对三个数值；黑匣子全速率看 walk×N → stand 里的 N，以及交接那一拍的前倾和腿动作。
  **要盯的风险**：① walk 网络带零指令时会不会原地踏步、站不直 —— 若 N 总是顶到 250，说明闸门形同虚设；
  ② 闸门期间前倾会不会继续变大（walk 也接不住）—— 那就不是交接规则的问题。
  **回退**：删 drop-in 重启 = 新二进制的默认 = 原规则；要回旧二进制用部署前的备份。
- **如实预期**：v3 仍是"交接时机"的修正，不改变 stand 槽静站的共振，也不改变网络对前倾输入的翻转倾向（8.13 (2)(3)）——
  它保证的是尽量不把"正在前倾"的鸭子交给 stand 槽。仿真里"松杆后 0.5 / 1.0 s 再切 → 0% 摔"是 32 env 的佐证，不是证明。
"""
SEC8 = SEC8.replace("<!-- SEC8-END -->", "\n" + SEC814.rstrip("\n") + "\n<!-- SEC8-END -->")
SEC815 = r"""### 8.15 08:55–09:30：训练侧新方案 run17s（交接态重置池）——环境自检抓到自己写的两处错；run17q / run17r 停；在役策略的交接基线

**(1) 重训线收口**：r17r_250 的仿真门 09:01 出结果——环路 7/7 变体链摔最高 66.7%、接手最高 66.7% → 未过；
噪声维白噪声链摔最高 47.9%、接手最高 12.5% → 未过。至此 k / m / n / q / r 五条线的存点没有一个过得了环路门
（n 线 r17n_500 在标称下 0/0，但增益 ×2 下 22.9/20.8%、延迟 12 步 87.5/79.2%），而且在同一批真机输入上都照样翻转 4–8/8（8.13 (3)）。
**run17q 停在 1233 迭代（08:54；存点 250/500/750/1000 保留），run17r 停在 831 迭代（09:17；存点 250/500/750 保留）**，卡让给 run17s。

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
第一个跑完 (a) 的是 r17q_750：摔的 4/8 翻转（未过）。小瑕疵：09:22 那一轮 (b) 的结果文件名前缀写错（`verify_handover_reset_handover_battery_*.json`），09:23 已改，只影响 r17q_750 这一个存点的三条记录。

**(8) 如实预期**：
- 交接态里只有姿态和重力是真机实测；关节速度、倾角变化率是 20 Hz 差商估的（噪声占大头），根线速度是随机数。它教给网络的是"从这样的分布出发别翻转、别摔"，不是复现那 104 次交接。
- 重训**不代替**固件 v3 上机对照（8.14）：固件闸门管"尽量不把正在前倾的鸭子交出去"，run17s 管"交出去也接得住"，两者叠加。鸭子没开机，两者都还没在真机上验证。
- 若 run17s 的存点在 (a) 上仍是 4–8/8：说明问题不在"没见过这种起点"，下一步应转向输入侧（真机关节速度 / 重力观测的真实噪声谱，要等全速率记录），而不是继续加迭代。
"""
SEC8 = SEC8.replace("<!-- SEC8-END -->", "\n" + SEC815.rstrip("\n") + "\n<!-- SEC8-END -->")
SEC816 = r"""### 8.16 09:30–09:55：上机前的仿真预检——"回中后 walk 站定侧倾 ≈3.8°"，v3 的倾角闸门会把 92–95% 的松杆挡到兜底 → 固件 v4；run17s 首存点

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
"""
SEC8 = SEC8.replace("<!-- SEC8-END -->", "\n" + SEC816.rstrip("\n") + "\n<!-- SEC8-END -->")

# ================= 2026-12-14 11:05 (§8.17): 探针泄漏更正 / 开环门作废 / 目标跳变 / 按状态电池 / 2×2 对照 =================
def loop_x_table():
    """环路维 + 噪声维横向表 (§8.17 (2)): 每格 = 链摔% 两档 ｜ 接手摔% 两档。
    环路行只从 verdict 的 probe 节取, 噪声行只从 probe_noise 节取 —— probe.rows 里其实 13 行都有, 作废噪声维时那里面的 6 行没删 (见 show_loop_table.py)。"""
    order = [("在役件", "deployed"), ("r17s_250", "r17s_250"), ("r17s_500", "r17s_500"), ("r17s_750", "r17s_750"), ("r17s_1000", "r17s_1000"),
             ("r17s_1250", "r17s_1250"), ("r17s_1499", "r17s_1499"), ("r17t_250", "r17t_250"), ("r17t_500", "r17t_500"), ("r17t_750", "r17t_750"),
             ("r17t_1000", "r17t_1000"), ("r17t_1499", "r17t_1499"), ("r17n_500", "r17n_500"), ("r17q_750", "r17q_750")]
    rows = [("标称（训练口径）", "base 训练口径", "probe", "✓"), ("舵机 kp ×2.0", "舵机 kp ×2.0", "probe", "≈上限（实测 ≲1.6×）"),
            ("执行器延迟 6–12 步", "执行器延迟 6-12 步", "probe", "≈上限（实测 ≲6 步）"), ("舵机 kp ×3.2", "舵机 kp ×3.2", "probe", "超出"),
            ("指令延迟常数 12 步", "指令延迟常数 12 步", "probe", "超出"),
            ("白噪声 σ2.5", "速度观测噪声 σ2.5", "probe_noise", "✓"), ("白噪声 σ2.5 + kp ×1.3", "速度观测噪声 σ2.5 + 舵机 kp ×1.3", "probe_noise", "✓"),
            ("白噪声 σ2.5 + kp ×2.0", "速度观测噪声 σ2.5 + 舵机 kp ×2.0", "probe_noise", "略超"), ("白噪声 σ2.5 + 延迟 12 步", "速度观测噪声 σ2.5 + 延迟常数 12", "probe_noise", "超出"),
            ("有色 σ4·τ150ms", "速度观测有色噪声 σ4·τ150ms", "probe_noise", "未实测（余量）"), ("有色 σ4·τ150ms + kp ×1.3", "速度观测有色噪声 σ4·τ150ms + 舵机 kp ×1.3", "probe_noise", "未实测（余量）")]
    data, cols = {}, []
    for label, stem in order:
        p_ = VD / ("verdict_%s.json" % stem)
        if not p_.is_file():
            continue
        v_ = json.loads(p_.read_text(encoding="utf-8"))
        got = False
        for _, name, sec, _ in rows:
            r_ = ((v_.get(sec) or {}).get("rows") or {}).get(name)
            if r_ and "chain_fell" in r_:
                data.setdefault(name, {})[label] = "%s ｜ %s" % ("/".join("%.1f" % x for x in r_["chain_fell"]), "/".join("%.1f" % x for x in r_["cap_fell"]))
                got = True
        if got:
            cols.append(label)
    if not cols:
        return "（还没有干净的数字）"
    out = ["| 变体 | " + " | ".join(cols) + " | 真机范围 |", "|---|" + "---|" * len(cols) + "---|"]
    for label, name, _sec, rng in rows:
        out.append("| %s | %s | %s |" % (label, " | ".join(data.get(name, {}).get(c, "待测") for c in cols), rng))
    return "\n".join(out)


def _note_after_line(prefix, note):
    """SEC8 里以 prefix 开头的那一行 (必须恰好一行) 下面挂一条更正; 可重复。"""
    global SEC8
    ls = SEC8.split("\n")
    idx = [i for i, l in enumerate(ls) if l.startswith(prefix)]
    assert len(idx) == 1, "SEC8 锚点不唯一/找不到: %s (%d)" % (prefix[:30], len(idx))
    if note.strip() not in SEC8:
        ls[idx[0]] = ls[idx[0]] + "\n" + note
        SEC8 = "\n".join(ls)


SEC817_HEAD = r"""### 8.17 10:20–11:05：三处更正 —— 环路探针的延迟泄漏（噪声维作废重测）；“真机输入开环翻转”不能当门；仿真交接电池不分真机摔 / 没摔；换成“切换目标跳变”

**(1) 环路探针 bug：指令延迟覆盖泄漏给同进程里后面的变体**（`decel_fall/patch_loop_probe_leak.py`、`verify_probe_leak.py`、`invalidate_noise_rows.py`）
- 现象：`verdicts/probe_r17s_250.log` 的“生效参数”里，r17s_250 的“速度观测噪声 σ2.5”摔 75%，而新一轮进程里最先跑的“σ2.5 + kp×1.3”摔 0%。
- 原因：`loop_probe.build_env_over` 里 `art.actuators = new` 改的是各次建环境**共用**的机器人配置对象 → 带延迟的变体跑过之后，同一进程里后面的变体都带着 (12, 12) 的指令延迟。
  kp 是建好环境后写进执行器实例的，不泄漏。
- 后果：13 变体一次跑的候选，噪声维 6 行里 5 行（除“σ2.5 + 延迟常数 12”）实际多带了 12 步延迟；单独起进程跑噪声维的参照件（在役件、r17n_500）白噪声 3 行干净、有色 2 行带延迟。
- 改法：cfg 在任何覆盖之前 `deepcopy`；建完环境后**断言** 生效 act_lag == 请求值（没请求 = 训练默认 (3, 6)），kp 同。验证（`verify_probe_leak.py`）：
  ① 带覆盖 (12, 12) / kp 2.0 → ② 不带覆盖 → 生效 (3, 6) / 1.0 → ③ (6, 12)。队列重跑后的 `q4_ref_noise.log` 逐条核对：噪声维每次建环境都是 (3, 6)，只有“σ2.5 + 延迟常数 12”是 (12, 12)。
- 作废范围：`decel_fall/loop_probe*.json` 里名字以“速度观测”开头的行共 66 行（整份备份 `decel_fall/bak/noise_leak_20261214-102500/`）；10 份 verdict 的 `probe_noise` 一节删掉、改成 INCOMPLETE。
  **环路 7 变体不动**（前三个变体之前没有任何延迟覆盖；带延迟的变体本来就带）。小尾巴：verdict 的 `probe.rows` 里那 6 行污染的噪声行还留着（作废时只删了 `probe_noise` 一节），队列重测后 `summarize` 会刷新；`show_loop_table.py` 已改成只从各自的节取数。
- **因此作废的旧结论**：§8.5“噪声维才是分水岭”、§8.9 (1)“r17q_250 仍怕噪声 / k、m、q 在 250 迭代都怕噪声”、§8.13 (3) 里“r17q_500、r17m_500 在噪声维链路上摔 39–58%”、README 同句。
  在役件与 r17n_500 的白噪声 3 行（σ2.5 / +kp×1.3 / +kp×2）是各自进程里最先跑的，仍然成立。

**(2) 修后重测（队列 4 10:27 重启；由 `patch_journal_sec8.py` 从 verdict 现生成，重跑即刷新）**

"""

SEC817_TAIL = r"""

读数：
- 干净条件下，在役件与 r17n_500 在噪声维上基本一样（σ2.5 都是 0/0，σ2.5 + kp×2 都摔 10–19%）→ “噪声鲁棒性”那条线（run17n）没有带来区别。
- **r17q_750（增益 + 延迟随机化）在每个环路变体上都比在役件稳**：kp×3.2 链摔 8.3% 对 43.8%；延迟 12 步 43.8% / 接手 14.6% 对 62.5% / 91.7%；kp×2 + 延迟 12 54.2% 对 89.6%。
  它之前被判“环路门未过”，是因为 4 个变体：kp×3.2（链摔 20.8% > 5%）和 3 个带“延迟 12 步”的 —— 都超出真机实测范围（§7.3 更正：走线 8.8 分钟 0 摔 → 等效增益 ≲1.6×、延迟 ≲6 步）。
  实测范围内的三个（标称 / kp×2 / 执行器延迟 6–12）目前只有它全过；r17s_250 kp×2 过（2.1%），执行器延迟 6–12 接手 22.9% 不过；在役件 kp×2 12.5%、执行器延迟 6–12 接手 39.6%，都不过。
- **“7 变体全 ≤5% / ≤10%”这道门按现在的写法连在役件都过不了，需要改 —— 改判据要用户点头；这里只改解读，没改队列里的门槛。**
  建议：进门只看实测范围内的 4 个变体（标称、kp×2、执行器延迟 6–12、白噪声 σ2.5），其余降为“余量”列。

**(3) “真机输入开环翻转 ≤ 1/8”这条主判据作废**（`decel_fall/openloop_why_flip.py` → `openloop_why_flip.log`；`openloop_noise.py` → `openloop_noise.json`）

同一批 104 次交接、同一重建口径，只换其中一路输入（抖动 = 交接后 9 帧腿部相邻帧 |Δa| 均值；翻转 = > 0.5）：

| 反事实 | 在役件 摔的 8 次 | 在役件 没摔的 96 次 | r17s_500 摔的 8 次 | r17s_500 没摔的 96 次 |
|---|---|---|---|---|
| 全用记录（原口径） | 1.03 / 8/8 | 0.23 / 17/96 | 0.77 / 6/8 | 0.14 / 4/96 |
| 关节速度、陀螺置 0 | 0.89 / 6/8 | 0.18 / 14/96 | 0.78 / 6/8 | 0.15 / 4/96 |
| 关节角冻在交接那一帧 | 0.36 / 3/8 | 0.14 / 0/96 | 0.31 / 2/8 | 0.11 / 0/96 |
| 重力冻在交接那一帧 | 0.74 / 5/8 | 0.21 / 15/96 | 0.52 / 4/8 | 0.11 / 0/96 |
| 全部冻在交接那一帧 | 0.06 / 0/8 | 0.02 / 0/96 | 0.02 / 0/8 | 0.01 / 0/96 |
| 全冻 + 第 0 帧上一拍 = 0 | 0.04 / 0/8 | 0.01 / 0/96 | 0.02 / 0/8 | 0.00 / 0/96 |

把状态冻在交接帧、只给关节速度 / 陀螺观测叠加 AR(1) 噪声（τ 150 ms，每档 8 个种子）：

| σ_qd (rad/s) / σ_gyro (°/s) | 在役件 摔 | 在役件 没摔 | r17s_500 摔 | r17s_500 没摔 |
|---|---|---|---|---|
| 0 / 0 | 0.06（翻转 0/64） | 0.02（0/768） | 0.02 | 0.01 |
| 1 / 15（≈ 真机量级） | 0.09（0/64） | 0.05（0/768） | 0.03 | 0.01 |
| 4 / 60 | 0.18（0/64） | 0.12（3/768） | 0.06 | 0.04 |
| 8 / 60 | 0.23（1/64） | 0.19（23/768） | 0.08 | 0.06 |

（真机记录的同一口径：摔 0.94、没摔 0.22。）
- 交接那一拍的姿态本身（关节角 + 重力 + walk 上一拍动作）在役件也不翻（全冻 0.06）；翻转是交接**之后**腿真的动起来才被带出来的（把腿冻住，8/8 → 3/8）。
  原口径 9 帧里喂的正是上代网络自己翻出来的那段腿轨迹 → 它量的是“对一条已经坏掉的轨迹的反应”，区分不了候选闭合之后稳不稳。
- 观测噪声不是起因：状态冻住、只注噪声，到 σ 8 rad/s 也只有 0.23。与 §7.3 的 ∂a/∂v ≈ 0 一致。真机静站的小抖动可以由噪声经闭环放大（§8.9 (3)），
  但松杆摔的那种大翻转要腿先动。
- 所以：§8.15 (7)(a) 作废；§8.15 (8) 第三条的推论撤回；§8.13 (3)“重训线没有一条改变网络对松杆状态的反应”改成“开环测试看不出有没有改变”。
  候选在这张表上的次序（r17s_500 没摔的 4/96、腿冻住时 2/8，都最低）只说明它对乱动的腿反应小一些，不作判据。

**(4) 换一个只用交接帧之前记录的量：切换那一拍的目标跳变**（`decel_fall/handover_step.py` → `handover_step.json` / `.log`）
- 真机 104 次（黑匣子 `tg`，交接第 0 帧 − 前一帧，腿 5 关节）：摔的 8 次 均值中位 **0.42 rad**（p25 0.30 / p75 0.53），没摔的 96 次 **0.19**（0.12 / 0.37）；最大单关节 0.73 对 0.40。
  按跳变均值分箱：0.05–0.20 rad 52 次摔 1（1.9%）；0.20–0.39 26 次摔 3（11.5%）；0.39–0.59 15 次摔 3（20%）；0.59–0.84 11 次摔 1（9.1%）。
  两个槽的 HOME 在腿上平均差 0.073 rad（踝 0.121）—— 切换自带一截跳变。
- 各网络在同一批交接帧上的预测跳变 |A0 − last0|（归一化动作，腿 5 关节均值的中位，摔 / 没摔）：在役 0.38 / 0.22；r17k_250 0.33 / 0.25；r17m_500 0.35 / 0.25；
  r17n_500 0.40 / 0.24；r17q_500 0.35 / 0.26；**r17q_750 0.31 / 0.24**；r17r_500 0.38 / 0.24；**r17s_250 0.25 / 0.17；r17s_500 0.26 / 0.16**。
- run17s 的预测跳变比在役件小约 30%（交接态重置 + 固定动作变化率惩罚在按设计起作用）。相关不是因果（n = 8），只当参考量。

**(5) 仿真闭合回路不分“真机摔的 / 没摔的状态”**（`decel_fall/handover_per_state.py` → `handover_per_state_deployed_{raw,denoised}_1.0-8.0.json`；`make_pool_denoised.py`）
- 做法：prob = 1、real_frac = 1 → 每个 env 从一条真机交接状态出发（记下 env ↔ 池条目），128 env × 24 次重置 = 3072 个样本，1.5 s，训练噪声。

| 在役 stand，仿真 | 样本 | 仿真摔 | 抖动中位 | 翻转 | 真机记录的抖动中位 |
|---|---|---|---|---|---|
| 从“真机摔的 8 次”出发（池里重复 3 遍） | 622 | 10.9% | 0.620 | 67% | 0.937 |
| 从“没摔的 96 次”出发 | 2450 | 10.0% | 0.621 | 67% | 0.223 |

- 逐条秩相关 ρ = 0.02（p = 0.81，104 次）—— 仿真的抖动排不出真机哪些抖。
- 去噪对照：池里的关节速度是 20 Hz 差商，噪声底 0.93 rad/s；按 rms 整体缩放去掉噪声底（没摔的 96 条里 56 条置 0）再跑：摔 10.3% / 0.624，没摔 10.5% / 0.623，ρ = 0.05 —— **不是“假腿速”造成的**。
- 含义：在役网络在仿真里从真机“没摔”的状态出发也抖、也摔 10%，真机上它平静（0.22）且 0/96。仿真对“切换后腿怎么动”的刻画与真机不同
  （候选原因不变：舵机对目标阶跃的响应、电压跌落 + 电压适配、内部滤波 —— §8.9 (7)，都要上机量）。
  所以：**交接电池、环路探针只做同条件横向对比和“裕度”参考，不预测真机；最终以真机行为评测为准。** 比 §8.9 (2) 更进一步：不只是“复现不了摔”，连“哪些状态会出事”都排不出来。

**(6) 对方案与顺序的含义**
- 机制链（真机数据 + 不经仿真的测试）：回中 → 固件当拍 walk → stand → 舵机收到一截目标阶跃（摔的 0.42 rad）→ 腿动起来 → 在役 stand 是高增益位置反馈，逐帧反号 → 0.5–0.9 s 后倒。
  官方配置 `stand = "none"`、零速用 walk（§8.9 (6)），没有这次切换。
- 上机顺序不变、更明确：**第 0 步标定**（v4，`TICKS=250` 不设闸门：回中后 walk 带零指令控满 5 s）是分水岭实验 —— walk 自己撑得住，“停稳再交”就是主解；撑不住，要回 walk 侧找办法。
- 对照改成 2×2：{立即交接 / 停稳再交} × {stand 槽 = 在役 / 候选}，每条件 ≥ 60 次松杆（含高速）。
- stand 槽候选的离线门槛只做“上机资格”：起身两档 ≥ 70%；实测范围内 4 个环路变体链摔 ≤ 5% / 接手 ≤ 10%；交接电池与预测跳变不低于在役件。
- 候选格局：r17q_750（耐增益 / 延迟最强；交接电池摔 0.4–0.8%、翻转 57–65%；预测跳变 0.31）与 run17s（交接最平滑；没有增益 / 延迟裕度）各占一头
  → **run17t**（`E:\duck_work\launch_run17t.py`）= r17q_750 热启动 + 交接态重置池 + 固定动作变化率惩罚，增益 / 延迟 / 噪声随机化保持。
"""
SEC817 = SEC817_HEAD + loop_x_table() + SEC817_TAIL
SEC8 = SEC8.replace("<!-- SEC8-END -->", "\n" + SEC817.rstrip("\n") + "\n<!-- SEC8-END -->")
_note_after_line(
    "**噪声维才是分水岭**",
    "> **更正（10:20，见 8.17 (1)(2)）**：这张表里候选的数字是在“指令延迟泄漏”的探针下测的（多带了 12 步延迟），已作废；干净条件下在役件与 r17n_500 在噪声维上基本一样"
    "（σ2.5 都是 0/0），“噪声维才是分水岭”不成立。表已清空，队列重测后自动回填；横向表见 8.17 (2)。")
_note_after_line(
    "### 8.9 07:00–07:40：",
    "> **更正（10:20，见 8.17 (1)(2)）**：本节 (1) 的噪声维数字（r17q_250 白噪声链摔最大 50%、“k / m / q 在 250 迭代都怕噪声”）是延迟泄漏下测的，作废；"
    "r17q_750 的环路维数字是干净的：kp×3.2 链摔 8.3%（在役 43.8%）、延迟 12 步 43.8% / 接手 14.6%（在役 62.5% / 91.7%）。")
_note_after_line(
    "- **现有各条重训线（增益 / 延迟 / 速度噪声随机化）没有一条改变网络对",
    "  > **更正（10:30，见 8.17 (3)）**：“开环 9 帧翻转”量的是对上代网络自己翻出来的腿轨迹的反应（把腿冻在交接帧，在役件 8/8 → 3/8；全冻住 0/8），区分不了候选"
    " —— 这条判据作废，“没有一条改变反应”的说法撤回。后一句“噪声维链路上摔 39–58%”同样是泄漏下的数字（8.17 (1)）。")
_note_after_line(
    "- (a) **真机输入门**：",
    "  > **作废（10:30，见 8.17 (3)）**：这个口径喂的是交接之后上代网络自己翻出来的腿轨迹，不是交接那一拍的状态；只留作记录，不再当门。换成“切换目标跳变”（8.17 (4)）作参考量。")
_note_after_line(
    "- 若 run17s 的存点在 (a) 上仍是 4–8/8：",
    "  > **撤回（10:30，见 8.17 (3)）**：这条推论建立在“(a) 量的是对交接状态的反应”上，前提不成立。")

# ================= 2026-12-14 18:25 (§8.20): 表函数 + run17u/v 状态 (都从结果文件 / 日志现生成) =================
DW = Path(r"E:\duck_work")
RUNS = Path(r"E:\duck_work\microduck_rl\logs\rsl_rl\microduck_stand")


def _lurch_rows():
    """decel_fall/lurch_table.json (show_lurch_table.py 汇总 handover_tilt_trace.py 的 screen_base / screen_col4 / screen_w25 三次结果)。"""
    _p = Path(r"E:\duck_work\decel_fall\lurch_table.json")
    return json.loads(_p.read_text(encoding="utf-8")) if _p.is_file() else []


def _lurch_cells(d):
    return " ｜ ".join(("%.1f%%" % d[t]) if (d and d.get(t) is not None) else "—" for t in ("base", "col4", "w25"))


def lurch_table_md():
    """§8.20 (3): 全部候选的 仿真判摔率 与 交接后“栽一下”(最大倾角 >30° / >45°) 的比例, 三种噪声。"""
    rows = _lurch_rows()
    if not rows:
        return "（lurch_table.json 还没有）"
    out = ["| 策略 | 仿真判摔率：无额外 ｜ 有色σ4 ｜ 白σ2.5 | 栽一下 >30°：无额外 ｜ 有色σ4 ｜ 白σ2.5 | 栽一下 >45°：无额外 ｜ 有色σ4 ｜ 白σ2.5 |",
           "|---|---|---|---|"]
    for r in rows:
        out.append("| %s | %s | %s | %s |" % ("在役件" if r["stem"] == "deployed" else r["stem"], _lurch_cells(r["fell"]), _lurch_cells(r["over30"]), _lurch_cells(r["over45"])))
    return "\n".join(out)


def run17t_table_md():
    """§8.20 (1): run17t 六个存点 + 两个参照 —— 交接电池 (训练噪声) / 栽一下 / 实测范围内环路 / 起身两档 / 预测跳变。没量的写“—”。"""
    _DF = Path(r"E:\duck_work\decel_fall")
    _lt = {r_["stem"]: r_ for r_ in _lurch_rows()}
    _sp = _DF / "handover_step.json"
    _step = json.loads(_sp.read_text(encoding="utf-8"))["models"] if _sp.is_file() else {}
    _inside = [("probe", "base 训练口径"), ("probe", "舵机 kp ×2.0"), ("probe", "执行器延迟 6-12 步"), ("probe_noise", "速度观测噪声 σ2.5")]
    out = ["| 存点 | 电池（训练噪声）摔 / 翻转 | 栽一下 >30°：无额外 ｜ 有色σ4 ｜ 白σ2.5 | 实测范围内环路 链摔 / 接手 最大 | 起身最低：标称 ｜ 增益×2+延迟12 | 预测跳变 摔 / 没摔 |",
           "|---|---|---|---|---|---|"]
    for stem in ["deployed", "r17q_750"] + ["r17t_%d" % it for it in (250, 500, 750, 1000, 1250, 1499)] + ["r17s_1499"]:
        bp = _DF / ("verify_handover_reset_1.0-8.0_1_256.json" if stem == "deployed" else "handover_battery_%s_1.0-8.0_1_256.json" % stem)
        b = (json.loads(bp.read_text(encoding="utf-8")).get("battery_交接态") or {}) if bp.is_file() else {}
        bat = "%.1f%% / %.0f%%" % (b.get("fell_pct", float("nan")), b.get("chat_flip_pct", float("nan"))) if b else "—"
        vp = VD / ("verdict_%s.json" % stem)
        loop, gu = "—", {}
        if vp.is_file():
            v = json.loads(vp.read_text(encoding="utf-8"))
            ch, cp = [], []
            for sec, name in _inside:
                r_ = ((v.get(sec) or {}).get("rows") or {}).get(name)
                if r_ and "chain_fell" in r_:
                    ch.append(max(r_["chain_fell"]))
                    cp.append(max(r_["cap_fell"]))
            loop = ("%.1f%% / %.1f%%（%d/4）" % (max(ch), max(cp), len(ch))) if ch else "—"
            gu = v.get("getup") or {}

        def _gm(c, _gu=gu):
            g = _gu.get(c) or {}
            return ("%.0f%%" % min(g["getup_success_pct"].values())) if g else "—"
        st = _step.get("deployed(在役)" if stem == "deployed" else stem) or {}
        stt = "%.2f / %.2f" % (st["减速摔"]["p50"], st["没摔"]["p50"]) if st.get("减速摔") and st.get("没摔") else "—"
        out.append("| %s | %s | %s | %s | %s ｜ %s | %s |" % ("在役件" if stem == "deployed" else stem, bat, _lurch_cells((_lt.get(stem) or {}).get("over30")), loop, _gm("nominal"), _gm("kp2_lag12"), stt))
    return "\n".join(out)


def boost_table_md():
    """§8.20 (5): 行驶后松杆 → 立即切 stand 槽 (decel_fall/boost_quality.py): 摔% / 最大倾角中位 / 停稳时间中位, Δv 0.1 与 0.2 两档, 标称与有色σ4。"""
    _DF = Path(r"E:\duck_work\decel_fall")
    out = ["| 策略 | 标称：+0.1 · +0.2（摔 / 最大倾角中位 / 停稳时间中位） | 有色σ4：+0.1 · +0.2 |", "|---|---|---|"]
    for stem in ("deployed", "r17q_750", "r17t_750", "r17t_1250", "r17t_1499", "r17s_1499"):
        p = _DF / ("boost_quality_%s.json" % stem)
        if not p.is_file():
            continue
        rows = {r_["variant"]: r_ for r_ in json.loads(p.read_text(encoding="utf-8"))["rows"]}
        cells = []
        for vk in ("base", "col4"):
            r_ = rows.get(vk)
            b = [x for x in (r_ or {}).get("results", []) if "切stand槽" in x["name"]]
            cells.append("  ·  ".join("%g%% / %.0f° / %s" % (x["fell_pct"], x["max_tilt_p50"], ("%.2fs" % x["stop_s_p50"]) if x["stop_s_p50"] is not None else "未停") for x in b) if len(b) == 2 else "—")
        out.append("| %s | %s | %s |" % ("在役件" if stem == "deployed" else stem, cells[0], cells[1]))
    return "\n".join(out)


def _run_log(tag):
    d, log = DW / ("run17%s_dir.txt" % tag), DW / ("train_run17%s.log" % tag)
    name = d.read_text(encoding="utf-8").strip() if d.is_file() else ""
    t = log.read_text(encoding="utf-8", errors="replace") if log.is_file() else ""
    return name, t


def q5_table_md():
    """§8.20 (6): run17u / run17v 存点的评测结果 (decel_fall/queue5_eval.py → q5_table.json)。没有就写一句。"""
    _p = Path(r"E:\duck_work\decel_fall\q5_table.json")
    t = json.loads(_p.read_text(encoding="utf-8")) if _p.is_file() else {}
    if not t:
        return "（队列 5 还没有结果）"
    out = ["| 存点 | 栽一下 >30°：无额外 ｜ 有色σ4 ｜ 白σ2.5 | >45°：无额外 ｜ 有色σ4 ｜ 白σ2.5 | 仿真判摔率：无额外 | 环路 链摔 / 接手 最大（实测范围内 4 变体） | 起身标称 最低 |",
           "|---|---|---|---|---|---|"]
    for stem in sorted(t, key=lambda s: (s.split("_")[0], int(s.split("_")[1]))):
        r_ = t[stem]
        lu = r_.get("lurch") or {}

        def _c(key, _lu=lu):
            return " ｜ ".join(("%.1f%%" % _lu[k][key]) if k in _lu else "—" for k in ("base", "col4", "w25"))
        lp = r_.get("loop")
        g = r_.get("getup_nominal_min")
        out.append("| %s | %s | %s | %s | %s | %s |" % (
            stem, _c("over30_pct"), _c("over45_pct"), ("%.1f%%" % lu["base"]["fell_pct"]) if "base" in lu else "—",
            ("%.1f%% / %.1f%%" % (lp["chain_max"], lp["cap_max"])) if lp else "—（训练结束后跑）", ("%.0f%%" % g) if g is not None else "—（训练结束后跑）"))
    return "\n".join(out)


def run_status_md():
    """§8.20 (6) 与 README「在训」行共用: run17u / run17v 开没开、跑到第几迭代、落了几个存点、训练里"栽一下即终止"的触发比例。只读文件。"""
    out = []
    for tag in ("u", "v"):
        name, t = _run_log(tag)
        if not name:
            out.append("run17%s：%s" % (tag, "正在起" if t else ("排在 run17u 之后串行，还没起" if tag == "v" else "还没起")))
            continue
        its = re.findall(r"Learning iteration (\d+)/", t)
        lur = re.findall(r"Episode_Termination/handover_lurch:\s+([-\d.e]+)", t)
        run = RUNS / name
        ck = sorted(run.glob("model_*.pt"), key=lambda p: int(p.stem.split("_")[1])) if run.is_dir() else []
        done = DW / ("launch_run17%s.out" % tag)
        dtxt = done.read_text(encoding="utf-8", errors="replace") if done.is_file() else ""
        fin = ("已跑完" if ("%s_EXIT rc=0" % tag.upper()) in dtxt else "异常结束") if ("%s_EXIT rc=" % tag.upper()) in dtxt else "在训"
        out.append("**run17%s %s**（目录 `%s`；迭代 %s / 1500，存点 %d 个%s）" % (
            tag, fin, name, its[-1] if its else "0", len(ck), ("，训练里交接态起步被“栽一下即终止”判掉的比例最近 %.2f" % float(lur[-1])) if lur else ""))
    return "；".join(out)


RUN_EVIDENCE_KEYS = [  # (叫什么, 日志里的前缀) —— 逐字取自 train_run17t.log 的原行
    ("增益随机化", "[mdp] run17k: actuator kp randomization ON"),
    ("延迟随机化", "[mdp] run17m: actuator command-delay randomization ON"),
    ("速度观测噪声", "[mdp] run17n: actor joint_vel obs noise"),
    ("交接态重置", "[mdp] run17s: set_handover_state active"),
    ("动作变化率惩罚", "[mdp] run17s: action_rate_l2 weight fixed at"),
    ("栽一下即终止", "[mdp] run17u: handover_lurch termination active"),
    ("载入的存点", "[INFO]: Loading model checkpoint from:"),
    ("热启动", "[mdp] Patch 5: WARM START from"),
]


def run_evidence_md(tag):
    """守则 §5: 启动证据 = 日志原行。每一项要么给出 train_run17<tag>.log 里的原行, 要么写“缺”。"""
    _name, t = _run_log(tag)
    if not t:
        return "run17%s：日志还没有" % tag
    parts = []
    for label, key in RUN_EVIDENCE_KEYS:
        m = re.search(re.escape(key) + r"[^\n]*", t)
        parts.append("%s：%s" % (label, ("`%s`" % m.group(0).strip()[:170]) if m else "**缺**"))
    return "run17%s —— " % tag + "；".join(parts)

# ================= 2026-12-14 11:37 (§8.18): 起身两档补量; r17s_250 干净噪声维; run17t 开训; 上机出数脚本; 候选横向表 =================
def cand_summary_table():
    """stand 槽候选横向表 (§8.18 (5)): 交接电池 / 实测范围内环路 4 变体 / 起身两档 / 预测跳变。每次从结果文件现生成; 没量的写“—”。"""
    _DF = Path(r"E:\duck_work\decel_fall")
    order = [("在役件", "deployed")] + [("r17s_%d" % it, "r17s_%d" % it) for it in (250, 500, 750, 1000, 1250, 1499)] + \
            [("r17t_%d" % it, "r17t_%d" % it) for it in (250, 500, 750, 1000, 1250, 1499)] + [("r17n_500", "r17n_500"), ("r17q_750", "r17q_750")]
    _seen = {s for _l, s in order}      # 2026-12-14 18:32: lurch_table.json 里新出现的存点 (r17u_* / r17v_*, 队列 5) 追加到表尾
    order += [(r_["stem"], r_["stem"]) for r_ in _lurch_rows() if r_["stem"] not in _seen]
    inside = [("probe", "base 训练口径"), ("probe", "舵机 kp ×2.0"), ("probe", "执行器延迟 6-12 步"), ("probe_noise", "速度观测噪声 σ2.5")]
    sp = _DF / "handover_step.json"
    step = json.loads(sp.read_text(encoding="utf-8"))["models"] if sp.is_file() else {}
    _lt = {r_["stem"]: r_ for r_ in _lurch_rows()}
    out = ["| 策略 | 交接电池（训练噪声）摔 / 翻转 | 实测范围内环路 4 变体：链摔最大 / 接手最大（已测 n/4） | 起身最低成功率：标称 ｜ 增益×2 + 延迟 12 步 | 预测跳变 摔 / 没摔 | 交接后“栽一下”>30°：无额外 ｜ 有色σ4 ｜ 白σ2.5 |",
           "|---|---|---|---|---|---|"]
    for label, stem in order:
        vp = VD / ("verdict_%s.json" % stem)
        if not vp.is_file():
            continue
        v = json.loads(vp.read_text(encoding="utf-8"))
        bp = _DF / (("verify_handover_reset_1.0-8.0_1_256.json" if stem == "deployed" else "handover_battery_%s_1.0-8.0_1_256.json" % stem))
        bat = "—"
        if bp.is_file():
            b = (json.loads(bp.read_text(encoding="utf-8")).get("battery_交接态") or {})
            if b:
                bat = "%.1f%% / %.0f%%" % (b.get("fell_pct", float("nan")), b.get("chat_flip_pct", float("nan")))
        ch, cp, n = [], [], 0
        for sec, name in inside:
            r_ = ((v.get(sec) or {}).get("rows") or {}).get(name)
            if r_ and "chain_fell" in r_:
                ch.append(max(r_["chain_fell"]))
                cp.append(max(r_["cap_fell"]))
                n += 1
        loop = "%.1f%% / %.1f%%（%d/4）" % (max(ch), max(cp), n) if n else "—（0/4）"
        gu = v.get("getup") or {}
        gm = lambda c: ("%.0f%%" % min((gu.get(c) or {}).get("getup_success_pct", {"": float("nan")}).values())) if gu.get(c) else "—"  # noqa: E731
        st = step.get("deployed(在役)" if stem == "deployed" else label) or {}   # 2026-12-14 14:25: 只有在役件映射到 "deployed(在役)"; 别的存点没算过就写"—", 不能兜底成在役件的数
        stt = "%.2f / %.2f" % (st["减速摔"]["p50"], st["没摔"]["p50"]) if st.get("减速摔") and st.get("没摔") else "—"
        _r = _lt.get(stem)      # 2026-12-14 18:25 (§8.20): 交接后"栽一下"的比例 —— 与真机摔率对得上的那个量 (§8.20 (3))
        _lr = " ｜ ".join(("%.1f%%" % _r["over30"][t]) if (_r and _r["over30"].get(t) is not None) else "—" for t in ("base", "col4", "w25"))
        out.append("| %s | %s | %s | %s ｜ %s | %s | %s |" % (label, bat, loop, gm("nominal"), gm("kp2_lag12"), stt, _lr))
    return "\n".join(out)


SEC818 = r"""### 8.18 11:05–11:40：起身两档补量 —— 第二档连在役件都只有 0–8%，r17q_750 两档都过；r17s_250 干净噪声维；run17t 开训；上机第 0 步的出数脚本备好

**(1) 起身**（`E:\duck_work\eval_getup.py`：任务 Rough-Backlash，64 env，成功 = 站立（高 > 0.105 m、倾角 < 30°）保持 2 s；
`decel_fall/verdicts/getup_<run>_<ckpt>_<档>.json`；r17q_750 与 r17s_250 是手工量的，此后队列 4 对 run17s / run17t 的每个存点量标称档）

| 策略 | 档 | 俯卧 | 仰面 | 桥式 | 后仰接手 | 坐姿 | 站立对照 |
|---|---|---|---|---|---|---|---|
| 在役 run16@750 | 标称 | 100% | 100% | 95% | 100% | 100% | 100% |
| **在役 run16@750** | **增益 ×2 + 延迟常数 12 步** | **2%** | **0%** | **6%** | **8%** | **2%** | **3%** |
| **r17q_750** | 标称 | 100% | 100% | 92% | 100% | 100% | 100% |
| **r17q_750** | **增益 ×2 + 延迟常数 12 步** | **100%** | **100%** | **91%** | **100%** | **100%** | **100%** |
| r17s_250 | 标称 | 100% | 100% | 94% | 100% | 100% | 100% |

- **第二档超出真机实测范围（增益 ≲1.6×、延迟 ≲6 步），在役件自己在这一档只有 0–8%** —— “起身两档 ≥ 70%” 按字面连在役件都过不了。
  此前所有候选都因为“两张表全过才量起身”从没量过起身（8.17 (2) 已说明那两张表谁也过不了）。改法（只改解读，不改队列门槛）：标称档 ≥ 70% 作资格，第二档作余量。
- **r17q_750 是目前唯一两档都过的**：增益 / 延迟随机化那条线（run17q）把“舵机失配下还能爬起来”练进了权重；真机舵机与仿真的差别方向未知，这一点对上机有价值。
  桥式一档起身成功 91–95%，但 2 s 后“仍站着”只有 52–66% —— 三个策略都一样（在役件 64%），是起身电池口径下桥式起身后的动作，不是候选带来的退步。
- 队列 4 改动：run17s / run17t 的存点只量标称档（一档 ≈ 13 分钟；`patch_queue4_getup_nominal.py`）；某一档的结果文件已存在就不重跑（`patch_verdict_getup_cache.py`）。

**(2) r17s_250 的干净噪声维**（修后探针，11:05 测完；每格 链摔% 两档 ｜ 接手摔% 两档）：白噪声 σ2.5 **0.0/0.0 ｜ 0.0/0.0/0.0/0.0**（泄漏时显示 75.0/75.0）；
+ kp×1.3 0.0/0.0；+ kp×2.0 6.2/10.4；+ 延迟 12 步 68.8/58.3；有色 σ4·τ150ms 22.9/10.4；+ kp×1.3 12.5/12.5。实测范围内的白噪声两行全过。

**(3) run17t 开训**（11:19:40；`E:\duck_work\launch_run17t.py`；目录 `logs/rsl_rl/microduck_stand/2026-12-14_11-19-40_microduck_stand`；
1500 迭代、每 250 存点；与 run17s 并行，卡上约 8–9 GB）：**r17q_750 热启动 + 交接态重置池 + 动作变化率惩罚固定 −0.6**，增益 U(0.8, 3.0) ×、延迟 U{3..12} 步、
关节速度观测噪声 σ∈U(0.25, 4.0) rad/s、τ∈U(5, 150 ms) 三项随机化保持（= run17q 的范围）。
- 启动证据（`E:\duck_work\train_run17t.log`，守则 §5）：第 8 行 `[mdp] run17k: actuator kp randomization ON (per-env scalar), range=(0.8, 3.0)`；
  第 9 行 `[mdp] run17m: actuator command-delay randomization ON (per-env constant), range=(3, 12) steps`；第 14 行 `[mdp] run17n: actor joint_vel obs noise = AR(1) colored, sigma U(0.25,4) rad/s, tau U(0.005,0.15) s`；
  第 16–17 行 `[mdp] run17s: set_handover_state active, prob=0.25 states=… v=[0.05,0.6] lean<=10 deg pitch_rate=[-25,30] roll_rate<=30 deg/s qd_std=1` / `action_rate_l2 weight fixed at -0.6 from step 0`；
  第 332–333 行 `Loading model checkpoint from: …2026-12-14_06-08-19_microduck_stand\model_750.pt` + `Patch 5: WARM START … common_step_counter 18024 → 0, iteration → 0`。
  `params/env.yaml`：`kp_range (0.8, 3.0)`、`sigma_range (0.25, 4.0)`、`tau_range (0.005, 0.15)`、`set_handover_state` prob 0.25 / real_frac 0.7 / v 0.05–0.6 / pitch_rate −25…30、`action_rate_l2.weight −0.6`。
  第 0–1 迭代平均奖励 0.4 → 2.4（课程从 0 重启；只做健康监测）。
- 队列 4 11:34:36 重启（`patch_queue4_r17t.py`）：run17t 的存点排 run17s 之后、旧存点之前。

**(4) 上机第 0 步的出数脚本备好**（`decel_fall/release_real.py`，旧数据自检过）：对齐 §8.16 (1) 的仿真表 —— 每次回中后 walk 腿动作多快降下来（首次 ≤ 0.45 并保持 0.3 s）、
+0.5 / 1 / 2 / 5 s 的前倾 / 侧倾、各拍满足度、5 s 内摔没摔、交给 stand 那一拍的目标跳变 / 抖动 / 交接后 1.5 s 内摔没摔，外加一张闸门回放表（选阈值用）。
依赖 v4 + v5 黑匣子的 `d.cmd`（请求指令）；旧黑匣子 `--legacy-smoke`：115 次交接、交接后 1.5 s 内摔 8 次、跳变中位 0.19 rad、抖动中位 0.23，与 8.17 (4) / 8.13 一致。
用法：`python release_real.py --from "YYYY-MM-DD HH:MM" --tag <条件>`。

**(5) stand 槽候选横向表**（由 `patch_journal_sec8.py` 从电池 JSON / verdict / `handover_step.json` 现生成，重跑即刷新；全部是“上机资格 + 参考”，不预测真机 —— 8.17 (5)）

""" + cand_summary_table() + r"""

读数（11:37）：r17q_750 在“起身两档、实测范围内环路 4 变体、交接电池摔率”三项上目前唯一全过，预测跳变 0.31 仅次于 run17s；
run17s 系交接电池翻转、预测跳变最低，但没有增益 / 延迟裕度；run17t 等第一个存点。
"""
SEC8 = SEC8.replace("<!-- SEC8-END -->", "\n" + SEC818.rstrip("\n") + "\n<!-- SEC8-END -->")

# ================= 2026-12-14 14:55 (§8.19): run17s 收尾; run17t 跑完; 门槛附近的抽样噪声 =================
SEC819 = r"""### 8.19 12:24–14:55：run17s 跑完并评完全部存点 —— 交接最平滑，但没有增益 / 延迟裕度；run17t 跑完，预测跳变已到 run17s 的水平；门槛附近的抽样噪声

**(1) run17s 收尾**（12:24 跑完 1500 迭代，EXIT=0；最后存点 `model_1499.pt` —— 训练跑满时存点名用最后一个迭代号，run16 跑满时是 `model_1199.pt`。
队列 4 和本生成脚本原先找的是 `model_1500.pt`，12:26 改成 1499，`patch_final1499.py`；队列 12:27 重启）。六个存点（250–1499）14:50 全部评完，逐项数字见 8.18 (5) 的横向表：

- **交接电池（训练噪声）**：摔 0–0.8%，翻转 21–30%（r17s_1499 最低 0.4% / 21%）；在役件 13.3% / 61%。
- **预测跳变**（`handover_step.py`）：摔 0.25–0.27 / 没摔 0.16–0.18；在役件 0.38 / 0.22。
- **起身（标称档）**：六个存点全过，俯卧 100 / 仰面 100 / 桥式 90.6–95.3 / 后仰接手 100 / 坐姿 100。
- **白噪声 σ2.5**：六个存点全是 0/0；σ2.5 + kp×1.3 全 ≤ 2.1%。
- **实测范围内环路里不过的两项**：kp×2 链摔 2.1（250）/ 10.4 / 6.2 / 12.5 / 12.5 / 4.2（1499）%；
  执行器延迟 6–12 链摔 6.2 / 8.3 / 8.3 / 6.2 / 4.2 / 12.5%，接手最高 12.5–29.2%。在役件是 12.5% 与 20.8% / 39.6%。
- 读数：run17s 把“交接平滑”这一项做实了（电池翻转减半以上、跳变小 30%），**但增益 / 延迟裕度与在役件同量级** —— 配方里本来就没有这两项随机化，
  后段存点也没有比前段更好。单独拿它换 stand 槽不是明确的升级；它的价值是证明了“交接态重置池 + 固定动作变化率惩罚”这套做法有效，已交给 run17t。

**(2) run17t 跑完**（14:21，1500 迭代，EXIT=0；最后平均奖励 49.6，只做健康监测；目录 `2026-12-14_11-19-40_microduck_stand`，存点 250 / 500 / 750 / 1000 / 1250 / 1499）。
预测跳变（`handover_step.json`，14:24 重算，全部存点）：

| 存点 | 热启动源 r17q_750 | r17t_250 | r17t_500 | r17t_750 | r17t_1000 | r17t_1250 | r17t_1499 | 参照 r17s（六个存点） |
|---|---|---|---|---|---|---|---|---|
| 预测跳变 摔 / 没摔 | 0.31 / 0.24 | 0.29 / 0.20 | 0.30 / 0.18 | 0.28 / 0.16 | 0.27 / 0.16 | 0.25 / 0.17 | 0.25 / 0.18 | 0.25–0.27 / 0.16–0.18 |
| 第 0 帧腿动作最大（摔） | 0.30 | 0.37 | 0.41 | 0.38 | 0.47 | 0.33 | 0.33 | 0.45–0.60 |

从 r17q_750 出发，1250 / 1499 的预测跳变到了 run17s 的水平，第 0 帧动作幅度比 run17s 小。环路 / 电池 / 起身由队列 4 逐个评（每个存点约 30 分钟，14:50 起），结果进 8.18 (5) 的表。
第一个评的 r17t_250：旧开环口径“摔的 1/8 翻转、没摔 0/96”（第一个做到的；该口径已不作门，8.17 (3)）；交接电池（训练噪声）摔 1.6% / 翻转 52% / 最大倾角中位 59° —— 早期存点，等后面的。

**(3) 门槛附近的数是抽样噪声**（判据先校准）：环路探针每档 48 个 env，链摔 5% 附近的标准误约 1%，10% 附近约 1.4%。
所以 6.2% 对门槛 5%（差 3 个 env）、12.5% 对 10%（差 1 个 env）都不构成“过 / 不过”的证据；run17s 各存点之间的 6.2% 与 12.5% 也在两个标准误之内。
只有明显偏离门槛的数才有意义（在役件延迟 6–12 接手 39.6%、kp×3.2 43.8%；r17q_750 对应 6.2% 与 8.3%）。改判据时建议把这条写进去：门槛附近 ±3% 记“临界”，不算过也不算不过。

**(4) 现在的判断**：
- **r17q_750 仍是唯一在“起身两档、实测范围内环路 4 变体、交接电池摔率”三项全过的候选**（白噪声 σ2.5 一行 14:26 补量：0/0，生效参数核对过是训练默认）。
- run17t 的后段存点是否同时保住 r17q_750 的裕度和 run17s 的交接平滑，等队列评完（预计 18:00 前后）。
- 离线数字只是“上机资格”（8.17 (5)）；上机顺序与 2×2 对照不变（8.16 (5)、8.17 (6)）。
"""
SEC8 = SEC8.replace("<!-- SEC8-END -->", "\n" + SEC819.rstrip("\n") + "\n<!-- SEC8-END -->")

# ================= 2026-12-14 18:25 (§8.20): run17t 评完; 「栽一下」; 候选更正; run17u/v =================
# (表函数 / 状态函数在 HELPERS 里, 由上面 G_ANCHOR 那一处插到 cand_summary_table() 之前 —— 第一版在这里又拼了一份, 回读断言 count == 2 拦住了)
SEC820 = r"""### 8.20 17:28–18:40：run17t 评完；漏看的一层 ——“栽一下”；候选排序更正；run17u / run17v 开训

**(1) run17t 六个存点评完**（17:28，队列 4）。全部数字见下表（每次从结果文件现生成）：

@@RUN17T_TABLE@@

按仿真判摔率读，run17t 每个存点都很好：0–1.6%，实测范围内环路 4 变体里 750 / 1250 / 1499 全过，起身标称档 ≥ 91%（750 的第二档也过：100 / 100 / 90.6 / 100 / 100），
预测跳变 0.25–0.28（在役件 0.38）。**但这张读法漏了一层，见 (3)。**

**(2) 探针第一次 rc=1 的原因（工具问题，结果没被污染，已修）**。12:44 起几乎每个存点的第一次环路探针都在第 10 个变体退出（“已有 9/13 变体”），重试就过。
报错原文一直被重试的日志盖掉；17:35 给 `stand_slot_verdict.py` 加了“失败日志另存”，再用 r17t_1499 的副本从头复现（`verdicts/probe__diag_r17t_1499.fail-175023.log`）：
`Warp CUDA error 2: out of memory` → `RuntimeError: Failed to allocate 353894400 bytes on device 'cuda:0'`，出在 `build_env` 建 576 个 env 的时候。
原因：`decel_capture_gate.run` / `chatter` 结尾只有 `del` + `empty_cache()`，环境对象之间是循环引用，不 `gc.collect()` 不释放 → 同一进程里前面变体的显存越积越多。
修法：`patch_loop_probe_gc.py`（每片跑完 `gc.collect()` + `empty_cache()`，并打一行 `[mem]` 显存余量）。出事的变体没写盘，已有的数不受影响；代价是每个存点多等了约 4.5 分钟。

**(3) 漏看的一层 ——“栽一下”**。
- 起因：`show_battery_full.txt`（17:44）把交接电池的**全部字段**排开。以前只看了摔 / 翻转 / 抖动三列，“最大倾角中位”漏了：大噪声条件下
  在役件 39°、r17q_750 51°、r17t_250 / 500 / 750 是 59 / 55 / 54°、r17t_1250 / 1499 是 16 / 17°、run17s 9–10°，而摔率都只有 0–13%。
- 轨迹（`handover_tilt_trace_base.log`，同一批真机交接态、**无额外噪声**、各策略种子相同）：分布是双峰的 —— 要么 ≤ 10°，要么栽到 50–70° 再回来。
  交接后最大倾角 >45° 的比例：在役件 9.4%（判摔 1.6%）、r17q_750 47.3%（0.4%）、r17t_750 48.8%（0.8%）、r17t_1250 19.1%（0.0%）、r17t_1499 29.7%（0.4%）、run17s_1499 3.1%（0.0%）（同种子跑两次会差 1–2 个 env，这里与下面的表是同一次）。
  峰值出现在交接后第 18–22 步（0.36–0.44 s），九成是前倾，与交接瞬间的速度强相关（秩相关 0.4–0.67）。中位数在双峰之间跳，所以上一条里的“16 / 17°”不代表 r17t_1250 / 1499 不栽。
- 动作（`handover_lurch_pose_base.log`）：栽的那些是**迈一大步接住** —— 最大倾角那一帧有一只脚抬离地 2–7 cm（85–98%），头部最低点都没碰到地（0%），之后 0.3–0.5 s 内回到直立。不是嘴着地，也不是腿不动硬顶。
- **真机对照（`real_tilt_after.txt`，104 次去重松杆的黑匣子）**：交接后 1.5 s 内倾角超过 30° 的一共 13 次，**13 次全部倒地后没再起来**（8 次 0.6 s 内栽到 60° 以上；另 5 次原来归在“没摔”，是 1.1–1.3 s 后才倒的）；没摔的 91 次最大倾角都 ≤ 28°（p50 7.6°、p90 14.4°）。
  **真机上没有“栽过去又救回来”。** 仿真判摔要“倾角 >45° 持续 0.5 s”，“迈一大步、栽过 45°、零点几秒拉回来”因此算没摔。
- 对得上：在役件在仿真里“栽一下”占 9.8%，真机松杆摔 13/104（8 次在交接后 0.6 s 内）。所以与真机摔率对得上的离线量是**“交接后栽一下的比例”**，不是仿真判摔率。
- 全量筛选（18:20，`handover_tilt_trace.py` 对 24 个存点各跑三种噪声，`show_lurch_table.py` → `lurch_table.txt`）：

@@LURCH_TABLE@@

- 读数：① “栽一下”少的只有 run17s 一脉（三种噪声 2.7–9.4%）；② “栽一下”多与训练时**有增益 / 延迟随机化**强相关 ——
  没有的在役件 / r17n_500 / run17s 是 3.5–10.5%（无额外噪声），有的 r17k / r17m / r17q / r17r / run17t 全是 24–52%。推测：延迟 / 增益变化大时“站稳”做不到那么准，
  策略就转去学“迈一大步接住”；奖励里没有一项专门罚它（站立类奖励在栽的那十几拍归零，比真摔一次便宜一个数量级）。③ 噪声敏感性：在役件 无额外 9.8% → 白σ2.5 20.3% → 有色σ4 41.4%；
  run17s 三种都在 2.7–9.4%。真机 8–12% 落在“无额外”与“白σ2.5”之间。

**(4) 候选排序更正（撤回 8.18 (5)、8.19 (4) 的结论）**。
- 撤回：“r17q_750 是唯一全过的候选 / 2×2 对照的候选 stand”。它的低摔率有一部分是靠“栽一下”换来的（r17q_750 三种噪声 48–61%，r17q 整脉 25–61%，都高于在役件的 10–41%）。
  **推断**：按真机“栽过 30° 即摔”的规律，r17q_750 / run17t 整脉上机大概率比在役件更容易摔。依据只有两条（在役件仿真栽 10% ↔ 真机摔 8–12%；真机 13/13），是推断不是定论。
- 现在：**上机 2×2 对照的候选 stand 改为 run17s_1250 / 1499**（“栽一下”2.7–4.3%，在役件 9.8–41.4%；预测跳变 0.25–0.27；起身标称 91–95%）。代价：实测范围内环路有个别项不过门 ——
  1499：执行器延迟 6–12 步（链摔 12.5%、接手 29.2%）；1250：舵机 kp×2 链摔 12.5%、延迟 6–12 接手 22.9%。增益 / 延迟裕度与在役件同量级、略好（在役件最大链摔 20.8% / 接手 39.6%），不如 r17q / run17t 一脉。真机等效延迟 ≲ 6 步，这一项的风险等上机量。
- 旧结论里仍然成立的部分：探针延迟泄漏的更正、开环门作废、仿真闭合回路分不出真机摔 / 不摔的状态（8.17）。

**(5) 行驶后松杆 → 立即切 stand 槽**（`boost_quality.py`，walk 复合体按 0.3 m/s 走 2.5 s，松杆瞬间再加 Δv 后切 stand 槽；每格 = 摔% / 最大倾角中位 / 停稳时间中位）：

@@BOOST_TABLE@@

这一组里标称条件下各策略都不怎么摔（在役件 0%），复现不出真机的 8–12%；有色σ4 下在役件 18.8–25.0%、r17t_750 27.1–37.5%。
同一组“不切、继续用 walk 复合体”在标称变体里摔 56–60%（`verdicts/probe_r17s_250.log` 第 466–469 行）—— 所以“松杆后交给会站立的策略”这个方向是对的，问题在交接本身。

**(6) run17u / run17v 开训**（`E:\duck_work\launch_run17u.py` / `launch_run17v.py`；训练任务补丁 `patch_run17u_env.py`）。
- 新规则：交接态起步的 env 复位后 2 s 内躯干倾角 >30° 就终止（“栽一下 = 摔”，与真机一致）；只动交接态起步的 env，起身训练不受影响；不设 `MICRODUCK_HANDOVER_LURCH_DEG` 时完全不生效。
  干跑（`verify_handover_lurch.py`）：r17t_750 触发 46.9%、在役 27.0%、run17s_1499 3.1%，与轨迹统计的量级一致；触发时交接标记全为真、没有复位后第一拍就触发的；交接概率 0.25 时标记数 82 → 58 不积累。
- 配方：都从 **run17s_1499**（不栽的那一脉）热启动，加 run17t 的增益 / 延迟 / 噪声随机化 + 交接态重置池 + 动作变化率惩罚固定 −0.6 + 新规则，1500 迭代。
  **run17u** 随机化范围同 run17t（增益 0.8–3.0×、延迟 3–12 步）；**run17v** 收窄到真机实测范围 + 余量（增益 0.8–2.0×、延迟 3–8 步），在 run17u 之后串行。
- 状态：@@RUN_STATUS@@
- 存点结果（队列 5 `queue5_eval.py`，每次从 `q5_table.json` 现生成；主指标 = 栽一下 >30°：无额外 / 有色σ4 / 白σ2.5；环路 = 实测范围内 4 变体链摔 / 接手最大；12-15 00:59 已跑完，判定见 12-15 记录 §9.1）：

@@Q5_TABLE@@
- 启动证据（守则 §5，日志原行）：@@RUN_EVIDENCE@@
- 验收：主指标 = 交接后“栽一下”的比例（三种噪声），目标 ≤ run17s（2.7–9.4%）且实测范围内环路 4 变体链摔 ≤5% / 接手 ≤10%（run17s 做不到的那一项）、起身标称档 ≥70%。
- 出过的错：`patch_run17u_env.py` 第一版不满足“可重复执行”，第二次运行把三处插入又插了一遍（行为不变；`patch_run17u_dedupe.py` 去重、脚本已修）；
  第二次运行给 env cfg 做备份时文件名与第一次同秒，把原始备份覆盖成了“打过一次”的版本 —— 已按文本重建（`patch_run17u_orig_backup.py`）。
  回退路径：`mdp.py` ← `mdp.py.bak-run17u-20261214-180735`；`microduck_standup_env_cfg.py` ← `microduck_standup_env_cfg.py.bak-run17u-20261214-180736-original.py`。
- 队列 4 于 18:04 停掉（剩下的都是 r17q / r17r 一脉的旧存点，噪声维数字现在价值不大）；run17u / run17v 的存点要按新主指标重写评测流程后再评。

**(7) 判据更改 —— 待用户确认**（没有擅自改）：① 离线主指标增加“交接后栽一下的比例”（交接态起步 1.5 s 内最大倾角 >30°），以在役件为参照；
② 环路门只看实测范围内的 4 个变体（标称 / kp×2 / 执行器延迟 6–12 / 白噪声σ2.5），kp×3.2 / 延迟 12 步降为余量；③ 起身第二档（增益×2 + 延迟 12 步）降为余量；
④ “真机输入开环翻转 ≤ 1/8”作废（8.17 (3)）；⑤ 门槛附近 ±3% 记“临界”。离线数字仍然只是“上机资格”，真机行为评测才是裁判。
"""
SEC8 = SEC8.replace("<!-- SEC8-END -->", "\n" + SEC820.rstrip("\n") + "\n<!-- SEC8-END -->")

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
- 腿速分档：交接前一拍腿速 rms > 2.5 rad/s 的 4 次里栽 2（都倒），≤ 2.5 的 15 次里 0（Fisher 双侧 p ≈ 0.035；n 小，只当佐证）。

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
SEC8 = SEC8.replace("@@RUN17T_TABLE@@", run17t_table_md()).replace("@@LURCH_TABLE@@", lurch_table_md())
SEC8 = SEC8.replace("@@BOOST_TABLE@@", boost_table_md()).replace("@@RUN_STATUS@@", run_status_md())
SEC8 = SEC8.replace("@@RUN_EVIDENCE@@", run_evidence_md("u") + "<br>" + run_evidence_md("v"))
SEC8 = SEC8.replace("@@Q5_TABLE@@", q5_table_md())

s = J.read_text(encoding="utf-8")
# ① 7.3 标题下加更正指引
old = "### 7.3 环路探针：两条通路各自足以复现（`decel_fall/loop_probe.py`，在役 stand 策略，静站 96 env、交接链每档 48 env）\n"
new = old + "\n> **更正（见第八节）**：本节的\"增益 ≈2×\"\"延迟 ≈9–12 步\"只是按静站抖动幅度对齐出来的；走线真机 8.8 分钟 0 摔把它们都排除了，\n> 真机等效增益 ≈1.3–1.6×、延迟 ≲6 步。本表的仿真数值本身仍然成立。\n"
assert s.count(old) == 1, "7.3 标题锚点"
if "更正（见第八节）" not in s:
    s = s.replace(old, new)
# ② 7.7 占位
old = "（进行中，完成后补：各存点的环路/回放/起身三门数值，以及与在役件的对照。）\n"
new = "（见第八节 8.5–8.7：250 迭代存点的对照与各存点的验收表；队列 4 自动补后续存点。）\n"
assert s.count(old) == 1 or "见第八节 8.5–8.7" in s, "7.7 占位锚点"
s = s.replace(old, new).replace("队列 3 自动补后续存点", "队列 4 自动补后续存点")
# ②b 7.5 末尾指向 v5
old = "和首帧 `d.v`。\n"
if s.count(old) == 1 and "patch_blackbox_v5.py" not in s.split("### 7.5")[1].split("### 7.6")[0]:
    s = s.replace(old, "和首帧 `d.v`。\n\n**12-14 06:20 补**：v4 之后还要打 **v5**（`patch_blackbox_v5.py`：订阅不抽稀、记 `loop.ticks`、同一拍去重），\n否则仍是 60 ms 一帧（混叠 + 旧帧）。见 8.8。\n")
# ③ 第八节整节替换
a, b = "<!-- SEC8-START -->", "<!-- SEC8-END -->"
assert s.count("## 环境备注\n") == 1, "环境备注锚点"
if a in s:
    i, j = s.index(a), s.index(b) + len(b)
    s = s[:i] + SEC8.rstrip("\n") + s[j:]
else:
    s = s.replace("## 环境备注\n", SEC8.rstrip("\n") + "\n\n## 环境备注\n")
# ④ 候选表 + 噪声维表
for start, end, fn in (("<!-- Q3-TABLE-START -->", "<!-- Q3-TABLE-END -->", cand_table),
                       ("<!-- NOISE-TABLE-START -->", "<!-- NOISE-TABLE-END -->", noise_table)):
    t_ = fn()
    i, j = s.index(start), s.index(end) + len(end)
    s = s[:i] + start + "\n" + t_ + "\n" + end + s[j:]
tbl = cand_table()
J.write_text(s, encoding="utf-8")
print("journal patched; 候选表 %d 行" % (len(tbl.splitlines()) - 2))

# ================= README =================
s = R.read_text(encoding="utf-8")
lines = s.split("\n")


def replace_line(prefix, new):
    idx = [i for i, l in enumerate(lines) if l.startswith(prefix)]
    assert len(idx) == 1, "README 锚点不唯一/找不到: %s (%d)" % (prefix[:30], len(idx))
    lines[idx[0]] = new


def replace_sub(prefix, old, new, optional=False):
    idx = [i for i, l in enumerate(lines) if l.startswith(prefix)]
    assert len(idx) == 1, "README 锚点不唯一/找不到: %s" % prefix[:30]
    if old not in lines[idx[0]]:
        if optional:                   # 旧版本文字已被后一条替换掉(版本链): 跳过, 由后一条负责
            return
        assert new in lines[idx[0]], "README 子串找不到(且未替换过): %s" % old[:30]
        return
    lines[idx[0]] = lines[idx[0]].replace(old, new)


replace_sub(
    "| 仿真保真 |",
    "对策：run17k/run17m 起身线微调加增益/延迟随机化（训练中）。已否证：交接跳变、电压、外源观测噪声（§6.5–6.7 的噪声结论作废）。",
    "**真机失配已定量（12-14 记录 §8）**：静站闭环共振线 仿真 5.0–5.6 Hz / 真机 6.11 Hz → 等效舵机增益 ≈1.3–1.6×；"
    "走线真机 8.8 分钟 0 摔 → 延迟 ≲6 步（\"增益≈2×/延迟 9–12 步\"已更正）；激励主要是关节速度观测噪声"
    "（训练 ±0.25 rad/s，真机等效≈2.5，**未实测**）。已否证：真机阻尼偏低（kd/干摩擦 ×0.5 仿真里站不住）、交接跳变、电压、"
    "外源观测噪声（§6.5–6.7 作废）。对策：run17q（增益 + 延迟 + 速度观测噪声三维随机化，12-14 06:08 起训）+ 候选验收加噪声维"
    "（run17k/run17m 的 250 存点在噪声维上链摔 42–73%，不过）。",
    optional=True)
replace_sub(
    "| 仿真保真 |",
    "对策：run17k/run17m（训练中）+ 候选验收加噪声维。",
    "对策：run17q（增益 + 延迟 + 速度观测噪声三维随机化，12-14 06:08 起训）+ 候选验收加噪声维"
    "（run17k/run17m 的 250 存点在噪声维上链摔 42–73%，不过）。")
replace_sub(
    "| 步态/站立（kissqy 自训模型） |",
    "候选 run17k/run17m 训练中，验收",
    "候选 run17m/run17q 训练中（run17k 已停），验收",
    optional=True)      # 2026-12-14 08:52: 该行已由末尾的 replace_line 整行重写, 这里只是历史步骤
replace_sub(
    "| 步态/站立（kissqy 自训模型） |",
    "（环路 7 变体 + 噪声维 4 变体 + 回放 + 起身两档；`queue3_eval.py` 自动评各存点，进度看 `decel_fall\\q3.log`）。"
    "第 250 迭代存点：r17m 在延迟维已优于在役（延迟 12 步链摔 27–38% vs 62–81%），离门槛 ≤5% 还远。走线在真机上是稳的",
    "（环路 7 变体 + 噪声维 6 变体 + 回放 + 起身两档；`queue4_eval.py` 自动评各存点，进度看 `decel_fall\\q4.log`）。"
    "**噪声维是分水岭**：只做增益/延迟随机化的候选（run17k/run17m 的 250 存点）在\"速度观测噪声 σ2.5 + 标称舵机\"下交接链摔 42–73%"
    "（在役件 0%）；只做噪声随机化的 r17n_500 不怕噪声但增益 ×2 下 21–23% → 三维必须一起做。走线在真机上是稳的",
    optional=True)
def append_line(prefix, addition):
    """给某一行追加一句 (可重复: 已含该句则不动)。"""
    idx = [i for i, l in enumerate(lines) if l.startswith(prefix)]
    assert len(idx) == 1, "README 锚点不唯一/找不到: %s (%d)" % (prefix[:30], len(idx))
    if addition not in lines[idx[0]]:
        lines[idx[0]] = lines[idx[0]] + addition


append_line(
    "| 仿真保真 |",
    " **12-14 07:30 追加（§8.9）**：把 11 次真机减速摔的交接状态放回仿真 + σ2.5 噪声 + 标称舵机 → 在役策略摔 0–9%（真机 11/11）"
    "——仿真复现不了真机的摔，验收门只是代理指标；重力观测噪声 σ0.05 也能对上静站抖动，\"速度噪声≈2.5\" 不是定论。")
append_line(
    "| 步态/站立（kissqy 自训模型） |",
    " **换线（12-14 07:35）**：r17q_250 仍怕噪声（白噪声链摔 max 50%）→ run17m 停、**run17r** 从 r17n@500（不怕噪声）热启动再加"
    "增益/延迟随机化（§8.9）。官方默认 `stand = \"none\"`（velstand 自己站），\"松杆即切 stand 槽\"是本机部署了起身策略才有的交接。")
replace_line(
    "  - ✅ 现状：走线模型已补 828g",
    "  - ✅ 现状：走线模型已补 828g（`patch_walk_xml_828g.py`）。**当前最佳因果链**（12-14 第八节更新）：在役 stand 策略闭环裕度只有约 1.25–1.5 倍"
    "——仿真里舵机增益 ×2 或指令延迟 ≥9 步即阈值型失稳（`E:\\duck_work\\decel_fall\\loop_probe.py`）。真机约束已定量：静站闭环共振线 6.11 Hz"
    "（仿真标称 5.0–5.6 Hz，舵机增益 ×1.3 才到 6.11）→ 等效增益 ≈1.3–1.6×；走线真机 8.8 分钟 0 摔（`walk_probe.py`：增益 ×2.0 每 12 s 摔 3–19%、"
    "延迟常数 12 步 75–94%）→ **kp≲1.6、延迟≲6 步**，此前\"增益≈2×/延迟≈9–12 步\"只是按抖动幅度对齐，已更正；激励主要是关节速度观测噪声"
    "（训练 ±0.25 rad/s，真机等效≈2.5，未实测；消融/注入回归 `obs_ablation.py`）。")
replace_line(
    "  - 🔄 在训（12-14）：",
    r"  - 🔄 在训（12-14）：**run17r**（07:35 起，热启动 r17n@500 + 舵机增益 0.8–3.0× + 每 env 常数指令延迟 3–12 步 + 关节速度观测噪声 AR(1) σ∈U(1,8)·τ∈U(5,250 ms)；"
    r"`E:\duck_work\launch_run17r.py`，校验 `decel_fall\verify_jv_on_r.log` 全过）、**run17q**（06:08 起，从在役权重出发的三维随机化，噪声范围 σ∈U(0.25,4)·τ∈U(5,150 ms)；"
    r"250 存点仍怕噪声，看后续存点）；各 3000 迭代、每 250 存点。**已停**：run17k（06:07）、run17m（07:35，对照线，存点 250–1500 保留）。"
    r"**自动评测队列 4**：`E:\duck_work\decel_fall\queue4_eval.py`（等落盘 → 导 ONNX → 13 变体探针 → 两张表都过才回放+起身；"
    r"进度 `decel_fall\q4.log`、结果 `decel_fall\verdicts\verdict_*.json`，评完自动刷新 12-14 记录 §8.7）。run17p（阻尼维度）不启动。")
replace_line(
    "  - 待做：① ",
    r"  - 待做：① 等队列 4 出各存点结果（r17q / r17r 优先，r17m 500–1500 作对照）。候选须 环路 7 变体 + 噪声维白噪声 4 变体（速度观测噪声 σ2.5，单独/叠加增益 ×1.3、×2.0、延迟常数 12）"
    r"链摔 ≤5%/接手 ≤10%、回放 ≤15%、起身两档 ≥70% 才谈上机（有色噪声 σ4·τ150ms 两变体只算余量：行驶段 walk 复合体同样被加噪，量的是 walk 槽）"
    r" ② 鸭子开机后按 12-14 记录 §7.6/§8.8/§8.9 实测，**优先全速率录一次高速松杆**（黑匣子 v4 + v5：`中控页面/calib-panel/patch_blackbox_v5.py`："
    r"订阅 hz=0 不抽稀、记 `loop.ticks`、同一拍去重；本机副本已验证，未上机）——量真实的关节速度观测噪声、陀螺/重力振动、`applied_target_filters`/缩放/电压适配配置、"
    r"舵机 RAM 50 实际 P；单关节阶跃标定 ③ 真机对照项：松杆“停稳再交”（先让 velstand 自己刹车，静止后再交给 stand 槽；官方默认 `stand=none` 就是 velstand 自己站）"
    r"——固件已实现并测过（v1 dwell：10 个单测；v2 dwell + 动作闸门 `ROBOTD_STANDING_DWELL_ACTION_MAX`：再 +6 个，全套回归 291 过 / 24 败 / 5 忽略、失败名单不变；aarch64 二进制 `fw_backup_20261214\robotd_3cd1fb97_dwell`（v1）、`fw_backup_20261214\robotd_89c8db44_dwell_gate`（v2），**未上机**，见 §8.10/§8.12）④ 走线：真机稳定，暂不动 ⑤ `acceptance_pipeline.py` 是走线专用，StandUp 存点用 `decel_fall\stand_slot_verdict.py`")
replace_line(
    "  - 未解：walk 槽契约 HOME",
    "  - 未解：walk 槽契约 HOME(-0.4579)≠真机行走姿态(≈STAND3 -0.36)；真机静站\"6.1 Hz 线又锐又大\"没有任何仿真格点能同时复现"
    "（白噪声激励出宽谱），要等全速率记录。黑匣子 record 常驻勿停")
replace_sub(
    "| 仿真保真 |",
    "——仿真复现不了真机的摔，验收门只是代理指标；",
    "——仿真复现不了真机的摔，验收门只是代理指标（08:45 更正：回放交接头 0.5 s 对谁都乱抖，由此得出的“状态不是问题”已撤回，见 §8.13）；",
    optional=True)
replace_line(
    "| 步态/站立（kissqy 自训模型） |",
    "| 步态/站立（kissqy 自训模型） | ⚠️ **松杆摔（12-14 §8.13 重定性）**：真机去重后 104 次松杆交接 8 次摔；分水岭是**松杆那一拍躯干在前倾**"
    "（前倾 ≥3° 的 16 次摔 6 次 38%，3° 以内 88 次摔 2 次），其次是 walk 最后一拍腿动作大（<0.3 rad 的 43 次 0 摔）。"
    "把在役 stand 网络（run16@750）喂真机重建的观测：平静站立段能复现记录目标（误差 0.010 rad），摔的交接它同样逐帧翻转（8/8），"
    "没摔的平静（翻转 18/96）；清“上一拍动作”挡不住。**现有各条重训线（run17k/m/n/q/r 的存点）在同一批真机输入上也翻转 4–8/8** —— "
    "增益/延迟/噪声随机化只加宽静站裕度，不解决松杆摔（噪声维链摔 39–73%，也都没过门）。**主解法改为固件“停稳再交”**："
    "松杆后 walk 网络接着控，躯干站直且腿动作降下来再交给 stand 槽（v1/v2 已编译未上机，见 §8.10/§8.12）。"
    "更正：§8.11 第一版分箱有线序错误（§8.13 (0)）；仿真回放“状态不是问题”的结论已撤回。走线在真机上是稳的（8.8 分钟 0 摔）。"
    "另：满电下稳；sit→rise→stand 交棒有前冲摇晃（低压下加剧，待满电复测，见 12-03 记录） "
    "| **08:45 换重心（§8.13）**：重训降为背景裕度改进；鸭子开机后做 全速率记录 + dwell/倾角/动作闸门对照（每条件 ≥60 次松杆）+ 舵机阶跃；"
    "训练侧新思路 = 交接态重置池 + 动作变化率惩罚，验收用“真机交接帧开环翻转率”（`decel_fall\\handover_openloop_cand.py`）。"
    "队列 4 继续自动评 run17q/run17r 存点（进度 `decel_fall\\q4.log`）。 |")
replace_sub(
    "| 步态/站立（kissqy 自训模型） |",
    "（v1/v2 已编译未上机，见 §8.10/§8.12）",
    "（v1/v2/v3 已编译未上机，见 §8.10/§8.12/§8.14）",
    optional=True)
replace_line(
    "  - 待做：① ",
    r"  - 待做：① **固件“停稳再交”上机对照（主解法）**：v3 二进制 `fw_backup_20261214\robotd_5b6a0589_dwell_gate_lean`（v1/v2 保留），**未上机，部署必须用户在场**；"
    r"A = `ROBOTD_STANDING_DWELL_TICKS=25` → B = 再加 `ROBOTD_STANDING_DWELL_TILT_DEG=3` → C = 再加 `ROBOTD_STANDING_DWELL_ACTION_MAX=0.45`，"
    r"每个条件 ≥ 60 次松杆（含高速），`handover_feats.py --from <上机时间> --tag <条件>` 出同口径摔率表，与基线 8/104 比（§8.14）"
    r" ② 鸭子开机后按 12-14 记录 §7.6/§8.8/§8.9/§8.13 实测，**优先全速率录一次高速松杆**（黑匣子 v4 + v5：`中控页面/calib-panel/patch_blackbox_v5.py`："
    r"订阅 hz=0 不抽稀、记 `loop.ticks`、同一拍去重；本机副本已验证，未上机）——量真实的关节速度观测、陀螺/重力振动、`applied_target_filters`/缩放/电压适配配置、"
    r"舵机 RAM 50 实际 P；单关节阶跃标定 ③ **重训（降为背景的裕度改进）**：队列 4 继续自动评 run17q / run17r 存点（`decel_fall\q4.log`）；"
    r"仿真门 = 环路 7 变体 + 白噪声 4 变体 链摔 ≤5%/接手 ≤10%、回放 ≤15%、起身两档 ≥70%；**另加一道真机输入门**："
    r"`handover_openloop_cand.py` 在 8 次真机摔的交接输入上翻转 ≤ 1/8（在役件 8/8，现有候选 4–8/8）。"
    r"要让模型自己接得住，待做“交接态重置池（前倾 + 迈步中 + 带速度）+ 从第 0 拍起的动作变化率惩罚”（§8.13 (5)）"
    r" ④ 走线：真机稳定，暂不动 ⑤ `acceptance_pipeline.py` 是走线专用，StandUp 存点用 `decel_fall\stand_slot_verdict.py`")
# ---- 2026-12-14 09:40 (§8.15): run17s 开训; run17q / run17r 已停; 队列 4 加两道交接行为门 (放在最后, 覆盖前面同一行的改写) ----
replace_line(
    "  - 🔄 在训（12-14）：",
    r"  - 🔄 在训（12-14）：**run17s**（09:20 起，1500 迭代、每 250 存点；热启动 r17n@500；`E:\duck_work\launch_run17s.py`）—— **交接态重置池**：每次重置 25% 的 env 从"
    r"“真机松杆那一拍”出发（104 次真机交接的姿态 / 重力 / walk 上一拍动作 + 差商估的关节速度、倾角变化率、触地高度；根线速度 U(0.05, 0.6) m/s），"
    r"动作变化率惩罚从第 0 拍固定 −0.6，关节速度观测噪声 AR(1) σ∈U(1,8)·τ∈U(5,250 ms) 保持；不加增益 / 延迟随机化（启动证据见 12-14 记录 §8.15）。"
    r"**已停**：run17k（06:07）、run17m（07:35）、run17q（08:54，1233 迭代）、run17r（09:17，831 迭代；r17r_250 环路门链摔 66.7% 未过）"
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
# ---- 2026-12-14 09:55 (§8.16): 仿真预检 → 固件 v4; 上机顺序改为先标定; run17s 首存点 (放在最后, 覆盖前面同一行的改写) ----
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
# ---- 2026-12-14 11:05 (§8.17): 探针泄漏更正; 开环门作废; 2×2 对照; 「仿真保真」行去重 (放在最后, 覆盖前面同一行的改写) ----
RUN17T_ON = Path(r"E:\duck_work\train_run17t.log").is_file()
RUN17T_DONE = (Path(r"E:\duck_work\microduck_rl\logs\rsl_rl\microduck_stand\2026-12-14_11-19-40_microduck_stand") / "model_1499.pt").is_file()      # 2026-12-14 14:55: run17t 跑完
RUN17S_DONE = (Path(r"E:\duck_work\microduck_rl\logs\rsl_rl\microduck_stand\2026-12-14_09-20-28_microduck_stand") / "model_1499.pt").is_file()      # 2026-12-14 12:29: 训练跑满后最后的存点名是 model_1499.pt
replace_line(
    "  - 🔄 在训（12-14）：",
    r"  - 🔄 在训（12-14）：**run17s**（09:20 起，1500 迭代、每 250 存点；热启动 r17n@500；`E:\duck_work\launch_run17s.py`）—— **交接态重置池**：每次重置 25% 的 env 从"
    r"“真机松杆那一拍”出发（104 次真机交接的姿态 / 重力 / walk 上一拍动作 + 差商估的关节速度、倾角变化率、触地高度；根线速度 U(0.05, 0.6) m/s），"
    r"动作变化率惩罚从第 0 拍固定 −0.6，关节速度观测噪声 AR(1) σ∈U(1,8)·τ∈U(5,250 ms) 保持；不加增益 / 延迟随机化（启动证据见 12-14 记录 §8.15）。" + (r"**12:24 跑完 1500 迭代（EXIT=0），最后存点 `model_1499.pt`（迭代号 0–1499）。**" if RUN17S_DONE else "")
    + r"存点结果（§8.16/§8.17）：交接电池翻转 22–32%（在役件 48–61%）、摔 ≤0.8%（在役件 2–13%）；预测切换跳变 0.26（在役件 0.38）；"
    r"环路 kp×2 2.1%（在役件 12.5%），但 kp×3.2 45.8%、延迟 12 步 56.2%（都超出真机范围）。"
    + ((r"**run17t 14:21 跑完 1500 迭代（EXIT=0），最后存点 `model_1499.pt`；队列 4 逐个评存点（§8.19）**" if RUN17T_DONE else r"**run17t 在训**") if RUN17T_ON else r"**已备好待点火：run17t**")
    + r"（`E:\duck_work\launch_run17t.py`：r17q_750 热启动 + 交接态重置池 + 增益 / 延迟 / 噪声随机化 + 固定动作变化率惩罚，§8.17 (6)）。"
    r"**已停**：run17k（06:07）、run17m（07:35）、run17q（08:54，1233 迭代）、run17r（09:17，831 迭代）。"
    r"**12-14 10:20 更正（§8.17）**：环路探针的指令延迟覆盖曾泄漏给同进程里后面的变体 → 所有候选的“噪声维”数字作废（“噪声维是分水岭 / 候选都怕噪声”作废），"
    r"已修 + 断言并用修好的探针重测；干净条件下 **r17q_750 在每个环路变体上都比在役件稳**（kp×3.2 链摔 8.3% 对 43.8%；延迟 12 步 43.8% / 接手 14.6% 对 62.5% / 91.7%），"
    r"实测范围内的三个变体目前只有它全过。"
    r"**自动评测队列 4**：`E:\duck_work\decel_fall\queue4_eval.py`（等落盘 → 导 ONNX → 交接电池（三种噪声）→ 13 变体探针 → 起身（标称档）；run17s / run17t 优先；"
    r"进度 `decel_fall\q4.log`，改脚本后重启不会清掉历史）。run17p（阻尼维度）不启动。")
replace_line(
    "  - 待做：① ",
    r"  - 待做：① **固件“停稳再交”上机（主解法，修订见 §8.16 (5)、§8.17 (6)）**：v4 二进制 `fw_backup_20261214\robotd_d382445a_dwell_axes_calm`（v1/v2/v3 保留），**未上机，部署必须用户在场**；"
    r"顺序 = **第 0 步 标定**：`ROBOTD_STANDING_DWELL_TICKS=250`、不设闸门 → walk 带零指令控满 5 s，≥ 30 次松杆（慢 / 中 / 快），量真机的“回中后多快停稳、站定姿态的前倾 / 侧倾、5 s 内摔几次”"
    r"（有风险：可能原地踏步或摔 → 清场地、软垫、电压 ≥ 7.8 V）→ **第 1 步 定阈值**（草案 `TICKS=25`、`FWD_DEG=3`、`LAT_DEG=6`、`CALM_TICKS=10`、`ACTION_MAX=0.45`，目标 ≥ 80% 的松杆 1–1.5 s 内交出）"
    r"→ **第 2 步 对照（2×2）**：{立即交接 / 停稳再交} × {stand 槽 = 在役 / 候选}，每条件 ≥ 60 次松杆（含高速；旧规则基线 8/104），`handover_feats.py --from <上机时间> --tag <条件>`"
    r" ② 鸭子开机后按 12-14 记录 §7.6/§8.8/§8.9/§8.13 实测，**优先全速率录一次高速松杆**（黑匣子 v4 + v5：`中控页面/calib-panel/patch_blackbox_v5.py`："
    r"订阅 hz=0 不抽稀、记 `loop.ticks`、同一拍去重；本机副本已验证，未上机）——量真实的关节速度观测、陀螺/重力振动、`applied_target_filters`/缩放/电压适配配置、"
    r"舵机 RAM 50 实际 P；单关节阶跃标定 ③ **stand 槽候选（run17s / run17t / r17q_750）—— 离线门槛只做“上机资格”，真机行为评测才是裁判（§8.17 (5)）**：起身两档 ≥70%；"
    r"实测范围内的 4 个环路变体（标称 / kp×2 / 执行器延迟 6–12 / 白噪声 σ2.5）链摔 ≤5%/接手 ≤10%；交接电池、预测跳变（`decel_fall\handover_step.py`）不低于在役件。"
    r"**“真机输入开环翻转 ≤ 1/8”这道门 10:30 作废**（§8.17 (3)）；kp×3.2 / 延迟 12 步等超出实测范围的变体建议降为余量列 —— **改判据待用户确认**。"
    r"队列 4 自动跑，结果 `decel_fall\q4.log`。上机必须用户在场。"
    r" ④ 走线：真机稳定，暂不动 ⑤ `acceptance_pipeline.py` 是走线专用，StandUp 存点用 `decel_fall\stand_slot_verdict.py`")
replace_sub(
    "| 步态/站立（kissqy 自训模型） |",
    "（噪声维链摔 39–73%，也都没过门）",
    "（噪声维链摔 39–73% 也都没过门 —— **10:20 更正，§8.17**：这些噪声维数字是探针延迟泄漏下测的，作废；“同一批真机输入上翻转 4–8/8”量的是对上代网络自己翻出来的腿轨迹的反应，不能据此判定候选没解决）",
    optional=True)
replace_sub(
    "| 步态/站立（kissqy 自训模型） |",
    "队列 4（09:21 起每个候选先过“真机输入开环翻转 ≤ 1/8”和“交接电池”两道行为门）自动评 run17s（交接态重置池，09:20 开训，§8.15；**首存点 250**：真机输入开环 摔的 6/8 翻转 —— 未过 ≤ 1/8 的门；交接电池翻转 30% / 25% / 32% 对在役件 61% / 55% / 48%，§8.16 (6)）/ run17q / run17r 存点（进度 `decel_fall\\q4.log`）。",
    "队列 4 自动评 run17s（交接态重置池，09:20 开训，§8.15；交接电池翻转 22–32% 对在役件 48–61%，预测切换跳变 0.26 对 0.38，§8.17）/ run17t / run17q / run17r 存点"
    "（进度 `decel_fall\\q4.log`；“真机输入开环翻转”一道门 10:30 作废，§8.17 (3)）。",
    optional=True)
# 「仿真保真」行: 同一句曾被重复追加 17 遍 → 只留第一份; 再挂 §8.17 的一句 (可重复)
_i = [i for i, l in enumerate(lines) if l.startswith("| 仿真保真 |")]
assert len(_i) == 1, "README 锚点 仿真保真"
_m = " **12-14 07:30 追加（§8.9）**"
if _m in lines[_i[0]]:
    _head, _, _tail = lines[_i[0]].partition(_m)
    _copies = _tail.split(_m)
    _first = _copies[0].partition("不是定论。")[0] + "不是定论。"
    _rest = _copies[-1].partition("不是定论。")[2]
    lines[_i[0]] = _head + _m + _first + _rest
_note = (r" **12-14 10:55 追加（§8.17）**：按真机状态分组的仿真电池里，在役 stand 从“真机摔的 8 次”和“没摔的 96 次”出发都是抖动 0.62、摔 10%（真机 0.94 / 0.22，摔 8 / 0），"
         r"逐条秩相关 0.02 —— 仿真排不出真机哪些状态会出事；交接电池 / 环路探针只做同条件横向对比和裕度参考，不预测真机。切换那一拍的目标跳变"
         r"（真机 摔 0.42 rad / 没摔 0.19 rad；<0.20 rad 摔 1.9%，≥0.39 rad 摔 15%）是目前与真机摔对得上的量。环路探针的延迟泄漏（§8.17 (1)）已修，“run17k/run17m 的 250 存点在噪声维上链摔 42–73%”作废。")
if _note not in lines[_i[0]]:
    lines[_i[0]] = lines[_i[0]] + _note

# ---- 2026-12-14 11:37 (§8.18): r17q_750 两档起身都过 → 2×2 对照的候选 stand; run17t 已开训 (放在最后, 覆盖前面同一行的改写) ----
replace_line(
    "  - 待做：① ",
    r"  - 待做：① **固件“停稳再交”上机（主解法，修订见 §8.16 (5)、§8.17 (6)）**：v4 二进制 `fw_backup_20261214\robotd_d382445a_dwell_axes_calm`（v1/v2/v3 保留），**未上机，部署必须用户在场**；"
    r"顺序 = **第 0 步 标定**：`ROBOTD_STANDING_DWELL_TICKS=250`、不设闸门 → walk 带零指令控满 5 s，≥ 30 次松杆（慢 / 中 / 快），出数 `decel_fall\release_real.py --from <上机时间> --tag <条件>`（量真机的“回中后多快停稳、站定姿态的前倾 / 侧倾、5 s 内摔几次”）"
    r"（有风险：可能原地踏步或摔 → 清场地、软垫、电压 ≥ 7.8 V）→ **第 1 步 定阈值**（草案 `TICKS=25`、`FWD_DEG=3`、`LAT_DEG=6`、`CALM_TICKS=10`、`ACTION_MAX=0.45`，目标 ≥ 80% 的松杆 1–1.5 s 内交出）"
    r"→ **第 2 步 对照（2×2）**：{立即交接 / 停稳再交} × {stand 槽 = 在役 / 候选}，每条件 ≥ 60 次松杆（含高速；旧规则基线 8/104），`handover_feats.py --from <上机时间> --tag <条件>`"
    r" ② 鸭子开机后按 12-14 记录 §7.6/§8.8/§8.9/§8.13 实测，**优先全速率录一次高速松杆**（黑匣子 v4 + v5：`中控页面/calib-panel/patch_blackbox_v5.py`："
    r"订阅 hz=0 不抽稀、记 `loop.ticks`、同一拍去重；本机副本已验证，未上机）——量真实的关节速度观测、陀螺/重力振动、`applied_target_filters`/缩放/电压适配配置、"
    r"舵机 RAM 50 实际 P；单关节阶跃标定 ③ **stand 槽候选（§8.18）—— 离线门槛只做“上机资格”，真机行为评测才是裁判**：起身标称档 ≥70%；实测范围内的 4 个环路变体"
    r"（标称 / kp×2 / 执行器延迟 6–12 / 白噪声 σ2.5）链摔 ≤5%/接手 ≤10%；交接电池、预测跳变不低于在役件。**r17q_750 目前唯一全过**：起身两档都过"
    r"（标称 100/100/92/100/100；增益×2 + 延迟 12 步 100/100/91/100/100 —— 在役件这一档只有 0–8%）、实测范围内环路变体全过、交接电池摔 0.4–0.8%（在役件 2–13%）、"
    r"预测跳变 0.31（在役件 0.38）→ 2×2 对照里的“候选 stand”。run17s（交接最平滑：电池翻转 22–32%、预测跳变 0.26，但无增益 / 延迟裕度）、"
    r"run17t（两者叠加，11:19 开训）等存点。**“真机输入开环翻转 ≤ 1/8”这道门 10:30 作废**（§8.17 (3)）；"
    r"kp×3.2 / 延迟 12 步 / 起身第二档等超出实测范围的项建议降为余量 —— **改判据待用户确认**。队列 4 自动跑，结果 `decel_fall\q4.log`。上机必须用户在场。"
    r" ④ 走线：真机稳定，暂不动 ⑤ `acceptance_pipeline.py` 是走线专用，StandUp 存点用 `decel_fall\stand_slot_verdict.py`")
replace_sub(
    "| 步态/站立（kissqy 自训模型） |",
    r"（进度 `decel_fall\q4.log`；“真机输入开环翻转”一道门 10:30 作废，§8.17 (3)）。",
    r"（进度 `decel_fall\q4.log`；“真机输入开环翻转”一道门 10:30 作废，§8.17 (3)）。**r17q_750（§8.18）：起身两档都过**"
    "（增益×2 + 延迟 12 步那档 100/100/91/100/100，在役件 0–8%）、实测范围内环路变体全过、交接电池摔 0.4–0.8% → 上机 2×2 对照的候选 stand；"
    "**run17t 11:19 开训**（r17q_750 热启动 + 交接态重置池 + 三维随机化）。",
    optional=True)

# ---- 2026-12-14 14:55 (§8.19): run17s 评完的结论; run17t 已跑完 (放在最后, 覆盖前面同一行的改写) ----
replace_sub(
    "  - 待做：① ",
    "run17s（交接最平滑：电池翻转 22–32%、预测跳变 0.26，但无增益 / 延迟裕度）、run17t（两者叠加，11:19 开训）等存点。",
    "run17s 已跑完并评完六个存点（§8.19：交接电池翻转 21–30%、预测跳变 0.25–0.27，但实测范围内 kp×2 / 延迟 6–12 链摔 6–12.5%，"
    "无增益 / 延迟裕度 —— 单独换上不是明确升级）；**run17t 14:21 跑完**（两者叠加；1250 / 1499 的预测跳变 0.25，已到 run17s 的水平），队列 4 逐个评存点（约 18:00 评完）。",
    optional=True)

# ---- 2026-12-14 18:25 (§8.20): 「栽一下」; 候选更正; run17u/v 在训 (放在最后, 覆盖前面同一行的改写) ----
replace_sub(
    "  - 待做：① ",
    '**r17q_750 目前唯一全过**：起身两档都过（标称 100/100/92/100/100；增益×2 + 延迟 12 步 100/100/91/100/100 —— 在役件这一档只有 0–8%）、实测范围内环路变体全过、交接电池摔 0.4–0.8%（在役件 2–13%）、预测跳变 0.31（在役件 0.38）→ 2×2 对照里的“候选 stand”。',
    '**§8.20 更正：r17q_750 不再是候选** —— 它的低摔率有一部分靠“迈一大步、躯干栽过 45° 再拉回来”换来的（交接后“栽一下”>30° 的比例 48–61%，在役件 10–41%），而真机上栽过 30° 的 13 次松杆全部倒地、无一救回。**上机 2×2 对照的候选 stand 改为 run17s_1250 / 1499**（“栽一下”2.7–4.3%，在役件 9.8–41.4%；代价：实测范围内环路有个别项不过门 —— 1499 延迟 6–12 步、1250 kp×2 与延迟接手）。**离线主指标增加“交接后栽一下的比例”，待用户确认。**')
replace_sub(
    "  - 待做：① ",
    'run17s 已跑完并评完六个存点（§8.19：交接电池翻转 21–30%、预测跳变 0.25–0.27，但实测范围内 kp×2 / 延迟 6–12 链摔 6–12.5%，无增益 / 延迟裕度 —— 单独换上不是明确升级）；**run17t 14:21 跑完**（两者叠加；1250 / 1499 的预测跳变 0.25，已到 run17s 的水平），队列 4 逐个评存点（约 18:00 评完）。',
    'run17s / run17t 都已评完（§8.19 / §8.20：run17t 六个存点“栽一下”24–52%，整脉只有 run17s 不靠栽）。**run17u / run17v 在训**（从 run17s_1499 出发加增益 / 延迟随机化，并在训练里把“交接态起步 2 s 内倾角 >30°”当摔处理；v 的随机化范围收窄到真机实测范围 + 余量，§8.20 (6)）。')
replace_sub(
    "  - 待做：① ",
    r"队列 4 自动跑，结果 `decel_fall\q4.log`。上机必须用户在场。",
    r"评测队列 4 已于 18:04 停（§8.20）；run17u / run17v 的存点按新主指标重写评测流程后再评。上机必须用户在场。",
    optional=True)
replace_sub(
    "  - 🔄 在训（12-14）：",
    '队列 4 逐个评存点（§8.19）**',
    '六个存点 17:28 评完（§8.20：整脉都靠“栽一下”，不选）**')
replace_sub(
    "  - 🔄 在训（12-14）：",
    'run17p（阻尼维度）不启动。',
    ('run17p（阻尼维度）不启动。**18:04 队列 4 已停**（剩下的都是同一脉的旧存点）。@@RUN_STATUS@@（§8.20 (6)）。').replace("@@RUN_STATUS@@", run_status_md()))
replace_sub(
    "| 步态/站立（kissqy 自训模型） |",
    '**r17q_750（§8.18）：起身两档都过**（增益×2 + 延迟 12 步那档 100/100/91/100/100，在役件 0–8%）、实测范围内环路变体全过、交接电池摔 0.4–0.8% → 上机 2×2 对照的候选 stand；**run17t 11:19 开训**（r17q_750 热启动 + 交接态重置池 + 三维随机化）。',
    '**§8.20 更正：r17q_750 / run17t 整脉不选** —— 低摔率有一部分靠“迈一大步、躯干栽过 45° 再拉回来”（交接后“栽一下”24–61%，在役件 10–41%），而真机上栽过 30° 的 13 次松杆全部倒地；**上机候选 stand 改为 run17s_1250 / 1499**（“栽一下”2.7–4.3%）。**run17u / run17v 已跑完**（从 run17s_1499 出发加增益 / 延迟随机化 + 训练里“栽一下 = 摔”；存点由队列 5 评，§8.20 (6)）。**12-14 深夜第一次上机（§8.21）**：黑匣子 v4→v5 上机 + 会话抽头（50 Hz、20 ms 一帧，带关节速度 / 陀螺 / 摇杆指令）；现役固件同场 19 次松杆交接栽 2 次（低电量，不算基线）；第一次摔的全速率轨迹：交接时腿速 rms 4.5 rad/s，稳 0.55 s 后 0.18 s 内前栽到 55°，救回到 6° 站 1 秒，再栽倒地。**两晚合计：推杆不到 1.2 s 就松手 栽 25%（8/32）对 ≥ 1.2 s 的 6%（5/80）；交接那一拍前倾 ≥ 3° 栽 44%（7/16）。**固件 v4 仍未上机。')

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
_i = [i for i, l in enumerate(lines) if l.startswith("| 电源 |")]
assert len(_i) == 1, "README 锚点不唯一/找不到: | 电源 |"
if "§8.21 (4)" not in lines[_i[0]]:      # 新文字以旧文字开头, 用 replace_sub 重跑会再接一遍 (23:48 cmp 抓到) → 用标记守住
    lines[_i[0]] = lines[_i[0]].replace(
        "充电器 8.07V 假满电疑问待查",
        "充电器 8.07V 假满电疑问待查；**12-14 深夜（§8.21 (4)）：这块电池空载仪表盘口径 7.95 V，站起并开策略 7.56 V，几分钟后 7.39 → 7.25 V（最低舵机 6.8 V）；"
        "23:14:20–23:15:00 整机断电、日志无任何关机记录 —— 上机前先充满（建议仪表盘 ≥ 8.2 V），< 7.8 V 不开工**")
replace_sub(
    "| 步态/站立（kissqy 自训模型） |",
    '**run17u / run17v 在训**（从 run17s_1499 出发加增益 / 延迟随机化 + 训练里“栽一下 = 摔”）。',
    '**run17u / run17v 已跑完**（从 run17s_1499 出发加增益 / 延迟随机化 + 训练里“栽一下 = 摔”；存点由队列 5 评，§8.20 (6)）。**12-14 深夜第一次上机（§8.21）**：黑匣子 v4→v5 上机 + 会话抽头（50 Hz、20 ms 一帧，带关节速度 / 陀螺 / 摇杆指令）；现役固件同场 19 次松杆交接栽 2 次（低电量，不算基线）；第一次摔的全速率轨迹：交接时腿速 rms 4.5 rad/s，稳 0.55 s 后 0.18 s 内前栽到 55°，救回到 6° 站 1 秒，再栽倒地。**两晚合计：推杆不到 1.2 s 就松手 栽 25%（8/32）对 ≥ 1.2 s 的 6%（5/80）；交接那一拍前倾 ≥ 3° 栽 44%（7/16）。**固件 v4 仍未上机。')

R.write_text("\n".join(lines), encoding="utf-8")
print("README patched")
