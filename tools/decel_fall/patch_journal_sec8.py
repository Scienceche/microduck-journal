#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""给 12-14 调试记录补第八节（2026-12-14 04:50–05:45 的分析与结果），并同步 README 的「当前状态」「待办事项」。
可重复执行：第八节整节替换（以 "<!-- SEC8-START -->" … "<!-- SEC8-END -->" 为界）；候选表每次从 verdict JSON 重新生成。
守则 §1：落盘执行、assert 替换真的发生、改前备份、改后 grep 原文件。
"""
import json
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
    out = ["| 对象 | 环路变体 | 链摔最大 | 接手摔最大 | 静站抖动最大 | 噪声维 | 噪声·链摔/接手最大 | 回放(减速摔→仿真摔) | 起身 标称 / kp×2+延迟12 | 结论 |",
           "|---|---|---|---|---|---|---|---|---|---|"]
    for tag, p in files:
        if not p.is_file():
            continue
        v = json.loads(p.read_text(encoding="utf-8"))
        pr, pn = v.get("probe") or {}, v.get("probe_noise") or {}
        rp, g = v.get("replay") or {}, v.get("getup") or {}
        gu = lambda c: ("—".join("%g" % x for x in g[c]["getup_success_pct"].values()) + " / 站 %.0f%%" % (g[c]["stand_end_pct"] or 0)) if c in g else "—"
        nz = lambda x: "—" if x is None else x
        out.append("| %s | %d/7 | %s%% | %s%% | %s | %d/6 | %s%% / %s%% | %s%% | %s / %s | %s |" % (
            tag + ("" if tag == "deployed" else "@" + p.stem.split("_")[-1]), pr.get("n_variants", 0), nz(pr.get("chain_max_pct")), nz(pr.get("cap_max_pct")),
            nz(pr.get("chatter_max")), pn.get("n_variants", 0), nz(pn.get("chain_max_pct")), nz(pn.get("cap_max_pct")),
            nz(rp.get("max_decel_pct")), gu("nominal"), gu("kp2_lag12"), v.get("verdict")))
    return "\n".join(out)


def noise_table():
    """噪声维逐变体表（速度观测噪声; 链摔% / 接手摔% / 静站 std(Δa)）。"""
    cols = [("在役", "deployed")]
    for stem, note in (("r17k_250", "仅增益"), ("r17m_250", "增益+延迟"), ("r17m_500", "增益+延迟"),
                       ("r17n_500", "只做噪声随机化"), ("r17q_250", "三维·从在役权重"), ("r17q_500", "三维·从在役权重"),
                       ("r17q_750", "三维·从在役权重"), ("r17q_1000", "三维·从在役权重"),
                       ("r17r_250", "三维·从 r17n@500"), ("r17r_500", "三维·从 r17n@500"),
                       ("r17r_750", "三维·从 r17n@500"), ("r17r_1000", "三维·从 r17n@500")):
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
SEC811 = r"""### 8.11 08:00–08:10：真机交接统计——摔集中在"步态大动作相位"的交接；仿真里把能放大的都放大了还是不摔

**(1) 150 次交接按"交接那一拍 walk 网络最后一拍动作"分箱**（`handover_feats.py` → `handover_feats.txt` / `.json`；
线序腿部 [L髋俯仰, L膝, L踝, R髋俯仰, R膝]，动作 = 目标 − walk HOME）：

| 交接时 walk 最后一拍腿部动作最大值 (rad) | 交接次数 | 摔 |
|---|---|---|
| < 0.5 | 52 | 0（0%）|
| 0.5–0.7 | 60 | 3（5%）|
| 0.7–0.9 | 30 | 4（13%）|
| 0.9–1.1 | 6 | 2（33%）|
| ≥ 1.1 | 2 | 2（100%）|

按膝关节最大值分箱同样单调（<0.3：3/36；0.3–0.6：1/64；0.6–0.9：4/43；≥0.9：3/7）。
其它特征（中位数，摔 vs 没摔）：交接前一拍 walk 目标的帧间变化 0.25 vs 0.17 rad；关节速度（位置差分）腿部 RMS 2.42 vs 1.54 rad/s；
倾角 4.8° vs 3.9°；倾角变化率 +10.1 vs +5.0 °/s；**电压 7.20 vs 7.20 V（不分）**。

- 读法：松杆正好落在步态的大动作相位（摆动腿目标很大、关节速度高）时交接，才把还在动的鸭子交给了起身策略。
  stand 网络第一帧看到的"上一拍动作"里带着 ≈0.7–1.2 rad 的膝动作（robotd 的 `last_action` 各网络共用），随即输出大幅正负翻转（§8.9 (4)）。
- 这解释了仿真为什么复现不了：仿真里 walk 复合体走得慢、动作小（交接链测试里实速 0.1–0.15 m/s），几乎碰不到这种交接相位。

**(2) 仿真回放把这些都放大了，在役策略还是不摔**（`real_state_replay.py --last-scale / --gyro-scale`，补丁 `patch_replay_lastscale.py`、
`patch_replay_gyroscale.py`；`replay_dyn_last{1,2,3}.log`、`replay_gyro_{1,-1,2,-2}.log`；每档 158 次真机交接，v_fwd 0.5）：

