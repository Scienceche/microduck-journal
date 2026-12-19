// 中控台(:8090) 逐个页签的真实点击走查 (2026-12-19): 点每个导航项 → 等内嵌页加载 → 截图, 并量:
//   导航条的位置 / 尺寸、顶层页面有没有横向溢出、切页签后是否回到页首、当前内嵌页的宽度 / 位置 / 高度、内嵌页自己有没有横向溢出。
// 为什么要有它: 手机适配 (@media <=720px) 改的是布局, 只看一个页签的截图说明不了其它页签有没有被挤坏; 桌面宽度也拿它做回归。
// 判据 (先在未打补丁的页面上量过基线: 390x760 下导航占 200px、内嵌页只有 150px 宽):
//   手机 (宽<=720): 导航条占满宽度、高 40–260; 顶层无横向溢出; 内嵌页宽 >= 视口-40; 切页签后 scrollY=0;
//                   内嵌页顶在视口内时底边不超出视口 (视口高度取 innerHeight 与 clientHeight 较小者) —— 舵机调试 / IMU 两页是保底高度 + 页面滚动, 只报告;
//                   内嵌页无横向溢出 —— 舵机调试里的原版 HLS 工具是桌面布局 (固定最小宽度), 属已知情况, 只报告。
//   桌面 (宽>720):  导航条 = [0,0,200,高]; 内嵌页 x=220、宽 >= 视口-260; 顶层无横向溢出。
// 用法: node cdp_console_walk.mjs <中控台网址> <输出前缀> [宽 高]   → <前缀>_<序号>_<页签>.png
//       环境变量 FAKE_HOST=某个名字 时把它解析到鸭子 (验证“内嵌工具地址跟随访问主机”时用)
// 只读: 只点导航项, 不点任何会让鸭子动作 / 进调试模式的按钮 (舵机调试 / IMU 页签本身只拉状态)。
import { spawn } from "node:child_process";
import fs from "node:fs";

const CH = "C:/Program Files/Google/Chrome/Application/chrome.exe";
const url = process.argv[2] ?? "http://192.168.31.96:8090/";
const out = process.argv[3] ?? "E:/duck_work/audio/walk";
const W = Number(process.argv[4] ?? 390), H = Number(process.argv[5] ?? 760);
const TABS = ["dash", "pad", "calib", "rec", "pair", "blackbox", "train", "servo", "imu"];
const FLOOR = new Set(["servo", "imu"]);          // patch_duck_console_mobile.py 里 FRAME_MIN 的两页
const VENDOR_WIDE = new Set(["servo"]);           // 内嵌的是原版桌面工具, 横向要滚动
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const phone = W <= 720;
const ch = spawn(CH, ["--headless=new", "--disable-gpu", "--no-first-run", "--no-default-browser-check",
  "--user-data-dir=E:/duck_work/audio/chrome_cdp_profile3", "--remote-debugging-port=9335", "--window-size=1400,1000", "about:blank",
  ...(process.env.FAKE_HOST ? [`--host-resolver-rules=MAP ${process.env.FAKE_HOST} 192.168.31.96`] : [])],
  { stdio: "ignore" });
