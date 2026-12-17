// 手机视口下的真实点击验收 (2026-12-17): Chrome 无头 + DevTools 协议, stdlib Node (>=22, 全局 WebSocket / fetch)。
// 为什么要有它: (1) ZCode 内置浏览器会拦截页内请求, 验不了交互; (2) chrome --window-size 最小窗宽 500px, 拍不出 390px 的手机布局
// (23:48 的截图右边被裁就是这个伪影)。这里用 Emulation.setDeviceMetricsOverride 精确设 390×760@2x, 用 Input.dispatchMouseEvent 发真实点击。
// 用法: node cdp_phone_test.mjs <网址> <输出前缀>     → <前缀>_1_idle.png / _2_recording.png / _3_done.png + 控制台里的状态行
import { spawn } from "node:child_process";
import fs from "node:fs";

const CH = "C:/Program Files/Google/Chrome/Application/chrome.exe";
const url = process.argv[2] ?? "http://192.168.31.96:8088/";
const out = process.argv[3] ?? "E:/duck_work/audio/cdp";
const W = Number(process.argv[4] ?? 390), H = Number(process.argv[5] ?? 760);
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const ch = spawn(CH, ["--headless=new", "--disable-gpu", "--no-first-run", "--no-default-browser-check",
  "--user-data-dir=E:/duck_work/audio/chrome_cdp_profile", "--remote-debugging-port=9333", "--window-size=600,900", "about:blank"], { stdio: "ignore" });
let ver = null;
for (let i = 0; i < 60 && !ver; i++) {
  try { ver = await (await fetch("http://127.0.0.1:9333/json/version")).json(); } catch { await sleep(250); }
}
if (!ver) { ch.kill(); throw new Error("Chrome 调试口没起来"); }
const ws = new WebSocket(ver.webSocketDebuggerUrl);
await new Promise((res, rej) => { ws.onopen = res; ws.onerror = () => rej(new Error("WebSocket 连不上")); });
let id = 0;
const pend = new Map();
ws.onmessage = (ev) => {
  const m = JSON.parse(ev.data);
  if (m.id && pend.has(m.id)) {
    const { res, rej } = pend.get(m.id);
    pend.delete(m.id);
    m.error ? rej(new Error(JSON.stringify(m.error))) : res(m.result);
  }
};
const send = (method, params = {}, sessionId) => new Promise((res, rej) => {
  const i = ++id;
  pend.set(i, { res, rej });
  ws.send(JSON.stringify({ id: i, method, params, sessionId }));
});
const { targetId } = await send("Target.createTarget", { url: "about:blank" });
const { sessionId } = await send("Target.attachToTarget", { targetId, flatten: true });
await send("Emulation.setDeviceMetricsOverride", { width: W, height: H, deviceScaleFactor: 2, mobile: true }, sessionId);
await send("Page.enable", {}, sessionId);
await send("Page.navigate", { url }, sessionId);
await sleep(2500);
const shot = async (name) => {
  const { data } = await send("Page.captureScreenshot", { format: "png" }, sessionId);
  fs.writeFileSync(`${out}_${name}.png`, Buffer.from(data, "base64"));
};
const js = async (expr) => (await send("Runtime.evaluate", { expression: expr, returnByValue: true }, sessionId)).result.value;
const tap = async (sel) => {
  const r = JSON.parse(await js(`(()=>{const b=document.querySelector(${JSON.stringify(sel)});if(!b)return '{"missing":true}';
    const r=b.getBoundingClientRect();return JSON.stringify({x:r.x+r.width/2,y:r.y+r.height/2,w:b.textContent.trim(),
    vw:innerWidth,sw:document.documentElement.scrollWidth})})()`));
  if (r.missing) throw new Error("页面上找不到 " + sel);
  for (const type of ["mousePressed", "mouseReleased"]) {
    await send("Input.dispatchMouseEvent", { type, x: r.x, y: r.y, button: "left", clickCount: 1 }, sessionId);
  }
  return r;
};
await shot("1_idle");
console.log("待机:", await js(`JSON.stringify({conn:document.getElementById('conn').textContent,vw:innerWidth,sw:document.documentElement.scrollWidth})`));
const r1 = await tap("#rec");
console.log("点击#1 录音按钮:", JSON.stringify(r1));
await sleep(3000);
console.log("录音中:", await js(`JSON.stringify({btn:document.getElementById('rec').textContent,st:document.getElementById('st').textContent})`));
await shot("2_recording");
const r2 = await tap("#rec");
console.log("点击#2 停止按钮:", JSON.stringify(r2));
await sleep(2000);
console.log("结束后:", await js(`JSON.stringify({btn:document.getElementById('rec').textContent,conn:document.getElementById('conn').textContent,
  st:document.getElementById('st').textContent,err:document.getElementById('err').textContent,sw:document.documentElement.scrollWidth})`));
await shot("3_done");
// 2026-12-18 追加: 回放也点一遍 (用户点“回放刚录的”报错, 就是因为我头一天的验收没点这一步)
const r3 = await tap("#play");
console.log("点击#3 回放刚录的:", JSON.stringify(r3));
await sleep(500);
console.log("回放中:", await js(`JSON.stringify({err:document.getElementById('err').textContent, st:document.getElementById('st').textContent.slice(0,30)})`));
await shot("4_playing");
await sleep(4000);
console.log("回放后:", await js(`JSON.stringify({err:document.getElementById('err').textContent, conn:document.getElementById('conn').textContent,
  st:document.getElementById('st').textContent.slice(0,50)})`));
ws.close();
ch.kill();
