#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""给 patch_journal_sec8.py 加 §8.20 (2026-12-14 18:25): run17t 评完; 漏看的一层「栽一下」; 候选排序更正; run17u / run17v 开训。可重复执行。

做什么:
  ① 生成脚本: 加 import re; 在 cand_summary_table() 之前插入表函数 (_lurch_rows / lurch_table_md / run17t_table_md / boost_table_md) 与 run17u/v 的状态、启动证据函数;
  ② §8.18 (5) 候选横向表加一列"交接后栽一下 >30°"(三种噪声);
  ③ §8.19 那段之后插入 SEC820 (正文; 表和 run17u/v 的状态、证据全部从文件现生成);
  ④ README:「🔄 在训」行、「待做 ①」三处、「步态/站立」行。
锚点都取自生成脚本现有原文 (patch_sec819.py 打完之后的状态); 逐条 assert。
"是否已打过"一律先看新串 (patch_run17u_env.py 栽过的坑: 新串 = 旧串 + 插入, 打完之后旧串还在)。
"""
import py_compile
import shutil
import sys
from datetime import datetime
from pathlib import Path

P = Path(r"E:\duck_work\decel_fall\patch_journal_sec8.py")

J_ANCHOR = 's = J.read_text(encoding="utf-8")\n# ① 7.3 标题下加更正指引\n'
R_ANCHOR = 'R.write_text("\\n".join(lines), encoding="utf-8")\nprint("README patched")\n'
G_RE_OLD = 'import json\nimport shutil\n'
G_RE_NEW = 'import json\nimport re  # 2026-12-14 18:25 (§8.20): 表函数 / 状态函数要从日志里抓行\nimport shutil\n'
G_ANCHOR = ('# ================= 2026-12-14 11:37 (§8.18): 起身两档补量; r17s_250 干净噪声维; run17t 开训; 上机出数脚本; 候选横向表 =================\n'
            'def cand_summary_table():\n')
G_HEAD_OLD = ('    out = ["| 策略 | 交接电池（训练噪声）摔 / 翻转 | 实测范围内环路 4 变体：链摔最大 / 接手最大（已测 n/4） | 起身最低成功率：标称 ｜ 增益×2 + 延迟 12 步 | 预测跳变 摔 / 没摔 |",\n'
              '           "|---|---|---|---|---|"]\n')
G_HEAD_NEW = ('    out = ["| 策略 | 交接电池（训练噪声）摔 / 翻转 | 实测范围内环路 4 变体：链摔最大 / 接手最大（已测 n/4） | 起身最低成功率：标称 ｜ 增益×2 + 延迟 12 步 | 预测跳变 摔 / 没摔 | 交接后“栽一下”>30°：无额外 ｜ 有色σ4 ｜ 白σ2.5 |",\n'
              '           "|---|---|---|---|---|---|"]\n')
G_ROW_OLD = '        out.append("| %s | %s | %s | %s ｜ %s | %s |" % (label, bat, loop, gm("nominal"), gm("kp2_lag12"), stt))\n'
G_ROW_NEW = ('        _r = _lt.get(stem)      # 2026-12-14 18:25 (§8.20): 交接后"栽一下"的比例 —— 与真机摔率对得上的那个量 (§8.20 (3))\n'
             '        _lr = " ｜ ".join(("%.1f%%" % _r["over30"][t]) if (_r and _r["over30"].get(t) is not None) else "—" for t in ("base", "col4", "w25"))\n'
             '        out.append("| %s | %s | %s | %s ｜ %s | %s | %s |" % (label, bat, loop, gm("nominal"), gm("kp2_lag12"), stt, _lr))\n')
G_LT_OLD = '    step = json.loads(sp.read_text(encoding="utf-8"))["models"] if sp.is_file() else {}\n'
G_LT_NEW = G_LT_OLD + '    _lt = {r_["stem"]: r_ for r_ in _lurch_rows()}\n'

HELPERS = r'''# ================= 2026-12-14 18:25 (§8.20): 表函数 + run17u/v 状态 (都从结果文件 / 日志现生成) =================
DW = Path(r"E:\duck_work")
RUNS = Path(r"E:\duck_work\microduck_rl\logs\rsl_rl\microduck_stand")


def _lurch_rows():
    """decel_fall/lurch_table.json (show_lurch_table.py 汇总 handover_tilt_trace.py 的 screen_base / screen_col4 / screen_w25 三次结果)。"""
    _p = Path(r"E:\duck_work\decel_fall\lurch_table.json")
    return json.loads(_p.read_text(encoding="utf-8")) if _p.is_file() else []


def _lurch_cells(d):
    return " ｜ ".join(("%.1f%%" % d[t]) if (d and d.get(t) is not None) else "—" for t in ("base", "col4", "w25"))


def lurch_table_md():
    """§8.20 (3): 全部候选的 仿真判摔率 与 交接后“栽一下”(最大倾角 >30° / >45°) 的比例, 三种噪声。"""
    rows = _lurch_rows()
    if not rows:
        return "（lurch_table.json 还没有）"
    out = ["| 策略 | 仿真判摔率：无额外 ｜ 有色σ4 ｜ 白σ2.5 | 栽一下 >30°：无额外 ｜ 有色σ4 ｜ 白σ2.5 | 栽一下 >45°：无额外 ｜ 有色σ4 ｜ 白σ2.5 |",
           "|---|---|---|---|"]
    for r in rows:
        out.append("| %s | %s | %s | %s |" % ("在役件" if r["stem"] == "deployed" else r["stem"], _lurch_cells(r["fell"]), _lurch_cells(r["over30"]), _lurch_cells(r["over45"])))
    return "\n".join(out)


def run17t_table_md():
    """§8.20 (1): run17t 六个存点 + 两个参照 —— 交接电池 (训练噪声) / 栽一下 / 实测范围内环路 / 起身两档 / 预测跳变。没量的写“—”。"""
    _DF = Path(r"E:\duck_work\decel_fall")
    _lt = {r_["stem"]: r_ for r_ in _lurch_rows()}
    _sp = _DF / "handover_step.json"
    _step = json.loads(_sp.read_text(encoding="utf-8"))["models"] if _sp.is_file() else {}
    _inside = [("probe", "base 训练口径"), ("probe", "舵机 kp ×2.0"), ("probe", "执行器延迟 6-12 步"), ("probe_noise", "速度观测噪声 σ2.5")]
    out = ["| 存点 | 电池（训练噪声）摔 / 翻转 | 栽一下 >30°：无额外 ｜ 有色σ4 ｜ 白σ2.5 | 实测范围内环路 链摔 / 接手 最大 | 起身最低：标称 ｜ 增益×2+延迟12 | 预测跳变 摔 / 没摔 |",
           "|---|---|---|---|---|---|"]
    for stem in ["deployed", "r17q_750"] + ["r17t_%d" % it for it in (250, 500, 750, 1000, 1250, 1499)] + ["r17s_1499"]:
        bp = _DF / ("verify_handover_reset_1.0-8.0_1_256.json" if stem == "deployed" else "handover_battery_%s_1.0-8.0_1_256.json" % stem)
        b = (json.loads(bp.read_text(encoding="utf-8")).get("battery_交接态") or {}) if bp.is_file() else {}
        bat = "%.1f%% / %.0f%%" % (b.get("fell_pct", float("nan")), b.get("chat_flip_pct", float("nan"))) if b else "—"
        vp = VD / ("verdict_%s.json" % stem)
        loop, gu = "—", {}
        if vp.is_file():
            v = json.loads(vp.read_text(encoding="utf-8"))
            ch, cp = [], []
            for sec, name in _inside:
                r_ = ((v.get(sec) or {}).get("rows") or {}).get(name)
                if r_ and "chain_fell" in r_:
                    ch.append(max(r_["chain_fell"]))
                    cp.append(max(r_["cap_fell"]))
            loop = ("%.1f%% / %.1f%%（%d/4）" % (max(ch), max(cp), len(ch))) if ch else "—"
            gu = v.get("getup") or {}

        def _gm(c, _gu=gu):
            g = _gu.get(c) or {}
            return ("%.0f%%" % min(g["getup_success_pct"].values())) if g else "—"
        st = _step.get("deployed(在役)" if stem == "deployed" else stem) or {}
        stt = "%.2f / %.2f" % (st["减速摔"]["p50"], st["没摔"]["p50"]) if st.get("减速摔") and st.get("没摔") else "—"
        out.append("| %s | %s | %s | %s | %s ｜ %s | %s |" % ("在役件" if stem == "deployed" else stem, bat, _lurch_cells((_lt.get(stem) or {}).get("over30")), loop, _gm("nominal"), _gm("kp2_lag12"), stt))
    return "\n".join(out)


def boost_table_md():
    """§8.20 (5): 行驶后松杆 → 立即切 stand 槽 (decel_fall/boost_quality.py): 摔% / 最大倾角中位 / 停稳时间中位, Δv 0.1 与 0.2 两档, 标称与有色σ4。"""
    _DF = Path(r"E:\duck_work\decel_fall")
    out = ["| 策略 | 标称：+0.1 · +0.2（摔 / 最大倾角中位 / 停稳时间中位） | 有色σ4：+0.1 · +0.2 |", "|---|---|---|"]
    for stem in ("deployed", "r17q_750", "r17t_750", "r17t_1250", "r17t_1499", "r17s_1499"):
        p = _DF / ("boost_quality_%s.json" % stem)
        if not p.is_file():
            continue
        rows = {r_["variant"]: r_ for r_ in json.loads(p.read_text(encoding="utf-8"))["rows"]}
        cells = []
        for vk in ("base", "col4"):
            r_ = rows.get(vk)
            b = [x for x in (r_ or {}).get("results", []) if "切stand槽" in x["name"]]
            cells.append("  ·  ".join("%g%% / %.0f° / %s" % (x["fell_pct"], x["max_tilt_p50"], ("%.2fs" % x["stop_s_p50"]) if x["stop_s_p50"] is not None else "未停") for x in b) if len(b) == 2 else "—")
        out.append("| %s | %s | %s |" % ("在役件" if stem == "deployed" else stem, cells[0], cells[1]))
    return "\n".join(out)


def _run_log(tag):
    d, log = DW / ("run17%s_dir.txt" % tag), DW / ("train_run17%s.log" % tag)
    name = d.read_text(encoding="utf-8").strip() if d.is_file() else ""
    t = log.read_text(encoding="utf-8", errors="replace") if log.is_file() else ""
    return name, t


def run_status_md():
    """§8.20 (6) 与 README「在训」行共用: run17u / run17v 开没开、跑到第几迭代、落了几个存点、训练里"栽一下即终止"的触发比例。只读文件。"""
    out = []
    for tag in ("u", "v"):
        name, t = _run_log(tag)
        if not name:
            out.append("run17%s：%s" % (tag, "正在起" if t else ("排在 run17u 之后串行，还没起" if tag == "v" else "还没起")))
            continue
        its = re.findall(r"Learning iteration (\d+)/", t)
        lur = re.findall(r"Episode_Termination/handover_lurch:\s+([-\d.e]+)", t)
        run = RUNS / name
        ck = sorted(run.glob("model_*.pt"), key=lambda p: int(p.stem.split("_")[1])) if run.is_dir() else []
        done = DW / ("launch_run17%s.out" % tag)
        dtxt = done.read_text(encoding="utf-8", errors="replace") if done.is_file() else ""
        fin = ("已跑完" if ("%s_EXIT rc=0" % tag.upper()) in dtxt else "异常结束") if ("%s_EXIT rc=" % tag.upper()) in dtxt else "在训"
        out.append("**run17%s %s**（目录 `%s`；迭代 %s / 1500，存点 %d 个%s）" % (
            tag, fin, name, its[-1] if its else "0", len(ck), ("，训练里交接态起步被“栽一下即终止”判掉的比例最近 %.2f" % float(lur[-1])) if lur else ""))
    return "；".join(out)


RUN_EVIDENCE_KEYS = [  # (叫什么, 日志里的前缀) —— 逐字取自 train_run17t.log 的原行
    ("增益随机化", "[mdp] run17k: actuator kp randomization ON"),
    ("延迟随机化", "[mdp] run17m: actuator command-delay randomization ON"),
    ("速度观测噪声", "[mdp] run17n: actor joint_vel obs noise"),
    ("交接态重置", "[mdp] run17s: set_handover_state active"),
    ("动作变化率惩罚", "[mdp] run17s: action_rate_l2 weight fixed at"),
    ("栽一下即终止", "[mdp] run17u: handover_lurch termination active"),
    ("载入的存点", "[INFO]: Loading model checkpoint from:"),
    ("热启动", "[mdp] Patch 5: WARM START from"),
]


def run_evidence_md(tag):
    """守则 §5: 启动证据 = 日志原行。每一项要么给出 train_run17<tag>.log 里的原行, 要么写“缺”。"""
    _name, t = _run_log(tag)
    if not t:
        return "run17%s：日志还没有" % tag
    parts = []
    for label, key in RUN_EVIDENCE_KEYS:
        m = re.search(re.escape(key) + r"[^\n]*", t)
        parts.append("%s：%s" % (label, ("`%s`" % m.group(0).strip()[:170]) if m else "**缺**"))
    return "run17%s —— " % tag + "；".join(parts)

'''

J_BLOCK = r'''# ================= 2026-12-14 18:25 (§8.20): run17t 评完; 「栽一下」; 候选更正; run17u/v =================
# (表函数 / 状态函数在 HELPERS 里, 由上面 G_ANCHOR 那一处插到 cand_summary_table() 之前 —— 第一版在这里又拼了一份, 回读断言 count == 2 拦住了)
SEC820 = r"""### 8.20 17:28–18:40：run17t 评完；漏看的一层 ——“栽一下”；候选排序更正；run17u / run17v 开训

