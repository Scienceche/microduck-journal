#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""队列4 (2026-12-14 06:10 起, 取代队列3): 自动评测 run17m / run17q 各存点 + 补齐参照件的噪声维。串行, 同一时刻只占一个探针。

与队列3 的差别:
  - run17k 已停(1128 迭代; 其 250 存点在噪声维上链摔 62-73%, 在役件 0%), 不再等它的后续存点;
  - 新增 run17q(增益 + 延迟 + 速度观测噪声 三维随机化, 06:08 起);
  - 顺序按"存点出现的时间"排, 等不到就跳过(超时 3h), 不会卡死;
  - 每个存点评完顺手刷新日志第八节的候选表(patch_journal_sec8.py, 可重复执行)。
先做的参照: 在役件噪声维补齐(队列3 首步只跑了 1/6)、r17n_500(只做噪声随机化的那一训)噪声维补齐。
进度 q4.log; 每存点 q4_<存点>.log。只读训练目录。
2026-12-14 09:25 (patch_queue4_run17s.py): 加 run17s (交接态重置池那条线, 排最前); 每个候选先过两道行为门 —— 真机输入开环翻转
(handover_openloop_cand.py) 和交接电池 (verify_handover_reset.py VERIFY_HO_ONNX, 三种噪声); run17q / run17r 已停, 只留盘上有的存点。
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
RUNS = {
    "r17m": LOGS / "2026-12-14_03-40-42_microduck_stand",
    "r17q": LOGS / "2026-12-14_06-08-19_microduck_stand",
    "r17k": LOGS / "2026-12-14_03-18-34_microduck_stand",      # 已停, 只有 250/500/750/1000
    "r17r": LOGS / "2026-12-14_07-35-14_microduck_stand",   # 07:35 起: r17n@500 热启动 + 增益/延迟/噪声三维随机化 (launch_run17r.py); 09:05 停在 831 迭代
    "r17s": LOGS / "2026-12-14_09-20-28_microduck_stand",   # run17s (launch_run17s.py): r17n@500 热启动 + 交接态重置池 + 动作变化率惩罚固定
    # run17t (launch_run17t.py, 2026-12-14 11:08): r17q_750 热启动 + 交接态重置池 + 增益/延迟/噪声随机化 (调试记录 §8.17 (6))。
    # 目录名点火后写在 run17t_dir.txt; 没点火时指向一个不存在的目录 —— 下面所有判断都靠 is_dir()。
    "r17t": ((LOGS / (RL.parent / "run17t_dir.txt").read_text(encoding="utf-8").strip()) if (RL.parent / "run17t_dir.txt").is_file()
             else LOGS / "__run17t_not_started__"),
}
DEPLOYED_CKPT = LOGS / "2026-12-01_00-18-11_microduck_stand" / "model_750.pt"
NOISE_VARIANTS = [                                                 # 与 stand_slot_verdict.NOISE_VARIANTS 保持一致
    "速度观测噪声 σ2.5", "速度观测噪声 σ2.5 + 舵机 kp ×1.3", "速度观测噪声 σ2.5 + 舵机 kp ×2.0", "速度观测噪声 σ2.5 + 延迟常数 12",
    "速度观测有色噪声 σ4·τ150ms", "速度观测有色噪声 σ4·τ150ms + 舵机 kp ×1.3",
]
# (run, 迭代) —— 按出现时间排。2026-12-14 07:50 调整: r17m_500 在噪声维比 r17m_250 更差 (σ2.5 链摔 58/56% vs 48/52%)
# → "只做增益/延迟"这一类不会靠迭代数自己变得不怕噪声, 对照线的后续存点降到最低优先 (放最后)。
# 2026-12-14 09:25 调整: run17s (交接态重置池, 主线) 排最前; run17q 停在 1233 迭代、run17r 停在 831 迭代 → 只留盘上有的存点。
# 2026-12-14 10:25: 环路探针的指令延迟覆盖曾泄漏给同一进程里后面的变体 (patch_loop_probe_leak.py), 所有候选的噪声维行已作废
# (invalidate_noise_rows.py) —— 这里把队列3 评过的旧存点也排进来补测噪声维; run17m 750–1500 从没评过, 不再排 (整跑 13 变体太占卡)。
# 2026-12-14 11:08: run17t 的存点排在 run17s 之后、旧存点之前; 没点火时不排 (否则队列会一直等它)。
# 2026-12-14 12:25: 训练跑满 1500 迭代时最后的存点名是 model_1499.pt (迭代号 0..1499; run16 跑满时是 model_1199.pt), 所以这里到 1499 为止。
ORDER = [("r17s", 250), ("r17s", 500), ("r17s", 750), ("r17s", 1000), ("r17s", 1250), ("r17s", 1499)] + \
    ([("r17t", it) for it in (250, 500, 750, 1000, 1250, 1499)] if RUNS["r17t"].is_dir() else []) + [
         ("r17q", 750), ("r17r", 500),
         ("r17k", 250), ("r17m", 250), ("r17m", 500), ("r17q", 250), ("r17q", 500), ("r17r", 250),
         ("r17q", 1000), ("r17r", 750)]