let ver = null;
for (let i = 0; i < 60 && !ver; i++) {
  try { ver = await (await fetch("http://127.0.0.1:9335/json/version")).json(); } catch { await sleep(250); }
}
if (!ver) { ch.kill(); throw new Error("Chrome 调试口没起来"); }
const ws = new WebSocket(ver.webSocketDebuggerUrl);
await new Promise((res, rej) => { ws.onopen = res; ws.onerror = () => rej(new Error("WebSocket 连不上")); });
let id = 0;
const pend = new Map();
const ctxs = new Map();          // frameId -> 该 frame 主世界的 executionContextId
const errors = [];
ws.onmessage = (ev) => {
  const m = JSON.parse(ev.data);
  if (m.id && pend.has(m.id)) {
    const { res, rej } = pend.get(m.id);
    pend.delete(m.id);
    m.error ? rej(new Error(JSON.stringify(m.error))) : res(m.result);
    return;
  }
  if (m.method === "Runtime.executionContextCreated" && m.params.context.auxData?.isDefault) {
    ctxs.set(m.params.context.auxData.frameId, m.params.context.id);
  } else if (m.method === "Runtime.executionContextDestroyed") {
    for (const [k, v] of ctxs) if (v === m.params.executionContextId) ctxs.delete(k);
  } else if (m.method === "Runtime.exceptionThrown") {
    errors.push("异常: " + (m.params.exceptionDetails.exception?.description ?? m.params.exceptionDetails.text).slice(0, 200));
  } else if (m.method === "Runtime.consoleAPICalled" && m.params.type === "error") {
    errors.push("console.error: " + m.params.args.map((a) => a.value ?? a.description ?? "").join(" ").slice(0, 200));
  }
};
const send = (method, params = {}, sessionId) => new Promise((res, rej) => {
  const i = ++id;
  pend.set(i, { res, rej });
  ws.send(JSON.stringify({ id: i, method, params, sessionId }));
});
const { targetId } = await send("Target.createTarget", { url: "about:blank" });
const { sessionId } = await send("Target.attachToTarget", { targetId, flatten: true });
await send("Emulation.setDeviceMetricsOverride", { width: W, height: H, deviceScaleFactor: 1, mobile: phone }, sessionId);
await send("Page.enable", {}, sessionId);
await send("Runtime.enable", {}, sessionId);
await send("Page.navigate", { url }, sessionId);
await sleep(4000);
const evTop = async (expr) => (await send("Runtime.evaluate", { expression: expr, returnByValue: true }, sessionId)).result.value;
const click = async (x, y) => {
  for (const type of ["mousePressed", "mouseReleased"]) {
    await send("Input.dispatchMouseEvent", { type, x, y, button: "left", clickCount: 1 }, sessionId);
  }
};
const rect = (sel) => `(()=>{const e=document.querySelector(${JSON.stringify(sel)});if(!e)return null;const r=e.getBoundingClientRect();
  return [Math.round(r.x),Math.round(r.y),Math.round(r.width),Math.round(r.height)]})()`;

