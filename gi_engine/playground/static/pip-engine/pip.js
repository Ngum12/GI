// Pip's body engine: loads the kit and the rig, builds the skeleton, and every frame runs
// the life layer (breathing, heartbeat, blinks, saccades, springy leaves, weight shifts), the
// awareness layer (looking at the pointer and the text box, reacting to typing and taps, idle
// behaviours when nobody is doing anything), turning, the face, lip sync and the actions.
//
//   const kit = await loadKit();
//   const { rig } = await loadRig(kit);
//   const pip = new Pip(kit, rig);
//   app.stage.addChild(pip.root); pip.warmUp(app.renderer);
//   app.ticker.add((tk) => pip.update(tk.deltaMS / 1000));
//   pip.play("wave"); pip.expression("happy"); pip.say("Hello!", "en");
//   pip.pointer(x, y); pip.tap(x, y); pip.typing(textBoxCentre, key);

import { Application, Texture } from "../vendor/pixi-8.23.0.min.mjs";
import { imageList, RIGHT } from "./parts.js";
import { analyse, autoRig, completeRig } from "./autorig.js";
import { Skeleton, SIDE_R, SIDE_L } from "./skeleton.js";
import { Face, EXPRESSIONS } from "./face.js";
import { Speaker } from "./lipsync.js";
import { ACTIONS, IDLE_NAMES, weight } from "./actions.js";
import { Spring, clamp, lerp, rng, wrapAngle } from "./math.js";

export { EXPRESSIONS, EXPRESSION_NAMES } from "./face.js";
export { ACTION_NAMES, IDLE_NAMES } from "./actions.js";

const CALM = 0.3, EXCITED = 1;
const KIT_FETCHES = 6;  // images loaded at a time
const BLEND = 0.2;      // a new action takes over from the current one in this many seconds
const MOUTH_OPEN = { A: 1, O: 0.9, E: 0.6, U: 0.5, I: 0.35, L: 0.3, TH: 0.3, FV: 0.2, MBP: 0, closed: 0, rest: 0 };
const REST_HAND = { variant: "chin", flip: true };  // relaxed, slightly curled, side-on, palm to the body
const HAND_POP = 0.06;     // hands pop this much on a swap (limbs never stretch past 10%)
const SHOULDER_SLIDE = 0.1;  // of the arm's length, toward a far target
const POINTER_FRESH = 3.2;   // s: after this the pointer is "still" and Pip looks back at the person
const TYPING_HOLD = 1.4;     // s after a key while Pip still counts it as typing
const EXPECTANT = 2.6;       // s of looking up at the person when typing stops
const IDLE_AFTER = 2;        // s of nothing before idle behaviours start
const IDLE_GAP = [4, 10];    // s between idle behaviours
const YAWN_AFTER = 30;       // s of nothing before a yawn
const LEG_DEPTH = 0.4;

// Every kit image as a texture, plus its shape for the automatic rig.
export async function loadKit() {
  const available = await (await fetch("/api/pip-kit")).json();
  const list = imageList(available);
  const tex = {}, shapes = {};
  let next = 0;
  const worker = async () => {
    while (next < list.length) {
      const x = list[next++];
      const bitmap = await loadImage(x.url);
      tex[x.key] = Texture.from(bitmap);
      if (!x.key.endsWith("@l")) shapes[x.key] = analyse(bitmap);
    }
  };
  await Promise.all(Array.from({ length: KIT_FETCHES }, worker));
  return { tex, shapes };
}

// One kit image, retried: dozens of parallel fetches sometimes drop one.
async function loadImage(url, tries = 3) {
  for (let i = 1; ; i++) {
    try {
      const r = await fetch(url);
      if (!r.ok) throw new Error(`${url}: ${r.status}`);
      return await createImageBitmap(await r.blob());
    } catch (e) {
      if (i >= tries) throw e;
      await new Promise((ok) => setTimeout(ok, 150 * i));
    }
  }
}

// The rig from design/characters/pip-rig.json, completed with the automatic guess for any
// part it lacks. saved = false when there is no rig file yet (then it is all the guess).
export async function loadRig(kit) {
  const auto = autoRig(kit.shapes);
  const r = await fetch("/api/rig");
  if (r.ok) return { rig: completeRig(await r.json(), auto), auto, saved: true };
  if (r.status === 404) return { rig: auto, auto, saved: false };
  throw new Error(`rig file: ${(await r.json()).detail || r.status}`);
}

