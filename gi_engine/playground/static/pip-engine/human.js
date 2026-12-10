// A human character in the body engine: the same life layer, awareness, acting rules and
// action library as Pip (pip.js), on a human skeleton (human-skeleton.js) and face
// (human-face.js). What is its own:
//   two views (front, 3/4 facing either way): turning swaps head, mouth, torso and limbs at the
//     midpoint, the hair and skirt spring after the swap;
//   speech: Kokoro's phonemes -> the 14 speech mouths (human-speech.js), head nods on stressed
//     words, brows lifting on stressed syllables, small shoulder moves, a breath between
//     sentences;
//   hands: art swapped per gesture, palm or back from the wrist's rotation; counting hands;
//   secondary motion: hair and skirt on springs, the torso following with a slight lag;
//   reduced motion (the system setting): smaller moves, no idle fidgets.

import { Pip } from "./pip.js";
import { HumanSkeleton } from "./human-skeleton.js";
import { HumanFace } from "./human-face.js";
import { planMouths, mouthAt, VISEME_MOUTH } from "./human-speech.js";
import { IDLE_NAMES } from "./actions.js";
import { SIDE_R, SIDE_L } from "./skeleton.js";
import { Spring, clamp, lerp } from "./math.js";

const PIP_ONLY_IDLE = ["look_leaf", "touch_leaf", "check_heart"];
export const HUMAN_IDLE = IDLE_NAMES.filter((n) => !PIP_ONLY_IDLE.includes(n));
const SWAP = 0.5, SWAP_HYST = 0.06;  // |turn| where the 3/4 view takes over
const SHOULDER_SLIDE = 0.1, HAND_POP = 0.06;
const POINTER_FRESH = 3.2;
const OPEN = { A: 1, O: 0.85, E: 0.6, UW: 0.45, I: 0.4, CH: 0.35, KT: 0.35, R: 0.4, S: 0.25, L: 0.4, TH: 0.3, FV: 0.15, MBP: 0, rest: 0 };
const REDUCED = 0.45;  // how much of each move reduced motion keeps

export class Human extends Pip {
  constructor(kit, rig, opts) {
    super(kit, rig, opts);
    this.idleNames = HUMAN_IDLE;
  }

  _build(kit) {
    this.pack = kit.pack;
    this.sk = new HumanSkeleton(kit);
    this.face = new HumanFace(this.sk, this.random);
    this.canCount = true;
    const sp = kit.pack.settings.springs;
    this.hairSpring = new Spring(0, sp.hair[0], sp.hair[1]);
    this.skirtSpring = new Spring(0, sp.skirt[0], sp.skirt[1]);
    this.torsoSpring = new Spring(0, sp.torso[0], sp.torso[1]);
    this.breathSpring = new Spring(0, 30, 9);
    this.viewName = "front"; this.facing = 1;
    this.plan = null; this.planFor = null; this.stressI = 0; this._m = { a: "rest", b: "rest", k: 1 };
    this.shoulderKick = [0, 0]; this.shoulderSide = 0;
    this.turnHold = null;  // a fixed turn (-1..1) for tests and the rig editor
    this.prevLower = null; this.prevHead = null;
    this.reduced = false;
    if (typeof matchMedia !== "undefined") {
      const mq = matchMedia("(prefers-reduced-motion: reduce)");
      this.reduced = mq.matches;
      mq.addEventListener?.("change", (e) => { this.reduced = e.matches; });
    }
  }

  setRig(rig) {
    this.rig = rig;
    this.sk.applyRig(rig);
    this.sk.setView(this.viewName, this.facing);
    this._viewChanged();
    const r = this.restArms;
    this.joints.forEach((j, s) => { j.u.snap(r[s].u); j.l.snap(r[s].l); j.h.snap(r[s].h - r[s].l); });
  }

  _viewChanged() {
    const sk = this.sk;
    this.armLen = sk.rest.arm.l1 + sk.rest.arm.l2;
    this.handLen = sk.handLen;
    this.restArms = sk.arms.map((a) => a.rest());
    this.handShown = ["", ""];
    const V = sk.view;
    sk.shadow.apply(V.shadowRig);
    this.prevLower = this.prevHead = null;
  }

