// Pip's child app (/app): who is teaching, the first meeting, home, Pip's garden, teaching,
// Pip checking an idea, the end of a session, and the grown-up area (grownup.js). One Pip for
// every screen: the companion renderer of /companion, on the desk scene.
// Pip speaks every instruction (Kokoro through /tts); short text sits under every icon.
// Nothing here marks an answer right or wrong. A nickname is only shown and spoken on this
// device (a local template): it is never sent to a model.

import { Companion } from "/static/companion/companion.js";
import { logReactions } from "/static/companion/reactions.js";
import { openGate, openGrownups } from "./grownup.js";
import * as ears from "./ears.js";
import { Notebook } from "./notebook.js";

const $ = (id) => document.getElementById(id);
const ICONS = "/app/static/icons/icons.svg";
const LANG_KEY = "pip-app-lang";
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

const app = {
  boot: null, lang: "en", pip: null, child: null, conditions: null, stage: 1,
  chosen: null, checking: false, busy: false, screen: "loading",
};
window.pipApp = app;  // for the end-to-end tests and the team

// ---- words --------------------------------------------------------------------------------
export function t(key, vars = {}) {
  const s = app.boot?.strings?.[app.lang]?.[key] ?? app.boot?.strings?.en?.[key] ?? key;
  return s.replace(/\{(\w+)\}/g, (_, k) => (k in vars ? String(vars[k]) : `{${k}}`));
}

function applyText(root = document) {
  document.documentElement.lang = app.lang;
  for (const el of root.querySelectorAll("[data-text]")) el.textContent = t(el.dataset.text);
  for (const el of root.querySelectorAll("[data-label]")) {
    el.setAttribute("aria-label", t(el.dataset.label));
    el.title = t(el.dataset.label);
  }
  for (const el of root.querySelectorAll("[data-placeholder]")) el.placeholder = t(el.dataset.placeholder);
  $("langCode").textContent = app.lang.toUpperCase();
}

export function icon(name) {
  return `<svg aria-hidden="true" focusable="false"><use href="${ICONS}#${name}"/></svg>`;
}