**(1) run17t 六个存点评完**（17:28，队列 4）。全部数字见下表（每次从结果文件现生成）：

@@RUN17T_TABLE@@

按仿真判摔率读，run17t 每个存点都很好：0–1.6%，实测范围内环路 4 变体里 750 / 1250 / 1499 全过，起身标称档 ≥ 91%（750 的第二档也过：100 / 100 / 90.6 / 100 / 100），
预测跳变 0.25–0.28（在役件 0.38）。**但这张读法漏了一层，见 (3)。**

**(2) 探针第一次 rc=1 的原因（工具问题，结果没被污染，已修）**。12:44 起几乎每个存点的第一次环路探针都在第 10 个变体退出（“已有 9/13 变体”），重试就过。
报错原文一直被重试的日志盖掉；17:35 给 `stand_slot_verdict.py` 加了“失败日志另存”，再用 r17t_1499 的副本从头复现（`verdicts/probe__diag_r17t_1499.fail-175023.log`）：
`Warp CUDA error 2: out of memory` → `RuntimeError: Failed to allocate 353894400 bytes on device 'cuda:0'`，出在 `build_env` 建 576 个 env 的时候。
原因：`decel_capture_gate.run` / `chatter` 结尾只有 `del` + `empty_cache()`，环境对象之间是循环引用，不 `gc.collect()` 不释放 → 同一进程里前面变体的显存越积越多。
修法：`patch_loop_probe_gc.py`（每片跑完 `gc.collect()` + `empty_cache()`，并打一行 `[mem]` 显存余量）。出事的变体没写盘，已有的数不受影响；代价是每个存点多等了约 4.5 分钟。

