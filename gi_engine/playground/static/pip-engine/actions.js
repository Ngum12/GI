// Pip's actions. Each writes into the frame's pose with a weight that winds up (anticipation),
// overshoots (follow-through) and eases out; joint springs in pip.js add the overlap, so
// nothing moves like a robot. Energy (0.3 calm .. 1 excited) scales how big and lively.
//
// Arm angles are R-space (see skeleton.js), written with out(): 0 = straight out to Pip's
// side, 90 = down, -90 = up, 180 = across the body. Hand rotation h: 0 = the art as drawn;
// hands lifted out to the side come round to 2*PI, hands lifted in front to 0.

import { RIGHT } from "./parts.js";
import { clamp, lerp, easeInOut, easeOut, anticipate, smooth } from "./math.js";

const D = Math.PI / 180;
const TAU = Math.PI * 2;
export const out = (deg) => (RIGHT < 0 ? 180 - deg : deg) * D;
export const tilt = (deg) => RIGHT * deg * D;  // + tips the top of the hand outward
const sideSign = (s) => (s === 0 ? RIGHT : -RIGHT);  // screen x direction of an arm's side

// Weight of an action at time t: wind-up and overshoot in, ease out.
export function weight(t, dur, attack = 0.45, release = 0.45) {
  if (t <= 0 || t >= dur) return 0;
  if (t < attack) return anticipate(t / attack, 0.3, 0.14);
  if (t > dur - release) return easeInOut((dur - t) / release);
  return 1;
}

