#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""只读 (2026-12-15 01:45): 一个目录里黑匣子事件逐个列一行 —— 是什么事件、触发时倾角 / 最低电压 / 策略、是不是"松手交接之后不久"摔的。

为什么要列: s3 (12-15 00:58–01:23) 只有黑匣子事件 (那次开机没开连续抽头), 16 个摔事件里哪些是松杆交接摔、哪些是别的, 要逐个分。
做法: 每个事件读 meta (type / tilt_trigger / V_min_trigger / phase_trigger / fallen_flag) 和 frames; 摔事件取触发前 1.5 s 的帧,
  找最后一次 walk → stand 的切换 (交接); 给出交接到触发的间隔、交接那一拍的前倾 / 侧倾 / 腿速、触发前 0.5 s 的摇杆。
用法: python events_summary.py <目录> [--since HH:MM:SS]"""
import glob
import gzip
import json
import math
import sys
import time
from pathlib import Path


def lean(f):
    g = f.get("gx"), f.get("gy")
    if g[0] is None or g[1] is None:
        return float("nan"), float("nan")
    return math.degrees(math.asin(max(-1.0, min(1.0, g[0])))), math.degrees(math.asin(max(-1.0, min(1.0, g[1]))))


def vrms(f):
    v = (f.get("d") or {}).get("v") if isinstance(f.get("d"), dict) else None
    if not v:
        return float("nan")
    leg = [v[i] for i in (0, 1, 2, 3, 4, 9, 10, 11, 12, 13) if i < len(v) and v[i] is not None]
    return math.sqrt(sum(x * x for x in leg) / len(leg)) if leg else float("nan")


def cmd(f):
    c = (f.get("d") or {}).get("cmd") if isinstance(f.get("d"), dict) else None
    return max((abs(x) for x in c), default=float("nan")) if c else float("nan")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    d = sys.argv[1]
    since = sys.argv[sys.argv.index("--since") + 1] if "--since" in sys.argv else ""
    if "--trace" in sys.argv:                      # --trace HH:MM:SS HH:MM:SS: 把这段时间所有事件里的帧并起来逐帧打印 (按 wall 去重)
        i = sys.argv.index("--trace")
        t0, t1 = sys.argv[i + 1], sys.argv[i + 2]
        seen, fr = set(), []
        for fn in glob.glob(str(Path(d) / "ev_*.json.gz")):
            try:
                j = json.loads(gzip.open(fn, "rb").read().decode("utf-8"))
            except Exception:
                continue
            for f in j.get("frames") or []:
                w = f.get("wall")
                if w is None or w in seen:
                    continue
                seen.add(w)
                fr.append(f)
        fr.sort(key=lambda f: f["wall"])
        print("  时刻       策略        前倾   侧倾   倾角  摇杆  腿速rms  最低电压  fallen  文件数 %d 帧" % len(fr))
        for f in fr:
            ts = time.strftime("%H:%M:%S", time.localtime(f["wall"])) + (".%03d" % int((f["wall"] % 1) * 1000))
            if not (t0 <= ts[:8] <= t1):
                continue
            fw, la = lean(f)
            print("  %s  %-10s %6.1f %6.1f %6.1f  %5.2f  %6.2f   %5s    %s" % (
                ts, str(f.get("policy")), fw, la, f.get("tilt") if f.get("tilt") is not None else float("nan"), cmd(f), vrms(f), f.get("V_min"), f.get("fallen")))
        return
    rows = []
    for fn in sorted(glob.glob(str(Path(d) / "ev_*.json.gz"))):
        nm = Path(fn).name                    # ev_YYYYMMDD-HHMMSS_mmm_<type>.json.gz
        if not nm[18] == "_" or not nm[3:11].isdigit():
            rows.append("文件名不是 ev_YYYYMMDD-HHMMSS_mmm_<type>: " + nm)
            continue
        try:
            j = json.loads(gzip.open(fn, "rb").read().decode("utf-8"))
        except Exception as e:
            rows.append("%s  读不出: %s" % (nm, str(e)[:60]))
            continue
        m, fr = j.get("meta") or {}, j.get("frames") or []
        typ = nm.split("_")[-1].replace(".json.gz", "")          # 类型以文件名为准 (meta 的 type 在 recover 事件里也写 fall)
        tw = m.get("t_trigger_wall")
        hhmmss = time.strftime("%H:%M:%S", time.localtime(tw)) if tw else nm[12:14] + ":" + nm[14:16] + ":" + nm[16:18]   # 时刻用触发时刻 (文件名里的与触发差几秒)
        if since and hhmmss < since:
            continue
        tilt, vmin = m.get("tilt_trigger"), m.get("V_min_trigger")
        pre = [f for f in fr if f.get("wall") is not None and tw is not None and f["wall"] <= tw]
        note = ""
        if typ == "fall" and pre:
            h = None
            for i in range(len(pre) - 1, 0, -1):
                if str(pre[i].get("policy")) == "stand" and str(pre[i - 1].get("policy")) == "walk" and tw - pre[i]["wall"] <= 1.5:
                    h = i
                    break
            if h is not None:
                fw, la = lean(pre[h])
                note = "松手交接后 %.2f s 触发 (交接那一拍 前倾 %.1f° 侧倾 %.1f° 腿速 %.1f)" % (
                    tw - pre[h]["wall"], fw, la, vrms(pre[h - 1] if h else pre[h]))
            else:
                pol = {}
                for f in pre[-25:]:
                    pol[str(f.get("policy"))] = pol.get(str(f.get("policy")), 0) + 1
                note = "不是交接摔: 触发前 0.5 s 策略 %s, 摇杆 %.2f, 触发前 1.5 s 最大腿速 %.1f" % (
                    "/".join("%s×%d" % kv for kv in sorted(pol.items(), key=lambda kv: -kv[1])), cmd(pre[-1]), max([vrms(f) for f in pre[-75:]] or [float("nan")]))
        rows.append("%s  %-8s 触发倾角 %5s  最低电压 %5s  fallen=%s  阶段 %s%s" % (
            hhmmss, typ, ("%.1f°" % tilt) if tilt is not None else "—", ("%.2f" % vmin) if vmin is not None else "—",
            m.get("fallen_flag"), m.get("phase_trigger"), "  ← " + note if note else ""))
    print("\n".join(rows))


if __name__ == "__main__":
    main()
