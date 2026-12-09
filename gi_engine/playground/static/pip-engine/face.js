// Pip's face: brows, lids, pupils, blush, cheek lift and mouth, driven by an expression,
// blinks, saccades, a look-at target and (while speaking) the viseme track.

import { SIDE_R, SIDE_L } from "./skeleton.js";
import { clamp } from "./math.js";

// Values may be [Pip's right, Pip's left] for an uneven face. browY is in eye pixels (up < 0).
export const EXPRESSIONS = {
  neutral: { brow: "neutral", browY: 0, open: 1, mouth: "closed", blush: 0.25, cheek: 0 },
  happy: { brow: "neutral", browY: -8, open: 0.9, lower: "smile", mouth: "smile_small", blush: 0.6, cheek: 0.7 },
  big_smile: { brow: "raised", browY: -10, open: 0.82, lower: "smile", mouth: "smile_big", blush: 0.85, cheek: 1 },
  laugh: { brow: "raised", browY: -14, open: 1, closed: "happy", mouth: "laugh", blush: 1, cheek: 1 },
  curious: { brow: ["curious", "raised"], browY: [-4, -14], open: [1, 1.08], mouth: "closed", blush: 0.3, pupil: 1.05 },
  focused: { brow: "focused", browY: 6, open: 0.62, lid: "half", mouth: "closed", blush: 0.2, pupil: 0.9 },
  worried: { brow: "worried", browY: -4, open: 1.02, mouth: "worried", blush: 0.15, pupil: 1.08 },
  surprised: { brow: "raised", browY: -22, open: 1.14, mouth: "surprised", blush: 0.35, pupil: 0.78 },
  sleepy: { brow: "neutral", browY: 8, open: 0.34, lid: "half", lower: "relaxed", mouth: "closed", blush: 0.2 },
  confused: { brow: ["worried", "curious"], browY: [2, -14], open: [0.86, 1.06], mouth: "worried", blush: 0.2 },
};
export const EXPRESSION_NAMES = Object.keys(EXPRESSIONS);

// Mouth shapes the kit may lack, and what stands in.
const MOUTH_FALLBACK = { L: "TH", TH: "E", FV: "E", closed: "rest", rest: "MBP", MBP: "rest", worried: "closed" };

const pick = (v, side) => (Array.isArray(v) ? v[side] : v);
const ease = (dt, tau) => 1 - Math.exp(-dt / tau);

export class Face {
  constructor(skeleton, random) {
    this.sk = skeleton;
    this.random = random;
    this.expr = EXPRESSIONS.neutral;
    this.exprName = "neutral";
    // Smoothed numbers per side.
    this.s = [0, 1].map(() => ({ browY: 0, open: 1, blush: 0.25, cheek: 0, pupil: 1, lower: 0 }));
    this.gaze = [0, 0];       // smoothed gaze, -1..1
    this.look = [0, 0];       // where Pip wants to look, -1..1
    this.saccade = [0, 0];
    this.nextSaccade = 0.5;
    this.blinkAt = 2;
    this.blinkT = -1;
    this.blinkDouble = false;
    this.viseme = null;       // set while speaking
    this.mouthW = {};
    this.mouthShown = null;
    this.mouthPop = 0;
    this.offset = [0, 0];
    this.eyeOpen = [1, 1];
  }

  setExpression(name) {
    if (!EXPRESSIONS[name]) return;
    this.exprName = name;
    this.expr = EXPRESSIONS[name];
  }

  blinkNow() { this.blinkT = 0; }

  mouthVariant(v) {
    const m = this.sk.mouth;
    for (let i = 0; i < 4 && v && !m.has(v); i++) v = MOUTH_FALLBACK[v];
    return v && m.has(v) ? v : Object.keys(m.sprites)[0];
  }

