// 中控台(:8090)「🎙️ 录音台」页签的真实点击验收 (2026-12-18 01:15): 桌面视口, 点导航切到录音台,
// 再在 iframe (跨源, :8088) 里点 录音 → 停止 → 回放, 顺带查: 页面脚本报错、横向溢出、结果行数字是否被拆行。
// 为什么要有它: 集成是跨两个源 (8090 的外壳 + 8088 的页面), 只看外壳截图说明不了 iframe 里的按钮能不能点。
// 用法: node cdp_console_rec_test.mjs <中控台网址> <输出前缀> [宽 高]   → <前缀>_1_dash / _2_rec / _3_recording / _4_done / _5_playing .png
import { spawn } from "node:child_process";
import fs from "node:fs";

const CH = "C:/Program Files/Google/Chrome/Application/chrome.exe";
const url = process.argv[2] ?? "http://192.168.31.96:8090/";
const out = process.argv[3] ?? "E:/duck_work/audio/console";
const W = Number(process.argv[4] ?? 1280), H = Number(process.argv[5] ?? 900);
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const ch = spawn(CH, ["--headless=new", "--disable-gpu", "--no-first-run", "--no-default-browser-check",
  "--user-data-dir=E:/duck_work/audio/chrome_cdp_profile2", "--remote-debugging-port=9334", "--window-size=1400,1000", "about:blank"],
  { stdio: "ignore" });
let ver = null;
for (let i = 0; i < 60 && !ver; i++) {
  try { ver = await (await fetch("http://127.0.0.1:9334/json/version")).json(); } catch { await sleep(250); }
}
if (!ver) { ch.kill(); throw new Error("Chrome 调试口没起来"); }
const ws = new WebSocket(ver.webSocketDebuggerUrl);
await new Promise((res, rej) => { ws.onopen = res; ws.onerror = () => rej(new Error("WebSocket 连不上")); });
let id = 0;
const pend = new Map();
const ctxs = new Map();          // frameId -> 该 frame 主世界的 executionContextId
const errors = [];               // 页面脚本的未捕获异常 / console.error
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
await send("Emulation.setDeviceMetricsOverride", { width: W, height: H, deviceScaleFactor: 1, mobile: false }, sessionId);
await send("Page.enable", {}, sessionId);
await send("Runtime.enable", {}, sessionId);
await send("Page.navigate", { url }, sessionId);
await sleep(4000);
const shot = async (name) => {
  const { data } = await send("Page.captureScreenshot", { format: "png" }, sessionId);
  fs.writeFileSync(`${out}_${name}.png`, Buffer.from(data, "base64"));
};
const evTop = async (expr) => (await send("Runtime.evaluate", { expression: expr, returnByValue: true }, sessionId)).result.value;
const evIn = async (ctx, expr) => (await send("Runtime.evaluate", { expression: expr, returnByValue: true, contextId: ctx }, sessionId)).result.value;
const click = async (x, y) => {
  for (const type of ["mousePressed", "mouseReleased"]) {
    await send("Input.dispatchMouseEvent", { type, x, y, button: "left", clickCount: 1 }, sessionId);
  }
};
// iframe 内元素 → 顶层页面坐标 (鼠标事件按顶层视口派发)
const tapIn = async (ctx, sel) => {
  const inner = JSON.parse(await evIn(ctx, `(()=>{const b=document.querySelector(${JSON.stringify(sel)});if(!b)return '{"missing":true}';
    const r=b.getBoundingClientRect();return JSON.stringify({x:r.x+r.width/2,y:r.y+r.height/2,w:b.textContent.trim()})})()`));
  if (inner.missing) throw new Error("iframe 里找不到 " + sel);
  const fr = JSON.parse(await evTop(`(()=>{const r=document.querySelector('#page-rec iframe').getBoundingClientRect();
    return JSON.stringify({x:r.x,y:r.y,w:r.width,h:r.height})})()`));
  await click(fr.x + inner.x, fr.y + inner.y);
  return { ...inner, frame: fr };
};

await shot("1_dash");
console.log("导航项:", await evTop(`JSON.stringify([...document.querySelectorAll('nav a')].map(a=>a.textContent))`));
const nav = JSON.parse(await evTop(`(()=>{const r=document.querySelector('#nav-rec').getBoundingClientRect();
  return JSON.stringify({x:r.x+r.width/2,y:r.y+r.height/2})})()`));
await click(nav.x, nav.y);
await sleep(3000);
await shot("2_rec");
const tree = await send("Page.getFrameTree", {}, sessionId);
const kids = (tree.frameTree.childFrames ?? []).map((f) => ({ id: f.frame.id, url: f.frame.url }));
console.log("子框架:", JSON.stringify(kids.map((k) => k.url)));
const recFrame = kids.find((k) => k.url.includes(":8088"));
if (!recFrame) throw new Error("没找到录音台 iframe");
let ctx = ctxs.get(recFrame.id);
for (let i = 0; i < 20 && !ctx; i++) { await sleep(250); ctx = ctxs.get(recFrame.id); }
if (!ctx) throw new Error("录音台 iframe 的执行上下文没出现 (页面没加载出来?)");
console.log("录音页(切到页签后):", await evIn(ctx, `JSON.stringify({conn:document.getElementById('conn').textContent,vw:innerWidth,vh:innerHeight,
  sw:document.documentElement.scrollWidth,sh:document.documentElement.scrollHeight,render:typeof render,visible:document.getElementById('rec').getBoundingClientRect().height})`));
console.log("顶层: ", await evTop(`JSON.stringify({recTabActive:document.querySelector('#page-rec').classList.contains('hidden')===false,
  navActive:document.querySelector('nav a.active').textContent,sw:document.documentElement.scrollWidth,vw:innerWidth})`));
const r1 = await tapIn(ctx, "#rec");
console.log("点击#1 录音按钮(iframe 内):", JSON.stringify(r1));
await sleep(3000);
console.log("录音中: ", await evIn(ctx, `JSON.stringify({btn:document.getElementById('rec').textContent,st:document.getElementById('st').textContent.slice(0,40)})`));
await shot("3_recording");
const r2 = await tapIn(ctx, "#rec");
console.log("点击#2 停止按钮(iframe 内):", JSON.stringify(r2));
await sleep(2500);
console.log("结束后: ", await evIn(ctx, `JSON.stringify({conn:document.getElementById('conn').textContent,st:document.getElementById('st').innerText,
  err:document.getElementById('err').textContent,nSplit:[...document.querySelectorAll('#st .n')].filter(e=>e.getClientRects().length>1).map(e=>e.textContent)})`));
const st = await (await fetch("http://192.168.31.96:8088/api/state")).json();
console.log("服务端: ", JSON.stringify({ last: st.last && { name: st.last.name, verdict: st.last.verdict, peak: st.last.peak, dyn: st.last.dyn }, err: st.err }));
await shot("4_done");
const r3 = await tapIn(ctx, "#play");
console.log("点击#3 回放刚录的(iframe 内):", JSON.stringify(r3));
await sleep(600);
console.log("回放中: ", await evIn(ctx, `JSON.stringify({st:document.getElementById('st').textContent.slice(0,30),err:document.getElementById('err').textContent})`));
await shot("5_playing");
await sleep(4000);
console.log("回放后: ", await evIn(ctx, `JSON.stringify({err:document.getElementById('err').textContent,conn:document.getElementById('conn').textContent})`));
console.log("页面脚本报错:", errors.length ? JSON.stringify(errors.slice(0, 5)) : "无");
ws.close();
ch.kill();