  // ---- frame -----------------------------------------------------------------------------
  update(dtReal) {
    const dt = Math.min(dtReal, 0.05) * this.speed;
    if (dt <= 0) return;
    this.t += dt;
    const t = this.t, sk = this.sk, p = this.pose;
    this._reset(p);
    this.energy += (this.energyTarget - this.energy) * (1 - Math.exp(-dt / 0.6));
    const E = this.reduced ? Math.min(this.energy, 0.5) : this.energy;

    if (this.life) { this._life(dt, t, p, E); this._aware(dt, t, p); if (!this.reduced) this._idle(t); }
    this._actions(dt, p);
    if (this.life) this._talk(dt, t, p, E);
    if (this.reduced) {
      for (const k of ["x", "y", "lift", "lean", "bend", "nod", "squash"]) p[k] *= REDUCED;
    }

    // Where the character looks decides how far it turns (Pip's rule).
    const look = this._lookDir(p);
    let goal = p.turn;
    const turnMax = t < this.typingUntil ? 0.35 : 1;  // typing: a small turn (the calm rule)
    if (Math.abs(look[0]) > 0.45) goal += Math.sign(look[0]) * turnMax * clamp((Math.abs(look[0]) - 0.45) / 0.4, 0, 1);
    if (this.turnHold !== null) goal = this.turnHold;
    goal = clamp(goal, -1, 1);
    if (Math.abs(goal - this.turnGoal) > 0.3) this.turnSpring.velocity -= Math.sign(goal - this.turnGoal) * 0.7;
    this.turnGoal = goal;
    this.turnSpring.target = goal;
    const turn = this.turnHold !== null && !this.life ? goal : clamp(this.turnSpring.step(dt), -1.1, 1.1);
    this._turnTo(turn);
    const V = sk.view, S = V.scale, m = sk.mirror;

    // Body: jumps lift everything; the torso, head and arms follow the hips with a slight lag.
    const crouch = p.squash < 0 ? -p.squash * 10 : 0;
    sk.body.position.set(0, -V.ground * S + p.lift);
    this.torsoSpring.target = p.lean + p.bend * 0.8;
    const lean = this.life ? this.torsoSpring.step(dt) : p.lean;
    const uy = (p.y + crouch) / S, ux = p.x / S;
    const breath = clamp(p.squash, -0.12, 0.12) * 0.5;
    sk.placeFrames(ux, uy, lean, ux * 0.45, uy * 0.5, p.lean * 0.25, breath);
    sk.plantLegs(Math.max(0, -p.lift) * 0.12);
    const squeeze = 1 - 0.07 * clamp(1 - Math.abs(Math.abs(turn) - SWAP) / 0.25, 0, 1);
    V.container.scale.set(m * squeeze, 1);

    // Arms through the joint springs; shoulders slide a little toward far targets.
    const maxSlide = SHOULDER_SLIDE * this.armLen;
    for (const s of [SIDE_R, SIDE_L]) {
      const j = this.joints[s], a = p.arms[s];
      const slide = Math.hypot(a.sx, a.sy), k = slide > maxSlide ? maxSlide / slide : 1;
      sk.slideShoulder(s, a.sx * k, a.sy * k - this.shoulderLift(s));
      j.u.target = a.u; j.l.target = a.l; j.h.target = a.h - a.l;
      const l = j.l.step(dt), u = j.u.step(dt), h = l + j.h.step(dt);
      sk.setArm(s, u, l, h);
      const hand = sk.hand(s);
      if (!hand) continue;
      const want = a.hand || "relaxed";
      hand.choose(want, h);
      const key = hand.artKey(want) || hand.artKey("relaxed");
      if (key && key !== this.handShown[s]) {
        hand.showHand(hand.artKey(want) ? want : "relaxed");
        if (this.handShown[s]) this.handPop[s] = 1;
        this.handShown[s] = key;
      }
      this.handPop[s] *= Math.exp(-dt / 0.08);
      hand.node.scale.set(hand.restScale * (1 + HAND_POP * this.handPop[s]));
      hand.node.visible = !a.hide;
    }

    // Shadow: shrinks and fades as the character leaves the ground.
    const up = clamp(-p.lift / 120, 0, 0.6), sr = V.shadowRig;
    if (sr) {
      sk.shadow.node.position.set(p.x * 0.4, 0);
      sk.shadow.node.scale.set(sr.scale * S * (1 - up), sr.scale * S * (1 - up));
      sk.shadow.node.alpha = 1 - up * 0.8;
    }

    this._secondary(dt, p, V, m);
    this._face(dt, t, p, look);
    // Turning blend: the face drifts toward the turn before the swap and settles after it.
    const a = Math.abs(turn), hw = (V.head.sprite?.texture.width || 200);
    if (V.name === "front") V.face.x += m * turn * 0.05 * hw;
    else V.face.x += (1 - clamp((a - SWAP) / SWAP, 0, 1)) * 0.05 * hw;
    if (p.ink >= 0 && this.onInk) { const tip = this._penTip(p.ink); if (tip) this.onInk(tip); }
  }