**(3) 漏看的一层 ——“栽一下”**。
- 起因：`show_battery_full.txt`（17:44）把交接电池的**全部字段**排开。以前只看了摔 / 翻转 / 抖动三列，“最大倾角中位”漏了：大噪声条件下
  在役件 39°、r17q_750 51°、r17t_250 / 500 / 750 是 59 / 55 / 54°、r17t_1250 / 1499 是 16 / 17°、run17s 9–10°，而摔率都只有 0–13%。
- 轨迹（`handover_tilt_trace_base.log`，同一批真机交接态、**无额外噪声**、各策略种子相同）：分布是双峰的 —— 要么 ≤ 10°，要么栽到 50–70° 再回来。
  交接后最大倾角 >45° 的比例：在役件 9.4%（判摔 2.3%）、r17q_750 47.3%（判摔 0.4%）、r17t_750 48.8%（0%）、r17t_1250 19.1%（0%）、r17t_1499 29.7%（0.4%）、run17s_1499 3.1%（0.8%）。
  峰值出现在交接后第 18–22 步（0.36–0.44 s），九成是前倾，与交接瞬间的速度强相关（秩相关 0.4–0.67）。中位数在双峰之间跳，所以上一条里的“16 / 17°”不代表 r17t_1250 / 1499 不栽。
