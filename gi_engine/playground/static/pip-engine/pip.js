// Pip's body engine: loads the kit and the rig, builds the skeleton, and runs the life layer
// (breathing, heartbeat, blinks, saccades, look-at, springy leaves, weight shifts), the face,
// lip sync and the actions, every frame.
//
//   const kit = await loadKit();
//   const { rig } = await loadRig(kit);
//   const pip = new Pip(kit, rig);
//   app.stage.addChild(pip.root); app.ticker.add((tk) => pip.update(tk.deltaMS / 1000));
//   pip.play("wave"); pip.expression("happy"); pip.say("Hello!", "en");

import { Application, Texture } from "../vendor/pixi-8.23.0.min.mjs";
import { imageList, RIGHT } from "./parts.js";
import { analyse, autoRig, completeRig } from "./autorig.js";
import { Skeleton, SIDE_R, SIDE_L } from "./skeleton.js";
import { Face, EXPRESSIONS } from "./face.js";
import { Speaker } from "./lipsync.js";
import { ACTIONS, weight } from "./actions.js";
import { Spring, clamp, lerp, rng, wrapAngle } from "./math.js";

export { EXPRESSIONS } from "./face.js";
export { ACTION_NAMES } from "./actions.js";

const CALM = 0.3, EXCITED = 1;
const KIT_FETCHES = 6;  // images loaded at a time
const MOUTH_OPEN = { A: 1, O: 0.9, E: 0.6, U: 0.5, I: 0.35, L: 0.3, TH: 0.3, FV: 0.2, MBP: 0, rest: 0 };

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
    look: null, lookAt: null, expr: null,
    arms: [0, 1].map(() => ({ u: 0, l: 0, h: 0, hand: null, hide: false, hw: 0 })),
  };
}

export class Pip {
  constructor(kit, rig, { seed = 7, life = true } = {}) {
    this.kit = kit;
    this.random = rng(seed);
    this.life = life;
    this.sk = new Skeleton(kit.tex);
    this.root = this.sk.root;
    this.face = new Face(this.sk, this.random);
    this.speaker = new Speaker();
    this.speaker.onWord = () => { this.wordKick = 1; };
    this.speed = 1;
    this.energy = CALM; this.energyTarget = CALM;
    this.baseExpr = "neutral";
    this.exprHold = 0;
    this.lookTarget = null;
    this.actions = [];
    this.t = 0;
    this.pose = newPose();
    this.onInk = null;
    this.wordKick = 0;
    this.v = [0, 0]; this._t = [0, 0]; this._ik = {}; this._pt = { x: 0, y: 0 };
    // Springs: joints (overlap and follow-through), weight shift, stem and leaves.
    const js = (k, c) => new Spring(0, k, c);
    this.joints = [0, 1].map(() => ({ u: js(240, 21), l: js(190, 17), h: js(150, 13) }));
    this.shiftX = new Spring(0, 14, 7); this.shiftLean = new Spring(0, 14, 7);
    this.stemSpring = new Spring(0, 90, 7); this.leafSprings = [new Spring(0, 70, 5), new Spring(0, 70, 5), new Spring(0, 80, 6)];
    this.heartPhase = 0;
    this.nextShift = 2; this.shiftTo = 0;
    this.nextWander = 1.5; this.wander = [0, 0];
    this.nextBeat = 2;
    this.prevTop = null;
    this.handPop = [0, 0]; this.handShown = ["relaxed", "relaxed"];
    this.setRig(rig);
  }

  setRig(rig) {
    this.rig = rig;
    this.sk.applyRig(rig);
    const a = this.sk.rest.arm;
    this.armLen = a.l1 + a.l2;
    const relaxed = this.kit.tex.hand_relaxed;
    this.handLen = relaxed ? relaxed.height * a.sHand : 40;
    for (const j of this.joints) { j.u.snap(a.u); j.l.snap(a.l); j.h.snap(a.h); }
    this.prevTop = null;
  }