console.log(`视口 ${W}x${H}  地址 ${url}`);
console.log("页签        导航[x,y,w,h]      内嵌页[x,y,w,h]    页首位置  滚动  底边           顶层溢出  内嵌页溢出      页脚地址");
const rows = [];
for (const [i, tab] of TABS.entries()) {
  if (i > 0) { await evTop("window.scrollTo(0,500);0"); await sleep(200); }     // 先滚下去, 看切页签后是否回到页首
  const nav = JSON.parse(await evTop(`(()=>{const r=document.querySelector('#nav-${tab}').getBoundingClientRect();
    return JSON.stringify({x:r.x+r.width/2,y:r.y+r.height/2})})()`));
  await click(nav.x, nav.y);
  await sleep(tab === "train" ? 2500 : 3500);
  await sleep(800);                                                             // 等异步状态文字加载完 (ResizeObserver 重算)
  const m = JSON.parse(await evTop(`JSON.stringify({sw:document.documentElement.scrollWidth,vw:innerWidth,vh:innerHeight,
    ch:document.documentElement.clientHeight,sy:Math.round(scrollY),
    nav:${rect("nav")},frame:${rect("main > div:not(.hidden) iframe")},
    ftop:Math.round((document.querySelector('main > div:not(.hidden) iframe')||document.body).getBoundingClientRect().top+scrollY),
    src:(document.querySelector('main > div:not(.hidden) iframe')||{}).src||null,
    active:[...document.querySelectorAll('nav a.active')].map(a=>a.textContent.trim()).join(','),
    foot:(document.getElementById('duckip')||{}).textContent||''})`));
  const V = Math.min(m.vh, m.ch);
  let inner = "—";
  if (m.src) {
    const tree = await send("Page.getFrameTree", {}, sessionId);
    const flat = (t, a = []) => { a.push(t.frame); (t.childFrames ?? []).forEach((c) => flat(c, a)); return a; };
    const fr = flat(tree.frameTree).find((f) => f.url === m.src);
    let ctx = fr && ctxs.get(fr.id);
    for (let k = 0; k < 12 && fr && !ctx; k++) { await sleep(250); ctx = ctxs.get(fr.id); }
    if (ctx) {
      try {
        const r = JSON.parse((await send("Runtime.evaluate", { expression: "JSON.stringify({sw:document.documentElement.scrollWidth,vw:innerWidth})",
          returnByValue: true, contextId: ctx }, sessionId)).result.value);
        inner = `${r.sw > r.vw ? "+" + (r.sw - r.vw) : "无"} (${r.vw}px)`;
      } catch { inner = "读不到"; }
    } else inner = "没加载出来";
  }
  let bottom = "—";
  if (m.frame) {
    const over = m.ftop + m.frame[3] - V;
    bottom = m.ftop >= V ? "在下方(滚动)" : over <= 1 ? "在视口内" : `超${over}px`;
  }
  const name = `${out}_${i + 1}_${tab}.png`;
  const { data } = await send("Page.captureScreenshot", { format: "png" }, sessionId);
  fs.writeFileSync(name, Buffer.from(data, "base64"));
  rows.push({ tab, m, inner, bottom, V });
  console.log(`${(tab + "            ").slice(0, 11)}  ${JSON.stringify(m.nav).padEnd(18)}  ${JSON.stringify(m.frame).padEnd(18)}  ${String(m.ftop).padEnd(8)}  ${String(m.sy).padEnd(5)}  ${bottom.padEnd(13)}  ${String(m.sw > m.vw ? "+" + (m.sw - m.vw) : "无").padEnd(8)}  ${inner.padEnd(14)}  ${m.foot}  [${m.active}]  vh=${m.vh} ch=${m.ch}`);
}

// 判定
const bad = [];
for (const r of rows) {
  const [nx, ny, nw, nh] = r.m.nav, f = r.m.frame;
  if (phone) {
    if (!(nw >= W - 2 && nh > 40 && nh <= 260)) bad.push(`${r.tab}: 导航条尺寸不对 ${JSON.stringify(r.m.nav)} (应为占满宽度、高度 40–260)`);
    if (r.m.sy !== 0) bad.push(`${r.tab}: 切页签后没有回到页首 (scrollY=${r.m.sy})`);
  } else if (JSON.stringify(r.m.nav) !== JSON.stringify([0, 0, 200, H])) bad.push(`${r.tab}: 桌面导航应是 [0,0,200,${H}], 实际 ${JSON.stringify(r.m.nav)}`);
  if (r.m.sw > r.m.vw) bad.push(`${r.tab}: 顶层横向溢出 ${r.m.sw - r.m.vw}px`);
  if (f) {
    if (phone && f[2] < W - 40) bad.push(`${r.tab}: 内嵌页太窄 ${f[2]}px`);
    if (phone && !FLOOR.has(r.tab) && r.bottom.startsWith("超")) bad.push(`${r.tab}: 内嵌页底边超出视口 (${r.bottom})`);
    if (phone && r.inner.startsWith("+") && !VENDOR_WIDE.has(r.tab)) bad.push(`${r.tab}: 内嵌页横向溢出 ${r.inner}`);
    if (!phone && !(f[0] === 220 && f[2] >= W - 260)) bad.push(`${r.tab}: 桌面内嵌页位置 / 宽度不对 ${JSON.stringify(f)}`);
  }
}
console.log(`截图 ${rows.length} 张: ${out}_<序号>_<页签>.png`);
console.log("页面脚本报错:", errors.length ? JSON.stringify(errors.slice(0, 5)) : "无");
console.log(bad.length ? "判定: 不过 → " + bad.join("；") : (phone ? "判定: 通过 (手机布局)" : "判定: 通过 (桌面布局未变)"));
ws.close();
ch.kill();
process.exit(bad.length ? 1 : 0);
