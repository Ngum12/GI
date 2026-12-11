// /companion: Pip on its own, as a child meets it. The first visit finds Pip asleep with a
// "Touch me!" hint; a tap (or typing) wakes it. The team panel switches the companion, the
// growth stage, moods, speech, reduced motion and the microphone level ring.

import { Companion, micLevel } from "./companion.js";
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
const met = localStorage.getItem("pip-met");
if (!met) pip.sleep(); else pip.setMood("listening");

function stageFor(n) { return settings.stage_min_items.filter((m) => n >= m).length; }

// ---- team controls ----------------------------------------------------------------------------
for (const k of settings.kinds) $("kind").append(new Option(k, k));
$("kind").value = pip.kind;
$("kind").onchange = async (e) => { localStorage.setItem(KIND_KEY, e.target.value); await pip.setKind(e.target.value); };
$("lang").onchange = (e) => { pip.lang = e.target.value; };
voicePicker($("voicePick"), options.voices || {}, pip, (lang) => { if (lang) { $("lang").value = lang; pip.lang = lang; } });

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
$("taught").oninput = () => { showTaught(); pip.setStage(stageFor(+$("taught").value)); };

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
$("forgot").onclick = () => { pip.forgot(); pip.setMood("forgetting"); };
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
