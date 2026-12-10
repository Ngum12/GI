// /pip-lab: a button for every action and expression, a speak box, speed and energy, fps.
// The character (Pip or a character pack: ?character=<id>) follows the mouse (or the last
// touch), reacts to taps near it and to typing in the speak box, and does its own small things
// when nobody is doing anything.

import { Graphics, RenderTexture, Sprite } from "../vendor/pixi-8.23.0.min.mjs";
import { createStage, EXPRESSION_NAMES, ACTION_NAMES } from "./pip.js";
import { voicePicker } from "./voices.js";
import { PIP, chosenCharacter, rememberCharacter, listCharacters, loadCharacter } from "./character.js";

const $ = (id) => document.getElementById(id);
const stageEl = $("stage");
const app = await createStage(stageEl);
const cid = chosenCharacter();
const [ch, characters] = await Promise.all([loadCharacter(cid), listCharacters()]);
rememberCharacter(cid);
const pip = ch.make(cid === PIP ? { seed: 11 } : {});
window.pip = pip;
window.pipApp = app;

$("rigNote").textContent = ch.saved ? `rig: ${ch.rigFile}` : "no rig saved yet: showing the automatic guess (fix it in the rig editor)";
$("rigNote").classList.toggle("warn", !ch.saved);
$("rigLink").href = cid === PIP ? "/rig" : `/rig?character=${encodeURIComponent(cid)}`;
for (const c of characters) $("charPick").append(new Option(c.name, c.id));
$("charPick").value = cid;
$("charPick").onchange = (e) => { rememberCharacter(e.target.value); location.search = `?character=${encodeURIComponent(e.target.value)}`; };

// Board (for write), ink, target marker.
const board = new Graphics();
// Ink is painted into a texture a segment at a time: one growing Graphics would be rebuilt
// every frame and cost more the longer Pip writes.
let inkTex = RenderTexture.create({ width: 8, height: 8 });
const ink = new Sprite(inkTex);
const pen = new Graphics();
const clearInk = () => app.renderer.render({ container: new Graphics(), target: inkTex, clear: true });
const drawn = new Graphics();
const marker = new Graphics();
app.stage.addChild(board, drawn, ink, pip.root, marker);
let boardRect = { x: 0, y: 0, w: 0, h: 0 };
let target = null;
let userPath = null;

function layout() {
  const w = app.screen.width, h = app.screen.height;
  pip.fit(Math.min(w * 0.7, h * 0.9), h, 0.05);
  pip.update(0.001);
  // The board stands beside Pip, within reach of Pip's left hand (on the viewer's right).
  const sk = pip.sk, a = sk.rest.arm, v = [0, 0];
  sk.fromBody(-a.root[0], a.root[1], v);
  const reach = pip.armLen * pip.root.scale.x;
  boardRect = { x: v[0] + reach * 0.45, y: v[1] - reach * 0.55, w: reach * 1.05, h: reach * 1.1 };
  board.clear()
    .roundRect(boardRect.x, boardRect.y, boardRect.w, boardRect.h, 10).fill(0x2f4a3a)
    .roundRect(boardRect.x, boardRect.y, boardRect.w, boardRect.h, 10).stroke({ width: 6, color: 0x9a6b3f });
  pip.setBoard({ x: boardRect.x + boardRect.w / 2, y: boardRect.y + boardRect.h / 2 });
  if (!target) setTarget({ x: boardRect.x + boardRect.w * 0.3, y: boardRect.y + boardRect.h * 0.5 });
  inkTex.destroy(true);
  inkTex = RenderTexture.create({ width: w, height: h, resolution: app.renderer.resolution });
  ink.texture = inkTex;
  drawn.clear(); userPath = null;
}

function setTarget(pt) {
  target = { x: pt.x, y: pt.y };
  marker.clear().circle(target.x, target.y, 9).fill({ color: 0xe07b2a, alpha: 0.85 }).circle(target.x, target.y, 3).fill(0xffffff);
}

// A cursive-like default path on the board: three loops and a tail.
function defaultPath() {
  const { x, y, w, h } = boardRect;
  const pts = [];
  for (let i = 0; i <= 90; i++) {
    const k = i / 90;
    pts.push({ x: x + w * (0.12 + 0.6 * k) + Math.cos(k * Math.PI * 6) * w * 0.035, y: y + h * 0.55 - Math.abs(Math.sin(k * Math.PI * 3)) * h * 0.22 });
  }
  return pts;
}

// Drawing on the board gives write a path; clicking elsewhere moves the target.
const inBoard = (p) => p.x > boardRect.x && p.x < boardRect.x + boardRect.w && p.y > boardRect.y && p.y < boardRect.y + boardRect.h;
let drawing = null;
app.stage.eventMode = "static";
app.stage.hitArea = app.screen;
app.stage.on("pointerdown", (e) => {
  const p = { x: e.global.x, y: e.global.y };
  pip.tap(p.x, p.y);
  if (inBoard(p)) { drawing = [p]; drawn.clear(); clearInk(); }
  else setTarget(p);
});
app.stage.on("pointermove", (e) => {
  if (!drawing) return;
  const p = { x: e.global.x, y: e.global.y };
  const last = drawing[drawing.length - 1];
  if (Math.hypot(p.x - last.x, p.y - last.y) < 6 || !inBoard(p)) return;
  drawn.moveTo(last.x, last.y).lineTo(p.x, p.y).stroke({ width: 2, color: 0xffffff, alpha: 0.25 });
  drawing.push(p);
});
const endDraw = () => { if (drawing && drawing.length > 3) userPath = drawing; drawing = null; };
app.stage.on("pointerup", endDraw);
app.stage.on("pointerupoutside", endDraw);

