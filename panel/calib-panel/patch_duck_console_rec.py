#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""中控台(:8090) 加「🎙️ 录音台」页签 (2026-12-18 01:15): 导航项 + iframe 嵌入录音台(:8088, rec-button.service),
与「手柄监视 / 标定台」是同一种集成模式 (中控台本来就是“一个入口 + 各工具 iframe”)。
为什么: 用户 12-18 00:45 要求“把录音台集成到中控台”。之前录音台是单独端口 8088 的独立页面, 换电池重启后 nohup 进程
一消失, 用户面对的就是一个打不开的页面; 现在录音台自身已是开机自启服务, 中控台里再给一个固定入口。
守则纪律: 备份 → assert 锚点 → 替换 → 落盘复核; 幂等(已打补丁则拒绝); 换行一律写 LF (本地 Windows 与鸭子跑出的哈希一致)。
用法: python3 patch_duck_console_rec.py [duck_console.py 路径]      (默认 /opt/duck-calib/duck_console.py; 打完 systemctl restart duck-console)
"""
import importlib.util
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

SRC = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("/opt/duck-calib/duck_console.py")

DOC_OLD = """面板: 仪表盘(状态总览) | 手柄(实时监视+配对) | 标定(校零/扭矩) | 黑匣子(事件) | 服务
"""
DOC_NEW = """面板: 仪表盘(状态总览) | 手柄(实时监视+配对) | 标定(校零/扭矩) | 录音台(咪头录音/回放) | 黑匣子(事件) | 服务
"""
NAV_OLD = """<a href="#" onclick="show('calib')" id="nav-calib">🔧 标定台</a>
"""
NAV_NEW = NAV_OLD + """<a href="#" onclick="show('rec')" id="nav-rec">🎙️ 录音台</a>
"""
PAGE_OLD = """<!-- 标定（iframe 嵌入 :8085） -->
<div id="page-calib" class="hidden">
<iframe src="http://DUCK:8085"></iframe>
</div>
"""
PAGE_NEW = PAGE_OLD + """
<!-- 录音台（iframe 嵌入 :8088, rec-button.service；2026-12-18） -->
<div id="page-rec" class="hidden">
<iframe src="http://DUCK:8088"></iframe>
</div>
"""
QUICK_OLD = """<button onclick="location.href='http://DUCK:8085'">🔧 标定台</button>
"""
QUICK_NEW = QUICK_OLD + """<button onclick="show('rec')">🎙️ 录音台</button>
"""
PATCHES = [("文档行", DOC_OLD, DOC_NEW), ("导航项", NAV_OLD, NAV_NEW), ("页面块", PAGE_OLD, PAGE_NEW),
           ("仪表盘快捷入口", QUICK_OLD, QUICK_NEW)]
MARKERS = {'id="nav-rec"': 1, 'id="page-rec"': 1, "show('rec')": 2, "http://DUCK:8088": 1}   # show('rec') 在导航项和仪表盘快捷按钮各一次


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    raw = SRC.read_text(encoding="utf-8")
    assert "nav-rec" not in raw, "补丁已存在, 拒绝重复打"
    out = raw
    for name, old, new in PATCHES:
        n = out.count(old)
        assert n == 1, "%s: 锚点应恰好 1 处, 实际 %d 处 — 文件版本与预期不符, 什么都不改" % (name, n)
        out = out.replace(old, new)
    assert out != raw

    bak = "%s.bak-rec-%s" % (SRC, time.strftime("%Y%m%d-%H%M%S"))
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
    # 模块级自检: 把文件当模块导入 (不启动服务), 确认页面里确实有录音台入口
    spec = importlib.util.spec_from_file_location("duck_console_patched", str(SRC))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    page = m.PAGE.replace("DUCK", m.DUCK)
    assert 'onclick="show(\'rec\')" id="nav-rec"' in page and '<iframe src="http://%s:8088"></iframe>' % m.DUCK in page
    print("OK 中控台已加录音台页签 (导航项 + iframe + 仪表盘快捷按钮); 备份: %s" % bak)
    return 0


if __name__ == "__main__":
    sys.exit(main())