- 动作（`handover_lurch_pose_base.log`）：栽的那些是**迈一大步接住** —— 最大倾角那一帧有一只脚抬离地 2–7 cm（85–98%），头部最低点都没碰到地（0%），之后 0.3–0.5 s 内回到直立。不是嘴着地，也不是腿不动硬顶。
- **真机对照（`real_tilt_after.txt`，104 次去重松杆的黑匣子）**：交接后 1.5 s 内倾角超过 30° 的一共 13 次，**13 次全部倒地后没再起来**（8 次 0.6 s 内栽到 60° 以上；另 5 次原来归在“没摔”，是 1.1–1.3 s 后才倒的）；没摔的 91 次最大倾角都 ≤ 28°（p50 7.6°、p90 14.4°）。
  **真机上没有“栽过去又救回来”。** 仿真判摔要“倾角 >45° 持续 0.5 s”，“迈一大步、栽过 45°、零点几秒拉回来”因此算没摔。
- 对得上：在役件在仿真里“栽一下”占 9.8%，真机松杆摔 13/104（8 次在交接后 0.6 s 内）。所以与真机摔率对得上的离线量是**“交接后栽一下的比例”**，不是仿真判摔率。
- 全量筛选（18:20，`handover_tilt_trace.py` 对 24 个存点各跑三种噪声，`show_lurch_table.py` → `lurch_table.txt`）：