let lastInk = null;
pip.onInk = (pt) => {
  if (lastInk && Math.hypot(pt.x - lastInk.x, pt.y - lastInk.y) < 40) {
    pen.clear().moveTo(lastInk.x, lastInk.y).lineTo(pt.x, pt.y).stroke({ width: 3, color: 0xf6f1e3, cap: "round" });
    app.renderer.render({ container: pen, target: inkTex, clear: false });
  }
  lastInk = pt;
};

// Buttons.
for (const name of ACTION_NAMES) {
  const b = document.createElement("button");
  b.textContent = name.replace("_", " ");
  b.onclick = () => {
    if (name === "point") pip.play("point", { target });
    else if (name === "write") { clearInk(); lastInk = null; pip.play("write", { path: userPath || defaultPath() }); }
    else if (name === "listen") pip.play("listen", { target, dur: 4 });
    else pip.play(name);
  };
  $("actions").append(b);
}
for (const name of EXPRESSION_NAMES) {
  const b = document.createElement("button");
  b.textContent = name.replace("_", " ");
  b.onclick = () => {
    pip.expression(name);
    for (const x of $("expressions").children) x.classList.toggle("on", x === b);
  };
  if (name === "neutral") b.classList.add("on");
  $("expressions").append(b);
}

// Voice: the /tts settings, the browser's speech as the fallback.
const options = await fetch("/api/options").then((r) => r.json()).catch(() => ({}));
const picker = voicePicker($("voicePick"), options.voices || {}, pip, (lang) => { if (lang) $("lang").value = lang; }, ch);
$("lang").onchange = () => picker.show($("lang").value);
const SOURCE_NOTE = { kokoro: "spoke with Kokoro (this computer)", browser: "spoke with the browser's voice (fallback)", mime: "mouthed the words (sound off)" };
$("say").onclick = async () => {
  $("voiceNote").textContent = "…";
  await pip.say($("line").value, $("lang").value, { silent: !$("voice").checked });
  $("voiceNote").textContent = SOURCE_NOTE[pip.speaker.lastSource] || "";
};
$("hush").onclick = () => pip.stopSpeaking();
$("speed").oninput = (e) => { pip.speed = +e.target.value; $("speedV").textContent = `${pip.speed.toFixed(2)}×`; };
const showEnergy = (v) => { $("energy").value = v; $("energyV").textContent = (+v).toFixed(2); };
$("energy").oninput = (e) => { pip.setEnergy(+e.target.value); showEnergy(e.target.value); };
$("calm").onclick = () => { pip.calm(); showEnergy(0.3); };
$("excited").onclick = () => { pip.excited(); showEnergy(1); };
$("lookOff").onclick = () => pip.lookAt(null);

// Human characters: counting hands, a fixed view, reduced motion.
if (pip.canCount) {
  $("humanTools").hidden = false;
  for (let n = 1; n <= 5; n++) {
    const b = document.createElement("button");
    b.textContent = `count ${n}`;
    b.onclick = () => pip.play("count", { n });
    $("counts").append(b);
  }
  $("view").onchange = (e) => {
    const v = e.target.value;
    if (v === "auto") pip.turnHold = null; else pip.turnHold = v === "front" ? 0 : v === "q" ? -1 : 1;
  };
  $("reduced").checked = pip.reduced;
  $("reduced").onchange = (e) => { pip.reduced = e.target.checked; };
}

// Awareness: the pointer anywhere on the page (in canvas pixels), typing in the speak box.
const toCanvas = (e) => { const r = app.canvas.getBoundingClientRect(); return { x: e.clientX - r.left, y: e.clientY - r.top }; };
window.addEventListener("pointermove", (e) => { const p = toCanvas(e); pip.pointer(p.x, p.y); });
const boxCentre = (el) => toCanvas({ clientX: el.getBoundingClientRect().left + el.getBoundingClientRect().width / 2, clientY: el.getBoundingClientRect().top + 12 });
$("line").addEventListener("input", (e) => pip.typing(boxCentre($("line")), e.data || ""));

// Frame loop and fps (also kept on window for the throttled test).
let frames = 0, acc = 0, worst = 0, lastDoing = "";
window.pipFps = { fps: 0, worstMs: 0 };
app.ticker.add((tk) => {
  pip.update(tk.deltaMS / 1000);
  const doing = pip.actions.map((a) => a.name).join(", ") || "-";
  if (doing !== lastDoing) { $("doing").textContent = `doing: ${doing}`; lastDoing = doing; }
  frames++; acc += tk.deltaMS; worst = Math.max(worst, tk.deltaMS);
  if (acc >= 500) {
    const fps = (frames * 1000) / acc;
    window.pipFps = { fps, worstMs: worst };
    $("fps").textContent = `${fps.toFixed(0)} fps`;
    $("fps").classList.toggle("low", fps < 55);
    frames = 0; acc = 0; worst = 0;
  }
});
layout();
pip.warmUp(app.renderer);
app.renderer.on("resize", layout);
window.pipReady = true;
