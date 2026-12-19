#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""中控台(:8090) 手机宽度适配 (2026-12-19): <=720px 时左侧固定导航 (200px) 改成顶部横条, 内容占满宽度。

为什么: 鸭子开了热点, 用户要用手机打开 http://10.42.0.1:8090。实测 390x760 下导航固定占 200px, 内容区只剩 150px ——
录音台被挤成一条 (标题竖排、按钮变形), 仪表盘右侧被截断 (截图 audio/base_*.png)。
改法: 一段 @media (max-width:720px) 的 CSS (导航变 sticky 顶栏: 第一行 标题 + 地址, 下面是可换行的页签胶囊) + 一个 fitFrame()
(内嵌页高度 = 视口剩余高度; 顶栏高度随页签换行而变, CSS 的 calc(100vh - 140px) 算不准)。桌面宽度 (>720px) 一个像素都不动。

第 2 版 (13:35, 第 1 版走查后改的; 本脚本可直接把第 1 版原地升级):
  ① 页签里的状态是异步加载的, 文字变多会把内嵌页往下挤 (舵机调试页底边超出视口 9px) → ResizeObserver 盯着页面高度, 变了就重算;
  ② 位置按文档坐标算 (与滚动位置无关); 视口高度取 innerHeight 与 clientHeight 里小的那个; 切页签时回到页首;
  ③ 原版工具 (舵机调试的 HLS、IMU 仪表) 是按桌面高度画的, 压到 320px 会自己叠在一起 → 保底高度 (600 / 420px), 页面滚动;
  ④ IMU 页的长串数字在手机上被右边截断 → overflow-wrap:anywhere。
守则纪律: 备份 → assert 锚点 → 替换 → 落盘复核 → py_compile → 模块导入自检; 幂等 (已是当前版就拒绝); 换行写 LF。
注意: 启动时 PAGE.replace 会把页面里那四个字母的大写占位符换成 IP —— 新增的 CSS / JS / 注释里不能出现它 (补丁里有断言)。
用法: python patch_duck_console_mobile.py [duck_console.py 路径]      (默认 /opt/duck-calib/duck_console.py; 打完 systemctl restart duck-console)
验收: node cdp_console_walk.mjs <网址> <前缀> 390 760  (逐个页签截图 + 溢出检查) 与 1280 900 (桌面回归); cdp_console_rec_test.mjs 两档各跑一次。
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

VER = "第 2 版"
CSS_START = "/* 手机宽度 (<=720px, 2026-12-19)"
CSS_END = ".hidden{display:none}\n.badge{display:inline-block"
JS_START = "// 手机宽度 (<=720px): 导航是顶部横条"
JS_END = "let imuTimer=null;\n"
SHOW_FRESH = "  if(id==='imu') imuTick();\n}\n"
SHOW_CALL = "  fitFrame(true);\n}\n"

CSS_BLOCK = CSS_START + r""": 左侧固定导航 (200px) 改成顶部横条 —— 第一行 标题 + 地址, 下面是可换行的页签胶囊; 内容占满宽度。
   内嵌页的高度由脚本 fitFrame() 按视口剩余高度算。桌面宽度 (>720px) 的布局不变。 */
@media (max-width:720px){
body{display:block}
nav{position:sticky;top:0;bottom:auto;min-width:0;width:auto;border-right:none;border-bottom:1px solid var(--line);
padding:8px 10px;display:flex;flex-wrap:wrap;align-items:center;gap:4px}
nav h1{order:-2;flex:1 1 auto;font-size:15px;padding:0;border-bottom:none;white-space:nowrap}
nav>div{order:-1;flex:0 0 auto;margin-top:0 !important;padding:0 !important;border-top:none !important;text-align:right;line-height:1.3}
nav a{flex:0 0 auto;padding:6px 11px;border-left:none;border-radius:999px;white-space:nowrap;font-size:13px}
nav a.active{border-left:none;background:rgba(88,166,255,.22)}
main{margin-left:0;padding:12px}
#imu-detail,.log{overflow-wrap:anywhere}
}
"""
JS_BLOCK = JS_START + """, 高度随页签换行而变, CSS 里 calc(100vh - 140px) 算不准内嵌页高度 → 按“视口剩余高度”现场算。
// 桌面宽度不动作 (那里还是左侧固定导航 + CSS 高度), 只清掉这里写过的行内高度。
// """ + VER + """ (第 1 版用 cdp_console_walk.mjs 走查后改的):
//  ① 页签里的状态是异步加载的, 文字变多会把内嵌页往下挤 → ResizeObserver 盯着每个页面的高度, 变了就重算;
//  ② 位置按文档坐标算 (与滚动位置无关); 视口高度取 innerHeight 与 clientHeight 里小的那个; 切页签时回到页首;
//  ③ 原版工具 (舵机调试的 HLS、IMU 仪表) 是按桌面高度画的, 压到 320px 会自己叠在一起 → 保底高度, 页面滚动。
var FRAME_MIN={'servo':600,'imu':420};
function fitFrame(fromShow){
  var frames=document.querySelectorAll('main iframe');
  var narrow=window.matchMedia('(max-width:720px)').matches;
  if(!narrow){frames.forEach(function(f){f.style.height=''});return;}
  if(fromShow) window.scrollTo(0,0);
  var f=document.querySelector('main > div:not(.hidden) iframe');
  if(!f) return;
  var page=f.parentNode.id.replace('page-','');
  var navH=document.querySelector('nav').getBoundingClientRect().height;
  var top=Math.max(f.getBoundingClientRect().top+window.pageYOffset,navH);
  var vh=Math.min(window.innerHeight,document.documentElement.clientHeight);
  f.style.height=Math.max(vh-top-12,FRAME_MIN[page]||320)+'px';
}
window.addEventListener('resize',function(){fitFrame(false)});
window.addEventListener('orientationchange',function(){setTimeout(function(){fitFrame(false)},300)});
if(window.ResizeObserver){
  var fitO=new ResizeObserver(function(){setTimeout(function(){fitFrame(false)},0)});
  document.querySelectorAll('main > div').forEach(function(d){fitO.observe(d)});
}
"""
TOKEN = "DUCK"


