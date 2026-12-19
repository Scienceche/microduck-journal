#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""12-20 头微抖归因的 README / 记录补记 (2026-12-20 01:05 写)。幂等: 每处替换先看“新文本在不在”, 在就跳过。
  ⚠️ 第 4 项第一版把更正说明插错了位置 (锚点句在摘要第 4 条里也有一份) —— 位置由 patch_journal_1220c.py 纠正。
  1) README 标题日期 12-19 → 12-20 (当前状态 / 待办事项);
  2) README「步态/站立」行: 更正“起身 6/6 自恢复”的口径 + 追加“头微抖归因”一格 (标记 MARK2);
  3) README 待办: 在「鸭子热点收尾」条目后插入「静站时头左右微抖」条目 (标记 MARK3);
  4) 下午复盘记录: 13:34:20 小节标题、一条更正说明 (MARK4)、摘要与“起身策略 6/6”两句补注。
用法: python decel_fall\patch_journal_1220b.py   (用 -W error 跑; 先备份到 decel_fall\journal_bak)"""
import shutil
import sys
from datetime import datetime
from pathlib import Path

JR = Path(r"E:\c1349\复刻microduck\microduck-journal")
README = JR / "README.md"
REVIEW = JR / "docs" / "调试记录-2026-12-20-下午遥控黑匣子复盘.md"
BAK = Path(r"E:\duck_work\decel_fall\journal_bak")

# ---- README ----
H1_OLD, H1_NEW = "## 当前状态（2026-12-19）", "## 当前状态（2026-12-20）"
H2_OLD, H2_NEW = "## 待办事项（2026-12-19，每次同步时更新）", "## 待办事项（2026-12-20，每次同步时更新）"
ROW_OLD = "起身 6/6 自恢复。下次上机先 `session_tap.py start`。"
MARK2 = "12-20 头左右微抖归因（详见 12-20 静站头微抖归因 记录）"
ROW_NEW = (
    "起身 6/6 自恢复（另：13:34:20 那次 23 s 后已重新站直，起身途径不明，不计入）。下次上机先 `session_tap.py start`。"
    " **" + MARK2 + "**：是 stand 策略的**闭环共振**（12-14 那条静站共振线；两晚 8 段静站逐段主频 5.6–6.0 Hz，"
    "头偏航位置峰峰约 1°、八成方差在 5–7 Hz、落后指令 4 帧；14 个关节的指令上都有，腿跟不动所以只看得见头），"
    "**不是观测没滤波**：四路传感全冻结、只剩上一拍动作时带内纹波剩 43% / 33%（相关 0.97），冻住上一拍动作时相关约 0，"
    "策略对上一拍动作的雅可比 |λ| ≤ 0.43 —— 策略记忆与头的真实运动反馈缺一不可，给输入加滤波只是加延迟。"
    "训练侧 `action_rate_l2` 对全部 14 关节生效，但这个幅度下每拍代价约 1e-5（专门加码的 `neck_action_rate_l2` 2026-07 被砍）。"
    "**没动任何部署**；可选：下次重训 stand 时加头颈专用动作变化率惩罚（治本）/ 在役包重建时打开头低通 α≈0.2（治标，走 stand 槽 gate）/ 先不管 —— 等用户拍板。"
)
TODO_ANCHOR = "- [ ] **鸭子热点收尾"
MARK3 = "静站时头左右微抖（12-20 静站头微抖归因 记录）"
TODO_NEW = (
    "- [ ] **" + MARK3 + "—— 等用户拍板走哪条**：① 治本：下次重训 stand 时给头颈关节加专用动作变化率惩罚（或训练时带头低通），"
    "验收加“静站 head_yaw 带内功率”指标；② 治标：在役包重建时打开头指令低通（α≈0.2，5.7 Hz 衰减约七成；合约要声明滤波；"
    "走 stand 槽 gate；训练没带滤波，属训练 / 部署不一致，需上机验证）；③ 先不管。"
    "附带待查：黑匣子 `d.cur` 为空（舵机持续微动的电流 / 发热量化不了）；黑匣子 `gx/gy` 是 0.001 取整，策略输入路径是否也取整没查；"
    "共振频率 12-14 量到 6.11 Hz、这次 5.6–6.0 Hz，差的 0.3–0.5 Hz 原因未查；"
    "**12-20 00:11–00:45 的 35 个事件（fall 13 / brownout 8 / stuck 6 / recover 8）与两次重启（约 00:12、00:38）没复盘**；"
    "00:34:02 那段头颈舵机不动（颈俯仰指令 −8.3° 对位置 −0.5°，随后 brownout）待查"
)

# ---- 下午复盘记录 ----
V1_OLD = "### 13:34:20（最低舵机 6.70 V；无 recover —— 躺到 13:36 被搬动/松开）"
V1_NEW = "### 13:34:20（最低舵机 6.70 V；无 recover 文件 —— 13:34:43 已重新站直并静站 29 s，起身途径不明）"
V2_ANCHOR = "能不能拦要回放验证）。"            # 第一版用“这一类判据可能拦住。”—— 那句在摘要第 4 条里也有, 插错了位置
MARK4 = "**12-20 更正**：本小节原题写"
V2_NEW = (
    "- " + MARK4 + "“无 recover —— 躺到 13:36 被搬动/松开”，不对。黑匣子里 13:34:43.17 它已站直（倾角 3.3°），"
    "13:34:44–13:35:12 安静站了 29 s（倾角 2.9°、摇杆 0），13:35:17 `robot.relax` 后瘫倒才是 13:35:19 那个“fall”"
    "（`ev_timeline.py <目录> \"13:35:19\" --sec 66 --after 2 --bucket 1.0`）。13:34:21–13:34:43 这 22 s 没有帧、"
    "journal 那一分钟的日志已轮转掉：是自己起的身还是被扶起来的分不清；没有 recover 文件，不计入“自恢复 6/6”。"
)
V3_OLD = "起身策略实战继续可靠）。"
V3_NEW = "起身策略实战继续可靠；13:34:20 那次 23 s 后也已站直，起身途径不明，未计入）。"
V4_OLD = "5. 起身策略 6/6 自恢复（含一次 120° 翻过去再起来），继续积攒“起身可靠”的证据。"
V4_NEW = V4_OLD[:-1] + "（12-20 补注：另有 13:34:20 那次 23 s 后已重新站直，起身途径不明，不计入。）"


def load(p):
    raw = p.read_bytes().decode("utf-8")
    return raw.replace("\r\n", "\n"), ("\r\n" in raw)


def save(p, s, crlf):
    assert not any(ch in s for ch in "\a\b\f\v"), "控制字符混入: %s" % p.name
    p.write_bytes((s.replace("\n", "\r\n") if crlf else s).encode("utf-8"))


def swap(s, old, new, name):
    if new in s:
        return s, False                                   # 已是新文本
    assert s.count(old) == 1, "%s: 旧文本出现 %d 次 (应为 1)" % (name, s.count(old))
    return s.replace(old, new), True


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ts = datetime.now()
    BAK.mkdir(exist_ok=True)
    for p in (README, REVIEW):
        shutil.copy2(p, BAK / (p.name + ".bak-" + ts.strftime("%Y%m%d-%H%M%S")))

    # ---- README ----
    s, crlf = load(README)
    done = []
    for old, new, name in ((H1_OLD, H1_NEW, "当前状态标题"), (H2_OLD, H2_NEW, "待办标题"), (ROW_OLD, ROW_NEW, "步态/站立行")):
        s, ok = swap(s, old, new, name)
        done.append((name, ok))
    lines = s.split("\n")
    idx = [i for i, l in enumerate(lines) if l.startswith(TODO_ANCHOR)]
    assert len(idx) == 1, "「鸭子热点收尾」条目锚点数 = %d (应为 1)" % len(idx)
    if MARK3 in s:
        done.append(("待办条目", False))
    else:
        lines.insert(idx[0] + 1, TODO_NEW)
        s = "\n".join(lines)
        done.append(("待办条目", True))
    save(README, s, crlf)
    t, _ = load(README)
    assert t.count(MARK2) == 1 and t.count(MARK3) == 1 and t.count(ROW_OLD) == 0
    assert t.count("| 步态/站立（kissqy 自训模型） |") == 1 and t.count(H1_NEW) == 1 and t.count(H2_NEW) == 1
    assert not any(ch in t for ch in "\a\b\f\v"), "README 有控制字符"
    print("README:", "  ".join("%s%s" % (n, "✓" if ok else "(已有)") for n, ok in done))

    # ---- 下午复盘记录 ----
    s, crlf = load(REVIEW)
    done = []
    for old, new, name in ((V1_OLD, V1_NEW, "13:34:20 小节标题"), (V3_OLD, V3_NEW, "摘要补注"), (V4_OLD, V4_NEW, "6/6 一句补注")):
        s, ok = swap(s, old, new, name)
        done.append((name, ok))
    lines = s.split("\n")
    idx = [i for i, l in enumerate(lines) if V2_ANCHOR in l]
    assert len(idx) == 1, "13:34:20 小节末条锚点数 = %d (应为 1)" % len(idx)
    if MARK4 in s:
        done.append(("更正说明", False))
    else:
        lines.insert(idx[0] + 1, V2_NEW)
        s = "\n".join(lines)
        done.append(("更正说明", True))
    save(REVIEW, s, crlf)
    t, _ = load(REVIEW)
    assert t.count(MARK4) == 1 and t.count(V1_NEW) == 1 and t.count(V1_OLD) == 0
    assert t.count("躺到 13:36") == 1          # 只剩更正说明里引述旧说法的那一处
    assert not any(ch in t for ch in "\a\b\f\v"), "复盘记录有控制字符"
    print("复盘记录:", "  ".join("%s%s" % (n, "✓" if ok else "(已有)") for n, ok in done))
    print("备份: %s (*.bak-%s)" % (BAK, ts.strftime("%Y%m%d-%H%M%S")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
