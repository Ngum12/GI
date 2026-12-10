// Pip's actions. Each writes into the frame's pose with a weight that winds up (anticipation),
// overshoots (follow-through) and eases out; joint springs in pip.js add the overlap, so
// nothing moves like a robot. Energy (0.3 calm .. 1 excited) scales how big and lively.
//
// Arm angles are R-space (see skeleton.js), written with out(): 0 = straight out to Pip's
// side, 90 = down, -90 = up, 180 = across the body. Hand rotation h: 0 = the art as drawn;
// hands lifted out to the side come round to 2*PI, hands lifted in front to 0.
//
// kind "idle": the small things Pip does on its own when nobody is doing anything. Any other
// action, the pointer, typing or speech cuts them short.

import { RIGHT } from "./parts.js";
import { clamp, easeInOut, easeOut, anticipate, smooth } from "./math.js";

const D = Math.PI / 180;
const TAU = Math.PI * 2;
export const out = (deg) => (RIGHT < 0 ? 180 - deg : deg) * D;
export const tilt = (deg) => RIGHT * deg * D;  // + tips the top of an upright hand outward
const sideSign = (s) => (s === 0 ? RIGHT : -RIGHT);  // screen x direction of an arm's side
const bell = (k, a, b) => (k <= a || k >= b ? 0 : Math.sin((Math.PI * (k - a)) / (b - a)));

// Weight of an action at time t: wind-up and overshoot in, ease out.
export function weight(t, dur, attack = 0.4, release = 0.45) {
  if (t <= 0 || t >= dur) return 0;
  if (t < attack) return anticipate(t / attack, 0.28, 0.14);
  if (t > dur - release) return easeInOut((dur - t) / release);
  return 1;
}

