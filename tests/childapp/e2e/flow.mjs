// End-to-end run of the child app in headless Chrome (DevTools protocol; Node 22+ for WebSocket).
// usage: node flow.mjs BASE_URL OUT_DIR
// Walks the whole flow against the fake-model server (serve.py), screenshots every screen in
// portrait (800x1280) and landscape (1280x800), and checks labels, touch-target sizes, text
// contrast, focus order, the absence of marks, the French strings and an offline reload.
// Prints one JSON report on the last line.

import { spawn } from "node:child_process";
import { mkdtempSync, mkdirSync, writeFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const [base, out] = process.argv.slice(2);
const chrome = process.env.CHROME || "C:/Program Files/Google/Chrome/Application/chrome.exe";
const PORTRAIT = [800, 1280];
const LANDSCAPE = [1280, 800];
const TARGET_MIN = 56;
mkdirSync(out, { recursive: true });

const profile = mkdtempSync(join(tmpdir(), "pip-e2e-"));
const port = 9300 + Math.floor(Math.random() * 500);
const proc = spawn(chrome, [
  "--headless=new", `--remote-debugging-port=${port}`, `--user-data-dir=${profile}`,
  ...(process.env.PIP_E2E_ANGLE ? [`--use-angle=${process.env.PIP_E2E_ANGLE}`] : ["--use-angle=swiftshader", "--enable-unsafe-swiftshader"]),
  "--no-first-run",
  "--autoplay-policy=no-user-gesture-required",
  "--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream",  // a fake microphone
  "about:blank",
], { stdio: "ignore" });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

const report = { steps: [], shots: [], errors: [], labels: [], targets: [], covered: [], contrast: [], marks: [], keys: [], focus: {}, offline: null, fps: null };
let ws;
for (let i = 0; i < 80 && !ws; i++) {
  try {
    const list = await (await fetch(`http://127.0.0.1:${port}/json`)).json();
    const page = list.find((x) => x.type === "page");
    const s = new WebSocket(page.webSocketDebuggerUrl);
    await new Promise((r, j) => { s.onopen = r; s.onerror = j; });
    ws = s;
  } catch { await sleep(250); }
}
let id = 0;
const pending = new Map();
ws.onmessage = (m) => {
  const msg = JSON.parse(m.data);
  if (msg.id && pending.has(msg.id)) { pending.get(msg.id)(msg); pending.delete(msg.id); }
  if (msg.method === "Runtime.exceptionThrown") {
    report.errors.push(msg.params.exceptionDetails.exception?.description || msg.params.exceptionDetails.text);
  }
  if (msg.method === "Runtime.consoleAPICalled" && msg.params.type === "error") {
    report.errors.push(msg.params.args.map((a) => a.value ?? a.description).join(" "));
  }
};
const send = (method, params = {}) => new Promise((r) => {
  const i = ++id; pending.set(i, r); ws.send(JSON.stringify({ id: i, method, params }));
});
const js = async (expr) => {
  const r = await send("Runtime.evaluate", { expression: expr, awaitPromise: true, returnByValue: true });
  if (r.result?.exceptionDetails) throw new Error(`${expr}: ${r.result.exceptionDetails.exception?.description}`);
  return r.result?.result?.value;
};
async function until(expr, what, ms = 45000) {
  const end = Date.now() + ms;
  while (Date.now() < end) { if (await js(expr)) return; await sleep(150); }
  throw new Error(`timed out waiting for ${what}`);
}
const visible = (sel) => `(() => { const e = document.querySelector(${JSON.stringify(sel)}); return !!e && !e.closest("[hidden]") && e.getClientRects().length > 0; })()`;
const click = (sel) => js(`document.querySelector(${JSON.stringify(sel)}).click()`);
// A finger on the screen (touch events: the page sees pointer events, as on a tablet).
const touch = (type, x, y) => send("Input.dispatchTouchEvent", { type, touchPoints: type === "touchEnd" ? [] : [{ x, y }] });
const centre = (sel, k = 0) => js(`(() => { const r = document.querySelectorAll(${JSON.stringify(sel)})[${k}].getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; })()`);
async function tapAt([x, y]) { await touch("touchStart", x, y); await sleep(60); await touch("touchEnd", x, y); await sleep(250); }
async function dragTo([x0, y0], [x1, y1]) {
  await touch("touchStart", x0, y0);
  for (let k = 1; k <= 10; k++) { await touch("touchMove", x0 + ((x1 - x0) * k) / 10, y0 + ((y1 - y0) * k) / 10); await sleep(20); }
  await touch("touchEnd", x1, y1);
  await sleep(300);
}
// Every number shown on the mat (its text), as strings.
const matNumbers = () => js("[...document.querySelectorAll('#mat svg text')].flatMap((t) => t.textContent.match(/\\d+/g) || [])");
const quiet = () => until("!window.pipApp.busy && document.getElementById('caption').hidden", "Pip to finish speaking");
const step = (s) => { report.steps.push(s); console.error(`step: ${s}`); };

async function viewport([w, h]) {
  await send("Emulation.setDeviceMetricsOverride", { width: w, height: h, deviceScaleFactor: 1, mobile: true });
  await send("Emulation.setTouchEmulationEnabled", { enabled: true, maxTouchPoints: 5 });
  await sleep(350);
}

// Screenshot a screen in both orientations, and audit it in each.
async function shots(name) {
  for (const [tag, size] of [["portrait", PORTRAIT], ["landscape", LANDSCAPE]]) {
    await viewport(size);
    await audit(`${name}/${tag}`);
    const r = await send("Page.captureScreenshot", { format: "png" });
    const file = join(out, `${name}-${tag}.png`);
    writeFileSync(file, Buffer.from(r.result.data, "base64"));
    report.shots.push(file);
  }
  await viewport(PORTRAIT);
}

// Labels, touch-target sizes, contrast, raw string keys and marks on what is shown now.
async function audit(where) {
  const found = await js(`(${auditPage.toString()})(${TARGET_MIN})`);
  for (const k of ["labels", "targets", "covered", "contrast", "marks", "keys"]) {
    for (const f of found[k]) report[k].push(`${where}: ${f}`);
  }
}

function auditPage(min) {
  const out = { labels: [], targets: [], covered: [], contrast: [], marks: [], keys: [] };
  const shown = (e) => !e.closest("[hidden]") && e.getClientRects().length > 0 && getComputedStyle(e).visibility !== "hidden";
  const name = (e) => {
    if (e.getAttribute("aria-label")) return e.getAttribute("aria-label").trim();
    const by = e.getAttribute("aria-labelledby");
    if (by) return by.split(" ").map((i) => document.getElementById(i)?.textContent || "").join(" ").trim();
    if (e.id && document.querySelector(`label[for="${e.id}"]`)) return document.querySelector(`label[for="${e.id}"]`).textContent.trim();
    if (e.closest("label")) return e.closest("label").textContent.trim();
    return (e.textContent || e.placeholder || "").trim();
  };
  const desc = (e) => e.id ? `#${e.id}` : `${e.tagName.toLowerCase()}.${[...e.classList].join(".")}${e.dataset.k ? `[${e.dataset.k}]` : ""}`;
  for (const e of document.querySelectorAll("button, a[href], input, select, textarea, [role=button]")) {
    if (!shown(e) || e.closest("[inert]")) continue;  // behind an open dialog: out of reach
    if (!name(e)) out.labels.push(desc(e));
    const r = e.getBoundingClientRect();
    const tiny = e.matches("input[type=text], input[type=date], select, textarea") ? r.height < min : (r.width < min - 0.5 || r.height < min - 0.5);
    if (tiny) out.targets.push(`${desc(e)} ${Math.round(r.width)}x${Math.round(r.height)}`);
    // A touch at the control's centre must reach it (nothing painted over it).
    const x = r.left + r.width / 2, y = r.top + r.height / 2;
    const top = x >= 0 && y >= 0 && x < innerWidth && y < innerHeight ? document.elementFromPoint(x, y) : e;
    if (top && top !== e && !e.contains(top) && !top.closest("#caption")) out.covered.push(`${desc(e)} under ${desc(top)}`);
  }
  // Contrast of text against the first solid background behind it.
  const rgb = (s) => (s.match(/[\d.]+/g) || []).map(Number);
  const lum = ([r, g, b]) => {
    const f = (c) => { c /= 255; return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4; };
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b);
  };
  const ratio = (a, b) => { const [x, y] = [lum(a), lum(b)].sort((p, q) => q - p); return (x + 0.05) / (y + 0.05); };
  const behind = (e) => {
    for (let n = e; n && n.nodeType === 1; n = n.parentElement) {
      const cs = getComputedStyle(n);
      const c = rgb(cs.backgroundColor);
      if (c.length >= 3 && (c.length < 4 || c[3] >= 0.9)) return c;
      if (cs.backgroundImage !== "none") return null;  // art or a gradient: checked by eye
    }
    return null;
  };
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  const seen = new Set();
  for (let t = walker.nextNode(); t; t = walker.nextNode()) {
    const e = t.parentElement;
    if (!t.textContent.trim() || seen.has(e) || !shown(e) || e.closest(".sr-only")) continue;
    seen.add(e);
    const cs = getComputedStyle(e);
    const bg = behind(e);
    const text = t.textContent.trim();
    if (/^[a-z]+(_[a-z]+)+$/.test(text)) out.keys.push(`${desc(e)} "${text}"`);
    if (/\b(correct|incorrect|wrong|right answer)\b|[✓✔✗✘❌]/i.test(text)) out.marks.push(`${desc(e)} "${text}"`);
    if (!bg) continue;
    const size = parseFloat(cs.fontSize);
    const large = size >= 24 || (size >= 18.66 && Number(cs.fontWeight) >= 700);
    const r = ratio(rgb(cs.color), bg);
    if (r < (large ? 3 : 4.5)) out.contrast.push(`${desc(e)} "${text.slice(0, 30)}" ${r.toFixed(2)}`);
  }
  return out;
}