ENV = {**os.environ, "PYTHONPATH": r"E:\duck_work\microduck_rl\src;E:\duck_work\bam", "PYTHONUTF8": "1"}
PRE_TRIES = 2         # run17s 存点插队重试上限 (2026-12-14 09:56)
MASTER = DF / "q4.log"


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


def gpu_wait(tag=""):
    t0 = time.time()
    while gpu_used_mib() > 12500:          # 16G 卡: 两个训练约 6G + 一个探针 2-4G; 已发生 15.5G 时挤爆 → 阈值收紧到 12.5G
        if time.time() - t0 > 3600:
            log("等显存超 1h(%.0f MiB), %s 继续执行" % (gpu_used_mib(), tag))
            break
        time.sleep(30)


def verdict_of(stem):
    p = VD / ("verdict_%s.json" % stem)
    return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else {}


def gates(v):
    p, n = v.get("probe") or {}, v.get("probe_noise") or {}
    return bool(p.get("pass")), bool(n.get("pass_white"))      # 噪声维按真机口径(白噪声 4 变体)过门; 有色 2 变体是余量, 写进结论


def summarize(stem, onnx, ckpt, lg):
    sh([PY, str(DF / "stand_slot_verdict.py"), "summarize", "--onnx", str(onnx), "--ckpt", str(ckpt)], lg)
    sh([PY, str(DF / "patch_journal_sec8.py")], lg)                 # 刷新日志第八节候选表(可重复执行)


# ---- run17s 的两道行为门 (2026-12-14 09:25): 每个候选都跑, 结果写 q4.log ----
#   真机输入开环: decel_fall/handover_openloop_cand.py —— 8 次真机摔的交接输入上翻转几次 (在役件 8/8; 门 ≤ 1/8)
#   交接电池:     decel_fall/verify_handover_reset.py VERIFY_HO_ONNX —— 256 env 从交接态出发 1.5 s 的摔率 / 翻转率, 三种噪声各一遍
BASELINE = {"训练噪声": "13.3/61.3/0.56", "有色σ4": "8.2/55.1/0.52", "无额外噪声": "2.0/47.7/0.49"}   # 在役件: 摔% / 翻转% / 抖动中位


def handover_checks(stem, onnx, lg):
    rc = sh([PY, str(DF / "handover_openloop_cand.py")], lg)
    try:
        j = json.loads((DF / "handover_openloop_cand.json").read_text(encoding="utf-8"))
        f, n = j["models"][stem]["减速摔"], j["models"][stem]["没摔"]
        log("%s 真机输入开环: 摔的 %d/%d 翻转 (在役件 8/8; 门 ≤1/8 → %s), 抖动中位 摔 %.2f / 没摔 %.2f, 9 帧 |a| 最大中位 摔 %.2f / 没摔 %.2f; 没摔的 %d/%d 翻转" % (
            stem, f["flip"], f["n"], "过" if f["flip"] <= 1 else "未过", f["chat"], n["chat"], f.get("amax", float("nan")),
            n.get("amax", float("nan")), n["flip"], n["n"]))
    except Exception as e:
        log("%s 真机输入开环: 读结果失败 %r (rc=%d)" % (stem, e, rc))
    for jv, tag in (("1.0,8.0,0.005,0.25", "训练噪声"), ("4.0,4.0,0.15,0.15", "有色σ4"), ("", "无额外噪声")):
        gpu_wait(stem)
        jt = "-".join(jv.split(",")[:2]) if jv else "base"
        env2 = {**ENV, "VERIFY_HO_PROB": "1.0", "VERIFY_HO_N": "256", "VERIFY_HO_JV": jv, "VERIFY_HO_ONNX": str(onnx)}
        with open(lg, "a", encoding="utf-8") as f:
            f.write("\n===== 交接电池 %s\n" % tag)
            f.flush()
            r = subprocess.run([PY, str(DF / "verify_handover_reset.py")], cwd=str(DF), env=env2, stdout=f, stderr=subprocess.STDOUT)
        try:
            b = json.loads((DF / ("handover_battery_%s_%s_1_256.json" % (stem, jt))).read_text(encoding="utf-8"))["battery_交接态"]
            log("%s 交接电池[%s]: 摔 %.1f%% 翻转 %.1f%% 抖动中位 %.3f 最大倾角中位 %.1f° (在役件 摔/翻转/抖动 %s)" % (
                stem, tag, b["fell_pct"], b["chat_flip_pct"], b["chat_p50"], b["max_tilt_p50"], BASELINE[tag]))
        except Exception as e:
            log("%s 交接电池[%s]: 读结果失败 %r (rc=%s)" % (stem, tag, e, r.returncode))


