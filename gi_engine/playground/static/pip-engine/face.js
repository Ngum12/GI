// Pip's face: brows, lids, pupils, blush, cheek lift and mouth, driven by an expression,
// blinks, saccades, a look-at target (eyes fast, head slower) and, while speaking, the viseme
// track, which always owns the mouth.

import { SIDE_R, SIDE_L, FACE_BASE } from "./skeleton.js";
import { extreme } from "./autorig.js";
import { clamp } from "./math.js";

const D = Math.PI / 180;

// Values may be [Pip's right, Pip's left] for an uneven face. browY is in eye pixels (up < 0).
// Brows: tilt = degrees the inner end is raised; level = first turn the art level. The inner
// end is never lower than the outer one (no angry brows).
export const EXPRESSIONS = {
  neutral: { brow: "neutral", browY: 0, open: 1, mouth: "closed", blush: 0.25, cheek: 0 },
  happy: { brow: "neutral", browY: -8, open: 0.92, lower: "smile", mouth: "smile_small", blush: 0.6, cheek: 0.7 },
  big_smile: { brow: "raised", browY: -10, open: 0.84, lower: "smile", mouth: "smile_big", blush: 0.85, cheek: 1 },
  laugh: { brow: "raised", browY: -14, open: 1, closed: "happy", mouth: "laugh", blush: 1, cheek: 1 },
  curious: { brow: ["curious", "raised"], browY: [-4, -14], open: [1, 1.08], mouth: "closed", blush: 0.3, pupil: 1.05 },
  focused: { brow: "focused", level: true, browY: 7, open: 0.86, mouth: "closed", blush: 0.2, pupil: 0.92 },
  worried: { brow: "worried", tilt: 6, browY: -6, open: 1.04, mouth: "worried", blush: 0.15, pupil: 1.08 },
  surprised: { brow: "raised", browY: -22, open: 1.14, mouth: "surprised", blush: 0.35, pupil: 0.78 },
  sleepy: { brow: "neutral", browY: 8, open: 0.34, lid: "half", lower: "relaxed", mouth: "closed", blush: 0.2 },
  confused: { brow: ["raised", "neutral"], level: [false, true], browY: [-16, 8], open: [1.08, 0.86], mouth: "worried", blush: 0.2 },
  // Used by the actions and the awareness layer.
  writing: { brow: "focused", level: true, browY: 5, open: 1, mouth: "closed", blush: 0.25, pupil: 0.95 },
  attentive: { brow: "neutral", browY: -3, open: 1.03, mouth: "closed", blush: 0.3, pupil: 1.04 },
  tiny_smile: { brow: "neutral", browY: -5, open: 0.97, mouth: "smile_small", blush: 0.4, cheek: 0.3 },
  expectant: { brow: "raised", browY: -9, open: 1.06, mouth: "smile_small", blush: 0.4, cheek: 0.2, pupil: 1.06 },
  hopeful: { brow: "neutral", tilt: 10, browY: -10, open: 1.06, mouth: "smile_small", blush: 0.5, cheek: 0.3, pupil: 1.1 },
  yawn: { brow: "neutral", tilt: 6, browY: -6, open: 1, closed: "sleepy", mouth: "surprised", blush: 0.3 },
  content: { brow: "neutral", browY: -4, open: 1, closed: "happy", mouth: "closed", blush: 0.45, cheek: 0.5 },
};
export const EXPRESSION_NAMES = ["neutral", "happy", "big_smile", "laugh", "curious", "focused", "worried",
  "surprised", "sleepy", "confused"];

// Mouth shapes the kit may lack, and what stands in.
const MOUTH_FALLBACK = { L: "TH", TH: "E", FV: "E", closed: "rest", rest: "MBP", MBP: "rest", worried: "closed" };
// How open each shape is: open vowels open the mouth a little more still.
const OPEN = { A: 1, O: 0.9, E: 0.55, U: 0.45, I: 0.35, surprised: 0.8, laugh: 0.6 };

const pick = (v, side) => (Array.isArray(v) ? v[side] : v);
const ease = (dt, tau) => 1 - Math.exp(-dt / tau);