// Tab through the screen and record what takes focus.
async function focusOrder(name, steps = 14) {
  // Start from the top of the page, as a keyboard user arriving on this screen would.
  await js("document.body.tabIndex = -1; document.body.focus(); document.body.removeAttribute('tabindex')");
  const seq = [];
  for (let i = 0; i < steps; i++) {
    await send("Input.dispatchKeyEvent", { type: "keyDown", key: "Tab", code: "Tab", windowsVirtualKeyCode: 9 });
    await send("Input.dispatchKeyEvent", { type: "keyUp", key: "Tab", code: "Tab", windowsVirtualKeyCode: 9 });
    seq.push(await js(`(() => { const e = document.activeElement; if (!e || e === document.body) return "body";
      const shown = !e.closest("[hidden]") && e.getClientRects().length > 0;
      const n = e.getAttribute("aria-label") || e.textContent.trim().slice(0, 24) || e.id;
      return (shown ? "" : "HIDDEN ") + (e.id ? "#" + e.id : e.tagName.toLowerCase()) + " " + n; })()`));
  }
  report.focus[name] = seq;
}

async function solveGate() {
  await click("#grownBtn");
  await until(visible("#gateHold"), "the gate");
  await js("document.getElementById('gateHold').dispatchEvent(new PointerEvent('pointerdown', { bubbles: true }))");
  await sleep(1200);
  await shots("02-gate-hold");
  await until(visible("#sumQ"), "the sum", 8000);
  await shots("03-gate-sum");
  const [a, b] = (await js("document.getElementById('sumQ').textContent")).match(/\d+/g).map(Number);
  for (const d of String(a + b)) await click(`[data-k="${d}"]`);
  await until(visible("#grownTitle"), "the grown-up area");
}