@@LURCH_TABLE@@

- 读数：① “栽一下”少的只有 run17s 一脉（三种噪声 2.7–9.4%）；② “栽一下”多与训练时**有增益 / 延迟随机化**强相关 ——
  没有的在役件 / r17n_500 / run17s 是 3.5–10.5%（无额外噪声），有的 r17k / r17m / r17q / r17r / run17t 全是 24–52%。推测：延迟 / 增益变化大时“站稳”做不到那么准，
  策略就转去学“迈一大步接住”；奖励里没有一项专门罚它（站立类奖励在栽的那十几拍归零，比真摔一次便宜一个数量级）。③ 噪声敏感性：在役件 无额外 9.8% → 白σ2.5 20.3% → 有色σ4 41.4%；
  run17s 三种都在 2.7–9.4%。真机 8–12% 落在“无额外”与“白σ2.5”之间。

**(4) 候选排序更正（撤回 8.18 (5)、8.19 (4) 的结论）**。
- 撤回：“r17q_750 是唯一全过的候选 / 2×2 对照的候选 stand”。它的低摔率有一部分是靠“栽一下”换来的（r17q_750 三种噪声 48–61%，r17q 整脉 25–61%，都高于在役件的 10–41%）。
  **推断**：按真机“栽过 30° 即摔”的规律，r17q_750 / run17t 整脉上机大概率比在役件更容易摔。依据只有两条（在役件仿真栽 10% ↔ 真机摔 8–12%；真机 13/13），是推断不是定论。
- 现在：**上机 2×2 对照的候选 stand 改为 run17s_1250 / 1499**（“栽一下”2.7–4.3%，在役件 9.8–41.4%；预测跳变 0.25–0.27；起身标称 91–95%）。代价：实测范围内环路有个别项不过门 ——
  1499：执行器延迟 6–12 步（链摔 12.5%、接手 29.2%）；1250：舵机 kp×2 链摔 12.5%、延迟 6–12 接手 22.9%。增益 / 延迟裕度与在役件同量级、略好（在役件最大链摔 20.8% / 接手 39.6%），不如 r17q / run17t 一脉。真机等效延迟 ≲ 6 步，这一项的风险等上机量。
