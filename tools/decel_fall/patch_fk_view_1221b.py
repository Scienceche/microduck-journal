#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""补丁 (2026-12-21, 幂等): 回放标出事件窗口间断 + 时间参数支持小数秒。
为什么: 黑匣子按事件开 36 s 窗口, 窗口之间没有数据。翻跟头那次 (12-20 00:35:08) 倾角过线触发 fall, 窗口在翻滚中途就关了,
      下一段数据是 86 s 之后 —— 回放按帧序播放, 不标间断的话看着像“走着走着突然躺下”, 会误导 (自己就看错过一次)。
改法: bb_fk_view.build 给每帧记“距上一帧的间隔”, 超过 3 倍中位间隔的算间断; 画面标签 / 曲线断线 / 标题都标出来。
      parse_t 三个脚本统一支持 "MM-DD HH:MM:SS.5"。
备份: *.bak-1221-gap
用法: python decel_fall\patch_fk_view_1221b.py"""
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def patch(name, bak, pairs):
    p = HERE / name
    s = p.read_text(encoding="utf-8")
    if all(new in s for _, new in pairs):
        print("%s: 已经打过, 跳过" % name)
        return
    if not (HERE / bak).exists():
        shutil.copy2(p, HERE / bak)
        assert (HERE / bak).exists(), "备份没写成"
    for old, new in pairs:
        n = s.count(old)
        assert n == 1, "%s: 待替换文本出现 %d 次 (应为 1): %r" % (name, n, old[:70])
        s = s.replace(old, new)
    p.write_text(s, encoding="utf-8")
    print("%s: 已替换 %d 处, 备份 %s" % (name, len(pairs), bak))


PARSE_OLD = '    for fmt in ("%m-%d %H:%M:%S", "%H:%M:%S"):'
PARSE_NEW = '    for fmt in ("%m-%d %H:%M:%S.%f", "%H:%M:%S.%f", "%m-%d %H:%M:%S", "%H:%M:%S"):'

VIEW = [
    (PARSE_OLD, PARSE_NEW),
    ("def label_text(F):\n    return \"%s   策略 %s   支撑 %s   h = %s   倾角 %.1f°   最低电压 %s\" % (\n"
     "        time.strftime(\"%H:%M:%S\", time.localtime(F[\"wall\"])), F[\"policy\"], F[\"support\"],\n"
     "        (\"%.1f mm\" % (1000 * F[\"h\"])) if F[\"ok\"] else \"—\", F[\"tilt\"],\n"
     "        (\"%.2f V\" % F[\"vmin\"]) if F[\"ok\"] and np.isfinite(F[\"vmin\"]) else \"—\")",
     "def label_text(F):\n"
     "    base = \"%s   策略 %s   支撑 %s   h = %s   倾角 %.1f°\" % (\n"
     "        time.strftime(\"%H:%M:%S\", time.localtime(F[\"wall\"])), F[\"policy\"], F[\"support\"],\n"
     "        (\"%.1f mm\" % (1000 * F[\"h\"])) if F[\"ok\"] else \"—\", F[\"tilt\"])\n"
     "    if F.get(\"gap\"):                                  # 间断帧: 电压让位给间断提示 (640 px 宽的画面放不下两样)\n"
     "        return base\n"
     "    return base + \"   最低电压 %s\" % ((\"%.2f V\" % F[\"vmin\"]) if F[\"ok\"] and np.isfinite(F[\"vmin\"]) else \"—\")"),
    ("    frames = []\n    for t in range(i1 - i0):\n        boxes = []",
     "    frames = []\n"
     "    w = z[\"wall\"][i0:i1].astype(np.float64)\n"
     "    gap = np.concatenate([[np.nan], np.diff(w)])       # 距上一帧的间隔; 事件窗口之间会很大 (回放里必须标出来)\n"
     "    big = 3.0 * float(np.median(np.diff(w))) if len(w) > 2 else np.inf\n"
     "    for t in range(i1 - i0):\n        boxes = []"),
    ("                           support=names[sb] if sb >= 0 else \"-\", wall=float(z[\"wall\"][i0 + t]),",
     "                           support=names[sb] if sb >= 0 else \"-\", wall=float(z[\"wall\"][i0 + t]),\n"
     "                           gap=(float(gap[t]) if np.isfinite(gap[t]) and gap[t] > big else 0.0),"),
    ("    d.rectangle([8, 8, 8 + d.textlength(txt, font=fnt) + 14, 34], fill=(255, 255, 255))\n"
     "    d.text((15, 12), txt, fill=TEXT, font=fnt)\n    return img",
     "    warn = \"⚠ 间断 %.0f s\" % F[\"gap\"] if F.get(\"gap\") else \"\"\n"
     "    d.rectangle([8, 8, 8 + d.textlength(txt + warn, font=fnt) + 14, 34], fill=(255, 255, 255))\n"
     "    d.text((15, 12), txt, fill=TEXT, font=fnt)\n"
     "    if warn:\n"
     "        d.text((15 + d.textlength(txt, font=fnt), 12), warn, fill=(200, 30, 30), font=fnt)\n"
     "    return img"),
    ("                         h=round(f[\"h\"], 5), tilt=round(f[\"tilt\"], 2), policy=f[\"policy\"], support=f[\"support\"], wall=round(f[\"wall\"], 3))",
     "                         h=round(f[\"h\"], 5), tilt=round(f[\"tilt\"], 2), policy=f[\"policy\"], support=f[\"support\"], wall=round(f[\"wall\"], 3),\n"
     "                         gap=round(f[\"gap\"], 2))"),
    ("    cap = \"窗口 %s 起 %.1f s，%d 帧（%.0f Hz）；机身高度 %.1f–%.1f mm；模型 %s\" % (\n"
     "        t0, len(frames) * dt, len(frames), 1 / dt, 1000 * hs.min(), 1000 * hs.max(), Path(meta[\"model\"]).name)",
     "    gaps = [f[\"gap\"] for f in frames if f[\"gap\"]]\n"
     "    span = \"共 %.1f s\" % (frames[-1][\"wall\"] - frames[0][\"wall\"])\n"
     "    if gaps:\n"
     "        span += \"（含 %d 处事件窗口间断，最长 %.0f s；间断处回放不连贯）\" % (len(gaps), max(gaps))\n"
     "    cap = \"窗口 %s 起 %s，%d 帧（%.0f Hz）；机身高度 %.1f–%.1f mm；模型 %s\" % (\n"
     "        t0, span, len(frames), 1 / dt, 1000 * hs.min(), 1000 * hs.max(), Path(meta[\"model\"]).name)"),
    ("    txt = fmtTime(f.wall) + \"   策略 \" + f.policy + \"   支撑 \" + f.support + \"   h = \" + (1000*f.h).toFixed(1) + \" mm   倾角 \" + f.tilt.toFixed(1) + \"°\";",
     "    txt = fmtTime(f.wall) + \"   策略 \" + f.policy + \"   支撑 \" + f.support + \"   h = \" + (1000*f.h).toFixed(1) + \" mm   倾角 \" + f.tilt.toFixed(1) + \"°\";\n"
     "    if (f.gap > 0) { txt += \"   ⚠ 距上一帧 \" + f.gap.toFixed(0) + \" s (事件窗口间断)\"; }"),
    ("  for (i = 0; i < N; i++) { if (D.chart.tilt[i] === null) { started = false; continue; }",
     "  for (i = 0; i < N; i++) { if (D.chart.tilt[i] === null || F[i].gap > 0) { started = false; continue; }"),
    ("  for (i = 0; i < N; i++) { if (D.chart.h[i] === null) { started = false; continue; }",
     "  for (i = 0; i < N; i++) { if (D.chart.h[i] === null || F[i].gap > 0) { started = false; continue; }"),
    ("  x = X(st.i); g2.strokeStyle = \"#dc3c3c\"; g2.beginPath(); g2.moveTo(x, 0); g2.lineTo(x, CH-22); g2.stroke();",
     "  g2.strokeStyle = \"#c0392b\"; g2.fillStyle = \"#c0392b\"; g2.setLineDash([4,4]);\n"
     "  for (i = 1; i < N; i++) { if (F[i].gap > 0) { x = X(i); g2.beginPath(); g2.moveTo(x, 0); g2.lineTo(x, CH-22); g2.stroke(); g2.setLineDash([]);\n"
     "    g2.fillText(\"间断 \" + F[i].gap.toFixed(0) + \" s\", Math.min(x + 4, CW - 80), 30); g2.setLineDash([4,4]); } }\n"
     "  g2.setLineDash([]);\n"
     "  x = X(st.i); g2.strokeStyle = \"#dc3c3c\"; g2.beginPath(); g2.moveTo(x, 0); g2.lineTo(x, CH-22); g2.stroke();"),
]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    patch("bb_fk_view.py", "bb_fk_view.py.bak-1221-gap", VIEW)
    patch("fk_timeline.py", "fk_timeline.py.bak-1221-gap", [(PARSE_OLD, PARSE_NEW)])
    patch("bb_fk_replay.py", "bb_fk_replay.py.bak-1221-gap", [(PARSE_OLD, PARSE_NEW),
           ('    """"HH:MM:SS" 或 "MM-DD HH:MM:SS" → epoch (本机时区)。"""',
            '    """"HH:MM:SS" 或 "MM-DD HH:MM:SS" (可带小数秒) → epoch (本机时区)。"""')])
    return 0


if __name__ == "__main__":
    sys.exit(main())
