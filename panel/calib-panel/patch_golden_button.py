#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""标定台加「刷新金标」按钮(2026-12-13 用户要求):
  server.py  + POST /api/golden_refresh  → 跑 config_guard --refresh, 回传输出
  index.html + 表头按钮 🛡 刷新金标 + onclick 处理器(confirm→api→toast)
背景: 校零存 /etc/robot/feetech-ft5/hd1910-calibration.toml, 但 config_guard 的金标
不会自动跟新——不刷新的话, 下次掉电自愈会把新校零回滚成旧零位(12-08 已踩过同族坑)。
守则纪律: 备份→替换 assert→grep 复核; 幂等(已打过补丁则拒绝)。"""
import shutil
import subprocess
import sys
import time

SRV = "/opt/duck-calib/server.py"
HTML = "/opt/duck-calib/index.html"

srv = open(SRV, encoding="utf-8").read()
html = open(HTML, encoding="utf-8").read()

assert "golden_refresh" not in srv and "btnGoldenRefresh" not in html, "补丁已存在, 拒绝重复打"

# ── 1. server.py: /api/mode 块后插入新路由 ────────────────────────────────
A1 = """                    self._json(run_service_sh(target))"""
B1 = """                    self._json(run_service_sh(target))
            elif p == "/api/golden_refresh":
                # 2026-12-13 用户要求: 校零保存后一键刷新 config_guard 金标,
                # 防掉电自愈时把新校零回滚成金标里的旧零位。固定参数跑官方脚本, 无用户输入。
                import subprocess as _sp
                r = _sp.run(
                    ["/usr/bin/python3", "/opt/duck/ota/config_guard.py", "--refresh"],
                    capture_output=True, text=True, timeout=30)
                self._json({"rc": r.returncode,
                            "out": (r.stdout + r.stderr).strip()[-1500:]})"""
assert srv.count(A1) == 1, "server.py 锚点不唯一: %d" % srv.count(A1)
srv = srv.replace(A1, B1)

# ── 2. index.html: 表头按钮 ───────────────────────────────────────────────
A2 = """    <button id="btnToMotion">▶ 回运动模式</button>"""
B2 = """    <button id="btnToMotion">▶ 回运动模式</button>
    <button id="btnGoldenRefresh" title="校零保存后点一下：把当前校准刷新进 config_guard 金标，防止掉电自愈回滚到旧零位">🛡 刷新金标</button>"""
assert html.count(A2) == 1, "index.html 按钮锚点不唯一: %d" % html.count(A2)
html = html.replace(A2, B2)

# ── 3. index.html: JS 处理器(btnToMotion 块尾后) ──────────────────────────
A3 = """  r.ok?toast("已回运动模式 ✓"):toast("切换失败："+(r.output||""),true);
  refreshAll();
};"""
B3 = """  r.ok?toast("已回运动模式 ✓"):toast("切换失败："+(r.output||""),true);
  refreshAll();
};
$("#btnGoldenRefresh").onclick=async()=>{
  if(!confirm("把当前校准/配置刷新进 config_guard 金标？\\n（校零保存后应点一次，否则掉电恢复会回滚到旧零位）"))return;
  toast("刷新金标中…");
  const r=await api("/api/golden_refresh",{});
  toast((r.rc===0?"金标已刷新 ✓\\n":"金标刷新失败 rc="+r.rc+"\\n")+(r.out||"").split("\\n").slice(-4).join("\\n"));
};"""
assert html.count(A3) == 1, "index.html JS 锚点不唯一: %d" % html.count(A3)
html = html.replace(A3, B3)

# ── 备份 + 原子落盘 ───────────────────────────────────────────────────────
ts = time.strftime("%Y%m%d-%H%M%S")
for path, text in ((SRV, srv), (HTML, html)):
    bak = "%s.bak-goldenbtn-%s" % (path, ts)
    shutil.copy2(path, bak)
    tmp = path + ".new"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(text)
        f.flush()
        import os as _os
        _os.fsync(f.fileno())
    import os as _os
    _os.replace(tmp, path)
    print("备份:", bak)

# ── 落盘复核(grep 原文件, 不信脚本自己的打印) ─────────────────────────────
back_srv = open(SRV, encoding="utf-8").read()
back_html = open(HTML, encoding="utf-8").read()
assert "golden_refresh" in back_srv and "config_guard.py" in back_srv
assert back_srv.count('elif p == "/api/golden_refresh"') == 1
assert "btnGoldenRefresh" in back_html and back_html.count("btnGoldenRefresh") == 2  # 按钮+JS
print("OK 补丁落盘并复核通过")
