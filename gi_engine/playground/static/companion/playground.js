// The playground's Pip: the companion in the Pip panel. The page's own code calls
// window.pipEngine.show() with the server's pose and mood for each turn
// (gi_engine/playground/pip.py), grow() with each state's growth, and say() with each reply.
// If this fails to load, the page reads replies with the browser's speech.

import { Companion } from "./companion.js";
import { voicePicker } from "./voices.js";
import { logReactions } from "./reactions.js";

const KIND_KEY = "pip-companion";
const holder = document.getElementById("pipBody");

try {
  const [options, settings] = await Promise.all([
    fetch("/api/options").then((r) => r.json()),
    fetch("/api/companion").then((r) => r.json()),
  ]);
  const saved = localStorage.getItem(KIND_KEY);
  const lang = () => document.getElementById("lang")?.value || "en";
  const pip = await Companion.create(holder, {
    settings, cues: options.pip?.cues || {}, kind: settings.kinds.includes(saved) ? saved : settings.default, lang: lang(), seed: 7,
  });
  logReactions(pip);
  if (localStorage.getItem("pip-met")) pip.setMood("listening"); else pip.sleep();
  // The GI already open (the page may have rendered it before Pip loaded): its growth, quietly.
  if (options.active) {
    const state = await fetch("/api/state").then((r) => r.json()).catch(() => null);
    if (state) pip.setStage(state.companion.stage, { celebrate: false });
  }

  const pick = document.getElementById("voicePick");
  if (pick && options.voices) {
    voicePicker(pick, options.voices, pip);
    pick.hidden = false;
  }
  const kindPick = document.getElementById("kindPick");
  if (kindPick) {
    for (const k of settings.kinds) kindPick.append(new Option(k, k));
    kindPick.value = pip.kind;
    kindPick.hidden = false;
    kindPick.onchange = (e) => { localStorage.setItem(KIND_KEY, e.target.value); pip.setKind(e.target.value); };
  }

  // Awareness: the pupils follow the pointer (the companion listens itself) and watch the chat
  // box while the child types; starting to type wakes a sleeping Pip.
  const sayBox = document.getElementById("say");
  if (sayBox) sayBox.addEventListener("input", (e) => { pip.setLang(lang()); pip.typing(sayBox, e.data || ""); });

  window.pipEngine = {
    pip,
    show(p) {
      pip.busy = p.mood === "thinking";
      pip.show(p);
    },
    // A new or loaded GI changes the stage quietly; a turn that grows it celebrates.
    grow(growth, celebrate = false) { if (growth) pip.setStage(growth.stage, { celebrate }); },
    retaught() { pip.retaught(); },
    // The child's reaction buttons, on or off for this session.
    childReactions(on) { pip.setChildReactions(on); },
    say(text, l, silent) { pip.setLang(l); return pip.say(text, l, { silent }); },
    // The /tts voice setting for a language, or null when Pip uses the browser's voice.
    ttsVoice(l) { return pip.speaker.voices[l] || null; },
    stop() { pip.stopSpeaking(); },
  };
  window.pipReady = true;
  setInterval(() => { window.pipFps = pip.fps; }, 500);
} catch (e) {
  console.warn("Pip's companion did not load; replies use the browser's speech.", e);
  holder.hidden = true;
}
