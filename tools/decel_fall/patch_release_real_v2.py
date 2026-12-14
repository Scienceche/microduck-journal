#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""release_real.py 补丁 (2026-12-14 23:15): 让它能直接吃今晚的抽头会话, 并补上"栽一下"口径。
  ① load_frames(dirs=None) + --raw <目录> (可重复): 缺省还是 decel_fall/raw; 会话目录另外传, 历史数据不混。
     有 tn (robot.state 的 t_ns = robotd 启动以来的纳秒) 的帧用 tn 去重并把时间换成按 tn 排好的 ——
     wall 是收到时刻, 鸭子卡一下就有一撮帧挤在同一毫秒 (旧口径 round(wall, 2) 去重会误删)。
  ② 回中识别加一种: 现役固件 (回中当拍就切 stand) 下, 回中那一帧可能已经是 stand → 用前一帧 (最后一帧 walk) 当回中帧。
  ③ 每次回中多记: 松杆前 0.5 s 摇杆幅度 pre_cmd; 交接后 1.5 s 内最大倾角 / 最大前倾 / 越过 30° 的时刻 / 1.5 s 末是否还倒着。
  ④ 汇总多打 ⑦: 最大倾角分位、>30° 次数与占比、仍倒着次数; 按松杆前摇杆幅度三分位分慢 / 中 / 快。
