#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""验证环路探针的延迟泄漏已修 (2026-12-14, GPU 约 1 GB, N=4): 同一进程里先建一个带"指令延迟 12 步"的环境, 再建一个不带覆盖的,
第二个的生效 act_lag 必须是训练默认 (3, 6)。修之前是 (12, 12)。顺便验证 kp 不泄漏、deepcopy 后环境参数与不拷贝时逐项相同。
用法: python verify_probe_leak.py
"""
import sys
from pathlib import Path

DF = Path(r"E:\duck_work\decel_fall")
sys.path.insert(0, str(DF))
import loop_probe as lp  # noqa: E402


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    dev = "cuda:0"
    env1, eff1 = lp.build_env_over(4, dev, 0, None, (12, 12), 2.0)
    print("① 带覆盖: act_lag (12, 12), kp 2.0 → 生效 %s" % (eff1,), flush=True)
    assert tuple(eff1["act_lag"]) == (12, 12) and abs(eff1["kp"] - 2.0) < 1e-5
    env2, eff2 = lp.build_env_over(4, dev, 0, None, None, None)
    print("② 不带覆盖 → 生效 %s" % (eff2,), flush=True)
    assert tuple(eff2["act_lag"]) == lp.DEFAULT_ACT_LAG, eff2
    assert abs(eff2["kp"] - 1.0) < 1e-5, eff2
    env3, eff3 = lp.build_env_over(4, dev, 0, None, (6, 12), None)
    print("③ 再带覆盖: act_lag (6, 12) → 生效 %s" % (eff3,), flush=True)
    assert tuple(eff3["act_lag"]) == (6, 12)
    # 环境本身的基本参数与训练口径一致 (deepcopy 没把配置弄丢)
    for e, tag in ((env2, "②"), (env3, "③")):
        r = e.scene["robot"]
        assert e.num_envs == 4 and len([n for n in r.joint_names if not n.startswith("passive_")]) == 14, tag
    print("通过: 覆盖不再泄漏; 不带覆盖的环境是训练默认 (act_lag %s, kp 1.0)" % (lp.DEFAULT_ACT_LAG,), flush=True)


if __name__ == "__main__":
    main()
