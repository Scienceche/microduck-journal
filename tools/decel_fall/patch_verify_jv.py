# -*- coding: utf-8 -*-
"""补丁(2026-12-14, run17q 备用): verify_jv_noise.py 的噪声范围改为可配置(默认仍是 run17n 的值), 并可选叠加增益/延迟开关。
原脚本的检查项(std/σ、自相关 vs ρ、新息 std、延迟对齐、每拍只加一次、critic 干净)全部不动。"""
from pathlib import Path
import time
p = Path(r"E:\duck_work\decel_fall\verify_jv_noise.py")
s = p.read_text(encoding="utf-8")
p.with_name(p.name + ".bak-q-%s" % time.strftime("%Y%m%d-%H%M%S")).write_text(s, encoding="utf-8")
old = '''# 与 launch_run17n.py 完全相同的环境变量(变量在 load_env_cfg 时才被读)
SPEC = "1.0,8.0,0.03,0.25"
if MODE == "on":
    os.environ["MICRODUCK_JV_NOISE"] = SPEC
'''
new = '''# 与 launch_run17n.py 完全相同的环境变量(变量在 load_env_cfg 时才被读)
# 2026-12-14: 范围可配置 —— run17q 用 VERIFY_JV_SPEC="0.25,3.0,0.005,0.1" VERIFY_JV_WITH_GAIN_DELAY=1
SPEC = os.environ.get("VERIFY_JV_SPEC", "1.0,8.0,0.03,0.25")
SIG_RANGE = tuple(float(v) for v in SPEC.split(",")[:2])
TAU_RANGE = tuple(float(v) for v in SPEC.split(",")[2:4])
WITH_GAIN_DELAY = os.environ.get("VERIFY_JV_WITH_GAIN_DELAY", "") == "1"
if MODE == "on":
    os.environ["MICRODUCK_JV_NOISE"] = SPEC
    if WITH_GAIN_DELAY:                       # run17q: 三个随机化同时开, 复核互不干扰
        os.environ["MICRODUCK_KP_RANGE"] = "0.8,3.0"
        os.environ["MICRODUCK_ACT_DELAY"] = "3,12"
else:
    for _k in ("MICRODUCK_KP_RANGE", "MICRODUCK_ACT_DELAY"):
        os.environ.pop(_k, None)
'''
assert s.count(old) == 1
s = s.replace(old, new)
old = '''    assert noise.sigma_range == (1.0, 8.0) and noise.tau_range == (0.03, 0.25), (noise.sigma_range, noise.tau_range)
'''
new = '''    assert tuple(noise.sigma_range) == SIG_RANGE and tuple(noise.tau_range) == TAU_RANGE, (noise.sigma_range, noise.tau_range)
'''
assert s.count(old) == 1
s = s.replace(old, new)
old = '''    dw = np.abs(X - R[:-1])[ok2]               # 对照: 错位对齐(本拍观测用的是 x_{t-1})
'''
assert s.count(old) == 1
# 增益/延迟复核: 在全部检查通过之前打印
old2 = '''print("全部检查通过 ✓  mode=%s" % MODE)
'''
new2 = '''if MODE == "on" and WITH_GAIN_DELAY:
    act0 = [a for a in env.scene["robot"].actuators if getattr(a, "kp_scale", None) is not None][0]
    lag = act0._delay_buffer.current_lags
    k = act0.kp_scale.flatten()
    print("⑤ 增益/延迟仍在: kp_scale ∈ [%.2f, %.2f] (应 [0.8, 3.0]) | 延迟 ∈ [%d, %d] (应 [3, 12])" % (
        float(k.min()), float(k.max()), int(lag.min()), int(lag.max())))
    assert float(k.min()) >= 0.8 - 1e-5 and float(k.max()) <= 3.0 + 1e-5 and int(lag.min()) >= 3 and int(lag.max()) <= 12
print("全部检查通过 ✓  mode=%s" % MODE)
'''
assert s.count(old2) == 1
s = s.replace(old2, new2)
p.write_text(s, encoding="utf-8")
print("patched")
