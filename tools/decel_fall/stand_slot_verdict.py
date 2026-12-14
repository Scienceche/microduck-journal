#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""stand 槽候选的行为验收 (2026-12-14, run17k/run17m 起用)。

为什么单写: acceptance_pipeline.py 是走线专用(写死 velstand 目录/train_run5.log, 且读的 eval_getup_results.json
早已不再产出), 对 StandUp 存点不适用。本脚本按"行为评测"口径给 stand 槽候选出 verdict json。
AGENTS §4/§5: 判据先校准(在役件同流水线先跑一遍作参照)、结果带路径/口径/时间戳、奖励不作判据。

四步, 可分步跑(结果缓存到 decel_fall/verdicts/), 最后 summarize 汇总:
  probe    环路探针(decel_fall/loop_probe.py): 7 个变体的 静站抖动(60ms 口径) + 接手包线摔率 + 交接链摔率
             变体 = 训练口径 / 舵机增益 ×2 ×3.2 / 指令延迟常数 12 步 / 增益 ×2、×3.2 叠加 延迟 12 / 延迟抖动 6-12
  replay   11 次真机减速摔的交接状态, 在 仿真增益×2 + 延迟 12 步 下回放 1.5s 看摔不摔
  getup    起身 battery(eval_getup.py, 俯卧/仰面/桥式/后仰接手/坐姿/站立对照), 两档: 训练口径、增益×2+延迟 12 步
  summarize 出 verdict json
门槛(与在役件同流水线的数值一起看; 绝对线):
  环路   7 个变体 交接链摔 ≤5% 且 接手摔 ≤10% (每档 48 env, 分辨率 2.1%)
  回放   "真机减速摔的交接 → 仿真摔%" 各档 ≤15% (在役件 0-9%)
  起身   两档下 俯卧/仰面/桥式/后仰接手/坐姿 成功率均 ≥70%, 站立对照 终局站立 ≥90%
用法:
  python stand_slot_verdict.py probe    --onnx cand/r17k_500.onnx
  python stand_slot_verdict.py replay   --onnx cand/r17k_500.onnx
  python stand_slot_verdict.py getup    --ckpt <model_500.pt>
  python stand_slot_verdict.py summarize --onnx cand/r17k_500.onnx --ckpt <model_500.pt>
  不带 --onnx = 在役部署包(基准参照)。
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

RL = Path(r"E:\duck_work\microduck_rl")
DF = Path(r"E:\duck_work\decel_fall")
VD = DF / "verdicts"
PY = str(RL / ".venv/Scripts/python.exe")
PROBE_VARIANTS = [
    "base 训练口径", "舵机 kp ×2.0", "舵机 kp ×3.2", "指令延迟常数 12 步",
    "舵机 kp ×2.0 + 延迟常数 12", "舵机 kp ×3.2 + 延迟常数 12", "执行器延迟 6-12 步",
]
# 2026-12-14 追加: 速度观测噪声维(真机静站抖动 ≈ 标称 + σ2.5 rad/s, 见 patch_noise_axis.py)。单独一张表, 门槛同环路。
NOISE_VARIANTS = [
    "速度观测噪声 σ2.5", "速度观测噪声 σ2.5 + 舵机 kp ×1.3", "速度观测噪声 σ2.5 + 舵机 kp ×2.0", "速度观测噪声 σ2.5 + 延迟常数 12",
    "速度观测有色噪声 σ4·τ150ms", "速度观测有色噪声 σ4·τ150ms + 舵机 kp ×1.3",       # 2026-12-14: 4 → 6
]
# 两档(2026-12-14): 前 4 个白噪声 = 真机口径(在役策略在 σ2.5 下静站倾角 1.5°、链摔 0%, 与真机吻合);
# 后 2 个有色 = 余量压力测试(在役策略在 σ4·τ150ms 下倾角中位 25.7°、链摔 89.6% —— 真机不可能处于这个条件)。
NOISE_VARIANTS_WHITE = NOISE_VARIANTS[:4]
GATES = dict(loop_chain_max_pct=5.0, loop_cap_max_pct=10.0, replay_fall_max_pct=15.0,
             getup_min_pct=70.0, stand_end_min_pct=90.0)
BASEENV = {**os.environ, "PYTHONPATH": r"E:\duck_work\microduck_rl\src;E:\duck_work\bam", "PYTHONUTF8": "1"}
GETUP_CONDS = [("nominal", None, None), ("kp2_lag12", "2,2", "12,12")]


def stem_of(onnx):
    if not onnx:
        return "deployed"
    return Path(onnx).stem[:40]


