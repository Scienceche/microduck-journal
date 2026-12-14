#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""队列4 补丁 (2026-12-14 09:25): 加入 run17s (交接态重置池那条线) + 每个候选都跑"真机输入开环翻转"和"交接电池"。可重复执行。
用法: python patch_queue4_run17s.py <run17s 的日志目录名, 如 2026-12-14_09-21-xx_microduck_stand>

改动 (queue4_eval.py):
  ① RUNS 加 "r17s";
  ② ORDER: run17s 的 250/500/750/1000/1250/1500 排最前; run17q (停在 1233 迭代) / run17r (停在 831 迭代, 09:05 停) 只留盘上已有的存点
     (r17q_750 / r17q_1000 / r17r_500 / r17r_750), 不再等不会出现的存点; run17m 对照线的存点仍排最后;
  ③ evaluate(): 导出 ONNX 之后先跑 handover_checks(): handover_openloop_cand.py (真机 8 次摔的交接输入上翻转几次; CPU)
     + verify_handover_reset.py VERIFY_HO_ONNX (从交接态出发 1.5 s 的摔率 / 翻转率, 三种噪声各一遍; 约 2 GB 显存) —— 结果写 q4.log;
  ④ 截止时间改成"启动后 11 小时" (原来写死到 17:00)。
