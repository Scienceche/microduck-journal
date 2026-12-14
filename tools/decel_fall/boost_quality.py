#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""只读 (2026-12-14 17:49, GPU / 内存约 4 GB): "行驶后松杆 → 立即切 stand 槽"这一组的质量指标 (最大倾角中位 / 停稳时间 / 没停住的比例),
按 候选 × 变体 排开。

为什么要单独跑: 环路探针每个变体都把这些行写进 capture_gate_lp_<存点>_seed<N>.json, 但下一个变体原地覆盖, 盘上只剩最后一个变体的;
  判定表里也只留了摔率 (交接链摔)。用户要的是"松杆后别往前栽、赶紧停住", 倾角峰值和停稳时间比摔率细得多。
做法: 直接用 loop_probe 的 gate() —— 同一套环境覆盖 / 生效断言 / 噪声注入, 每个组合用自己的 tag, 结果文件不再互相覆盖。
  一个进程只跑一个候选 (每次 gate() 新建 576 个 env, 同一进程里连跑十次正是探针第一次 rc=1 的可疑之处, §8.20)。
BOOST 是什么 (microduck_rl/scripts/decel_capture_gate.py): walk 复合体按 0.3 m/s 指令走 2.5 s, 松杆那一瞬给前向速度再加 Δv,
  立即切 stand 槽, 之后看 4 s。摔 = 倾角 >45° 持续 0.5 s; 停稳 = |v| < 0.05 m/s。
CAP standslot: 站立姿态起步 + 初始前向速度 v0, 全程零指令交给 stand 槽。
用法: python boost_quality.py --net deployed|cand/xxx.onnx [--variants base,kp2,lag612,s25,col4] [--n 48]
输出: capture_gate_bq_<变体>_<存点>_seed1.json (探针原样结果) + boost_quality_<存点>.json (挑出来的行)。不改任何已有文件。
"""
import argparse
import json
import sys
import time
from pathlib import Path

DF = Path(r"E:\duck_work\decel_fall")
for p in (str(DF), r"E:\duck_work\bam", r"E:\duck_work\microduck_rl\src", r"E:\duck_work\microduck_rl\scripts"):
    if p not in sys.path:
        sys.path.insert(0, p)
VAR = {                                           # 键 → (tag, 变体参数; 写法与 loop_probe.VARIANTS 一致)
    "base": ("base", {}),
    "kp2": ("kp2", dict(kp=2.0)),
    "lag612": ("lag612", dict(act_lag=(6, 12))),
    "s25": ("s25", dict(jv=2.5)),
    "col4": ("col4", dict(jv=4.0, ou_tau=0.15)),
}


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--net", required=True, help="deployed = 在役部署包; 否则是候选 onnx 路径")
    ap.add_argument("--variants", default="base,kp2,lag612,s25,col4")
    ap.add_argument("--n", type=int, default=48)
    args = ap.parse_args()
    import loop_probe as lp  # noqa: E402  (导入即装好 cg.vb.build_env / WrappedNet 的覆盖; main 不会跑)
    lp.ONNX[0] = None if args.net == "deployed" else str(Path(args.net).resolve())
    lp.STEM[0] = "deployed" if args.net == "deployed" else Path(args.net).stem[:40]
    stem = lp.STEM[0]
    out = dict(net=args.net, stem=stem, n_per=args.n, rows=[])
    print("[bq] 候选 %s  变体 %s  每组 %d env" % (lp.ONNX[0] or str(lp.hg.STAND), args.variants, args.n), flush=True)
    for vk in args.variants.split(","):
        tag, params = VAR[vk]
        v = dict(params)
        lp.CUR.update(jv_lag=v.get("jv_lag"), act_lag=v.get("act_lag"), kp=v.get("kp"), q_lag=v.get("q_lag"), kd=v.get("kd"), fric=v.get("fric"))
        lp.VSCALE[0] = 1.0
        lp.JV[0] = v.get("jv", 0.0)
        lp.OUTAU[0] = v.get("ou_tau", 0.0)
        lp.GV[0] = 0.0
        lp.AV[0] = 0.0
        t0 = time.time()
        cap, boost = lp.gate(seed=1, n_per=args.n, tag="bq_" + tag)
        fn = "capture_gate_bq_%s%s_seed1.json" % (tag, "_" + stem if lp.ONNX[0] else "")
        d = json.loads((lp.OUT / fn).read_text(encoding="utf-8"))
        keep = [r for r in d["results"] if "standslot" in r["name"] or "切stand槽" in r["name"] or "继续复合体" in r["name"]]
        caps = [r for r in keep if "standslot" in r["name"]]
        b = [r for r in keep if "切stand槽" in r["name"]]
        k = [r for r in keep if "继续复合体" in r["name"]]
        assert len(cap) == 4 and len(boost) == 2 and len(caps) == 4 and len(b) == 2 and len(k) == 2, (cap, boost, len(keep))
        out["rows"].append(dict(variant=vk, params=v, file=fn, results=keep, secs=round(time.time() - t0)))
        (DF / ("boost_quality_%s.json" % stem)).write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
        b1, b2 = b
        k1, k2 = k
        print("  [%s] 行驶后松杆→切stand: +0.1 摔 %5.1f%% 倾角p50 %5.1f° 停稳 %.2fs(未停 %4.1f%%) | +0.2 摔 %5.1f%% 倾角p50 %5.1f° 停稳 %.2fs(未停 %4.1f%%)"
              % (vk, b1["fell_pct"], b1["max_tilt_p50"], b1["stop_s_p50"], b1["never_stopped_pct"],
                 b2["fell_pct"], b2["max_tilt_p50"], b2["stop_s_p50"], b2["never_stopped_pct"]), flush=True)
        print("          站立姿态起步 v0=0.2/0.3/0.4/0.5: 摔 %s | 倾角p50 %s | 停稳 %s s" % (
            "/".join("%.1f" % r["fell_pct"] for r in caps), "/".join("%.1f" % r["max_tilt_p50"] for r in caps),
            "/".join("%.2f" % r["stop_s_p50"] for r in caps)), flush=True)
        print("          (不切、继续 walk 复合体: 摔 %.1f%% / %.1f%%; 松杆实速 %.2f / %.2f m/s)  (%.0fs)" % (
            k1["fell_pct"], k2["fell_pct"], b1["v_at_handover_p50"], b2["v_at_handover_p50"], time.time() - t0), flush=True)
    print("[bq] 写出 boost_quality_%s.json" % stem, flush=True)


if __name__ == "__main__":
    main()
