# -*- coding: utf-8 -*-
"""补丁(2026-12-14): sim_obs_decomp.py 末尾打印真机参照时 REAL60 的键名(peak/share/prom)与 window_stats 的键名
(peak_hz/peak_share/prominence)不一致 → KeyError(已发生: 网格数据已全部落盘, 只是最后一行打印崩了, DECOMP_EXIT=1)。"""
from pathlib import Path
p = Path(r"E:\duck_work\decel_fall\sim_obs_decomp.py")
s = p.read_text(encoding="utf-8")
old = '''REAL60 = {"a_L髋": dict(peak=6.11, share=0.21, prom=5.8, std=0.1965, rho=[-0.34, 0.01, 0.16, -0.2, 0.05, -0.0]),
          "q_L髋": dict(peak=6.11, share=0.17, prom=4.0, std=0.0414, rho=[0.08, 0.07, 0.19, -0.11, 0.07, 0.02]),
          "gx": dict(peak=0.56, share=0.26, prom=11.2, std=0.0475), "gy": dict(std=0.0313)}
'''
new = '''REAL60 = {"a_L髋": dict(peak_hz=6.11, peak_share=0.21, prominence=5.8, std=0.1965, rho=[-0.34, 0.01, 0.16, -0.2, 0.05, -0.0]),
          "q_L髋": dict(peak_hz=6.11, peak_share=0.17, prominence=4.0, std=0.0414, rho=[0.08, 0.07, 0.19, -0.11, 0.07, 0.02]),
          "a_L踝": dict(peak_hz=6.11, peak_share=0.21, prominence=5.6, std=0.1997),
          "gx": dict(peak_hz=0.56, peak_share=0.26, prominence=11.2, std=0.0475), "gy": dict(std=0.0313)}
'''
assert s.count(old) == 1
s = s.replace(old, new)
p.write_text(s, encoding="utf-8")
print("patched")
