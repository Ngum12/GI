// /companion: Pip on its own, as a child meets it. The first visit finds Pip asleep with a
// "Touch me!" hint; a tap (or typing) wakes it. The team panel switches the companion, the
// growth stage, moods, Pip's light reactions, the child's reaction buttons, who writes Pip's
// words, speech, reduced motion and the microphone level ring. Every reaction shown is logged (research data).

import { Companion, micLevel } from "./companion.js";
import { logReactions } from "./reactions.js";
import { voicePicker } from "./voices.js";

const $ = (id) => document.getElementById(id);
const KIND_KEY = "pip-companion";

const [options, settings] = await Promise.all([
  fetch("/api/options").then((r) => r.json()),
  fetch("/api/companion").then((r) => r.json()),
]);
// The active GI's growth, when the playground has one.
const state = options.active ? await fetch("/api/state").then((r) => r.json()) : null;
const taught = state ? state.companion.taught : 0;
const kind = settings.kinds.includes(localStorage.getItem(KIND_KEY)) ? localStorage.getItem(KIND_KEY) : settings.default;

const pip = await Companion.create($("stage"), {
  settings, cues: options.pip?.cues || {}, kind, lang: $("lang").value, stage: stageFor(taught),
});
window.pip = pip;
logReactions(pip);
const met = localStorage.getItem("pip-met");
if (!met) pip.sleep(); else pip.setMood("listening");

function stageFor(n) { return settings.stage_min_items.filter((m) => n >= m).length; }

// ---- team controls ----------------------------------------------------------------------------
for (const k of settings.kinds) $("kind").append(new Option(k, k));
$("kind").value = pip.kind;
$("kind").onchange = async (e) => { localStorage.setItem(KIND_KEY, e.target.value); await pip.setKind(e.target.value); };
$("lang").onchange = (e) => pip.setLang(e.target.value);
voicePicker($("voicePick"), options.voices || {}, pip, (lang) => { if (lang) { $("lang").value = lang; pip.setLang(lang); } });

// Who writes Pip's words (the active GI's setting): our model, or Anthropic for comparison.
$("wordVoice").value = state ? state.settings.voice : options.word_voices.default;
$("wordVoice").disabled = !options.active;
$("voiceOffline").hidden = !(state && state.voice && state.voice.offline);
$("wordVoice").onchange = async (e) => {
  const r = await fetch("/api/settings", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ voice: e.target.value }) });
  if (r.ok) $("voiceOffline").hidden = !(await r.json()).voice.offline;
};

// The child's reaction buttons: per session (the GI's setting when one is loaded).
$("childReact").checked = state ? state.settings.child_reactions : settings.reactions.child_default;
pip.setChildReactions($("childReact").checked);
$("childReact").onchange = async (e) => {
  const on = e.target.checked;
  if (options.active) {
    await fetch("/api/settings", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ child_reactions: on }) });
  }
  pip.setChildReactions(on);
};
for (const name of Object.keys(settings.reactions.symbols)) {
  const b = document.createElement("button");
  b.textContent = name;
  b.onclick = () => { if (pip.mood === "asleep") pip.wake({ greet: false }); pip.react(name); };
  $("reacts").append(b);
}

$("reduced").checked = pip.reduced;
$("reduced").onchange = (e) => { pip.reduced = e.target.checked; };
let stopMic = null;
$("mic").onchange = async (e) => {
  if (e.target.checked) {
    try { stopMic = await micLevel((v) => pip.voiceLevel(v)); } catch { e.target.checked = false; }
  } else if (stopMic) { stopMic(); stopMic = null; }
};

$("taught").value = taught;
const showTaught = () => { const n = +$("taught").value; $("taughtV").value = `${n} · stage ${stageFor(n)}`; };
showTaught();
$("taught").oninput = () => {
  showTaught();
  const before = pip.stage;
  pip.setStage(stageFor(+$("taught").value));
  if (pip.stage > before) pip.react("grow");
};

for (const m of settings.moods) {
  const b = document.createElement("button");
  b.textContent = m;
  b.onclick = () => {
    if (m === "asleep") return pip.sleep();
    if (pip.mood === "asleep") pip.wake({ greet: false });
    pip.setMood(m, { energy: m === "celebrating" ? 1 : 0.6 });
  };
  $("moods").append(b);
}
$("forgot").onclick = () => { pip.forgot(); pip.setMood("forgetting"); pip.react("fog"); };
$("retaught").onclick = () => { pip.retaught(); pip.setMood("happy"); };
$("sleep").onclick = () => pip.sleep();
$("say").onclick = () => pip.say($("text").value, $("lang").value, { silent: !$("sound").checked });
$("stop").onclick = () => pip.stopSpeaking();
// Typing to Pip: it watches, and starting to type wakes it.
$("text").addEventListener("input", (e) => pip.typing($("text"), e.data || ""));

setInterval(() => {
  window.pipFps = pip.fps;
  $("fps").textContent = `${Math.round(pip.fps.fps)} fps`;
}, 500);
window.pipReady = true;