// A Pixi application that fills `parent`. Keeps the pixel ratio modest for cheap phones.
export async function createStage(parent, { background = 0xfff8ef, transparent = false } = {}) {
  const app = new Application();
  await app.init({
    resizeTo: parent, antialias: false, backgroundAlpha: transparent ? 0 : 1, background,
    resolution: Math.min(window.devicePixelRatio || 1, 2), autoDensity: true, preference: "webgl",
  });
  parent.appendChild(app.canvas);
  return app;
}

function newPose() {
  return {
    x: 0, y: 0, lift: 0, lean: 0, squash: 0, bend: 0, nod: 0, heart: 0, droop: 0, ink: -1,
    turn: 0, footRoll: 0, leafPoke: 0, lidFollow: 1, mouth: null,
    look: null, lookAt: null, expr: null,
    arms: [0, 1].map(() => ({ u: 0, l: 0, h: 0, hand: null, hide: false, hw: 0, sx: 0, sy: 0 })),
  };
}

export class Pip {
  constructor(kit, rig, { seed = 7, life = true } = {}) {
    this.kit = kit;
    this.random = rng(seed);
    this.life = life;
    this._build(kit);
    this.root = this.sk.root;
    this.speaker = new Speaker();
    this.speaker.onWord = () => { this.wordKick = 1; };
    this.speed = 1;
    this.energy = CALM; this.energyTarget = CALM;
    this.baseExpr = "neutral"; this.heldExpr = null; this.exprHold = 0;
    this.lookTarget = null;
    this.board = null;
    this.actions = [];
    this.t = 0;
    this.pose = newPose();
    this.onInk = null;
    this.wordKick = 0; this.nodKick = 0;
    this.v = [0, 0]; this._t = [0, 0]; this._look = [0, 0]; this._pt = { x: 0, y: 0 }; this._prevTop = [0, 0];
    // Springs: joints (overlap and follow-through; the hand on its angle to the forearm, so it
    // turns with the arm), weight shift, turning, stem and leaves.
    const js = (k, c) => new Spring(0, k, c);
    this.joints = [0, 1].map(() => ({ u: js(260, 22), l: js(210, 18), h: js(150, 13) }));
    this.shiftX = new Spring(0, 14, 7); this.shiftLean = new Spring(0, 14, 7);
    this.turnSpring = new Spring(0, 24, 8.2); this.turnGoal = 0;
    this.stemTurn = new Spring(0, 12, 4.2);
    this.stemSpring = new Spring(0, 90, 7);
    this.leafSprings = [new Spring(0, 70, 5), new Spring(0, 70, 5), new Spring(0, 80, 6)];
    this.heartPhase = 0;
    this.nextShift = 2; this.shiftTo = 0;
    this.nextBeat = 2;
    this.hasPrevTop = false;
    this.handPop = [0, 0]; this.handShown = ["", ""];
    // Awareness.
    this.pointerPt = null; this.pointerAt = -99;
    this.typingTarget = null; this.typingUntil = -1; this.wasTyping = false; this.expectantUntil = -1;
    this.words = 0; this.nextTypingFace = 0;
    this.surpriseUntil = -1;
    this.lastActivity = 0; this.nextIdle = 5; this.lastIdle = ""; this.yawned = false;
    this.idleNames = IDLE_NAMES;
    this.setRig(rig);
  }

  // The skeleton and face (a human character builds its own: human.js).
  _build(kit) {
    this.sk = new Skeleton(kit.tex);
    this.sk.bodyShape = kit.shapes.body || null;
    this.face = new Face(this.sk, this.random, kit.shapes);
  }

  setRig(rig) {
    this.rig = rig;
    this.sk.applyRig(rig);
    const a = this.sk.rest.arm;
    this.armLen = a.l1 + a.l2;
    const relaxed = this.kit.tex.hand_relaxed;
    this.handLen = relaxed ? relaxed.height * a.sHand : 40;
    for (const j of this.joints) { j.u.snap(a.u); j.l.snap(a.l); j.h.snap(a.h - a.l); }
    this.hasPrevTop = false;
  }

  // Draw every texture once so nothing is uploaded to the GPU when an action starts.
  warmUp(renderer) { this.sk.warmUp(renderer); }

