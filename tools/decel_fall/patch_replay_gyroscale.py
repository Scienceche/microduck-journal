#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""补丁 (2026-12-14 08:10): real_state_replay.py 加 --gyro-scale (用真机倾角变化率当根俯仰角速度)。

为什么: 把真机摔的交接状态放回仿真, last_action ×2/×3、关节速度 ×5 都放了, 在役策略还是只摔 0-9%
  (replay_dyn_last*.log) —— 位置/重力/上一拍动作/关节速度都不是仿真缺的那个触发条件。
  回放里还有一样东西一直是 0: 根角速度 (陀螺)。真机摔的交接倾角变化率中位 10.1°/帧(60ms) ≈ 2.9 rad/s,
  没摔的 5.0°/帧。起身策略看到 3 rad/s 的俯仰角速度会做什么, 这里直接问。
  gyro-scale k: 根角速度 y = k × Δtilt/Δt (rad/s, 倾角增大 = 前俯 = 绕 +y 正转; 符号不对就试负的)。0 = 不改 (默认)。
守则 §1。可重复执行。
"""
import py_compile
import shutil
import sys
from datetime import datetime
from pathlib import Path

P = Path(r"E:\duck_work\decel_fall\real_state_replay.py")


def main():
    s = P.read_text(encoding="utf-8")
    if '"--gyro-scale"' in s:
        print("已打过, 不重复")
        return
    bak = P.with_name(P.name + ".bak-gyroscale-" + datetime.now().strftime("%Y%m%d-%H%M%S"))
    shutil.copy2(P, bak)

    def rep(old, new):
        nonlocal s
        assert s.count(old) == 1, "锚点应恰好 1 次: %r (%d)" % (old[:50], s.count(old))
        s = s.replace(old, new)

    rep('''                           tilt=fs[i]["tilt"], gx=fs[i]["gx"], gy=fs[i]["gy"], vmin=fs[i]["V_min"],
''',
        '''                           tilt=fs[i]["tilt"], gx=fs[i]["gx"], gy=fs[i]["gy"], vmin=fs[i]["V_min"],
                           tilt_prev=fs[i - 1]["tilt"] if fs[i - 1].get("tilt") is not None else None, dt_frame=dt,
''')
    rep('''    ap.add_argument("--last-scale", type=float, default=1.0, help="交接第一帧上一拍动作的整体倍率 (默认 1 = 真机原值)")
''',
        '''    ap.add_argument("--last-scale", type=float, default=1.0, help="交接第一帧上一拍动作的整体倍率 (默认 1 = 真机原值)")
    ap.add_argument("--gyro-scale", type=float, default=0.0, help="根俯仰角速度 = 此倍率 × 真机倾角变化率 (rad/s); 0 = 不改")
''')
    rep('''    root[:, 7:10] = vw
''',
        '''    root[:, 7:10] = vw
    if a.gyro_scale != 0.0:                       # 俯仰角速度: 倾角增大(前俯) = 绕机体 +y 正转
        n_set = 0
        for n in range(N):
            h = hs[rep[n]]
            if h["tilt"] is not None and h.get("tilt_prev") is not None and h.get("dt_frame"):
                root[n, 11] = a.gyro_scale * np.deg2rad(h["tilt"] - h["tilt_prev"]) / h["dt_frame"]
                n_set += 1
        assert n_set == N, ("倾角变化率缺失", n_set, N)
        over += "_gyro%g" % a.gyro_scale
        print("根俯仰角速度 = %g × 真机倾角变化率 (中位 %.2f rad/s)" % (a.gyro_scale, float(np.median(np.abs(root[:, 11])))), flush=True)
''')
    rep('''                          jv_noise=a.jv, ou_tau=a.ou_tau, seed=a.seed, last_scale=a.last_scale),
''',
        '''                          jv_noise=a.jv, ou_tau=a.ou_tau, seed=a.seed, last_scale=a.last_scale, gyro_scale=a.gyro_scale),
''')
    P.write_text(s, encoding="utf-8")
    py_compile.compile(str(P), doraise=True)
    c = P.read_text(encoding="utf-8")
    for key in ('"--gyro-scale"', "tilt_prev=fs[i - 1][\"tilt\"]", "root[n, 11] = a.gyro_scale", 'over += "_gyro%g"', "gyro_scale=a.gyro_scale"):
        assert key in c, key
    print("已打补丁: %s (备份 %s)" % (P, bak.name))


if __name__ == "__main__":
    sys.exit(main())