def splice(raw, start, end, block, what):
    """把 [start … end) 换成 block (含 start、不含 end); 没有旧块时插在 end 之前。"""
    assert raw.count(end) == 1, "%s: 结尾锚点不唯一 (%d)" % (what, raw.count(end))
    j = raw.index(end)
    i = raw.find(start)
    if i < 0:
        return raw[:j] + block + raw[j:]
    assert raw.count(start) == 1, "%s: 起始标记不唯一 (%d)" % (what, raw.count(start))
    assert i < j, "%s: 起始标记在结尾锚点之后" % what
    return raw[:i] + block + raw[j:]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    raw = SRC.read_text(encoding="utf-8")
    assert TOKEN not in CSS_BLOCK and TOKEN not in JS_BLOCK, "新增内容里出现了启动替换用的占位符, 会被换成 IP"
    assert VER in JS_BLOCK
    assert raw.count("function fitFrame()") + raw.count("function fitFrame(fromShow)") <= 1, "fitFrame 出现多次, 文件不是预期版本"
    assert "var FRAME_MIN=" not in raw, "补丁已是 %s, 拒绝重复打" % VER
    fresh = "fitFrame" not in raw
    # 基础布局规则必须原样在; 顶栏规则里也有一条 nav a.active{ (升级时共 2 条, 首次打时只有基础那 1 条)
    assert raw.count("nav a.active{") == (1 if fresh else 2), "基础布局规则与预期不符, 什么都不改"
    assert raw.count("main{margin-left:200px;padding:20px;flex:1}") == 1, "基础布局规则与预期不符 (main), 什么都不改"
    assert raw.count("nav{background:var(--nav);border-right:1px solid var(--line);padding:14px 0;min-width:200px;position:fixed") == 1

    out = splice(raw, CSS_START, CSS_END, CSS_BLOCK, "CSS")
    out = splice(out, JS_START, JS_END, JS_BLOCK, "JS")
    if SHOW_CALL in out:                                       # 调用已是带参数的 (不会走到这里: 上面已拒绝重复打)
        pass
    elif "  fitFrame();\n}\n" in out:                          # 第 1 版: show() 里的调用不带参数 → 加参数
        assert out.count("  fitFrame();\n}\n") == 1, "第 1 版的 fitFrame(); 调用应恰好一处"
        out = out.replace("  fitFrame();\n}\n", SHOW_CALL)
    else:                                                      # 第一次打: show() 结尾还没有调用
        assert out.count(SHOW_FRESH) == 1, "show() 结尾锚点不唯一: %d" % out.count(SHOW_FRESH)
        out = out.replace(SHOW_FRESH, "  if(id==='imu') imuTick();\n" + SHOW_CALL)

    bak = "%s.bak-mobile%s-%s" % (SRC, "" if fresh else "2", time.strftime("%Y%m%d-%H%M%S"))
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
    assert back.count("@media (max-width:720px)") == 1 and back.count("function fitFrame(fromShow)") == 1
    assert "function fitFrame()" not in back and back.count("var FRAME_MIN=") == 1 and VER in back
    assert back.count(SHOW_CALL) == 1 and back.count("  fitFrame();\n") == 0, "show() 里应恰好调用一次 fitFrame(true)"
    assert back.count("new ResizeObserver(") == 1 and "#imu-detail,.log{overflow-wrap:anywhere}" in back
    assert back.count("nav a.active{") == 2 and back.count("main{margin-left:0;padding:12px}") == 1, "顶栏规则应恰好一套"
    assert back.count("onclick=\"show('") >= 10 and "main{margin-left:200px;padding:20px;flex:1}" in back
    assert "nav{background:var(--nav);border-right:1px solid var(--line);padding:14px 0;min-width:200px;position:fixed" in back
    r = subprocess.run([sys.executable or "/usr/bin/python3", "-m", "py_compile", str(SRC)],
                       capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, "py_compile 失败: " + r.stderr[-300:]
    spec = importlib.util.spec_from_file_location("duck_console_patched", str(SRC))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    page = m.PAGE.replace(TOKEN, m.DUCK)                      # 与启动时完全相同的替换
    assert page == m.PAGE, "页面字符串里仍有占位符, 启动替换会改到不该改的地方"
    assert page.count("@media (max-width:720px)") == 1 and "function fitFrame(fromShow)" in page
    assert page.index("@media (max-width:720px)") < page.index("</style>") < page.index("<script>") < page.index("function fitFrame(fromShow)")
    print("OK 中控台手机宽度适配 (%s) 已%s; 备份: %s" % (VER, "打上" if fresh else "原地升级", bak))
    return 0


if __name__ == "__main__":
    sys.exit(main())