  // ---- public API ------------------------------------------------------------------------
  play(name, opts = {}) {
    const def = ACTIONS[name];
    if (!def) return Promise.resolve();
    if (def.kind !== "idle") this.poke(false);
    const side = def.side === "R" ? (opts.side ?? SIDE_R) : def.side === "both" ? -1 : this._sideFor(opts.target || (opts.path && opts.path[0]));
    if (opts.path) opts.pathLength = pathLength(opts.path);
    const dur = opts.dur || (def.length ? def.length(opts) : def.dur);
    // No queue: a new action takes over at once, with a short blend.
    for (const old of this.actions) old.stopAt = Math.min(old.stopAt, old.t + BLEND);
    return new Promise((done) => {
      this.actions.push({ name, def, opts, s: side, t: 0, dur, stopAt: Infinity, e: this.energy, w: 0, done });
    });
  }

  stopAll() { for (const a of this.actions) a.stopAt = Math.min(a.stopAt, a.t + BLEND); }

  expression(name, hold = 0) {
    if (!EXPRESSIONS[name]) return;
    if (hold > 0) { this.heldExpr = name; this.exprHold = hold; } else this.baseExpr = name;
  }

  // Energy: calm and small while the child explains, big at greetings, celebrations, mistakes.
  setEnergy(e) { this.energyTarget = clamp(e, 0, 1); }
  calm() { this.setEnergy(CALM); }
  excited() { this.setEnergy(EXCITED); }

  lookAt(point) { this.lookTarget = point; }
  setBoard(point) { this.board = point; }

  // Someone is there: idle behaviours stop and the yawn clock restarts.
  poke(cancelIdle = true) {
    this.lastActivity = this.t;
    this.yawned = false;
    if (cancelIdle) for (const a of this.actions) if (a.def.kind === "idle") a.stopAt = Math.min(a.stopAt, a.t + BLEND);
    this.nextIdle = Math.max(this.nextIdle, this.t + IDLE_AFTER + 2);
  }

  // The mouse moved or a finger touched (canvas pixels): eyes, then head, then body follow.
  pointer(x, y) {
    if (!this.pointerPt) this.pointerPt = { x, y }; else { this.pointerPt.x = x; this.pointerPt.y = y; }
    this.pointerAt = this.t;
    this.poke();
  }

  // A tap or click: near Pip, a small surprised blink; Pip looks at the spot.
  tap(x, y) {
    this.pointer(x, y);
    this.sk.fromBody(0, -this.sk.H * 0.5, this.v);
    const r = this.sk.H * 0.75 * this.root.scale.x;
    if (Math.hypot(x - this.v[0], y - this.v[1]) < r) {
      this.face.blinkNow();
      this.surpriseUntil = this.t + 0.45;
      this.nodKick = -1;
    }
  }

  // The person typed a key in the text box at `target` (canvas pixels). Paused while speaking.
  typing(target, key = "") {
    if (this.speaker.speaking) return;
    this.typingTarget = target;
    this.typingUntil = this.t + TYPING_HOLD;
    if (/[\s.,!?;:]/.test(key)) {
      this.words++;
      if (this.words % 3 === 0) this.nodKick = 1;
    }
    this.poke();
  }

  say(text, lang = "en", { silent = false } = {}) {
    this.speaker.lang = lang;
    this.typingUntil = -1; this.expectantUntil = -1;
    this.poke();
    if (silent) return this.speaker.mime(text, lang);
    return this.speaker.voices[lang] ? this.speaker.speakTTS(text, lang) : this.speaker.speak(text, lang);
  }
  stopSpeaking() { this.speaker.stop(); }
  // Pip's own voice for a language: a /tts setting id (null: the browser's voice).
  setVoice(lang, id) { this.speaker.voices[lang] = id; }

  // Pip's size on screen: fit the rest pose into w x h, feet on the bottom margin.
  fit(w, h, margin = 0.06) {
    this.root.position.set(0, 0); this.root.scale.set(1);
    const b = this.root.getLocalBounds();
    const s = Math.min((w * (1 - 2 * margin)) / b.width, (h * (1 - 2 * margin)) / b.height);
    this.root.scale.set(s);
    this.root.position.set(w / 2 - (b.x + b.width / 2) * s, h * (1 - margin) - (b.y + b.height) * s);
  }

