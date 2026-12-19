#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""12-19 的 README / 12-17-18 记录 / sec9 生成器日期 补记 (2026-12-19 13:45 写)。

为什么单独一个脚本: 12-19 的四件事 (录音台开机自启验证、中控台地址跟随、中控台手机布局、鸭子热点) 要落到 README 的
  「当前状态」「待办事项」「目录」「硬件速查」「关键教训」, 而 sec8 / sec9 两个生成器只管 12-14 / 12-15 的那几行 ——
  这里用“旧文或新文必居其一”的方式改, 新增行的前缀与 sec8 / sec9 用到的锚点都核对过不撞 (13:20 grep 过)。
顺序: 可在 sec8 / sec9 之前或之后跑; sec9 的两处日期常量这里一并改到 12-19 (它重跑时不该把日期倒回去)。
可重复执行: 每处替换先看“新文已在不在”, 在就跳过; 否则断言旧文恰好 1 次。README / 12-17-18 记录 / sec9 改前备份到 journal_bak。
本脚本里不含任何密码 / PIN (保密检查用 shell 里的 grep -F 做, 不写进脚本)。
用法: python decel_fall\patch_journal_1219.py"""
import shutil
import sys
from datetime import datetime
from pathlib import Path

JR = Path(r"E:\c1349\复刻microduck\microduck-journal")
R = JR / "README.md"
J17 = JR / "docs" / "调试记录-2026-12-17-18-喇叭咪头接入与录音台进中控台.md"
SEC9 = Path(r"E:\duck_work\decel_fall\patch_journal_sec9.py")
BAK = Path(r"E:\duck_work\decel_fall\journal_bak")


def swap(text, old, new, what):
    """旧文或新文必居其一。新文里可以包含旧文 (删除线那种写法)。"""
    if new in text:
        return text
    assert text.count(old) == 1, "%s: 旧文应恰好 1 次, 实际 %d" % (what, text.count(old))
    return text.replace(old, new)


def idx_of(lines, prefix, what):
    idx = [i for i, l in enumerate(lines) if l.startswith(prefix)]
    assert len(idx) == 1, "%s: 行前缀锚点不唯一 / 找不到 (%d): %s" % (what, len(idx), prefix[:30])
    return idx[0]


def put_after(lines, anchor_prefix, prefix, new_line, what):
    """在 anchor_prefix 那一行之后放 new_line; 已有 prefix 开头的行就整行换成 new_line (可重复、可更新)。"""
    a = idx_of(lines, anchor_prefix, what)
    have = [i for i, l in enumerate(lines) if l.startswith(prefix)]
    if have:
        assert len(have) == 1, "%s: 已有 %d 行" % (what, len(have))
        if lines[have[0]] == new_line:
            return
        del lines[have[0]]
    lines.insert(idx_of(lines, anchor_prefix, what) + 1, new_line)


STATUS_ROW = (
    "| 手机直连（鸭子热点 + 中控台手机布局） | ✅ **鸭子热点 `DuckHotspot` 通了（12-19 记录 §三）**：鸭子保持家里 WiFi 的同时多开 `duckap0`（`10.42.0.1`），"
    "手机连上后用浏览器开 `http://10.42.0.1:8080`（驾驶控制台）/ `:8090`（中控台）/ `:8088`（录音台）/ `:8085`（标定台）。"
    "**用户手机 13:29 自己连上实测**（服务端证据：DHCP 租约 `10.42.0.121`、WebRTC 选中的候选对 `10.42.0.1 ↔ 10.42.0.121`、经驾驶页的控制通道下发过 init / relax；"
    "**用户屏幕上的观感待反馈**）。做法：不装 hostapd（会连带升级 wpasupplicant），系统 wpa_supplicant 的 AP 模式 + dnsmasq 只发地址（手机上网仍走自己的流量）；"
    "保险丝（启动后 150 s）+ 每分钟看门狗 + 自愈脚本 `duck-wifi-recover` 保家里 WiFi。"
    "**中控台两处改动**：各工具地址跟随访问主机（`panel/calib-panel/patch_duck_console_host.py`）；≤ 720 px 时左侧导航变顶部横条、内嵌页高度按视口算"
    "（`patch_duck_console_mobile.py`；手机 / 桌面两档逐页签走查 `calib-panel/cdp_console_walk.mjs` + 真实点击录音都通过）。"
    "**热点自身的开机自启：13:46 用户手动断电重启（计划外），开机 48 s 时热点 / 看门狗 / 中控台 / 录音台都已自己起来**（12-19 记录 §3.6b；"
    "那一次的保险丝结果没取到，下次开机补看）。⚠️ **没验证：自愈脚本第 ② ③ 级、用户屏幕上的画面**。"
    "官方 App 在本机拿不到鸭子地址（configd 经 NetworkManager 取地址，本机没有 NM）—— 用浏览器。"
    # 这一条里有 Windows 路径, 必须用原始字符串: 普通字符串里 \a 是响铃符 (13:48 第一版就这么写进了 README, 一个字节)
    r"**密码只在鸭子 `/etc/duck-hotspot/ap.conf` 和本机 `E:\duck_work\hotspot\ap.conf`，不入库；绝对不要 `pkill wpa_supplicant`；"
    "`iw dev duckap0 station dump` 在这块驱动上永远是空的，有没有设备连上看 `dnsmasq.leases` / `ap.log`** |"
)

TODO_HOTSPOT = (
    "- [ ] **鸭子热点收尾（12-19 记录 §三 / §五）**：① 等用户反馈手机上的观感（驾驶页画质 / 摇杆手感 / 卡顿），以及手机 13:35:36 离开热点一次是手动切走的还是系统切的 "
    "② 下次开机补看三样（13:46 那次重启没取到，12-19 记录 §3.6b）：本次开机日志 `ordering cycle` 行数、`journalctl -b -o short-monotonic | grep 保险丝`、"
    "看门狗首次运行；顺带核对称 list-boots 里“上一次开机的结束时间”为什么比实际早 48 分钟 "
    "③ **充电后对比两个电压口径**（robotd 日志里的 `battery_v` 7.83–7.85 V 对中控台 `/api/status` 的 `V` 7.33–7.53 V，差 0.3–0.4 V，没查是哪个口径；"
    "“满电 = 8 V”按的是中控台口径）"
    "④ 自愈脚本第 ② ③ 级没实测，真断过一次后看 `/var/log/duck-hotspot/recover.log` 停在哪一级 "
    "⑤ 其它设备不支持 5 GHz 时做 2.4 GHz 变体（改 `ap.conf` 的 `frequency`，没试过）⑥ 标定台内嵌页在手机宽度下好不好用没查；舵机调试页里的原版工具在手机上要横向滚动"
)

WIFI_LINE_1 = (
    "- **无线 / 热点**：AIC8800（`aic8800_fdrv`），网络由 systemd-networkd + wpa_supplicant 管（**没有 NetworkManager / nmcli / avahi**；"
    "两个 wpa_supplicant 进程是正常的）。"
)
WIFI_LINE_2 = (
    "  鸭子热点 `DuckHotspot` = `duckap0` + `10.42.0.1`（`duck-hotspot.service`；脚本在 `panel/duck-hotspot/`，密码不入库）；"
    "**绝对不要 `pkill wpa_supplicant`**；细节见 12-19 记录 §三"
)

LESSONS = [
    "20. **在只能远程访问的机器上装包前先模拟**（12-19）：`apt-get install -s hostapd` 显示它会连带把 wpasupplicant 升到安全修订版 —— 那是家里 WiFi 的连接程序，"
    "也是唯一的进入通道。能不装就不装（改用 wpa_supplicant 自带的 AP 模式），要装也只装必需的那一个。",
    "21. **脱敏后的文件要拿原密钥去 grep 来证明，不看 sed 有没有报错**（12-19）：`sed 's/^psk=/'` 漏了行首空格，带真实密码的模板落了盘，"
    "是紧接着的全量 grep 才拦下的。另：这套工具的 Git Bash 里 `$'\\r'` 是空模式（`grep -c` 的结果等于总行数），查行尾用 `grep -c $(printf \"\\r\")`。",
    "22. **无人值守才会跑的脚本，要把能安全跑的那一级真的跑一遍**（12-19）：WiFi 自愈脚本写完时一行没执行过，第 ① 级手跑一次才确认“停热点、删接口”不伤家里 WiFi，"
    "同时发现它注释里写的日志单元根本不存在。不能安全跑的级别（重载驱动）如实标“没测”。",
    "23. **让用户去开某个页面前，先按那个设备的尺寸看一眼**（12-19）：让用户在手机上开中控台，而它 12-18 就记着“手机宽度不适配”；"
    "390×760 下内嵌页只有 150 px 宽。新写的验收脚本先在“没修”的页面上跑出基线，再拿去判“修好了没有”。",
]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ts = datetime.now()
    BAK.mkdir(exist_ok=True)
    for f in (R, J17, SEC9):
        if f.is_file():
            shutil.copy2(f, BAK / (f.name + ".bak-" + ts.strftime("%Y%m%d-%H%M%S")))

    # ================= README =================
    s = R.read_text(encoding="utf-8")
    n0 = len(s.splitlines())
    s = swap(s, "## 当前状态（2026-12-18）", "## 当前状态（2026-12-19）", "当前状态日期")
    s = swap(s, "## 待办事项（2026-12-18，每次同步时更新）", "## 待办事项（2026-12-19，每次同步时更新）", "待办日期")
    s = swap(
        s,
        "**仍待下一次真实重启确认**。",
        "**12-19 12:44 真实重启后确认自己起来（开机后 16.8 s 启动、本次开机日志 `ordering cycle` 0 行，12-19 记录 §一）**。",
        "录音台开机自启状态",
    )
    s = swap(
        s,
        "④ `rec-button.service` 下一次真实重启后确认自己起来（12-18 晚第一次真实开机因排序环没起来，23:39 已修；核对：本次开机日志 `ordering cycle` 0 行、`systemctl is-active rec-button` = active）",
        "④ ~~`rec-button.service` 重启自启确认~~ ✅ 12-19 12:44 真实重启通过（12-19 记录 §一）",
        "咪头待办 ④",
    )
    s = swap(
        s,
        "；桌面视口真实点击 + 截图验收\n- [ ] **咪头验收收尾",
        "；桌面视口真实点击 + 截图验收。**12-19 两处追加**：各工具地址跟随访问主机（`patch_duck_console_host.py`，鸭子备份 `.bak-host-20261219-125202`，"
        "假主机名真实点击验收）；≤ 720 px 手机布局（`patch_duck_console_mobile.py`，鸭子备份 `.bak-mobile-20261219-132827` / `.bak-mobile2-20261219-133353`）—— "
        "详见 12-19 记录 §二 / §二·补\n- [ ] **咪头验收收尾",
        "录音台进中控台 已办项",
    )
    s = swap(
        s,
        "panel/       中控面板 duck_panel（旧栈）+ calib-panel 标定台（:8085，robotd 桥接）",
        "panel/       中控面板 duck_panel（旧栈）+ calib-panel 标定台（:8085，robotd 桥接）+ rec-panel 录音台 / duck-hotspot 热点脚本（不含密码）",
        "目录 panel 行",
    )
    lines = s.split("\n")
    put_after(lines, "| HAT 音频（喇叭 J1，咪头 J2 / J9） |", "| 手机直连（鸭子热点 + 中控台手机布局） |", STATUS_ROW, "热点状态行")
    put_after(lines, "- [ ] **咪头验收收尾", "- [ ] **鸭子热点收尾", TODO_HOTSPOT, "热点待办项")
    # 硬件速查: 两行, 第一行作 prefix
    a = idx_of(lines, "  鸭子上 codec 是 `hw:0,0`", "硬件速查 HAT 第二行")
    have = [i for i, l in enumerate(lines) if l.startswith("- **无线 / 热点**")]
    if not have:
        lines.insert(a + 1, WIFI_LINE_1)
        lines.insert(a + 2, WIFI_LINE_2)
    else:
        assert len(have) == 1 and lines[have[0] + 1] == WIFI_LINE_2, "无线 / 热点速查行已存在但内容与预期不符"
    # 关键教训: 接在第 19 条 (最后一行) 之后
    last19 = [i for i, l in enumerate(lines) if "装完开机自启要么当场重启验证，要么明确告诉用户“这一条没验证”" in l]
    assert len(last19) == 1, "教训 19 末行锚点 (%d)" % len(last19)
    if not any(l.startswith("20. **在只能远程访问的机器上装包前先模拟**") for l in lines):
        for k, l in enumerate(LESSONS):
            lines.insert(last19[0] + 1 + k, l)
    s = "\n".join(lines)
    R.write_text(s, encoding="utf-8")

    # 回读核对 (不信脚本自己的打印)
    t = R.read_text(encoding="utf-8")
    for must in ("## 当前状态（2026-12-19）", "## 待办事项（2026-12-19，每次同步时更新）", STATUS_ROW, TODO_HOTSPOT, WIFI_LINE_1, WIFI_LINE_2,
                 *LESSONS, "~~`rec-button.service` 重启自启确认~~ ✅ 12-19", "rec-panel 录音台 / duck-hotspot 热点脚本（不含密码）"):
        assert t.count(must) == 1, "README 回读: 应恰好 1 次 → %.40r" % must
    for gone in ("**仍待下一次真实重启确认**。", "## 当前状态（2026-12-18）", "## 待办事项（2026-12-18"):
        assert gone not in t, "README 回读: 旧文还在 → %.40r" % gone
    assert t.count("- [ ] **咪头验收收尾") == 1 and t.count("| HAT 音频（喇叭 J1，咪头 J2 / J9） |") == 1
    for ctrl in "\a\f\v\b":
        assert ctrl not in t, "README 里有控制字符 %r (多半是字符串里忘了加 r)" % ctrl
    assert r"E:\duck_work\hotspot\ap.conf" in t, "README 里的本机路径不对"
    print("README 已改: %d → %d 行" % (n0, len(t.splitlines())))

    # ================= 12-17/18 记录 =================
    j = J17.read_text(encoding="utf-8")
    j = swap(
        j,
        "**开机这一关仍待下一次真实重启确认**（本次开机日志里 grep `ordering cycle` 应为 0 行）。",
        "~~开机这一关仍待下一次真实重启确认~~ → **✅ 12-19 12:44 真实重启后确认通过**（开机后 16.8 s 启动、本次开机日志 `ordering cycle` 0 行；12-19 记录 §一）。",
        "12-17/18 §7.2 开机确认",
    )
    j = swap(
        j,
        "4. `rec-button.service` 的开机自启：12-18 晚第一次真实开机没起来（排序环，§7.2），23:39 已修；**下一次真实重启后确认**\n"
        "   （日志 `ordering cycle` 0 行 + `systemctl is-active rec-button` = active）。",
        "4. ~~`rec-button.service` 的开机自启~~ ✅ 12-19 12:44 真实重启后确认通过（12-19 记录 §一）：12-18 晚第一次真实开机没起来（排序环，§7.2），23:39 已修。",
        "12-17/18 §十 第 4 条",
    )
    j = swap(
        j,
        "| 中控台 | `/opt/duck-calib/duck_console.py`；工作区 `中控页面/duck_console.py` | `.bak-rec-20261218-005519` + `systemctl restart duck-console` |",
        "| 中控台 | `/opt/duck-calib/duck_console.py`；工作区 `中控页面/duck_console.py` | `.bak-rec-20261218-005519` + `systemctl restart duck-console`；"
        "12-19 两次改动的备份 `.bak-host-20261219-125202`（地址跟随之前）、`.bak-mobile-20261219-132827`（手机布局之前），回退同理 |",
        "12-17/18 §九 中控台行",
    )
    j = swap(
        j,
        "6. 中控台在手机宽度下本来就不适配（导航固定 200 px），手机继续用 :8088 独立页。",
        "6. ~~中控台在手机宽度下本来就不适配（导航固定 200 px），手机继续用 :8088 独立页。~~ ✅ 12-19 已适配手机布局（≤ 720 px 导航变顶部横条，12-19 记录 §二·补）。",
        "12-17/18 §十 第 6 条",
    )
    J17.write_text(j, encoding="utf-8")
    tj = J17.read_text(encoding="utf-8")
    for must in ("✅ 12-19 12:44 真实重启后确认通过**（开机后 16.8 s", "✅ 12-19 已适配手机布局", ".bak-mobile-20261219-132827"):
        assert tj.count(must) == 1, "12-17/18 记录回读: 应恰好 1 次 → %.40r" % must
    assert tj.count("✅ 12-19 12:44 真实重启后确认通过") == 2
    print("12-17/18 记录已改 (4 处)")

    # ================= sec9 生成器的日期常量 =================
    g = SEC9.read_text(encoding="utf-8")
    g = swap(g, 'set_line_date("## 当前状态（", "## 当前状态（2026-12-18）")', 'set_line_date("## 当前状态（", "## 当前状态（2026-12-19）")', "sec9 当前状态日期")
    g = swap(g, 'set_line_date("## 待办事项（", "## 待办事项（2026-12-18，每次同步时更新）")',
             'set_line_date("## 待办事项（", "## 待办事项（2026-12-19，每次同步时更新）")', "sec9 待办日期")
    SEC9.write_text(g, encoding="utf-8")
    tg = SEC9.read_text(encoding="utf-8")
    assert "当前状态（2026-12-19）" in tg and "待办事项（2026-12-19，每次同步时更新）" in tg and "2026-12-18）" not in tg
    print("sec9 生成器日期常量已改到 12-19")
    return 0


if __name__ == "__main__":
    sys.exit(main())
