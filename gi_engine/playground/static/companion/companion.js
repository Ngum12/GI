// Pip, the companion: a real-looking object (a sprout in a pot, or a cloud) with a living glass
// screen face drawn in code. One renderer for every page (the playground and /companion).
//
// Everything about the art comes from design/pip-real/manifest.json (served checked by
// /api/companion): each image's glass panel; for the sprout stages the pot rim (rows above it
// are only the plant), the stem's pivot and the pot's edges; for the desk scene the spot Pip
// stands on, how wide the pot looks there (so Pip has a real object's size) and the side the
// light comes from. The image edges (feet, leaves) are measured from the pixels at load. Moods, the stage thresholds and the speech-mouth map come from the server
// too (gi_engine/playground/config.py).
//
// Life: blinks (sometimes double), saccades, eased pupils that follow the pointer and the
// child's typing, a swaying plant (or a floating cloud), hops and sparkles when energetic.
// Light reactions (reactions.js): small glowing symbols rising out of the screen, and the child's
// reaction buttons under Pip.
// Lip sync: Kokoro's timed phonemes -> the speech planner's 14 mouths (speech.js, with
// coarticulation) -> 6 glowing mouth shapes, interpolated. Reduced motion keeps blinks, lip sync
// and moods, and drops hops, sway, floating and wobbles.

import { Speaker } from "./lipsync.js";
import { planMouths, mouthAt, VISEME_MOUTH, EMOTION } from "./speech.js";
import { Reactions, childButtons, flightSymbol } from "./reactions.js";

// ---- constants ------------------------------------------------------------------------------
const GLOW = "#FFF3DC";                 // the screen's warm soft-white light
const GLOW_RGB = "255,243,220";
const PUPIL = "#24190f";                // darker pupils and the open mouth's inside
const SHADOW_RGB = "62,48,34";
const PANEL_RADIUS = 0.2;               // the glass corners, of the panel's short side
const BLOOM = 0.045;
const BLOOM_DOWN = 4;                   // the bloom is blurred at this fraction of the screen's resolution
const HAZE_ALPHA = 140;                 // pot pixels fainter than this are the art's own shadow
const FILL = 1 / 3;                     // the object (as it is now) is about this much of the stage's height
const MAX_WIDE = 0.6;                   // ... but never wider than this, of the stage's width
const TOP_ROOM = 0.06;                  // ... and its top (the plant, the cloud's arc) stays this far inside
const GROUND = 0.84;                    // where the standing spot sits, from the stage's top (if the scene allows)
const CLOUD_WIDTH = 1.25;               // the cloud's width, of the sprout pot's width on the desk
const CLOUD_GAP = 0.16;                 // the cloud floats this far above the desk, of its height
const CAMERA_EASE = 0.45;               // s
const FADE = 1.2;                       // s: stage cross-fade
const HOP = { dur: 0.5, height: 0.06 }; // of the object's height
const SWAY_DEG = 1.5, SWAY_PERIOD = 5.5;
const SHIVER_DEG = 2.4, SHIVER_DUR = 0.9;
const DROOP_DEG = 4, DROOP_SQUASH = 0.03, DESATURATE = 0.6, FORGET_MAX = 8;
const FLOAT_PX = 5, FLOAT_PERIOD = 4.2;  // the cloud, in screen pixels
const WOBBLE_DEG = 2, WOBBLE_DUR = 0.6;
const BLINK = 0.13, BLINK_GAP = [2.2, 6], DOUBLE_BLINK = 0.18;
const SACCADE_GAP = [0.5, 2.2], SACCADE = 0.14;
const POINTER_FRESH = 3.2, TYPING_HOLD = 1.4, SLEEP_AFTER = 150;
const MOOD_EASE = 0.16, MOUTH_EASE_TALK = 0.028, MOUTH_EASE = 0.12, LOOK_EASE = 0.09;
const MIN_TARGET = 200;                 // px: the object is always at least this big to touch
const BREATH_PERIOD = 4.5;              // s: the asleep screen's slow glow
const SPARKS = 7, SPARK_LIFE = 1.3;
const HOLD = { happy: 3, celebrating: 3.5, confused: 3.2, forgetting: 4.5, waking: 1.1, laughing: 1.6, amazed: 1.6 };
const CHILD_FACE_HOLD = 1.5;            // s: Pip's brief face answering a child's reaction
const VOICE_ON = 0.18, VOICE_OFF = 0.11; // mic level: a voice starts above ON, ends below OFF (room noise stays under)
const VOICE_HOLD = 0.3;                 // s: a voice stays detected through short gaps
const ARC_COLOURS = ["255,226,160", "255,208,178", "255,196,214", "226,206,255", "198,222,255", "196,240,222"];

// Mouth shapes: w (of the panel's width), open and smile (of its height), round, press, wavy,
// dx (offset, of its width). The 6 speech shapes, then the moods' own mouths.
const SHAPES = {
  closed: { w: 0.2, open: 0, smile: 0.1 },
  pressed: { w: 0.17, open: 0, smile: -0.01, press: 1 },
  small: { w: 0.16, open: 0.09 },
  open: { w: 0.25, open: 0.3, smile: 0.04 },
  round: { w: 0.12, open: 0.2, round: 1 },
  smile: { w: 0.29, open: 0.08, smile: 0.26 },
};
const MOUTHS = {
  rest: { w: 0.2, open: 0, smile: 0.16 },
  grin: { w: 0.33, open: 0.1, smile: 0.42 },
  cheer: { w: 0.34, open: 0.18, smile: 0.34 },
  laugh: { w: 0.32, open: 0.24, smile: 0.36 },
  oh: { w: 0.1, open: 0.12, round: 1 },
  wavy: { w: 0.26, open: 0, wavy: 1 },
  sheepish: { w: 0.16, open: 0, smile: 0.22, dx: 0.07 },
};
const MOUTH_KEYS = ["w", "open", "smile", "round", "press", "wavy", "dx"];

// Screen moods. Never an angry face. eye: [left, right] size; sleep / arc: closed curves or
// happy upward arcs; look: a fixed gaze (null follows the child); mouth: null hides it.
const MOOD = {
  asleep: { sleep: 1, power: 0.55, look: [0, 0.1], mouth: null },
  waking: { eye: [1.05, 1.05], mouth: MOUTHS.oh },
  listening: { eye: [1.13, 1.13], mouth: MOUTHS.rest },
  thinking: { look: [0.2, -0.8], drift: 1, dots: 1, mouth: null },
  talking: { mouth: MOUTHS.rest },
  happy: { arc: 1, sparkle: 1, mouth: MOUTHS.grin },
  confused: { eye: [1.06, 0.72], mouth: MOUTHS.wavy },
  forgetting: { fuzzy: 1, look: [-0.35, 0.4], mouth: MOUTHS.sheepish },
  celebrating: { arc: 1, sparkle: 1, mouth: MOUTHS.cheer },
  laughing: { squint: 1, mouth: MOUTHS.laugh },
  amazed: { eye: [1.42, 1.42], mouth: MOUTHS.oh },
};
const MOOD_DEFAULT = { eye: [1, 1], sleep: 0, arc: 0, squint: 0, power: 1, look: null, drift: 0, dots: 0, fuzzy: 0, sparkle: 0 };

// ---- helpers --------------------------------------------------------------------------------
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
const ease = (dt, tau) => 1 - Math.exp(-dt / tau);
const smooth = (k) => k * k * (3 - 2 * k);
const D = Math.PI / 180;