  // ---- public API ------------------------------------------------------------------------
  play(name, opts = {}) {
    const def = ACTIONS[name];
    if (!def) return Promise.resolve();
    // One action per arm: a new one replaces any that uses the same arm.
    let side = def.side === "R" ? (opts.side ?? SIDE_R) : def.side === "both" ? -1 : this._sideFor(opts.target || (opts.path && opts.path[0]));
    if (opts.path) opts.pathLength = pathLength(opts.path);
    const dur = opts.dur || (def.length ? def.length(opts) : def.dur);
    for (const old of this.actions) {
      if (old.s === -1 || side === -1 || old.s === side || old.name === name) old.stopAt = Math.min(old.stopAt, old.t + 0.35);
    }
    return new Promise((done) => {
      this.actions.push({ name, def, opts, s: side, t: 0, dur, stopAt: Infinity, e: this.energy, w: 0, done });
    });
  }

  stopAll() { for (const a of this.actions) a.stopAt = Math.min(a.stopAt, a.t + 0.3); }

  expression(name, hold = 0) {
    if (!EXPRESSIONS[name]) return;
    if (hold > 0) { this.heldExpr = name; this.exprHold = hold; } else this.baseExpr = name;
  }

  // Energy: calm and small while the child explains, big at greetings, celebrations, mistakes.
  setEnergy(e) { this.energyTarget = clamp(e, 0, 1); }
  calm() { this.setEnergy(CALM); }
  excited() { this.setEnergy(EXCITED); }

  lookAt(point) { this.lookTarget = point; }

  say(text, lang = "en", { silent = false } = {}) {
    this.speaker.lang = lang;
    return silent ? this.speaker.mime(text, lang) : this.speaker.speak(text, lang);
  }
  stopSpeaking() { this.speaker.stop(); }

  // Pip's size on screen: fit the rest pose into w x h, feet on the bottom margin.
  fit(w, h, margin = 0.06) {
    const keep = [this.root.x, this.root.y, this.root.scale.x];
    this.root.position.set(0, 0); this.root.scale.set(1);
    const b = this.root.getLocalBounds();
    const s = Math.min((w * (1 - 2 * margin)) / b.width, (h * (1 - 2 * margin)) / b.height);
    this.root.scale.set(s);
    this.root.position.set(w / 2 - (b.x + b.width / 2) * s, h * (1 - margin) - (b.y + b.height) * s);
    return keep;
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

    if (this.life) this._life(dt, t, p, E);
    this._actions(dt, p);
    if (this.life) this._talk(dt, t, p, E);

    // Body.
    const rest = sk.rest;
    sk.body.position.set(p.x, -sk.ground + p.y + p.lift + (p.squash < 0 ? -p.squash * 10 : 0));
    sk.body.rotation = p.lean;
    sk.deform(p.squash, p.bend);

    // Arms through the joint springs.
    for (const s of [SIDE_R, SIDE_L]) {
      const j = this.joints[s], a = p.arms[s];
      j.u.target = a.u; j.l.target = a.l; j.h.target = a.h;
      sk.setArm(s, j.u.step(dt), j.l.step(dt), j.h.step(dt));
      const want = a.hand || "relaxed";
      const fam = sk.arms[s].end;
      if (want !== this.handShown[s] && fam.show(want)) { this.handShown[s] = want; this.handPop[s] = 1; }
      this.handPop[s] *= Math.exp(-dt / 0.08);
      const hs = this.rig.parts.hand.scale * (1 + 0.14 * this.handPop[s]);
      fam.node.scale.set(hs);
      fam.node.visible = !a.hide;
    }

    // Legs: feet stay planted (carried up a little in a jump).
    const g = rest.leg;
    for (const s of [SIDE_R, SIDE_L]) {
      const ax = s === SIDE_L ? -g.ankle[0] : g.ankle[0];
      const ay = g.ankle[1] - sk.ground + p.lift * 0.88;
      const bx = ax - sk.body.x, by = ay - sk.body.y;
      const c = Math.cos(-p.lean), sn = Math.sin(-p.lean);
      let lx = bx * c - by * sn;
      const ly = bx * sn + by * c;
      if (s === SIDE_L) lx = -lx;
      sk.legIK(s, lx, ly, s === SIDE_L ? g.h + p.lean : g.h - p.lean);
    }

    // Shadow: shrinks and fades as Pip leaves the ground.
    const up = clamp(-p.lift / 120, 0, 0.6);
    const sr = this.rig.parts.shadow;
    if (sr) {
      sk.shadow.node.scale.set(sr.scale * (1 - up) * (1 + 0.04 * p.squash * -1), sr.scale * (1 - up));
      sk.shadow.node.alpha = 1 - up * 0.8;
      sk.shadow.node.x = sr.pos[0] + p.x * 0.6;
    }

    this._leaves(dt, p);
    this._heart(dt, p, E);
    this._face(dt, t, p);
    if (p.ink >= 0 && this.onInk) this.onInk(this._penTip(p.ink));
  }

