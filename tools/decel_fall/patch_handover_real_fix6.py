#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""handover_real.py 小修 6 (2026-12-14 23:55): 结局窗口在"技能开始"那一帧截断; 窗口停止原因按 记满 / 记录断开 / 技能 / 下一次交接 / 记录结束 分类。
为什么: 第三版在历史数据上报"112 次交接 21 次栽 (18.8%)", 比早先的 8/104 多得多 —— 逐条看轨迹 (diag_window_short.py),
其中 12 次是松杆后约 0.8 s 用户按了 X 键 (策略变成 roulade), 倾角是技能自己翻出来的, 不是摔。
  同理"到下一次推杆之前摔没摔"也要在技能处截断 (翻滚的倾角 >45° 会被当成摔)。
  另: 第三版的"记录断开"标记要求断点落在 1.5 s 之前 —— 断点正好跨过 1.5 s 的那些窗口既没记满也没标记, 修成按停止原因分类。可重复执行。"""
import py_compile
import shutil
import sys
from datetime import datetime
from pathlib import Path

P = Path(r"E:\duck_work\decel_fall\handover_real.py")

OLD_1 = '''        e = h
        while e < n and fs[e]["wall"] - fs[h]["wall"] < 1.5 and (e == h or fs[e]["wall"] - fs[e - 1]["wall"] <= GAP) \\
                and (h_next is None or e < h_next):
            e += 1
'''
NEW_1 = '''        is_skill = lambda x: any(s in str(fs[x].get("policy") or "") for s in SKILLS)  # noqa: E731
        e = h                                           # 技能开始那一帧不算 (技能自己会翻出大倾角)
        while e < n and fs[e]["wall"] - fs[h]["wall"] < 1.5 and (e == h or fs[e]["wall"] - fs[e - 1]["wall"] <= GAP) \\
                and (h_next is None or e < h_next) and not is_skill(e):
            e += 1
'''
OLD_2 = '''                 cut_by_gap=bool(e < n and fs[e]["wall"] - fs[h]["wall"] < 1.5 and fs[e]["wall"] - fs[e - 1]["wall"] > GAP),
                 cut_by_next=bool(h_next is not None and e == h_next),
'''
NEW_2 = '''                 cut_by_skill=bool(e < n and is_skill(e)),
                 cut_by_gap=bool(e < n and not is_skill(e) and not (h_next is not None and e == h_next)),
                 cut_by_next=bool(h_next is not None and e == h_next and not is_skill(e)),
'''
OLD_3 = '''        while u < n and not drv[u] and (u == h or fs[u]["wall"] - fs[u - 1]["wall"] <= GAP):
'''
NEW_3 = '''        while u < n and not drv[u] and (u == h or fs[u]["wall"] - fs[u - 1]["wall"] <= GAP) and not is_skill(u):
'''
OLD_3B = '''        r["until_cmd_end"] = "推杆" if (u < n and drv[u]) else ("记录断开" if u < n else "记录结束")
'''
NEW_3B = '''        r["until_cmd_end"] = "推杆" if (u < n and drv[u]) else ("技能" if (u < n and is_skill(u)) else ("记录断开" if u < n else "记录结束"))
'''
OLD_4 = '''    rest = [r for r in rows if not r["full"] and not r["cut_by_gap"] and not r["cut_by_next"]]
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
NEW_4 = '''    cuts = [r for r in rows if r.get("cut_by_skill")]
    line("技能开始处截断的", cuts)
    if cuts:
        print("     技能截断的这 %d 次: 交接 → 技能开始 %.2f s (中位); 技能开始那一帧倾角中位 %.1f°" % (
            len(cuts), med([r["win_s"] for r in cuts]), med([r["tilt_end"] for r in cuts])))
    print("  分类核对: 记满 %d, 记录断开 %d, 被下一次交接截断 %d, 技能截断 %d (总数 %d; 记满的里面可能有同时带'记录断开'标记的)" % (
        len(full), len(cutg), len(cutn), len(cuts), N))
'''
OLD_5 = '''                                window="交接后 1.5 s, 到记录断开或下一次交接为止 (中途又推杆不算断, 另记 repush_s); full = 记满 1.4 s 以上",
'''
NEW_5 = '''                                window="交接后 1.5 s, 到记录断开 / 技能开始 / 下一次交接为止 (中途又推杆不算断, 另记 repush_s); full = 记满 1.4 s 以上; 技能自己翻出来的倾角不算栽",
'''
OLD_6 = '''" 接" if r["cut_by_next"] else "")))
'''
NEW_6 = '''" 接" if r["cut_by_next"] else (" 技" if r.get("cut_by_skill") else ""))))
'''
EDITS = [(OLD_1, NEW_1), (OLD_2, NEW_2), (OLD_3, NEW_3), (OLD_3B, NEW_3B), (OLD_4, NEW_4), (OLD_5, NEW_5), (OLD_6, NEW_6)]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    s = P.read_text(encoding="utf-8")
    if "cut_by_skill" in s:
        print("已打过, 不重复")
        return
    for old, new in EDITS:
        assert s.count(old) == 1, "锚点应恰好 1 次 (%.50r), 实际 %d 次 —— 未做任何修改" % (old, s.count(old))
    bak = P.with_name(P.name + ".bak-fix6-" + datetime.now().strftime("%Y%m%d-%H%M%S"))
    shutil.copy2(P, bak)
    for old, new in EDITS:
        s = s.replace(old, new)
    P.write_text(s, encoding="utf-8")
    py_compile.compile(str(P), doraise=True)
    t = P.read_text(encoding="utf-8")
    assert t.count("cut_by_skill") >= 4 and "技能开始处截断的" in t
    print("已打补丁: %s (备份 %s)" % (P.name, bak.name))


if __name__ == "__main__":
    main()