function rng(seed) {  // mulberry32: a seeded random source
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

// Loaded and decoded before the first frame. decode() can reject when the browser is busy
// even though the image loaded, so its failure alone is not an error.
async function loadImage(url) {
  const img = new Image();
  const loaded = new Promise((ok, fail) => {
    img.onload = ok;
    img.onerror = () => fail(new Error(`could not load ${url}`));
  });
  img.src = url;
  await loaded;
  try { await img.decode(); } catch { /* loaded: it draws anyway */ }
  return img;
}

function canvasOf(w, h) {
  const c = document.createElement("canvas");
  c.width = Math.max(1, Math.round(w)); c.height = Math.max(1, Math.round(h));
  return c;
}

// Opaque bounds (alpha > half) of an image: [x0, y0, x1, y1].
function measure(img) {
  const c = canvasOf(img.naturalWidth, img.naturalHeight);
  const g = c.getContext("2d", { willReadFrequently: true });
  g.drawImage(img, 0, 0);
  const { data, width, height } = g.getImageData(0, 0, c.width, c.height);
  let x0 = width, x1 = -1, top = height, bottom = -1;
  for (let y = 0; y < height; y++) {
    const row = y * width * 4;
    for (let x = 0; x < width; x++) {
      if (data[row + x * 4 + 3] > 128) {
        if (x < x0) x0 = x;
        if (x > x1) x1 = x;
        if (y < top) top = y;
        bottom = y;
      }
    }
  }
  return [x0, top, x1 + 1, bottom + 1];
}

// One image ready to draw: for a sprout stage the plant and pot layers (split at rim_y) and a
// faded plant for forgetting; the glass panel's own pixels (its reflection, drawn back over the
// face); the measured edges.
async function prepare(url, spec, isSprout) {
  const img = await loadImage(url);
  const [W, H] = [img.naturalWidth, img.naturalHeight];
  // The manifest's pixels are the image's: scale if a replacement drops in at another size.
  const k = W / spec.size[0];
  const P = spec.panel.map((v) => v * k);
  const out = { img, W, H, k, panel: P };
  const glass = canvasOf(P[2], P[3]);
  glass.getContext("2d").drawImage(img, P[0], P[1], P[2], P[3], 0, 0, P[2], P[3]);
  out.glass = glass;
  if (isSprout) {
    const rim = spec.rim_y * k;
    out.rim = rim;
    out.pivot = spec.plant_pivot.map((v) => v * k);
    out.potX = spec.pot_x.map((v) => v * k);
    out.box = measure(img);
    const plant = canvasOf(W, rim);
    plant.getContext("2d").drawImage(img, 0, 0, W, rim, 0, 0, W, rim);
    const faded = canvasOf(W, rim);
    const fg = faded.getContext("2d");
    fg.filter = "saturate(0.35) brightness(0.93)";
    fg.drawImage(plant, 0, 0);
    const pot = canvasOf(W, H - rim);
    const pg = pot.getContext("2d", { willReadFrequently: true });
    pg.drawImage(img, 0, rim, W, H - rim, 0, 0, W, H - rim);
    clearHaze(pg, pot.width, pot.height);
    Object.assign(out, { plant, faded, pot });
  } else {
    out.box = measure(img);
  }
  return out;
}

// A soft elliptical shadow on the desk: centre, half-width, flatness (height / width), alpha.
function shadow(g, x, y, rx, flat, alpha) {
  g.save();
  g.translate(x, y); g.scale(1, flat);
  const grad = g.createRadialGradient(0, 0, 0, 0, 0, rx);
  grad.addColorStop(0, `rgba(${SHADOW_RGB},${alpha})`);
  grad.addColorStop(0.55, `rgba(${SHADOW_RGB},${alpha * 0.45})`);
  grad.addColorStop(1, `rgba(${SHADOW_RGB},0)`);
  g.fillStyle = grad;
  g.beginPath(); g.arc(0, 0, rx, 0, Math.PI * 2); g.fill();
  g.restore();
}

// ---- the companion --------------------------------------------------------------------------
export class Companion {
  // container: an element with a size; the canvas fills it. settings: /api/companion.
  // cues: the locale cues (wake / tap lines, touch_hint), from /api/options.
  static async create(container, { settings = null, cues = {}, kind = null, lang = "en", seed = 7, stage = 1 } = {}) {
    settings = settings || (await (await fetch("/api/companion")).json());
    const c = new Companion(container, settings, cues, seed);
    c.lang = lang;
    await Promise.all([c._loadScenes(), c._preload(kind || settings.default)]);
    await c._load(kind || settings.default, stage);
    c.buttons = childButtons(container, settings.reactions.child, cues.reactions?.[lang], (n, b) => c.childReaction(n, b));
    c.setChildReactions(settings.reactions.child_default);
    c._start();
    // The other companion loads in the background, so a switch is instant.
    const other = settings.kinds.find((x) => x !== c.kind);
    if (other) c._preload(other).catch(() => {});
    return c;
  }

  constructor(container, settings, cues, seed) {
    this.container = container;
    this.settings = settings;
    this.cues = cues;
    this.random = rng(seed);
    this.mouthFor = settings.mouth_for_viseme;
    this.reactions = new Reactions(settings.reactions, this.random);
    this.reactions.onLog = (r) => this._log(r);
    this.onReaction = null;   // (record) => void: the page logs every reaction (research data)
    this.childOn = false; this.pageTurn = 0; this.zz = { next: 0, count: 0 };
    this.speaker = new Speaker();
    this.speaker.onWord = () => { this.nod = Math.max(this.nod, 0.5); };
    this.art = {};        // kind -> prepared images
    this.kind = null;
    this.stage = 1; this.prevStage = 1; this.fadeT = FADE;
    this.lang = "en";
    this.busy = false;    // the page is waiting for a reply: taps get a look, not a line
    this.t = 0;
    this.reduced = typeof matchMedia !== "undefined" && matchMedia("(prefers-reduced-motion: reduce)").matches;
    // Mood: what the screen shows; base: what it returns to after a held mood.
    this.base = "listening"; this.mood = "asleep"; this.moodUntil = Infinity;
    this.F = this._target("asleep");     // the face, eased toward the mood each frame
    this.F.mouth = { ...MOUTHS.rest }; this.F.mouthA = 0;
    this.look = [0, 0]; this.lookGoal = [0, 0]; this.saccade = [0, 0]; this.nextSaccade = 0;
    this.blinkAt = 1.5; this.blinkT = -1; this.blinkQueue = [];
    this.pointerAt = -99; this.pointerPt = null;
    this.typingUntil = -1; this.typingTarget = null; this.words = 0;
    this.lastActive = 0; this.nod = 0;
    this.hopT = -1; this.hopH = 0; this.shiverT = -1; this.wobbleT = -1;
    this.droop = 0; this.droopGoal = 0; this.droopUntil = 0;
    this.sparks = []; this.level = null; this.levelShown = 0; this.voiced = false; this.voicedAt = -99;
    this.fuzzT = 0; this.wakeSteps = [];
    this.fps = { fps: 0, worstMs: 0 }; this._frames = []; this._plan = null; this._phones = null;
    this._mouthOut = { a: "rest", b: "rest", k: 1 };

    // The desk scene has its own layer, repainted only when the camera moves.
    this.back = document.createElement("canvas");
    this.back.setAttribute("aria-hidden", "true");
    this.back.style.cssText = "position:absolute;inset:0;width:100%;height:100%;display:block;";
    this.backView = null;
    this.canvas = document.createElement("canvas");
    this.canvas.setAttribute("role", "img");
    this.canvas.setAttribute("aria-label", "Pip");
    this.canvas.style.cssText = "position:absolute;inset:0;width:100%;height:100%;display:block;touch-action:manipulation;";
    this.hint = document.createElement("div");
    this.hint.className = "pip-hint";
    this.hint.innerHTML = '<svg viewBox="0 0 24 24" width="30" height="30" aria-hidden="true"><path fill="currentColor" d="M9 11.2V4.5a1.5 1.5 0 0 1 3 0v5.3l.6-.1a1.5 1.5 0 0 1 1.9 1.2l.1.3a1.5 1.5 0 0 1 2.3.7 1.5 1.5 0 0 1 2.2 1.3v4.2c0 2.9-2.3 5.6-5.6 5.6h-1.6c-1.7 0-3.3-.8-4.3-2.2L4 15.5a1.5 1.5 0 0 1 2.3-1.9L9 16z"/></svg><span></span>';
    this.hint.hidden = true;
    if (!document.getElementById("pip-hint-style")) {
      const st = document.createElement("style");
      st.id = "pip-hint-style";
      st.textContent = `.pip-hint{position:absolute;left:50%;bottom:2%;transform:translateX(-50%);display:flex;align-items:center;gap:8px;
        padding:8px 16px;border-radius:999px;background:rgba(255,255,255,.85);color:#5b4632;font:600 clamp(13px,4.5cqw,20px)/1.2 system-ui,sans-serif;white-space:nowrap;
        box-shadow:0 2px 10px rgba(80,60,40,.12);pointer-events:none;animation:pip-hint 1.8s ease-in-out infinite}
        .pip-hint[hidden]{display:none}
        @keyframes pip-hint{0%,100%{opacity:.65;transform:translateX(-50%) scale(1)}50%{opacity:1;transform:translateX(-50%) scale(1.06)}}
        @media (prefers-reduced-motion: reduce){.pip-hint{animation:none;opacity:.9}}`;
      document.head.append(st);
    }
    if (getComputedStyle(container).position === "static") container.style.position = "relative";
    container.style.containerType = "inline-size";  // the hint sizes its text to the stage
    container.append(this.back, this.canvas, this.hint);
    this.ctx = this.canvas.getContext("2d");
  }

  // ---- loading and layout -------------------------------------------------------------------
  // One load per kind, shared by everyone who asks while it runs.
  _preload(kind) {
    this.loading = this.loading || {};
    if (!this.loading[kind]) {
      const specs = this.settings.art[kind];
      const names = kind === "sprout"
        ? Array.from({ length: this.settings.stages }, (_, i) => `stage_${i + 1}.png`)
        : Object.keys(specs).slice(0, 1);
      this.loading[kind] = Promise.all(names.map((name) =>
        prepare(`/companion-art/${kind}/${encodeURIComponent(name)}`, specs[name], kind === "sprout")))
        .then((list) => (this.art[kind] = list))
        .catch((e) => { delete this.loading[kind]; throw e; });
    }
    return this.loading[kind];
  }

  // The desk scenes (landscape and portrait), all loaded up front so a rotation is instant:
  // drawn under Pip; each one's standing spot and pot width come from the manifest (in its own
  // pixels, scaled if a replacement drops in at another size).
  async _loadScenes() {
    this.scenes = await Promise.all(this.settings.art.scenes.map(async (spec) => {
      const img = await loadImage(`/companion-art/scene/${encodeURIComponent(spec.name)}`);
      const k = img.naturalWidth / spec.size[0];
      return {
        name: spec.name, img, W: img.naturalWidth, H: img.naturalHeight,
        stand: spec.stand.map((v) => v * k), potW: spec.pot_width * k,
        away: spec.light_from === "left" ? 1 : -1,  // the side shadows fall to
      };
    }));
    this.scene = this.scenes[0];
  }

  // The scene whose shape best fits the stage (as gi_engine/playground/companion.scene_for).
  _pickScene() {
    const misfit = (sc) => Math.abs(Math.log((sc.W / sc.H) / (this.w / this.h)));
    const best = this.scenes.reduce((a, b) => (misfit(b) < misfit(a) ? b : a));
    if (best !== this.scene) { this.scene = best; this.backView = null; this._fitNow = true; }
  }

  async _load(kind, stage) {
    await this._preload(kind);
    this.kind = kind;
    this.stage = this.prevStage = clamp(stage, 1, this.settings.stages);
    this.fadeT = FADE;
    this._resize();
  }

  async setKind(kind) {
    if (kind === this.kind || !this.settings.kinds.includes(kind)) return;
    await this._preload(kind);
    this.kind = kind;
    this.fadeT = FADE;
    this._fitNow = true;
  }

  _image(stage = this.stage) {
    const list = this.art[this.kind];
    return this.kind === "sprout" ? list[stage - 1] : list[0];
  }

  _resize() {
    const r = this.container.getBoundingClientRect();
    this.dpr = Math.min(2, window.devicePixelRatio || 1);
    this.w = Math.max(1, r.width); this.h = Math.max(1, r.height);
    this.canvas.width = this.back.width = Math.round(this.w * this.dpr);
    this.canvas.height = this.back.height = Math.round(this.h * this.dpr);
    this.backView = null;
    if (this.scenes) this._pickScene();
    this._fitNow = true;
  }

  // Image pixels -> scene pixels: the sprout's pot is as wide as the scene says a pot looks on
  // the desk (all stages share stage 1's frame); the cloud is a little wider than that pot.
  _q(a = this._image()) {
    if (this.kind === "sprout") return this.scene.potW / this._potSpan();
    return (this.scene.potW * CLOUD_WIDTH) / (a.box[2] - a.box[0]);
  }

  _potSpan() {
    const [x0, x1] = this.art.sprout[0].potX;
    return x1 - x0;
  }

  // The camera: the scene covers the stage, zoomed in just enough that the tallest stage (or the
  // cloud with room for its arc) fills FILL of the stage's height without growing wider than
  // MAX_WIDE of it, the standing spot near the middle at GROUND when the scene's edges allow.
  _fitGoal() {
    const sc = this.scene;
    const a = this._image(), q = this._q(a), cloud = this.kind === "cloud";
    const [x0, y0, x1, y1] = a.box;
    const body = (y1 - y0) * q * (cloud ? 1 + CLOUD_GAP : 1);       // the object as it is now
    const tall = (y1 - y0) * q * (cloud ? 1.42 + CLOUD_GAP : 1.05);  // with room for the arc / sway
    const wide = (x1 - x0) * q * (cloud ? 1.45 : 1);  // the cloud's arc is wider
    // With the child's buttons on, Pip stands above their row.
    const row = this.childOn && this.buttons ? (this.buttons.offsetHeight + this.h * 0.06) / this.h : 0;
    const ground = Math.min(GROUND, 1 - row - 0.03);
    // About a third of the stage's height; never so big that its top leaves the stage or it
    // grows too wide; never smaller than its real size on the desk (the scene covering the stage).
    const zoom = Math.min((FILL * this.h) / body, ((ground - TOP_ROOM) * this.h) / tall, (MAX_WIDE * this.w) / wide);
    const S = Math.max(this.w / sc.W, this.h / sc.H, zoom);
    const ox = clamp(this.w / 2 - sc.stand[0] * S, this.w - sc.W * S, 0);
    const oy = clamp(this.h * ground - sc.stand[1] * S, this.h - sc.H * S, 0);
    return { S, ox, oy };
  }

  // ---- public: what the page tells Pip ------------------------------------------------------
  setStage(n, { celebrate = true } = {}) {
    n = clamp(Math.round(n) || 1, 1, this.settings.stages);
    if (n === this.stage) return;
    const grew = n > this.stage;
    this.prevStage = this.stage; this.stage = n; this.fadeT = 0;
    if (celebrate && grew) {
      this.hop(1);
      this.sparkle();
      this.setMood("happy");
    }
  }

  // A turn's mood from the server ({ mood, energy, pose }).
  show(p) {
    if (!p) return;
    this.poke();
    if (this.mood === "asleep") this._wakeQuiet();
    const high = p.energy === "high";
    if (p.mood === "forgetting") this.forgot();
    if (p.turn) this.reactions.gate.newTurn(`${p.turn.session_id}:${p.turn.turn}`);
    this.setMood(p.mood, { energy: high ? 1 : 0.4 });
    if (p.reaction) this.reactions.want(p.reaction.name, "turn", this.t);
  }

  // A reaction from the page itself (a team button): a turn of its own.
  react(name) {
    this.reactions.gate.newTurn(`page:${++this.pageTurn}`);
    this.reactions.want(name, "turn", this.t);
  }

  // The child's reaction buttons under Pip: on or off for this session.
  setChildReactions(on) {
    this.childOn = !!on;
    this._buttonsShown();
  }

  _buttonsShown() { if (this.buttons) this.buttons.hidden = !this.childOn || this.mood === "asleep"; }

  // A child's reaction button: its symbol flies to Pip's screen, Pip answers with a brief face
  // and one small light reaction. One per CHILD_GAP: presses in between are ignored.
  childReaction(name, button) {
    const rules = this.settings.reactions;
    if (!this.childOn || this.mood === "asleep" || !rules.child.includes(name)) return false;
    if (!this.reactions.gate.child(this.t)) return false;
    this.poke();
    this._log({ who: "child", name, kind: "child", shown: true, reason: null });
    const b = button.getBoundingClientRect(), r = this.canvas.getBoundingClientRect();
    const to = () => (this._panelScreen ? [this._panelScreen.x, this._panelScreen.y] : [this.w / 2, this.h / 2]);
    this.reactions.fly(flightSymbol(name), b.left + b.width / 2 - r.left, b.top + b.height / 2 - r.top, to, this.reduced, () => {
      this._blinkNow();
      this.setMood(rules.child_face[name], { hold: CHILD_FACE_HOLD, energy: 0.5 });
      this.reactions.want(rules.child_answer[name], "answer", this.t);
    });
    return true;
  }

  // The language of Pip's lines and of the buttons' labels.
  setLang(lang) {
    this.lang = lang;
    for (const b of this.buttons?.children || []) {
      b.setAttribute("aria-label", this.cues.reactions?.[lang]?.[b.dataset.name] || b.dataset.name);
    }
  }

  _log(record) {
    this.onReaction?.({ ...record, turn: this.reactions.gate.turn });
  }

  setMood(name, { energy = 0.5, hold = null } = {}) {
    if (!MOOD[name]) return;
    const prev = this.mood;
    this.mood = name;
    this.moodUntil = name === this.base || name === "asleep" || name === "thinking" || name === "listening"
      ? Infinity : this.t + (hold ?? HOLD[name] ?? 3);
    if (name === "celebrating") { this.hop(energy); this.shiverT = 0; this.sparkle(); }
    if (name === "happy" && energy > 0.8) this.hop(0.7);
    if (name === "confused" && energy > 0.8) this.wobbleT = 0;
    if (name === "forgetting") this.fuzzT = 0;
    if (name === "listening") this.base = "listening";
    if (prev === "asleep" && name !== "asleep") this.hint.hidden = true;
    if (name !== prev) {
      this.reactions.gate.moodChanged(this.t);
      const own = this.settings.reactions.for_mood[name];
      if (own && name !== "asleep") this.reactions.want(own, "state", this.t);
      if (name === "asleep") this.zz = { next: this.t, count: 0 };
      this._buttonsShown();
    }
  }

  // Something Pip knew was lost: the plant droops and fades until it is taught again.
  forgot() { this.droopGoal = 1; this.droopUntil = this.t + FORGET_MAX; }
  retaught() { if (this.droopGoal) { this.droopGoal = 0; this.shiverT = 0; } }

  hop(energy = 1) {
    if (this.reduced || energy <= 0) return;
    this.hopT = 0; this.hopH = HOP.height * clamp(energy, 0.3, 1);
  }

  sparkle() {
    const a = this._image();
    const [x0, y0, x1] = a.box;
    const yb = this.kind === "sprout" ? a.rim : y0 + (a.box[3] - y0) * 0.3;
    for (let i = 0; i < SPARKS; i++) {
      this.sparks.push({
        x: x0 + (x1 - x0) * (0.1 + 0.8 * this.random()),
        y: y0 + (yb - y0) * this.random() * 0.9 - (this.kind === "cloud" ? (a.box[3] - y0) * 0.25 : 0),
        t: -i * 0.08, size: 0.6 + 0.6 * this.random(),
      });
    }
  }

  // Someone is there.
  poke() { this.lastActive = this.t; }

  // The pointer moved (client pixels): the pupils follow.
  pointer(x, y) {
    const r = this.canvas.getBoundingClientRect();
    this.pointerPt = { x: x - r.left, y: y - r.top };
    this.pointerAt = this.t;
    if (this.mood !== "asleep") this.poke();
  }

  // The child is typing in `el` (key: the character typed). Starting to type wakes Pip.
  typing(el, key = "") {
    if (this.mood === "asleep") { this.wake(); return; }
    if (this.speaker.speaking) return;
    if (el) {
      const a = el.getBoundingClientRect(), r = this.canvas.getBoundingClientRect();
      this.typingTarget = { x: a.left + a.width / 2 - r.left, y: a.top + a.height / 2 - r.top };
    }
    this.typingUntil = this.t + TYPING_HOLD;
    this.reactions.gate.childTyping(this.typingUntil);
    if (/[\s.,!?;:]/.test(key) && ++this.words % 2 === 0) this.nod = 1;  // small nods: eyes dip
    if (this.mood !== "listening" && this.moodUntil === Infinity && this.mood !== "thinking") this.setMood("listening");
    this.poke();
  }

  // A touch on the stage (client pixels). Returns true when it touched Pip.
  tap(x, y) {
    const r = this.canvas.getBoundingClientRect();
    const px = x - r.left, py = y - r.top;
    this.pointer(x, y);
    if (!this._hit(px, py)) return false;
    this.poke();
    this._blinkNow();
    this.nod = -0.6;  // an instant little start: eyes up
    if (this.mood === "asleep") { this.wake(); return true; }
    this.lookGoal = [0, 0]; this.pointerAt = -99;  // look at the child
    if (!this.busy && !this.speaker.speaking) {
      this.setMood("happy", { hold: 2.2, energy: 0.6 });
      this.hop(0.4);
      const line = this._line("tap");
      if (line) this.say(line, this.lang);
    }
    return true;
  }

  // Wake up: blink-blink, a small hop, then the greeting.
  wake({ greet = true } = {}) {
    if (this.mood !== "asleep") return;
    this.setMood("waking");
    this.hint.hidden = true;
    try { localStorage.setItem("pip-met", "1"); } catch { /* private mode */ }
    this.wakeSteps = [
      { at: this.t + 0.15, run: () => this._blinkNow() },
      { at: this.t + 0.45, run: () => this._blinkNow() },
      { at: this.t + 0.6, run: () => this.hop(0.8) },
      { at: this.t + 0.75, run: () => {
        if (greet) { const line = this._line("wake"); if (line) this.say(line, this.lang); }
        this.setMood("happy", { hold: 2, energy: 0.6 });
      } },
    ];
    this.poke();
  }

  _wakeQuiet() { this.mood = "listening"; this.hint.hidden = true; this.wakeSteps = []; this._buttonsShown(); }

  // Asleep, with the gentle "Touch me!" hint (a child's first visit, or after a long quiet).
  sleep() {
    this.stopSpeaking();
    this.setMood("asleep");
    const text = this.cues.touch_hint?.[this.lang] || "";
    this.hint.querySelector("span").textContent = text;
    this.hint.hidden = !text;
  }

  _line(kind) {
    const list = this.cues[kind]?.[this.lang] || [];
    return list.length ? list[Math.floor(this.random() * list.length)] : null;
  }

  say(text, lang = this.lang, { silent = false } = {}) {
    if (this.mood === "asleep") this._wakeQuiet();
    this.speaker.lang = lang;
    this.typingUntil = -1;
    this.poke();
    if (silent) return this.speaker.mime(text, lang);
    return this.speaker.voices[lang] ? this.speaker.speakTTS(text, lang) : this.speaker.speak(text, lang);
  }
  stopSpeaking() { this.speaker.stop(); }
  setVoice(lang, id) { this.speaker.voices[lang] = id; }

  // The child's voice level, 0..1, while a microphone is on (null: off): the ring around the
  // screen pulses with it.
  // Only a detected voice counts: above VOICE_ON it starts, below VOICE_OFF (for VOICE_HOLD) it ends.
  voiceLevel(level) {
    this.level = level === null ? null : clamp(level, 0, 1);
    if (this.level === null) this.voiced = false;
    else if (this.level > VOICE_ON) { this.voiced = true; this.voicedAt = this.t; }
    else if (this.level > VOICE_OFF) this.voicedAt = this.t;
    else if (this.t - this.voicedAt > VOICE_HOLD) this.voiced = false;
    this.reactions.gate.childSpeaking(this.voiced);
  }

  // ---- frame --------------------------------------------------------------------------------
  _start() {
    new ResizeObserver(() => this._resize()).observe(this.container);
    window.addEventListener("pointermove", (e) => this.pointer(e.clientX, e.clientY), { passive: true });
    this.canvas.addEventListener("pointerdown", (e) => this.tap(e.clientX, e.clientY));
    let last = performance.now();
    const frame = (now) => {
      const ms = now - last; last = now;
      this._fps(now, ms);
      this.update(Math.min(ms / 1000, 0.05));
      this.draw();
      requestAnimationFrame(frame);
    };
    requestAnimationFrame(frame);
  }

  _fps(now, ms) {
    const f = this._frames;
    f.push([now, ms]);
    while (f.length && now - f[0][0] > 1000) f.shift();
    if (f.length > 1) this.fps = { fps: (f.length - 1) * 1000 / (now - f[0][0]), worstMs: Math.max(...f.slice(1).map((x) => x[1])) };
  }

  update(dt) {
    const t = (this.t += dt);
    for (const s of this.wakeSteps) if (!s.done && t >= s.at) { s.done = true; s.run(); }
    this.wakeSteps = this.wakeSteps.filter((s) => !s.done);
    const speaking = this.speaker.speaking;
    if (speaking) this.poke();
    if (this.mood !== "asleep" && !speaking && !this.busy && t - this.lastActive > SLEEP_AFTER) this.sleep();
    if (t >= this.moodUntil) this.setMood(this.base);
    if (this.droopGoal && t > this.droopUntil) this.droopGoal = 0;

    // The mood's face, eased; talking shows over listening.
    const name = speaking && this.mood === "listening" ? "talking" : this.mood;
    const goal = this._target(name);
    if (speaking) goal.dots = 0;  // talking replaces the thinking dots
    const F = this.F, k = ease(dt, MOOD_EASE);
    for (const key of ["sleep", "arc", "squint", "drift", "dots", "fuzzy", "sparkle"]) F[key] += (goal[key] - F[key]) * k;
    F.eye[0] += (goal.eye[0] - F.eye[0]) * k; F.eye[1] += (goal.eye[1] - F.eye[1]) * k;
    const breath = this.mood === "asleep" ? 0.12 * Math.sin((t * 2 * Math.PI) / BREATH_PERIOD) : 0;
    F.power += (goal.power + breath - F.power) * ease(dt, 0.4);
    if (this.mood === "forgetting") this.fuzzT += dt;

    this._eyes(dt, t, goal);
    this._mouth(dt, goal, speaking);
    this._motion(dt);
    // The ring's strength: the voice's level above the noise gate, and nothing without a voice.
    const voice = this.voiced ? clamp((this.level - VOICE_OFF) / (1 - VOICE_OFF), 0.15, 1) : 0;
    this.levelShown += (voice - this.levelShown) * ease(dt, voice > this.levelShown ? 0.06 : 0.25);
    // Asleep: a slow, dim "z z" now and then (a few times, then quiet).
    const zz = this.settings.reactions.zz;
    if (this.mood === "asleep" && t >= this.zz.next && this.zz.count < zz.max_per_sleep) {
      this.reactions.want("zz", "state", t);
      this.zz.count += 1; this.zz.next = t + zz.every_s;
    }
    this.reactions.update(dt, t, this.reduced);
  }

  _target(name) {
    const m = { ...MOOD_DEFAULT, ...MOOD[name] };
    return { ...m, eye: [...m.eye] };
  }

  // Blinks (sometimes double), saccades, and where the pupils look.
  _eyes(dt, t, goal) {
    if (this.blinkT >= 0) { this.blinkT += dt; if (this.blinkT > BLINK) this.blinkT = -1; }
    if (t >= this.blinkAt && this.mood !== "asleep") {
      this._blinkNow();
      if (this.random() < DOUBLE_BLINK) this.blinkQueue.push(t + BLINK + 0.09);
      const typing = t < this.typingUntil;
      this.blinkAt = t + (BLINK_GAP[0] + this.random() * (BLINK_GAP[1] - BLINK_GAP[0])) / (typing ? 1.6 : 1);
    }
    if (this.blinkQueue.length && t >= this.blinkQueue[0]) { this.blinkQueue.shift(); this._blinkNow(); }
    if (t >= this.nextSaccade) {
      const a = this.random() * Math.PI * 2, r = SACCADE * this.random();
      this.saccade = [Math.cos(a) * r, Math.sin(a) * r * 0.6];
      this.nextSaccade = t + SACCADE_GAP[0] + this.random() * (SACCADE_GAP[1] - SACCADE_GAP[0]);
    }
    let g = [0, 0];
    if (goal.look) {
      g = [...goal.look];
      if (goal.drift) g[0] += 0.35 * Math.sin(t * 0.7) * goal.drift;
    } else {
      const target = t < this.typingUntil ? this.typingTarget : t - this.pointerAt < POINTER_FRESH ? this.pointerPt : null;
      if (target && this._panelScreen) {
        const c = this._panelScreen, R = Math.max(this.w, this.h) * 0.45;
        g = [(target.x - c.x) / R, (target.y - c.y) / R];
        const n = Math.hypot(g[0], g[1]);
        if (n > 1) g = [g[0] / n, g[1] / n];
      }
    }
    this.lookGoal = g;
    const kl = ease(dt, LOOK_EASE);
    this.look[0] += (g[0] + this.saccade[0] - this.look[0]) * kl;
    this.look[1] += (g[1] + this.saccade[1] - this.look[1]) * kl;
    this.nod *= Math.exp(-dt / 0.16);
  }

  _blinkNow() { if (this.blinkT < 0) this.blinkT = 0; }

  // Blink lid: 1 open .. 0 shut.
  _open() {
    if (this.blinkT < 0) return 1;
    const u = this.blinkT / BLINK;
    return Math.abs(Math.cos(u * Math.PI));
  }

  // The mouth: lip sync while speaking (Kokoro phonemes, or the fallback's visemes), else the
  // mood's own mouth; between words a soft closed smile.
  _mouth(dt, goal, speaking) {
    const F = this.F, sp = this.speaker;
    let want = goal.mouth, alpha = goal.mouth ? 1 : 0;
    if (speaking) {
      alpha = 1;
      let a = "rest", b = "rest", k = 1;
      if (sp.phones && sp.phones.length) {
        if (sp.phones !== this._phones) { this._phones = sp.phones; this._plan = planMouths(sp.phones, sp.partMs); }
        const m = mouthAt(this._plan.keys, sp.elapsed(), this._mouthOut);
        ({ a, b, k } = m);
        for (const s of this._plan.stress) if (Math.abs(sp.elapsed() - s.t) < 20) this.nod = Math.max(this.nod, 0.4 * s.w);
      } else {
        const v = sp.viseme();
        a = b = VISEME_MOUTH[v] || "rest";
      }
      const shape = (m) => (m === EMOTION ? goal.mouth || MOUTHS.rest : m === "rest" ? SHAPES.closed : SHAPES[this.mouthFor[m]] || SHAPES.closed);
      want = mix(shape(a), shape(b), smooth(clamp(k, 0, 1)));
    }
    const km = ease(dt, speaking ? MOUTH_EASE_TALK : MOUTH_EASE);
    if (want) for (const key of MOUTH_KEYS) F.mouth[key] = (F.mouth[key] || 0) + ((want[key] || 0) - (F.mouth[key] || 0)) * km;
    F.mouthA += (alpha - F.mouthA) * ease(dt, 0.12);
  }

  // Body motion: cross-fade, hops, sway, shiver, droop, float, sparkles.
  _motion(dt) {
    if (this.fadeT < FADE) this.fadeT += dt;
    if (this.hopT >= 0) { this.hopT += dt; if (this.hopT > HOP.dur) this.hopT = -1; }
    if (this.shiverT >= 0) { this.shiverT += dt; if (this.shiverT > SHIVER_DUR) this.shiverT = -1; }
    if (this.wobbleT >= 0) { this.wobbleT += dt; if (this.wobbleT > WOBBLE_DUR) this.wobbleT = -1; }
    this.droop += (this.droopGoal - this.droop) * ease(dt, 0.7);
    for (const s of this.sparks) s.t += dt;
    this.sparks = this.sparks.filter((s) => s.t < SPARK_LIFE);
    const goal = this._fitGoal();
    if (!this.view || this._fitNow) { this.view = { ...goal }; this._fitNow = false; }
    else {
      // Eased, then settled within half a pixel, so the scene layer stops repainting.
      const k = ease(dt, CAMERA_EASE), v = this.view;
      for (const key of ["S", "ox", "oy"]) v[key] += (goal[key] - v[key]) * k;
      if (Math.abs(goal.ox - v.ox) < 0.5 && Math.abs(goal.oy - v.oy) < 0.5 && Math.abs(goal.S - v.S) * this.scene.W < 0.5) Object.assign(v, goal);
    }
  }

  // ---- drawing ------------------------------------------------------------------------------
  draw() {
    const g = this.ctx, dpr = this.dpr, v = this.view;
    if (!v) return;
    g.setTransform(1, 0, 0, 1, 0, 0);
    g.clearRect(0, 0, this.canvas.width, this.canvas.height);
    const motion = !this.reduced;
    const t = this.t;
    // Hop: up and back down, the shadow shrinking with it.
    let lift = 0, squash = 0;
    if (this.hopT >= 0 && motion) {
      const u = this.hopT / HOP.dur;
      lift = 4 * u * (1 - u) * this.hopH;
      squash = u > 0.85 ? Math.sin(((u - 0.85) / 0.15) * Math.PI) * 0.03 : -0.02 * Math.sin(u * Math.PI);
    }
    // The desk scene, then Pip on its standing spot.
    const sc = this.scene, a = this._image(), cloud = this.kind === "cloud";
    this._drawScene(v);
    const s = this._q(a) * v.S;
    const footX = v.ox + sc.stand[0] * v.S, groundY = v.oy + sc.stand[1] * v.S;
    const objH = (a.box[3] - a.box[1]) * s;
    let float = 0;
    if (cloud && motion) float = FLOAT_PX * Math.sin((t * 2 * Math.PI) / FLOAT_PERIOD);
    const up = lift * objH + float;

    // Contact shadow (code): a dark core under the feet and a softer cast shadow on the side away
    // from the light; both shrink and fade as the object rises.
    const footW = cloud ? (a.box[2] - a.box[0]) * s * 0.62 : this.scene.potW * v.S;
    const away = clamp(up / (objH * 0.25), -0.5, 1);
    const sa = (cloud ? 0.32 : 0.7) * (1 - 0.45 * away);
    const dir = sc.away;
    shadow(g, footX + dir * footW * (0.24 + 0.1 * away), groundY - footW * 0.015, footW * 0.8, 0.2, sa * 0.5);
    shadow(g, footX + dir * footW * 0.04, groundY - footW * 0.01, footW * 0.48 * (1 - 0.25 * away), 0.15, sa);

    // The object, in its image's pixels: feet at the ground line.
    let rot = 0;
    if (this.wobbleT >= 0 && motion) rot = WOBBLE_DEG * D * Math.sin(this.wobbleT * 26) * (1 - this.wobbleT / WOBBLE_DUR);
    const baseY = cloud ? groundY - (a.box[3] - a.box[1]) * s * CLOUD_GAP : groundY;
    const cx = cloud ? (a.box[0] + a.box[2]) / 2 : (this.art.sprout[0].potX[0] + this.art.sprout[0].potX[1]) / 2;
    g.setTransform(dpr, 0, 0, dpr, 0, 0);
    g.translate(footX, baseY - up);
    g.rotate(rot);
    g.scale(s * (1 + squash), s * (1 - squash));
    g.translate(-cx, -a.box[3]);
    const fading = this.fadeT < FADE;
    const k = fading ? smooth(this.fadeT / FADE) : 1;
    if (cloud) {
      this._drawArc(g, a, t);
      g.drawImage(a.img, 0, 0);
    } else {
      if (fading && this.prevStage !== this.stage) {
        g.globalAlpha = 1 - k;
        this._drawSprout(g, this._image(this.prevStage), t, motion);
      }
      g.globalAlpha = k;
      this._drawSprout(g, a, t, motion);
      g.globalAlpha = 1;
    }
    this._drawScreen(g, a, t);
    this._drawSparks(g, a);
    this.reactions.draw(g, a.panel);
    // Where the screen is on the page (the pupils aim from here).
    const P = a.panel, m = g.getTransform();
    const cxp = P[0] + P[2] / 2, cyp = P[1] + P[3] / 2;
    this._panelScreen = { x: (m.a * cxp + m.c * cyp + m.e) / dpr, y: (m.b * cxp + m.d * cyp + m.f) / dpr };
    this._objScreen = this._screenBox(m, a.box, dpr);
    if (this.reactions.flying.length) {  // a child's symbols on their way, in page pixels
      g.setTransform(dpr, 0, 0, dpr, 0, 0);
      this.reactions.drawFlying(g, Math.max(24, P[3] * s * 0.32));
    }
  }

  _drawScene(v) {
    const b = this.backView;
    if (b && b.S === v.S && b.ox === v.ox && b.oy === v.oy) return;
    const g = this.back.getContext("2d"), sc = this.scene;
    g.setTransform(this.dpr, 0, 0, this.dpr, 0, 0);
    g.imageSmoothingQuality = "high";
    g.drawImage(sc.img, v.ox, v.oy, sc.W * v.S, sc.H * v.S);
    this.backView = { ...v };
  }

  _drawSprout(g, a, t, motion) {
    // The plant sways about the stem's pivot, shivers when happy, droops when it forgot.
    let ang = 0;
    if (motion) {
      ang = SWAY_DEG * D * (Math.sin((t * 2 * Math.PI) / SWAY_PERIOD) + 0.3 * Math.sin((t * 2 * Math.PI) / (SWAY_PERIOD * 0.43)));
      if (this.shiverT >= 0) ang += SHIVER_DEG * D * Math.sin(this.shiverT * 42) * (1 - this.shiverT / SHIVER_DUR);
    }
    ang += DROOP_DEG * D * this.droop;
    const [px, py] = a.pivot;
    g.save();
    g.translate(px, py); g.rotate(ang); g.scale(1, 1 - DROOP_SQUASH * this.droop); g.translate(-px, -py);
    g.drawImage(a.plant, 0, 0);
    if (this.droop > 0.01) {
      const ga = g.globalAlpha;
      g.globalAlpha = ga * DESATURATE * this.droop;
      g.drawImage(a.faded, 0, 0);
      g.globalAlpha = ga;
    }
    g.restore();
    g.drawImage(a.pot, 0, a.rim);
  }

  // The cloud's arc of light: one soft band per stage, the newest fading in.
  _drawArc(g, a, t) {
    const [x0, y0, x1, y1] = a.box;
    const cw = x1 - x0, cx = (x0 + x1) / 2, cy = y0 + (y1 - y0) * 0.55;
    const r0 = cw * 0.46, band = cw * 0.03, gap = cw * 0.038;
    g.save();
    g.lineCap = "round";
    for (let i = 0; i < this.stage; i++) {
      let alpha = 0.55;
      if (i === this.stage - 1 && this.fadeT < FADE && this.prevStage < this.stage) alpha *= smooth(this.fadeT / FADE);
      const r = r0 + i * gap;
      const c = ARC_COLOURS[i % ARC_COLOURS.length];
      g.strokeStyle = `rgba(${c},${alpha * 0.35})`; g.lineWidth = band * 2.2;
      g.beginPath(); g.arc(cx, cy, r, Math.PI * 1.08, Math.PI * 1.92); g.stroke();
      g.strokeStyle = `rgba(${c},${alpha})`; g.lineWidth = band;
      g.beginPath(); g.arc(cx, cy, r, Math.PI * 1.08, Math.PI * 1.92); g.stroke();
    }
    g.restore();
  }

  // The glass screen: the face in warm light with a soft bloom, clipped to the rounded panel,
  // then the glass's own reflection back on top.
  _drawScreen(g, a, t) {
    const [x, y, W, H] = a.panel, F = this.F;
    const rad = Math.min(W, H) * PANEL_RADIUS;
    g.save();
    g.beginPath(); g.roundRect(x, y, W, H, rad); g.clip();
    g.translate(x, y);
    const p = clamp(F.power, 0, 1.2);
    // Listening to the child's voice: a soft glow at the glass's inner edge, pulsing with it
    // (inside the screen only; nothing while no voice is detected).
    if (this.levelShown > 0.01) {
      const v = this.levelShown;
      g.globalCompositeOperation = "lighter";
      for (const [wide, alpha] of [[0.05, 0.5], [0.11, 0.22], [0.2, 0.1]]) {
        g.strokeStyle = `rgba(${GLOW_RGB},${alpha * (0.35 + 0.65 * v)})`;
        g.lineWidth = H * wide * (0.7 + 0.6 * v) * 2;  // half of it falls outside the clip
        g.beginPath(); g.roundRect(0, 0, W, H, rad); g.stroke();
      }
      g.globalCompositeOperation = "source-over";
    }
    // A faint glow over the glass, as from a lit screen.
    const bg = g.createRadialGradient(W / 2, H * 0.5, 0, W / 2, H * 0.5, W * 0.6);
    bg.addColorStop(0, `rgba(${GLOW_RGB},${0.09 * p})`);
    bg.addColorStop(1, `rgba(${GLOW_RGB},0)`);
    g.fillStyle = bg; g.fillRect(0, 0, W, H);
    // The face, drawn sharp on its own small canvas at screen resolution, then laid on the glass
    // twice: blurred (at low resolution, which looks the same and costs far less) and added (the
    // bloom), then sharp.
    const m = g.getTransform(), sc = Math.hypot(m.a, m.b);
    const cw = Math.ceil(W * sc), ch = Math.ceil(H * sc);
    let fc = this.faceCanvas;
    if (!fc || fc.width !== cw || fc.height !== ch) fc = this.faceCanvas = canvasOf(cw, ch);
    const f = fc.getContext("2d");
    f.setTransform(1, 0, 0, 1, 0, 0);
    f.clearRect(0, 0, cw, ch);
    f.setTransform(sc, 0, 0, sc, 0, 0);
    f.globalAlpha = 1;
    this._drawEyes(f, W, H, t);
    this._drawMouth(f, W, H, t);
    if (F.sparkle > 0.02) this._screenSparkles(f, W, H, t, F.sparkle);
    const light = clamp(p, 0, 1);
    const bw = Math.ceil(cw / BLOOM_DOWN), bh = Math.ceil(ch / BLOOM_DOWN);
    let bc = this.bloomCanvas;
    if (!bc || bc.width !== bw || bc.height !== bh) bc = this.bloomCanvas = canvasOf(bw, bh);
    const b = bc.getContext("2d");
    b.clearRect(0, 0, bw, bh);
    b.filter = `blur(${Math.max(0.5, (H * sc * BLOOM) / BLOOM_DOWN)}px)`;
    b.drawImage(fc, 0, 0, bw, bh);
    b.filter = "none";
    g.globalCompositeOperation = "lighter";
    g.globalAlpha = light * 0.75;
    g.drawImage(bc, 0, 0, W, H);
    g.globalCompositeOperation = "source-over";
    g.globalAlpha = light;
    g.drawImage(fc, 0, 0, W, H);
    g.globalAlpha = 1;
    // The glass's reflections, over the face.
    g.globalCompositeOperation = "screen";
    g.drawImage(a.glass, 0, 0);
    g.restore();
  }

  _drawEyes(g, W, H, t) {
    const F = this.F;
    const r = Math.min(H * 0.15, W * 0.11);
    const ey = H * (0.42 + 0.025 * this.nod), dx = W * 0.19;
    const open = this._open();
    const roundA = clamp(1 - Math.max(F.sleep, F.arc, F.squint), 0, 1);
    const fuzz = F.fuzzy * clamp(1.4 - this.fuzzT, 0, 1);  // fuzzy for a moment, then clear
    for (let i = 0; i < 2; i++) {
      const cx = W / 2 + (i ? dx : -dx), s = F.eye[i];
      const rx = r * 0.86 * s, ry = r * s;
      if (roundA > 0.01) {
        if (fuzz > 0.02) {
          for (let j = 0; j < 3; j++) {
            const ox = Math.sin(t * 9 + j * 2.1) * r * 0.16 * fuzz, oy = Math.cos(t * 7 + j) * r * 0.1 * fuzz;
            this._eye(g, cx + ox, ey + oy, rx, ry, open, roundA * (0.45 + 0.55 * (1 - fuzz)));
          }
        } else this._eye(g, cx, ey, rx, ry, open, roundA);
      }
      if (F.arc > 0.01) {  // happy: upward arcs
        this._stroke(g, r * 0.3, F.arc, () => {
          g.moveTo(cx - rx, ey + ry * 0.3); g.quadraticCurveTo(cx, ey - ry * 0.95, cx + rx, ey + ry * 0.3);
        });
      }
      if (F.squint > 0.01) {  // laughing: squeezed shut, pointing in ("> <")
        const sx = i ? -1 : 1;
        this._stroke(g, r * 0.28, F.squint, () => {
          g.moveTo(cx - sx * rx * 0.75, ey - ry * 0.55); g.lineTo(cx + sx * rx * 0.6, ey); g.lineTo(cx - sx * rx * 0.75, ey + ry * 0.55);
        });
      }
      if (F.sleep > 0.01) {  // asleep: thin closed curves
        this._stroke(g, r * 0.17, F.sleep, () => {
          g.moveTo(cx - rx, ey + ry * 0.1); g.quadraticCurveTo(cx, ey + ry * 0.65, cx + rx, ey + ry * 0.1);
        });
      }
    }
  }

  // One round eye: a glowing ellipse (squashed by the blink) with a darker, eased pupil.
  _eye(g, cx, cy, rx, ry, open, alpha) {
    const h = ry * Math.max(0.07, open);
    const ga = g.globalAlpha;
    g.fillStyle = GLOW;
    g.globalAlpha = ga * alpha;
    g.beginPath(); g.ellipse(cx, cy, rx, h, 0, 0, Math.PI * 2); g.fill();
    if (open > 0.25) {
      g.save();
      g.clip();
      const px = cx + this.look[0] * rx * 0.42, py = cy + this.look[1] * ry * 0.38 - (1 - open) * ry * 0.2;
      g.fillStyle = PUPIL;
      g.beginPath(); g.arc(px, py, rx * 0.52, 0, Math.PI * 2); g.fill();
      g.fillStyle = GLOW;
      g.beginPath(); g.arc(px + rx * 0.17, py - rx * 0.19, rx * 0.13, 0, Math.PI * 2); g.fill();
      g.restore();
    }
    g.globalAlpha = ga;
  }

  // A glowing line (the bloom is added when the face is laid on the glass).
  _stroke(g, width, alpha, path) {
    const ga = g.globalAlpha;
    g.strokeStyle = GLOW; g.lineCap = "round"; g.lineJoin = "round";
    g.beginPath(); path();
    g.globalAlpha = ga * alpha; g.lineWidth = width; g.stroke();
    g.globalAlpha = ga;
  }

  _drawMouth(g, W, H, t) {
    const F = this.F, m = F.mouth;
    if (F.dots > 0.02) {  // thinking: three dots pulsing in turn
      const ga = g.globalAlpha;
      for (let i = 0; i < 3; i++) {
        const pulse = 0.5 + 0.5 * Math.sin(t * 3.2 - i * 0.9);
        g.globalAlpha = ga * F.dots * (0.3 + 0.7 * pulse);
        g.fillStyle = GLOW;
        g.beginPath(); g.arc(W / 2 + (i - 1) * W * 0.07, H * 0.74, H * (0.03 + 0.008 * pulse), 0, Math.PI * 2); g.fill();
      }
      g.globalAlpha = ga;
    }
    if (F.mouthA < 0.02) return;
    const cx = W / 2 + (m.dx || 0) * W, cy = H * 0.72;
    const half = (m.w * W) / 2, lift = (m.smile || 0) * H * 0.3, open = Math.max(0, m.open) * H;
    const lw = H * (0.036 + 0.018 * (m.press || 0));
    const ga = g.globalAlpha;
    g.globalAlpha = ga * F.mouthA;
    if ((m.wavy || 0) > 0.5) {  // confused: a small wavy line
      this._stroke(g, lw, 1, () => {
        for (let i = 0; i <= 12; i++) {
          const u = i / 12, px = cx - half + u * 2 * half, py = cy + Math.sin(u * Math.PI * 3) * H * 0.028;
          if (i) g.lineTo(px, py); else g.moveTo(px, py);
        }
      });
      g.globalAlpha = ga;
      return;
    }
    // Corners lifted by the smile; the bottom lip deepens with open and smile; the top lip
    // rises with open (more when round). Closed, the two edges meet in a curved line.
    const yc = cy - lift;
    const closedK = clamp(open / (H * 0.05), 0, 1);
    const round = m.round || 0;
    const yB = Math.min(H * 0.93, yc + lift * 1.4 + open * (1.1 - 0.4 * round));
    const yT = yB + (yc - open * (0.15 + 0.65 * round) - yB) * closedK;
    const kx = 0.45 + 0.12 * round;
    const path = () => {
      g.moveTo(cx - half, yc);
      g.bezierCurveTo(cx - half * kx, yT, cx + half * kx, yT, cx + half, yc);
      g.bezierCurveTo(cx + half * kx, yB, cx - half * kx, yB, cx - half, yc);
      g.closePath();
    };
    g.fillStyle = GLOW;
    this._stroke(g, lw, 1, path);
    g.beginPath(); path(); g.fill();
    if (open > H * 0.04) {  // the open mouth's dark inside
      const k = clamp((open - H * 0.04) / (H * 0.04), 0, 1);
      g.save();
      g.translate(cx, (yT + yB) / 2 + open * 0.06); g.scale(0.68, 0.6); g.translate(-cx, -(yT + yB) / 2);
      g.globalAlpha = ga * F.mouthA * k;
      g.fillStyle = PUPIL;
      g.beginPath(); path(); g.fill();
      g.restore();
    }
    g.globalAlpha = ga;
  }

  _screenSparkles(g, W, H, t, a) {
    const spots = [[0.88, 0.2, 1], [0.1, 0.74, 0.7], [0.9, 0.68, 0.55]];
    for (const [i, [u, v, s]] of spots.entries()) {
      const tw = 0.55 + 0.45 * Math.sin(t * 4 + i * 2);
      star(g, u * W, v * H, H * 0.06 * s * tw, a * tw);
    }
  }

  _drawSparks(g, a) {
    for (const s of this.sparks) {
      if (s.t < 0) continue;
      const u = s.t / SPARK_LIFE, size = (a.box[2] - a.box[0]) * 0.04 * s.size * Math.sin(u * Math.PI);
      star(g, s.x, s.y - u * (a.box[3] - a.box[1]) * 0.04, size, 1 - u * 0.6);
    }
  }

  _screenBox(m, box, dpr) {
    const pts = [[box[0], box[1]], [box[2], box[1]], [box[0], box[3]], [box[2], box[3]]]
      .map(([x, y]) => [(m.a * x + m.c * y + m.e) / dpr, (m.b * x + m.d * y + m.f) / dpr]);
    const xs = pts.map((p) => p[0]), ys = pts.map((p) => p[1]);
    return [Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys)];
  }

  // A touch on the object (at least MIN_TARGET pixels each way, centred on it).
  _hit(x, y) {
    const b = this._objScreen;
    if (!b) return false;
    const cx = (b[0] + b[2]) / 2, cy = (b[1] + b[3]) / 2;
    const hw = Math.max(b[2] - b[0], MIN_TARGET) / 2, hh = Math.max(b[3] - b[1], MIN_TARGET) / 2;
    return Math.abs(x - cx) <= hw && Math.abs(y - cy) <= hh;
  }

  // Test hooks (no drawing): the face's state.
  inspect() {
    return { mood: this.mood, kind: this.kind, stage: this.stage, mouth: { ...this.F.mouth }, mouthA: this.F.mouthA,
      look: [...this.look], droop: this.droop, speaking: this.speaker.speaking, hint: !this.hint.hidden, box: this._objScreen,
      scene: this.scene.name, reactions: { live: this.reactions.live.length, flying: this.reactions.flying.length,
        pending: this.reactions.pending.map((p) => p.name), turn: this.reactions.gate.turn }, childOn: this.childOn,
      buttons: this.buttons ? !this.buttons.hidden : false };
  }
}