  // The rest pose of the view shown (each arm chain has its own).
  _reset(p) {
    p.x = p.y = p.lift = p.lean = p.squash = p.bend = p.nod = p.heart = p.droop = 0;
    p.turn = p.footRoll = p.leafPoke = 0; p.lidFollow = 1; p.mouth = null;
    p.ink = -1; p.look = null; p.lookAt = null; p.expr = null;
    p.arms.forEach((a, s) => {
      const r = this.restArms[s];
      a.u = r.u; a.l = r.l; a.h = r.h; a.hand = null; a.hide = false; a.hw = 0; a.sx = a.sy = 0;
    });
  }

  // Swap views at the midpoint of a turn; the hair and skirt lag behind the swap.
  _turnTo(turn) {
    const a = Math.abs(turn);
    let view = this.viewName;
    if (view === "front" && a > SWAP + SWAP_HYST) view = "q";
    else if (view === "q" && a < SWAP - SWAP_HYST) view = "front";
    const facing = turn > 0 ? -1 : 1;  // the 3/4 art faces left: mirror it to face right
    if (view === this.viewName && (view === "front" || facing === this.facing)) return;
    const toward = Math.sign(this.turnSpring.velocity) || (turn > 0 ? 1 : -1);
    this.viewName = view; this.facing = facing;
    this.sk.setView(view, facing);
    this._viewChanged();
    this.hairSpring.value -= toward * 0.16; this.hairSpring.velocity -= toward * 1.2;
    this.skirtSpring.value -= toward * 0.1; this.skirtSpring.velocity -= toward * 0.8;
  }

  // Hair and skirt: springs driven by how fast the head and hips move.
  _secondary(dt, p, V, m) {
    const g = V.head.node.getGlobalPosition();
    const vx = this.prevHead ? (g.x - this.prevHead.x) / Math.max(dt, 1e-3) : 0;
    const vy = this.prevHead ? (g.y - this.prevHead.y) / Math.max(dt, 1e-3) : 0;
    this.prevHead = { x: g.x, y: g.y };
    const k = 1 / Math.max(0.2, this.root.scale.x);
    this.hairSpring.target = clamp(-vx * k * 0.0012 + Math.abs(vy) * k * 0.0002 * Math.sign(-vx || 1), -0.22, 0.22);
    const hair = this.life ? this.hairSpring.step(dt) : 0;
    for (const h of [V.hairBack, V.hairFront]) h.node.rotation = h.restRot + m * hair;
    const lg = V.frames.lower.getGlobalPosition();
    const lvx = this.prevLower ? (lg.x - this.prevLower.x) / Math.max(dt, 1e-3) : 0;
    const lvy = this.prevLower ? (lg.y - this.prevLower.y) / Math.max(dt, 1e-3) : 0;
    this.prevLower = { x: lg.x, y: lg.y };
    this.skirtSpring.target = clamp(-lvx * k * 0.0015, -0.2, 0.2);
    const sk = this.life ? this.skirtSpring.step(dt) : 0;
    const swing = V.skirt ? 1 : 0.25;  // shorts barely move
    V.hips.node.rotation = V.hips.restRot + m * sk * swing;
    const flare = V.skirt ? clamp(lvy * k * 0.0004, -0.05, 0.08) : 0;
    V.hips.node.scale.set(V.hips.restScale * (1 + flare), V.hips.restScale * (1 - flare * 0.4));
  }