  // ---- frame -----------------------------------------------------------------------------
  update(dtReal) {
    const dt = Math.min(dtReal, 0.05) * this.speed;
    if (dt <= 0) return;
    this.t += dt;
    const t = this.t, sk = this.sk, p = this.pose;
    resetPose(p, sk.rest.arm);
    this.energy += (this.energyTarget - this.energy) * (1 - Math.exp(-dt / 0.6));
    const E = this.energy;

    if (this.life) { this._life(dt, t, p, E); this._aware(dt, t, p); this._idle(t); }
    this._actions(dt, p);
    if (this.life) this._talk(dt, t, p, E);

    // Where Pip looks decides how far the body turns.
    const look = this._lookDir(p);
    let goal = p.turn;
    const turnMax = t < this.typingUntil ? 0.35 : 1;  // typing: a small turn (the calm rule)
    if (Math.abs(look[0]) > 0.45) goal += Math.sign(look[0]) * turnMax * clamp((Math.abs(look[0]) - 0.45) / 0.4, 0, 1);
    goal = clamp(goal, -1, 1);
    if (Math.abs(goal - this.turnGoal) > 0.3) this.turnSpring.velocity -= Math.sign(goal - this.turnGoal) * 0.7;  // anticipation
    this.turnGoal = goal;
    this.turnSpring.target = goal;
    const turn = clamp(this.turnSpring.step(dt), -1.1, 1.1);

    // Body.
    sk.body.position.set(p.x, -sk.ground + p.y + p.lift + (p.squash < 0 ? -p.squash * 10 : 0));
    sk.body.rotation = p.lean;
    sk.deform(p.squash, p.bend, turn);

    // Arms through the joint springs; shoulders slide a little toward far targets.
    const maxSlide = SHOULDER_SLIDE * this.armLen;
    for (const s of [SIDE_R, SIDE_L]) {
      const j = this.joints[s], a = p.arms[s];
      const slide = Math.hypot(a.sx, a.sy), k = slide > maxSlide ? maxSlide / slide : 1;
      const root = sk.arms[s].nodes[0].node;
      root.x += (s === SIDE_L ? -a.sx : a.sx) * k; root.y += a.sy * k;
      j.u.target = a.u; j.l.target = a.l; j.h.target = a.h - a.l;
      const l = j.l.step(dt);
      sk.setArm(s, j.u.step(dt), l, l + j.h.step(dt));
      const fam = sk.arms[s].end;
      const want = a.hand || REST_HAND.variant, flip = !a.hand && REST_HAND.flip;
      const key = want + (flip ? "~" : "");
      if (key !== this.handShown[s] && fam.show(want, flip)) {
        if (this.handShown[s]) this.handPop[s] = 1;
        this.handShown[s] = key;
      }
      this.handPop[s] *= Math.exp(-dt / 0.08);
      fam.node.scale.set(this.rig.parts.hand.scale * (1 + HAND_POP * this.handPop[s]));
      fam.node.visible = !a.hide;
    }

    // Legs: feet stay planted (carried up a little in a jump, rolled for heel-to-toe).
    const g = sk.rest.leg;
    for (const s of [SIDE_R, SIDE_L]) {
      const ax = sk.turnX(s === SIDE_L ? -g.ankle[0] : g.ankle[0], LEG_DEPTH);
      const ay = g.ankle[1] - sk.ground + p.lift * 0.88;
      const bx = ax - sk.body.x, by = ay - sk.body.y;
      const c = Math.cos(-p.lean), sn = Math.sin(-p.lean);
      let lx = bx * c - by * sn;
      const ly = bx * sn + by * c;
      if (s === SIDE_L) lx = -lx;
      sk.legIK(s, lx, ly, (s === SIDE_L ? g.h + p.lean : g.h - p.lean) + p.footRoll);
    }

    // Shadow: shrinks and fades as Pip leaves the ground.
    const up = clamp(-p.lift / 120, 0, 0.6);
    const sr = this.rig.parts.shadow;
    if (sr) {
      sk.shadow.node.scale.set(sr.scale * (1 - up) * (1 - 0.04 * p.squash), sr.scale * (1 - up));
      sk.shadow.node.alpha = 1 - up * 0.8;
      sk.shadow.node.x = sr.pos[0] + p.x * 0.6;
    }

    this._leaves(dt, p, turn);
    this._heart(dt, p, E);
    this._face(dt, t, p, look);
    if (p.ink >= 0 && this.onInk) this.onInk(this._penTip(p.ink));
  }

