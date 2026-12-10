// A human character's face: Pip's expressions (face.js) on the kit's layers. Eye whites,
// irises, lids, brows, blush and cheek lifts are separate layers; blinks are a skin-coloured lid
// drawn in code that slides over the eye white (the kit's lids give the half and squint
// shapes). Lids follow the pupils; blinks come at random, sometimes double; small saccades;
// brows lift on stressed syllables. The mouth is a lower-face patch: speech owns it, otherwise
// the expression (or an action) picks it, and changes blend.

import { SIDE_R, SIDE_L } from "./skeleton.js";
import { EXPRESSIONS } from "./face.js";
import { clamp } from "./math.js";

const D = Math.PI / 180;
// Pip's mouth names and shapes this kit may lack -> what stands in.
const MOUTH_ALIAS = { closed: "rest", U: "UW" };
const MOUTH_FALLBACK = { sad: "worried", worried: "rest", thinking: "rest", smile_big: "smile_small",
  laugh: "smile_big", surprised: "O", smile_small: "rest", CH: "S", KT: "E", R: "UW", S: "E", TH: "E", L: "E",
  FV: "MBP", UW: "O", I: "E", O: "A", E: "A", A: "rest", MBP: "rest" };
// Some expressions read better with these kit mouths and brows.
const HUMAN_MOUTH = { focused: "thinking", writing: "thinking", forget: "sad" };

const pick = (v, side) => (Array.isArray(v) ? v[side] : v);
const ease = (dt, tau) => 1 - Math.exp(-dt / tau);

function blinkCurve(b) {  // closes in 60 ms, opens in 100 ms
  if (b < 0) return 0;
  if (b < 0.06) return b / 0.06;
  if (b < 0.08) return 1;
  if (b < 0.18) return 1 - (b - 0.08) / 0.1;
  return 0;
}

export class HumanFace {
  constructor(sk, random) {
    this.sk = sk; this.random = random;
    this.expr = EXPRESSIONS.neutral; this.exprName = "neutral";
    this.s = [0, 1].map(() => ({ browY: 0, browRot: 0, open: 1, blush: 0.25, cheek: 0, pupil: 1, lower: 0 }));
    this.gaze = [0, 0]; this.head = [0, 0]; this.look = [0, 0]; this.saccade = [0, 0];
    this.nextSaccade = 0.5; this.blinkAt = 2; this.blinkT = -1; this.blinkDouble = false; this.blinkRate = 1;
    this.lidFollow = 1;
    this.mouthOverride = null;
    this.speech = null;     // { a, b, k } while speaking (EMOTION resolved here)
    this.browKick = 0;      // 0..1: a stressed syllable lifts the brows
    this.blink = 0;
    this.mouthCur = "rest"; this.mouthPrev = "rest"; this.mouthK = 1;
  }

  setExpression(name) {
    if (!EXPRESSIONS[name] || name === this.exprName) return;
    this.exprName = name; this.expr = EXPRESSIONS[name];
  }
  blinkNow() { this.blinkT = 0; this.blinkDouble = false; }

  // The expression's own mouth, in this kit's names.
  restMouth() {
    return HUMAN_MOUTH[this.exprName] || this.expr.mouth || "rest";
  }
  variant(v) {
    const m = this.sk.view.mouth;
    v = MOUTH_ALIAS[v] || v;
    for (let i = 0; i < 6 && v && !m.has(v); i++) v = MOUTH_FALLBACK[v];
    return v && m.has(v) ? v : "rest";
  }

