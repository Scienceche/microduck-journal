#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""中控台(:8090) 加「🗣️ 对话」页签 (2026-12-20): 导航项 + iframe 嵌入对话状态页(:8089, duck-voice.service),
与「🎙️ 录音台」同一种集成模式 (照 patch_duck_console_rec.py 抄的, iframe 用现在控制台统一的 data-port 写法)。
为什么: 对话客户端自带的状态页在 :8089 (在听/在说、咪头电平与门限、暂停听、最近事件); 用户 12-19 定的方案里
"中控台加「🗣️ 对话」页签" 是部署(阶段二第 3 步)的一步, 给它一个固定入口, 不用记端口。
注意: duck-voice 没启动时这个页签里是"连不上鸭子"—— 这是预期行为, 不是故障; 验收通过后 duck-voice 才开机自启。
守则纪律: 备份 → assert 锚点 → 替换 → 落盘复核; 幂等(已打补丁则拒绝); 换行一律写 LF。
用法: python3 patch_duck_console_voice.py [duck_console.py 路径]   (默认 /opt/duck-calib/duck_console.py; 打完 systemctl restart duck-console)
"""
import importlib.util
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

SRC = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("/opt/duck-calib/duck_console.py")

DOC_OLD = """面板: 仪表盘(状态总览) | 手柄(实时监视+配对) | 标定(校零/扭矩) | 录音台(咪头录音/回放) | 黑匣子(事件) | 服务
"""
DOC_NEW = """面板: 仪表盘(状态总览) | 手柄(实时监视+配对) | 标定(校零/扭矩) | 录音台(咪头录音/回放) | 对话(语音聊天状态) | 黑匣子(事件) | 服务
"""
NAV_OLD = """<a href="#" onclick="show('rec')" id="nav-rec">🎙️ 录音台</a>
"""
NAV_NEW = NAV_OLD + """<a href="#" onclick="show('voice')" id="nav-voice">🗣️ 对话</a>
"""
PAGE_OLD = """<div id="page-rec" class="hidden">
<iframe data-port="8088"></iframe>
</div>
"""
PAGE_NEW = PAGE_OLD + """
<!-- 对话（iframe 嵌入 :8089, duck-voice.service；2026-12-20。duck-voice 没起时显示"连不上鸭子"，属预期） -->
<div id="page-voice" class="hidden">
<iframe data-port="8089"></iframe>
</div>
"""
QUICK_OLD = """<button onclick="show('rec')">🎙️ 录音台</button>
"""
QUICK_NEW = QUICK_OLD + """<button onclick="show('voice')">🗣️ 对话</button>
"""
PATCHES = [("文档行", DOC_OLD, DOC_NEW), ("导航项", NAV_OLD, NAV_NEW), ("页面块", PAGE_OLD, PAGE_NEW),
           ("仪表盘快捷入口", QUICK_OLD, QUICK_NEW)]
MARKERS = {'id="nav-voice"': 1, 'id="page-voice"': 1, "show('voice')": 2, 'data-port="8089"': 1}


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    raw = SRC.read_text(encoding="utf-8")
    assert "nav-voice" not in raw, "补丁已存在, 拒绝重复打"
    out = raw
    for name, old, new in PATCHES:
        n = out.count(old)
        assert n == 1, "%s: 锚点应恰好 1 处, 实际 %d 处 — 文件版本与预期不符, 什么都不改" % (name, n)
        out = out.replace(old, new)
    assert out != raw

    bak = "%s.bak-voice-%s" % (SRC, time.strftime("%Y%m%d-%H%M%S"))
    shutil.copy2(SRC, bak)
    tmp = str(SRC) + ".new"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write(out)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, SRC)

    # ── 落盘复核 (重读原文件, 不信上面的变量) ────────────────────────────────
    back = SRC.read_text(encoding="utf-8")
    for mk, want in MARKERS.items():
        assert back.count(mk) == want, "复核失败: %s 应出现 %d 次, 实际 %d 次" % (mk, want, back.count(mk))
    assert b"\r\n" not in SRC.read_bytes(), "复核失败: 出现了 CRLF"
    r = subprocess.run([sys.executable or "/usr/bin/python3", "-m", "py_compile", str(SRC)],
                       capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, "py_compile 失败: " + r.stderr[-300:]
    # 模块级自检: 把文件当模块导入 (不启动服务), 确认页面里确实有对话入口
    spec = importlib.util.spec_from_file_location("duck_console_patched", str(SRC))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    page = m.PAGE
    assert 'onclick="show(\'voice\')" id="nav-voice"' in page and '<iframe data-port="8089"></iframe>' in page
    print("OK 中控台已加对话页签 (导航项 + iframe + 仪表盘快捷按钮); 备份: %s" % bak)
    return 0


if __name__ == "__main__":
    sys.exit(main())
