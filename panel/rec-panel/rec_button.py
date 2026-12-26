#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""鸭子录音台 (stdlib, 2026-12-17 23:45 重写): 手机/电脑浏览器开 http://<鸭子IP>:8088 自己点录音。

交互约定 (上一版的教训 —— 用户“点了没反应”, 而我没能在真实浏览器里点一遍就交付了):
  1. 页面一打开就显示“● 已连接鸭子 / ○ 连不上鸭子”, 连接状态看得见, 不静默;
  2. 任何请求失败都把原因写在页面顶上;
  3. 录音时左右声道实时电平条 (每 200 ms 轮询 /api/state, 不依赖 SSE / WebSocket —— 失败面最小);
  4. 录完直接给结论: 没信号 / 削顶 / 只有底噪 / 有声音, 并给出“高出底噪多少 dB”
     (2026-12-18 01:00 加: 风扇常驻底噪约 -35 dBFS, 旧判定“不为零就叫有信号”说明不了问题; 断路时也不是精确零而是几个码);
  5. ?selftest=1 自检模式: 页面自己把“点录音 → 录 3 s → 点停止”走一遍, 结果写进 <pre id=selftest>,
     供无头 Chrome (--dump-dom) 做真实浏览器验收 —— ZCode 内置浏览器会拦截页内请求, 不能拿它验交互。
后端: arecord -t raw → 管道 → 边算电平边写 wav; 开始前跑 /root/mic_route.sh on (幂等); 回放走 aplay; 最长 120 s 自动停。
v4 (2026-12-25, 录音杂音专项): ① 起流前先看路由寄存器 —— 原来断开 (开机后第一次) 写 on 后等 0.6 s 再起流 (ADC 上电瞬变实测
   直流 +10775 码、~100 ms 才稳, 这就是以前每段录音开头“噗 + 锯齿”的来源), 原来就通则不等; ② 去直流改成有状态的一阶跟踪
   (不再“每 100 ms 减本块均值”留台阶); ③ 录完后台自动降噪 (voice_enh.py) 生成 <名字>.clean.wav, 页面给「回放（已降噪）」
   「原始（对比）」两个键和前后指标。依赖: 系统 numpy + /root/voice_enh.py (缺 numpy 时仍可录音, 退回旧算法)。
用法: 2026-12-18 起是系统服务 rec-button.service (开机自启; 改完代码 systemctl restart rec-button), 不再手工 nohup;
      中控台(:8090) 的「🎙️ 录音台」页签用 iframe 嵌入本页, 手机仍可直接开 http://<鸭子IP>:8088
"""
import array
import glob
import json
import math
import os
import signal
import subprocess
import sys
import threading
import time
import urllib.parse
import wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

try:
    import numpy as np                                    # 去直流 / 算统计 / 降噪都要; 没装也能录 (退回逐块的旧算法)
except Exception:
    np = None
try:
    import voice_enh as ve                                # /root/voice_enh.py (和本文件同目录)
except Exception:
    ve = None
NP = np is not None

SR, CH = 48000, 2
FRAMES = SR // 10                      # 100 ms 一块的帧数
NEED = FRAMES * CH * 2                 # 同一块的字节数
MAX_SEC = 120
REC_DIR = "/root"
ALLOWED = ("mic_rec_", "mic_voice", "beep")
S = {"proc": None, "file": None, "t0": 0.0, "last": None, "level": [0, 0], "peak": [0, 0], "err": None, "prep": False, "enh": {}}
LK = threading.Lock()
PLAY = None
# 2026-12-25 实测 (settle_probe4.py, 20 ms 一块看直流): 路由断开 → 写 on → 立刻起流, 第一块直流 +10775 / +12253 码、交流 RMS 2465,
# 约 100 ms 后才稳; 路由原本就通时重写 on 没有瞬变。所以: 原来断开 → 写 on 后等 SETTLE 秒再起流; 原来就通 → 不等。
# 另: 流已经在跑时才给 ADC 上电, 这条流一直是 0 (要重起一条流) —— 所以必须先写 on 再起 arecord, 顺序不能反。
SETTLE = 0.6
ROUTE_ON = (("0x13", "0x74"), ("0x16", "0x74"), ("0x0f", "0x18"), ("0x10", "0x18"))   # mic_route.sh on 写入的值 (i2cget 回显小写)
HPF_HZ = 15.0                       # 直流跟踪的截止频率 (语音最低基频 85 Hz 以上, 不受影响)
_A = 1.0 - math.exp(-2.0 * math.pi * HPF_HZ / SR)
_W = {}

PAGE = r"""<!doctype html><html lang=zh><head><meta charset=utf-8>
<meta name=viewport content="width=device-width,initial-scale=1,user-scalable=no">
<title>鸭子录音台</title><style>
:root{--bg:#1c1e22;--card:#26292f;--fg:#eee;--mut:#9aa;--ok:#3fbf6f;--bad:#e05252}
*{box-sizing:border-box;-webkit-tap-highlight-color:transparent}
body{margin:0;font-family:system-ui,-apple-system,"PingFang SC","Microsoft YaHei",sans-serif;background:var(--bg);color:var(--fg);
     max-width:520px;margin:0 auto;padding:16px;touch-action:manipulation}
h1{font-size:20px;margin:4px 0 10px;display:flex;align-items:center;gap:10px}
#conn{font-size:14px;padding:4px 10px;border-radius:999px;background:#333;color:var(--mut);white-space:nowrap;
      max-width:62%;overflow:hidden;text-overflow:ellipsis}
