// 页面脚本里 badge() / enhText() 的离线判据测试 (2026-12-25 建, 2026-12-26 重造): 从 rec_button.py 抽出 <script>, 在 node 里用样例数据跑。
// 12-26 注: 原版只放在了仓库目录, 被 sync.sh 的镜像覆盖丢掉; 这次放在中控页面/rec-panel (源目录)。
// 用法: node test_page_logic.js rec_button.py   (自己从 rec_button.py 里抽出 <script>)
const fs = require("fs");
const py = fs.readFileSync(process.argv[2] ? process.argv[2] : "rec_button.py", "utf8");
const m = /<script>\n([\s\S]*?)<\/script><\/body><\/html>/.exec(py);
if (!m) throw new Error("找不到 <script>");
// 页面脚本一上来就连 DOM, 只在沙箱里定义函数、不执行底部的事件绑定和轮询
const src = m[1];
const cut = src.indexOf("$('rec').onclick");
if (cut < 0) throw new Error("找不到事件绑定段");
const def = src.slice(0, cut).replace(/\$\('=([^']+)'\)/g, "_id('$1')");
const fn = new Function("_id", "S", def + "\nreturn {badge: badge, enhText: enhText};");
const api = fn(() => ({ style: {}, className: "", textContent: "", disabled: false, innerHTML: "" }), null);
const strip = (s) => String(s).replace(/<[^>]+>/g, " ").replace(/： /g, "：").replace(/\s+/g, " ").trim();
let n = 0;
function chk(name, got, want) {
  const ok = want.every((w) => got.includes(w));
  console.log((ok ? "OK  " : "FAIL") + "  " + name + "  →  " + JSON.stringify(got));
  if (!ok) process.exitCode = 1;
  n++;
}
// badge(l): 读 l.verdict ('zero'/'clip'/'flat'/'sig') 和 l.enh (降噪结果, 录音台 /api/state 里嵌在 last 里)
const L = (o, enh) => Object.assign({ zero: false, clip_pct: 0.0, verdict: "flat", peak: [100, 90], dyn: { floor: [-29, -31], above: [1.8, 2.0] } }, o, enh ? { enh: enh } : {});
// 没信号 / 削顶 优先于一切
chk("没信号", strip(api.badge(L({ verdict: "zero" }))), ["没信号", "录音通路没通"]);
chk("削顶", strip(api.badge(L({ verdict: "clip", clip_pct: 7.5 }))), ["削顶 7.5%", "输入过载或接触不良"]);
// 降噪完成且测得信噪比 ≥ 6 → 按测得值改判 (12-25 校准: 只有底噪 1.8–5.3, 有说话 ≥ 6.2)
chk("降噪后测得信噪比 7.2", strip(api.badge(L({}, { state: "done", snr_before_db: 7.2 }))), ["有声音", "测得信噪比 7.2 dB"]);
chk("降噪中不参与改判", strip(api.badge(L({}, { state: "run" }))), ["只有底噪"]);
chk("测得信噪比 5.3 不改判", strip(api.badge(L({}, { state: "done", snr_before_db: 5.3 }))), ["只有底噪"]);
// 旧录音没有降噪信息: 沿用旧判据
chk("旧判据 sig", strip(api.badge(L({ verdict: "sig" }))), ["有声音"]);
chk("旧判据 flat", strip(api.badge(L())), ["只有底噪"]);
// enhText(e) 三态
chk("enhText run", strip(api.enhText({ state: "run" })), ["正在降噪"]);
chk("enhText done", strip(api.enhText({ state: "done", ch: "J9", took: 0.9, snr_before_db: 12, snr_after_db: 31.6, noise_before_dbfs: -48.2, noise_after_dbfs: -65.5, tones: [2062.5] })),
    ["降噪完成", "J9", "0.9 s", "12 dB → 31.6 dB", "-48.2 dBFS → -65.5 dBFS", "2062.5"]);
// enhText err: 用户可控的报错字符串要转义
const errHtml = api.enhText({ state: "err", err: "a<b>&c" });
chk("enhText err 转义", errHtml, ["&lt;b&gt;", "&amp;c", "原始录音还能回放"]);
chk("enhText null", strip(api.enhText(null)), [""]);  // 没有降噪信息时不给文案
console.log("badge / enhText " + (process.exitCode ? "有失败" : "全部通过") + " (" + n + " 项)");
