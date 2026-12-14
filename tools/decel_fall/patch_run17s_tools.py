#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""补丁 (2026-12-14 09:30): 让 run17s 的两道行为门出现在 日志候选表 里, 并把开环测试的动作幅度也记下来。可重复执行。
  ① patch_journal_sec8.py  cand_table(): 加 r17s 行 + 两列 (真机输入开环翻转 摔/没摔; 交接电池 训练噪声 摔/翻转); noise_table(): 加 r17s 列
  ② handover_openloop_cand.py  结果 JSON 里加 amax (9 帧 |a| 最大 的中位) —— 只看"翻转"会被"输出一个大常数"骗过, 要同时看幅度
  ③ queue4_eval.py  handover_checks() 的开环那行日志带上 amax
用法: python patch_run17s_tools.py   然后 python patch_journal_sec8.py   (队列4 要重启才用到 ③)
守则 §1: 落盘执行; 锚点 assert 恰好 1 次; 备份; py_compile; 打完 grep 复核。
"""
import py_compile
import shutil
import sys
from datetime import datetime
from pathlib import Path

DF = Path(r"E:\duck_work\decel_fall")
STAMP = datetime.now().strftime("%Y%m%d-%H%M%S")


def patch(name, marker, edits, keys):
    p = DF / name
    s = p.read_text(encoding="utf-8")
    if marker in s:
        print("已打过, 不重复:", name)
        return
    for old, new in edits:
        assert s.count(old) == 1, "%s: 锚点应恰好 1 次: %r (%d)" % (name, old[:50], s.count(old))
        s = s.replace(old, new)
    shutil.copy2(p, p.with_name(p.name + ".bak-run17stools-" + STAMP))
    p.write_text(s, encoding="utf-8")
    py_compile.compile(str(p), doraise=True)
    t = p.read_text(encoding="utf-8")
    for k in keys:
        assert k in t, (name, k)
    print("已打补丁: %s (%d 处)" % (name, len(edits)))


J_EDITS = [
    ('''    files += sorted([("r17r", p) for p in VD.glob("verdict_r17r_*.json")], key=lambda t: int(t[1].stem.split("_")[-1]))
''', '''    files += sorted([("r17r", p) for p in VD.glob("verdict_r17r_*.json")], key=lambda t: int(t[1].stem.split("_")[-1]))
    files += sorted([("r17s", p) for p in VD.glob("verdict_r17s_*.json")], key=lambda t: int(t[1].stem.split("_")[-1]))
'''),
    ('''    out = ["| 对象 | 环路变体 | 链摔最大 | 接手摔最大 | 静站抖动最大 | 噪声维 | 噪声·链摔/接手最大 | 回放(减速摔→仿真摔) | 起身 标称 / kp×2+延迟12 | 结论 |",
           "|---|---|---|---|---|---|---|---|---|---|"]
''', '''    out = ["| 对象 | 环路变体 | 链摔最大 | 接手摔最大 | 静站抖动最大 | 噪声维 | 噪声·链摔/接手最大 | 回放(减速摔→仿真摔) | 起身 标称 / kp×2+延迟12 | 真机输入开环翻转（摔 8 次 / 没摔 96 次） | 交接电池·训练噪声 摔 / 翻转 | 结论 |",
           "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
'''),
    ('''        out.append("| %s | %d/7 | %s%% | %s%% | %s | %d/6 | %s%% / %s%% | %s%% | %s / %s | %s |" % (
            tag + ("" if tag == "deployed" else "@" + p.stem.split("_")[-1]), pr.get("n_variants", 0), nz(pr.get("chain_max_pct")), nz(pr.get("cap_max_pct")),
            nz(pr.get("chatter_max")), pn.get("n_variants", 0), nz(pn.get("chain_max_pct")), nz(pn.get("cap_max_pct")),
            nz(rp.get("max_decel_pct")), gu("nominal"), gu("kp2_lag12"), v.get("verdict")))
    return "\\n".join(out)
''', '''        stem = tag if tag == "deployed" else "%s_%s" % (tag, p.stem.split("_")[-1])
        ho_ol, ho_bat = handover_cells(stem)
        out.append("| %s | %d/7 | %s%% | %s%% | %s | %d/6 | %s%% / %s%% | %s%% | %s / %s | %s | %s | %s |" % (
            tag + ("" if tag == "deployed" else "@" + p.stem.split("_")[-1]), pr.get("n_variants", 0), nz(pr.get("chain_max_pct")), nz(pr.get("cap_max_pct")),
            nz(pr.get("chatter_max")), pn.get("n_variants", 0), nz(pn.get("chain_max_pct")), nz(pn.get("cap_max_pct")),
            nz(rp.get("max_decel_pct")), gu("nominal"), gu("kp2_lag12"), ho_ol, ho_bat, v.get("verdict")))
    return "\\n".join(out)


def handover_cells(stem):
    """两道行为门 (2026-12-14, §8.15 (7)): 真机输入开环翻转 (decel_fall/handover_openloop_cand.json) 与交接电池 (训练噪声; verify_handover_reset.py
    VERIFY_HO_ONNX → handover_battery_<存点>_1.0-8.0_1_256.json; 在役件的基线文件名不同)。没跑过的显示 —。"""
    def _load(p):
        try:
            return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else {}
        except Exception:
            return {}
    ol = _load(VD.parent / "handover_openloop_cand.json").get("models") or {}
    m = ol.get(stem) or (ol.get("deployed(在役)") if stem == "deployed" else None)
    try:
        a = "%d/8 · %d/96" % (m["减速摔"]["flip"], m["没摔"]["flip"])
    except Exception:
        a = "—"
    bf = VD.parent / ("verify_handover_reset_1.0-8.0_1_256.json" if stem == "deployed" else "handover_battery_%s_1.0-8.0_1_256.json" % stem)
    b = _load(bf).get("battery_交接态")
    try:
        c = "%s%% / %s%%" % (b["fell_pct"], b["chat_flip_pct"])
    except Exception:
        c = "—"
    return a, c
'''),
    ('''                       ("r17r_750", "三维·从 r17n@500"), ("r17r_1000", "三维·从 r17n@500")):
''', '''                       ("r17r_750", "三维·从 r17n@500"), ("r17r_1000", "三维·从 r17n@500"),
                       ("r17s_250", "交接态重置池·从 r17n@500"), ("r17s_500", "交接态重置池·从 r17n@500"),
                       ("r17s_750", "交接态重置池·从 r17n@500"), ("r17s_1000", "交接态重置池·从 r17n@500"),
                       ("r17s_1250", "交接态重置池·从 r17n@500"), ("r17s_1500", "交接态重置池·从 r17n@500")):
'''),
]

OL_EDITS = [
    ('''a0=med([x["a0"] for x in r if x["cls"] == c]),''',
     '''a0=med([x["a0"] for x in r if x["cls"] == c]), amax=med([x["amax"] for x in r if x["cls"] == c]),'''),
]

Q_EDITS = [
    ('''        log("%s 真机输入开环: 摔的 %d/%d 翻转 (在役件 8/8; 门 ≤1/8 → %s), 抖动中位 摔 %.2f / 没摔 %.2f; 没摔的 %d/%d 翻转" % (
            stem, f["flip"], f["n"], "过" if f["flip"] <= 1 else "未过", f["chat"], n["chat"], n["flip"], n["n"]))
''', '''        log("%s 真机输入开环: 摔的 %d/%d 翻转 (在役件 8/8; 门 ≤1/8 → %s), 抖动中位 摔 %.2f / 没摔 %.2f, 9 帧 |a| 最大中位 摔 %.2f / 没摔 %.2f; 没摔的 %d/%d 翻转" % (
            stem, f["flip"], f["n"], "过" if f["flip"] <= 1 else "未过", f["chat"], n["chat"], f.get("amax", float("nan")),
            n.get("amax", float("nan")), n["flip"], n["n"]))
'''),
]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    patch("patch_journal_sec8.py", "def handover_cells(stem):", J_EDITS,
          ("def handover_cells(stem):", '("r17s", p) for p in VD.glob("verdict_r17s_*.json")', "真机输入开环翻转（摔 8 次 / 没摔 96 次）", "r17s_1500"))
    patch("handover_openloop_cand.py", "amax=med([x[\"amax\"] for x in r if x[\"cls\"] == c])", OL_EDITS, ("amax=med(",))
    patch("queue4_eval.py", '9 帧 |a| 最大中位 摔 %.2f / 没摔 %.2f', Q_EDITS, ('f.get("amax", float("nan"))',))


if __name__ == "__main__":
    main()
