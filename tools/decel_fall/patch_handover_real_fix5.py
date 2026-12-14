#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""handover_real.py 小修 5 (2026-12-14 23:45): ① pct(…, 50) 单个分位返回标量, 取 [0] 越界 → 改成传列表;
② 汇总里三类 (记满 / 记录断开 / 被下一次交接截断) 加起来不等于总数 (112 vs 101), 栽的数也对不上 (21 vs 9) ——
   加一行"其余的"(窗口既没记满、也没有断开 / 下一次交接标记的那批), 把每类的个数和栽的个数都打出来。可重复执行。"""
import py_compile
import shutil
import sys
from datetime import datetime
from pathlib import Path

P = Path(r"E:\duck_work\decel_fall\handover_real.py")
OLD_A = '''        print("  没栽的 %d 次: 最大倾角 p50 %.1f / p90 %.1f / 最大 %.1f°" % (len(mt_ok), pct(mt_ok, 50)[0], pct(mt_ok, 90)[0], max(mt_ok)))
'''
NEW_A = '''        print("  没栽的 %d 次: 最大倾角 p50 %.1f / p90 %.1f / 最大 %.1f°" % (len(mt_ok), pct(mt_ok, [50])[0], pct(mt_ok, [90])[0], max(mt_ok)))
'''
OLD_B = '''    line("记录断开截断的", cutg)
    line("被下一次交接截断", cutn)
'''
NEW_B = '''    line("记录断开截断的", cutg)
    line("被下一次交接截断", cutn)
    rest = [r for r in rows if not r["full"] and not r["cut_by_gap"] and not r["cut_by_next"]]
    line("其余的(窗口短)", rest)
    print("  分类核对: 记满 %d + 记录断开 %d + 被下一次交接截断 %d + 其余 %d = %d (总数 %d); 栽 %d + %d + %d + %d = %d (全部 %d)" % (
        len(full), len(cutg), len(cutn), len(rest), len(full) + len(cutg) + len(cutn) + len(rest), N,
        sum(lur(r) for r in full), sum(lur(r) for r in cutg), sum(lur(r) for r in cutn), sum(lur(r) for r in rest),
        sum(lur(r) for r in full) + sum(lur(r) for r in cutg) + sum(lur(r) for r in cutn) + sum(lur(r) for r in rest), nl_all))
    if rest:
        print("     其余的这 %d 次: 窗口时长 %s; 其中帧间隔不均匀 (最大间隔 > 0.1 s) 的 %d 次" % (
            len(rest), " ".join("%.2f" % r["win_s"] for r in sorted(rest, key=lambda r: r["wall"])[:14]),
            sum(1 for r in rest if r.get("max_gap", 0) > 0.1)))
'''
OLD_C = '''                 down_end=(tl[-1] > 30 or is_fallen(win[-1])) if win else None)
        r["full"] = r["win_s"] >= 1.4
'''
NEW_C = '''                 down_end=(tl[-1] > 30 or is_fallen(win[-1])) if win else None)
        r["full"] = r["win_s"] >= 1.4
        r["max_gap"] = max((fs[x]["wall"] - fs[x - 1]["wall"] for x in range(h + 1, e)), default=0.0)
'''
EDITS = [(OLD_A, NEW_A), (OLD_B, NEW_B), (OLD_C, NEW_C)]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    s = P.read_text(encoding="utf-8")
    if "分类核对" in s:
        print("已打过, 不重复")
        return
    for old, new in EDITS:
        assert s.count(old) == 1, "锚点应恰好 1 次 (%.40r), 实际 %d 次 —— 未做任何修改" % (old, s.count(old))
    bak = P.with_name(P.name + ".bak-fix5-" + datetime.now().strftime("%Y%m%d-%H%M%S"))
    shutil.copy2(P, bak)
    for old, new in EDITS:
        s = s.replace(old, new)
    P.write_text(s, encoding="utf-8")
    py_compile.compile(str(P), doraise=True)
    t = P.read_text(encoding="utf-8")
    assert t.count("分类核对") == 1 and t.count("pct(mt_ok, [50])[0]") == 1
    print("已打补丁: %s (备份 %s)" % (P.name, bak.name))


if __name__ == "__main__":
    main()
