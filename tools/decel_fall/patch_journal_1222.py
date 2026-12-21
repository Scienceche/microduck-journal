#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""补丁 (2026-12-22, 幂等): 日志仓库三处定点修改。
  1. README「当前状态」表加一行“黑匣子 3D 重建 / 里程计工具链”;
  2. README「待办事项」加三条 (ArUco 动捕、部署 d.cur、翻跟头落地 + 两条行为观察), 改两条旧的 (d.cur 为空 → 已修未部署; 12-20 的 35 个事件 → 已复盘);
     两个标题日期改 12-22;
  3. 12-20《翻跟头roulade机制与社区玩法》§七补一条更正 (翻过去没站回来)。
为什么用脚本: README 同时被另一个会话编辑过 (未提交的手柄体检改动), 这里只做定点插入 / 替换, 不整段覆盖。
备份放在仓库外: E:\duck_work\decel_fall\_journal_bak_1222\  (放仓库里会被 sync.sh 的 git add -A 带进去)
用法: python decel_fall\patch_journal_1222.py"""
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = Path(r"E:\c1349\复刻microduck\microduck-journal")
README, ROULADE = REPO / "README.md", REPO / "docs" / "调试记录-2026-12-20-翻跟头roulade机制与社区玩法.md"
BAK = HERE / "_journal_bak_1222"
REC = "12-21/22 黑匣子3D姿态重建与腿部里程计 记录"

ROW = ("| 黑匣子 3D 重建 / 里程计工具链（decel_fall：bb_fk_replay / bb_fk_render / bb_fk_view / bb_odom） | ✅ **Step 1 交付并通过视觉验收（" + REC + "）**："
       "黑匣子每帧 q15 + IMU 四元数在训练仓库 MJCF 上做正运动学 → 16 个 body 的 3D 位置、机身高度、支撑点（**运动学重建，不是直测**）；"
       "静站高度比训练的 STAND_Z 高 1.2–2.1 mm（三场 9 段）。真实网格回放 = MuJoCo 画训练仓库自己的模型。本机渲染器两个坑已绕开："
       "相机仰角 ≥16° 时画面被地面盖掉 → 限 ≤12° + 出图前深度自检；阴影贴图会把鸭子打花 → 画两遍合成接触阴影。"
       "🟡 **Step 2 腿部运动学里程计第三版**：行走前进速度 = 指令的 0.54–0.83 倍（**下界**）、相关为正、原地转向 ≈ 0、静站零漂 0–33 mm；"
       "**是估计不是真值，等 ArUco 动捕标定**。更正：12-20 00:35:08 那次翻跟头翻过去没站回来（仰面嘴着地 ≥3.5 分钟） |\n")
ROW_ANCHOR = "| IMU 板（总线从机 ID 200 @1Mbps，FT6 协议） |"
ROW_KEY = "黑匣子 3D 重建 / 里程计工具链"

TODOS = (
    "- [ ] **ArUco 动捕标定（里程计 Step 2 的验收，" + REC + " §八）**：独立 venv 装 opencv（不动训练 venv）；视频 → 躯干 xy + yaw、比例标定、"
    "按事件互相关对齐黑匣子 `wall`（时间戳有抖动、事件窗口有洞，不能逐帧配对）、与 `odom.npz` 比对；先用合成视频自测。"
    "真机验收要用户在场、≥ 7.8 V。要回答的问题：行走速度只有指令的 0.54–0.83 倍，是鸭子没走出去，还是支撑脚向后打滑\n"
    "- [ ] **部署 d.cur / d.eff 修复（" + REC + " §六）——等用户在场、仪表盘 ≥ 7.8 V、策略不驱动、另一个会话用完鸭子**："
    "先 robotd 后记录器（重启 robotd 舵机会脱力）；部署后黑匣子出现 `d.cur_raw`，`d.cur`（mA）在标定出 `current_ma_per_count` 之前仍为空\n"
    "- [ ] **翻跟头落地质量 + 里程计顺带发现的两条行为（" + REC + " §八）**：① 在役 roulade 包 12-20 两次起翻，1 次没落住、1 次不明，"
    "下次满电开抽头（`session_tap.py`）专门录几次，别只靠事件窗口；② 行走时膝关节目标 − 实际 > 10° 的帧占 70–95%、18–31% 的行走帧两只脚都在地面 5 mm 内"
    "（摆动脚抬不高），可能是“走不到指令速度”的直接原因\n")
TODO_ANCHOR = "\n\n- [x] ~~run16@750 接管与卡头验收~~"
TODO_KEY = "ArUco 动捕标定（里程计 Step 2 的验收"

FIXES = [
    ("## 当前状态（2026-12-21）\n", "## 当前状态（2026-12-22）\n"),
    ("## 待办事项（2026-12-21，每次同步时更新）\n", "## 待办事项（2026-12-22，每次同步时更新）\n"),
    ("附带待查：黑匣子 `d.cur` 为空（舵机持续微动的电流 / 发热量化不了）；",
     "附带：黑匣子 `d.cur` 为空（舵机持续微动的电流 / 发热量化不了）——**修复已写好并审过、未部署**（" + REC + " §六）；"),
    ("**12-20 00:11–00:45 的 35 个事件（fall 13 / brownout 8 / stuck 6 / recover 8）与两次重启（约 00:12、00:38）没复盘**；",
     "12-20 00:11–00:45 的 35 个事件（fall 13 / brownout 8 / stuck 6 / recover 8）已用 3D 重建看过（" + REC + " §1.4：两次翻跟头的真实结果），"
     "**两次重启（约 00:12、00:38）的原因仍没查**；"),
]

ROU_ANCHOR = "- 12-15 01:12 两次“翻滚后交接本身站住了”"
ROU_KEY = "12-22 更正（3D 重建"
ROU_LINE = ("- **12-22 更正（3D 重建，见 " + REC + " §1.4）**：上一条“签名正常”只对触发而言。12-20 00:35:08 那次是从站稳起翻的"
            "（松杆切 stand 稳了 0.8 s → 00:35:08.11 切 roulade，倾角 0.2 s 内 5.5° → 66°），但翻过去以后**没有站回来**——87 s 后的下一帧仍是仰面嘴着地"
            "（倾角 116.4°、机身高度 61.8 mm），到 00:38:57 仍嘴着地，至少卡了 3 分半；00:39:26 那次下一批帧（00:40:31）已经站着，中间没帧、怎么起来的不明。"
            "`events_summary.py` 把 00:35:08 标成“松手交接后 0.94 s 触发”是口径误导（那一拍前倾 −0.5°、侧倾 7.9°，是翻滚本身扫过阈值）。")


def backup(p):
    BAK.mkdir(exist_ok=True)
    b = BAK / (p.name + ".bak-1222-fk3d")
    if not b.exists():
        shutil.copy2(p, b)
        assert b.exists(), "备份没写成: %s" % b


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    # ---------- README ----------
    s = README.read_text(encoding="utf-8")
    assert s.count(ROW_ANCHOR) == 1 and s.count(TODO_ANCHOR) == 1, "README 的锚点变了 (另一个会话改过?), 停下人工看"
    changed = []
    if ROW_KEY not in s:
        backup(README)
        s = s.replace(ROW_ANCHOR, ROW + ROW_ANCHOR)
        changed.append("当前状态表 +1 行")
    for old, new in FIXES:
        if new in s:
            continue
        n = s.count(old)
        if n == 0 and old.startswith("## "):
            continue                                   # 日期已经被别的会话改过
        assert n == 1, "README 待替换文本出现 %d 次 (应为 1): %r" % (n, old[:50])
        backup(README)
        s = s.replace(old, new)
        changed.append(old[:24].replace("\n", ""))
    if TODO_KEY not in s:
        backup(README)
        s = s.replace(TODO_ANCHOR, "\n" + TODOS + TODO_ANCHOR)
        changed.append("待办 +3 条")
    if changed:
        README.write_text(s, encoding="utf-8")
    print("README.md:", "；".join(changed) if changed else "已经是最新, 跳过")
    # ---------- 翻跟头记录 ----------
    ls = ROULADE.read_text(encoding="utf-8").split("\n")
    if any(ROU_KEY in l for l in ls):
        print(ROULADE.name + ": 已经打过, 跳过")
        return 0
    hit = [i for i, l in enumerate(ls) if l.startswith(ROU_ANCHOR)]
    assert len(hit) == 1, "翻跟头记录的锚点出现 %d 次 (应为 1)" % len(hit)
    backup(ROULADE)
    ls.insert(hit[0] + 1, ROU_LINE)
    ROULADE.write_text("\n".join(ls), encoding="utf-8")
    print(ROULADE.name + ": §七 已补 1 条更正")
    return 0


if __name__ == "__main__":
    sys.exit(main())