  update(dt, t) {
    const e = this.expr, sk = this.sk;

    // Blinks every 2-6 s, sometimes a double blink.
    let blink = 0;
    if (this.blinkT < 0 && t >= this.blinkAt) { this.blinkT = 0; this.blinkDouble = this.random() < 0.2; }
    if (this.blinkT >= 0) {
      this.blinkT += dt;
      const b = this.blinkT, one = 0.17;
      blink = blinkCurve(b) + (this.blinkDouble ? blinkCurve(b - one - 0.06) : 0);
      if (b > (this.blinkDouble ? 2 * one + 0.1 : one)) {
        this.blinkT = -1;
        this.blinkAt = t + 2 + this.random() * 4;
      }
    }

    // Saccades: small quick jumps of the eyes around where Pip looks.
    if (t >= this.nextSaccade) {
      this.saccade[0] = (this.random() - 0.5) * 0.26;
      this.saccade[1] = (this.random() - 0.5) * 0.16;
      this.nextSaccade = t + 0.35 + this.random() * 1.9;
    }
    const k = ease(dt, 0.045);
    for (let i = 0; i < 2; i++) this.gaze[i] += (clamp(this.look[i] + this.saccade[i], -1, 1) - this.gaze[i]) * k;
    const [gx, gy] = this.gaze;
    // The face turns a little toward where Pip looks.
    sk.face.position.set(gx * 0.012 * sk.H, gy * 0.008 * sk.H);

    const kk = ease(dt, 0.09);
    for (const side of [SIDE_R, SIDE_L]) {
      const s = this.s[side], eye = sk.eyes[side];
      s.browY += ((pick(e.browY, side) || 0) - s.browY) * kk;
      s.open += ((pick(e.open, side) ?? 1) - s.open) * kk;
      s.blush += ((e.blush ?? 0.25) - s.blush) * kk;
      s.cheek += ((e.cheek ?? 0) - s.cheek) * kk;
      s.pupil += ((e.pupil ?? 1) - s.pupil) * kk;
      s.lower += ((e.lower ? 1 : 0) - s.lower) * kk;

      // Lids follow the pupils: looking down lowers them, looking up lifts them.
      let open = s.open * (1 - 0.22 * Math.max(0, gy)) * (1 + 0.06 * Math.max(0, -gy));
      open *= 1 - clamp(blink, 0, 1);
      this.eyeOpen[side] = open;
      const closedArt = pick(e.closed, side);
      const shut = closedArt || open < 0.16;
      eye.ball.visible = !shut;
      eye.ball.scale.set(1, clamp(open, 0.05, 1.2));
      eye.ball.position.y = 0;
      // Pupils: gaze inside the eye.
      const pr = sk.rig.parts.pupil;
      const ew = eye.white.texture.width, eh = eye.white.texture.height;
      const mx = side === SIDE_L ? -1 : 1;
      eye.pupil.node.position.set(mx * pr.pos[0] + gx * 0.17 * ew, pr.pos[1] + gy * 0.13 * eh);
      eye.pupil.node.scale.set(pr.scale * s.pupil);

      // Upper lid sits on the top edge of the eye, lower lid on the bottom.
      const lu = eye.lidUpper, ll = eye.lidLower;
      if (shut && !closedArt) {
        lu.show(lu.has("closed") ? "closed" : "half");
        lu.node.y = lu.pos[1] * 0.08;
      } else {
        lu.show(open < 0.72 && lu.has("half") ? "half" : "open");
        lu.node.y = lu.pos[1] * clamp(open, 0.1, 1.15);
      }
      lu.node.visible = !closedArt;
      eye.closed.node.visible = !!closedArt;
      if (closedArt) eye.closed.show(closedArt);
      ll.node.visible = s.lower > 0.02 && !closedArt;
      if (ll.node.visible) {
        ll.show(e.lower || ll.current || "relaxed");
        for (const sp of Object.values(ll.sprites)) sp.alpha = s.lower;
      }
      // Brows: shape from the expression, height from it and from how open the eye is.
      const br = eye.brow;
      br.show(pick(e.brow, side) || "neutral");
      br.node.y = br.pos[1] + s.browY - (open - 1) * 10;
      // Blush and cheek lift.
      if (eye.blush.sprite) eye.blush.sprite.alpha = clamp(s.blush, 0, 1);
      if (eye.cheek.sprite) {
        eye.cheek.sprite.alpha = clamp(s.cheek, 0, 1);
        eye.cheek.node.visible = s.cheek > 0.02;
      }
    }

    // Mouth: the viseme while speaking, otherwise the expression's mouth; eased crossfade.
    const want = this.mouthVariant(this.viseme || e.mouth || "closed");
    if (want !== this.mouthShown) { this.mouthShown = want; this.mouthPop = 1; }
    const m = sk.mouth, km = ease(dt, this.viseme ? 0.032 : 0.07);
    for (const [v, sp] of Object.entries(m.sprites)) {
      const w0 = this.mouthW[v] || 0;
      const w = w0 + ((v === want ? 1 : 0) - w0) * km;
      this.mouthW[v] = w;
      sp.visible = w > 0.02;
      sp.alpha = w > 0.98 ? 1 : w;
    }
    m.current = null;
    this.mouthPop *= Math.exp(-dt / 0.06);
    m.node.scale.set(sk.rig.parts.mouth.scale * (1 + 0.05 * this.mouthPop), sk.rig.parts.mouth.scale * (1 - 0.04 * this.mouthPop));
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
