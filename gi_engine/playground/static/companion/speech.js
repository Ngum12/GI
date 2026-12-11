// Speech mouths: Kokoro's timed phonemes (misaki for English, espeak-ng IPA for French) -> 14
// speech mouths, planned once per sentence (the companion maps them to its 6 glowing shapes):
//   coarticulation: every shape starts LEAD ms before its sound and blends in over BLEND ms;
//   lips that close (MBP) or touch the teeth (FV) hold at least HOLD ms;
//   a word gap long enough shows "rest"; a long pause shows the expression's own mouth;
//   stress marks give events (a small eye dip) at the stressed vowel.
// The browser's speech (fallback) gives simpler visemes instead: VISEME_MOUTH maps them.

export const SPEECH_MOUTHS = ["rest", "MBP", "FV", "TH", "L", "A", "E", "I", "O", "UW", "CH", "KT", "R", "S"];
export const EMOTION = "emotion";  // placeholder: the expression's mouth (long pauses)

export const LEAD = 45;        // ms a shape starts before its sound
export const BLEND = 70;       // ms to blend into the next shape
export const HOLD = 70;        // ms MBP and FV stay at least
export const WORD_REST = 70;   // ms of word gap that shows "rest"
export const LONG_PAUSE = 300; // ms of pause that shows the expression's mouth

const HOLDS = new Set(["MBP", "FV"]);
const STRESS = { "ˈ": 1, "ˌ": 0.5 };
const MODIFIERS = new Set([..."ːˑ̩̯̃̊ʰʲ'"]);
const PAUSES = new Set([...",.;:!?—–-…\"()«»"]);

// One symbol -> one mouth, or two for misaki's diphthong capitals (A = eɪ, I = aɪ, O = oʊ,
// W = aʊ, Y = ɔɪ).
const MOUTH = {};
for (const [chars, m] of [
  ["pbm", "MBP"], ["fv", "FV"], ["θð", "TH"], ["lɫ", "L"],
  ["aɑæʌɐä", "A"], ["eɛəᵊœɜ", "E"], ["iɪɨj", "I"], ["oɔɒ", "O"], ["uʊwyøɥ", "UW"],
  ["ʃʒʧʤç", "CH"], ["tdnkgɡŋhxʔɾχ", "KT"], ["sz", "S"], ["ɹrʁɚɝ", "R"],
]) for (const c of chars) MOUTH[c] = m;
const DIPHTHONG = { A: ["E", "I"], I: ["A", "I"], O: ["O", "UW"], W: ["A", "UW"], Y: ["O", "I"] };

// The fallback's visemes (browser speech, mime) -> the 14 speech mouths.
export const VISEME_MOUTH = { closed: "rest", rest: "rest", MBP: "MBP", FV: "FV", TH: "TH", L: "L",
  A: "A", E: "E", I: "I", O: "O", U: "UW" };

// phones: [{ time ms, ph }] in order; endMs: the sentence's length.
// -> { keys: [{ t, m }], stress: [{ t, w }], pauses: [{ t0, t1 }] }, keys sorted, starting with rest.
export function planMouths(phones, endMs) {
  const keys = [{ t: 0, m: "rest" }], stress = [], pauses = [];
  let pendingStress = 0;
  const list = (phones || []).filter((x) => x && typeof x.ph === "string");
  const nextTime = (i) => (i + 1 < list.length ? list[i + 1].time : endMs);
  for (let i = 0; i < list.length; i++) {
    const { time, ph } = list[i];
    if (STRESS[ph]) { pendingStress = Math.max(pendingStress, STRESS[ph]); continue; }
    if (MODIFIERS.has(ph)) continue;
    const gap = nextTime(i) - time;
    if (ph === " " || PAUSES.has(ph)) {
      // Silence: a long one shows the expression's mouth, a word gap shows rest.
      let end = nextTime(i);
      for (let j = i + 1; j < list.length && (list[j].ph === " " || PAUSES.has(list[j].ph)); j++) end = nextTime(j);
      if (end - time >= LONG_PAUSE) { keys.push({ t: time, m: EMOTION }); pauses.push({ t0: time, t1: end }); }
      else if (gap >= WORD_REST || PAUSES.has(ph)) keys.push({ t: time, m: "rest" });
      continue;
    }
    const pair = DIPHTHONG[ph];
    const m = pair ? pair[0] : MOUTH[ph] || "KT";
    if (pendingStress && (pair || "AEIOUW".includes(m[0]))) {
      stress.push({ t: time, w: pendingStress });
      pendingStress = 0;
    }
    keys.push({ t: time, m });
    if (pair) keys.push({ t: time + gap / 2, m: pair[1] });
  }
  keys.push({ t: endMs, m: "rest" });
  return { keys: tidy(keys), stress, pauses };
}

// Merge repeats, keep MBP / FV for HOLD ms (pushing what follows), drop slivers.
function tidy(keys) {
  keys.sort((a, b) => a.t - b.t);
  const out = [];
  for (const k of keys) {
    const last = out[out.length - 1];
    if (last && last.m === k.m) continue;
    if (last && HOLDS.has(last.m) && k.t < last.t + HOLD) k.t = last.t + HOLD;
    if (last && k.t - last.t < 18 && !HOLDS.has(last.m) && out.length > 1) { last.m = k.m; continue; }
    out.push({ t: k.t, m: k.m });
  }
  return out;
}

// The blend at a time: from mouth `a` to mouth `b` by k (0..1). Shapes lead their sounds.
export function mouthAt(keys, ms, out = { a: "rest", b: "rest", k: 1 }) {
  const t = ms + LEAD;
  let i = 0;
  while (i + 1 < keys.length && keys[i + 1].t <= t) i++;
  const cur = keys[i], prev = keys[i - 1];
  out.b = cur.m;
  out.a = prev ? prev.m : cur.m;
  // Short sounds blend faster, so a quick shape still shows.
  const next = keys[i + 1];
  const span = next ? next.t - cur.t : BLEND;
  const blend = Math.max(25, Math.min(BLEND, span * 0.8));
  out.k = prev ? Math.min(1, Math.max(0, (t - cur.t) / blend)) : 1;
  return out;
}