- 旧结论里仍然成立的部分：探针延迟泄漏的更正、开环门作废、仿真闭合回路分不出真机摔 / 不摔的状态（8.17）。

**(5) 行驶后松杆 → 立即切 stand 槽**（`boost_quality.py`，walk 复合体按 0.3 m/s 走 2.5 s，松杆瞬间再加 Δv 后切 stand 槽；每格 = 摔% / 最大倾角中位 / 停稳时间中位）：

@@BOOST_TABLE@@

这一组里标称条件下各策略都不怎么摔（在役件 0%），复现不出真机的 8–12%；有色σ4 下在役件 18.8–25.0%、r17t_750 27.1–37.5%。
同一组“不切、继续用 walk 复合体”在标称变体里摔 56–60%（`verdicts/probe_r17s_250.log` 第 466–469 行）—— 所以“松杆后交给会站立的策略”这个方向是对的，问题在交接本身。

**(6) run17u / run17v 开训**（`E:\duck_work\launch_run17u.py` / `launch_run17v.py`；训练任务补丁 `patch_run17u_env.py`）。
- 新规则：交接态起步的 env 复位后 2 s 内躯干倾角 >30° 就终止（“栽一下 = 摔”，与真机一致）；只动交接态起步的 env，起身训练不受影响；不设 `MICRODUCK_HANDOVER_LURCH_DEG` 时完全不生效。
  干跑（`verify_handover_lurch.py`）：r17t_750 触发 46.9%、在役 27.0%、run17s_1499 3.1%，与轨迹统计的量级一致；触发时交接标记全为真、没有复位后第一拍就触发的；交接概率 0.25 时标记数 82 → 58 不积累。
- 配方：都从 **run17s_1499**（不栽的那一脉）热启动，加 run17t 的增益 / 延迟 / 噪声随机化 + 交接态重置池 + 动作变化率惩罚固定 −0.6 + 新规则，1500 迭代。
  **run17u** 随机化范围同 run17t（增益 0.8–3.0×、延迟 3–12 步）；**run17v** 收窄到真机实测范围 + 余量（增益 0.8–2.0×、延迟 3–8 步），在 run17u 之后串行。
- 状态：@@RUN_STATUS@@
- 启动证据（守则 §5，日志原行）：@@RUN_EVIDENCE@@
- 验收：主指标 = 交接后“栽一下”的比例（三种噪声），目标 ≤ run17s（3–9%）且实测范围内环路 4 变体链摔 ≤5% / 接手 ≤10%（run17s 做不到的那一项）、起身标称档 ≥70%。
- 出过的错：`patch_run17u_env.py` 第一版不满足“可重复执行”，第二次运行把三处插入又插了一遍（行为不变；`patch_run17u_dedupe.py` 去重、脚本已修）；
  第二次运行给 env cfg 做备份时文件名与第一次同秒，把原始备份覆盖成了“打过一次”的版本 —— 已按文本重建（`patch_run17u_orig_backup.py`）。
  回退路径：`mdp.py` ← `mdp.py.bak-run17u-20261214-180735`；`microduck_standup_env_cfg.py` ← `microduck_standup_env_cfg.py.bak-run17u-20261214-180736-original.py`。
- 队列 4 于 18:04 停掉（剩下的都是 r17q / r17r 一脉的旧存点，噪声维数字现在价值不大）；run17u / run17v 的存点要按新主指标重写评测流程后再评。

