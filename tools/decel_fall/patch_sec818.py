#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""给 patch_journal_sec8.py 加 §8.18 (2026-12-14 11:37): 起身两档补量 (在役件第二档 0–8%; r17q_750 两档都过); r17s_250 干净噪声维; run17t 开训;
上机第 0 步出数脚本备好; stand 槽候选横向表 (自动刷新)。可重复执行。

做什么:
  ① 在 "s = J.read_text" 之前 (§8.17 那段之后) 插入 SEC818: 正文 + cand_summary_table() (每次从 电池 JSON / verdict / handover_step.json 现生成)。
  ② 在 README 写盘之前追加: 「待做 ①」整行改写 (r17q_750 目前唯一两档起身都过 → 可作 2×2 对照的候选 stand); 「步态/站立」行末补一句。
"""
import py_compile
import shutil
import sys
from datetime import datetime
from pathlib import Path

P = Path(r"E:\duck_work\decel_fall\patch_journal_sec8.py")

J_ANCHOR = 's = J.read_text(encoding="utf-8")\n# ① 7.3 标题下加更正指引\n'
R_ANCHOR = 'R.write_text("\\n".join(lines), encoding="utf-8")\nprint("README patched")\n'

J_BLOCK = r'''# ================= 2026-12-14 11:37 (§8.18): 起身两档补量; r17s_250 干净噪声维; run17t 开训; 上机出数脚本; 候选横向表 =================
def cand_summary_table():
    """stand 槽候选横向表 (§8.18 (5)): 交接电池 / 实测范围内环路 4 变体 / 起身两档 / 预测跳变。每次从结果文件现生成; 没量的写“—”。"""
    _DF = Path(r"E:\duck_work\decel_fall")
    order = [("在役件", "deployed")] + [("r17s_%d" % it, "r17s_%d" % it) for it in (250, 500, 750, 1000, 1250, 1500)] + \
            [("r17t_%d" % it, "r17t_%d" % it) for it in (250, 500, 750, 1000, 1250, 1500)] + [("r17n_500", "r17n_500"), ("r17q_750", "r17q_750")]
    inside = [("probe", "base 训练口径"), ("probe", "舵机 kp ×2.0"), ("probe", "执行器延迟 6-12 步"), ("probe_noise", "速度观测噪声 σ2.5")]
    sp = _DF / "handover_step.json"
    step = json.loads(sp.read_text(encoding="utf-8"))["models"] if sp.is_file() else {}
    out = ["| 策略 | 交接电池（训练噪声）摔 / 翻转 | 实测范围内环路 4 变体：链摔最大 / 接手最大（已测 n/4） | 起身最低成功率：标称 ｜ 增益×2 + 延迟 12 步 | 预测跳变 摔 / 没摔 |",
           "|---|---|---|---|---|"]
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
        st = step.get(label) or step.get("deployed(在役)") or {}
        stt = "%.2f / %.2f" % (st["减速摔"]["p50"], st["没摔"]["p50"]) if st.get("减速摔") and st.get("没摔") else "—"
        out.append("| %s | %s | %s | %s ｜ %s | %s |" % (label, bat, loop, gm("nominal"), gm("kp2_lag12"), stt))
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
'''

R_BLOCK = r'''# ---- 2026-12-14 11:37 (§8.18): r17q_750 两档起身都过 → 2×2 对照的候选 stand; run17t 已开训 (放在最后, 覆盖前面同一行的改写) ----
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
    "（进度 `decel_fall\q4.log`；“真机输入开环翻转”一道门 10:30 作废，§8.17 (3)）。",
    "（进度 `decel_fall\q4.log`；“真机输入开环翻转”一道门 10:30 作废，§8.17 (3)）。**r17q_750（§8.18）：起身两档都过**"
    "（增益×2 + 延迟 12 步那档 100/100/91/100/100，在役件 0–8%）、实测范围内环路变体全过、交接电池摔 0.4–0.8% → 上机 2×2 对照的候选 stand；"
    "**run17t 11:19 开训**（r17q_750 热启动 + 交接态重置池 + 三维随机化）。",
    optional=True)
'''


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    s = P.read_text(encoding="utf-8")
    if "SEC818" in s:
        print("已打过, 不重复")
        return
    assert s.count(J_ANCHOR) == 1 and s.count(R_ANCHOR) == 1
    assert "SEC817_HEAD" in s, "先打 §8.17"
    s = s.replace(J_ANCHOR, J_BLOCK + "\n" + J_ANCHOR).replace(R_ANCHOR, R_BLOCK + "\n" + R_ANCHOR)
    bak = P.with_name(P.name + ".bak-sec818-" + datetime.now().strftime("%Y%m%d-%H%M%S"))
    shutil.copy2(P, bak)
    P.write_text(s, encoding="utf-8")
    py_compile.compile(str(P), doraise=True)
    t = P.read_text(encoding="utf-8")
    for k in ("def cand_summary_table():", "SEC818 = r\"\"\"### 8.18", "+ cand_summary_table() + r\"\"\"", "r17q_750 目前唯一全过"):
        assert t.count(k) == 1, (k, t.count(k))
    assert t.index("SEC817 = SEC817_HEAD") < t.index("SEC818 = r\"\"\"### 8.18") < t.index(J_ANCHOR), "顺序: §8.17 → §8.18 → 写盘"
    print("已打补丁: %s (备份 %s)" % (P, bak.name))


if __name__ == "__main__":
    main()