  // Breathing and small weight shifts: always on, under everything else.
  _life(dt, t, p, E) {
    const br = Math.sin((t * Math.PI * 2) / 3.4);
    p.squash += 0.012 * br * (0.7 + 0.6 * E);
    p.y -= 1.1 * br;
    p.bend += 0.01 * Math.sin((t * Math.PI * 2) / 5.3) * (0.6 + 0.6 * E);
    for (const a of p.arms) {
      a.u += 0.03 * br;
      a.l += 0.05 * Math.sin((t * Math.PI * 2) / 3.4 - 0.6);
      a.h += 0.05 * Math.sin((t * Math.PI * 2) / 3.4 - 0.6) + 0.04 * Math.sin((t * Math.PI * 2) / 3.4 - 1.1);
    }
    if (t >= this.nextShift) {
      const r = this.random();
      this.shiftTo = r < 0.35 ? -1 : r < 0.7 ? 1 : 0;
      this.nextShift = t + 3 + this.random() * 4;
    }
    this.shiftX.target = this.shiftTo * 0.02 * this.sk.H;
    this.shiftLean.target = -this.shiftTo * 0.012;
    p.x += this.shiftX.step(dt);
    p.lean += this.shiftLean.step(dt);
    if (this.exprHold > 0) { this.exprHold -= dt; if (this.exprHold <= 0) this.heldExpr = null; }
  }

  // Typing, the expectant look after it, a tap's surprise. Small: the calm rule.
  _aware(dt, t, p) {
    const typing = t < this.typingUntil && !this.speaker.speaking;
    if (this.wasTyping && !typing && !this.speaker.speaking) this.expectantUntil = t + EXPECTANT;
    this.wasTyping = typing;
    this.face.blinkRate = typing ? 1.7 : 1;
    if (typing) {
      p.lookAt = this.typingTarget;
      if (this.typingTarget) {
        this.sk.toBody(this.typingTarget.x, this.typingTarget.y, this.v);
        p.lean += Math.sign(this.v[0]) * 0.02;
      }
      p.squash -= 0.012; p.y += 1.5;
      if (t >= this.nextTypingFace) {
        const r = this.random();
        if (r < 0.45) this.expression(r < 0.25 ? "tiny_smile" : "curious", 0.9);
        this.nextTypingFace = t + 2.5 + this.random() * 2;
      }
      if (!this.heldExpr) p.expr = "attentive";
    } else if (t < this.expectantUntil) {
      p.look = [0, -0.14];
      p.expr = "expectant";
      p.y -= 1;
    }
    p.nod += 2.4 * this.nodKick;
    this.nodKick *= Math.exp(-dt / 0.12);
    if (t < this.surpriseUntil) { p.expr = "surprised"; p.squash += 0.03; }
  }

  // Idle behaviours when nobody is doing anything; a yawn after a long quiet.
  _idle(t) {
    const busy = this.actions.some((a) => a.def.kind !== "idle") || this.speaker.speaking ||
      t < this.typingUntil || t < this.expectantUntil || t - this.pointerAt < POINTER_FRESH;
    if (busy) { this.lastActivity = t; return; }
    if (this.actions.length || t - this.lastActivity < IDLE_AFTER) return;
    if (t - this.lastActivity > YAWN_AFTER && !this.yawned) {
      this.yawned = true;
      this.lastIdle = "yawn";
      this.play("yawn");
      this.nextIdle = t + ACTIONS.yawn.dur + IDLE_GAP[0];
      return;
    }
    if (t < this.nextIdle) return;
    let name = this.lastIdle;
    const names = this.idleNames;
    for (let i = 0; i < 6 && name === this.lastIdle; i++) name = names[Math.floor(this.random() * names.length)];
    this.lastIdle = name;
    const opts = name === "shift_weight" ? { dir: this.random() < 0.5 ? -1 : 1 } : {};
    this.play(name, { ...opts, side: this.random() < 0.5 ? SIDE_R : SIDE_L });
    this.nextIdle = t + IDLE_GAP[0] + this.random() * (IDLE_GAP[1] - IDLE_GAP[0]);
  }

  _actions(dt, p) {
    const ctx = this._ctx || (this._ctx = this._makeCtx());
    let finished = false;
    for (const a of this.actions) {
      a.t += dt;
      const end = Math.min(a.dur, a.stopAt);
      const w = weight(a.t, a.dur, a.def.attack ?? 0.4, a.def.release ?? 0.45);
      a.w = a.stopAt < Infinity ? w * clamp((a.stopAt - a.t) / BLEND, 0, 1) : w;
      if (a.t >= end) { a.finished = finished = true; continue; }
      if (a.s === -1) { a.s = SIDE_R; a.def.run(a, p, ctx); a.s = -1; } else a.def.run(a, p, ctx);
    }
    if (finished) {
      for (const a of this.actions) if (a.finished) a.done();
      this.actions = this.actions.filter((a) => !a.finished);
    }
  }

