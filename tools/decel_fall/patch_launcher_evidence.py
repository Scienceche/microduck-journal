#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""两个启动器的 docstring 小修 (2026-12-14 18:29): "启动后要 grep 的证据行"原来写的是我自己的转述, 不是日志原行。
守则 §5 要的是日志原行 → 改成 train_run17t.log 里逐字出现过的那两句的写法。只动注释 (docstring), 不动任何逻辑。可重复执行。"""
import py_compile
import shutil
import sys
from datetime import datetime
from pathlib import Path

EDITS = {
    Path(r"E:\duck_work\launch_run17u.py"): [
        ('"[mdp] run17k: kp range=(0.8, 3.0)" / "[mdp] run17m: delay range=(3, 12) steps"',
         '"[mdp] run17k: actuator kp randomization ON (per-env scalar), range=(0.8, 3.0) (kd unchanged)" /\n'
         '  "[mdp] run17m: actuator command-delay randomization ON (per-env constant), range=(3, 12) steps"'),
    ],
    Path(r"E:\duck_work\launch_run17v.py"): [
        ('"[mdp] run17k: kp range=(0.8, 2)" / "[mdp] run17m: delay range=(3, 8) steps"',
         '"[mdp] run17k: actuator kp randomization ON (per-env scalar), range=(0.8, 2.0) (kd unchanged)" /\n'
         '  "[mdp] run17m: actuator command-delay randomization ON (per-env constant), range=(3, 8) steps"'),
    ],
}


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    for p, edits in EDITS.items():
        s = p.read_text(encoding="utf-8")
        assert '"""' in s and s.count('"""') == 2, "docstring 边界变了"
        head, body, tail = s.split('"""')              # head = 两行注释, body = 模块 docstring, tail = 其余代码
        todo = [(o, n) for o, n in edits if o in body]
        for _o, n in edits:
            assert (n in body) or (_o, n) in todo, "%s: 锚点找不到" % p.name
        if not todo:
            print("已打过, 不重复: %s" % p.name)
            continue
        for old, new in todo:
            assert body.count(old) == 1
            body = body.replace(old, new)
        t = '"""'.join((head, body, tail))
        bak = p.with_name(p.name + ".bak-evidence-" + datetime.now().strftime("%Y%m%d-%H%M%S"))
        shutil.copy2(p, bak)
        p.write_text(t, encoding="utf-8")
        py_compile.compile(str(p), doraise=True)
        t2 = p.read_text(encoding="utf-8").split('"""')
        assert t2[0] == head and t2[2] == tail, "只应改 docstring"
        print("已打补丁: %s (备份 %s)" % (p.name, bak.name))


if __name__ == "__main__":
    main()
