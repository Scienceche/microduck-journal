# -*- coding: utf-8 -*-
"""README 更新(2026-12-14): 「当前状态」表与「待办事项」同步到根因二次改写(调试记录 12-14 第七节)。
落盘执行; assert; 备份(放仓库外)。"""
import shutil
from datetime import datetime
from pathlib import Path

README = Path(r"E:\c1349\复刻microduck\microduck-journal\README.md")
BAK_DIR = Path(r"E:\duck_work\decel_fall\journal_bak")

REPL = [
("## 当前状态（2026-12-13）\n", "## 当前状态（2026-12-14）\n"),
("## 待办事项（2026-12-13，每次同步时更新）\n", "## 待办事项（2026-12-14，每次同步时更新）\n"),
# ── 仿真保真行 ──
("**观测保真是当前短板**：真机关节速度观测（舵机寄存器+延迟一拍）带有色噪声，策略目标因此高频抖动，仿真干净观测下复现不了松杆摔——有色噪声 σ≈4–6 rad/s·τ=150ms 才复现（12-14 记录 §6.6，实测校准待做）。",
 "**舵机/闭环保真是当前短板**：训练 BAM（kp_fw=5，社区辨识、本机未标定）里的舵机比真机\"软\"——在役 stand 策略是高增益位置反馈，仿真里把舵机增益调到 ×2 或把指令延迟加到 9–12 步（45–60 ms），就复现真机静站抖动与松杆摔（阈值型失稳；12-14 记录 §7.3）。真机等效增益/延迟**未实测**（鸭子 12-14 02:30 起离线）。对策：run17k/run17m 起身线微调加增益/延迟随机化（训练中）。已否证：交接跳变、电压、外源观测噪声（§6.5–6.7 的噪声结论作废）。"),
# ── 步态/站立行 ──
("| 步态/站立（kissqy 自训模型） | ✅ 满电下稳；sit→rise→stand 交棒有前冲摇晃问题（低压下加剧，待满电复测，见 12-03 记录） |",
 "| 步态/站立（kissqy 自训模型） | ⚠️ **松杆前栽根因已定位到闭环稳定裕度**（12-14 §7）：158 次松杆 = 11 真摔 + 8 技能触发 + 139 没摔；摔前 stand 槽输出逐拍正负翻转（自激），不是惯性/电压/噪声。在役 run16@750 未动；候选 run17k/run17m 训练中，验收 `E:\\duck_work\\decel_fall\\stand_slot_verdict.py`。另：满电下稳；sit→rise→stand 交棒有前冲摇晃（低压下加剧，待满电复测，见 12-03 记录） |"),
# ── 骤停战役待办 ──
("- [ ] **骤停惯性摔战役（12-13 启动，用户要彻底解）——12-14 深夜根因大改写，详见 12-14 记录第六节**：",
 "- [ ] **骤停惯性摔战役（12-13 启动，用户要彻底解）——12-14 深夜根因二次改写，详见 12-14 记录第七节**："),
("  - ❌ 作废：run17a（走线 Actor 是**冻结双专家**，只训 4 个门控标量，学不出新动作；迭代 670 已停）；旧门禁基线 pool 30–36%/release 9–16%（HOME 未重映射 + 池子关节序错位，`decel_states.json` 作废）；\"松杆切 stand 槽是元凶\"假说（仿真否证：切换是**保护性**的，stand 槽接手 0–3% 摔）；腿部目标低通修法（更差）。",
 "  - ❌ 作废：run17a（走线 Actor 是**冻结双专家**，只训 4 个门控标量；迭代 670 已停）；旧门禁基线 pool 30–36%/release 9–16%（HOME 未重映射 + 池子关节序错位，`decel_states.json` 作废）；\"松杆切 stand 槽是元凶\"假说（切换是**保护性**的）；腿部目标低通修法（更差）；**有色观测噪声假说（§6.5–6.7，被自己的重标定否证）**；电压（摔 7.20 V/没摔 7.25 V，分不开）；交接初始状态（11 次真摔状态回放不摔）；run17n（噪声鲁棒化，12-14 03:40 停，存点 0–1000 保留）。"),
("  - ✅ 现状：走线模型已补 828g（`patch_walk_xml_828g.py`，两条线一致，探针 `probe_mass.py` 复核）。**当前最佳因果链**：关节速度观测的**有色噪声**（舵机速度寄存器+延迟一拍）→ 策略目标高频抖动（真机静站 std(Δa)=0.28–0.30，仿真干净 0.03）→ 松杆接手需要精确跨步时接不住。仿真复现台 `microduck_rl/scripts/decel_capture_gate.py --jv-noise 4 --ou-tau 0.15`：stand 槽接手摔 31–44%（白噪声同方差只有 6–9%）。",
 "  - ✅ 现状：走线模型已补 828g（`patch_walk_xml_828g.py`）。**当前最佳因果链**：在役 stand 策略是高增益位置反馈，闭环在\"舵机等效增益 ≈2×\"或\"指令延迟 ≈9–12 步（45–60 ms）\"时阈值型失稳；两条通路在仿真里各自复现真机静站抖动与松杆摔（`E:\\duck_work\\decel_fall\\loop_probe.py`）。真机是哪一条（或都有）**未实测**。真机策略环路实测 50 Hz（11-06 快照 `loop.hz=50.03`）；黑匣子记录间隔是 60 ms 不是 50 ms（此前真机时间轴短约 20%）。"),
("  - 待做：① 鸭子开机后给黑匣子补 `velocities`+全 15 关节（现 `q[:14]` 丢右踝），用户配合采\"静站+行驶→松杆\"原始观测，实测 σ/自相关校准噪声模型，分辨外源噪声 vs 自持振荡 ② 满电对照（17 起全在 V_min≤7.5V）③ 起身线带有色速度噪声微调 stand 策略（全可训；先有实测噪声再定配方）④ robotd 速度观测滤波（先在仿真台验证）",
 "  - 🔄 在训（12-14）：**run17k**（03:18 起，舵机增益随机化 0.8–3.0×）、**run17m**（03:40 起，增益 + 每 env 常数指令延迟 3–12 步）；启动器 `E:\\duck_work\\launch_run17k.py` / `launch_run17m.py`，各 3000 迭代、每 250 存点、共卡约 5–6 小时；校验 `decel_fall/verify_kp_dr.py` / `verify_delay_dr.py`（on/off 全过）。\n"
 "  - 待做：① 评 run17k/run17m 存点：`python stand_slot_verdict.py probe|replay|getup|summarize`（环路/回放/起身三门；在役件同流水线参照已跑，环路门不过，链摔最大 43.8%），**过三门才谈上机** ② 鸭子开机后按 §7.6 清单实测：`robot.health` 的 loop、`robot.busStatus` 的缩放/滤波/电压适配配置（从没记过）、舵机 RAM 50 实际 P、单关节阶跃标定出等效增益、打黑匣子 v4（`中控页面/calib-panel/patch_blackbox_v4.py`）后录全观测高速松杆 ③ 走线 walk 专家暴露在同一个模型偏差下，是否同样处理看 `decel_fall/walk_probe.py`（走线敏感性探针）结果 ④ `acceptance_pipeline.py` 是走线专用，对 StandUp 存点不适用（已另写 stand_slot_verdict.py）"),
]


def main():
    raw = README.read_bytes()
    crlf = b"\r\n" in raw
    text = raw.decode("utf-8").replace("\r\n", "\n")
    for old, _ in REPL:
        assert text.count(old) == 1, "锚点应恰好 1 次(%d): %r" % (text.count(old), old[:40])
    new = text
    for old, rep in REPL:
        new = new.replace(old, rep)
    for needle in ("run17m", "stand_slot_verdict.py", "loop.hz=50.03", "根因二次改写"):
        assert needle in new, needle
    assert "当前最佳因果链**：关节速度观测的**有色噪声" not in new
    BAK_DIR.mkdir(parents=True, exist_ok=True)
    bak = BAK_DIR / ("README.md.bak-" + datetime.now().strftime("%Y%m%d-%H%M%S"))
    shutil.copy2(README, bak)
    assert bak.read_bytes() == raw
    README.write_bytes((new.replace("\n", "\r\n") if crlf else new).encode("utf-8"))
    print("README 已更新, 备份:", bak)


if __name__ == "__main__":
    main()