def run(cmd, log, cwd=None, env=None, timeout=7200):
    with open(log, "w", encoding="utf-8") as f:
        r = subprocess.run(cmd, cwd=cwd, env=env, stdout=f, stderr=subprocess.STDOUT, timeout=timeout)
    return r.returncode


def cmd_probe(a):
    VD.mkdir(exist_ok=True)
    name = stem_of(a.onnx)
    arg = [] if not a.onnx else ["--onnx", str(Path(a.onnx).resolve())]
    arg.append(",".join("=" + v for v in PROBE_VARIANTS + NOISE_VARIANTS))
    log = VD / ("probe_%s.log" % name)
    rc = run([PY, str(DF / "loop_probe.py")] + arg, log, cwd=str(DF), env=BASEENV)
    print("probe rc=%d 日志 %s" % (rc, log))
    if rc != 0:
        # 2026-12-14 17:36: 失败的这一次另存 —— 重试会以 "w" 重开同一个日志, 报错原文一直被盖掉 (12:44 起几乎每个存点第一次都 rc=1)
        keep = log.with_name("%s.fail-%s.log" % (log.stem, time.strftime("%H%M%S")))
        shutil.copy2(log, keep)
        print("probe 失败日志另存 %s" % keep)
        try:
            tail = log.read_text(encoding="utf-8", errors="replace").splitlines()[-25:]
        except OSError as e:
            tail = ["(读失败日志出错: %r)" % e]
        for ln in tail:
            print("  | " + ln[:300])
    return rc


def cmd_replay(a):
    VD.mkdir(exist_ok=True)
    name = stem_of(a.onnx)
    arg = [] if not a.onnx else ["--onnx", str(Path(a.onnx).resolve())]
    log = VD / ("replay_%s.log" % name)
    rc = run([PY, str(DF / "real_state_replay.py")] + arg + ["--kp", "2", "--lag", "12", "--tag", "verdict"],
             log, cwd=str(DF), env=BASEENV)
    print("replay rc=%d 日志 %s" % (rc, log))
    return rc


def cmd_getup(a):
    """两档条件各跑一遍 eval_getup.py; 它的输出文件名不含条件, 跑完立刻改名归档。"""
    VD.mkdir(exist_ok=True)
    assert a.ckpt, "getup 需要 --ckpt"
    ck = Path(a.ckpt).resolve()
    only = [c for c in GETUP_CONDS if not a.cond or c[0] in a.cond.split(",")]
    for cname, kp, lag in only:
        # 2026-12-14 11:21: 这一档的结果文件已存在就不重跑 (一档约 13 分钟; 队列重启不该把它重算一遍)。要重跑先删那个文件。
        dst0 = VD / ("getup_%s_%s_%s.json" % (ck.parent.name[:19], ck.stem, cname))
        if dst0.is_file():
            print("getup %-10s 已有结果, 不重跑 → %s" % (cname, dst0.name), flush=True)
            continue
        env = {k: v for k, v in BASEENV.items() if k not in ("MICRODUCK_KP_RANGE", "MICRODUCK_ACT_DELAY")}
        if kp:
            env["MICRODUCK_KP_RANGE"] = kp
        if lag:
            env["MICRODUCK_ACT_DELAY"] = lag
        env["EVAL_SEED"] = "0"
        log = VD / ("getup_%s_%s_%s.log" % (ck.parent.name[:19], ck.stem, cname))
        rc = run([PY, str(RL.parent / "eval_getup.py"), str(ck)], log, cwd=str(RL), env=env)
        saved = None
        for line in log.read_text(encoding="utf-8", errors="replace").splitlines()[::-1]:
            if line.startswith("saved:"):
                saved = Path(line.split("saved:", 1)[1].strip())
                if not saved.is_absolute():
                    saved = RL / saved          # eval_getup.py 打印的是相对仓库根目录的路径; 同一存点两档同名, 第二档会覆盖 → 跑完立刻归档
                break
        dst = VD / ("getup_%s_%s_%s.json" % (ck.parent.name[:19], ck.stem, cname))
        if saved and saved.is_file():
            shutil.copy2(saved, dst)
        print("getup %-10s rc=%d → %s (存在=%s) 日志 %s" % (cname, rc, dst.name, dst.is_file(), log.name))
    return 0


