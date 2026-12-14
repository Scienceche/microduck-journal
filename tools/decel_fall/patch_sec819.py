#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""给 patch_journal_sec8.py 加 §8.19 (2026-12-14 14:55): run17s 收尾 (六个存点评完) + run17t 跑完 (预测跳变已算, 队列逐个评) + 门槛附近的抽样噪声。可重复执行。

做什么:
  ① §8.18 那段之后插入 SEC819 (正文; 横向表在 §8.18 (5), 自动刷新)。
  ② 生成脚本: RUN17T_DONE (run17t 的 model_1499.pt 落盘) → README「🔄 在训」行自动写"run17t 已跑完"。
  ③ README「待做 ①」③: run17s 已评完的结论、run17t 已跑完。
"""
import py_compile
import shutil
import sys
from datetime import datetime
from pathlib import Path

P = Path(r"E:\duck_work\decel_fall\patch_journal_sec8.py")

J_ANCHOR = 's = J.read_text(encoding="utf-8")\n# ① 7.3 标题下加更正指引\n'
R_ANCHOR = 'R.write_text("\\n".join(lines), encoding="utf-8")\nprint("README patched")\n'

J_BLOCK = r'''# ================= 2026-12-14 14:55 (§8.19): run17s 收尾; run17t 跑完; 门槛附近的抽样噪声 =================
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
'''

R_BLOCK = r'''# ---- 2026-12-14 14:55 (§8.19): run17s 评完的结论; run17t 已跑完 (放在最后, 覆盖前面同一行的改写) ----
replace_sub(
    "  - 待做：① ",
    "run17s（交接最平滑：电池翻转 22–32%、预测跳变 0.26，但无增益 / 延迟裕度）、run17t（两者叠加，11:19 开训）等存点。",
    "run17s 已跑完并评完六个存点（§8.19：交接电池翻转 21–30%、预测跳变 0.25–0.27，但实测范围内 kp×2 / 延迟 6–12 链摔 6–12.5%，"
    "无增益 / 延迟裕度 —— 单独换上不是明确升级）；**run17t 14:21 跑完**（两者叠加；1250 / 1499 的预测跳变 0.25，已到 run17s 的水平），队列 4 逐个评存点（约 18:00 评完）。",
    optional=True)
'''
G_EDITS = [
    # 生成脚本自身: run17t 跑完后 README「🔄 在训」行自动改口
    ('RUN17S_DONE = (Path(r"E:\\duck_work\\microduck_rl\\logs\\rsl_rl\\microduck_stand\\2026-12-14_09-20-28_microduck_stand")',
     'RUN17T_DONE = (Path(r"E:\\duck_work\\microduck_rl\\logs\\rsl_rl\\microduck_stand\\2026-12-14_11-19-40_microduck_stand")'
     ' / "model_1499.pt").is_file()      # 2026-12-14 14:55: run17t 跑完\n'
     'RUN17S_DONE = (Path(r"E:\\duck_work\\microduck_rl\\logs\\rsl_rl\\microduck_stand\\2026-12-14_09-20-28_microduck_stand")'),
    ('    + (r"**run17t 在训**" if RUN17T_ON else r"**已备好待点火：run17t**")\n',
     '    + ((r"**run17t 14:21 跑完 1500 迭代（EXIT=0），最后存点 `model_1499.pt`；队列 4 逐个评存点（§8.19）**" if RUN17T_DONE else r"**run17t 在训**")'
     ' if RUN17T_ON else r"**已备好待点火：run17t**")\n'),
]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    s = P.read_text(encoding="utf-8")
    if "SEC819" in s:
        print("已打过, 不重复")
        return
    assert s.count(J_ANCHOR) == 1 and s.count(R_ANCHOR) == 1 and "SEC818" in s
    for old, new in G_EDITS:
        assert s.count(old) == 1, (old[:60], s.count(old))
        s = s.replace(old, new)
    s = s.replace(J_ANCHOR, J_BLOCK + "\n" + J_ANCHOR).replace(R_ANCHOR, R_BLOCK + "\n" + R_ANCHOR)
    assert s.index("SEC818 = r\"\"\"### 8.18") < s.index("SEC819 = r\"\"\"### 8.19") < s.index(J_ANCHOR)
    assert s.index("RUN17T_DONE =") < s.index("if RUN17T_DONE else")
    bak = P.with_name(P.name + ".bak-sec819-" + datetime.now().strftime("%Y%m%d-%H%M%S"))
    shutil.copy2(P, bak)
    P.write_text(s, encoding="utf-8")
    py_compile.compile(str(P), doraise=True)
    t = P.read_text(encoding="utf-8")
    assert t.count("SEC819 = r\"\"\"### 8.19") == 1 and t.count("RUN17T_DONE") == 2
    print("已打补丁: %s (备份 %s)" % (P, bak.name))


if __name__ == "__main__":
    main()
