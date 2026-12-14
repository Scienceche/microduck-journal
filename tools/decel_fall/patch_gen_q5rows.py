#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""patch_journal_sec8.py 小修 (2026-12-14 18:32): 让 run17u / run17v 的结果能自动进日志。可重复执行。

① §8.18 (5) 候选横向表: lurch_table.json 里出现、而固定名单里没有的存点 (r17u_* / r17v_*) 追加到表尾。
② §8.20 (6) 加一行"存点结果"表 (q5_table_md, 读 decel_fall/q5_table.json —— 队列 5 的结果), 没有结果时写一句。
守则 §1: 落盘执行; 锚点 assert (新串先看); 备份; py_compile; 回读。反斜杠用 chr(92) 拼。
"""
import py_compile
import shutil
import sys
from datetime import datetime
from pathlib import Path

P = Path(r"E:\duck_work\decel_fall\patch_journal_sec8.py")
BS = chr(92)
A1_OLD = ('    order = [("在役件", "deployed")] + [("r17s_%d" % it, "r17s_%d" % it) for it in (250, 500, 750, 1000, 1250, 1499)] + ' + BS + '\n'
          '            [("r17t_%d" % it, "r17t_%d" % it) for it in (250, 500, 750, 1000, 1250, 1499)] + [("r17n_500", "r17n_500"), ("r17q_750", "r17q_750")]\n')
A1_NEW = A1_OLD + ('    _seen = {s for _l, s in order}      # 2026-12-14 18:32: lurch_table.json 里新出现的存点 (r17u_* / r17v_*, 队列 5) 追加到表尾\n'
                   '    order += [(r_["stem"], r_["stem"]) for r_ in _lurch_rows() if r_["stem"] not in _seen]\n')
A2_OLD = '- 状态：@@RUN_STATUS@@\n'
A2_NEW = ('- 状态：@@RUN_STATUS@@\n'
          '- 存点结果（队列 5 `queue5_eval.py`，每次从 `q5_table.json` 现生成；主指标 = 栽一下 >30°：无额外 / 有色σ4 / 白σ2.5；'
          '环路 = 实测范围内 4 变体链摔 / 接手最大，训练结束后才跑）：\n\n@@Q5_TABLE@@\n')
A3_OLD = 'SEC8 = SEC8.replace("@@RUN_EVIDENCE@@", run_evidence_md("u") + "<br>" + run_evidence_md("v"))\n'
A3_NEW = A3_OLD + 'SEC8 = SEC8.replace("@@Q5_TABLE@@", q5_table_md())\n'
A4_OLD = 'def run_status_md():\n'
A4_NEW = '''def q5_table_md():
    """§8.20 (6): run17u / run17v 存点的评测结果 (decel_fall/queue5_eval.py → q5_table.json)。没有就写一句。"""
    _p = Path(r"E:\\duck_work\\decel_fall\\q5_table.json")
    t = json.loads(_p.read_text(encoding="utf-8")) if _p.is_file() else {}
    if not t:
        return "（队列 5 还没有结果）"
    out = ["| 存点 | 栽一下 >30°：无额外 ｜ 有色σ4 ｜ 白σ2.5 | >45°：无额外 ｜ 有色σ4 ｜ 白σ2.5 | 仿真判摔率：无额外 | 环路 链摔 / 接手 最大（实测范围内 4 变体） | 起身标称 最低 |",
           "|---|---|---|---|---|---|"]
    for stem in sorted(t, key=lambda s: (s.split("_")[0], int(s.split("_")[1]))):
        r_ = t[stem]
        lu = r_.get("lurch") or {}

        def _c(key, _lu=lu):
            return " ｜ ".join(("%.1f%%" % _lu[k][key]) if k in _lu else "—" for k in ("base", "col4", "w25"))
        lp = r_.get("loop")
        g = r_.get("getup_nominal_min")
        out.append("| %s | %s | %s | %s | %s | %s |" % (
            stem, _c("over30_pct"), _c("over45_pct"), ("%.1f%%" % lu["base"]["fell_pct"]) if "base" in lu else "—",
            ("%.1f%% / %.1f%%" % (lp["chain_max"], lp["cap_max"])) if lp else "—（训练结束后跑）", ("%.0f%%" % g) if g is not None else "—（训练结束后跑）"))
    return "\\n".join(out)


''' + A4_OLD
EDITS = [(A1_OLD, A1_NEW), (A2_OLD, A2_NEW), (A3_OLD, A3_NEW), (A4_OLD, A4_NEW)]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    s = P.read_text(encoding="utf-8")
    for old, new in EDITS:                           # 新串都以旧串开头或结尾 → 先看新串
        assert new in s or old in s, old[:50]
    todo = [(o, n) for o, n in EDITS if n not in s]
    if not todo:
        print("已打过, 不重复")
        return
    for old, new in todo:
        assert s.count(old) == 1, (old[:40], s.count(old))
        s = s.replace(old, new)
    assert s.index("def q5_table_md():") < s.index("def run_status_md():")
    bak = P.with_name(P.name + ".bak-q5rows-" + datetime.now().strftime("%Y%m%d-%H%M%S"))
    shutil.copy2(P, bak)
    P.write_text(s, encoding="utf-8")
    py_compile.compile(str(P), doraise=True)
    t = P.read_text(encoding="utf-8")
    for _o, n in EDITS:
        assert t.count(n) == 1, n[:40]
    print("已打补丁: %s (备份 %s; %d 处)" % (P, bak.name, len(todo)))


if __name__ == "__main__":
    main()