  // Speech body language. With Kokoro's phonemes: the 14 mouths with coarticulation, nods on
  // stressed words, brows on stressed syllables, small shoulder moves, a breath at pauses and
  // between sentences. With the browser's voice: its visemes and word boundaries.
  _talk(dt, t, p, E) {
    const sp = this.speaker;
    let speech = null, pause = false;
    if (sp.speaking && sp.phones) {
      if (this.planFor !== sp.phones) { this.plan = planMouths(sp.phones, sp.partMs); this.planFor = sp.phones; this.stressI = 0; }
      const ms = sp.elapsed();
      speech = mouthAt(this.plan.keys, ms, this._m);
      const st = this.plan.stress;
      while (this.stressI < st.length && st[this.stressI].t <= ms + 30) {
        const w = st[this.stressI++].w;
        this.face.browKick = Math.max(this.face.browKick, w);
        if (w >= 1) {
          this.wordKick = 1;
          this.shoulderSide ^= 1;
          this.shoulderKick[this.shoulderSide] = 1;
        }
      }
      pause = this.plan.pauses.some((x) => ms >= x.t0 && ms < x.t1) || ms > sp.partMs;
    } else if (sp.speaking) {
      const v = sp.viseme();
      if (v === null) pause = true;
      else { const mth = VISEME_MOUTH[v] || "rest"; speech = { a: mth, b: mth, k: 1 }; }
    }
    this.face.speech = speech;
    const open = speech ? lerp(OPEN[speech.a] ?? 0.3, OPEN[speech.b] ?? 0.3, speech.k) : 0;
    this.talkOpen = lerp(this.talkOpen || 0, open, 1 - Math.exp(-dt / 0.05));
    p.y -= (0.6 + 1.4 * E) * this.talkOpen;
    p.nod += 2.4 * this.wordKick * (0.5 + E);
    this.wordKick *= Math.exp(-dt / 0.1);
    for (const s of [0, 1]) this.shoulderKick[s] *= Math.exp(-dt / 0.18);
    // A breath in at pauses and between sentences: the chest and shoulders rise a little.
    this.breathSpring.target = sp.speaking && pause ? 1 : 0;
    this.breathNow = this.breathSpring.step(dt);
    p.squash += 0.035 * this.breathNow;
    p.y -= 1.2 * this.breathNow;
    if (speech && E > 0.6 && t > this.nextBeat && !this.actions.length) {
      this.play("beat", { side: this.random() < 0.5 ? SIDE_R : SIDE_L });
      this.nextBeat = t + 1.6 + this.random() * 2;
    }
  }

  // How far a shoulder rises now (frame pixels): stressed words, breaths, a droop lowers both.
  shoulderLift(s) {
    const H = this.sk.H;
    return H * (0.012 * this.shoulderKick[s] + 0.008 * (this.breathNow || 0) - 0.02 * this.pose.droop);
  }

  _face(dt, t, p, look) {
    const f = this.face, V = this.sk.view;
    f.setExpression(p.expr || this.heldExpr || this.baseExpr);
    f.look[0] = look[0]; f.look[1] = look[1];
    f.lidFollow = p.lidFollow;
    f.mouthOverride = p.mouth;
    if (!this.life) { f.blinkAt = Infinity; f.nextSaccade = Infinity; f.saccade[0] = f.saccade[1] = 0; }
    f.update(dt, t);
    // A nod pitches the head: it dips and the face slides down a little more. A droop hangs it.
    const hs = V.head.restScale;
    V.head.node.y += p.nod * 1.1 + p.droop * 0.04 * this.sk.H;
    V.face.y = (p.nod * 0.6) / hs;
    V.head.node.rotation = V.head.restRot + this.sk.mirror * (p.bend * 0.8 - p.droop * 0.05);
  }

  // Where the eyes look, -1..1 each way (Pip's rule, from this character's eyes).
  _lookDir(p) {
    const out = this._look;
    const target = p.lookAt || this.lookTarget || (this.t - this.pointerAt < POINTER_FRESH ? this.pointerPt : null);
    if (p.look) { out[0] = p.look[0]; out[1] = p.look[1]; return out; }
    if (!target || (!this.life && !p.lookAt && !this.lookTarget)) { out[0] = 0; out[1] = 0; return out; }
    const e = this.sk.anchors.eye;
    this.sk.fromBody(e[0], e[1], this.v);
    const s = 260 * this.root.scale.x;
    let dx = (target.x - this.v[0]) / s, dy = (target.y - this.v[1]) / s;
    const len = Math.hypot(dx, dy);
    if (len > 1) { dx /= len; dy /= len; }
    out[0] = dx; out[1] = dy;
    return out;
  }

  _penTip(s) { return this.sk.tipGlobal(s, "pencil_hold"); }

  // Show a fixed view (rig editor, tests): "front", "q" (3/4 facing left) or "q-right".
  // The body stands on the ground only after an update: measure it placed.
  fit(w, h, margin) {
    this.update(0.0001);
    super.fit(w, h, margin);
  }

  showView(name) {
    const turn = name === "front" ? 0 : name === "q" ? -1 : 1;
    this.turnHold = turn;
    this.turnSpring.snap(turn); this.turnGoal = turn;
    this._turnTo(turn);
  }
}