**(7) 判据更改 —— 待用户确认**（没有擅自改）：① 离线主指标增加“交接后栽一下的比例”（交接态起步 1.5 s 内最大倾角 >30°），以在役件为参照；
② 环路门只看实测范围内的 4 个变体（标称 / kp×2 / 执行器延迟 6–12 / 白噪声σ2.5），kp×3.2 / 延迟 12 步降为余量；③ 起身第二档（增益×2 + 延迟 12 步）降为余量；
④ “真机输入开环翻转 ≤ 1/8”作废（8.17 (3)）；⑤ 门槛附近 ±3% 记“临界”。离线数字仍然只是“上机资格”，真机行为评测才是裁判。
"""
SEC8 = SEC8.replace("<!-- SEC8-END -->", "\n" + SEC820.rstrip("\n") + "\n<!-- SEC8-END -->")
SEC8 = SEC8.replace("@@RUN17T_TABLE@@", run17t_table_md()).replace("@@LURCH_TABLE@@", lurch_table_md())
SEC8 = SEC8.replace("@@BOOST_TABLE@@", boost_table_md()).replace("@@RUN_STATUS@@", run_status_md())
SEC8 = SEC8.replace("@@RUN_EVIDENCE@@", run_evidence_md("u") + "<br>" + run_evidence_md("v"))
'''

R_A_OLD = r'**r17q_750 目前唯一全过**：起身两档都过（标称 100/100/92/100/100；增益×2 + 延迟 12 步 100/100/91/100/100 —— 在役件这一档只有 0–8%）、实测范围内环路变体全过、交接电池摔 0.4–0.8%（在役件 2–13%）、预测跳变 0.31（在役件 0.38）→ 2×2 对照里的“候选 stand”。'
R_A_NEW = (r'**§8.20 更正：r17q_750 不再是候选** —— 它的低摔率有一部分靠“迈一大步、躯干栽过 45° 再拉回来”换来的'
           r'（交接后“栽一下”>30° 的比例 48–61%，在役件 10–41%），而真机上栽过 30° 的 13 次松杆全部倒地、无一救回。'
           r'**上机 2×2 对照的候选 stand 改为 run17s_1250 / 1499**（“栽一下”2.7–4.3%，在役件 9.8–41.4%；代价：实测范围内环路有个别项不过门 —— 1499 延迟 6–12 步、1250 kp×2 与延迟接手）。'
           r'**离线主指标增加“交接后栽一下的比例”，待用户确认。**')
R_B_OLD = r'run17s 已跑完并评完六个存点（§8.19：交接电池翻转 21–30%、预测跳变 0.25–0.27，但实测范围内 kp×2 / 延迟 6–12 链摔 6–12.5%，无增益 / 延迟裕度 —— 单独换上不是明确升级）；**run17t 14:21 跑完**（两者叠加；1250 / 1499 的预测跳变 0.25，已到 run17s 的水平），队列 4 逐个评存点（约 18:00 评完）。'
R_B_NEW = (r'run17s / run17t 都已评完（§8.19 / §8.20：run17t 六个存点“栽一下”24–52%，整脉只有 run17s 不靠栽）。'
           r'**run17u / run17v 在训**（从 run17s_1499 出发加增益 / 延迟随机化，并在训练里把“交接态起步 2 s 内倾角 >30°”当摔处理；v 的随机化范围收窄到真机实测范围 + 余量，§8.20 (6)）。')
R_C_OLD = r'**r17q_750（§8.18）：起身两档都过**（增益×2 + 延迟 12 步那档 100/100/91/100/100，在役件 0–8%）、实测范围内环路变体全过、交接电池摔 0.4–0.8% → 上机 2×2 对照的候选 stand；**run17t 11:19 开训**（r17q_750 热启动 + 交接态重置池 + 三维随机化）。'
R_C_NEW = (r'**§8.20 更正：r17q_750 / run17t 整脉不选** —— 低摔率有一部分靠“迈一大步、躯干栽过 45° 再拉回来”（交接后“栽一下”24–61%，在役件 10–41%），'
           r'而真机上栽过 30° 的 13 次松杆全部倒地；**上机候选 stand 改为 run17s_1250 / 1499**（“栽一下”2.7–4.3%）。'
           r'**run17u / run17v 在训**（从 run17s_1499 出发加增益 / 延迟随机化 + 训练里“栽一下 = 摔”）。')
R_T_OLD = r'队列 4 逐个评存点（§8.19）**'
R_T_NEW = r'六个存点 17:28 评完（§8.20：整脉都靠“栽一下”，不选）**'
R_Q_OLD = r'run17p（阻尼维度）不启动。'
R_Q_NEW = r'run17p（阻尼维度）不启动。**18:04 队列 4 已停**（剩下的都是同一脉的旧存点）。@@RUN_STATUS@@（§8.20 (6)）。'

R_BLOCK = (r'''# ---- 2026-12-14 18:25 (§8.20): 「栽一下」; 候选更正; run17u/v 在训 (放在最后, 覆盖前面同一行的改写) ----
replace_sub(
    "  - 待做：① ",
    ''' + repr(R_A_OLD) + r''',
    ''' + repr(R_A_NEW) + r''')
replace_sub(
    "  - 待做：① ",
    ''' + repr(R_B_OLD) + r''',
    ''' + repr(R_B_NEW) + r''')
replace_sub(
    "  - 待做：① ",
    r"队列 4 自动跑，结果 `decel_fall\q4.log`。上机必须用户在场。",
    r"评测队列 4 已于 18:04 停（§8.20）；run17u / run17v 的存点按新主指标重写评测流程后再评。上机必须用户在场。",
    optional=True)
replace_sub(
    "  - 🔄 在训（12-14）：",
    ''' + repr(R_T_OLD) + r''',
    ''' + repr(R_T_NEW) + r''')
replace_sub(
    "  - 🔄 在训（12-14）：",
    ''' + repr(R_Q_OLD) + r''',
    (''' + repr(R_Q_NEW) + ''').replace("@@RUN_STATUS@@", run_status_md()))
replace_sub(
    "| 步态/站立（kissqy 自训模型） |",
    ''' + repr(R_C_OLD) + r''',
    ''' + repr(R_C_NEW) + r''')
''')

G_EDITS = [
    (G_RE_OLD, G_RE_NEW),
    (G_ANCHOR, HELPERS + G_ANCHOR),
    (G_HEAD_OLD, G_HEAD_NEW),
    (G_ROW_OLD, G_ROW_NEW),
    (G_LT_OLD, G_LT_NEW),
]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    s = P.read_text(encoding="utf-8")
    if "SEC820" in s:
        print("已打过, 不重复")
        return
    assert s.count(J_ANCHOR) == 1 and s.count(R_ANCHOR) == 1 and "SEC819" in s, (s.count(J_ANCHOR), s.count(R_ANCHOR), "SEC819" in s)
    for old, new in G_EDITS:                       # 新串都以旧串开头或结尾 → 先看新串
        assert new in s or old in s, old[:50]
    todo = [(o, n) for o, n in G_EDITS if n not in s]
    for old, new in todo:
        assert s.count(old) == 1, (old[:50], s.count(old))
        s = s.replace(old, new)
    s = s.replace(J_ANCHOR, J_BLOCK + "\n" + J_ANCHOR).replace(R_ANCHOR, R_BLOCK + "\n" + R_ANCHOR)
    assert s.index("SEC819 = r\"\"\"### 8.19") < s.index("SEC820 = r\"\"\"### 8.20") < s.index(J_ANCHOR)
    assert s.index("def _lurch_rows():") < s.index("def cand_summary_table():") < s.index("SEC818 = r")
    assert s.count('.replace("@@RUN_STATUS@@", run_status_md())') == 2 and s.count('.replace("@@RUN_EVIDENCE@@", run_evidence_md') == 1
    assert "@@RUN_STATUS@@" in s and "@@RUN_EVIDENCE@@" in s and "@@LURCH_TABLE@@" in s
    bak = P.with_name(P.name + ".bak-sec820-" + datetime.now().strftime("%Y%m%d-%H%M%S"))
    shutil.copy2(P, bak)
    P.write_text(s, encoding="utf-8")
    py_compile.compile(str(P), doraise=True)
    t = P.read_text(encoding="utf-8")
    assert t.count("SEC820 = r\"\"\"### 8.20") == 1 and t.count("def lurch_table_md") == 1 and t.count("def run_status_md") == 1
    for _o, n in G_EDITS:
        assert t.count(n) == 1, n[:40]
    print("已打补丁: %s (备份 %s; 生成脚本 %d 处)" % (P, bak.name, len(todo)))


if __name__ == "__main__":
    main()