// ---- the server ---------------------------------------------------------------------------
export async function api(path, body = undefined, method = body === undefined ? "GET" : "POST") {
  let r;
  try {
    r = await fetch(path, {
      method,
      headers: body === undefined ? {} : { "content-type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch (e) {
    $("offline").hidden = false;
    throw e;
  }
  $("offline").hidden = true;
  if (!r.ok) throw new Error(`${path}: ${r.status}`);
  return r.json();
}

const voice = () => app.boot.tts[app.lang] || null;

// ---- Pip speaking -------------------------------------------------------------------------
let sayingId = 0;
async function say(text) {
  if (!text) return;
  const id = ++sayingId;
  $("caption").textContent = text;
  $("caption").hidden = false;
  try { await app.pip.say(text, app.lang); } catch { /* speech failed: the caption stays */ }
  await sleep(250);
  if (id === sayingId) $("caption").hidden = true;
}
const sayKey = (key, vars) => say(t(key, vars));

// A short neutral sound the moment the child sends ("Hmm,"), while Pip's reply is made: never
// the same one twice in a row; a grown-up can turn them off. Its audio was fetched ahead.
function thinkingSound() {
  const list = (app.boot.sounds || {})[app.lang] || [];
  if (!list.length || !voice() || (app.conditions && app.conditions.thinking_sounds === false)) return null;
  const choices = list.filter((s) => s !== app.lastSound);
  const sound = choices[Math.floor(Math.random() * choices.length)] || list[0];
  app.lastSound = sound;
  try { return app.pip.say(sound, app.lang); } catch { return null; }
}

function prefetchSounds() {
  for (const s of (app.boot.sounds || {})[app.lang] || []) app.pip.speaker.prefetch(s, app.lang, voice());
}

// After a teaching turn the server stores what was taught once the reply is out: Pip grows then.
async function settleGrowth() {
  try {
    const g = await api("/app/api/growth");
    app.taught = g.growth.taught;
    grow(g.growth);
  } catch { /* the next turn's reply carries it */ }
  await refreshNotebook();
}

// Pip's notebook: the page is built on the server from Pip's memory; offline, the last page stays.
async function refreshNotebook() {
  if (!app.conditions?.notebook) return;
  try {
    const r = await api("/app/api/notebook");
    if (r.notebook) app.notebook.render(r.notebook);
  } catch { /* offline: the last page stays */ }
}

function busy(on) {
  app.busy = on;
  document.body.classList.toggle("busy", on);
  app.pip.busy = on;
  if (on) {
    app.pip.show({ mood: "thinking", energy: "calm" });
    $("caption").textContent = t("thinking");
    $("caption").hidden = false;
  }
}

function grow(growth, celebrate = true) {
  if (!growth) return false;
  const grew = growth.stage > app.stage;
  app.pip.setStage(growth.stage, { celebrate });
  app.stage = growth.stage;
  return grew;
}

// ---- screens ------------------------------------------------------------------------------
const BAR = {  // which top-bar buttons each screen shows
  profiles: ["langBtn", "grownBtn"],
  meet: ["langBtn"],
  home: ["childBtn", "langBtn"],
  garden: ["backBtn", "langBtn"],
  teach: ["homeBtn", "langBtn", "finishBtn"],
  end: [],
};

function show(screen) {
  app.screen = screen;
  document.body.dataset.screen = screen;
  for (const s of document.querySelectorAll(".screen")) s.hidden = s.id !== screen;
  for (const id of ["homeBtn", "backBtn", "childBtn", "langBtn", "finishBtn", "grownBtn"]) {
    $(id).hidden = !(BAR[screen] || []).includes(id);
  }
  const h = document.querySelector(`#${screen} h1`);
  if (h) { h.tabIndex = -1; h.focus({ preventScroll: true }); }
}

// 1. Who is teaching today?
function profilesScreen({ speak = true } = {}) {
  app.child = null;
  app.lang = localStorage.getItem(LANG_KEY) || app.lang;
  app.pip.setLang(app.lang);
  applyText();
  const tiles = $("tiles");
  tiles.innerHTML = "";
  for (const p of app.boot.profiles) {
    const c = app.boot.colours[p.colour];
    const b = document.createElement("button");
    b.className = "tile";
    b.style.setProperty("--tint", c.tint);
    b.style.setProperty("--deep", c.deep);
    b.dataset.profile = p.id;
    b.setAttribute("aria-label", `${p.nickname} (${t(`animal_${p.animal}`)}, ${t(`colour_${p.colour}`)})`);
    b.innerHTML = `<span class="face">${icon(p.animal)}</span><span class="name"></span>`;
    b.querySelector(".name").textContent = p.nickname;
    b.onclick = () => startSitting(p);
    tiles.append(b);
  }
  $("noChildren").hidden = app.boot.profiles.length > 0;
  show("profiles");
  checkServers();
  if (app.pip.mood !== "asleep") app.pip.setMood("listening");
  if (speak) sayKey(app.boot.profiles.length ? "say_who_teaching" : "say_no_children");
}

// A small dot on the grown-ups button when a server a child needs is not answering. Only on this
// screen, only for grown-ups: Pip and the child see nothing.
async function checkServers() {
  let st;
  try { st = await api("/app/api/grownup/status"); } catch { return; }
  const trouble = Object.values(st).some((v) => v.needed && !v.up);
  $("grownBtn").classList.toggle("attention", trouble);
  $("grownBtn").setAttribute("aria-label", trouble ? `${t("grownups")}: ${t("status_attention")}` : t("grownups"));
}

async function startSitting(p) {
  if (app.busy) return;
  app.lang = p.language;
  app.pip.setLang(app.lang);
  applyText();
  busy(true);
  let r;
  try { r = await api("/app/api/start", { profile_id: p.id }); } finally { busy(false); $("caption").hidden = true; }
  app.child = r.profile;
  app.conditions = r.conditions;
  app.pip.setChildReactions(r.conditions.child_reactions);
  prefetchSounds();
  updateMic();
  $("notebookSlot").hidden = !r.conditions.notebook;
  document.body.classList.toggle("with-notebook", !!r.conditions.notebook);
  app.notebook.reset(p.animal);
  refreshNotebook();
  $("childIcon").setAttribute("href", `${ICONS}#${p.animal}`);
  app.stage = 1;
  app.taught = r.growth.taught;
  grow(r.growth, false);
  if (r.first_time) return meetScreen();
  return homeScreen({ greet: true, returning: r.returning });
}

// 2. First meeting: Pip asleep on the desk; the child wakes it.
function meetScreen() {
  show("meet");
  app.pip.sleep();
  $("wakeBtn").hidden = false;
  $("startBtn").hidden = true;
  $("wakeBtn").focus();
}

async function woken() {
  $("wakeBtn").hidden = true;
  app.pip.wake({ greet: false });
  await sleep(800);
  await sayKey("say_intro");
  api("/app/api/met", {}).catch(() => {});
  $("startBtn").hidden = false;
  $("startBtn").focus();
}

// 3. Home: Pip asks what the child will teach; topic cards and Pip's garden.
async function homeScreen({ greet = false, returning = false } = {}) {
  app.chosen = null;
  renderCards();
  show("home");
  app.pip.setMood("listening");
  if (greet) {
    await sayKey("say_hello_name", { nickname: app.child.nickname });
    if (returning) {
      busy(true);
      let r = null;
      try { r = await api("/app/api/welcome", { speak_voice: voice() }); } catch { /* offline */ } finally { busy(false); }
      if (r && r.text) {
        app.pip.show(r.pip);
        await say(r.text);
      } else app.pip.setMood("listening");
    }
  }
  if (app.screen === "home") sayKey("say_what_teach");
}

function renderCards() {
  const cards = $("cards");
  cards.innerHTML = "";
  const add = (id, label, img, extra = "") => {
    const b = document.createElement("button");
    b.className = `card-topic ${extra}`;
    b.dataset.card = id;
    b.setAttribute("aria-label", label);
    b.innerHTML = `<img alt="" src="${img}"><span class="text"><span class="label"></span><span class="again"></span></span>`;
    b.querySelector(".label").textContent = label;
    b.querySelector(".again").textContent = t("tap_again");
    b.onclick = () => chooseCard(id, label);
    cards.append(b);
  };
  for (const topic of app.boot.topics) {
    add(topic.id, t(`topic_${topic.id}`), `/companion-art/topics/${encodeURIComponent(topic.image)}`);
  }
  add("garden", t("garden"), `/companion-art/sprout/stage_${app.stage}.png`, "garden");
}

// A first touch says the card's name; a second touch on the same card opens it.
function chooseCard(id, label) {
  if (app.busy) return;
  if (app.chosen === id) {
    app.chosen = null;
    return id === "garden" ? gardenScreen() : openTopic(id);
  }
  app.chosen = id;
  for (const b of document.querySelectorAll(".card-topic")) {
    const on = b.dataset.card === id;
    b.classList.toggle("chosen", on);
    b.setAttribute("aria-pressed", on ? "true" : "false");
  }
  say(label);
}

// Pip's garden: how much Pip has grown.
function gardenScreen() {
  const total = app.boot.stages || 6;
  const list = $("stages");
  list.innerHTML = "";
  for (let n = 1; n <= total; n++) {
    const li = document.createElement("li");
    li.className = n < app.stage ? "before" : n === app.stage ? "now" : "later";
    li.innerHTML = `<img alt="" src="/companion-art/sprout/stage_${n}.png"><span>${n}</span>`;
    if (n === app.stage) li.setAttribute("aria-current", "step");
    list.append(li);
  }
  list.setAttribute("aria-label", t("garden_stage", { n: app.stage, total }));
  const taught = app.taught ?? 0;
  $("gardenCount").textContent = t(taught === 1 ? "garden_count_one" : "garden_count_other", { n: taught });
  show("garden");
  app.pip.setMood("happy", { hold: 2.5, energy: 0.7 });
  sayKey("say_garden");
}

// 4. Teaching.
async function openTopic(id) {
  busy(true);
  try { await api("/app/api/topic", { topic: id }); } finally { busy(false); $("caption").hidden = true; }
  app.checking = false;
  $("checkRow").hidden = true;
  show("teach");
  app.pip.setMood("listening");
  $("micBtn").focus({ preventScroll: true });
}

// ---- talking to Pip -----------------------------------------------------------------------
// Live only for a child whose grown-up turned it on (with consent), in a language whose speech
// to text has been checked; otherwise the mic says "coming soon" and opens the keyboard.
const talking = () => !!app.conditions?.speech_input
  && (app.boot.speech_languages || []).includes(app.lang) && ears.canListen();

function updateMic() {
  const mic = $("micBtn"), live = talking();
  mic.classList.toggle("live", live);
  $("micSoon").hidden = live;
  mic.querySelector("span").dataset.text = live ? "talk_hold" : "talk";
  if (live) mic.removeAttribute("aria-describedby"); else mic.setAttribute("aria-describedby", "micSoon");
  applyText(mic);
}

let holding = false, stopEars = null;
async function micDown(e) {
  if (!talking() || app.busy || holding) return;
  e.preventDefault();
  holding = true;
  $("micBtn").classList.add("recording");
  app.pip.setMood("listening");
  let stop;
  try { stop = await ears.start({ onLimit: micUp }); } catch {
    holding = false;
    $("micBtn").classList.remove("recording");
    openSheet();  // no microphone (or not allowed): the keyboard
    return;
  }
  if (holding) stopEars = stop; else await hearIt(stop);  // let go while it was opening
}

async function micUp() {
  if (!holding) return;
  holding = false;
  $("micBtn").classList.remove("recording");
  const stop = stopEars;
  stopEars = null;
  if (stop) await hearIt(stop);
}

async function hearIt(stop) {
  const audio = await stop();
  if (!audio) { sayKey("say_hold_to_talk"); return; }  // a tap
  busy(true);
  let text = null;
  try {
    const r = await fetch("/app/api/listen", { method: "POST", headers: { "content-type": "audio/wav" }, body: audio });
    if (r.ok) text = (await r.json()).text;
  } catch { /* our server is not answering */ }
  busy(false);
  $("caption").hidden = true;
  app.pip.setMood("listening");
  if (!text) { openSheet(); sayKey("say_didnt_hear"); return; }
  openSheet();  // the words appear for the child to see, change and send
  $("typeBox").value = text;
  $("typeSend").disabled = false;
}

function openSheet() {
  $("typeSheet").hidden = false;
  $("typeBox").value = "";
  $("typeSend").disabled = true;
  $("typeBox").focus();
}
function closeSheet() {
  $("typeSheet").hidden = true;
  if (app.screen === "teach") $("typeBtn").focus({ preventScroll: true });
}

async function sendText(text) {
  text = text.trim();
  if (!text || app.busy) return;
  closeSheet();
  if (app.checking) { app.checking = false; $("checkRow").hidden = true; }
  busy(true);
  const sound = thinkingSound();
  let r;
  try { r = await api("/app/api/teach", { text, speak_voice: voice() }); } catch {
    busy(false);
    app.pip.show({ mood: "confused", energy: "calm" });
    $("caption").hidden = true;
    return;
  }
  if (sound) await sound;
  busy(false);
  app.taught = r.growth.taught;
  grow(r.growth);
  app.pip.show(r.pip);
  await say(r.text);
  await settleGrowth();
  if (r.check_due) await runCheck();
}

// 5. Pip checks an idea: the engine's quiz moment. Pip answers from its own memory; the
// child says yes or no, or teaches by talking or typing. No marks, ever.
async function runCheck() {
  busy(true);
  const sound = thinkingSound();
  let r;
  try { r = await api("/app/api/check", { speak_voice: voice() }); } catch { busy(false); $("caption").hidden = true; return; }
  if (sound) await sound;
  busy(false);
  app.pip.show(r.pip);
  app.checking = r.has_claims;
  const words = [t("say_check_intro"), r.question, r.text, r.has_claims ? t("say_check_ask") : ""];
  $("checkSaid").textContent = r.text || "";  // Pip's idea stays readable while the child decides
  $("checkRow").hidden = !r.has_claims;
  await say(words.filter(Boolean).join(" "));
  if (r.has_claims) $("yesBtn").focus({ preventScroll: true });
  refreshNotebook();
}

async function answerCheck(answer) {
  if (!app.checking || app.busy) return;
  app.checking = false;
  $("checkRow").hidden = true;
  let r = { line: answer === "yes" ? "say_check_thanks" : "say_check_teach" };
  try { r = await api("/app/api/check/answer", { answer }); } catch { /* the line still helps */ }
  app.pip.setMood(answer === "yes" ? "happy" : "listening", { energy: 0.6 });
  await sayKey(r.line);
}

// 6. End of the session: what Pip learned today (from memory only), growth, goodbye.
async function endSession() {
  $("finishAsk").hidden = true;
  show("end");
  $("doneBtn").hidden = true;
  busy(true);
  let r = null;
  try { r = await api("/app/api/finish", { speak_voice: voice() }); } catch { /* offline */ }
  busy(false);
  $("caption").hidden = true;
  if (r && r.text) {
    app.pip.show(r.pip);
    await say(r.text);
  }
  if (r && r.grew) {
    grow(r.growth, true);
    await sayKey("say_grew");
  }
  const lines = app.boot.cues.goodbye?.[app.lang] || [];
  app.pip.setMood("happy", { hold: 3, energy: 0.8 });
  if (lines.length) await say(lines[Math.floor(Math.random() * lines.length)]);
  $("doneBtn").hidden = false;
  $("doneBtn").focus();
}

// ---- dialogs ------------------------------------------------------------------------------
// While a dialog is open, everything behind it is inert: no touch or keyboard reaches it.
const MODALS = ["gate", "finishAsk", "grown", "typeSheet"];  // topmost first
function syncInert() {
  const open = MODALS.filter((id) => !$(id).hidden);
  for (const el of [$("panel"), $("stage"), document.querySelector(".topbar")]) el.inert = open.length > 0;
  for (const id of MODALS) $(id).inert = open.length > 0 && id !== open[0];
}

// ---- top bar ------------------------------------------------------------------------------
async function switchLanguage() {
  const next = app.lang === "en" ? "fr" : "en";
  if (app.child) {
    try { await api("/app/api/language", { language: next }); } catch { return; }
    app.child.language = next;
  } else localStorage.setItem(LANG_KEY, next);
  app.lang = next;
  app.pip.setLang(next);
  applyText();
  updateMic();
  if (app.child) prefetchSounds();
  if (app.screen === "home") renderCards();
  const again = { profiles: "say_who_teaching", home: "say_what_teach", garden: "say_garden" }[app.screen];
  if (again) sayKey(again);
}

// ---- start --------------------------------------------------------------------------------
async function main() {
  const [boot, settings] = await Promise.all([api("/app/api/boot"), api("/api/companion")]);
  app.boot = boot;
  app.boot.stages = settings.stages;
  app.lang = localStorage.getItem(LANG_KEY) || "en";
  applyText();
  const cues = {
    wake: Object.fromEntries(boot.languages.map((l) => [l, [boot.strings[l].say_intro]])),
    tap: boot.cues.tap,
    touch_hint: boot.cues.touch_hint,
    reactions: boot.cues.reactions,
  };
  app.notebook = new Notebook($("notebookSlot"), t);
  app.pip = await Companion.create($("stage"), { settings, cues, kind: "sprout", lang: app.lang, stage: 1 });
  for (const l of boot.languages) if (boot.tts[l]) app.pip.setVoice(l, boot.tts[l]);
  app.pip.speaker.localOnly = true;  // never an online browser voice: it would send the words away
  app.pip.setChildReactions(false);
  logReactions(app.pip, "/app/api/reactions");
  if (app.pip.buttons) app.pip.buttons.setAttribute("aria-label", t("reactions"));

  for (const b of document.querySelectorAll("[data-say]")) b.onclick = () => sayKey(b.dataset.say);
  $("wakeBtn").onclick = woken;
  $("startBtn").onclick = () => homeScreen({ greet: false });
  $("homeBtn").onclick = () => homeScreen();
  $("backBtn").onclick = () => homeScreen();
  $("childBtn").onclick = () => profilesScreen();
  $("langBtn").onclick = switchLanguage;
  $("typeBtn").onclick = openSheet;
  $("micBtn").onclick = () => { if (!talking()) { openSheet(); sayKey("say_talk_soon"); } };
  $("micBtn").addEventListener("pointerdown", micDown);
  for (const ev of ["pointerup", "pointercancel", "pointerleave"]) $("micBtn").addEventListener(ev, micUp);
  $("micBtn").addEventListener("keydown", (e) => { if ((e.key === " " || e.key === "Enter") && !e.repeat) micDown(e); });
  $("micBtn").addEventListener("keyup", (e) => { if (e.key === " " || e.key === "Enter") micUp(); });
  $("micBtn").addEventListener("contextmenu", (e) => e.preventDefault());
  $("typeClose").onclick = closeSheet;
  $("typeBox").addEventListener("input", (e) => {
    $("typeSend").disabled = !$("typeBox").value.trim();
    app.pip.typing($("typeBox"), e.data || "");
  });
  $("typeBox").addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); sendText($("typeBox").value); }
    if (e.key === "Escape") closeSheet();
  });
  $("typeSend").onclick = () => sendText($("typeBox").value);
  $("finishBtn").onclick = () => { $("finishAsk").hidden = false; $("finishNo").focus(); sayKey("say_finish_ask"); };
  $("finishNo").onclick = () => { $("finishAsk").hidden = true; $("finishBtn").focus(); };
  $("finishYes").onclick = endSession;
  $("yesBtn").onclick = () => answerCheck("yes");
  $("noBtn").onclick = () => answerCheck("no");
  $("doneBtn").onclick = async () => {
    app.boot.profiles = (await api("/app/api/boot")).profiles;
    profilesScreen();
  };
  $("grownBtn").onclick = () => openGate({ t, icon, onPass: () => openGrownups({ t, icon, api, applyText, app, onLeave: async () => {
    app.boot.profiles = (await api("/app/api/boot")).profiles;
    profilesScreen({ speak: false });
  } }) });

  const watch = new MutationObserver(syncInert);
  for (const id of MODALS) watch.observe($(id), { attributes: true, attributeFilter: ["hidden"] });
  setInterval(() => { window.pipFps = app.pip.fps; }, 500);
  if ("serviceWorker" in navigator) navigator.serviceWorker.register("/app/sw.js", { scope: "/app" }).catch(() => {});
  profilesScreen();
  window.pipReady = true;
}

main().catch((e) => {
  console.error(e);
  $("offline").hidden = false;
});