def evaluate(stem, run, it):
    ckpt = RUNS[run] / ("model_%d.pt" % it)
    onnx = CAND / (stem + ".onnx")
    lg = DF / ("q4_%s.log" % stem)
    gpu_wait(stem)
    if not Path(onnx).is_file():
        rc = sh([PY, str(DF / "export_cand.py"), str(ckpt), str(onnx)], lg)
        if rc or not Path(onnx).is_file():
            log("%s 导出失败 rc=%d" % (stem, rc))
            return
    handover_checks(stem, onnx, lg)
    rc = 1
    for attempt in range(4):                      # 探针失败(OOM 等)重试: loop_probe 沿用已完成的变体, 从断点续跑
        rc = sh([PY, str(DF / "stand_slot_verdict.py"), "probe", "--onnx", str(onnx), "--ckpt", str(ckpt)], lg)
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
    main_ok, noise_ok = gates(v)
    p, n = v.get("probe") or {}, v.get("probe_noise") or {}

    def mx(rows, key):
        xs = [max(r[key]) for r in (rows or {}).values()]
        return max(xs) if xs else None
    wn = {k: r for k, r in (n.get("rows") or {}).items() if "有色" not in k}
    log("%s probe rc=%d | 环路 %d/7 链摔max %s 接手max %s → %s | 噪声维 %d/6 白噪声(真机口径) 链摔max %s 接手max %s → %s | 全 6 变体 链摔max %s 接手max %s 抖动max %s" % (
        stem, rc, p.get("n_variants", 0), mx(p.get("rows"), "chain_fell"), mx(p.get("rows"), "cap_fell"), "过" if main_ok else "未过",
        n.get("n_variants", 0), mx(wn, "chain_fell"), mx(wn, "cap_fell"), "过" if noise_ok else "未过",
        mx(n.get("rows"), "chain_fell"), mx(n.get("rows"), "cap_fell"), n.get("chatter_max")))
    if stem.startswith(("r17s", "r17t")):
        # 2026-12-14 10:26: stand 槽的本职是起身 —— run17s 的存点不管环路门过没过都量起身两档
        gpu_wait(stem)
        # 2026-12-14 11:19: 只量标称档 (一档 13 分钟); kp×2 + 延迟 12 步那一档超出真机范围、在役件自己也只有 0–8%, 留给入围存点手工量
        sh([PY, str(DF / "stand_slot_verdict.py"), "getup", "--cond", "nominal", "--onnx", str(onnx), "--ckpt", str(ckpt)], lg)
        summarize(stem, onnx, ckpt, lg)
        v = verdict_of(stem)
        log("%s 起身 (标称档, 不等环路门): %s" % (
            stem, {k: (x.get("getup_success_pct"), x.get("stand_end_pct"), x.get("pass_")) for k, x in (v.get("getup") or {}).items()}))
    if not (main_ok and noise_ok):
        log("%s 环路门未全过 → 不跑回放/起身; verdict=%s" % (stem, v.get("verdict")))
        return
    gpu_wait(stem)
    sh([PY, str(DF / "stand_slot_verdict.py"), "replay", "--onnx", str(onnx), "--ckpt", str(ckpt)], lg)
    gpu_wait(stem)
    sh([PY, str(DF / "stand_slot_verdict.py"), "getup", "--onnx", str(onnx), "--ckpt", str(ckpt)], lg)
    summarize(stem, onnx, ckpt, lg)
    v = verdict_of(stem)
    log("%s 全流程 verdict=%s | 回放 %s | 起身 %s" % (
        stem, v.get("verdict"), (v.get("replay") or {}).get("fall_decel_pct"),
        {k: (x.get("getup_success_pct"), x.get("stand_end_pct"), x.get("pass_")) for k, x in (v.get("getup") or {}).items()}))


def wait_stable(ck):
    """存点刚写出时大小还会变: 等到 60 s 不变 (最多等 150 s)。"""
    last = (-1, -1.0)
    for _ in range(30):
        if not ck.is_file():
            return
        sz, mt = ck.stat().st_size, ck.stat().st_mtime
        if sz == last[0] and time.time() - mt > 60:
            return
        last = (sz, mt)
        time.sleep(5)


PRE_TRIED = {}        # 本次进程里各 run17s 存点插队重试的次数 (上限 PRE_TRIES): 探针一直评不完时不能把队列卡死