export const ACTIONS = {
  wave: {
    dur: 2.6, side: "R",
    run(a, p, c) {
      const fade = smooth((a.t - 0.35) / 0.3) * smooth((a.dur - 0.45 - a.t) / 0.3);
      const osc = Math.sin((a.t - 0.35) * TAU * (1.9 + 0.6 * a.e)) * (14 + 12 * a.e) * D * fade;
      c.arm(p, a.s, out(-12 - 22 * a.e), out(-82) + osc, TAU + tilt(8) + osc * 0.9, a.w, "wave");
      p.lean += sideSign(a.s) * 0.035 * a.e * a.w;
      p.y -= 2.5 * a.e * Math.abs(Math.sin(a.t * TAU * 1.1)) * a.w;
      p.expr = a.e > 0.6 ? "big_smile" : "happy";
      p.look = [0, -0.05];
    },
  },

  think: {  // hand on chin
    dur: 2.8, side: "R",
    run(a, p, c) {
      const ch = c.sk.anchors.chin;
      c.armTo(p, a.s, ch[0], ch[1] + c.handLen * 0.42, tilt(-12), a.w, "chin");
      p.lean -= sideSign(a.s) * 0.04 * a.w;
      p.bend += 0.012 * Math.sin(a.t * 2.4) * a.w;
      p.look = [sideSign(a.s) * -0.5, -0.65];
      p.expr = a.t < a.dur * 0.55 ? "focused" : "curious";
    },
  },

  idea: {  // point up
    dur: 2.1, side: "R",
    run(a, p, c) {
      const k = a.t / a.dur;
      const crouch = k < 0.18 ? easeOut(k / 0.18) : Math.max(0, 1 - (k - 0.18) / 0.08);
      p.squash -= 0.07 * a.e * crouch;
      p.y += 5 * a.e * crouch;
      const pop = k > 0.2 ? Math.sin(Math.PI * clamp((k - 0.2) / 0.3, 0, 1)) : 0;
      p.lift -= 12 * a.e * pop;
      p.squash += 0.05 * a.e * pop;
      c.arm(p, a.s, out(-52), out(-86), TAU + tilt(2), a.w, "point_up");
      p.expr = k < 0.45 ? "surprised" : "big_smile";
      p.look = k < 0.5 ? [sideSign(a.s) * 0.3, -0.8] : [0, -0.1];
      p.heart += 0.6 * a.w;
    },
  },

  confused: {  // scratch head
    dur: 2.6, side: "R",
    run(a, p, c) {
      const hs = c.sk.anchors.headSide;
      const sc = smooth((a.t - 0.5) / 0.2) * (3 + 3 * a.e);
      const tx = hs[0] + Math.sin(a.t * TAU * 4.5) * sc;
      const ty = hs[1] + Math.cos(a.t * TAU * 4.5) * sc * 0.6;
      c.armTo(p, a.s, tx, ty, TAU + tilt(-25), a.w, "scratch");
      p.lean -= sideSign(a.s) * (0.05 + 0.05 * a.e) * a.w;
      p.look = [sideSign(a.s) * 0.35, -0.55];
      p.expr = "confused";
    },
  },

  clap: {
    dur: 2.2, side: "both",
    run(a, p, c) {
      const k = clamp((a.t - 0.4) / (a.dur - 0.9), 0, 1);
      const claps = a.e > 0.7 ? 4 : 3;
      const open = k > 0 && k < 1 ? Math.abs(Math.sin(Math.PI * k * claps)) : 1;
      const gap = 3 + (14 + 16 * a.e) * open;
      const ch = c.sk.anchors.chest;
      const y = ch[1] - 0.06 * c.sk.H - 3 * a.e * (1 - open);
      const together = open < 0.18 && c.sk.arms[0].end.has("clap");
      for (const s of [0, 1]) {
        const hand = together ? (s === 0 ? "clap" : "wave") : "wave";
        c.armTo(p, s, RIGHT * (gap + (together ? 0 : 2)), y, tilt(-30), a.w, hand);
      }
      if (together && a.w > 0.5) p.arms[1].hide = true;
      p.y -= 3 * a.e * (1 - open) * a.w;
      p.squash -= 0.02 * a.e * (1 - open) * a.w;
      p.expr = a.e > 0.7 ? "laugh" : "big_smile";
      p.heart += 0.5 * a.w;
    },
  },

  thumbs_up: {
    dur: 1.9, side: "R",
    run(a, p, c) {
      c.arm(p, a.s, out(32), out(-72), TAU + tilt(4), a.w, "thumbs_up");
      p.lean += sideSign(a.s) * 0.03 * a.w;
      p.nod += 3 * a.e * Math.max(0, Math.sin(a.t * TAU * 1.4)) * a.w;
      p.expr = "happy";
    },
  },

  point: {  // at a screen target (IK); opts.target = { x, y } in canvas pixels
    dur: 2.4, side: "target",
    run(a, p, c) {
      const t = c.targetR(a.opts.target, a.s);
      const sh = c.sk.shoulder(a.s, c.v);
      const tip = c.sk.tips.point || [c.handLen, 0];
      const tipAng = Math.atan2(tip[1], tip[0]), tipLen = Math.hypot(tip[0], tip[1]);
      const dir = Math.atan2(t[1] - sh[1], t[0] - sh[0]);
      const reach = clamp(Math.hypot(t[0] - sh[0], t[1] - sh[1]) - tipLen * 0.9, 0, 0.97 * c.armLen);
      const h = c.near(dir - tipAng, p.arms[a.s].h);
      c.armTo(p, a.s, sh[0] + Math.cos(dir) * reach, sh[1] + Math.sin(dir) * reach, h, a.w, "point");
      p.lean += sideSign(a.s) * 0.03 * a.w;
      p.lookAt = a.opts.target;
      p.expr = a.t < 0.6 ? "curious" : "happy";
    },
  },

  write: {  // the pencil tip follows opts.path (canvas pixels) on a board
    dur: 4, side: "target", length: (o) => clamp(1.2 + (o.pathLength || 300) / 160, 2.5, 8),
    run(a, p, c) {
      const path = a.opts.path;
      const k = clamp((a.t - 0.55) / (a.dur - 1.1), 0, 1);
      const pen = c.pathAt(path, k);
      const t = c.targetR(pen, a.s);
      const sh = c.sk.shoulder(a.s, c.v);
      const tip = c.sk.tips.pencil_hold || [c.handLen * 0.5, c.handLen * 0.5];
      const dir = Math.atan2(t[1] - sh[1], t[0] - sh[0]);
      const h = c.near(dir - Math.atan2(tip[1], tip[0]) + tilt(-20), p.arms[a.s].h);
      const ct = Math.cos(h), st = Math.sin(h);
      const wx = t[0] - (tip[0] * ct - tip[1] * st), wy = t[1] - (tip[0] * st + tip[1] * ct);
      c.armTo(p, a.s, wx, wy, h, a.w, "pencil_hold");
      p.ink = a.w > 0.9 && k > 0 && k < 1 ? a.s : -1;
      p.lean += sideSign(a.s) * 0.025 * a.w;
      p.lookAt = pen;
      p.expr = "focused";
    },
  },

  listen: {  // lean in, small nods; opts.dur, opts.target (who is talking)
    dur: 4, side: "R",
    run(a, p, c) {
      const toward = a.opts.target ? Math.sign(c.targetR(a.opts.target, 0)[0]) : 0;
      p.lean += toward * 0.035 * a.w;
      p.squash -= 0.015 * a.w;
      p.y += 2 * a.w;
      const nodWave = Math.sin(a.t * TAU * 0.85);
      p.nod += 2.5 * Math.pow(Math.max(0, nodWave), 3) * a.w;
      for (const s of [0, 1]) c.arm(p, s, out(84), out(112), Math.PI + tilt(20), a.w * 0.6, "relaxed");
      if (a.opts.target) p.lookAt = a.opts.target;
      p.expr = "curious";
    },
  },

  celebrate: {  // a small jump, squash on landing
    dur: 1.9, side: "both", attack: 0.3, release: 0.4,
    run(a, p, c) {
      const k = a.t / a.dur;
      const h = 34 + 40 * a.e;
      if (k < 0.2) { const q = easeOut(k / 0.2); p.squash -= 0.12 * a.e * q; p.y += 7 * a.e * q; }
      else if (k < 0.62) {
        const j = Math.sin(Math.PI * (k - 0.2) / 0.42);
        p.lift -= h * j;
        p.squash += 0.09 * a.e * (1 - j) * (k < 0.4 ? 1 : 0.6);
      } else if (k < 0.78) {
        const q = Math.sin(Math.PI * (k - 0.62) / 0.16);
        p.squash -= 0.15 * a.e * q; p.y += 6 * a.e * q;
      } else {
        p.squash += 0.025 * a.e * Math.sin(Math.PI * (k - 0.78) / 0.22);
      }
      for (const s of [0, 1]) c.arm(p, s, out(-38 - 8 * a.e), out(-62), TAU + tilt(12), a.w, "wave");
      p.expr = k > 0.2 && k < 0.8 ? "laugh" : "big_smile";
      p.heart += a.w;
    },
  },

  forget: {  // droop, leaves fall a little
    dur: 2.8, side: "both",
    run(a, p, c) {
      p.squash -= 0.06 * a.w;
      p.y += 5 * a.w;
      p.lean += -RIGHT * 0.025 * a.w;
      p.bend += -RIGHT * 0.03 * a.w;
      p.droop = Math.max(p.droop, a.w);
      for (const s of [0, 1]) c.arm(p, s, out(91), out(92), Math.PI, a.w, "relaxed");
      p.look = [0.1, 0.75];
      p.expr = a.t < a.dur * 0.55 ? "sleepy" : "worried";
      p.heart -= 0.6 * a.w;
    },
  },

  not_taught: {  // curious tilt, palm up
    dur: 2.6, side: "R",
    run(a, p, c) {
      c.arm(p, a.s, out(52), out(4), TAU + tilt(-6), a.w, "palm_up");
      p.lean -= sideSign(a.s) * (0.06 + 0.04 * a.e) * a.w;
      p.y -= 2.5 * Math.max(0, Math.sin((a.t - 0.4) * TAU * 0.7)) * a.w;
      p.look = [0, 0];
      p.expr = "curious";
    },
  },

  beat: {  // a small hand lift while talking (excited)
    dur: 0.9, side: "R", attack: 0.25, release: 0.4,
    run(a, p, c) {
      c.arm(p, a.s, out(62), out(20), TAU + tilt(-10), a.w * 0.7, "palm_up");
    },
  },
};

export const ACTION_NAMES = Object.keys(ACTIONS).filter((n) => n !== "beat");
export { lerp };
