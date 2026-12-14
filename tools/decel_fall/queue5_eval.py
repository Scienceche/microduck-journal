#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""评测队列 5 (2026-12-14 18:30): run17u / run17v 的存点按"交接后栽一下的比例"这一主指标评。只读仿真, 不碰鸭子。

为什么另起一个: 队列 4 的流程 (交接电池 → 13 变体探针 → 起身) 以仿真判摔率为中心, 而 §8.20 查出判摔率把"迈一大步、躯干栽过 45° 再拉回来"算成没摔 ——
  真机上栽过 30° 的 13 次松杆全摔。所以这里每个存点先量"栽一下" (handover_tilt_trace.py, 交接态起步 1.5 s 内最大倾角 >30° / >45°, 三种噪声)。
分两档:
  轻 (存点一落盘就跑, 训练期间也跑; 每个存点约 4 分钟, 显存约 2.5 GB): 导 ONNX (CPU) → 三种噪声的轨迹统计。
  重 (等 run17u / run17v 都训完再跑, 免得和训练抢显存 —— 16G 卡上训练 + 探针同时跑挤爆过): 实测范围内环路 4 变体 (loop_probe.py 只跑这 4 个)
      → 起身标称档 (eval_getup.py) → stand_slot_verdict.py summarize (写 verdicts/verdict_<存点>.json, 供日志的横向表读)。