| 仿真里额外做的 | 11 次真机减速摔的状态 → 仿真摔 |
|---|---|
| 关节速度 ×2 / ×5 | 0% / 9.1% |
| ＋ 上一拍动作 ×2 | 0% / 0% |
| ＋ 上一拍动作 ×3 | 0% / 9.1% |
| ＋ 根俯仰角速度 = 真机倾角变化率 ×1 / ×2 | 0% / 9.1% |
| 同上取负号 ×1 / ×2 | 0% / 0% |

没摔的 139 次交接在所有档位里 0–5.8%。结论：**位置、重力、上一拍动作、关节速度、俯仰角速度都按真机值（甚至放大）喂进去，
仿真里的在役策略仍基本不摔** —— 差别不在"交接那一刻的状态"，在真机的环路本体（舵机大信号行为 / 时序 / 观测里的真实振动与噪声）。
60 ms 黑匣子能挖的到此为止。

**(3) 对策的含义**：
- "停稳再交"（8.10）正对着这个触发条件：等 walk 网络把这一步走完、动作变小再交接。上机时用黑匣子看 dwell 期间 walk 槽的动作幅度是否降下来；
  若不降（例如零指令时原地踏步），就用"动作小于阈值才交接 + 最长兜底"的版本 —— 08:05 已实现（v2，见 8.12）。
- 训练侧：stand 策略要能接住"大动作相位 + 高关节速度 + 大 last_action"的交接 —— 但仿真里连在役策略都摔不出来，
  这类鲁棒性在仿真里**验收不了**，只能上真机比。
- 全速率数据的分析脚本已备好：`analyze_v5.py`（关节速度观测噪声与残差、观测延迟拍数、陀螺/重力/目标谱峰、逐次交接、控制环），
  用已知答案的合成事件冒烟测过（`make_v5_synth.py` → `v5_synth/`）。
"""
SEC8 = SEC8.replace("<!-- SEC8-END -->", "\n" + SEC811.rstrip("\n") + "\n<!-- SEC8-END -->")
SEC812 = r"""### 8.12 08:00–08:12：固件 v2 = dwell + "动作闸门"（walk 自己的动作没降下来就不交，最长兜底 5 s）——已实现、已测、已交叉编译，**未上机**

**为什么加**：8.11 的统计说摔的是"大动作相位"的交接；v1 的 dwell 是固定等 N 拍，摇杆回中后第 25 拍不管 walk 的动作多大都交。
v2 多一个条件：**walk 网络最后一拍输出的腿部动作（腿部 10 个槽位 [0–4, 9–13] 的 |action| 最大值，rad）≤ 闸门值** 才交；
动作一直不降，则摇杆连续回中满 250 拍（5 s）后兜底交接（不会永远不交）。

- **配置**：环境变量 `ROBOTD_STANDING_DWELL_ACTION_MAX`（rad；不设 / 空 / 0 = 不用闸门；非法值记一条 warn 并按 0 处理）。
  **闸门只在 dwell > 0 时起作用**（dwell = 0 仍是原规则当拍即切 —— 有意的：闸门不单独改变原行为）。
  启动时 journal 那一行变成
  `standing dwell: walk keeps a centred stick this many ticks before stand takes over (0 = prototype rule); action gate: walk's largest leg action must be at or under this (0 = none)`，
  带 `standing_dwell_ticks=… standing_dwell_action_max=…`。
- **闸门值怎么定（判据先校准）**：8.11 的分箱用的是黑匣子里的"目标 − walk HOME"：<0.5 rad 的 52 次交接 0 摔、0.5–0.7 rad 的 60 次 3 摔，
  所以起点取 **0.45**。但固件闸门量的是网络原始输出 `last_action`（各网络共用的那份），它与黑匣子里的"目标"之间隔着 walk 槽的目标滤波，
  两者差多少**没有数据** —— 上机第一轮就用 v5 黑匣子对一下"交接那一拍的腿部目标幅度"，再调 0.45。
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
  仿真里在役策略在这种交接下本来就不摔（8.11 (2)），所以这一项的收益**只能在真机上量**。
"""
SEC8 = SEC8.replace("<!-- SEC8-END -->", "\n" + SEC812.rstrip("\n") + "\n<!-- SEC8-END -->")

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
    "候选 run17m/run17q 训练中（run17k 已停），验收")
replace_sub(
    "| 步态/站立（kissqy 自训模型） |",
    "（环路 7 变体 + 噪声维 4 变体 + 回放 + 起身两档；`queue3_eval.py` 自动评各存点，进度看 `decel_fall\\q3.log`）。"
    "第 250 迭代存点：r17m 在延迟维已优于在役（延迟 12 步链摔 27–38% vs 62–81%），离门槛 ≤5% 还远。走线在真机上是稳的",
    "（环路 7 变体 + 噪声维 6 变体 + 回放 + 起身两档；`queue4_eval.py` 自动评各存点，进度看 `decel_fall\\q4.log`）。"
    "**噪声维是分水岭**：只做增益/延迟随机化的候选（run17k/run17m 的 250 存点）在\"速度观测噪声 σ2.5 + 标称舵机\"下交接链摔 42–73%"
    "（在役件 0%）；只做噪声随机化的 r17n_500 不怕噪声但增益 ×2 下 21–23% → 三维必须一起做。走线在真机上是稳的")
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
R.write_text("\n".join(lines), encoding="utf-8")
print("README patched")
