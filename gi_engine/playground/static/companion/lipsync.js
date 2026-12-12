// Lip sync. A viseme track is a list of { time (ms from the start of speech), viseme }.
// With Pip's own voice (/tts, Kokoro on this machine) the server sends the track, timed by the
// model's phoneme durations, and fromPhonemes() takes it. With the browser's speech (fallback)
// the track is made from the text with simple English and French letter rules, timed by the
// browser's word boundaries.

// "closed" is the resting mouth between words; "rest" (full lips) is not used for gaps.

// Letter rules: longest match first. [pattern, viseme or null (silent), weight].
const RULES = {
  en: [
    ["tion", ["I", "U", "I"]], ["ough", ["O"]], ["igh", ["A"]], ["th", ["TH"]], ["sh", ["E"]], ["ch", ["E"]],
    ["ph", ["FV"]], ["wh", ["U"]], ["qu", ["I", "U"]], ["ck", ["I"]], ["ng", ["I"]],
    ["ee", ["E"]], ["ea", ["E"]], ["oo", ["U"]], ["ou", ["A", "U"]], ["ow", ["O"]], ["oa", ["O"]],
    ["oi", ["O", "I"]], ["oy", ["O", "I"]], ["ai", ["E"]], ["ay", ["E"]], ["au", ["O"]], ["aw", ["O"]],
    ["a", ["A"]], ["e", ["E"]], ["i", ["I"]], ["o", ["O"]], ["u", ["U"]], ["y", ["I"]],
    ["m", ["MBP"]], ["b", ["MBP"]], ["p", ["MBP"]], ["f", ["FV"]], ["v", ["FV"]], ["l", ["L"]],
    ["w", ["U"]], ["r", ["U"]], ["j", ["E"]],
  ],
  fr: [
    ["eaux", ["O"]], ["eau", ["O"]], ["ain", ["E"]], ["ein", ["E"]], ["oin", ["U", "E"]],
    ["ou", ["U"]], ["où", ["U"]], ["oi", ["U", "A"]], ["au", ["O"]], ["ai", ["E"]], ["ei", ["E"]],
    ["eu", ["U"]], ["œu", ["U"]], ["an", ["A"]], ["am", ["A"]], ["en", ["A"]], ["em", ["A"]],
    ["on", ["O"]], ["om", ["O"]], ["in", ["E"]], ["im", ["E"]], ["un", ["E"]],
    ["ch", ["E"]], ["gn", ["I"]], ["qu", ["I"]], ["ph", ["FV"]], ["th", ["I"]],
    ["a", ["A"]], ["à", ["A"]], ["â", ["A"]], ["e", ["E"]], ["é", ["E"]], ["è", ["E"]], ["ê", ["E"]],
    ["i", ["I"]], ["î", ["I"]], ["y", ["I"]], ["o", ["O"]], ["ô", ["O"]], ["u", ["U"]], ["û", ["U"]],
    ["m", ["MBP"]], ["b", ["MBP"]], ["p", ["MBP"]], ["f", ["FV"]], ["v", ["FV"]], ["l", ["L"]],
    ["w", ["U"]], ["r", ["I"]], ["j", ["E"]],
  ],
};
const WEIGHT = { A: 1.15, E: 0.9, I: 0.75, O: 1.1, U: 0.95, MBP: 0.4, FV: 0.7, TH: 0.7, L: 0.6, rest: 0.6 };
const CONSONANT = "I";  // t d n s z k g c h x: teeth almost closed

// Silent letters at the end of a word.
function trimSilent(word, lang) {
  if (lang === "fr") {
    if (/(er|ez)$/.test(word)) return word.slice(0, -2) + "é";
    word = word.replace(/ent$/, "e").replace(/[stdxzp]$/, "");
    if (word.length > 2) word = word.replace(/e$/, "");
    return word;
  }
  if (word.length > 3 && /[^aeiou]e$/.test(word)) return word.slice(0, -1);
  return word;
}

