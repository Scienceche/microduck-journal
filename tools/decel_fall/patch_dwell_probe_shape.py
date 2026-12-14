#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""dwell_probe.py 加两个回中后的指令整形选项 (2026-12-15 01:15)。

依据: 仿真里 walk 复合体带零指令多控一会儿会自己栽 / 摔 (seed 1: 切前栽 25 拍 2.1% / 100 拍 6.2%, 一直不切 5 s 内摔 14.6%),
而用户要的是"回中后别往前冲"。除了"带零指令干等"和"立刻切", 还有第三类办法 —— 让 walk 策略按一个整形过的指令去减速:
  --ramp T     回中后指令从 vc 线性降到 0, 用 T 秒 (现在是 0: 一拍降到 0);
  --brake V    回中后先给 -V m/s 的反向指令刹车 --brake-t 秒 (默认 0.2 s), 再归零。
都是只改仿真里"回中后写给策略的指令", k 拍后照旧切 stand 槽。不设时行为、文件名与原来完全一样 (批量跑着的进程不受影响)。
同时给 dwell_probe_table.py 补上按 ramp / brake 区分。可重复执行 (已打过就跳过)。"""
import py_compile
import shutil
import sys
from datetime import datetime
from pathlib import Path

P = Path(r"E:\duck_work\decel_fall\dwell_probe.py")
OLD_1 = '''    ap.add_argument("--refresh", type=int, default=0, help="松杆后要不要像 decel_capture_gate 那样 refresh_obs")
    a = ap.parse_args()
'''
NEW_1 = '''    ap.add_argument("--refresh", type=int, default=0, help="松杆后要不要像 decel_capture_gate 那样 refresh_obs")
    ap.add_argument("--ramp", type=float, default=0.0, help="回中后指令从 vc 线性降到 0 用多少秒 (0 = 一拍降到 0, 像现在的固件)")
    ap.add_argument("--brake", type=float, default=0.0, help="回中后先给多大的反向指令刹车 m/s (0 = 不刹)")
    ap.add_argument("--brake-t", type=float, default=0.2, help="--brake 刹多久 s")
    a = ap.parse_args()
'''
OLD_2 = '''    twist[:, 0] = 0.0
    bench.set_commands(twist, body)
    if a.refresh:
        obs = bench.refresh_obs()
    v_rel = bench.state()["vx"].clone()
    switched = torch.zeros(N, dtype=torch.bool, device=dev)
    tilts, vxs = torch.zeros(T_watch, N, device=dev), torch.zeros(T_watch, N, device=dev)
    for step in range(T_watch):
        new = (~switched) & (step >= k_env)
'''
NEW_2 = '''    def cmd_at(step):
        """回中后第 step 拍写给策略的前向指令 (回中前是 vc)。ramp: 线性降到 0; brake: 先反向刹车 brake_t 秒。都不设 = 0。"""
        t = step * bench.dt
        if a.brake > 0 and t < a.brake_t:
            return -a.brake
        if a.ramp > 0:
            return a.vc * max(0.0, 1.0 - t / a.ramp)
        return 0.0

    twist[:, 0] = cmd_at(0)
    bench.set_commands(twist, body)
    if a.refresh:
        obs = bench.refresh_obs()
    v_rel = bench.state()["vx"].clone()
    switched = torch.zeros(N, dtype=torch.bool, device=dev)
    tilts, vxs = torch.zeros(T_watch, N, device=dev), torch.zeros(T_watch, N, device=dev)
    for step in range(T_watch):
        twist[:, 0] = cmd_at(step)
        bench.set_commands(twist, body)      # 本拍指令在本拍动作之前写进去 (策略下一拍才看得到, 差 20 ms, 各组一样)
        new = (~switched) & (step >= k_env)
'''
OLD_3 = '''               vc=a.vc, kick=a.kick, drive_s=a.drive, watch_s=a.watch, refresh=a.refresh, seed=a.seed, n_per_group=n,
               dt=float(dt), eff=eff, rows=rows)
    fn = DF / ("dwell_probe_%s_vc%s_kick%s_d%s_r%d_seed%d.json" % (stem, a.vc, a.kick, a.drive, a.refresh, a.seed))
'''
NEW_3 = '''               vc=a.vc, kick=a.kick, drive_s=a.drive, watch_s=a.watch, refresh=a.refresh, seed=a.seed, n_per_group=n,
               ramp_s=a.ramp, brake=a.brake, brake_t=(a.brake_t if a.brake > 0 else None),
               dt=float(dt), eff=eff, rows=rows)
    shape = (("_ramp%s" % a.ramp) if a.ramp > 0 else "") + (("_brake%sx%s" % (a.brake, a.brake_t)) if a.brake > 0 else "")
    fn = DF / ("dwell_probe_%s_vc%s_kick%s_d%s_r%d%s_seed%d.json" % (stem, a.vc, a.kick, a.drive, a.refresh, shape, a.seed))
'''
OLD_4 = '''    print("[dwell_probe] vc=%.2f kick=%.2f drive=%.1fs refresh=%d seed=%d  %.0fs  写出 %s" % (
        a.vc, a.kick, a.drive, a.refresh, a.seed, time.time() - t0, fn.name), flush=True)
'''
NEW_4 = '''    print("[dwell_probe] vc=%.2f kick=%.2f drive=%.1fs refresh=%d ramp=%s brake=%s×%s seed=%d  %.0fs  写出 %s" % (
        a.vc, a.kick, a.drive, a.refresh, a.ramp, a.brake, a.brake_t, a.seed, time.time() - t0, fn.name), flush=True)
'''

T = Path(r"E:\duck_work\decel_fall\dwell_probe_table.py")
OLD_5 = '''            key = (d["stand"], d["vc"], d["kick"], d["drive_s"], d["refresh"], r["k"])
'''
NEW_5 = '''            key = (d["stand"], d["vc"], d["kick"], d["drive_s"], d["refresh"], d.get("ramp_s", 0.0), d.get("brake", 0.0), r["k"])
'''
OLD_6 = '''    for key in sorted(agg, key=lambda t: (t[0], t[1], t[2], t[3], t[4], 10 ** 6 if t[5] < 0 else t[5])):
'''
NEW_6 = '''    for key in sorted(agg, key=lambda t: (t[0], t[1], t[2], t[3], t[4], t[5], t[6], 10 ** 6 if t[7] < 0 else t[7])):
'''
OLD_7 = '''            "vc%.2f kick%.2f d%.1f r%d" % key[1:5], "不切" if key[5] < 0 else key[5], g["n"],
'''
NEW_7 = '''            "vc%.2f kick%.2f d%.1f r%d%s%s" % (key[1:5], (" 缓降%.1fs" % key[5]) if key[5] else "", (" 刹%.1f" % key[6]) if key[6] else ""),
            "不切" if key[7] < 0 else key[7], g["n"],
'''
OLD_8 = '''    lines = ["dwell_probe 汇总 (stand=%s; 每格 = 各 seed 相加; 摔 = 倾角>45° 持续 0.5 s; 栽 = 松杆后最大倾角>30°; 切前 = 还在 walk 控的时候就越过 30°)" % a.stand,
             "  %-40s %5s %5s | %-18s | %-18s | %-18s | %-11s | %s" % (
'''
NEW_8 = '''    lines = ["dwell_probe 汇总 (stand=%s; 每格 = 各 seed 相加; 摔 = 倾角>45° 持续 0.5 s; 栽 = 松杆后最大倾角>30°; 切前 = 还在 walk 控的时候就越过 30°)" % a.stand,
             "  %-52s %5s %5s | %-18s | %-18s | %-18s | %-11s | %s" % (
'''


def patch(path, pairs, guard, bak_tag):
    s = path.read_text(encoding="utf-8")
    if guard in s:
        print("已打过, 不重复: %s" % path.name)
        return
    for old, _new in pairs:
        assert s.count(old) == 1, "%s 锚点应恰好 1 次 (%.40r), 实际 %d 次 —— 未做任何修改" % (path.name, old, s.count(old))
    bak = path.with_name(path.name + ".bak-" + bak_tag + "-" + datetime.now().strftime("%Y%m%d-%H%M%S"))
    shutil.copy2(path, bak)
    for old, new in pairs:
        s = s.replace(old, new)
    path.write_text(s, encoding="utf-8")
    py_compile.compile(str(path), doraise=True)
    t = path.read_text(encoding="utf-8")
    for old, new in pairs:
        assert t.count(new) == 1 and (old not in t or old in new), "%s 替换后核对失败: %.40r" % (path.name, new)
    print("已打补丁: %s (备份 %s)" % (path.name, bak.name))


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    patch(P, [(OLD_1, NEW_1), (OLD_2, NEW_2), (OLD_3, NEW_3), (OLD_4, NEW_4)], "def cmd_at(step):", "shape")
    patch(T, [(OLD_5, NEW_5), (OLD_6, NEW_6), (OLD_7, NEW_7), (OLD_8, NEW_8)], 'd.get("ramp_s", 0.0), d.get("brake", 0.0)', "shape")


if __name__ == "__main__":
    main()
