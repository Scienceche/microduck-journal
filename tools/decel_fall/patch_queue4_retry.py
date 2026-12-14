# -*- coding: utf-8 -*-
"""补丁(2026-12-14): queue4_eval.py 加 ① 探针失败重试 ② 多轮扫描。
依据: r17q_250 的探针在第 7 个变体(增益 ×3.2 + 延迟常数 12)CUDA OOM(188MB 分配失败), 噪声维一个没跑, 队列却继续往下走了。
      这一档已连续第三次 OOM(r17k_250 / r17m_250 / r17q_250): 该条件下全部 env 倒地, 接触点暴增, Warp 的接触数组远大于别的变体,
      撞上训练的瞬时峰值就爆。loop_probe 本身能断点续跑(已完成的变体沿用), 所以重试即可续上。"""
from pathlib import Path
import time
p = Path(r"E:\duck_work\decel_fall\queue4_eval.py")
s = p.read_text(encoding="utf-8")
p.with_name(p.name + ".bak-retry-%s" % time.strftime("%Y%m%d-%H%M%S")).write_text(s, encoding="utf-8")

old = '''    rc = sh([PY, str(DF / "stand_slot_verdict.py"), "probe", "--onnx", str(onnx), "--ckpt", str(ckpt)], lg)
    summarize(stem, onnx, ckpt, lg)
    v = verdict_of(stem)
'''
new = '''    rc = 1
    for attempt in range(4):                      # 探针失败(OOM 等)重试: loop_probe 沿用已完成的变体, 从断点续跑
        rc = sh([PY, str(DF / "stand_slot_verdict.py"), "probe", "--onnx", str(onnx), "--ckpt", str(ckpt)], lg)
        v = verdict_of(stem) if False else None
        pj = DF / ("loop_probe_%s.json" % stem)
        done = set()
        if pj.is_file():
            done = {r["name"] for r in json.loads(pj.read_text(encoding="utf-8"))["rows"]}
        need = {"base 训练口径", "舵机 kp ×2.0", "舵机 kp ×3.2", "指令延迟常数 12 步", "舵机 kp ×2.0 + 延迟常数 12",
                "舵机 kp ×3.2 + 延迟常数 12", "执行器延迟 6-12 步"} | set(NOISE_VARIANTS)
        if rc == 0 and need <= done:
            break
        log("%s 探针未完成(rc=%d, 已有 %d/13 变体), 第 %d 次重试前等 90s" % (stem, rc, len(done & need), attempt + 1))
        time.sleep(90)
    summarize(stem, onnx, ckpt, lg)
    v = verdict_of(stem)
'''
assert s.count(old) == 1
s = s.replace(old, new)

old = '''    for run, it in ORDER:
        stem = "%s_%d" % (run.replace("r17", "r17"), it)
        if noise_done(stem) and verdict_of(stem).get("probe", {}).get("complete"):
            log("%s 已有完整结果, 跳过" % stem)
            continue
        ck = wait_ckpt(run, it)
        if ck is None:
            log("%s 等存点超时, 跳过" % stem)
            continue
        evaluate(stem, run, it)
    log("队列4 全部完成")
'''
new = '''    for npass in range(6):                        # 多轮扫描: 上一轮没评完(探针中途失败/存点当时还没出)的, 下一轮补
        pending = 0
        for run, it in ORDER:
            stem = "r17%s_%d" % (run[-1], it)
            if noise_done(stem) and verdict_of(stem).get("probe", {}).get("complete"):
                continue
            ck = RUNS[run] / ("model_%d.pt" % it)
            if not ck.is_file():
                pending += 1
                continue
            # 存点刚写出时大小还会变: 等到 60s 不变
            last = (-1, -1.0)
            for _ in range(30):
                sz, mt = ck.stat().st_size, ck.stat().st_mtime
                if sz == last[0] and time.time() - mt > 60:
                    break
                last = (sz, mt)
                time.sleep(5)
            evaluate(stem, run, it)
        if pending == 0:
            break
        log("第 %d 轮结束, 还有 %d 个存点没出; 5 分钟后下一轮" % (npass + 1, pending))
        time.sleep(300)
    log("队列4 全部完成")
'''
assert s.count(old) == 1
s = s.replace(old, new)
p.write_text(s, encoding="utf-8")
print("patched")
