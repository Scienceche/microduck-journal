#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""补丁 (2026-12-14 08:12): 给 patch_journal_sec8.py 追加 §8.11 (真机交接统计 + 回放加压) 并更正 §8.9 (4) 一句。
同 patch_sec89.py / patch_sec810.py 的做法 (打在补丁脚本上, 不被队列刷新冲掉)。可重复执行。反斜杠用 chr(92) 拼。
用法: python patch_sec811.py   然后 python patch_journal_sec8.py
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
    s = P.read_text(encoding="utf-8")
    if "SEC811" in s:
        print("已经打过, 不重复:", P)
        return
    bak = P.with_name(P.name + ".bak-sec811-" + datetime.now().strftime("%Y%m%d-%H%M%S"))
    shutil.copy2(P, bak)

    def rep(old, new):
        nonlocal s
        assert s.count(old) == 1, "锚点应恰好 1 次: %r (%d)" % (old[:50], s.count(old))
        s = s.replace(old, new)

    # ① 更正 §8.9 (4)
    rep("实际关节角只跟着动 ±0.1 rad；倾角每帧涨 4–7°，0.3–0.5 s 后过 45°。",
        "实际关节角只跟着动 ±0.1 rad；倾角在交接后头几帧每帧涨 1–4°、后几帧 3–17°，0.3–0.5 s 后过 45°。")
    # ② 在 SEC810 之后追加 §8.11
    anchor = ('SEC8 = SEC8.replace("<!-- SEC8-END -->", "' + ESC_N + '" + SEC810.rstrip("' + ESC_N + '") + "' + ESC_N + '<!-- SEC8-END -->")\n')
    rep(anchor, anchor + 'SEC811 = r"""' + SEC811_BODY + '"""\n'
        'SEC8 = SEC8.replace("<!-- SEC8-END -->", "' + ESC_N + '" + SEC811.rstrip("' + ESC_N + '") + "' + ESC_N + '<!-- SEC8-END -->")\n')
    P.write_text(s, encoding="utf-8")
    py_compile.compile(str(P), doraise=True)
    c = P.read_text(encoding="utf-8")
    for key in ("SEC811", "### 8.11 ", "handover_feats.py", "后几帧 3–17°"):
        assert key in c, key
    print("已打补丁: %s (备份 %s)" % (P, bak.name))


SEC811_BODY = r'''### 8.11 08:00–08:10：真机交接统计——摔集中在"步态大动作相位"的交接；仿真里把能放大的都放大了还是不摔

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
  若不降（例如零指令时原地踏步），再考虑"动作小于阈值才交接 + 最长兜底"的版本。
- 训练侧：stand 策略要能接住"大动作相位 + 高关节速度 + 大 last_action"的交接 —— 但仿真里连在役策略都摔不出来，
  这类鲁棒性在仿真里**验收不了**，只能上真机比。
- 全速率数据的分析脚本已备好：`analyze_v5.py`（关节速度观测噪声与残差、观测延迟拍数、陀螺/重力/目标谱峰、逐次交接、控制环），
  用已知答案的合成事件冒烟测过（`make_v5_synth.py` → `v5_synth/`）。
'''

if __name__ == "__main__":
    sys.exit(main())