可重复执行 (新代码已在就跳过); 每处锚点 assert 恰好 1 次; 备份; 打完 py_compile。"""
import py_compile
import shutil
import sys
from datetime import datetime
from pathlib import Path

P = Path(r"E:\duck_work\decel_fall\release_real.py")

OLD1 = '''def load_frames():
    """所有事件文件的帧按 wall 时间去重合并 (同一拍会出现在多个事件文件里)。"""
    seen, out = set(), []
    for p in sorted(RAW.glob("ev_*.json.gz")):
        j = json.loads(gzip.open(p, "rb").read().decode("utf-8"))
        for f in j.get("frames") or []:
            w = f.get("wall")
            if not w or not hoc.ok(f):
                continue
            k = round(w, 2)
            if k in seen:
                continue
            seen.add(k)
            out.append(f)
    out.sort(key=lambda f: f["wall"])
    return out
'''
NEW1 = '''def load_frames(dirs=None):
    """所有事件文件的帧按时间去重合并 (同一拍会出现在多个事件文件里)。dirs 缺省 = decel_fall/raw (历史黑匣子);
    抽头会话 (2026-12-14 起) 另外传 sessions/<会话名>/tap 和 …/blackbox。
    有 tn (robot.state 的 t_ns = robotd 启动以来的纳秒) 的帧: 用 tn 去重, 并把 wall 换成按 tn 排好的时间 ——
    wall 是收到时刻, 鸭子卡一下就会有一撮帧挤在同一毫秒里 (旧口径按 0.01 s 取整去重会误删)。"""
    seen, out, off = set(), [], {}
    for d in dirs or [RAW]:
        for p in sorted(Path(d).glob("ev_*.json.gz")):
            j = json.loads(gzip.open(p, "rb").read().decode("utf-8"))
            for f in j.get("frames") or []:
                w = f.get("wall")
                if not w or not hoc.ok(f):
                    continue
                tn = f.get("tn")
                if tn is not None:
                    off.setdefault("k", w - float(tn) * 1e-9)
                    f["wall"] = off["k"] + float(tn) * 1e-9
                    k = tn
                else:
                    k = round(w, 2)
                if k in seen:
                    continue
                seen.add(k)
                out.append(f)
    out.sort(key=lambda f: f["wall"])
    return out
'''

OLD2 = '''    a = ap.parse_args()
    t_from = time.mktime(time.strptime(a.since, "%Y-%m-%d %H:%M")) if a.since else 0.0
    fs = load_frames()
'''
NEW2 = '''    ap.add_argument("--raw", action="append", help="事件文件目录 (可重复; 缺省 decel_fall/raw)")
    a = ap.parse_args()
    t_from = time.mktime(time.strptime(a.since, "%Y-%m-%d %H:%M")) if a.since else 0.0
    fs = load_frames(a.raw)
'''

OLD3 = '''        p, p1 = str(fs[i].get("policy")), str(fs[i - 1].get("policy"))
        if p != "walk":
            continue
        if has_cmd and not a.legacy_smoke:
            m, m1 = cmd_mag(fs[i]), cmd_mag(fs[i - 1])
            drive_t = fs[i]["wall"] if (m is not None and m > DRIVE) else drive_t
            if m is not None and m <= BAND and m1 is not None and m1 > DRIVE and drive_t and fs[i]["wall"] - drive_t <= 1.5:
                rel.append(i)
        elif p1 == "walk" and i + 1 < len(fs) and str(fs[i + 1].get("policy")) == "stand":
            rel.append(i)'''
NEW3 = '''        p, p1 = str(fs[i].get("policy")), str(fs[i - 1].get("policy"))
        p2 = str(fs[i + 1].get("policy")) if i + 1 < len(fs) else ""
        m, m1 = cmd_mag(fs[i]), cmd_mag(fs[i - 1])
        if m is not None and m > DRIVE:
            drive_t = fs[i]["wall"]
        if has_cmd and not a.legacy_smoke:
            # v4+ 黑匣子: 回中 = walk 槽下 |cmd| 由 > DRIVE 掉到 ≤ BAND, 且 1.5 s 内在行驶。
            # 现役固件 (回中当拍就切) 下回中那一帧可能已经是 stand → 用前一帧 (最后一帧 walk) 当回中帧 (2026-12-14)。
            if m is not None and m <= BAND and m1 is not None and m1 > DRIVE and drive_t and fs[i]["wall"] - drive_t <= 1.5:
                k = i if p == "walk" else i - 1
                if str(fs[k].get("policy")) == "walk":
                    rel.append(k)
        elif p == "walk" and p2 == "stand":
            rel.append(i)'''

OLD4 = '''        r["stand_chat"] = float(np.abs(np.diff(A, axis=0))[:, LEG].mean()) if len(A) >= 3 else None
        r["fell_after_handover"] = fallen_in(fs, j + 1, 1.5)
    else:
        r["step_mean"] = r["step_max"] = r["stand_chat"] = None
        r["fell_after_handover"] = None
'''
NEW4 = '''        r["stand_chat"] = float(np.abs(np.diff(A, axis=0))[:, LEG].mean()) if len(A) >= 3 else None
        r["fell_after_handover"] = fallen_in(fs, j + 1, 1.5)
        # 交接后 1.5 s 的倾角轨迹 ("栽一下" 口径, 调试记录 §8.20): 最大倾角 / 最大前倾 / 越过 30° 的时刻 / 末了是否还倒着
        th = fs[j + 1]["wall"]
        post = []
        for k2 in range(j + 1, len(fs)):
            if fs[k2]["wall"] - th > 1.5:
                break
            post.append(fs[k2])
        tl = [x["tilt"] for x in post if x.get("tilt") is not None]
        r["max_tilt_1p5"] = max(tl) if tl else None
        r["max_fwd_1p5"] = max(lean(x)[0] for x in post) if post else None
        r["tilt_end_1p5"] = tl[-1] if tl else None
        r["full_1p5"] = bool(post and post[-1]["wall"] - th >= 1.4)
        r["down_end"] = bool(post and (tl[-1] > 30 if tl else bool(post[-1].get("fallen"))))
        r["t_down"] = next((x["wall"] - th for x in post if x.get("tilt") is not None and x["tilt"] > 30), None)
    else:
        r["step_mean"] = r["step_max"] = r["stand_chat"] = None
        r["fell_after_handover"] = None
        r["max_tilt_1p5"] = r["max_fwd_1p5"] = r["tilt_end_1p5"] = r["t_down"] = None
        r["full_1p5"] = r["down_end"] = None
    pc = [cmd_mag(fs[k]) for k in range(max(0, i - 25), i + 1)]
    pc = [x for x in pc if x is not None and x > DRIVE]
    r["pre_cmd"] = float(np.median(pc)) if pc else None          # 松杆前 0.5 s 的摇杆 |cmd| 中位 = 快慢档
'''

OLD5 = '''    out = dict(timestamp=time.strftime("%Y-%m-%d %H:%M:%S"), tag=a.tag, since=a.since, mode=mode, dwell_s=a.dwell, n_releases=n,
'''
NEW5 = '''    # ⑦ 栽一下 (交接后 1.5 s 内最大倾角 > 30°; 真机上超过 30° 的 13 次全都倒地, 调试记录 §8.20) + 按松杆前摇杆幅度分档
    full = [r for r in rows if r.get("full_1p5")]
    mt = [r["max_tilt_1p5"] for r in full if r["max_tilt_1p5"] is not None]
    if mt:
        q = np.percentile(mt, [50, 75, 90, 95])
        o30 = [r for r in full if r["max_tilt_1p5"] is not None and r["max_tilt_1p5"] > 30]
        dn = [r for r in full if r["down_end"]]
        print("⑦ 交接后 1.5 s 内最大倾角 (n=%d, 记录满 1.5 s 的): p50 %.1f° / p75 %.1f / p90 %.1f / p95 %.1f; >30° %d 次 = %.1f%%; >45° %d 次; 1.5 s 末仍倒着 %d 次 = %.1f%%" % (
            len(mt), q[0], q[1], q[2], q[3], len(o30), 100.0 * len(o30) / len(mt), sum(x > 45 for x in mt), len(dn), 100.0 * len(dn) / len(mt)))
        if o30:
            tds = [r["t_down"] for r in o30 if r["t_down"] is not None]
            print("   >30° 的这 %d 次: 越过 30° 的时刻 (交接起算, s) 中位 %.2f (最早 %.2f / 最晚 %.2f); 末了仍倒着 %d" % (
                len(o30), med(tds), min(tds), max(tds), sum(bool(r["down_end"]) for r in o30)))
        pcs = sorted(r["pre_cmd"] for r in rows if r.get("pre_cmd") is not None)
        if len(pcs) >= 6:
            t1, t2 = pcs[len(pcs) // 3], pcs[2 * len(pcs) // 3]
            for nm, lab, sel in (("慢", "≤%.2f" % t1, lambda x: x <= t1), ("中", "%.2f–%.2f" % (t1, t2), lambda x: t1 < x <= t2),
                                 ("快", ">%.2f" % t2, lambda x: x > t2)):
                g = [r for r in rows if r.get("pre_cmd") is not None and r.get("full_1p5") and sel(r["pre_cmd"])]
                if g:
                    print("   %s档 (摇杆 |cmd| %s): %2d 次  1.5 s 内最大倾角中位 %5.1f°  >30° %d  末了倒着 %d" % (
                        nm, lab, len(g), med([r["max_tilt_1p5"] for r in g]),
                        sum(1 for r in g if r["max_tilt_1p5"] is not None and r["max_tilt_1p5"] > 30), sum(bool(r["down_end"]) for r in g)))
    out = dict(timestamp=time.strftime("%Y-%m-%d %H:%M:%S"), tag=a.tag, since=a.since, mode=mode, dwell_s=a.dwell, n_releases=n,
'''

OLD6 = '''                                fell="倾角 >45° 持续 0.5 s 或 fallen 标记", calm="腿动作 ≤0.45 连续 0.3 s",
'''
NEW6 = '''                                fell="倾角 >45° 持续 0.5 s 或 fallen 标记", calm="腿动作 ≤0.45 连续 0.3 s",
                                lurch="交接后 1.5 s 内最大倾角; >30° 记'栽一下' (真机 13/13 倒地, §8.20); down_end = 1.5 s 末倾角 >30° 或 fallen",
                                pre_cmd="松杆前 0.5 s 摇杆 |cmd| 中位 (请求指令, 0–1)",
'''

EDITS = [(OLD1, NEW1, "load_frames 多目录 + tn 时间基"), (OLD2, NEW2, "--raw 参数"), (OLD3, NEW3, "回中识别"),
         (OLD4, NEW4, "栽一下 / 摇杆幅度 字段"), (OLD5, NEW5, "汇总 ⑦"), (OLD6, NEW6, "口径定义")]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    s = P.read_text(encoding="utf-8")
    if "def load_frames(dirs=None):" in s:
        print("已打过, 不重复")
        return
    for old, new, what in EDITS:
        n = s.count(old)
        assert n == 1, "锚点 [%s] 应恰好 1 次, 实际 %d 次 —— 未做任何修改" % (what, n)
    bak = P.with_name(P.name + ".bak-v2-" + datetime.now().strftime("%Y%m%d-%H%M%S"))
    shutil.copy2(P, bak)
    for old, new, what in EDITS:
        s = s.replace(old, new)
    P.write_text(s, encoding="utf-8")
    py_compile.compile(str(P), doraise=True)
    t = P.read_text(encoding="utf-8")
    for key in ("def load_frames(dirs=None):", 'ap.add_argument("--raw"', 'k = i if p == "walk" else i - 1', 'r["max_tilt_1p5"] = max(tl) if tl else None',
                "⑦ 栽一下", 'lurch="交接后 1.5 s 内最大倾角'):
        assert t.count(key) == 1, "落盘复核失败: %r 出现 %d 次" % (key, t.count(key))
    print("已打补丁: %s (备份 %s)" % (P.name, bak.name))


if __name__ == "__main__":
    main()