async function teach(text) {
  await click("#typeBtn");
  await until(visible("#typeBox"), "the text box");
  await js(`(() => { const b = document.getElementById('typeBox'); b.value = ${JSON.stringify(text)};
    b.dispatchEvent(new InputEvent('input', { data: 'x' })); })()`);
  await click("#typeSend");
  await until("window.pipApp.busy", "Pip to think", 5000).catch(() => {});
  await quiet();
}

try {
  await viewport(PORTRAIT);
  await send("Runtime.enable"); await send("Page.enable"); await send("Network.enable");
  if (process.env.PIP_E2E_THROTTLE) await send("Emulation.setCPUThrottlingRate", { rate: Number(process.env.PIP_E2E_THROTTLE) });
  await send("Page.navigate", { url: `${base}/app` });
  await until("window.pipReady === true", "the app to start");
  // Everything Pip shows as a caption, in order (what Pip said, as a reader sees it).
  await js(`(() => { window.__said = []; const c = document.getElementById('caption');
    new MutationObserver(() => { const t = c.textContent; if (t && window.__said.at(-1) !== t) window.__said.push(t); })
      .observe(c, { childList: true, characterData: true, subtree: true }); })()`);
  // Which voice speaks: Kokoro through /tts (_play), the browser's voice (speak) or none (mime).
  await js(`(() => { const sp = window.pipApp.pip.speaker; window.__voice = { kokoro: 0, browser: 0, mime: 0 };
    for (const [m, k] of [["_play", "kokoro"], ["speak", "browser"], ["mime", "mime"]]) {
      const f = sp[m].bind(sp); sp[m] = (...a) => { window.__voice[k]++; return f(...a); };
    } })()`);
  await sleep(800);

  step("no children yet");
  await shots("01-profiles-empty");

  step("grown-up gate and area");
  await solveGate();
  await shots("04-grownups");
  await click("#addKid");
  await until(visible("#fNick"), "the child form");
  await js(`(() => { document.getElementById('fNick').value = 'Zuri';
    document.querySelector('[data-colour="leaf"]').click(); document.querySelector('[data-animal="rabbit"]').click(); })()`);
  await shots("05-grownups-add");
  await click("#fSave");
  await until(`[...document.querySelectorAll('#kidList .nick')].some((e) => e.textContent === 'Zuri')`, "the new child");
  await click("[data-edit]");
  await until(visible("#fBy"), "the edit form");
  await js("document.getElementById('fBy').value = 'Parent (team tester)'");
  await click("#fSpeech");  // talking to Pip, with consent recorded
  await sleep(600);  // sessions list
  await shots("06-grownups-edit");
  await focusOrder("grownups-edit", 10);
  await click("#fSave");
  await until(visible("#addKid") + " && !document.getElementById('fBy')", "the list again");
  report.consent = await js("document.querySelector('#kidList small').textContent");
  await click("#leaveGrown");
  await until(visible("#tiles .tile"), "the child's tile");
  await quiet().catch(() => {});

  step("who is teaching");
  await shots("07-profiles");
  await focusOrder("profiles", 6);

  step("first meeting");
  await click("#tiles .tile");
  await until(visible("#wakeBtn"), "Pip asleep");
  await sleep(600);
  await shots("08-meet-asleep");
  await click("#wakeBtn");
  await until(visible("#startBtn"), "Pip's introduction");
  await shots("09-meet-awake");
  await click("#startBtn");

  step("home");
  await until(visible("#cards .card-topic"), "the topic cards");
  await quiet();
  await shots("10-home");
  await focusOrder("home", 9);
  await click('[data-card="maths"]');
  await sleep(500);
  await shots("11-home-chosen");
  await quiet();
  await click('[data-card="maths"]');

  step("teaching");
  await until(visible("#typeBtn"), "the teaching screen");
  await sleep(500);
  await shots("12-teach");
  await focusOrder("teach", 26);
  await click("#typeBtn");
  await until(visible("#typeBox"), "the text box");
  await js("(() => { const b = document.getElementById('typeBox'); b.value = 'a half is one of two equal parts'; b.dispatchEvent(new InputEvent('input', { data: 's' })); })()");
  await shots("13-teach-keyboard");
  await click("#typeClose");

  step("talking to Pip: hold to talk");
  await until(visible("#micBtn.live"), "the live microphone", 5000);
  const mic = (type) => js(`document.getElementById('micBtn').dispatchEvent(new PointerEvent('${type}', { bubbles: true }))`);
  await mic("pointerdown");
  await until("document.getElementById('micBtn').classList.contains('recording')", "the microphone to open", 10000);
  await sleep(500);
  await shots("13b-teach-talking");
  await mic("pointerup");
  await until(visible("#typeBox") + " && document.getElementById('typeBox').value === 'the sun is a star'", "the words heard", 20000);
  await shots("13c-teach-heard");
  report.heard = await js("document.getElementById('typeBox').value");
  await click("#typeClose");
  await quiet();

  step("the teaching mat: build, count by tapping, show Pip");
  // Two beans and a circle from the toolbox, dragged into the circle with a finger, then counted
  // by tapping. Every number on the mat and in Pip's words must be one the child made.
  const mat = { made: [] };
  await click('#mat [data-tool="tool-circle"]');
  await click('#mat [data-tool="bean"]');
  await click('#mat [data-tool="bean"]');
  await sleep(300);
  mat.before = await matNumbers();  // nothing counted yet: no number anywhere
  const ring = await centre("#mat [data-kind=circle] .ring");
  await dragTo(await centre("#mat [data-kind=counter]", 0), [ring[0] - 30, ring[1]]);
  await dragTo(await centre("#mat [data-kind=counter]", 1), [ring[0] + 30, ring[1] + 10]);
  mat.inCircle = await matNumbers();  // built, not counted: still no number
  await tapAt(await centre("#mat [data-kind=counter]", 0));
  mat.made.push("1");
  mat.half = await matNumbers();  // one counted: the circle shows nothing yet
  await tapAt(await centre("#mat [data-kind=counter]", 0));  // a counted bean again: start over
  mat.reset = await matNumbers();
  for (const k of [0, 1]) { await tapAt(await centre("#mat [data-kind=counter]", k)); }
  mat.made.push("2");
  mat.counted = await matNumbers();
  await shots("12b-teach-mat");
  await click("#showBtn");
  await until(visible("#typeBox"), "the mat's sentence");
  mat.sentence = await js("document.getElementById('typeBox').value");
  mat.snapshot = await js("document.getElementById('showSnap').src.slice(0, 22)");
  const saidBefore = await js("window.__said.length");
  await click("#typeSend");
  await until("window.pipApp.busy", "Pip to think", 5000).catch(() => {});
  await quiet();
  mat.pip = await js(`window.__said.slice(${saidBefore})`);
  mat.bubble = await js("document.querySelector('#pipSays .line').textContent");
  report.mat = mat;
  // A new start on the topic: the mat's turn does not count towards Pip's check below.
  await click("#homeBtn");
  await until(visible("#cards .card-topic"), "home again");
  await quiet();
  await click('[data-card="maths"]');
  await quiet();
  await click('[data-card="maths"]');
  await until(visible("#showBtn"), "the teaching screen again");
  // The pack's first check asks about a whole cake: teach Pip something about one.
  const lines = ["a half is one of two equal parts", "a quarter is smaller than a half",
    "two quarters make a half", "we can cut a whole cake into equal parts to share it"];
  for (const l of lines.slice(0, -1)) await teach(l);

  step("Pip checks an idea");
  await teach(lines.at(-1));
  await until(visible("#yesBtn"), "Pip's check");
  await shots("14-check");
  await click("#yesBtn");
  await quiet();

  step("finish");
  await click("#finishBtn");
  await until(visible("#finishYes"), "the finish question");
  await quiet();
  await shots("15-finish-ask");
  await click("#finishYes");
  await until(visible("#doneBtn"), "the goodbye", 90000);
  await shots("16-end");
  await click("#doneBtn");
  await until(visible("#tiles .tile"), "who is teaching again");
  await quiet();

  step("coming back two days later");
  await fetch(`${base}/__e2e/days?n=2`, { method: "POST" });
  const before = await js("window.__said.length");
  await click("#tiles .tile");
  await until("window.pipApp.screen === 'home'", "home");
  await until("window.pipApp.busy", "the welcome back", 15000).catch(() => {});
  await until("!window.pipApp.busy", "the welcome back");
  await until(visible("#caption"), "Pip greeting", 5000).catch(() => {});
  await sleep(500);
  await shots("17-home-return");
  report.returnSaid = await js(`window.__said.slice(${before})`);
  await quiet();

  step("Pip's garden");
  await click('[data-card="garden"]');
  await sleep(300);
  await click('[data-card="garden"]');
  await until(visible("#stages li"), "the garden");
  await sleep(500);
  await shots("18-garden");
  await click("#backBtn");
  await until(visible("#cards"), "home");
  await quiet();

  step("French");
  await click("#langBtn");
  await until("window.pipApp.lang === 'fr'", "French");
  await quiet();
  await shots("19-home-fr");
  report.frTitle = await js("document.getElementById('homeTitle').textContent");
  await click('[data-card="science"]');
  await quiet();
  await click('[data-card="science"]');
  await until(visible("#typeBtn") + " && window.pipApp.screen === 'teach'", "the teaching screen in French");
  await shots("20-teach-fr");
  // French: talking to Pip is not on yet, so there is no microphone; the keyboard is there.
  report.frMic = await js("({ live: document.getElementById('micBtn').classList.contains('live'), shown: !document.getElementById('micBtn').hidden })");
  await click("#typeBtn");
  await until(visible("#typeBox"), "the French keyboard");
  await click("#typeClose");
  await quiet();

  report.voice = await js("window.__voice");
  step("frames per second on the teaching screen");
  await sleep(2500);
  report.fps = await js("window.pipFps ?? null");

  step("offline reload");
  await until("!!navigator.serviceWorker.controller", "the service worker", 15000).catch(() => {});
  report.controlled = await js("!!navigator.serviceWorker.controller");
  await send("Network.emulateNetworkConditions", { offline: true, latency: 0, downloadThroughput: -1, uploadThroughput: -1 });
  await send("Page.reload", { ignoreCache: false });
  await until("window.pipReady === true", "the app to open offline", 30000)
    .then(() => { report.offline = true; }).catch(() => { report.offline = false; });
  if (report.offline) await shots("21-offline");
  await send("Network.emulateNetworkConditions", { offline: false, latency: 0, downloadThroughput: -1, uploadThroughput: -1 });
} catch (e) {
  report.failed = String(e.stack || e);
  try {
    const r = await send("Page.captureScreenshot", { format: "png" });
    writeFileSync(join(out, "failure.png"), Buffer.from(r.result.data, "base64"));
  } catch { /* no picture */ }
}
// Offline: the failed engine calls are expected, nothing else. Chrome's own extension messaging
// sometimes reports "Receiving end does not exist" into the page: not the app's.
report.errors = report.errors.filter((e) => !/Failed to fetch|NetworkError|ERR_INTERNET_DISCONNECTED/.test(e)
  && !/^Error: Could not establish connection\. Receiving end does not exist\.$/.test(e));
ws.close();
proc.kill();
await sleep(300);
try { rmSync(profile, { recursive: true, force: true }); } catch { /* Chrome still closing */ }
console.log(JSON.stringify(report));
process.exit(0);