export const ACTIONS = {
  wave: {  // 3 or 4 clear side-to-side swings from elbow and wrist, a small sway, settle
    dur: 3.1, side: "R",
    run(a, p, c) {
      const swings = a.e > 0.45 ? 4 : 3;
      const k = clamp((a.t - 0.5) / (a.dur - 1.05), 0, 1);
      const fade = smooth(k * 7) * smooth((1 - k) * 7);
      const ph = k * swings * Math.PI;
      const osc = Math.sin(ph) * fade, lag = Math.sin(ph - 0.7) * fade;
      const amp = (24 + 10 * a.e) * D;
      c.arm(p, a.s, out(-18 - 16 * a.e) + osc * 4 * D * RIGHT, out(-84) + osc * amp * -RIGHT,
        TAU + tilt(6) + lag * 0.8 * amp * -RIGHT, a.w, "wave");
      p.lean += sideSign(a.s) * 0.03 * a.w + osc * 0.012;
      p.x += osc * 1.5;
      p.y -= 1.5 * a.e * Math.abs(osc);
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
      const pop = bell(k, 0.2, 0.5);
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

  clap: {  // at chest height, never in front of the face
    dur: 2.2, side: "both",
    run(a, p, c) {
      const k = clamp((a.t - 0.4) / (a.dur - 0.9), 0, 1);
      const claps = a.e > 0.7 ? 4 : 3;
      const open = k > 0 && k < 1 ? Math.abs(Math.sin(Math.PI * k * claps)) : 1;
      const gap = 3 + (10 + 12 * a.e) * open;
      // The hands stand up from the wrists: put the wrists low on the chest so the hands meet
      // at chest height, well below the mouth.
      const y = c.sk.anchors.heart[1] + c.handLen * 0.2;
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
      const dist = Math.hypot(t[0] - sh[0], t[1] - sh[1]) - tipLen * 0.9;
      const h = c.near(dir - tipAng, p.arms[a.s].h);
      c.armTo(p, a.s, sh[0] + Math.cos(dir) * dist, sh[1] + Math.sin(dir) * dist, h, a.w, "point");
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
      p.bend += sideSign(a.s) * 0.025 * a.w;  // a small head tilt toward the work
      p.lookAt = c.penTip(a.s) || pen;          // eyes on the pencil tip
      p.lidFollow = 0.2;                        // looking down, eyes stay open
      p.expr = "writing";
    },
  },

  listen: {  // lean in, small nods; opts.dur, opts.target (who is talking)
    dur: 4, side: "R",
    run(a, p, c) {
      const toward = a.opts.target ? Math.sign(c.targetR(a.opts.target, 0)[0]) : 0;
      p.lean += toward * 0.035 * a.w;
      p.squash -= 0.015 * a.w;
      p.y += 2 * a.w;
      p.nod += 2.5 * Math.pow(Math.max(0, Math.sin(a.t * TAU * 0.85)), 3) * a.w;
      if (a.opts.target) p.lookAt = a.opts.target;
      p.expr = "attentive";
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
        const q = bell(k, 0.62, 0.78);
        p.squash -= 0.15 * a.e * q; p.y += 6 * a.e * q;
      } else {
        p.squash += 0.025 * a.e * bell(k, 0.78, 1);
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
      for (const s of [0, 1]) c.arm(p, s, out(91), out(92), p.arms[s].h, a.w, null);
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

  count: {  // counting hands (characters that have them): opts.n fingers held up beside the chest
    dur: 2.8, side: "R",
    run(a, p, c) {
      const n = clamp(Math.round(a.opts.n || 1), 1, 5);
      const show = bell(a.t, 0.35, 0.75) * 0.06;  // a small lift as the hand arrives
      c.arm(p, a.s, out(74), out(-78) - RIGHT * show, TAU + tilt(-4), a.w, `count_${n}`);
      p.lean += sideSign(a.s) * 0.02 * a.w;
      p.nod += 1.6 * Math.max(0, Math.sin((a.t - 0.5) * TAU * 0.9)) * a.w;
      p.look = [sideSign(a.s) * 0.12, -0.04];
      p.expr = "happy";
    },
  },

  beat: {  // a small hand lift while talking (excited)
    dur: 0.9, side: "R", attack: 0.25, release: 0.4,
    run(a, p, c) {
      c.arm(p, a.s, out(62), out(20), TAU + tilt(-10), a.w * 0.7, "palm_up");
    },
  },

  // ---- idle life ----------------------------------------------------------------------------
  look_around: {
    dur: 4, side: "R", kind: "idle",
    run(a, p) {
      const k = a.t / a.dur;
      const x = k < 0.3 ? -0.85 * smooth(k / 0.15) : k < 0.7 ? -0.85 + 1.7 * smooth((k - 0.35) / 0.25) : 0.85 * (1 - smooth((k - 0.75) / 0.2));
      p.look = [x, -0.1 + 0.15 * Math.sin(k * 7)];
      p.expr = "attentive";
    },
  },

  look_leaf: {
    dur: 2.6, side: "R", kind: "idle",
    run(a, p, c) {
      const leaf = c.sk.anchors.leaf;
      p.look = [clamp(leaf[0] / c.sk.R, -0.6, 0.6), -1];
      p.lidFollow = 0;
      p.bend -= Math.sign(leaf[0] || 1) * 0.02 * a.w;
      p.expr = a.t > 1.2 ? "tiny_smile" : "curious";
    },
  },

  touch_leaf: {  // reach up and give the leaf a little poke
    dur: 3, side: "R", kind: "idle",
    run(a, p, c) {
      // The arm is short: it goes up outside the head (never across the face), the body leans
      // under it and the fingertip flicks toward the leaf.
      const leaf = c.sk.anchors.leaf;
      const flick = bell(a.t, 1.0, 1.6);
      c.arm(p, a.s, out(-62), out(-104 - 14 * flick), TAU + tilt(-18 - 20 * flick), a.w, "point_up");
      p.lean -= sideSign(a.s) * 0.05 * a.w;
      const touch = bell(a.t, 1.1, 1.6);
      p.leafPoke = Math.max(p.leafPoke, touch);
      p.look = [clamp(leaf[0] / c.sk.R, -0.6, 0.6), -1];
      p.lidFollow = 0;
      p.expr = a.t > 1.2 ? "happy" : "curious";
    },
  },

  shift_weight: {
    dur: 3, side: "R", kind: "idle",
    run(a, p, c) {
      const side = a.opts.dir || (a.s === 0 ? -1 : 1);
      p.x += side * 0.05 * c.sk.H * a.w;
      p.lean -= side * 0.025 * a.w;
      p.y += 1.5 * a.w;
    },
  },

  stretch: {
    dur: 3.4, side: "both", kind: "idle", attack: 0.8, release: 0.9,
    run(a, p) {
      for (const s of [0, 1]) this_arm(p, s, a.w);
      p.squash += 0.07 * a.w;
      p.y -= 3 * a.w;
      p.expr = a.w > 0.6 ? "content" : null;
      p.mouth = a.w > 0.6 ? "O" : null;
    },
  },

  rock: {  // heel to toe, twice
    dur: 3, side: "R", kind: "idle",
    run(a, p) {
      const k = a.t / a.dur;
      const roll = Math.sin(k * TAU * 2) * smooth(k * 5) * smooth((1 - k) * 5);
      p.footRoll += roll * 0.22;
      p.y -= Math.max(0, roll) * 4;
      p.lean += roll * 0.01;
    },
  },

  glance_board: {
    dur: 2.2, side: "R", kind: "idle",
    run(a, p, c) {
      if (c.board) p.lookAt = c.board; else p.look = [RIGHT * -0.9, 0.1];
      p.expr = "attentive";
    },
  },

  hum: {  // mouth only, no sound
    dur: 3.2, side: "R", kind: "idle",
    run(a, p) {
      const k = a.t / a.dur;
      const beat = Math.floor(a.t * 2.4) % 4;
      p.mouth = k > 0.1 && k < 0.92 ? ["U", "closed", "O", "closed"][beat] : null;
      p.expr = "content";
      p.bend += Math.sin(a.t * TAU * 0.6) * 0.015 * a.w;
      p.nod += Math.max(0, Math.sin(a.t * TAU * 1.2)) * 1.2 * a.w;
    },
  },

  check_heart: {  // look down at the heart, hand to the chest; it glows
    dur: 3, side: "R", kind: "idle",
    run(a, p, c) {
      const ht = c.sk.anchors.heart;
      c.armTo(p, a.s, c.toR(ht[0], a.s) + RIGHT * c.handLen * 0.35, ht[1] + c.handLen * 0.45, tilt(-35), a.w * 0.9, "relaxed");
      p.look = [clamp(ht[0] / c.sk.R, -0.5, 0.5), 0.95];
      p.lidFollow = 0.3;
      p.heart += 0.9 * a.w;
      p.expr = a.t > 1 ? "tiny_smile" : "attentive";
    },
  },

  yawn: {  // after a long quiet: a yawn, then a hopeful look at the person
    dur: 4.6, side: "R", kind: "idle",
    run(a, p, c) {
      const k = a.t / a.dur;
      const y = bell(k, 0.05, 0.6);
      c.armTo(p, a.s, c.sk.anchors.chin[0] * 0.3, c.sk.anchors.mouth[1] + c.handLen * 0.6, tilt(-20), y, "relaxed");
      p.squash += 0.06 * y;
      p.y -= 2 * y;
      p.lean -= sideSign(a.s) * 0.02 * y;
      if (k < 0.62) { p.expr = y > 0.3 ? "yawn" : "sleepy"; p.look = [0, -0.4]; }
      else { p.expr = "hopeful"; p.look = [0, 0]; p.y += 1.5; p.squash -= 0.01; }
    },
  },
};

// Both arms up and out for a stretch.
function this_arm(p, s, w) {
  const a = p.arms[s];
  a.u += (out(-58) - a.u) * w;
  a.l += (out(-80) - a.l) * w;
  a.h += (TAU + tilt(5) - a.h) * w;
  if (w > 0.12) { a.hand = "relaxed"; a.hw = w; }
}

export const ACTION_NAMES = Object.keys(ACTIONS).filter((n) => n !== "beat" && n !== "count" && ACTIONS[n].kind !== "idle");
export const IDLE_NAMES = Object.keys(ACTIONS).filter((n) => ACTIONS[n].kind === "idle" && n !== "yawn");