  update(dt, t) {
    const e = this.expr, sk = this.sk, V = sk.view;

    // Blinks every 2-6 s (more often when blinkRate > 1), sometimes a double blink.
    let blink = 0;
    if (this.blinkT < 0 && t >= this.blinkAt) { this.blinkT = 0; this.blinkDouble = this.random() < 0.2; }
    if (this.blinkT >= 0) {
      this.blinkT += dt;
      const b = this.blinkT, one = 0.18;
      blink = blinkCurve(b) + (this.blinkDouble ? blinkCurve(b - one - 0.06) : 0);
      if (b > (this.blinkDouble ? 2 * one + 0.1 : one)) {
        this.blinkT = -1;
        this.blinkAt = t + (2 + this.random() * 4) / this.blinkRate;
      }
    }
    this.blink = blink;
    // Saccades: small quick jumps around where the eyes look.
    if (t >= this.nextSaccade) {
      this.saccade[0] = (this.random() - 0.5) * 0.2;
      this.saccade[1] = (this.random() - 0.5) * 0.12;
      this.nextSaccade = t + 0.35 + this.random() * 1.9;
    }
    const k = ease(dt, 0.04), kh = ease(dt, 0.22);
    for (let i = 0; i < 2; i++) {
      this.gaze[i] += (clamp(this.look[i] + this.saccade[i], -1, 1) - this.gaze[i]) * k;
      this.head[i] += (this.look[i] - this.head[i]) * kh;
    }
    const [gx, gy] = this.gaze;
    this.browKick *= Math.exp(-dt / 0.16);

    const kk = ease(dt, 0.09);
    for (const side of [SIDE_R, SIDE_L]) {
      const s = this.s[side];
      s.browY += ((pick(e.browY, side) || 0) - s.browY) * kk;
      s.browRot += ((pick(e.tilt, side) || 0) * D - s.browRot) * kk;
      s.open += ((pick(e.open, side) ?? 1) - s.open) * kk;
      s.blush += ((e.blush ?? 0.25) - s.blush) * kk;
      s.cheek += ((e.cheek ?? 0) - s.cheek) * kk;
      s.pupil += ((e.pupil ?? 1) - s.pupil) * kk;
      s.lower += ((e.lower ? 1 : 0) - s.lower) * kk;
    }

    // The eyes of the view shown. In the mirrored 3/4 view the near and far eyes swap sides.
    const m = sk.mirror;
    for (const eye of V.eyes) {
      if (!eye.ok) continue;
      const side = m > 0 ? eye.side : 1 - eye.side;
      const s = this.s[side];
      const closedArt = pick(e.closed, side);
      // Lids follow the pupils: looking down lowers them, looking up lifts them.
      const open = s.open * (1 - 0.22 * this.lidFollow * Math.max(0, gy)) * (1 + 0.06 * Math.max(0, -gy));
      const half = e.lid === "half" && eye.lidUp.has("half");
      const shut = clamp(Math.max(half ? 0 : 1 - open, blink), 0, 1);
      eye.inner.visible = !closedArt;
      eye.closed.node.visible = !!closedArt;
      if (closedArt) eye.closed.show(closedArt);
      eye.lid.y = eye.openY + (eye.shutY - eye.openY) * shut;
      const lu = eye.lidUp;
      lu.node.visible = !closedArt;
      lu.show(half && blink < 0.5 ? "half" : "open");
      lu.node.y = eye.lidUpRest + (eye.shutY - eye.openY) * (half ? blink * 0.6 : shut) * 0.92;
      // Irises: the gaze inside the eye (screen direction, so mirrored with the view).
      eye.iris.node.position.set(eye.irisRest[0] + m * gx * 0.17 * eye.w, eye.irisRest[1] + gy * 0.12 * eye.h);
      eye.iris.node.scale.set(eye.iris.restScale * s.pupil);
      const ll = eye.lidLow;
      ll.node.visible = s.lower > 0.02 && !closedArt;
      if (ll.node.visible) {
        ll.show(e.lower || ll.current || "relaxed");
        for (const [, sp] of ll.list) sp.alpha = s.lower;
      }
      // Brows: the expression's shape; height from it, the eye's opening and stressed syllables.
      const br = eye.brow;
      const want = pick(e.brow, side) || "neutral";
      br.show(br.has(want) ? want : "neutral");
      const px = eye.h / 100;  // expression values are in Pip's eye pixels
      br.node.y = br.pos[1] + (s.browY - (open - 1) * 10) * px - this.browKick * 0.12 * eye.h;
      const inner = eye.unit === "q_f" || (eye.unit === "f" && !eye.twin) ? -1 : 1;  // inner end raised
      br.node.rotation = br.restRot + inner * s.browRot;
    }
    const blushOf = (i) => (V.name === "front" ? this.s[i === 0 ? SIDE_R : SIDE_L] : this.s[m > 0 ? SIDE_L : SIDE_R]);
    V.blush.forEach((b, i) => { if (b.sprite) b.sprite.alpha = clamp(blushOf(i).blush, 0, 1); });
    V.cheek.forEach((c, i) => { if (c.sprite) { c.sprite.alpha = clamp(blushOf(i).cheek, 0, 1); c.node.visible = c.ok && blushOf(i).cheek > 0.02; } });

    // The head follows the eyes, a little later: a small shift and tilt, the face a little more.
    const hr = V.headRest;
    V.head.node.position.set(hr[0] + m * this.head[0] * 0.012 * sk.H, hr[1] + this.head[1] * 0.01 * sk.H);
    V.face.position.set(m * this.head[0] * 0.012 * sk.H / V.head.restScale, 0);

    // Mouth: speech blends shape to shape; otherwise the expression's mouth, blended.
    const mouth = V.mouth;
    if (this.speech) {
      const a = this.variant(this.speech.a === "emotion" ? this.restMouth() : this.speech.a);
      const b = this.variant(this.speech.b === "emotion" ? this.restMouth() : this.speech.b);
      mouth.blend(a, b, this.speech.k);
      this.mouthCur = this.speech.k > 0.5 ? b : a; this.mouthK = 1;
    } else {
      const want = this.variant(this.mouthOverride || this.restMouth());
      if (want !== this.mouthCur) { this.mouthPrev = this.mouthCur; this.mouthCur = want; this.mouthK = 0; }
      this.mouthK = Math.min(1, this.mouthK + dt / 0.09);
      mouth.blend(this.mouthPrev, this.mouthCur, this.mouthK);
    }
  }
}