def summarize(a):
    VD.mkdir(exist_ok=True)
    name = stem_of(a.onnx)
    v = dict(candidate=dict(onnx=a.onnx or "deployed(run16 model_750, sha 38342156)", ckpt=a.ckpt), gates=GATES,
             definitions=dict(
                 probe="loop_probe.py: 静站 96 env×300 拍, 60ms 采样 std(Δa)(5 腿关节); 接手摔 = CAP standslot v0=0.2-0.5 摔%; 交接链摔 = BOOST 行驶后切 stand 槽 摔%",
                 replay="real_state_replay.py --kp 2 --lag 12: 11 次真机减速摔交接状态, v_fwd 0.3/0.5 × 关节速度 ×1/2/3, 1.5s 内倾角>45° 持续 0.5s 记摔",
                 getup="eval_getup.py (任务 Rough-Backlash, 64 env, 成功=站立(高>0.105m 倾角<30°)保持 2s); 条件 nominal / kp2_lag12(仿真舵机增益×2 + 指令延迟常数 12 步)"),
             timestamp=time.strftime("%Y-%m-%d %H:%M:%S"))
    # ── probe ──
    pj = DF / ("loop_probe%s.json" % ("_" + name if a.onnx else ""))
    if pj.is_file():
        rows = {r["name"]: r for r in json.loads(pj.read_text(encoding="utf-8"))["rows"]}
        pr = {}
        for vn in PROBE_VARIANTS + NOISE_VARIANTS:       # 主表 + 噪声表都装进 pr(2026-12-14 修正: 原来只装主表, 噪声表恒空)
            if vn in rows:
                r = rows[vn]
                pr[vn] = dict(chatter_dstd=r["chatter"]["dstd"], q_std=r["chatter"]["qstd"], tilt=r["chatter"]["tilt"],
                              cap_fell=r["cap_fell"], chain_fell=r["boost_switch_fell"])
        # 噪声维单独一张表(2026-12-14)
        pn = {vn: pr[vn] for vn in NOISE_VARIANTS if vn in pr}
        if pn:
            have_n = [x for x in NOISE_VARIANTS if x in pn]
            v["probe_noise"] = dict(n_variants=len(pn), rows=pn,
                                    chain_max_pct=max(max(pn[x]["chain_fell"]) for x in have_n),
                                    cap_max_pct=max(max(pn[x]["cap_fell"]) for x in have_n),
                                    chatter_max=max(max(pn[x]["chatter_dstd"]) for x in have_n),
                                    pass_=bool(len(pn) == len(NOISE_VARIANTS) and max(max(pn[x]["chain_fell"]) for x in have_n) <= GATES["loop_chain_max_pct"]
                                               and max(max(pn[x]["cap_fell"]) for x in have_n) <= GATES["loop_cap_max_pct"]),
                                    complete=len(pn) == len(NOISE_VARIANTS))
            white = [x for x in NOISE_VARIANTS_WHITE if x in pn]
            v["probe_noise"]["pass_white"] = bool(len(white) == len(NOISE_VARIANTS_WHITE)
                                                  and max(max(pn[x]["chain_fell"]) for x in white) <= GATES["loop_chain_max_pct"]
                                                  and max(max(pn[x]["cap_fell"]) for x in white) <= GATES["loop_cap_max_pct"])
        have = [x for x in PROBE_VARIANTS if x in pr]
        v["probe"] = dict(file=str(pj), n_variants=len([x for x in PROBE_VARIANTS if x in pr]), rows=pr)
        if have:
            v["probe"]["chain_max_pct"] = max(max(pr[x]["chain_fell"]) for x in have)
            v["probe"]["cap_max_pct"] = max(max(pr[x]["cap_fell"]) for x in have)
            v["probe"]["chatter_max"] = max(max(pr[x]["chatter_dstd"]) for x in have)
            v["probe"]["pass"] = bool(len(have) == len(PROBE_VARIANTS) and v["probe"]["chain_max_pct"] <= GATES["loop_chain_max_pct"]
                                      and v["probe"]["cap_max_pct"] <= GATES["loop_cap_max_pct"])
            v["probe"]["complete"] = len(have) == len(PROBE_VARIANTS)
    # ── replay ──
    rj = DF / ("verdict_%s_kp2.0_lag12_summary.json" % name)
    if a.onnx is None:
        cand = list(DF.glob("verdict_deployed_kpNone_lag12_summary.json"))
        rj = cand[0] if cand else rj
    if rj.is_file():
        d = json.loads(rj.read_text(encoding="utf-8"))
        fall = [t["fell_pct"] for t in d["table"] if t["cls"] == "减速摔"]
        skill = [t["fell_pct"] for t in d["table"] if t["cls"] == "技能"]
        nofall = [t["fell_pct"] for t in d["table"] if t["cls"] == "没摔"]
        v["replay"] = dict(file=str(rj), fall_decel_pct=fall, fall_skill_pct=skill, fall_nofall_pct=nofall,
                           max_decel_pct=max(fall) if fall else None,
                           pass_=bool(fall and max(fall) <= GATES["replay_fall_max_pct"]))
    # ── getup ──
    g = {}
    if a.ckpt:
        ck = Path(a.ckpt).resolve()
        for cname, _, _ in GETUP_CONDS:
            gj = VD / ("getup_%s_%s_%s.json" % (ck.parent.name[:19], ck.stem, cname))
            if gj.is_file():
                d = json.loads(gj.read_text(encoding="utf-8"))
                res = {r["batch"]: r for r in d["results"]}
                gu = {k: round(r["success_pct"], 1) for k, r in res.items() if k != "站立对照"}
                stand = res.get("站立对照", {}).get("end_standing_pct")
                g[cname] = dict(file=str(gj), ckpt_sha256=d.get("ckpt_sha256"), getup_success_pct=gu,
                                stand_end_pct=stand,
                                pass_=bool(stand is not None and stand >= GATES["stand_end_min_pct"]
                                           and min(gu.values()) >= GATES["getup_min_pct"]))
    v["getup"] = g if g else None
    verdict = "INCOMPLETE"
    noise_ok = bool(v.get("probe_noise", {}).get("pass_")) if v.get("probe_noise") else None          # 6/6 严格口径; None = 没跑噪声维
    white_ok = bool(v.get("probe_noise", {}).get("pass_white")) if v.get("probe_noise") else None     # 4/4 真机口径
    if v.get("probe") and v.get("replay") and g and len(g) == len(GETUP_CONDS):
        core = bool(v["probe"].get("pass") and v["replay"].get("pass_") and all(x.get("pass_") for x in g.values()))
        if core and noise_ok:
            verdict = "PASS"                 # 三门 + 噪声维 6/6
        elif core and white_ok:
            verdict = "PASS_WHITE"           # 三门 + 白噪声 4/4 过; 有色噪声余量未过 —— 上机前要明说
        else:
            verdict = "FAIL"
    v["verdict"] = verdict
    out = VD / ("verdict_%s.json" % name)
    out.write_text(json.dumps(v, ensure_ascii=False, indent=1), encoding="utf-8")
    print("verdict: %s  → %s" % (verdict, out))
    if v.get("probe"):
        p = v["probe"]
        print("  环路: %d/%d 变体 | 交接链摔最大 %s%% (门槛 ≤%g) | 接手摔最大 %s%% (≤%g) | 静站抖动最大 %s → %s" % (
            p["n_variants"], len(PROBE_VARIANTS), p.get("chain_max_pct"), GATES["loop_chain_max_pct"],
            p.get("cap_max_pct"), GATES["loop_cap_max_pct"], p.get("chatter_max"), "过" if p.get("pass") else "未过/未齐"))
    if v.get("probe_noise"):
        p = v["probe_noise"]
        print("  环路·噪声维: %d/%d 变体 | 交接链摔最大 %s%% (≤%g) | 接手摔最大 %s%% (≤%g) | 静站抖动最大 %s → %s" % (
            p["n_variants"], len(NOISE_VARIANTS), p.get("chain_max_pct"), GATES["loop_chain_max_pct"],
            p.get("cap_max_pct"), GATES["loop_cap_max_pct"], p.get("chatter_max"), "过" if p.get("pass_") else "未过/未齐"))
        print("  环路·噪声维·真机口径(白噪声 4 变体) → %s" % ("过" if p.get("pass_white") else "未过/未齐"))
    if v.get("replay"):
        r = v["replay"]
        print("  回放(增益×2+延迟12): 真机减速摔交接→仿真摔 %s%% (门槛 ≤%g) → %s" % (
            r["fall_decel_pct"], GATES["replay_fall_max_pct"], "过" if r.get("pass_") else "未过"))
    for cname, x in (v.get("getup") or {}).items():
        print("  起身[%s]: %s | 站立对照终局 %.0f%% → %s" % (
            cname, " ".join("%s %.0f%%" % (k.replace(" ", ""), s) for k, s in x["getup_success_pct"].items()),
            x["stand_end_pct"] or 0, "过" if x.get("pass_") else "未过"))
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("step", choices=["probe", "replay", "getup", "summarize"])
    ap.add_argument("--onnx", default=None)
    ap.add_argument("--ckpt", default=None)
    ap.add_argument("--cond", default=None, help="getup: 只跑指定条件, 逗号分隔 nominal,kp2_lag12")
    a = ap.parse_args()
    if a.step == "probe":
        sys.exit(cmd_probe(a) or 0)
    if a.step == "replay":
        sys.exit(cmd_replay(a) or 0)
    if a.step == "getup":
        sys.exit(cmd_getup(a))
    sys.exit(summarize(a))


if __name__ == "__main__":
    main()
