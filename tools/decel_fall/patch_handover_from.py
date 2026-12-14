#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""补丁 (2026-12-14 08:18): handover_feats.py 加 --from / --tag —— 为上机"停稳再交"对照做准备。

真机基线: 150 次交接 11 摔 (7.3%), 事件文件名 ev_YYYYMMDD-HHMMSS_mmm_<kind>.json.gz。上机后录的新事件落在同一个 raw/ 目录,
默认会把基线和对照混在一起。加一个按文件名时间过滤的开关, 同一份脚本就能分别出"对照前 / 对照后"两张表 (判据口径不变)。
用法: python handover_feats.py                      # 全部 (行为与打补丁前相同)
      python handover_feats.py --from 20261214-180000 --tag dwell25
守则 §1: 落盘执行; 锚点 assert; 备份; py_compile; 打完 grep 复核。可重复执行。
"""
import py_compile
import shutil
import sys
from datetime import datetime
from pathlib import Path

P = Path(r"E:\duck_work\decel_fall\handover_feats.py")


def main():
    s = P.read_text(encoding="utf-8")
    if '"--from"' in s:
        print("已打过, 不重复")
        return
    bak = P.with_name(P.name + ".bak-from-" + datetime.now().strftime("%Y%m%d-%H%M%S"))
    shutil.copy2(P, bak)

    def rep(old, new):
        nonlocal s
        assert s.count(old) == 1, "锚点应恰好 1 次: %r (%d)" % (old[:50], s.count(old))
        s = s.replace(old, new)

    rep('''def main():
    rows = []
    for p in sorted(RAW.glob("ev_*.json.gz")):
        fs = json.loads''',
        '''def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--from", dest="since", default="", help="只统计文件名时间 >= 该值的事件 (YYYYMMDD-HHMMSS); 上机前后对照用")
    ap.add_argument("--tag", default="", help="输出文件后缀: handover_feats_<tag>.json / .txt (默认不带后缀)")
    args = ap.parse_args()
    rows = []
    n_files = 0
    for p in sorted(RAW.glob("ev_*.json.gz")):
        if args.since and p.name[3:18] < args.since:      # 文件名 ev_YYYYMMDD-HHMMSS_mmm_<kind>.json.gz, 时间按字典序可比
            continue
        n_files += 1
        fs = json.loads''')
    rep('''    out = ["交接 %d 次: 摔 %d / 没摔 %d" % (len(rows), sum(r["cls"] == "摔" for r in rows), sum(r["cls"] == "没摔" for r in rows))]''',
        '''    out = ["事件 %d 个 (自 %s)" % (n_files, args.since or "最早"),
           "交接 %d 次: 摔 %d / 没摔 %d" % (len(rows), sum(r["cls"] == "摔" for r in rows), sum(r["cls"] == "没摔" for r in rows))]''')
    rep('''    Path(r"E:\\duck_work\\decel_fall\\handover_feats.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    Path(r"E:\\duck_work\\decel_fall\\handover_feats.txt").write_text(text, encoding="utf-8")''',
        '''    sfx = ("_" + args.tag) if args.tag else ""
    Path(r"E:\\duck_work\\decel_fall\\handover_feats%s.json" % sfx).write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    Path(r"E:\\duck_work\\decel_fall\\handover_feats%s.txt" % sfx).write_text(text, encoding="utf-8")''')

    P.write_text(s, encoding="utf-8")
    py_compile.compile(str(P), doraise=True)
    c = P.read_text(encoding="utf-8")
    for key in ('"--from"', '"--tag"', "p.name[3:18] < args.since", "n_files += 1", "handover_feats%s.json"):
        assert key in c, key
    print("已打补丁: %s (备份 %s)" % (P, bak.name))


if __name__ == "__main__":
    sys.exit(main())
