#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""中控台(:8090) 内嵌工具的地址改为“跟随浏览器当前访问的主机” (2026-12-19)。
为什么: 鸭子要自己开热点 (手机连上来访问的是 10.42.0.1), 而页面里的 iframe / 快捷按钮写死了家里的 192.168.31.96 ——
换网络就全部指向错误地址。改成页面加载时用 location.hostname 拼。
顺带修一个老毛病: 左下角那行原本是 "DUCK_IP: 192.168.31.96", 启动时 PAGE.replace('DUCK', IP) 把它变成 "192.168.31.96_IP: 192.168.31.96"。
守则纪律: 备份 → assert 锚点 → 替换 → 落盘复核 → py_compile → 模块导入自检; 幂等; 换行写 LF。
用法: python3 patch_duck_console_host.py [duck_console.py 路径]      (默认 /opt/duck-calib/duck_console.py; 打完 systemctl restart duck-console)
"""
import importlib.util
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

SRC = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("/opt/duck-calib/duck_console.py")

FOOT_OLD = """  DUCK_IP: 192.168.31.96<br>
"""
FOOT_NEW = """  <span id="duckip">鸭子地址加载中…</span><br>
"""
# 电脑上跑的训练场 (192.168.31.243:8096) 不是鸭子的服务, 保持写死
SCRIPT_OLD = """tick();
</script></body></html>"""
SCRIPT_NEW = """// 2026-12-19: 内嵌工具的地址跟随浏览器当前访问的主机 (鸭子自己开热点后, 手机访问的是 10.42.0.1; 在家里是 192.168.31.96)。
// 变量名和注释里不要出现那四个字母的大写 —— 启动时 PAGE.replace 会把它替换成 IP, 把代码改坏。
var ROBOT_HOST=location.hostname;
document.querySelectorAll('main iframe[data-port]').forEach(function(f){f.src='http://'+ROBOT_HOST+':'+f.getAttribute('data-port');});
var dip=document.getElementById('duckip'); if(dip) dip.textContent='鸭子地址: '+ROBOT_HOST;
tick();
</script></body></html>"""
IFRAME = re.compile(r'<iframe src="http://DUCK:(\d+)"></iframe>')
BUTTON = re.compile(r"""onclick="location\.href='http://DUCK:(\d+)'" """.rstrip())
TOKEN = "DUCK"


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    raw = SRC.read_text(encoding="utf-8")
    assert "ROBOT_HOST" not in raw, "补丁已存在, 拒绝重复打"
    out, n_if = IFRAME.subn(r'<iframe data-port="\1"></iframe>', raw)
    out, n_btn = BUTTON.subn(r"""onclick="location.href='http://'+location.hostname+':\1'" """.rstrip(), out)
    assert n_if == 6, "应改 6 个 iframe, 实际 %d — 文件版本与预期不符, 什么都不改" % n_if
    assert n_btn == 2, "应改 2 个快捷按钮, 实际 %d" % n_btn
    assert out.count(FOOT_OLD) == 1, "左下角地址行锚点不唯一"
    assert out.count(SCRIPT_OLD) == 1, "脚本结尾锚点不唯一"
    out = out.replace(FOOT_OLD, FOOT_NEW).replace(SCRIPT_OLD, SCRIPT_NEW)
    # 只检查页面字符串内部 (Python 代码里的常量名 / 启动替换那一行本来就要引用它)
    page_lit = re.search(r'PAGE = """(.*?)"""', out, re.S)
    assert page_lit, "找不到 PAGE 字符串"
    assert TOKEN not in page_lit.group(1), "页面字符串里还有写死的地址占位符"

    bak = "%s.bak-host-%s" % (SRC, time.strftime("%Y%m%d-%H%M%S"))
    shutil.copy2(SRC, bak)
    tmp = str(SRC) + ".new"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write(out)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, SRC)

    # ── 落盘复核 ──────────────────────────────────────────────────────────
    back = SRC.read_text(encoding="utf-8")
    assert b"\r\n" not in SRC.read_bytes()
    assert back.count('data-port="') == 6 and "http://" + TOKEN + ":" not in back
    assert 'id="duckip"' in back and "ROBOT_HOST=location.hostname" in back
    r = subprocess.run([sys.executable or "/usr/bin/python3", "-m", "py_compile", str(SRC)],
                       capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, "py_compile 失败: " + r.stderr[-300:]
    spec = importlib.util.spec_from_file_location("duck_console_patched", str(SRC))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    page = m.PAGE.replace(TOKEN, m.DUCK)                      # 与启动时完全相同的替换
    assert page == m.PAGE, "页面字符串里仍有占位符, 启动替换会改到不该改的地方"
    assert "ROBOT_HOST=location.hostname" in page, "替换把 JS 变量名改坏了"
    assert page.count("<iframe data-port=") == 6 and "192.168.31.96_IP" not in page
    assert '<iframe src="http://192.168.31.243:8096"></iframe>' in page, "训练场 iframe 不应被改"
    print("OK 中控台内嵌工具地址改为跟随访问主机 (6 个 iframe + 2 个快捷按钮 + 左下角地址); 备份: %s" % bak)
    return 0


if __name__ == "__main__":
    sys.exit(main())