  // Breathing, weight shifts, idle wander of the eyes.
  _life(dt, t, p, E) {
    const br = Math.sin((t * Math.PI * 2) / 3.4);
    p.squash += 0.012 * br * (0.7 + 0.6 * E);
    p.y -= 1.1 * br;
    p.bend += 0.01 * Math.sin((t * Math.PI * 2) / 5.3) * (0.6 + 0.6 * E);
    for (const s of [SIDE_R, SIDE_L]) {
      const a = p.arms[s];
      a.u += 0.03 * br * (s === SIDE_R ? 1 : 1);
      a.l += 0.05 * Math.sin((t * Math.PI * 2) / 3.4 - 0.6);
      a.h += 0.06 * Math.sin((t * Math.PI * 2) / 3.4 - 1.1);
    }
    if (t >= this.nextShift) {
      const r = this.random();
      this.shiftTo = r < 0.35 ? -1 : r < 0.7 ? 1 : 0;
      this.nextShift = t + 3 + this.random() * 4;
    }
    this.shiftX.target = this.shiftTo * 0.03 * this.sk.H;
    this.shiftLean.target = -this.shiftTo * 0.02;
    p.x += this.shiftX.step(dt);
    p.lean += this.shiftLean.step(dt);
    if (t >= this.nextWander) {
      const r = this.random();
      this.wander = r < 0.4 ? [0, 0] : [(this.random() - 0.5) * 0.9, (this.random() - 0.5) * 0.5];
      this.nextWander = t + 1.5 + this.random() * 3.5;
    }
    if (this.exprHold > 0) { this.exprHold -= dt; if (this.exprHold <= 0) this.heldExpr = null; }
  }