// One word -> [[viseme, weight], ...].
export function wordVisemes(word, lang = "en") {
  const rules = RULES[lang] || RULES.en;
  let w = trimSilent(word.toLowerCase().replace(/[^a-zà-ÿœ']/g, ""), lang).replace(/'/g, "");
  const out = [];
  let i = 0;
  while (i < w.length) {
    let hit = null;
    for (const [pat, vis] of rules) if (w.startsWith(pat, i)) { hit = [pat, vis]; break; }
    const vis = hit ? hit[1] : [CONSONANT];
    for (const v of vis) {
      if (out.length && out[out.length - 1][0] === v) out[out.length - 1][1] += WEIGHT[v] * 0.5;
      else out.push([v, WEIGHT[v] ?? 0.6]);
    }
    i += hit ? hit[0].length : 1;
  }
  return out;
}

// Words with their character offsets, as speechSynthesis boundary events report them.
export function words(text) {
  const out = [];
  const re = /[\p{L}\p{N}'’]+/gu;
  let m;
  while ((m = re.exec(text))) out.push({ start: m.index, text: m[0] });
  return out;
}

// Spread a word's visemes over `ms` starting at `at`, then close the lips until the next word.
export function scheduleWord(track, word, lang, at, ms) {
  const vis = wordVisemes(word, lang);
  const total = vis.reduce((s, v) => s + v[1], 0) || 1;
  let t = at;
  for (const [v, w] of vis) { track.push({ time: t, viseme: v }); t += (ms * 0.88 * w) / total; }
  track.push({ time: at + ms * 0.9, viseme: "closed" });
}

// The duration of a word at a speech rate (rate 1: about 13 characters a second).
export const wordMs = (word, rate = 1) => (90 + 62 * word.length) / rate;

// A whole-text estimate, for voices that send no word boundaries.
export function estimateTrack(text, lang, rate = 1) {
  const track = [{ time: 0, viseme: "closed" }];
  let t = 120;
  for (const w of words(text)) {
    const ms = wordMs(w.text, rate);
    scheduleWord(track, w.text, lang, t, ms);
    t += ms + 40 / rate;
    if (/[.,;:!?]/.test(text.slice(w.start + w.text.length, w.start + w.text.length + 2))) t += 260 / rate;
  }
  track.push({ time: t, viseme: null });
  return track;
}

// Timed phonemes ({ time ms, phoneme }) or a server viseme track ({ time ms, viseme }) -> a
// viseme track that ends in silence (null).
const PHONEME = {
  p: "MBP", b: "MBP", m: "MBP", f: "FV", v: "FV", "θ": "TH", "ð": "TH", l: "L",
  a: "A", "ɑ": "A", "æ": "A", "ʌ": "A", "ã": "A", e: "E", "ɛ": "E", "ɛ̃": "E", "ə": "E", "œ": "E",
  i: "I", "ɪ": "I", j: "I", o: "O", "ɔ": "O", "ɔ̃": "O", u: "U", "ʊ": "U", w: "U", y: "U", "ø": "U",
  "ʃ": "E", "ʒ": "E", "tʃ": "E", "dʒ": "E", r: "I", "ʁ": "I", "ɹ": "U",
};
export function fromPhonemes(list) {
  const track = list.map(({ time, phoneme, viseme }) => ({
    time, viseme: viseme !== undefined ? viseme :
      phoneme === "_" || phoneme === " " ? "closed" : PHONEME[phoneme] || PHONEME[phoneme?.[0]] || CONSONANT,
  }));
  if (track.length) track.push({ time: track[track.length - 1].time + 120, viseme: null });
  return track;
}

// The viseme at a time (ms) in a sorted track; null when silent.
export function visemeAt(track, ms) {
  let v = null;
  for (let i = 0; i < track.length && track[i].time <= ms; i++) v = track[i].viseme;
  return v;
}

// A reply split into sentences for /tts; very short ones join the next (one request each).
export function sentences(text, min = 12) {
  const raw = (text || "").trim().match(/[^.!?…]+(?:[.!?…]+["»”)]*|$)/g) || [];
  const out = [];
  for (const s of raw.map((x) => x.trim()).filter(Boolean)) {
    if (out.length && out[out.length - 1].length < min) out[out.length - 1] += " " + s;
    else out.push(s);
  }
  return out;
}

// One AudioContext for the page; browsers start it suspended until the person interacts.
let audioCtx = null;
export function audioContext() {
  if (!audioCtx && typeof AudioContext !== "undefined") audioCtx = new AudioContext();
  if (audioCtx && audioCtx.state === "suspended") audioCtx.resume();
  return audioCtx;
}
if (typeof window !== "undefined") {
  for (const ev of ["pointerdown", "keydown"]) window.addEventListener(ev, () => audioContext(), { passive: true });
}

// Speaks a line with Pip's own voice (/tts) or, failing that, the browser's voice, and keeps
// a viseme track in step with it. `voices` maps a language to the chosen /tts setting id;
// with none, the browser speaks.
export class Speaker {
  constructor({ lang = "en", rate = 0.9, pitch = 1.3 } = {}) {
    this.lang = lang; this.rate = rate; this.pitch = pitch;
    this.track = []; this.start = 0; this.speaking = false; this.utterance = null;
    this.onWord = null; this.voices = {}; this.source = null; this.serial = 0; this.lastOpen = false;
    this.lastSource = "";  // "kokoro", "browser" or "mime": what spoke last
    // With localOnly, never use an online browser voice (it sends the words to its vendor):
    // without a local one, Pip mimes the line with the caption instead.
    this.localOnly = false;
    // The sentence playing now with Pip's own voice: its timed phonemes ({ time ms, ph }, stress
    // marks and word gaps included) and length, for the planned speech mouths (speech.js).
    this.phones = null; this.partMs = 0;
    // Decoded audio of short fixed lines (thinking sounds), fetched ahead so they start at once.
    this.kept = new Map();
  }

  _fetchPart(part, lang, voice) {
    const ctx = audioContext();
    return fetch("/tts", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text: part, lang, voice }),
    }).then(async (r) => {
      if (!r.ok) throw new Error(`/tts ${r.status}`);
      const data = await r.json();
      const bytes = Uint8Array.from(atob(data.audio), (c) => c.charCodeAt(0));
      return { buffer: await ctx.decodeAudioData(bytes.buffer), track: fromPhonemes(data.track), phones: data.phones || null };
    });
  }

  // Fetches and decodes a fixed line now, so speaking it later starts with no wait.
  prefetch(text, lang = this.lang, voice = this.voices[lang]) {
    const key = `${lang}|${voice}|${text}`;
    if (!audioContext() || !voice || this.kept.has(key)) return;
    const p = this._fetchPart(text, lang, voice);
    p.catch(() => this.kept.delete(key));
    this.kept.set(key, p);
  }

  // Milliseconds since the current sentence (or browser utterance) started.
  elapsed(now = performance.now()) { return now - this.start; }
  supported() { return typeof speechSynthesis !== "undefined"; }

  // Current viseme (null when not speaking). With /tts audio, each word start nods the head.
  viseme(now = performance.now()) {
    if (!this.speaking) return null;
    const v = visemeAt(this.track, now - this.start);
    if (this.source) {
      const open = v !== null && v !== "closed";
      if (open && !this.lastOpen && this.onWord) this.onWord("");
      this.lastOpen = open;
    }
    return v;
  }

  stop() {
    this.serial++;
    if (this.supported()) speechSynthesis.cancel();
    if (this.source) { try { this.source.stop(); } catch { /* already stopped */ } }
    this.speaking = false; this.track = []; this.utterance = null; this.source = null; this.phones = null;
  }

  // Pip's own voice: the server synthesises a sentence at a time and this plays each one
  // (following its viseme track) while the next is being made, so Pip starts talking after
  // one sentence's synthesis, not the whole reply's. Falls back to the browser's voice for
  // whatever is left if /tts or audio playback fails.
  async speakTTS(text, lang = this.lang, voice = this.voices[lang]) {
    this.stop();
    const serial = this.serial;
    const parts = sentences(text);
    const ctx = audioContext();
    const fetchPart = (part) => this.kept.get(`${lang}|${voice}|${part}`) || this._fetchPart(part, lang, voice);
    let i = 0;
    try {
      if (!ctx || !voice || !parts.length) throw new Error("no audio");
      let next = fetchPart(parts[0]);
      for (; i < parts.length; i++) {
        const cur = await next;
        if (serial !== this.serial) return;  // stopped or replaced while waiting
        if (i + 1 < parts.length) { next = fetchPart(parts[i + 1]); next.catch(() => {}); }
        await this._play(ctx, cur);
        if (serial !== this.serial) return;
      }
      this.speaking = false;
    } catch (e) {
      if (serial !== this.serial) return;
      console.warn("Pip's voice (/tts) failed; using the browser's voice.", e);
      return this.speak(parts.slice(i).join(" ") || text, lang);
    }
  }

  _play(ctx, { buffer, track, phones }) {
    const src = ctx.createBufferSource();
    src.buffer = buffer; src.connect(ctx.destination);
    this.track = track;
    this.phones = phones; this.partMs = buffer.duration * 1000;
    this.source = src; this.lastOpen = false; this.lastSource = "kokoro";
    return new Promise((done) => {
      src.onended = () => { if (this.source === src) { this.source = null; this.track = []; this.phones = null; } done(); };
      src.start();
      this.start = performance.now() + (ctx.outputLatency || 0) * 1000;
      this.speaking = true;
    });
  }

  // Lip sync with no audio (no voice available, or speaker off).
  mime(text, lang = this.lang) {
    this.stop(); this.lastSource = "mime";
    this.track = estimateTrack(text, lang, this.rate);
    this.start = performance.now(); this.speaking = true;
    const end = this.track[this.track.length - 1].time;
    return new Promise((done) => setTimeout(() => { this.speaking = false; done(); }, end));
  }

  speak(text, lang = this.lang) {
    if (!this.supported()) return this.mime(text, lang);
    this.stop(); this.lastSource = "browser";
    const u = new SpeechSynthesisUtterance(text);
    u.lang = lang === "fr" ? "fr-FR" : "en-US";
    // Local voices first: some browsers' online voices send the text to their vendor.
    const match = speechSynthesis.getVoices().filter((v) => v.lang.toLowerCase().startsWith(lang));
    const voice = match.find((v) => v.localService) || (this.localOnly ? null : match[0]);
    if (!voice && this.localOnly) return this.mime(text, lang);
    if (voice) u.voice = voice;
    u.rate = this.rate; u.pitch = this.pitch;
    const list = words(text);
    let boundaries = 0;
    this.utterance = u;
    return new Promise((done) => {
      u.onstart = () => {
        if (this.utterance !== u) return;
        this.start = performance.now(); this.speaking = true; this.track = [{ time: 0, viseme: "closed" }];
        // No boundaries within 400 ms: fall back to the whole-text estimate.
        setTimeout(() => {
          if (this.utterance === u && !boundaries) this.track = estimateTrack(text, lang, this.rate);
        }, 400);
      };
      u.onboundary = (ev) => {
        if (this.utterance !== u || ev.name === "sentence") return;
        boundaries++;
        const w = list.find((x) => x.start >= ev.charIndex) || list[list.length - 1];
        if (!w) return;
        const now = performance.now() - this.start;
        // Drop what was planned from now on; plan this word.
        this.track = this.track.filter((e) => e.time < now);
        scheduleWord(this.track, w.text, lang, now, wordMs(w.text, this.rate));
        if (this.onWord) this.onWord(w.text);
      };
      const end = () => { if (this.utterance === u) { this.speaking = false; this.utterance = null; } done(); };
      u.onend = end; u.onerror = end;
      speechSynthesis.speak(u);
    });
  }
}
