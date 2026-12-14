#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""修复 patch_run17u_env.py 的一个错误 (2026-12-14 18:08): 它不满足"可重复执行" —— 第二次运行时把三处插入又插了一遍。

怎么错的: 三处的写法都是"新串 = 旧串 + 插入", 所以打完之后旧串仍然在文件里; 我的"是否已打过"只看了"旧串在不在" → 判成没打过。
  第一次 18:07:35 正常; 第二次 18:07:36 (我按惯例验证可重复性) 又插了一遍 → mdp.py 里清标记两份、handover_lurch 定义两份、
  env cfg 里终止条件块两份 (第二份覆盖第一份, 行为不变; 评测环境不设那个变量, 所以对在跑的任务没有影响)。第二次自己的回读断言拦住了 (count == 2)。
  另: 第二次运行给 env cfg 做备份时文件名与第一次的同秒 → 把"原始版本"的备份覆盖成了"打过一次"的版本 (mdp.py 的原始备份 180735 还在)。
这个脚本: 把"插入 + 插入"还原成"插入"(逐处断言恰好一份), 再修 patch_run17u_env.py 本身: 先看"新串在不在"再决定。可重复执行。
训练仓库里这两个文件相对 git HEAD 还有以前会话没提交的改动, 不能用 git checkout 还原, 只能按文本还原。
"""
import py_compile
import shutil
import sys
from datetime import datetime
from pathlib import Path

DF = Path(r"E:\duck_work\decel_fall")
sys.path.insert(0, str(DF))
import patch_run17u_env as pe  # noqa: E402  (只取锚点常量, main 不会跑)

JOBS = [
    (pe.MDP, pe.A1_OLD, pe.A1_NEW, "清交接标记"),
    (pe.MDP, pe.A2_OLD, pe.A2_NEW, "handover_lurch 定义"),
    (pe.CFG, pe.A3_OLD, pe.A3_NEW, "终止条件开关"),
]
P_OLD = ("    for old, new in edits:\n"
         "        assert (old in s) or (new in s), \"%s: 锚点找不到: %r\" % (p.name, old[:60])\n"
         "    todo = [(o, n) for o, n in edits if o in s]\n")
P_NEW = ("    for old, new in edits:\n"
         "        # 2026-12-14 18:08: 新串 = 旧串 + 插入, 所以打完之后旧串仍在; 必须先看新串 —— 只看旧串会把它判成没打过 (已发生: 第二次运行重复插入)\n"
         "        if new in s:\n"
         "            continue\n"
         "        assert old in s, \"%s: 锚点找不到: %r\" % (p.name, old[:60])\n"
         "    todo = [(o, n) for o, n in edits if n not in s and o in s]\n")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    for p, old, new, label in JOBS:
        if new.startswith(old):                  # ① ③: 新串 = 旧串 + 插入
            ins = new[len(old):]
        else:                                    # ②: 新串 = 插入 + 旧串 (新函数插在旧函数之前)
            assert new.endswith(old), label
            ins = new[:len(new) - len(old)]
        assert ins and old not in ins
        s = p.read_text(encoding="utf-8")
        n2 = s.count(ins + ins)
        assert n2 <= 1, (p.name, label, "两份连着的插入应至多一处", n2)
        if n2 == 1:
            assert s.count(ins) == 2, (p.name, label, "插入应恰好两份", s.count(ins))
            bak = p.with_name(p.name + ".bak-run17u-dedupe-" + datetime.now().strftime("%Y%m%d-%H%M%S"))
            shutil.copy2(p, bak)
            s = s.replace(ins + ins, ins)
            p.write_text(s, encoding="utf-8")
            py_compile.compile(str(p), doraise=True)
            print("%s: %s 去重 (备份 %s)" % (p.name, label, bak.name))
        assert p.read_text(encoding="utf-8").count(ins) == 1, (p.name, label, p.read_text(encoding="utf-8").count(ins))
    # 修 patch_run17u_env.py 自身
    pp = DF / "patch_run17u_env.py"
    s = pp.read_text(encoding="utf-8")
    if P_OLD in s:
        assert s.count(P_OLD) == 1
        pp.write_text(s.replace(P_OLD, P_NEW), encoding="utf-8")
        py_compile.compile(str(pp), doraise=True)
        print("patch_run17u_env.py: 可重复执行的判断已修")
    else:
        assert P_NEW in s, "patch_run17u_env.py 里找不到那段判断"
        print("patch_run17u_env.py: 已修过")
    m, c = pe.MDP.read_text(encoding="utf-8"), pe.CFG.read_text(encoding="utf-8")
    print("回读: mdp.py  handover_lurch 定义 %d 处, 清标记 %d 处; env cfg  终止条件 %d 处" % (
        m.count("def handover_lurch("), m.count('_st0["mask"][env_ids] = False'), c.count('cfg.terminations["handover_lurch"]')))


if __name__ == "__main__":
    main()