// The art's own faint shadow haze (a rectangle of low alpha around the feet) would show on the
// stage's background: the contact shadow is drawn in code instead, so it goes.
function clearHaze(g, w, h) {
  const img = g.getImageData(0, 0, w, h), d = img.data;
  for (let i = 3; i < d.length; i += 4) if (d[i] < HAZE_ALPHA) d[i] = 0;
  g.putImageData(img, 0, 0);
}

function mix(a, b, k) {
  const out = {};
  for (const key of MOUTH_KEYS) out[key] = (a[key] || 0) + ((b[key] || 0) - (a[key] || 0)) * k;
  return out;
}

// A soft four-point sparkle.
function star(g, x, y, r, alpha) {
  if (r <= 0 || alpha <= 0) return;
  const ga = g.globalAlpha;
  g.globalAlpha = ga * alpha;
  g.fillStyle = GLOW;
  g.beginPath();
  g.moveTo(x, y - r);
  g.quadraticCurveTo(x, y, x + r, y);
  g.quadraticCurveTo(x, y, x, y + r);
  g.quadraticCurveTo(x, y, x - r, y);
  g.quadraticCurveTo(x, y, x, y - r);
  g.fill();
  g.globalAlpha = ga * alpha * 0.25;
  g.beginPath(); g.arc(x, y, r * 0.6, 0, Math.PI * 2); g.fill();
  g.globalAlpha = ga;
}

// The child's voice level from a microphone, for the ring around the screen. Nothing is recorded
// or sent: the browser measures the loudness here and only the level (0..1) leaves this function.
export async function micLevel(onLevel) {
  const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
  const ctx = new AudioContext();
  const src = ctx.createMediaStreamSource(stream);
  const an = ctx.createAnalyser();
  an.fftSize = 512;
  src.connect(an);
  const buf = new Float32Array(an.fftSize);
  let on = true;
  const tick = () => {
    if (!on) return;
    an.getFloatTimeDomainData(buf);
    let sum = 0;
    for (const v of buf) sum += v * v;
    onLevel(clamp(Math.sqrt(sum / buf.length) * 6, 0, 1));
    requestAnimationFrame(tick);
  };
  tick();
  return () => { on = false; for (const tr of stream.getTracks()) tr.stop(); ctx.close(); onLevel(null); };
}