  _actions(dt, p) {
    const ctx = this._ctx || (this._ctx = this._makeCtx());
    for (const a of this.actions) {
      a.t += dt;
      const end = Math.min(a.dur, a.stopAt);
      a.w = a.stopAt < a.dur && a.t > a.stopAt - 0.35
        ? weight(a.t, a.dur, a.def.attack ?? 0.45, a.def.release ?? 0.45) * clamp((a.stopAt - a.t) / 0.35, 0, 1)
        : weight(a.t, a.dur, a.def.attack ?? 0.45, a.def.release ?? 0.45);
      if (a.t >= end) { a.finished = true; continue; }
      if (a.s === -1) { a.s = SIDE_R; a.def.run(a, p, ctx); a.s = -1; } else a.def.run(a, p, ctx);
    }
    if (this.actions.some((a) => a.finished)) {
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

  _leaves(dt, p) {
    const sk = this.sk;
    // Top of the body: its sideways speed drives the stem; the stem drives the leaves.
    const topX = sk.body.x + sk.stem.node.x * Math.cos(sk.body.rotation) - sk.stem.node.y * Math.sin(sk.body.rotation);
    const topY = sk.body.y + sk.stem.node.y;
    const vx = this.prevTop ? (topX - this.prevTop[0]) / Math.max(dt, 1e-3) : 0;
    const vy = this.prevTop ? (topY - this.prevTop[1]) / Math.max(dt, 1e-3) : 0;
    this.prevTop = [topX, topY];
    this.stemSpring.target = clamp(-vx * 0.0022, -0.45, 0.45);
    const st = this.stemSpring.step(dt);
    sk.stem.node.rotation = sk.stem.restRot + sk.stemSlope + st;
    const droop = p.droop;
    const [l, r, b] = this.leafSprings;
    l.target = clamp(-this.stemSpring.velocity * 0.05 + vy * 0.0016, -0.6, 0.6) - droop * 0.4;
    r.target = clamp(-this.stemSpring.velocity * 0.05 - vy * 0.0016, -0.6, 0.6) + droop * 0.4;
    b.target = clamp(-this.stemSpring.velocity * 0.03, -0.4, 0.4) + droop * 0.15;
    sk.leafL.node.rotation = sk.leafL.restRot + l.step(dt);
    sk.leafR.node.rotation = sk.leafR.restRot + r.step(dt);
    sk.bud.node.rotation = sk.bud.restRot + b.step(dt);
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

  _face(dt, t, p) {
    const f = this.face, sk = this.sk;
    f.setExpression(p.expr || this.heldExpr || this.baseExpr);
    const target = p.lookAt || this.lookTarget;
    if (p.look) { f.look[0] = p.look[0]; f.look[1] = p.look[1]; }
    else if (target) {
      const e = sk.rig.parts.eye.pos;
      sk.fromBody(0, e[1], this.v);
      const s = 220 * sk.root.scale.x;
      let dx = (target.x - this.v[0]) / s, dy = (target.y - this.v[1]) / s;
      const len = Math.hypot(dx, dy);
      if (len > 1) { dx /= len; dy /= len; }
      f.look[0] = dx; f.look[1] = dy;
    } else if (this.life) { f.look[0] = this.wander[0]; f.look[1] = this.wander[1]; }
    else { f.look[0] = 0; f.look[1] = 0; }
    if (!this.life) { f.blinkAt = Infinity; f.nextSaccade = Infinity; f.saccade[0] = f.saccade[1] = 0; }
    f.update(dt, t);
    sk.face.y += p.nod;
  }

  // ---- helpers for actions ----------------------------------------------------------------
  _makeCtx() {
    const pip = this, sk = this.sk;
    const ik = {};
    return {
      sk, v: [0, 0],
      get handLen() { return pip.handLen; },
      get armLen() { return pip.armLen; },
      arm(p, s, u, l, h, w, hand) {
        const a = p.arms[s];
        a.u = lerp(a.u, u, w); a.l = lerp(a.l, l, w); a.h = lerp(a.h, h, w);
        if (hand && w > 0.35 && w >= a.hw) { a.hand = hand; a.hw = w; }
      },
      armTo(p, s, tx, ty, h, w, hand) {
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
    const u = j.u.value, l = j.l.value, h = j.h.value;
    let x = sh[0] + Math.cos(u) * a.l1 + Math.cos(l) * a.l2 + tip[0] * Math.cos(h) - tip[1] * Math.sin(h);
    const y = sh[1] + Math.sin(u) * a.l1 + Math.sin(l) * a.l2 + tip[0] * Math.sin(h) + tip[1] * Math.cos(h);
    if (s === SIDE_L) x = -x;
    sk.fromBody(x, y, this.v);
    return { x: this.v[0], y: this.v[1] };
  }
}

function resetPose(p, arm) {
  p.x = p.y = p.lift = p.lean = p.squash = p.bend = p.nod = p.heart = p.droop = 0;
  p.ink = -1; p.look = null; p.lookAt = null; p.expr = null;
  for (const a of p.arms) { a.u = arm.u; a.l = arm.l; a.h = arm.h; a.hand = null; a.hide = false; a.hw = 0; }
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
  const { pose, why = "" } = turn;
  // A greeting turns an ordinary listening turn into a wave; the engine's own cues come first.
  if (greeting && pose === "listening") { pip.excited(); pip.expression("big_smile", 3); return pip.play("wave"); }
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
