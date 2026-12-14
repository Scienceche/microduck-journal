# -*- coding: utf-8 -*-
"""补丁(2026-12-14 06:58): patch_journal_sec8.py —— 噪声维表加 r17q_250(三维随机化)一列; §8.6 记第 7 变体连续 OOM 与队列加固。"""
from pathlib import Path
p = Path(r"E:\duck_work\decel_fall\patch_journal_sec8.py")
s = p.read_text(encoding="utf-8")
old = '''    cols = [("在役", "deployed"), ("r17k_250", "r17k_250"), ("r17m_250", "r17m_250"), ("r17n_500<br>(只做噪声随机化)", "r17n_500")]
'''
new = '''    cols = [("在役", "deployed"), ("r17k_250", "r17k_250"), ("r17m_250", "r17m_250"),
            ("r17n_500<br>(只做噪声随机化)", "r17n_500"), ("r17q_250<br>(三维随机化)", "r17q_250")]
'''
assert s.count(old) == 1
s = s.replace(old, new)
old = '''  队列 3 的问题：按固定清单等 run17k 的后续存点，而 run17k 已停 → 会卡死，所以重排。
'''
new = '''  队列 3 的问题：按固定清单等 run17k 的后续存点，而 run17k 已停 → 会卡死，所以重排。
- **"增益 ×3.2 + 延迟常数 12"这一档连续三次把探针 OOM 掉**（r17k_250 / r17m_250 / r17q_250，`Failed to allocate 188 MB`）：
  该条件下全部 env 倒地，接触点暴增，Warp 的接触数组远大于别的变体，撞上两个训练的瞬时显存峰值就爆。
  对策：`loop_probe` 本来就能断点续跑，队列加了失败重试（4 次，间隔 90 s）和到 17:00 的多轮扫描（没评完的存点下一轮补）
  ——`patch_queue4_retry.py`、`patch_queue4_retry2.py`。另：16G 卡上两个训练 + 一个探针已是上限，再加参照探针会到 15.5 GB
  （06:03 已发生一次，立即停掉），探针一律串行。
'''
assert s.count(old) == 1
s = s.replace(old, new)
p.write_text(s, encoding="utf-8")
print("patched")
