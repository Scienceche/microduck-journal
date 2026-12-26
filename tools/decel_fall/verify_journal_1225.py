#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""自检 (2026-12-25): 不信补丁脚本自己的打印, 独立回读 grep —— 记录 / README / 技能 三处是否落盘、换行符是否保持、有没有带进密钥。
用法: python decel_fall\verify_journal_1225.py   (任意目录)"""
import re
import subprocess
import sys
from pathlib import Path

J = Path(r"E:\c1349\复刻microduck\microduck-journal")
RECORD = J / "docs" / "调试记录-2026-12-25-摇杆没反应-身体姿态闩锁.md"
README = J / "README.md"
SKILL = Path(r"E:\c1349\复刻microduck\.agents\skills\duck-gamepad-doctor\SKILL.md")
BAK = Path(r"E:\duck_work\decel_fall\_journal_bak_1225")
AP = Path(r"E:\duck_work\hotspot\ap.conf")

ok = True


def check(name, cond, detail=""):
    global ok
    ok &= bool(cond)
    print("  [%s] %s %s" % ("PASS" if cond else "FAIL", name, detail))


def rd(p):
    return p.read_bytes().decode("utf-8")


def crlf_stats(text):
    crlf = text.count("\r\n")
    lf_only = text.count("\n") - crlf
    return crlf, lf_only


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    print("== 记录")
    check("记录存在", RECORD.exists())
    t = rd(RECORD)
    check("记录含三节关键内容", all(s in t for s in ["## 一、结论", "## 二、证据链", "## 四、修法", "## 六、本次用的工具"]))
    check("记录行数", 40 <= t.count("\n") <= 120, "行数 %d" % t.count("\n"))
    check("记录 §七 (蓝牙卡死) 已追加且在末尾", t.count("## 七、同晚第二件事") == 1 and t.index("## 七、") > t.index("## 六、") and t.rstrip().endswith("顺便充电）。"))

    print("== README")
    r, b = rd(README), rd(BAK / "README.md")
    c1, l1 = crlf_stats(r)
    c0, l0 = crlf_stats(b)
    check("仍是纯 CRLF (无裸 LF)", l1 == 0, "CRLF %d / 裸 LF %d (补丁前 %d / %d)" % (c1, l1, c0, l0))
    check("只多 1 行 (新增待办项)", c1 - c0 == 1, "多了 %d 行" % (c1 - c0))
    check("标题改到 12-25", r.count("## 当前状态（2026-12-25）") == 1 and r.count("## 待办事项（2026-12-25，每次同步时更新）") == 1)
    check("旧标题不残留", "## 当前状态（2026-12-22）" not in r and "## 待办事项（2026-12-22，每次同步时更新）" not in r)
    check("状态行追加 (恰好 1 处)", r.count("12-25 01:00 追加：查清一种新的") == 1)
    check("待办新项 (恰好 1 处)", r.count("padd 修复：按 Y 退出身体姿态时不解除闩锁") == 1)
    # 逐行对照: 除两处改动外, 其余行与备份完全相同
    rl, bl = r.split("\r\n"), b.split("\r\n")
    added = [i for i, line in enumerate(rl) if line.startswith("- [ ] **padd 修复：按 Y 退出")]
    check("新增行在手柄链路收尾那条之前", len(added) == 1 and rl[added[0] + 1].startswith("- [ ] **手柄链路收尾（12-22 加固后"), "行号 %s" % [i + 1 for i in added])
    check("状态行追加第二件事 (恰好 1 处)", r.count("同晚 00:38 蓝牙芯片卡死（01:00 时的现状）") == 1)
    check("待办 ① 追加 12-25 实测 (恰好 1 处, 在手柄链路收尾那条上)", r.count("12-25 实测（12-25 摇杆没反应记录 §七）") == 1 and len(added) == 1 and "12-25 实测（12-25 摇杆没反应记录 §七）" in rl[added[0] + 1])
    # 逐行对照 (先抠掉新增的那一行, 否则后面全部错位): 其余行与备份逐行相同, 只有 4 行变了
    assert len(added) == 1
    rl_wo = rl[:added[0]] + rl[added[0] + 1:]
    changed = [i for i, (x, y) in enumerate(zip(bl, rl_wo)) if x != y] if len(bl) == len(rl_wo) else None
    check("原有行里只有 4 行变了 (两个标题 + 状态行 + 手柄链路待办①)", changed == [9, 13, 31, 35], "变化行号(1 起) %s" % ([i + 1 for i in changed] if changed is not None else "行数不等"))

    print("== 技能")
    s, sb = rd(SKILL), rd(BAK / "SKILL.md")
    c1, l1 = crlf_stats(s)
    check("仍是纯 LF", c1 == 0 and l1 > 0, "CRLF %d / LF %d (补丁前 %d 行)" % (c1, l1, sb.count("\n")))
    check("标题四种", s.count("## 先分清四种“没反应”") == 1 and "三种“没反应”" not in s)
    check("表格新增闩锁行", s.count("| **身体姿态闩锁卡住**") == 1)
    check("新增 1b 小节", s.count("### 1b. 摇杆不走、按键都好使") == 1 and s.index("### 1b.") < s.index("### 2. 芯片卡死"))
    check("frontmatter 描述更新", s.count("2026-12-25 的身体姿态闩锁") == 1)
    check("frontmatter 仍是三行开头", s.startswith("---\nname: duck-gamepad-doctor\ndescription: ") and s.count("\n---\n") == 1)
    # 原有内容一字不丢: 技能的每一行 (按 LF 切) 要么原样在新文件里, 要么是那 3 行被改写的
    sl = s.split("\n")
    lost = [y for y in sb.split("\n") if y not in sl and not (y.startswith("## 先分清三种") or y.startswith("description:") or y.startswith("| padd 绑错节点"))]
    check("原有内容没丢", not lost, "丢失 %d 行" % len(lost))
    check("技能: 芯片卡死一节追加 12-25 实测变体", s.count("**12-25 实测变体**") == 1 and s.index("**12-25 实测变体**") > s.index("### 2. 芯片卡死") and s.index("**12-25 实测变体**") < s.index("### 3. 配对失败"))

    print("== 密钥")
    pin = "083" + "867"   # 12-26: 字面量会跟着本脚本进仓库 (sync 拷 decel_fall/*.py), 改拼接; 不要写回一个整串
    pins = [l.split(":", 1)[0].strip() for l in subprocess.run(["git", "-C", str(J), "grep", "-l", "-F", "--untracked", pin], capture_output=True, text=True, encoding="utf-8").stdout.splitlines()]
    check("配对 PIN 不在仓库里 (含未跟踪)", not pins, "命中 %s" % pins[:3])
    psk = ""
    for l in rd(AP).splitlines():
        m = re.match(r"^\s*psk=(.*)$", l)
        if m:
            psk = m.group(1).strip().strip('"')
            break
    check("读到热点密码 (不打印)", len(psk) >= 8)
    hits = subprocess.run(["git", "-C", str(J), "grep", "-l", "-F", "--untracked", "-e", psk], capture_output=True, text=True, encoding="utf-8").stdout.splitlines()
    hits += [str(p) for p in (SKILL, RECORD, Path(__file__), Path(r"E:\duck_work\decel_fall\bb_cmd_eff.py")) if psk in rd(p)]
    check("热点密码不在仓库 / 技能 / 本次新文件里", not hits, "命中 %d" % len(hits))
    check("MAC 不进新记录", "99:16:56" not in rd(RECORD) and "99:16:56" not in "\n".join(x for x in rl if "12-25 01:00" in x or "padd 修复" in x))

    print("== git status (journal)")
    print(subprocess.run(["git", "-C", str(J), "status", "--short"], capture_output=True, text=True, encoding="utf-8").stdout.rstrip())
    print("结果: %s" % ("全部通过" if ok else "有 FAIL"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