export class Face {
  constructor(skeleton, random, shapes = {}) {
    this.sk = skeleton;
    this.random = random;
    this.expr = EXPRESSIONS.neutral;
    this.exprName = "neutral";
    this.s = [0, 1].map(() => ({ browY: 0, browRot: 0, open: 1, blush: 0.25, cheek: 0, pupil: 1, lower: 0 }));
    this.gaze = [0, 0];       // smoothed gaze, -1..1 (eyes: fast)
    this.head = [0, 0];       // the head follows the gaze, slower
    this.look = [0, 0];       // where Pip wants to look, -1..1
    this.saccade = [0, 0];
    this.nextSaccade = 0.5;
    this.blinkAt = 2;
    this.blinkT = -1;
    this.blinkDouble = false;
    this.blinkRate = 1;       // > 1: blinks more often
    this.lidFollow = 1;       // how much the lids drop when looking down
    this.viseme = null;       // set while speaking
    this.mouthOverride = null;
    this.mouthW = {};
    this.mouthShown = null;
    this.mouthPop = 0;
    this.mouthOpen = 0;
    this.eyeOpen = [1, 1];
    // Brow art slope (radians, inner end up > 0) per variant, for the _r art.
    this.browSlope = {};
    for (const [v] of skeleton.eyes[FACE_BASE].brow.list) {
      const sh = shapes[`brow_${v}`];
      if (!sh) { this.browSlope[v] = 0; continue; }
      const a = extreme(sh, [-1, 0], 0.15), b = extreme(sh, [1, 0], 0.15);
      // _r art: the inner end is on the left; inner up when the right end is lower.
      this.browSlope[v] = Math.atan2(b[1] - a[1], b[0] - a[0]);
    }
  }

  setExpression(name) {
    if (!EXPRESSIONS[name] || name === this.exprName) return;
    this.exprName = name;
    this.expr = EXPRESSIONS[name];
  }

  blinkNow() { this.blinkT = 0; this.blinkDouble = false; }

  mouthVariant(v) {
    const m = this.sk.mouth;
    for (let i = 0; i < 4 && v && !m.has(v); i++) v = MOUTH_FALLBACK[v];
    return v && m.has(v) ? v : m.list[0][0];
  }

  // Brow rotation (art frame of the _r art) for a variant: level it if asked, raise the inner
  // end by `tilt` degrees, and never let the inner end drop below the outer.
  browAngle(v, level, tilt) {
    const slope = this.browSlope[v] || 0;
    let rot = (level ? -slope : 0) + (tilt || 0) * D;
    if (slope + rot < 0) rot = -slope;
    return rot;
  }