守则 §1: 落盘执行; 锚点 assert 恰好 1 次; 备份; py_compile; 打完 grep 复核。
"""
import py_compile
import shutil
import sys
from datetime import datetime
from pathlib import Path

P = Path(r"E:\duck_work\decel_fall\queue4_eval.py")

RUNS_OLD = '''    "r17r": LOGS / "2026-12-14_07-35-14_microduck_stand",   # 07:35 起: r17n@500 热启动 + 增益/延迟/噪声三维随机化 (launch_run17r.py)
}
'''
RUNS_NEW = '''    "r17r": LOGS / "2026-12-14_07-35-14_microduck_stand",   # 07:35 起: r17n@500 热启动 + 增益/延迟/噪声三维随机化 (launch_run17r.py); 09:05 停在 831 迭代
    "r17s": LOGS / "%s",   # run17s (launch_run17s.py): r17n@500 热启动 + 交接态重置池 + 动作变化率惩罚固定
}
'''
ORDER_OLD = '''ORDER = [("r17q", 500), ("r17r", 250), ("r17q", 750), ("r17r", 500), ("r17q", 1000), ("r17r", 750), ("r17q", 1250),
         ("r17r", 1000), ("r17q", 1500), ("r17r", 1250), ("r17q", 1750), ("r17r", 1500), ("r17q", 2000), ("r17r", 1750),
         ("r17q", 2250), ("r17r", 2000), ("r17q", 2500), ("r17r", 2250), ("r17q", 2750), ("r17r", 2500), ("r17q", 3000),
         ("r17r", 2750), ("r17r", 3000), ("r17m", 750), ("r17m", 1000), ("r17m", 1250), ("r17m", 1500)]
'''
ORDER_NEW = '''# 2026-12-14 09:25 调整: run17s (交接态重置池, 主线) 排最前; run17q 停在 1233 迭代、run17r 停在 831 迭代 → 只留盘上有的存点。
ORDER = [("r17s", 250), ("r17s", 500), ("r17s", 750), ("r17s", 1000), ("r17s", 1250), ("r17s", 1500),
         ("r17q", 750), ("r17r", 500), ("r17q", 1000), ("r17r", 750), ("r17m", 750), ("r17m", 1000), ("r17m", 1250), ("r17m", 1500)]
'''

CHECKS = '''

# ---- run17s 的两道行为门 (2026-12-14 09:25): 每个候选都跑, 结果写 q4.log ----
#   真机输入开环: decel_fall/handover_openloop_cand.py —— 8 次真机摔的交接输入上翻转几次 (在役件 8/8; 门 ≤ 1/8)
#   交接电池:     decel_fall/verify_handover_reset.py VERIFY_HO_ONNX —— 256 env 从交接态出发 1.5 s 的摔率 / 翻转率, 三种噪声各一遍
BASELINE = {"训练噪声": "13.3/61.3/0.56", "有色σ4": "8.2/55.1/0.52", "无额外噪声": "2.0/47.7/0.49"}   # 在役件: 摔% / 翻转% / 抖动中位


def handover_checks(stem, onnx, lg):
    rc = sh([PY, str(DF / "handover_openloop_cand.py")], lg)
    try:
        j = json.loads((DF / "handover_openloop_cand.json").read_text(encoding="utf-8"))
        f, n = j["models"][stem]["减速摔"], j["models"][stem]["没摔"]
        log("%s 真机输入开环: 摔的 %d/%d 翻转 (在役件 8/8; 门 ≤1/8 → %s), 抖动中位 摔 %.2f / 没摔 %.2f; 没摔的 %d/%d 翻转" % (
            stem, f["flip"], f["n"], "过" if f["flip"] <= 1 else "未过", f["chat"], n["chat"], n["flip"], n["n"]))
    except Exception as e:
        log("%s 真机输入开环: 读结果失败 %r (rc=%d)" % (stem, e, rc))
    for jv, tag in (("1.0,8.0,0.005,0.25", "训练噪声"), ("4.0,4.0,0.15,0.15", "有色σ4"), ("", "无额外噪声")):
        gpu_wait(stem)
        jt = "-".join(jv.split(",")[:2]) if jv else "base"
        env2 = {**ENV, "VERIFY_HO_PROB": "1.0", "VERIFY_HO_N": "256", "VERIFY_HO_JV": jv, "VERIFY_HO_ONNX": str(onnx)}
        with open(lg, "a", encoding="utf-8") as f:
            f.write("\\n===== 交接电池 %s\\n" % tag)
            f.flush()
            r = subprocess.run([PY, str(DF / "verify_handover_reset.py")], cwd=str(DF), env=env2, stdout=f, stderr=subprocess.STDOUT)
        try:
            b = json.loads((DF / ("handover_battery_%s_%s_1_256.json" % (stem, jt))).read_text(encoding="utf-8"))["battery_交接态"]
            log("%s 交接电池[%s]: 摔 %.1f%% 翻转 %.1f%% 抖动中位 %.3f 最大倾角中位 %.1f° (在役件 摔/翻转/抖动 %s)" % (
                stem, tag, b["fell_pct"], b["chat_flip_pct"], b["chat_p50"], b["max_tilt_p50"], BASELINE[tag]))
        except Exception as e:
            log("%s 交接电池[%s]: 读结果失败 %r (rc=%s)" % (stem, tag, e, r.returncode))
'''

EVAL_OLD = '''        if rc or not Path(onnx).is_file():
            log("%s 导出失败 rc=%d" % (stem, rc))
            return
'''
EVAL_NEW = EVAL_OLD + '''    handover_checks(stem, onnx, lg)
'''
DEAD_OLD = '''    DEADLINE = time.time() + 11 * 3600             # 到 17:00 左右为止; 训练预计 13:00 跑完
'''
DEAD_NEW = '''    DEADLINE = time.time() + 14 * 3600             # 启动后 14 小时为止 (2026-12-14 09:25: run17s 约 2-3 h, 之后队列把能评的评完)
'''
HEAD_OLD = '''进度 q4.log; 每存点 q4_<存点>.log。只读训练目录。
"""
'''
HEAD_NEW = '''进度 q4.log; 每存点 q4_<存点>.log。只读训练目录。
2026-12-14 09:25 (patch_queue4_run17s.py): 加 run17s (交接态重置池那条线, 排最前); 每个候选先过两道行为门 —— 真机输入开环翻转
(handover_openloop_cand.py) 和交接电池 (verify_handover_reset.py VERIFY_HO_ONNX, 三种噪声); run17q / run17r 已停, 只留盘上有的存点。
"""
'''


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    assert len(sys.argv) == 2 and "microduck_stand" in sys.argv[1], "用法: patch_queue4_run17s.py <run17s 日志目录名>"
    s = P.read_text(encoding="utf-8")
    if "handover_checks" in s:
        print("已打过, 不重复")
        return
    edits = [(RUNS_OLD, RUNS_NEW % sys.argv[1]), (ORDER_OLD, ORDER_NEW),
             ("\n\ndef evaluate(stem, run, it):", CHECKS + "\n\ndef evaluate(stem, run, it):"),
             (EVAL_OLD, EVAL_NEW), (DEAD_OLD, DEAD_NEW), (HEAD_OLD, HEAD_NEW)]
    for old, new in edits:
        assert s.count(old) == 1, "锚点应恰好 1 次: %r (%d)" % (old[:50], s.count(old))
        s = s.replace(old, new)
    bak = P.with_name(P.name + ".bak-run17s-" + datetime.now().strftime("%Y%m%d-%H%M%S"))
    shutil.copy2(P, bak)
    P.write_text(s, encoding="utf-8")
    py_compile.compile(str(P), doraise=True)
    t = P.read_text(encoding="utf-8")
    for k in ('"r17s": LOGS / "%s"' % sys.argv[1] if False else '"r17s": LOGS / ', '("r17s", 250)', "def handover_checks(", "handover_checks(stem, onnx, lg)",
              'f.write("\\n===== 交接电池 %s\\n" % tag)', "handover_battery_%s_%s_1_256.json", "time.time() + 14 * 3600"):
        assert k in t, k
    # 调用处恰好 1 次 (函数定义行 "def handover_checks(stem, onnx, lg):" 也含这个子串, 所以带上缩进和换行来数)
    assert t.count("\n    handover_checks(stem, onnx, lg)\n") == 1, t.count("handover_checks(stem, onnx, lg)")
    print("已打补丁: %s (备份 %s)" % (P, bak.name))


if __name__ == "__main__":
    main()