断点续跑: 结果都记在 q5_table.json, 已完成的步骤跳过; 改脚本后重启不清历史。
进度: q5.log; 每个步骤的输出在 verdicts/q5_<存点>_<步骤>.log。
用法: python queue5_eval.py        (前台; 一般用后台跑)
"""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

RL = Path(r"E:\duck_work\microduck_rl")
DF = Path(r"E:\duck_work\decel_fall")
CAND = DF / "cand"
VD = DF / "verdicts"
DW = Path(r"E:\duck_work")
LOGS = RL / "logs/rsl_rl/microduck_stand"
PY = str(RL / ".venv/Scripts/python.exe")
MASTER = DF / "q5.log"
TABLE = DF / "q5_table.json"
ENV = {**os.environ, "PYTHONPATH": r"E:\duck_work\microduck_rl\src;E:\duck_work\bam;E:\duck_work\microduck_rl\scripts;E:\duck_work\decel_fall", "PYTHONUTF8": "1"}
CONDS = [("base", "base"), ("col4", "4.0,4.0,0.15,0.15"), ("w25", "2.5,2.5,0.005,0.005")]
RUNS = ("r17u", "r17v")
ITERS = (250, 500, 750, 1000, 1250, 1499)
INSIDE = ["base 训练口径", "舵机 kp ×2.0", "执行器延迟 6-12 步", "速度观测噪声 σ2.5"]


def log(msg):
    line = "[%s] %s" % (time.strftime("%H:%M:%S"), msg)
    with open(MASTER, "a", encoding="utf-8") as f:
        f.write(line + "\n")
    print(line, flush=True)


def sh(cmd, logf):
    with open(logf, "a", encoding="utf-8") as f:
        f.write("\n===== %s  $ %s\n" % (time.strftime("%H:%M:%S"), " ".join(str(c) for c in cmd[1:])))
        f.flush()
        r = subprocess.run(cmd, cwd=str(DF), env=ENV, stdout=f, stderr=subprocess.STDOUT)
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
    while gpu_used_mib() > 12500:          # 16G 卡: 训练约 6G + 这里的 2.5G 很宽裕; 超过 12.5G 说明有别的大活, 等一等
        if time.time() - t0 > 3600:
            log("等显存超 1h(%.0f MiB), %s 继续执行" % (gpu_used_mib(), tag))
            break
        time.sleep(30)


def load():
    return json.loads(TABLE.read_text(encoding="utf-8")) if TABLE.is_file() else {}


def save(t):
    TABLE.write_text(json.dumps(t, ensure_ascii=False, indent=1), encoding="utf-8")


def run_dir(run):
    # 2026-12-14 21:06: 启动器写的是 run17u_dir.txt ("run"+编号); 原来的 "%s_dir.txt" % run = r17u_dir.txt 少一个 n, 队列因此 2.5h 找不到存点。两个名字都认。
    for nm in ("run%s_dir.txt" % run[1:], "%s_dir.txt" % run):
        p = DW / nm
        if p.is_file():
            name = p.read_text(encoding="utf-8").strip()
            if name:
                return (LOGS / name)
    return None


def training_over():
    """run17u / run17v 都不再训了 (链的收尾标记, 或者 u 收尾后半小时 v 还没起 —— v 起不来时不让重的步骤永远等)。"""
    u = DW / "launch_run17u.out"
    v = DW / "launch_run17v.out"
    ut = u.read_text(encoding="utf-8", errors="replace") if u.is_file() else ""
    vt = v.read_text(encoding="utf-8", errors="replace") if v.is_file() else ""
    if "V_EXIT rc=" in vt:
        return True
    return "U_EXIT rc=" in ut and u.is_file() and time.time() - u.stat().st_mtime > 1800 and "Learning iteration" not in (
        (DW / "train_run17v.log").read_text(encoding="utf-8", errors="replace") if (DW / "train_run17v.log").is_file() else "")


def light(stem, ckpt, onnx, t):
    """导 ONNX (CPU) + 三种噪声的轨迹统计。已完成 (q5_table 里有三种噪声的结果) 就跳过。"""
    if not onnx.is_file():
        rc = sh([PY, str(DF / "export_cand.py"), str(ckpt), str(onnx), "--cpu"], VD / ("q5_%s_export.log" % stem))
        if rc or not onnx.is_file():
            log("%s 导 ONNX 失败 rc=%d" % (stem, rc))
            return False
    r = t.setdefault(stem, {"ckpt": str(ckpt), "onnx": str(onnx), "lurch": {}})
    for tag, jv in CONDS:
        if tag in r["lurch"]:
            continue
        gpu_wait("%s %s" % (stem, tag))
        lg = VD / ("q5_%s_trace_%s.log" % (stem, tag))
        for attempt in range(3):
            rc = sh([PY, str(DF / "handover_tilt_trace.py"), "--tag", "q5_%s_%s" % (stem, tag), "--jv", jv, "--onnx", str(onnx)], lg)
            res = DF / ("handover_tilt_trace_q5_%s_%s.json" % (stem, tag))
            if rc == 0 and res.is_file() and stem in json.loads(res.read_text(encoding="utf-8"))["nets"]:
                rec = json.loads(res.read_text(encoding="utf-8"))["nets"][stem]
                r["lurch"][tag] = {k: rec[k] for k in ("fell_pct", "over30_pct", "over45_pct", "max_tilt")}
                break
            log("%s %s 轨迹统计失败 (rc=%d, 第 %d 次), 60s 后重试" % (stem, tag, rc, attempt + 1))
            time.sleep(60)
        else:
            log("%s %s 轨迹统计三次都失败, 先跳过" % (stem, tag))
            continue
        save(t)
        log("%s 栽一下[%s]: >30° %s%%  >45° %s%%  (仿真判摔 %s%%)  最大倾角 p50 %.0f° p90 %.0f°" % (
            stem, tag, r["lurch"][tag]["over30_pct"], r["lurch"][tag]["over45_pct"], r["lurch"][tag]["fell_pct"],
            r["lurch"][tag]["max_tilt"][1], r["lurch"][tag]["max_tilt"][2]))
    return len(r["lurch"]) == len(CONDS)


def heavy(stem, ckpt, onnx, t):
    """实测范围内环路 4 变体 → 起身标称档 → summarize。只在训练全部结束后跑。"""
    r = t.setdefault(stem, {"ckpt": str(ckpt), "onnx": str(onnx), "lurch": {}})
    if "loop" not in r:
        gpu_wait("%s loop" % stem)
        pj = DF / ("loop_probe_%s.json" % stem)
        for attempt in range(3):
            rc = sh([PY, str(DF / "loop_probe.py"), "--onnx", str(onnx), ",".join("=" + v for v in INSIDE)], VD / ("q5_%s_loop.log" % stem))
            rows = {x["name"]: x for x in json.loads(pj.read_text(encoding="utf-8"))["rows"]} if pj.is_file() else {}
            have = [v for v in INSIDE if v in rows and "boost_switch_fell" in rows[v]]
            if rc == 0 and len(have) == len(INSIDE):
                r["loop"] = dict(n=len(have), chain_max=max(max(rows[v]["boost_switch_fell"]) for v in have),
                                 cap_max=max(max(rows[v]["cap_fell"]) for v in have),
                                 rows={v: dict(chain=rows[v]["boost_switch_fell"], cap=rows[v]["cap_fell"]) for v in have})
                break
            log("%s 环路 %d/4 变体 (rc=%d, 第 %d 次), 90s 后重试" % (stem, len(have), rc, attempt + 1))
            time.sleep(90)
        else:
            log("%s 环路三次都没跑齐, 先跳过")
        save(t)
        if "loop" in r:
            log("%s 实测范围内环路 4 变体: 链摔最大 %s%% 接手最大 %s%%" % (stem, r["loop"]["chain_max"], r["loop"]["cap_max"]))
    if "getup_nominal_min" not in r:
        gpu_wait("%s getup" % stem)
        rc = sh([PY, str(DF / "stand_slot_verdict.py"), "getup", "--cond", "nominal", "--onnx", str(onnx), "--ckpt", str(ckpt)], VD / ("q5_%s_getup.log" % stem))
        gj = VD / ("getup_%s_%s_nominal.json" % (ckpt.parent.name[:19], ckpt.stem))
        if gj.is_file():
            d = json.loads(gj.read_text(encoding="utf-8"))
            r["getup_nominal_min"] = min(x["success_pct"] for x in d["results"] if "站立对照" not in x["batch"])
            r["getup_nominal"] = {x["batch"]: x["success_pct"] for x in d["results"]}
        else:
            log("%s 起身标称档没出结果 (rc=%d)" % (stem, rc))
        save(t)
        if "getup_nominal_min" in r:
            log("%s 起身标称档最低 %.1f%% (%s)" % (stem, r["getup_nominal_min"], " ".join("%.0f" % v for k, v in r["getup_nominal"].items() if "站立对照" not in k)))
    sh([PY, str(DF / "stand_slot_verdict.py"), "summarize", "--onnx", str(onnx), "--ckpt", str(ckpt)], VD / ("q5_%s_summarize.log" % stem))
    return "loop" in r and "getup_nominal_min" in r


def report(t):
    log("==== 汇总 (栽一下 >30°: 无额外 / 有色σ4 / 白σ2.5 | 环路 链摔 / 接手 最大 | 起身标称最低) ====")
    for stem, r in sorted(t.items()):
        lu = r.get("lurch") or {}
        c = " / ".join("%.1f" % lu[k]["over30_pct"] if k in lu else "—" for k, _ in CONDS)
        lp = r.get("loop")
        g = r.get("getup_nominal_min")
        log("  %-10s 栽一下 %s | 环路 %s | 起身 %s" % (
            stem, c, ("%.1f / %.1f" % (lp["chain_max"], lp["cap_max"])) if lp else "—", ("%.0f%%" % g) if g is not None else "—"))


def ckpt_path(run, it):
    rd = run_dir(run)
    return (rd / ("model_%d.pt" % it)) if rd else None


def stem_of(run, it):
    return "%s_%d" % (run, it)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    t = load()
    log("队列 5 启动 (结果 %s; 已有 %d 个存点)" % (TABLE.name, len(t)))
    idle = 0
    while True:
        todo_any = False
        over = training_over()
        for run in RUNS:
            for it in ITERS:
                stem = stem_of(run, it)
                ckpt, onnx = ckpt_path(run, it), CAND / (stem + ".onnx")
                if ckpt is None or not ckpt.is_file():
                    continue
                done_light = stem in t and len(t[stem].get("lurch") or {}) == len(CONDS)
                done_heavy = stem in t and "loop" in t[stem] and "getup_nominal_min" in t[stem]
                if not done_light:
                    todo_any = True
                    light(stem, ckpt, onnx, t)
                elif over and not done_heavy:
                    todo_any = True
                    heavy(stem, ckpt, onnx, t)
        done_all = over and all(
            ckpt_path(run, it) is not None and ckpt_path(run, it).is_file() and stem_of(run, it) in t
            and len(t[stem_of(run, it)].get("lurch") or {}) == len(CONDS) and "loop" in t[stem_of(run, it)] and "getup_nominal_min" in t[stem_of(run, it)]
            for run in RUNS for it in ITERS)
        if done_all:
            break
        if not todo_any:
            idle += 1
            if idle % 20 == 1:
                report(t)
                log("等待中: 训练%s" % ("已结束" if over else "还在跑"))
            if idle > 720:
                log("空转超过 12 小时 (有存点一直没落盘 / 有步骤一直失败), 退出; 已有的结果都在 q5_table.json")
                break
            time.sleep(60)
        else:
            idle = 0
    report(t)
    log("队列 5 结束")


if __name__ == "__main__":
    main()