#conn.ok{background:rgba(63,191,111,.15);color:var(--ok)} #conn.bad{background:rgba(224,82,82,.18);color:var(--bad)}
#err{display:none;background:rgba(224,82,82,.15);color:#ffb4b4;border-left:4px solid var(--bad);padding:8px 10px;
     border-radius:6px;font-size:14px;margin:8px 0;word-break:break-all}
#rec{display:block;width:150px;height:150px;margin:18px auto 10px;border-radius:50%;border:none;font-size:24px;font-weight:600;
     color:#fff;background:#c62828;box-shadow:0 6px 24px rgba(198,40,40,.45);cursor:pointer;transition:transform .08s}
#rec:active{transform:scale(.95)} #rec.on{background:#eee;color:#c62828;animation:pulse 1s infinite}
@keyframes pulse{50%{box-shadow:0 0 0 14px rgba(238,238,238,.08)}}
.meter{margin:8px 0} .meter .lab{display:flex;justify-content:space-between;font-size:14px;color:var(--mut)}
.bar{height:18px;border-radius:9px;background:#15171a;overflow:hidden;margin-top:3px}
.bar i{display:block;height:100%;width:0;background:linear-gradient(90deg,#3fbf6f,#f5c542 70%,#e05252);transition:width .15s}
.row{display:flex;gap:8px;margin-top:12px} .row button{flex:1;padding:13px 0;font-size:16px;border:none;border-radius:10px;
     background:#2e6b3e;color:#fff;cursor:pointer} .row button:active{filter:brightness(1.2)}
.row button.o{background:#3a4650}
.row2{display:flex;margin-top:8px} .row2 button{flex:1;padding:9px 0;font-size:14px;border:none;border-radius:10px;background:#2a2d33;
      color:#b9c5c5;cursor:pointer}
button:disabled{opacity:.42;cursor:default}
#st{margin-top:14px;padding:10px 12px;background:var(--card);border-radius:8px;font-size:15px;line-height:1.6;word-break:break-all}
.badge{display:inline-block;padding:1px 8px;border-radius:6px;font-size:13px;margin-right:6px}
.badge.zero{background:rgba(224,82,82,.18);color:#ff9d9d}.badge.sig{background:rgba(63,191,111,.18);color:#7fe0a5}
.badge.clip{background:rgba(245,197,66,.16);color:#f5d97a}
.badge.flat{background:rgba(154,170,170,.14);color:#b9c5c5}
.n{white-space:nowrap;word-break:keep-all}
h2{font-size:16px;color:var(--mut);font-weight:500;margin:16px 0 4px}
#files .it{display:flex;gap:6px;align-items:stretch;margin:6px 0}
#files .it button{padding:11px 12px;background:var(--card);color:#cfe;border:none;border-radius:8px;font-size:15px;text-align:left;
                  cursor:pointer;white-space:nowrap}
#files .it button.c{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis}
#files .it button.o{flex:0 0 auto;color:#9ab;background:#2a2d33}
#files .sz{font-size:12px;color:var(--mut);align-self:center;white-space:nowrap}
#files button:active{background:#343841}
#selftest{display:none;color:#8fd}
</style></head><body>
<h1>🦆 录音台 <span id=conn>连接中…</span></h1>
<div id=err></div>
<button id=rec>● 录音</button>
<div class=meter><div class=lab><span>左声道 · J2 咪头</span><span id=pl>峰值 —</span></div><div class=bar><i id=bl></i></div></div>
<div class=meter><div class=lab><span>右声道 · J9 咪头</span><span id=pr>峰值 —</span></div><div class=bar><i id=br></i></div></div>
<div class=row><button id=play disabled>▶ 回放（已降噪）</button><button id=raw class=o disabled>▶ 原始（对比）</button></div>
<div class=row2><button id=beep>▶ 测试音（10 秒）</button></div>
<div id=st>—</div>
<h2>最近录音（点一条就在鸭子上放）</h2><div id=files>加载中…</div>
<pre id=selftest></pre>
<script>
var $=function(i){return document.getElementById(i)},S=null,busy=false,pend=false;
function conn(ok,msg){var c=$('conn');c.className=ok?'ok':'bad';c.textContent=ok?'● 已连接鸭子':'○ 连不上鸭子：'+(msg||'');}
function esc(s){return String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');}
function showErr(m){var e=$('err');if(!m){e.style.display='none';return}e.style.display='block';e.textContent=m;}
async function api(p,o){var r=await fetch(p,o);if(!r.ok)throw new Error('HTTP '+r.status);return r.json();}
function db(p){return p<=0?0:Math.max(0,Math.round((20*Math.log(p/32767)+60)/60*100));}
function N(x){return '<span class=n>'+x+'</span>';}   // 数字不折行 (2026-12-18 截图里 511.8 被拆成 51 / 1.8)
function badge(l){if(l.verdict=='zero')return '<span class="badge zero">没信号 · 录音通路没通</span>';
 if(l.verdict=='clip')return '<span class="badge clip">削顶 '+l.clip_pct+'% · 输入过载或接触不良</span>';
 // 旧判据 (100 ms 块峰值 p90−p10 ≥ 6 dB) 会把小声说话判成“只有底噪”(12-25 实测 mic_rec_232950: 说话 −32 dBFS);
 // 降噪完成后改用降噪测得的信噪比 (200–4000 Hz 帧电平 p90−p10): 12-25 手头录音里只有底噪的 1.8–5.3 dB、有说话的 ≥ 6.2 dB
 var e=l.enh;
 if(e&&e.state=='done'&&e.snr_before_db>=6.0)return '<span class="badge sig">有声音 ✓（测得信噪比 '+e.snr_before_db+' dB）</span>';
 return l.verdict=='flat'?'<span class="badge flat">只有底噪 · 电平一直平稳，没录到说话/声音</span>':'<span class="badge sig">有声音 ✓</span>';}
function enhText(e){
 if(!e)return "";
 if(e.state=='run')return '<br>⏳ 正在降噪…（11 秒录音约 3 秒）';
 if(e.state=='err')return '<br><span style="color:#ffb4b4">降噪失败：'+esc(e.err)+'</span>（原始录音还能回放）';
 return '<br>降噪完成：用 <b>'+esc(e.ch)+'</b> 咪头 · 用时 '+N(e.took+' s')
  +'<br>信噪比 '+N(e.snr_before_db+' dB')+' → <b>'+N(e.snr_after_db+' dB')+'</b>'
  +' · 底噪 '+N(e.noise_before_dbfs+' dBFS')+' → '+N(e.noise_after_dbfs+' dBFS')
  +(e.tones&&e.tones.length?'<br>挖掉的稳态单音：'+N(e.tones.join(' / ')+' Hz'):"");}   // 单位和数字包成一个不换行的整体 (卡片是 word-break:break-all, 否则 dBFS 会被拆成 dBF / S)
function render(s){S=s;
 var prep=!!s.prep;
 $('rec').className=s.rec?'on':'';$('rec').textContent=s.rec?('■ 停止 '+Math.floor(s.elapsed)+'s'):(prep?'… 正在打开咪头':'● 录音');
 var pk=s.rec?s.peak:(s.last?s.last.peak:[0,0]),lv=s.rec?s.level:pk;
 $('bl').style.width=db(lv[0])+'%';$('br').style.width=db(lv[1])+'%';
 $('pl').textContent='峰值 '+pk[0];$('pr').textContent='峰值 '+pk[1];
 showErr(s.err||'');
 var e=s.last?s.last.enh:null;
 $('play').disabled=!(e&&e.state=='done');$('raw').disabled=!s.last;
 $('st').innerHTML=s.rec?('🔴 录音中 · '+Math.floor(s.elapsed)+' s（最长 120 s 自动停）')
   :(prep?'⏳ 正在接通咪头…（第一次录音要等 0.6 秒）<br>':"")
    +(s.playing?'▶ 正在鸭子喇叭上播放…<br>':"")
    +(s.last?(badge(s.last)+'<br>'+N(s.last.name)+' · '+N(s.last.sec)+' s<br>峰值 左 '+N(s.last.peak[0])+' / 右 '+N(s.last.peak[1])
            +'<br>RMS 左 '+N(s.last.rms[0])+' / 右 '+N(s.last.rms[1])
            +(s.last.dyn?'<br>底噪 左 '+N(s.last.dyn.floor[0]+' dBFS')+' / 右 '+N(s.last.dyn.floor[1]+' dBFS')
               +'<br>高出底噪 左 '+N(s.last.dyn.above[0]+' dB')+' / 右 '+N(s.last.dyn.above[1]+' dB'):'')
            +enhText(e))
      :(prep?"":'还没录过。点上面的红按钮开始。'));}
async function poll(){if(pend)return;pend=true;try{render(await api('/api/state'));conn(true);}catch(e){conn(false,e.message);}pend=false;}
async function files(){try{var l=await api('/api/list');
 $('files').innerHTML=l.map(function(f){return '<div class=it>'
   +(f.c?'<button class=c data-n="'+f.n.replace('.wav','.clean.wav')+'">▶ 降噪 · '+f.n+'</button><button class=o data-n="'+f.n+'">原始</button>'
        :'<button class=c data-n="'+f.n+'">▶ '+f.n+'</button>')
   +'<span class=sz>'+f.s+'</span></div>';}).join('')||'（无）';}
 catch(e){$('files').textContent='读不到列表：'+e.message;}}
async function act(p){if(busy)return;busy=true;try{await api(p,{method:'POST'});}catch(e){conn(false,e.message);showErr('操作失败：'+e.message);}
 await poll();await files();busy=false;}
$('rec').onclick=function(){act('/api/rec');};
$('play').onclick=function(){act('/api/play/lastclean');};
$('raw').onclick=function(){act('/api/play/last');};
$('beep').onclick=function(){act('/api/play/beep10.wav');};
$('files').onclick=function(e){var b=e.target.closest('button');if(b&&b.dataset.n)act('/api/play/'+encodeURIComponent(b.dataset.n));};
setInterval(poll,200);poll();files();
if(location.search.indexOf('selftest')>=0)(async function(){
 var L=[],sl=function(ms){return new Promise(function(r){setTimeout(r,ms);});};
 var put=function(){$('selftest').style.display='block';$('selftest').textContent='SELFTEST '+JSON.stringify(L);};
 try{await sl(1500);L.push('conn='+$('conn').className);L.push('files0='+$('files').children.length);put();
  $('rec').click();await sl(3000);L.push('during="'+$('rec').textContent+'"');L.push('level='+JSON.stringify(S&&S.level));put();
  $('rec').click();
  for(var i=0;i<250;i++){await sl(200);if(S&&S.last&&!S.rec&&!S.prep&&S.last.enh&&S.last.enh.state!='run')break;}   // 等录完 + 降噪完 (最多 50 s)
  L.push('after="'+$('rec').textContent+'"');
  L.push('last='+(S&&S.last?(S.last.name+' zero='+S.last.zero+' peak='+S.last.peak+' sec='+S.last.sec):'-'));
  L.push('enh='+JSON.stringify(S&&S.last&&S.last.enh));
  L.push('playDisabled='+$('play').disabled+' rawDisabled='+$('raw').disabled+' files='+$('files').children.length);
  if(S&&S.last&&S.last.enh&&S.last.enh.state=='done'){$('play').click();await sl(700);L.push('playing='+S.playing);}
  L.push('err="'+$('err').textContent+'"');L.push('conn2='+$('conn').className);
 }catch(e){L.push('error='+e.message);}put();})();
</script></body></html>"""


def dyn_stats(log):
    """逐块 (100 ms) 峰值的第 10 / 第 90 百分位 → 底噪电平 floor 与“高出底噪”的动态范围 above (dB)。
    为什么用分位数而不是平均值: 说话只占录音的一小段, 平均值会被底噪淹没; p10 是没说话时的电平, p90 是最响的那一成。"""
    if not log:
        return None
    out = {"floor": [], "above": []}
    for c in (0, 1):
        v = sorted(20.0 * math.log10(max(1.0, float(p[c])) / 32767.0) for p in log)
        lo, hi = v[len(v) // 10], v[(len(v) * 9) // 10]
        out["floor"].append(round(lo, 1))
        out["above"].append(round(hi - lo, 1))
    return out


def wav_stats(path, dyn=None):
    try:
        with wave.open(path, "rb") as w:
            n, ch = w.getnframes(), w.getnchannels()
            raw = w.readframes(n)
        if NP:
            # 2026-12-25 改用 numpy: 原来逐样本 Python 循环, 鸭子上 11 s 录音要一两秒才出结论
            a = np.frombuffer(raw, dtype="<i2").reshape(-1, ch) if n else np.zeros((0, ch), dtype="<i2")
            pk = [int(np.abs(a[:, c]).max()) if n else 0 for c in (0, 1)]
            rms = [float(np.sqrt(np.mean(a[:, c].astype(np.float64) ** 2))) if n else 0.0 for c in (0, 1)]
            hot = int(np.count_nonzero((a >= 32000) | (a <= -32000)))
            tot = max(1, int(a.size))
        else:
            a = array.array("h", raw)
            pk = [max([abs(v) for v in a[c::2]] or [0]) for c in (0, 1)]
            rms = [(sum(v * v for v in a[c::2]) / max(1, n)) ** 0.5 for c in (0, 1)]
            hot = sum(1 for v in a if v >= 32000 or v <= -32000)
            tot = max(1, len(a))
        # 削顶比例: 贴近满幅的样本占比 (2026-12-18 00:13: 直流灌满 + 削顶的垃圾曾被判成“有信号”)
        clip_pct = round(100.0 * hot / tot, 1)
        # 判定 (2026-12-18 01:00 改; 阈值来自实测): 风扇常驻时 100 ms 块峰值约 1500 (PGA 12 dB), 通路断开时只有几个码 → <50 判没信号;
        # 用户实测: 只有风扇时 p90-p10 约 1 dB, 对着咪头说话 / 碰线 ≥ 10 dB → 6 dB 为界。
        above = max(dyn["above"]) if dyn else 99.0
        if max(pk) < 50:
            verdict = "zero"
        elif clip_pct >= 5.0:
            verdict = "clip"
        elif above < 6.0:
            verdict = "flat"
        else:
            verdict = "sig"
        return {"name": os.path.basename(path), "sec": round(n / float(SR), 1), "peak": pk,
                "rms": [round(x, 1) for x in rms], "zero": verdict == "zero", "clip_pct": clip_pct,
                "dyn": dyn, "verdict": verdict}
    except Exception as e:
        return {"name": os.path.basename(path), "sec": 0, "peak": [0, 0], "rms": [0, 0], "zero": True, "clip_pct": 0,
                "verdict": "zero", "err": str(e)[:120]}


def dc_track(x, d0):
    """x: (n, 2) float → (n, 2) 每个样本的直流估计; d0 (2,) 是上一块末尾的估计。
    一阶跟踪 d[k] = d[k-1] + _A·(x[k] − d[k-1]) 用“指数加权累加和”整块一次算 (递推没法向量化, 累加和可以):
      d[k] = a^(k+1)·d0 + _A·a^k·Σ_{j≤k} x[j] / a^j,  a = 1 − _A。
    a^(n-1) 在 100 ms 块末尾是 8e-5, float64 够用。(第一版把初值项写成 a^k·d0, 每块起点差 _A·d0 ≈ 3 码 —— test_rec_v4.py 的
    “与逐样本递推一致”判据抓到的。)"""
    n = len(x)
    w = _W.get(n)
    if w is None:
        w = ((1.0 - _A) ** np.arange(n, dtype=np.float64))[:, None]
        _W[n] = w
    return (1.0 - _A) * w * d0 + (_A * w) * np.cumsum(x / w, axis=0)


def reader(proc, path):
    """读 arecord 的原始输出: 每 100 ms 一块, 每个样本减去“跟踪中的直流”, 算峰值、写 wav。
    arecord 退出 = 录音结束。写进 wav 的是去直流后的信号 (回放时不会被直流顶到喇叭上)。
    2026-12-25 改: 原来是“每块减掉本块均值” —— 直流在块与块之间不一样 (哼声 / 漂移, 几十到一百多码),
    减完在块边界留台阶 (10 Hz 一串咔哒); 改成一阶跟踪 (状态跨块连续), 第一块的均值当初值 (起流时滤波器自己不产生阶跃)。"""
    err = b""
    failed = None
    todo = False
    log = []                                  # 每块 (100 ms) 的左右峰值, 录完算底噪 / 高出底噪 (dyn_stats)
    d0 = None
    try:
        with wave.open(path, "wb") as w:
            w.setnchannels(CH)
            w.setsampwidth(2)
            w.setframerate(SR)
            buf = b""
            while True:
                b = proc.stdout.read(NEED - len(buf))
                if not b:
                    break
                buf += b
                if len(buf) >= NEED:
                    a = array.array("h", buf[:NEED])
                    buf = buf[NEED:]
                    if NP:
                        x = np.frombuffer(a, dtype="<i2").astype(np.float64).reshape(FRAMES, CH)
                        if d0 is None:
                            d0 = x.mean(axis=0)
                        d = dc_track(x, d0)
                        d0 = d[-1]
                        y = np.clip(np.rint(x - d), -32768, 32767).astype("<i2")
                        lv = [int(np.abs(y[:, c]).max()) for c in (0, 1)]
                        inter = y.tobytes()
                    else:
                        lv, acs = [], []
                        for c in (0, 1):
                            col = a[c::2]
                            m = sum(col) / float(len(col))
                            ac = array.array("h", (max(-32768, min(32767, int(round(v - m)))) for v in col))
                            acs.append(ac)
                            lv.append(max(abs(v) for v in ac))
                        inter = array.array("h")
                        for i in range(FRAMES):
                            inter.append(acs[0][i])
                            inter.append(acs[1][i])
                        inter = inter.tobytes()
                    log.append(lv)
                    w.writeframes(inter)
                    with LK:
                        S["level"] = lv
                        S["peak"] = [max(S["peak"][0], lv[0]), max(S["peak"][1], lv[1])]
    except Exception as e:
        # 2026-12-18 00:20 已发生: 处理代码抛异常 (未定义的常量 FRAMES) → finally 里读 arecord 的 stderr 永久阻塞 →
        # 异常被吞、状态卡在“录音中”、arecord 卡在写管道。所以处理代码一出错, 先让 arecord 停下, 再把错误亮出来。
        failed = "%s: %s" % (type(e).__name__, e)
        try:
            proc.send_signal(signal.SIGINT)
        except Exception:
            pass
    finally:
        # stdout 我们已经读完了; 关掉再 communicate (只收 stderr), 3 s 内不退就强杀
        try:
            proc.stdout.close()
        except Exception:
            pass
        proc.stdout = None
        try:
            _, err = proc.communicate(timeout=3)
        except subprocess.TimeoutExpired:
            proc.kill()
            _, err = proc.communicate()
        rc = proc.returncode
        with LK:
            S["proc"] = None
            size = os.path.getsize(path) if os.path.isfile(path) else 0
            if failed:
                S["err"] = "录音失败（处理代码出错）: " + failed[:240]
            # 正常停止 = SIGINT 打断 arecord, 它会打印 "Aborted by signal Interrupt..." 并以非 0 码退出 —— 这不是错误 (自检 23:47 抓到误报)。
            # 只有 wav 里没有数据才算失败。
            elif size <= 44:
                S["err"] = "录音失败：" + (err.decode("utf-8", "replace").strip()[-300:] or "arecord 没有产出任何数据 (退出码 %s)" % rc)
            S["last"] = wav_stats(path, dyn_stats(log))
            todo = not failed and size > 44
    if todo and ENH_ON():
        threading.Thread(target=enhance, args=(path,), daemon=True).start()


def route_on():
    """接通 J2/J9 录音路由 (mic_route.sh on, 幂等)。返回起流前要不要等:
    寄存器原来就是 on 的值 → False (重写一遍没有瞬变, 12-25 实测); 原来是断开的 (开机后 / 被别的脚本改过) → True
    (ADC 上电瞬变: 第一块直流 +10775 码, ~100 ms 才稳)。codec 不应答 / 脚本失败 → 抛错 (原来忽略返回码)。"""
    on = True
    for reg, val in ROUTE_ON:
        try:
            out = subprocess.run(["i2cget", "-y", "10", "0x18", reg], capture_output=True, text=True, timeout=3).stdout.strip().lower()
        except Exception:
            out = ""
        on = on and out == val
    r = subprocess.run(["bash", "/root/mic_route.sh", "on"], capture_output=True, text=True, timeout=10)
    if r.returncode != 0 or "OK mic on" not in r.stdout:
        raise RuntimeError("接不通咪头 (mic_route.sh): " + (r.stdout + r.stderr).strip()[-200:])
    return not on


def ENH_ON():
    return NP and ve is not None


def start_rec():
    with LK:
        S["prep"] = True
        S["err"] = None
    threading.Thread(target=_start, daemon=True).start()


def _start():
    """接路由 → (需要时) 等稳定 → 起 arecord → 读数线程。放线程里: 接路由 + 等稳定要 0.1–0.8 s, 不挡 HTTP。"""
    try:
        if route_on():
            time.sleep(SETTLE)
        fn = os.path.join(REC_DIR, "mic_rec_%s.wav" % time.strftime("%H%M%S"))
        p = subprocess.Popen(["arecord", "-D", "hw:0,0", "-f", "S16_LE", "-r", str(SR), "-c", str(CH), "-t", "raw"],
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    except Exception as e:
        with LK:
            S["prep"] = False
            S["err"] = "录音失败：%s: %s" % (type(e).__name__, str(e)[:200])
        return
    with LK:
        S.update(proc=p, file=fn, t0=time.time(), level=[0, 0], peak=[0, 0], err=None, prep=False)
    threading.Thread(target=reader, args=(p, fn), daemon=True).start()


def enhance(path):
    """录完自动降噪 (2026-12-25): voice_enh.enhance_stereo → 同名 .clean.wav (单声道内容, 双声道容器, 喇叭放左声道)。
    结果放 S["enh"][录音名], 页面经 /api/state 的 last.enh 读; 出错只记错 —— 原始录音和它的回放不受影响。
    耗时: 鸭子上约 3 s / 11 s 录音 (纯 numpy)。"""
    name = os.path.basename(path)
    t0 = time.time()
    with LK:
        S["enh"][name] = {"state": "run"}
    try:
        sr, x = ve.read_wav(path)
        y, rep = ve.enhance_stereo(sr, x)
        out = path[:-4] + ".clean.wav"
        ve.write_wav(out, sr, y, stereo=True)
        info = dict(rep)
        info.update({"state": "done", "file": os.path.basename(out), "took": round(time.time() - t0, 1)})
    except Exception as e:
        info = {"state": "err", "err": "%s: %s" % (type(e).__name__, str(e)[:160])}
    with LK:
        for k in list(S["enh"])[:-12]:
            del S["enh"][k]
        S["enh"][name] = info


def stop_rec():
    p = S["proc"]
    if p is not None and p.poll() is None:
        p.send_signal(signal.SIGINT)
    t = time.time()
    while S["proc"] is not None and time.time() - t < 4:
        time.sleep(0.05)
    if S["proc"] is not None and p is not None:
        p.kill()                      # 4 s 还没停: 强杀, 绝不让状态卡在“录音中”


def state():
    rec = S["proc"] is not None
    el = time.time() - S["t0"] if rec else 0
    if rec and el > MAX_SEC:
        stop_rec()
        rec, el = False, 0
    last = None
    with LK:
        if S["last"]:
            last = dict(S["last"])                                  # 拷一份: 降噪线程在换 S["enh"], 不在序列化中途改 S["last"]
            last["enh"] = S["enh"].get(last.get("name"))
    return {"rec": rec, "prep": S["prep"], "elapsed": el, "last": last, "level": S["level"], "peak": S["peak"], "err": S["err"],
            "playing": PLAY is not None and PLAY.poll() is None}


def play(fn):
    global PLAY
    if PLAY is not None and PLAY.poll() is None:
        PLAY.terminate()
    try:
        PLAY = subprocess.Popen(["aplay", "-D", "hw:0,0", "-f", "S16_LE", "-r", str(SR), "-c", str(CH), fn],
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception as e:
        PLAY = None
        with LK:
            S["err"] = "回放失败：aplay 起不来 (%s: %s)" % (type(e).__name__, e)


class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def _send(self, body):
        b = body.encode("utf-8")
        ct = "application/json" if body.startswith(("{", "[")) else "text/html"
        self.send_response(200)
        self.send_header("Content-Type", ct + "; charset=utf-8")
        self.send_header("Content-Length", str(len(b)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        if self.path == "/" or self.path.startswith("/?"):
            self._send(PAGE)
        elif self.path == "/api/state":
            self._send(json.dumps(state()))
        elif self.path == "/api/list":
            # 2026-12-25: 列的是原始录音; c = 有没有对应的 <名字>.clean.wav (降噪版)。.clean.wav 自己不单列。
            # 按修改时间新的在前 (原来按文件名倒序: 文件名只有时分秒, 跨零点后 02 点的录音会排在 23 点的后面 —— 12-25 截图验收员发现)
            fs = sorted(glob.glob(REC_DIR + "/mic_rec_*.wav") + glob.glob(REC_DIR + "/mic_voice*.wav"), key=os.path.getmtime, reverse=True)
            fs = [f for f in fs if not f.endswith(".clean.wav")][:12]
            self._send(json.dumps([{"n": os.path.basename(f), "s": "%.1f MB" % (os.path.getsize(f) / 1e6),
                                    "c": os.path.isfile(f[:-4] + ".clean.wav")} for f in fs]))
        else:
            self.send_error(404)

    def do_POST(self):
        if self.path == "/api/rec":
            if S["proc"] is not None:
                stop_rec()
            elif not S["prep"]:                 # 正在接路由: 这次点按不算 (按钮此时显示“正在打开咪头”)
                start_rec()
            self._send("{}")
        elif self.path.startswith("/api/play/"):
            # 2026-12-18 00:05 修: "last" 是内部别名 (= 刚录的那条), 之前错误地拿它去过文件名白名单 → 用户点“回放刚录的”报“不能播放: last”。
            # 2026-12-25 加 "lastclean" = 刚录那条的降噪版。
            name = urllib.parse.unquote(self.path[len("/api/play/"):])
            fn = None
            if name == "last":
                fn = S["file"]
                if not fn:
                    with LK:
                        S["err"] = "回放失败：还没有录音，先点录音"
            elif name == "lastclean":
                fn = (S["file"][:-4] + ".clean.wav") if S["file"] else None
                if not fn:
                    with LK:
                        S["err"] = "回放失败：还没有录音，先点录音"
                elif not os.path.isfile(fn):
                    with LK:
                        S["err"] = "回放失败：降噪版还没生成（录完约 3 秒）；一直不出来就看上面的报错"
                    fn = None
            elif "/" in name or ".." in name or "\\" in name or not name.startswith(ALLOWED):
                with LK:
                    S["err"] = "回放失败：不认识的文件名 " + name[:60]
            else:
                fn = os.path.join(REC_DIR, name)
            if fn:
                if os.path.isfile(fn):
                    with LK:
                        S["err"] = None
                    play(fn)
                else:
                    with LK:
                        S["err"] = "回放失败：文件不在了 " + os.path.basename(fn)
            self._send("{}")
        else:
            self.send_error(404)


if __name__ == "__main__":
    import faulthandler
    import signal
    # 排障用: kill -USR1 <pid> 把所有线程的 Python 栈打到日志里 (2026-12-18 00:20: 读数线程不读管道, arecord 卡在 pipe_write)
    faulthandler.register(signal.SIGUSR1, all_threads=True, file=sys.stderr)
    print("rec_button v4 on :8088 numpy=%s voice_enh=%s" % (NP, ve is not None), flush=True)
    ThreadingHTTPServer(("0.0.0.0", 8088), H).serve_forever()
