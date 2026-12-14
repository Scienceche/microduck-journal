#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""补丁 (2026-12-14 07:40): 队列4 加入 run17r (r17n@500 热启动 + 增益/延迟/噪声 三维随机化), 调整评测顺序。

依据 (调试记录 2026-12-14 §8.9): r17q_250 / r17m_250 / r17k_250 在"速度观测噪声 σ2.5"下都怕噪声 (链摔 45-73%),
  只有 r17n_500 站得住 (0/0%) 但没有增益/延迟裕度 → run17m (对照) 07:35 停 (存点 250-1500 保留), 腾出显存给 run17r。
顺序: r17q 与 r17r 的存点交替优先; r17m 只留 500/750/1000/1250/1500 作对照 (迭代数能否治住怕噪声); run17k 不再等。
注意: 队列进程启动时读一次 ORDER —— 改完必须重启队列才生效。
用法: python patch_queue4_r17r.py <run17r 的日志目录名, 形如 2026-12-14_07-35-12_microduck_stand>
"""
import py_compile
import shutil
import sys
from datetime import datetime
from pathlib import Path

P = Path(r"E:\duck_work\decel_fall\queue4_eval.py")


def main():
    assert len(sys.argv) == 2 and sys.argv[1].endswith("_microduck_stand"), __doc__
    d = sys.argv[1]
    assert (Path(r"E:\duck_work\microduck_rl\logs\rsl_rl\microduck_stand") / d).is_dir(), "run17r 目录不存在: " + d
    s = P.read_text(encoding="utf-8")
    assert '"r17r"' not in s, "已经加过 r17r"
    bak = P.with_name(P.name + ".bak-r17r-" + datetime.now().strftime("%Y%m%d-%H%M%S"))
    shutil.copy2(P, bak)
    old1 = '''    "r17k": LOGS / "2026-12-14_03-18-34_microduck_stand",      # 已停, 只有 250/500/750/1000
}
'''
    new1 = '''    "r17k": LOGS / "2026-12-14_03-18-34_microduck_stand",      # 已停, 只有 250/500/750/1000
    "r17r": LOGS / "%s",   # 07:35 起: r17n@500 热启动 + 增益/延迟/噪声三维随机化 (launch_run17r.py)
}
''' % d
    assert s.count(old1) == 1
    s = s.replace(old1, new1)
    i0 = s.index("ORDER = [")
    i1 = s.index("]\n", i0) + 2
    old2 = s[i0:i1]
    assert old2.startswith("ORDER = [(\"r17q\", 250)") and '("r17k", 1000)]' in old2, old2[:80]
    new2 = '''ORDER = [("r17q", 500), ("r17r", 250), ("r17m", 750), ("r17q", 750), ("r17r", 500), ("r17m", 1000), ("r17q", 1000),
         ("r17r", 750), ("r17q", 1250), ("r17r", 1000), ("r17q", 1500), ("r17r", 1250), ("r17q", 1750), ("r17r", 1500),
         ("r17m", 1250), ("r17m", 1500), ("r17q", 2000), ("r17r", 1750), ("r17q", 2250), ("r17r", 2000), ("r17q", 2500),
         ("r17r", 2250), ("r17q", 2750), ("r17r", 2500), ("r17q", 3000), ("r17r", 2750), ("r17r", 3000)]
'''
    s = s[:i0] + new2 + s[i1:]
    P.write_text(s, encoding="utf-8")
    py_compile.compile(str(P), doraise=True)
    c = P.read_text(encoding="utf-8")
    assert ('"r17r": LOGS / "%s"' % d) in c and c.count('("r17r", 250)') == 1 and '("r17k", 1000)' not in c
    print("已打补丁: %s (备份 %s)" % (P, bak.name))


if __name__ == "__main__":
    main()