  // Talking: the body bobs with the open vowels, a nod on each word, hand beats when excited.
  _talk(dt, t, p, E) {
    const v = this.speaker.viseme();
    this.face.viseme = v;
    const open = v ? MOUTH_OPEN[v] ?? 0.3 : 0;
    this.talkOpen = lerp(this.talkOpen || 0, open, 1 - Math.exp(-dt / 0.05));
    p.y -= (1.5 + 2.5 * E) * this.talkOpen;
    p.squash += 0.012 * this.talkOpen;
    p.nod += 2.2 * this.wordKick * (0.5 + E);
    this.wordKick *= Math.exp(-dt / 0.09);
    if (v && E > 0.6 && t > this.nextBeat && !this.actions.length) {
      this.play("beat", { side: this.random() < 0.5 ? SIDE_R : SIDE_L });
      this.nextBeat = t + 1.6 + this.random() * 2;
    }
  }

  _leaves(dt, p, turn) {
    const sk = this.sk;
    // Top of the body: its speed drives the stem; the stem drives the leaves. The stem and
    // leaves turn with the body, a little later (a spring).
    const topX = sk.body.x + sk.stem.node.x * Math.cos(sk.body.rotation) - sk.stem.node.y * Math.sin(sk.body.rotation);
    const topY = sk.body.y + sk.stem.node.y;
    const vx = this.hasPrevTop ? (topX - this._prevTop[0]) / Math.max(dt, 1e-3) : 0;
    const vy = this.hasPrevTop ? (topY - this._prevTop[1]) / Math.max(dt, 1e-3) : 0;
    this._prevTop[0] = topX; this._prevTop[1] = topY; this.hasPrevTop = true;
    this.stemTurn.target = turn;
    const st = this.stemTurn.step(dt);
    this.stemSpring.target = clamp(-vx * 0.0022, -0.45, 0.45);
    const sw = this.stemSpring.step(dt);
    sk.stem.node.rotation = sk.stem.restRot + sk.stemSlope + sw + (st - turn) * 0.35;
    const droop = p.droop;
    const [l, r, b] = this.leafSprings;
    if (p.leafPoke > 0.5 && !this.poked) { l.velocity += 6; r.velocity -= 4; b.velocity += 5; this.poked = true; }
    if (p.leafPoke < 0.1) this.poked = false;
    l.target = clamp(-this.stemSpring.velocity * 0.05 + vy * 0.0016, -0.6, 0.6) - droop * 0.4;
    r.target = clamp(-this.stemSpring.velocity * 0.05 - vy * 0.0016, -0.6, 0.6) + droop * 0.4;
    b.target = clamp(-this.stemSpring.velocity * 0.03, -0.4, 0.4) + droop * 0.15;
    sk.leafL.node.rotation = sk.leafL.restRot + l.step(dt);
    sk.leafR.node.rotation = sk.leafR.restRot + r.step(dt);
    sk.bud.node.rotation = sk.bud.restRot + b.step(dt);
    // Turning: the leaf on the far side foreshortens.
    sk.leafL.node.scale.x = sk.leafL.restScale * (1 - 0.3 * Math.max(0, st));
    sk.leafR.node.scale.x = sk.leafR.restScale * (1 - 0.3 * Math.max(0, -st));
  }

  // Heartbeat: lub-dub; faster when excited; the glowing heart and a soft glow pulse with it.
  _heart(dt, p, E) {
    const bpm = 62 + 58 * E + 30 * clamp(p.heart, 0, 1);
    this.heartPhase = (this.heartPhase + (dt * bpm) / 60) % 1;
    const ph = this.heartPhase;
    const pulse = Math.exp(-(((ph - 0.05) / 0.05) ** 2)) + 0.6 * Math.exp(-(((ph - 0.24) / 0.05) ** 2));
    const warm = clamp(0.55 + 0.35 * E + 0.4 * p.heart, 0.1, 1.2);
    const sk = this.sk, hr = this.rig.parts.heart;
    sk.heart.node.scale.set(hr.scale * (1 + 0.1 * pulse * (0.6 + 0.4 * warm)));
    sk.heartLit.alpha = clamp((0.2 + 0.8 * pulse) * warm, 0, 1);
    sk.heartDim.alpha = 1 - sk.heartLit.alpha * 0.6;
    sk.heartGlowFx.alpha = clamp((0.25 + 0.55 * pulse) * warm, 0, 1);
    const gs = (sk.heartDim.texture.width * 2.4) / 128;
    sk.heartGlowFx.scale.set(gs * (0.9 + 0.2 * pulse));
  }

