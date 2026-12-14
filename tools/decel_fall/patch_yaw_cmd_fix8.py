#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""四个真机分析工具同一处口径修正 (2026-12-15 02:00): 摇杆指令大小要把偏航 (cmd[2], 原地转向) 算进去。

已发生: handover_real.py / release_real.py / session_timeline.py / session_trace.py 的指令大小都只取 cmd[0]、cmd[1] (平移),
原地转向的推杆 (cmd = [0, 0, 1.5]) 被当成"没推杆"。可固件的 standing_threshold 看的是整个指令 —— 转向松手后同样 walk → stand 切槽,
腿还在迈转向步, 正是会栽的交接。s3 (12-15 凌晨) 的交接表因此少了两次转向后松手摔 (01:00:13 / 01:14:11),
是 events_summary.py 逐个事件对质 ("触发前 1.5 s 内有 walk → stand" 找到 6 次, 交接表只有 3 次) 才发现的。
改法: 指令大小 = 全部分量的合范数; handover_real 另记每次交接是不是"原地转向后松手" (yaw_only), 汇总单列一行, 逐次表行尾标"转"。
历史数字会因此变多 (之前是漏数): 改完要重算并如实写明新旧对比。可重复执行。"""
import py_compile
import shutil
import sys
from datetime import datetime
from pathlib import Path

DF = Path(r"E:\duck_work\decel_fall")
NOTE = ("指令大小 = 平移 (cmd[0], cmd[1]) 与偏航 (cmd[2], 原地转向) 的合范数。2026-12-15 02:00 之前只取前两个: 原地转向的推杆被当成"
        "\"没推杆\", 转向松手后的 walk → stand 交接 (固件同样会切) 整个漏数。")
JOBS = [
    ("handover_real.py", "def planar(f):", [
        ('def cmd_mag(f):\n    c = (f.get("d") or {}).get("cmd")\n    return float(np.hypot(c[0], c[1])) if isinstance(c, (list, tuple)) and len(c) >= 2 else None\n',
         'def cmd_mag(f):\n    """%s"""\n    c = (f.get("d") or {}).get("cmd")\n    return float(np.sqrt(sum(float(x) * float(x) for x in c))) if isinstance(c, (list, tuple)) and len(c) >= 2 else None\n\n\n'
         'def planar(f):\n    """只有平移部分 (前后、左右) 的指令大小; 用来分辨这一推是不是"原地转向"。"""\n'
         '    c = (f.get("d") or {}).get("cmd")\n    return float(np.hypot(c[0], c[1])) if isinstance(c, (list, tuple)) and len(c) >= 2 else None\n' % NOTE),
        ('        cands.append(dict(h=h, push_s=push_s, c=c, pre_cmd=float(np.median(pre)) if pre else None))\n',
         '        _pl = [planar(fs[x]) for x in range(s0, k + 1) if drv[x] and planar(fs[x]) is not None]\n'
         '        cands.append(dict(h=h, push_s=push_s, c=c, pre_cmd=float(np.median(pre)) if pre else None,\n'
         '                          yaw_only=(bool(np.median(_pl) < DRIVE) if _pl else None)))     # 只有偏航指令的推杆 = 原地转向 (2026-12-15)\n'),
        ('                 pre_cmd=cd["pre_cmd"], push_s=cd["push_s"],\n',
         '                 pre_cmd=cd["pre_cmd"], push_s=cd["push_s"], yaw_only=cd["yaw_only"],\n'),
        ('    print("  (结局窗口 = 交接后 1.5 s; 记满 1.4 s 以上的 %d 次, 记录在 1.4 s 内断开的 %d 次, 被下一次交接截断的 %d 次)" % (len(full), len(cutg), len(cutn)))\n',
         '    print("  (结局窗口 = 交接后 1.5 s; 记满 1.4 s 以上的 %d 次, 记录在 1.4 s 内断开的 %d 次, 被下一次交接截断的 %d 次)" % (len(full), len(cutg), len(cutn)))\n'
         '    yn = [r for r in rows if r.get("yaw_only")]\n'
         '    if yn:\n'
         '        print("  其中原地转向后松手 (只有偏航指令) %d 次: 栽 %d, 末了倒着 %d ｜ 平移推杆后松手 %d 次: 栽 %d, 末了倒着 %d" % (\n'
         '            len(yn), sum(lur(r) for r in yn), sum(bool(r["down_end"]) for r in yn),\n'
         '            N - len(yn), sum(lur(r) for r in rows if not r.get("yaw_only")), sum(bool(r["down_end"]) for r in rows if not r.get("yaw_only"))))\n'),
        ('%10s %6s %5s%s" % (\n', '%10s %6s %5s%s%s" % (\n'),
        ('" 断" if r["cut_by_gap"] else (" 接" if r["cut_by_next"] else (" 技" if r.get("cut_by_skill") else ""))))\n',
         '" 断" if r["cut_by_gap"] else (" 接" if r["cut_by_next"] else (" 技" if r.get("cut_by_skill") else "")), (" 转" if r.get("yaw_only") else "")))\n'),
    ]),
    ("release_real.py", "sum(x * x for x in c))) if isinstance(c, (list, tuple)) and len(c) >= 2 else None", [
        ('    return float(np.sqrt(sum(x * x for x in c[:2]))) if isinstance(c, (list, tuple)) and len(c) >= 2 else None\n',
         '    # 2026-12-15: 全部分量 (含偏航 = 原地转向); 之前只取 c[:2], 转向后松手的交接漏数\n'
         '    return float(np.sqrt(sum(x * x for x in c))) if isinstance(c, (list, tuple)) and len(c) >= 2 else None\n'),
    ]),
    ("session_timeline.py", "全部分量 (含偏航 = 原地转向)", [
        ('    return float(np.hypot(c[0], c[1])) if isinstance(c, (list, tuple)) and len(c) >= 2 else None\n',
         '    return float(np.sqrt(sum(x * x for x in c))) if isinstance(c, (list, tuple)) and len(c) >= 2 else None    # 全部分量 (含偏航 = 原地转向), 2026-12-15\n'),
    ]),
    ("session_trace.py", "cm = float(np.sqrt(sum(x * x for x in c)))", [
        ('        cm = float(np.hypot(c[0], c[1]))\n', '        cm = float(np.sqrt(sum(x * x for x in c)))      # 全部分量 (含偏航 = 原地转向), 2026-12-15\n'),
    ]),
]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ts = datetime.now().strftime("%Y%m%d-%H%M%S")
    for name, guard, pairs in JOBS:
        p = DF / name
        s = p.read_text(encoding="utf-8")
        if guard in s:
            print("已打过, 不重复: %s" % name)
            continue
        for old, _ in pairs:
            assert s.count(old) == 1, "%s 锚点应恰好 1 次 (%.60r), 实际 %d 次 —— 未做任何修改" % (name, old, s.count(old))
        bak = p.with_name(p.name + ".bak-yaw-" + ts)
        shutil.copy2(p, bak)
        for old, new in pairs:
            s = s.replace(old, new)
        p.write_text(s, encoding="utf-8")
        py_compile.compile(str(p), doraise=True)
        t = p.read_text(encoding="utf-8")
        for old, new in pairs:
            assert t.count(new) == 1, "%s 替换后核对失败: %.60r" % (name, new)
        print("已打补丁: %s (备份 %s)" % (name, bak.name))


if __name__ == "__main__":
    main()
