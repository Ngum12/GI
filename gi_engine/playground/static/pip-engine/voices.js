// Pip's voice picker, shared by /pip-lab and the playground: the young-learner /tts settings
// (four per language, from /api/options) and the browser's own speech. One choice is kept per
// language in localStorage, so both pages speak with the same setting. Each character keeps its
// own choice (Pip: "pip-voice-en"; a character pack: "<id>-voice-en", first its pack's voice).

let prefix = "pip", defaults = {};
const KEY = (lang) => `${prefix}-voice-${lang}`;
const BROWSER = "browser";
const LANG_NAMES = { en: "English", fr: "Français" };

// The stored setting id for a language, the first setting if none, or null for browser speech.
export function chosenVoice(voices, lang) {
  const list = voices[lang] || [];
  const saved = localStorage.getItem(KEY(lang));
  if (saved === BROWSER) return null;
  return (list.find((v) => v.id === saved) || list.find((v) => v.id === defaults[lang]) || list[0] || {}).id || null;
}

// Fill `select` and keep `pip` speaking with the choice. onPick(lang) runs after a change.
// character: { id, defaultVoices } for a character pack (omit for Pip).
export function voicePicker(select, voices, pip, onPick = () => {}, character = null) {
  prefix = character && character.id !== "pip" ? character.id : "pip";
  defaults = character?.defaultVoices || {};
  select.textContent = "";
  for (const [lang, list] of Object.entries(voices)) {
    const group = document.createElement("optgroup");
    group.label = LANG_NAMES[lang] || lang;
    for (const v of list) group.append(new Option(v.label, `${lang}:${v.id}`));
    select.append(group);
  }
  select.append(new Option("Browser speech (fallback)", BROWSER));
  for (const lang of Object.keys(voices)) pip.setVoice(lang, chosenVoice(voices, lang));
  const show = (lang) => {
    const id = chosenVoice(voices, lang);
    select.value = id ? `${lang}:${id}` : BROWSER;
  };
  show(Object.keys(voices)[0] || "en");
  select.onchange = () => {
    if (select.value === BROWSER) {
      for (const lang of Object.keys(voices)) { localStorage.setItem(KEY(lang), BROWSER); pip.setVoice(lang, null); }
      onPick(null);
      return;
    }
    const [lang, id] = select.value.split(":");
    localStorage.setItem(KEY(lang), id);
    pip.setVoice(lang, id);
    onPick(lang);
  };
  return { show };
}