  // Where Pip looks, -1..1 each way: an action's look, then its target, then an explicit
  // lookAt, then the pointer (while it moves), else the person in front (the centre).
  _lookDir(p) {
    const out = this._look;
    const target = p.lookAt || this.lookTarget || (this.t - this.pointerAt < POINTER_FRESH ? this.pointerPt : null);
    if (p.look) { out[0] = p.look[0]; out[1] = p.look[1]; return out; }
    if (!target || !this.life && !p.lookAt && !this.lookTarget) { out[0] = 0; out[1] = 0; return out; }
    const sk = this.sk;
    sk.fromBody(0, sk.rig.parts.eye.pos[1], this.v);
    const s = 220 * sk.root.scale.x;
    let dx = (target.x - this.v[0]) / s, dy = (target.y - this.v[1]) / s;
    const len = Math.hypot(dx, dy);
    if (len > 1) { dx /= len; dy /= len; }
    out[0] = dx; out[1] = dy;
    return out;
  }

  _face(dt, t, p, look) {
    const f = this.face, sk = this.sk;
    f.setExpression(p.expr || this.heldExpr || this.baseExpr);
    f.look[0] = look[0]; f.look[1] = look[1];
    f.lidFollow = p.lidFollow;
    f.mouthOverride = p.mouth;
    if (!this.life) { f.blinkAt = Infinity; f.nextSaccade = Infinity; f.saccade[0] = f.saccade[1] = 0; }
    f.update(dt, t);
    sk.face.y += p.nod;
  }

  // ---- helpers for actions ----------------------------------------------------------------
  _makeCtx() {
    const pip = this, sk = this.sk;
    const ik = {}, sh = [0, 0];
    return {
      sk, v: [0, 0],
      get handLen() { return pip.handLen; },
      get armLen() { return pip.armLen; },
      get board() { return pip.board; },
      arm(p, s, u, l, h, w, hand) {
        const a = p.arms[s];
        a.u = lerp(a.u, u, w); a.l = lerp(a.l, l, w); a.h = lerp(a.h, h, w);
        // The hand changes as soon as the move starts (wind-up included) and back at its end.
        if (hand && Math.abs(w) > 0.1 && Math.abs(w) >= a.hw) { a.hand = hand; a.hw = Math.abs(w); }
      },
      // IK to a wrist target. Out of reach: the shoulder slides a little toward it and the
      // body leans; the arm itself never stretches.
      armTo(p, s, tx, ty, h, w, hand) {
        sk.shoulder(s, sh);
        const dx = tx - sh[0], dy = ty - sh[1], d = Math.hypot(dx, dy), max = 0.97 * pip.armLen;
        if (d > max && w > 0) {
          const ex = d - max, slide = Math.min(ex, SHOULDER_SLIDE * pip.armLen);
          p.arms[s].sx += (dx / d) * slide * w; p.arms[s].sy += (dy / d) * slide * w;
          const bodyDx = s === SIDE_L ? -dx : dx;
          p.lean += Math.sign(bodyDx) * clamp((ex - slide) / (1.5 * sk.H), 0, 0.14) * w;
        }
        sk.armIK(s, tx, ty, ik);
        this.arm(p, s, ik.u, ik.l, h, w, hand);
      },
      // A canvas point in an arm's R-space body coordinates.
      targetR(g, s) {
        const o = this._tr || (this._tr = [0, 0]);
        if (!g) { o[0] = RIGHT * pip.armLen * 1.4; o[1] = sk.anchors.chest[1]; return o; }
        sk.toBody(g.x, g.y, o);
        if (s === SIDE_L) o[0] = -o[0];
        return o;
      },
      toR: (x, s) => (s === SIDE_L ? -x : x),
      penTip: (s) => pip._penTip(s),
      pathAt(path, k) { return pathAt(path, k, pip._pt); },
      near: (a, ref) => ref + wrapAngle(a - ref),
    };
  }

