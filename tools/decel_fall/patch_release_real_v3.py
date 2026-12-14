#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""release_real.py 补丁 v3 (2026-12-14 23:30): 回中识别改成滞回状态机 + 多一项"回中后到下一次推杆之前"的结局。
为什么: 第一次上机 (s1, 现役固件) 时间线里有 20 多次 walk→stand 交接, v2 的识别只认出 21 次"回中"、其中 5 次接上了交接 ——
  v2 要求 |cmd| 一拍之内从 > 0.10 跳到 ≤ 0.05; 实测摇杆是慢慢回来的 (0.31 → 0.26 → 0.00), 回中后还会停在 0.05–0.10 之间来回。
改法:
  ① 识别: |cmd| > DRIVE → 行驶; 行驶中 |cmd| ≤ BAND 的第一帧 = 回中 (滞回)。回中那一帧若已是 stand 则用前一帧 (不变)。
  ② analyse 多记: until_cmd_s (回中 → 下一次推杆 / 记录结束 的秒数), fell_before_cmd (这段里摔没摔, 不足 1 s 记 None), t_fall (交接后几秒出现 fallen / 倾角 >45°)。
  ③ 汇总多打 ⑧: 这段的中位时长与摔率。
现役固件 (回中后 2–3 拍才切) 请配 --dwell 0.5 跑 (原 --dwell 0 只容 0.05 s 的间隔)。可重复执行; 锚点 assert; 备份; py_compile。"""
import py_compile
import shutil
import sys
from datetime import datetime
from pathlib import Path

P = Path(r"E:\duck_work\decel_fall\release_real.py")

OLD_A = '''        if has_cmd and not a.legacy_smoke:
            # v4+ 黑匣子: 回中 = walk 槽下 |cmd| 由 > DRIVE 掉到 ≤ BAND, 且 1.5 s 内在行驶。
            # 现役固件 (回中当拍就切) 下回中那一帧可能已经是 stand → 用前一帧 (最后一帧 walk) 当回中帧 (2026-12-14)。
            if m is not None and m <= BAND and m1 is not None and m1 > DRIVE and drive_t and fs[i]["wall"] - drive_t <= 1.5:
                k = i if p == "walk" else i - 1
                if str(fs[k].get("policy")) == "walk":
                    rel.append(k)
'''
NEW_A = '''        if has_cmd and not a.legacy_smoke:
            # v4+ 黑匣子, 滞回状态机 (2026-12-14 23:30 改): 原来要求 |cmd| 一拍之内从 > DRIVE 跳到 ≤ BAND,
            # 摇杆慢慢回中 / 回中后停在 0.05–0.10 之间的都漏掉 (第一次上机: 20 多次交接只认出 5 次)。
            # |cmd| > DRIVE → 行驶; 行驶中 |cmd| ≤ BAND 的第一帧 = 回中。回中那一帧可能已经是 stand (现役固件) → 用前一帧。
            if m is not None and m > DRIVE:
                driving, drive_t = True, fs[i]["wall"]
            elif driving and m is not None and m <= BAND:
                driving = False
                k = i if p == "walk" else i - 1
                if str(fs[k].get("policy")) == "walk":
                    rel.append(k)
'''

OLD_B = '''        r["t_down"] = next((x["wall"] - th for x in post if x.get("tilt") is not None and x["tilt"] > 30), None)
'''
NEW_B = '''        r["t_down"] = next((x["wall"] - th for x in post if x.get("tilt") is not None and x["tilt"] > 30), None)
        # 回中之后到下一次推杆 (|cmd| > DRIVE) 或记录结束: 这段有多长、里面摔没摔、交接后几秒出现 fallen / 倾角 >45°
        k3 = j + 1
        while k3 < len(fs) and not ((cmd_mag(fs[k3]) or 0.0) > DRIVE):
            k3 += 1
        dur_u = fs[k3 - 1]["wall"] - th
        r["until_cmd_s"] = dur_u
        r["fell_before_cmd"] = fallen_in(fs, j + 1, dur_u) if dur_u >= 1.0 else None
        r["t_fall"] = next((fs[x]["wall"] - th for x in range(j + 1, k3)
                            if fs[x].get("fallen") or "fallen" in str(fs[x].get("policy") or "")
                            or (fs[x].get("tilt") is not None and fs[x]["tilt"] > 45)), None)
'''

OLD_C = '''    drive_t = None
'''
NEW_C = '''    drive_t = None
    driving = False
'''

OLD_D = '''    out = dict(timestamp=time.strftime("%Y-%m-%d %H:%M:%S"), tag=a.tag, since=a.since, mode=mode, dwell_s=a.dwell, n_releases=n,
'''
NEW_D = '''    # ⑧ 回中后到下一次推杆之前 (用户没再碰摇杆的那一段): 摔没摔
    fc = [r for r in rows if r.get("fell_before_cmd") is not None]
    if fc:
        us = [r["until_cmd_s"] for r in fc]
        print("⑧ 回中后到下一次推杆之前 (n=%d; 时长 中位 %.1f s, 最短 %.1f / 最长 %.1f): 这段里摔 %d 次 = %.1f%%; 摔的发生在交接后 %.1f s (中位)" % (
            len(fc), med(us), min(us), max(us), sum(bool(r["fell_before_cmd"]) for r in fc), 100.0 * sum(bool(r["fell_before_cmd"]) for r in fc) / len(fc),
            med([r["t_fall"] for r in fc if r["t_fall"] is not None])))
    out = dict(timestamp=time.strftime("%Y-%m-%d %H:%M:%S"), tag=a.tag, since=a.since, mode=mode, dwell_s=a.dwell, n_releases=n,
'''

EDITS = [(OLD_A, NEW_A, "回中识别 滞回"), (OLD_B, NEW_B, "到下一次推杆之前"), (OLD_C, NEW_C, "driving 初值"), (OLD_D, NEW_D, "汇总 ⑧")]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    s = P.read_text(encoding="utf-8")
    if "elif driving and m is not None and m <= BAND:" in s:
        print("已打过, 不重复")
        return
    for old, new, what in EDITS:
        n = s.count(old)
        assert n == 1, "锚点 [%s] 应恰好 1 次, 实际 %d 次 —— 未做任何修改" % (what, n)
    bak = P.with_name(P.name + ".bak-v3-" + datetime.now().strftime("%Y%m%d-%H%M%S"))
    shutil.copy2(P, bak)
    for old, new, what in EDITS:
        s = s.replace(old, new)
    P.write_text(s, encoding="utf-8")
    py_compile.compile(str(P), doraise=True)
    t = P.read_text(encoding="utf-8")
    for key in ("elif driving and m is not None and m <= BAND:", 'r["fell_before_cmd"] = fallen_in(fs, j + 1, dur_u) if dur_u >= 1.0 else None',
                "\n    driving = False\n    for i in range(1, len(fs) - 1):", "⑧ 回中后到下一次推杆之前"):
        assert t.count(key) == 1, "落盘复核失败: %r 出现 %d 次" % (key.strip(), t.count(key))
    print("已打补丁: %s (备份 %s)" % (P.name, bak.name))


if __name__ == "__main__":
    main()
