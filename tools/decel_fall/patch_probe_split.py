#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""补丁 (2026-12-14 08:12): loop_probe.gate 支持分片跑 (split) —— 治"增益 ×3.2 + 延迟常数 12"这类重变体把探针 OOM 掉的问题。

为什么: 每个候选评到重变体 (全部 env 倒地、接触点暴增) 时都撞一次显存上限 (r17k_250 / r17m_250 / r17q_250 / r17m_500 / r17q_500
  各至少一次), 队列靠 90 s 后重试硬扛, 每次白耗 3-5 分钟。把一次 576 env 的运行拆成两片 288 env 顺序跑、再按摔的个数相加,
  峰值显存减半, 统计量不变 (仍是每档 48 env)。
改动: gate(split=N): 分 N 片, 每片 n_per//N 个 env, 种子 seed + 1000*i (文件名 capture_gate_<tag>_seed<种子>.json 互不覆盖);
      结果按"摔的个数"相加再换算回百分比 (fell_pct 是 round 到 0.1 的, 用 round(pct*n/100) 还原成整数个)。
      变体参数加 split (重变体 split=2)。已评过的变体沿用 JSON 里的行, 不受影响。
守则 §1。可重复执行。
"""
import py_compile
import shutil
import sys
from datetime import datetime
from pathlib import Path

P = Path(r"E:\duck_work\decel_fall\loop_probe.py")


def main():
    s = P.read_text(encoding="utf-8")
    if "def gate(seed=1, n_per=48, tag=\"lp\", split=1):" in s:
        print("已打过, 不重复")
        return
    bak = P.with_name(P.name + ".bak-split-" + datetime.now().strftime("%Y%m%d-%H%M%S"))
    shutil.copy2(P, bak)

    def rep(old, new, n=1):
        nonlocal s
        assert s.count(old) == n, "锚点应恰好 %d 次: %r (%d)" % (n, old[:50], s.count(old))
        s = s.replace(old, new)

    rep('''def gate(seed=1, n_per=48, tag="lp"):
    cg.OPT.update(jv=JV[0], av=AV[0], gv=GV[0], alpha=None, carry=True, ou_tau=OUTAU[0], prop=0.0)
    cg.V0S = [0.2, 0.3, 0.4, 0.5]
    cg.STAND_ONNX = ONNX[0]
    full = tag + ("_" + STEM[0] if ONNX[0] else "")   # cg.run 原样用传入的 tag 命名: capture_gate_<tag>_seed<N>.json
    cg.run(seed, n_per, full)
    d = json.loads((OUT / ("capture_gate_%s_seed%d.json" % (full, seed))).read_text(encoding="utf-8"))
    cap = [r["fell_pct"] for r in d["results"] if "CAP standslot" in r["name"]]
    boost = [r["fell_pct"] for r in d["results"] if "切stand槽" in r["name"]]
    return cap, boost
''',
        '''def gate(seed=1, n_per=48, tag="lp", split=1):
    """交接链 + 接手包线 (decel_capture_gate.run)。split>1: 分片顺序跑再按摔的个数相加 —— 重变体 (全部 env 倒地,
    接触点暴增) 一次跑完会把 16G 卡挤爆 (2026-12-14 每个候选都撞一次), 拆开峰值显存减半, 统计量不变。"""
    cg.OPT.update(jv=JV[0], av=AV[0], gv=GV[0], alpha=None, carry=True, ou_tau=OUTAU[0], prop=0.0)
    cg.V0S = [0.2, 0.3, 0.4, 0.5]
    cg.STAND_ONNX = ONNX[0]
    full = tag + ("_" + STEM[0] if ONNX[0] else "")   # cg.run 原样用传入的 tag 命名: capture_gate_<tag>_seed<N>.json
    assert n_per % split == 0, (n_per, split)
    sub = n_per // split
    cap_n = boost_n = None
    for part in range(split):
        sd = seed + 1000 * part                      # 各片种子错开, 结果文件互不覆盖
        cg.run(sd, sub, full)
        d = json.loads((OUT / ("capture_gate_%s_seed%d.json" % (full, sd))).read_text(encoding="utf-8"))
        cap_i = [round(r["fell_pct"] * sub / 100) for r in d["results"] if "CAP standslot" in r["name"]]
        boost_i = [round(r["fell_pct"] * sub / 100) for r in d["results"] if "切stand槽" in r["name"]]
        if cap_n is None:
            cap_n, boost_n = cap_i, boost_i
        else:
            assert len(cap_i) == len(cap_n) and len(boost_i) == len(boost_n), "各片结果行数不一致"
            cap_n = [a + b for a, b in zip(cap_n, cap_i)]
            boost_n = [a + b for a, b in zip(boost_n, boost_i)]
    total = sub * split
    cap = [round(100.0 * x / total, 1) for x in cap_n]
    boost = [round(100.0 * x / total, 1) for x in boost_n]
    return cap, boost
''')
    rep('''        cap, boost = gate() if not v.get("co") else ([], [])      # co=True: 只测静站 (交接链留给真正的验收变体)
''',
        '''        cap, boost = gate(split=v.get("split", 1)) if not v.get("co") else ([], [])   # co=True: 只测静站; split=2: 重变体分片防 OOM
''')
    for old_line, new_line in (
            ('("指令延迟常数 12 步", dict(act_lag=(12, 12))),', '("指令延迟常数 12 步", dict(act_lag=(12, 12), split=2)),'),
            ('("舵机 kp ×2.0 + 延迟常数 12", dict(kp=2.0, act_lag=(12, 12))),', '("舵机 kp ×2.0 + 延迟常数 12", dict(kp=2.0, act_lag=(12, 12), split=2)),'),
            ('("舵机 kp ×3.2 + 延迟常数 12", dict(kp=3.2, act_lag=(12, 12))),', '("舵机 kp ×3.2 + 延迟常数 12", dict(kp=3.2, act_lag=(12, 12), split=2)),'),
            ('("速度观测噪声 σ2.5 + 延迟常数 12", dict(jv=2.5, act_lag=(12, 12))),', '("速度观测噪声 σ2.5 + 延迟常数 12", dict(jv=2.5, act_lag=(12, 12), split=2)),')):
        assert s.count(old_line) == 1, (old_line, s.count(old_line))
        s = s.replace(old_line, new_line)
    P.write_text(s, encoding="utf-8")
    py_compile.compile(str(P), doraise=True)
    c = P.read_text(encoding="utf-8")
    assert c.count(", split=2)),") == 4, c.count(", split=2)),")
    for key in ('tag="lp", split=1', "cg.run(sd, sub, full)", 'gate(split=v.get("split", 1))'):
        assert key in c, key
    print("已打补丁: %s (备份 %s)" % (P, bak.name))


if __name__ == "__main__":
    sys.exit(main())