  _sideFor(g) {
    if (!g) return SIDE_R;
    this.sk.toBody(g.x, g.y, this.v);
    return this.v[0] * RIGHT >= 0 ? SIDE_R : SIDE_L;
  }

  // Where the pencil tip is now (canvas pixels), from the arm as drawn this frame.
  _penTip(s) {
    const sk = this.sk, a = sk.rest.arm, j = this.joints[s];
    const sh = sk.shoulder(s, this._t);
    const tip = sk.tips.pencil_hold || [0, 0];
    const u = j.u.value, l = j.l.value, h = l + j.h.value;
    let x = sh[0] + Math.cos(u) * a.l1 + Math.cos(l) * a.l2 + tip[0] * Math.cos(h) - tip[1] * Math.sin(h);
    const y = sh[1] + Math.sin(u) * a.l1 + Math.sin(l) * a.l2 + tip[0] * Math.sin(h) + tip[1] * Math.cos(h);
    if (s === SIDE_L) x = -x;
    sk.fromBody(x, y, this.v);
    return { x: this.v[0], y: this.v[1] };
  }
}

// The rest pose: the rig's arm angles, the hand keeping its angle to the forearm.
function resetPose(p, arm) {
  p.x = p.y = p.lift = p.lean = p.squash = p.bend = p.nod = p.heart = p.droop = 0;
  p.turn = p.footRoll = p.leafPoke = 0; p.lidFollow = 1; p.mouth = null;
  p.ink = -1; p.look = null; p.lookAt = null; p.expr = null;
  for (const a of p.arms) {
    a.u = arm.u; a.l = arm.l; a.h = arm.h; a.hand = null; a.hide = false; a.hw = 0; a.sx = a.sy = 0;
  }
}

function pathLength(path) {
  if (path._length !== undefined) return path._length;
  let n = 0;
  for (let i = 1; i < path.length; i++) n += Math.hypot(path[i].x - path[i - 1].x, path[i].y - path[i - 1].y);
  path._length = n;
  return n;
}

// The point a fraction k along a polyline (by length).
function pathAt(path, k, out) {
  if (!path || !path.length) { out.x = out.y = 0; return out; }
  const total = pathLength(path);
  let want = clamp(k, 0, 1) * total;
  for (let i = 1; i < path.length; i++) {
    const a = path[i - 1], b = path[i], d = Math.hypot(b.x - a.x, b.y - a.y);
    if (want <= d || i === path.length - 1) {
      const q = d ? clamp(want / d, 0, 1) : 0;
      out.x = a.x + (b.x - a.x) * q; out.y = a.y + (b.y - a.y) * q;
      return out;
    }
    want -= d;
  }
  out.x = path[0].x; out.y = path[0].y;
  return out;
}

// What Pip does for a server pose (gi_engine/playground/pip.py), with the acting energy:
// calm and small while the child explains, big at greetings, celebrations and mistakes.
export function actForTurn(pip, turn, { greeting = false, memoryTarget = null, chatTarget = null } = {}) {
  const { pose, why = "", count = null } = turn;
  // A greeting turns an ordinary listening turn into a wave; the engine's own cues come first.
  if (greeting && pose === "listening") { pip.excited(); pip.expression("big_smile", 3); return pip.play("wave"); }
  // The reply says a number the child taught: characters with counting hands show it.
  if (count && pip.canCount && (pose === "pointing" || pose === "listening")) {
    pip.setEnergy(0.6);
    pip.expression("happy", 2.5);
    return pip.play("count", { n: count });
  }
  switch (pose) {
    case "listening":
      pip.calm();
      if (/repeats what was just taught/.test(why)) { pip.expression("happy", 2.5); return pip.play("thumbs_up"); }
      return pip.play("listen", { target: chatTarget, dur: 3.5 });
    case "thinking":
      pip.calm();
      return pip.play("think", { dur: 3.2 });
    case "pointing":
      pip.setEnergy(0.6);
      return pip.play("point", { target: memoryTarget });
    case "celebrating":
      pip.excited();
      return /praise/.test(why) ? pip.play("clap") : pip.play("celebrate");
    case "forgetting":
      pip.setEnergy(0.6);
      return pip.play("forget");
    case "confused":
      if (/^not taught/.test(why)) { pip.setEnergy(0.6); return pip.play("not_taught"); }
      pip.excited();  // a clash or a mix-up: a mistake to notice
      return pip.play("confused");
    default:
      pip.calm();
      return Promise.resolve();
  }
}
