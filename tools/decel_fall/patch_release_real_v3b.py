#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""release_real.py 补丁 v3b (2026-12-14 23:40): v3 的三处收尾。
  ① 记录不连续 (相邻帧间隔 > 0.2 s, 例如历史黑匣子把多个事件文件并在一起) 时, "到下一次推杆之前"和"交接后 1.5 s"两段在断点处截断 ——
     v3 在历史数据上把相隔几十分钟的两段接成了一段 (中位 1819 s, 摔率 97.4%, 无意义)。
  ② --rows: 逐次打印每次回中的关键字段 (时间 / 摇杆幅度 / 回中到交接的间隔 / 目标跳变 / 交接后最大倾角 / 结局)。
  ③ 文件头说明补一行 v2 / v3 的改动。
可重复执行; 锚点 assert; 备份; py_compile。"""
import py_compile
import shutil
import sys
from datetime import datetime
from pathlib import Path

P = Path(r"E:\duck_work\decel_fall\release_real.py")

OLD_A = '''        for k2 in range(j + 1, len(fs)):
            if fs[k2]["wall"] - th > 1.5:
                break
            post.append(fs[k2])
'''
NEW_A = '''        for k2 in range(j + 1, len(fs)):
            if fs[k2]["wall"] - th > 1.5 or fs[k2]["wall"] - fs[k2 - 1]["wall"] > 0.2:   # 1.5 s 到点, 或记录在这里断开
                break
            post.append(fs[k2])
'''

OLD_B = '''        while k3 < len(fs) and not ((cmd_mag(fs[k3]) or 0.0) > DRIVE):
            k3 += 1
'''
NEW_B = '''        while k3 < len(fs) and not ((cmd_mag(fs[k3]) or 0.0) > DRIVE) and fs[k3]["wall"] - fs[k3 - 1]["wall"] <= 0.2:
            k3 += 1
'''

OLD_C = '''    ap.add_argument("--raw", action="append", help="事件文件目录 (可重复; 缺省 decel_fall/raw)")
'''
NEW_C = '''    ap.add_argument("--raw", action="append", help="事件文件目录 (可重复; 缺省 decel_fall/raw)")
    ap.add_argument("--rows", action="store_true", help="逐次打印每次回中的关键字段")
'''

OLD_D = '''    out = dict(timestamp=time.strftime("%Y-%m-%d %H:%M:%S"), tag=a.tag, since=a.since, mode=mode, dwell_s=a.dwell, n_releases=n,
'''
NEW_D = '''    if a.rows and rows:
        print("   时间       摇杆  回中→交接 腿动作  跳变  交接倾角  1.5s内最大倾角  越30°时刻  末了倒着  到下次推杆  其间摔  t_fall")
        for r in rows:
            f = lambda k, w, p=1: ("%*.*f" % (w, p, r[k])) if isinstance(r.get(k), (int, float)) and r.get(k) is not None else "-" * w  # noqa: E731
            b = lambda k: ("是" if r.get(k) else ("否" if r.get(k) is not None else "-"))  # noqa: E731
            print("   %s %s %s %s %s %s %s %s %s %s %s %s" % (
                r["t_release"], f("pre_cmd", 5, 2), f("hold_s", 8, 2), f("amp_first", 7, 2), f("step_mean", 5, 2), f("fwd0", 5, 1),
                f("max_tilt_1p5", 13, 1), f("t_down", 9, 2), b("down_end"), f("until_cmd_s", 10, 1), b("fell_before_cmd"), f("t_fall", 6, 1)))
    out = dict(timestamp=time.strftime("%Y-%m-%d %H:%M:%S"), tag=a.tag, since=a.since, mode=mode, dwell_s=a.dwell, n_releases=n,
'''

OLD_E = '''用法: python release_real.py --from "2026-12-14 18:00" --tag dwell250 [--dwell 250] [--legacy-smoke]
'''
NEW_E = '''用法: python release_real.py --from "2026-12-14 18:00" --tag dwell250 [--dwell 250] [--legacy-smoke]
  [--raw <目录>]... [--rows]
2026-12-14 晚 (第一次上机后) 的改动: --raw 读抽头会话目录、按 tn 排时间 (v2); 回中识别改滞回状态机、多记"到下一次推杆之前"的结局 (v3);
记录断开处截断、--rows 逐次表 (v3b)。现役固件 (回中后 2–3 拍才切) 配 --dwell 0.5。
'''

EDITS = [(OLD_A, NEW_A, "1.5 s 窗口断点截断"), (OLD_B, NEW_B, "到下次推杆 断点截断"), (OLD_C, NEW_C, "--rows 参数"),
         (OLD_D, NEW_D, "逐次表"), (OLD_E, NEW_E, "文件头说明")]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    s = P.read_text(encoding="utf-8")
    if 'ap.add_argument("--rows"' in s:
        print("已打过, 不重复")
        return
    for old, new, what in EDITS:
        n = s.count(old)
        assert n == 1, "锚点 [%s] 应恰好 1 次, 实际 %d 次 —— 未做任何修改" % (what, n)
    bak = P.with_name(P.name + ".bak-v3b-" + datetime.now().strftime("%Y%m%d-%H%M%S"))
    shutil.copy2(P, bak)
    for old, new, what in EDITS:
        s = s.replace(old, new)
    P.write_text(s, encoding="utf-8")
    py_compile.compile(str(P), doraise=True)
    t = P.read_text(encoding="utf-8")
    for key in ('ap.add_argument("--rows"', "or fs[k2][\"wall\"] - fs[k2 - 1][\"wall\"] > 0.2", 'and fs[k3]["wall"] - fs[k3 - 1]["wall"] <= 0.2',
                "if a.rows and rows:", "[--raw <目录>]... [--rows]", "\n    driving = False\n    for i in range(1, len(fs) - 1):",
                "                driving = False\n                k = i if p"):
        assert t.count(key) == 1, "落盘复核失败: %r 出现 %d 次" % (key.strip()[:50], t.count(key))
    print("已打补丁: %s (备份 %s)" % (P.name, bak.name))


if __name__ == "__main__":
    main()