  update(dt, t) {
    const e = this.expr, sk = this.sk;

    // Blinks every 2-6 s (more often when blinkRate > 1), sometimes a double blink.
    let blink = 0;
    if (this.blinkT < 0 && t >= this.blinkAt) { this.blinkT = 0; this.blinkDouble = this.random() < 0.2; }
    if (this.blinkT >= 0) {
      this.blinkT += dt;
      const b = this.blinkT, one = 0.17;
      blink = blinkCurve(b) + (this.blinkDouble ? blinkCurve(b - one - 0.06) : 0);
      if (b > (this.blinkDouble ? 2 * one + 0.1 : one)) {
        this.blinkT = -1;
        this.blinkAt = t + (2 + this.random() * 4) / this.blinkRate;
      }
    }

    // Saccades: small quick jumps of the eyes around where Pip looks.
    if (t >= this.nextSaccade) {
      this.saccade[0] = (this.random() - 0.5) * 0.22;
      this.saccade[1] = (this.random() - 0.5) * 0.14;
      this.nextSaccade = t + 0.35 + this.random() * 1.9;
    }
    const k = ease(dt, 0.04), kh = ease(dt, 0.22);
    for (let i = 0; i < 2; i++) {
      this.gaze[i] += (clamp(this.look[i] + this.saccade[i], -1, 1) - this.gaze[i]) * k;
      this.head[i] += (this.look[i] - this.head[i]) * kh;
    }
    const [gx, gy] = this.gaze;
    // The head (the face on the body) follows the eyes, a little later.
    sk.face.position.set(this.head[0] * 0.02 * sk.H, this.head[1] * 0.014 * sk.H);

    const kk = ease(dt, 0.09);
    for (const side of [SIDE_R, SIDE_L]) {
      const s = this.s[side], eye = sk.eyes[side];
      const browV = pick(e.brow, side) || "neutral";
      s.browY += ((pick(e.browY, side) || 0) - s.browY) * kk;
      s.browRot += (this.browAngle(browV, pick(e.level, side), pick(e.tilt, side)) - s.browRot) * kk;
      s.open += ((pick(e.open, side) ?? 1) - s.open) * kk;
      s.blush += ((e.blush ?? 0.25) - s.blush) * kk;
      s.cheek += ((e.cheek ?? 0) - s.cheek) * kk;
      s.pupil += ((e.pupil ?? 1) - s.pupil) * kk;
      s.lower += ((e.lower ? 1 : 0) - s.lower) * kk;

      // Lids follow the pupils: looking down lowers them, looking up lifts them.
      let open = s.open * (1 - 0.22 * this.lidFollow * Math.max(0, gy)) * (1 + 0.06 * Math.max(0, -gy));
      open *= 1 - clamp(blink, 0, 1);
      this.eyeOpen[side] = open;
      const closedArt = pick(e.closed, side);
      const shut = closedArt || open < 0.16;
      eye.ball.visible = !shut;
      eye.ball.scale.set(1, clamp(open, 0.05, 1.2));
      // Pupils: gaze inside the eye.
      const pr = sk.rig.parts.pupil;
      const ew = eye.white.texture.width, eh = eye.white.texture.height;
      const mx = eye.mirrored ? -1 : 1;
      eye.pupil.node.position.set(mx * pr.pos[0] + gx * 0.17 * ew, pr.pos[1] + gy * 0.13 * eh);
      eye.pupil.node.scale.set(pr.scale * s.pupil);

      const lu = eye.lidUpper, ll = eye.lidLower;
      if (shut && !closedArt) {
        lu.show(lu.has("closed") ? "closed" : "half");
        lu.node.y = lu.pos[1] * 0.08;
      } else {
        lu.show(e.lid === "half" && open < 0.72 && lu.has("half") ? "half" : "open");
        lu.node.y = lu.pos[1] * clamp(open, 0.1, 1.15);
      }
      lu.node.visible = !closedArt;
      eye.closed.node.visible = !!closedArt;
      if (closedArt) eye.closed.show(closedArt);
      ll.node.visible = s.lower > 0.02 && !closedArt;
      if (ll.node.visible) {
        ll.show(e.lower || ll.current || "relaxed");
        for (const [, sp] of ll.list) sp.alpha = s.lower;
      }
      // Brows: shape from the expression; height from it and from how open the eye is.
      const br = eye.brow;
      br.show(browV);
      br.node.y = br.pos[1] + s.browY - (open - 1) * 10;
      br.node.rotation = br.restRot + (eye.mirrored ? -s.browRot : s.browRot);
      if (eye.blush.sprite) eye.blush.sprite.alpha = clamp(s.blush, 0, 1);
      if (eye.cheek.sprite) {
        eye.cheek.sprite.alpha = clamp(s.cheek, 0, 1);
        eye.cheek.node.visible = s.cheek > 0.02;
      }
    }

    // Mouth: speech owns it (closed lips between words); otherwise an action's override or
    // the expression's mouth. Eased crossfade.
    let want = this.viseme ? (this.viseme === "rest" ? "closed" : this.viseme) : this.mouthOverride || e.mouth || "closed";
    want = this.mouthVariant(want);
    if (want !== this.mouthShown) { this.mouthShown = want; this.mouthPop = 1; }
    const m = sk.mouth, km = ease(dt, this.viseme ? 0.028 : 0.07);
    for (const [v, sp] of m.list) {
      const w0 = this.mouthW[v] || 0;
      const w = w0 + ((v === want ? 1 : 0) - w0) * km;
      this.mouthW[v] = w;
      sp.visible = w > 0.02;
      sp.alpha = w > 0.98 ? 1 : w;
    }
    m.current = null;
    this.mouthPop *= Math.exp(-dt / 0.06);
    this.mouthOpen += ((this.viseme ? OPEN[want] || 0 : 0) - this.mouthOpen) * ease(dt, 0.04);
    const ms = sk.rig.parts.mouth.scale;
    const narrow = 1 - 0.1 * Math.abs(sk.turn);
    m.node.scale.set(ms * (1 + 0.04 * this.mouthPop) * narrow, ms * (1 - 0.03 * this.mouthPop + 0.12 * this.mouthOpen));
  }
}

// A blink: closes in 60 ms, opens in 90 ms.
function blinkCurve(b) {
  if (b < 0) return 0;
  if (b < 0.06) return b / 0.06;
  if (b < 0.08) return 1;
  if (b < 0.17) return 1 - (b - 0.08) / 0.09;
  return 0;
}