def pending_r17s():
    """盘上已有、还没评完的 run17s / run17t 存点里最早的一个 (run17s 优先); 没有就 None。返回 (存点名, 迭代, run)。
    2026-12-14 09:55: run17s 是主线, 主循环每一步都先看它 —— 否则落在两轮之间的存点要等好几个小时才轮到。
    2026-12-14 11:08: run17t (调试记录 §8.17 (6)) 同样插队。"""
    for run in ("r17s", "r17t"):
        if not RUNS[run].is_dir():
            continue
        for it in (250, 500, 750, 1000, 1250, 1499):
            stem = "%s_%d" % (run, it)
            if noise_done(stem) and verdict_of(stem).get("probe", {}).get("complete"):
                continue
            if (RUNS[run] / ("model_%d.pt" % it)).is_file():
                return stem, it, run
    return None


def wait_ckpt(run, it, timeout_s=3 * 3600):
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


def noise_done(stem):
    v = verdict_of(stem)
    n = v.get("probe_noise")
    return bool(n and n.get("complete"))


def main():
    log("=== 队列4 (重)启动 %s ===" % time.strftime("%Y-%m-%d %H:%M:%S"))   # 2026-12-14 09:33: 改成追加 (原来是 write_text 清空, 重启会抹掉历史)
    # 参照1: 在役件噪声维补齐(loop_probe 只认第一个位置参数 → 拼成一个; 已有行自动沿用)
    lg = DF / "q4_ref_noise.log"
    if not noise_done("deployed"):
        gpu_wait("ref")
        sh([PY, str(DF / "loop_probe.py"), ",".join("=" + v for v in NOISE_VARIANTS)], lg)
        sh([PY, str(DF / "stand_slot_verdict.py"), "summarize", "--ckpt", str(DEPLOYED_CKPT)], lg)
        n = verdict_of("deployed").get("probe_noise") or {}
        log("在役件 噪声维 %d/6: 链摔max %s 接手max %s 抖动max %s" % (n.get("n_variants", 0), n.get("chain_max_pct"), n.get("cap_max_pct"), n.get("chatter_max")))
    # 参照2: r17n_500(只做噪声随机化) 噪声维补齐
    if not noise_done("r17n_500"):
        gpu_wait("ref")
        sh([PY, str(DF / "loop_probe.py"), "--onnx", str(CAND / "r17n_500.onnx"), ",".join("=" + v for v in NOISE_VARIANTS)], lg)
        sh([PY, str(DF / "stand_slot_verdict.py"), "summarize", "--onnx", str(CAND / "r17n_500.onnx")], lg)
        n = verdict_of("r17n_500").get("probe_noise") or {}
        log("r17n_500 噪声维 %d/6: 链摔max %s 接手max %s 抖动max %s" % (n.get("n_variants", 0), n.get("chain_max_pct"), n.get("cap_max_pct"), n.get("chatter_max")))
    sh([PY, str(DF / "patch_journal_sec8.py")], lg)
    npass = 0
    DEADLINE = time.time() + 14 * 3600             # 启动后 14 小时为止 (2026-12-14 09:25: run17s 约 2-3 h, 之后队列把能评的评完)
    while time.time() < DEADLINE:                  # 多轮扫描: 上一轮没评完(探针中途失败/存点当时还没出)的, 下一轮补
        npass += 1
        pending = 0
        for run, it in ORDER:
            first = pending_r17s()
            if first and first[0] != "r17%s_%d" % (run[-1], it) and PRE_TRIED.get(first[0], 0) < PRE_TRIES:
                PRE_TRIED[first[0]] = PRE_TRIED.get(first[0], 0) + 1
                log("%s 有还没评的存点 → 先评 %s (第 %d 次插队)" % (first[2], first[0], PRE_TRIED[first[0]]))
                wait_stable(RUNS[first[2]] / ("model_%d.pt" % first[1]))
                evaluate(first[0], first[2], first[1])
            stem = "r17%s_%d" % (run[-1], it)
            if noise_done(stem) and verdict_of(stem).get("probe", {}).get("complete"):
                continue
            ck = RUNS[run] / ("model_%d.pt" % it)
            if not ck.is_file():
                pending += 1
                continue
            wait_stable(ck)
            evaluate(stem, run, it)
        left = [1 for run, it in ORDER if not (noise_done("r17%s_%d" % (run[-1], it)) and verdict_of("r17%s_%d" % (run[-1], it)).get("probe", {}).get("complete"))]
        if not left:
            break
        log("第 %d 轮结束, 还有 %d 个存点没评完(其中 %d 个还没出); 5 分钟后下一轮" % (npass, len(left), pending))
        time.sleep(300)
    log("队列4 全部完成")


if __name__ == "__main__":
    main()
