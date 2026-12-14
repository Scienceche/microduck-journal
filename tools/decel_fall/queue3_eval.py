#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""队列3 (2026-12-14): 自动评测 run17k / run17m 后续存点 —— 串行, 同一时刻只占一个 GPU 探针。

流程(每个存点): 等 model_<N>.pt 落盘且大小稳定 → export_cand.py 导 ONNX → stand_slot_verdict.py probe(11 变体: 7 环路 + 4 噪声维)
              → summarize; 环路主表与噪声表都过门 → replay → getup(两档) → summarize。
先决条件: 队列2 结束(q2_r17m250.log 出现 Q2C_EXIT) 且 标定网格结束(decomp.log 出现 DECOMP_EXIT);
          开头先给在役件补噪声维参照(loop_probe 4 个噪声变体 + summarize)。
守则 §5: 盯的日志路径在 WAIT 里逐个写明; 每步结果写 q3_<stem>.log, 总进度写 q3.log。只读训练目录, 不改训练文件。
"""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

RL = Path(r"E:\duck_work\microduck_rl")
DF = Path(r"E:\duck_work\decel_fall")
VD = DF / "verdicts"
CAND = DF / "cand"
PY = str(RL / ".venv/Scripts/python.exe")
LOGS = RL / "logs" / "rsl_rl" / "microduck_stand"
RUNS = {"r17k": LOGS / "2026-12-14_03-18-34_microduck_stand", "r17m": LOGS / "2026-12-14_03-40-42_microduck_stand"}
DEPLOYED_CKPT = LOGS / "2026-12-01_00-18-11_microduck_stand" / "model_750.pt"
NOISE_VARIANTS = [                                                 # 与 stand_slot_verdict.NOISE_VARIANTS 保持一致
    "速度观测噪声 σ2.5", "速度观测噪声 σ2.5 + 舵机 kp ×1.3", "速度观测噪声 σ2.5 + 舵机 kp ×2.0", "速度观测噪声 σ2.5 + 延迟常数 12",
    "速度观测有色噪声 σ4·τ150ms", "速度观测有色噪声 σ4·τ150ms + 舵机 kp ×1.3",
]
ORDER = [("r17k", 250), ("r17m", 250), ("r17k", 500), ("r17m", 500), ("r17k", 750), ("r17m", 750),
         ("r17k", 1000), ("r17m", 1000), ("r17k", 1250), ("r17m", 1250), ("r17k", 1500), ("r17m", 1500),
         ("r17k", 2000), ("r17m", 2000), ("r17k", 2500), ("r17m", 2500), ("r17k", 3000), ("r17m", 3000)]
ENV = {**os.environ, "PYTHONPATH": r"E:\duck_work\microduck_rl\src;E:\duck_work\bam", "PYTHONUTF8": "1"}
WAIT = [(DF / "q2_r17m250.log", "Q2C_EXIT"), (DF / "decomp.log", "DECOMP_EXIT")]
MASTER = DF / "q3.log"


def log(msg):
    line = "[%s] %s" % (time.strftime("%H:%M:%S"), msg)
    with open(MASTER, "a", encoding="utf-8") as f:
        f.write(line + "\n")
    print(line, flush=True)


def sh(cmd, logf, cwd=DF):
    with open(logf, "a", encoding="utf-8") as f:
        f.write("\n===== %s  $ %s\n" % (time.strftime("%H:%M:%S"), " ".join(str(c) for c in cmd[1:])))
        f.flush()
        r = subprocess.run(cmd, cwd=str(cwd), env=ENV, stdout=f, stderr=subprocess.STDOUT)
    return r.returncode


def gpu_used_mib():
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
                             capture_output=True, text=True, timeout=20).stdout.strip().splitlines()
        return int(out[0])
    except Exception:
        return 0


def gpu_wait():
    while gpu_used_mib() > 13500:          # 16G 卡: 两个训练 + 一个探针约 9-12G; 再高就等
        time.sleep(30)


def verdict_of(stem):
    p = VD / ("verdict_%s.json" % stem)
    return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else {}


def loop_gates(v):
    p, n = v.get("probe") or {}, v.get("probe_noise") or {}
    return bool(p.get("pass")), bool(n.get("pass_"))


def evaluate(stem, onnx, ckpt):
    lg = DF / ("q3_%s.log" % stem)
    gpu_wait()
    if not Path(onnx).is_file():
        rc = sh([PY, str(DF / "export_cand.py"), str(ckpt), str(onnx)], lg)
        if rc or not Path(onnx).is_file():
            log("%s 导出失败 rc=%d" % (stem, rc))
            return
    args = ["--onnx", str(onnx), "--ckpt", str(ckpt)]
    rc = sh([PY, str(DF / "stand_slot_verdict.py"), "probe"] + args, lg)
    sh([PY, str(DF / "stand_slot_verdict.py"), "summarize"] + args, lg)
    v = verdict_of(stem)
    main_ok, noise_ok = loop_gates(v)
    p, n = v.get("probe") or {}, v.get("probe_noise") or {}
    log("%s probe rc=%d | 环路 链摔max %s 接手max %s → %s | 噪声维 链摔max %s 接手max %s 抖动max %s → %s" % (
        stem, rc, p.get("chain_max_pct"), p.get("cap_max_pct"), "过" if main_ok else "未过",
        n.get("chain_max_pct"), n.get("cap_max_pct"), n.get("chatter_max"), "过" if noise_ok else "未过"))
    if not (main_ok and noise_ok):
        log("%s 环路门未全过 → 不跑回放/起身; verdict=%s" % (stem, v.get("verdict")))
        return
    gpu_wait()
    sh([PY, str(DF / "stand_slot_verdict.py"), "replay"] + args, lg)
    gpu_wait()
    sh([PY, str(DF / "stand_slot_verdict.py"), "getup"] + args, lg)
    sh([PY, str(DF / "stand_slot_verdict.py"), "summarize"] + args, lg)
    v = verdict_of(stem)
    log("%s 全流程 verdict=%s | 回放 %s | 起身 %s" % (
        stem, v.get("verdict"), (v.get("replay") or {}).get("fall_decel_pct"),
        {k: (x.get("getup_success_pct"), x.get("stand_end_pct"), x.get("pass_")) for k, x in (v.get("getup") or {}).items()}))


def wait_file(marker_file, text, timeout_s):
    t0 = time.time()
    while True:
        if marker_file.is_file() and text in marker_file.read_text(encoding="utf-8", errors="replace"):
            return True
        if time.time() - t0 > timeout_s:
            return False
        time.sleep(20)


def wait_ckpt(run, it, timeout_s=10 * 3600):
    """存点落盘且大小 60s 不变; 或训练已越过该迭代 200 步以上(文件不会再变)。"""
    p = RUNS[run] / ("model_%d.pt" % it)
    t0, last = time.time(), (-1, -1.0)
    while time.time() - t0 < timeout_s:
        if p.is_file():
            sz, mt = p.stat().st_size, p.stat().st_mtime
            if sz == last[0] and time.time() - mt > 60:
                return p
            last = (sz, mt)
        time.sleep(20)
    return None


def main():
    MASTER.write_text("=== 队列3 启动 %s ===\n" % time.strftime("%Y-%m-%d %H:%M:%S"), encoding="utf-8")
    for f, text in WAIT:
        ok = wait_file(f, text, 9 * 3600)
        log("等待 %s 出现 %s → %s" % (f.name, text, "OK" if ok else "超时"))
    # 在役件补噪声维参照
    gpu_wait()
    lg = DF / "q3_deployed_noise.log"
    # loop_probe 只认第一个位置参数当过滤串 → 4 个变体必须拼成一个逗号分隔参数
    sh([PY, str(DF / "loop_probe.py"), ",".join("=" + v for v in NOISE_VARIANTS)], lg)
    sh([PY, str(DF / "stand_slot_verdict.py"), "summarize", "--ckpt", str(DEPLOYED_CKPT)], lg)
    v = verdict_of("deployed")
    n = v.get("probe_noise") or {}
    log("在役件 噪声维: 链摔max %s 接手max %s 抖动max %s → %s" % (n.get("chain_max_pct"), n.get("cap_max_pct"), n.get("chatter_max"), "过" if n.get("pass_") else "未过"))
    for run, it in ORDER:
        stem = "r17%s_%d" % (run[-1], it)
        v = verdict_of(stem)
        if v.get("probe_noise", {}).get("complete") if v.get("probe_noise") else False:
            log("%s 已有完整噪声维结果, 跳过" % stem)
            continue
        ck = wait_ckpt(run, it)
        if ck is None:
            log("%s 等存点超时, 跳过" % stem)
            continue
        evaluate(stem, CAND / (stem + ".onnx"), ck)
    log("队列3 全部完成")


if __name__ == "__main__":
    main()
