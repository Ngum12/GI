// First guess of Pip's rig from the shapes of the kit images: every pivot (top end of a limb,
// base of a leaf, wrist stub of a hand, bottom of the stem, centre of the heart) and a full
// assembly, so the rig editor only has to fix the dots that look wrong.
//
// Rig coordinates: every part is a node whose origin is its pivot. pos is where that pivot sits
// in the parent's image pixels (relative to the parent's pivot), rot is the rest rotation
// (radians) and scale the size relative to the parent. Variant entries ("hand_point") hold their
// own pivot, and pos / rot / scale as an offset from the family's placement.

import { RIGHT, PARTS, FAMILIES, HAND_TIPS } from "./parts.js";

const GRID = 96;  // shapes are analysed on a grid this size (longest side)
const ALPHA_MIN = 128;
const D = Math.PI / 180;

// The opaque pixels of an image on a small grid.
export function analyse(source) {
  const w = source.width, h = source.height;
  const s = Math.max(w, h) / GRID;
  const gw = Math.max(1, Math.round(w / s)), gh = Math.max(1, Math.round(h / s));
  const canvas = document.createElement("canvas");
  canvas.width = gw; canvas.height = gh;
  const ctx = canvas.getContext("2d", { willReadFrequently: true });
  ctx.drawImage(source, 0, 0, gw, gh);
  const data = ctx.getImageData(0, 0, gw, gh).data;
  const mask = new Uint8Array(gw * gh);
  let r = 0, g = 0, b = 0, n = 0;
  for (let i = 0; i < gw * gh; i++) {
    if (data[i * 4 + 3] >= ALPHA_MIN) {
      mask[i] = 1; r += data[i * 4]; g += data[i * 4 + 1]; b += data[i * 4 + 2]; n++;
    }
  }
  const colour = n ? ((Math.round(r / n) << 16) | (Math.round(g / n) << 8) | Math.round(b / n)) : 0xf0a040;
  return { w, h, gw, gh, sx: w / gw, sy: h / gh, mask, colour };
}

function points(shape, keep) {
  let x = 0, y = 0, n = 0;
  for (let j = 0; j < shape.gh; j++) {
    for (let i = 0; i < shape.gw; i++) {
      if (!shape.mask[j * shape.gw + i]) continue;
      const px = (i + 0.5) * shape.sx, py = (j + 0.5) * shape.sy;
      if (keep && !keep(px, py)) continue;
      x += px; y += py; n++;
    }
  }
  return n ? [x / n, y / n] : [shape.w / 2, shape.h / 2];
}

export function bbox(shape) {
  let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
  for (let j = 0; j < shape.gh; j++) {
    for (let i = 0; i < shape.gw; i++) {
      if (!shape.mask[j * shape.gw + i]) continue;
      x0 = Math.min(x0, i); x1 = Math.max(x1, i + 1); y0 = Math.min(y0, j); y1 = Math.max(y1, j + 1);
    }
  }
  if (x0 === Infinity) return [0, 0, shape.w, shape.h];
  return [x0 * shape.sx, y0 * shape.sy, x1 * shape.sx, y1 * shape.sy];
}

// The end of the shape in direction d: the centre of the pixels furthest that way.
export function extreme(shape, d, band = 0.1) {
  let lo = Infinity, hi = -Infinity;
  points(shape, (x, y) => { const v = x * d[0] + y * d[1]; lo = Math.min(lo, v); hi = Math.max(hi, v); return false; });
  const cut = hi - (hi - lo) * band;
  return points(shape, (x, y) => x * d[0] + y * d[1] >= cut);
}

// The opaque span of one row (image y): [left, right], or null.
function rowSpan(shape, y) {
  const j = Math.min(shape.gh - 1, Math.max(0, Math.floor(y / shape.sy)));
  let a = -1, b = -1;
  for (let i = 0; i < shape.gw; i++) if (shape.mask[j * shape.gw + i]) { if (a < 0) a = i; b = i; }
  return a < 0 ? null : [a * shape.sx, (b + 1) * shape.sx];
}

// A limb's mean thickness: its area over its length (image pixels).
function thickness(shape, a, b) {
  let n = 0;
  for (let i = 0; i < shape.mask.length; i++) n += shape.mask[i];
  return (n * shape.sx * shape.sy) / Math.max(1, Math.hypot(b[0] - a[0], b[1] - a[1]));
}

export function guessPivot(shape, how) {
  if (how === "top") return extreme(shape, [0, -1], 0.14);
  if (how === "bottom") return extreme(shape, [0, 1], 0.12);
  if (how === "wrist") {  // inside the wrist stub, so the stub tucks under the forearm
    const p = extreme(shape, [0, 1], 0.1);
    return [p[0], p[1] - 0.07 * shape.h];
  }
  if (Array.isArray(how)) return extreme(shape, norm(how), 0.1);
  return points(shape);  // centre, mouth
}

const norm = ([x, y]) => { const l = Math.hypot(x, y) || 1; return [x / l, y / l]; };
const sub = (a, b) => [a[0] - b[0], a[1] - b[1]];
const r2 = (p) => [Math.round(p[0] * 10) / 10, Math.round(p[1] * 10) / 10];
const r4 = (v) => Math.round(v * 1e4) / 1e4;
const lerp2 = (a, b, t) => [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t];
const angle = (v) => Math.atan2(v[1], v[0]);
const rotate = (v, a) => [v[0] * Math.cos(a) - v[1] * Math.sin(a), v[0] * Math.sin(a) + v[1] * Math.cos(a)];

// The full first guess. shapes: key -> analyse() result for every loaded image.
export function autoRig(shapes) {
  const parts = {};
  const pivots = {};
  for (const [id, p] of Object.entries(PARTS)) {
    if (p.file && shapes[id]) pivots[id] = guessPivot(shapes[id], p.guess);
  }
  for (const [fam, variants] of Object.entries(FAMILIES)) {
    for (const [v, , , guess] of variants) {
      const key = `${fam}_${v}`;
      if (!shapes[key]) continue;
      const entry = { pivot: r2(guessPivot(shapes[key], guess)), pos: [0, 0], rot: 0, scale: 1, set_by_hand: false };
      if (fam === "hand" && HAND_TIPS[v]) entry.tip = r2(extreme(shapes[key], norm(HAND_TIPS[v]), 0.04));
      parts[key] = entry;
    }
  }

  // World frame for the layout: body pivot at the origin, body image pixels.
  const body = shapes.body;
  const [bx0, by0, bx1, by1] = body ? bbox(body) : [0, 0, 300, 380];
  const W = bx1 - bx0, H = by1 - by0;
  const bp = pivots.body || [(bx0 + bx1) / 2, by1];
  const wy = (f) => by0 + f * H - bp[1];  // world y of a height fraction from the top
  const world = {};  // id -> { pos (world), rot (world), scale (world) }
  const put = (id, parent, pos, rot, scale) => {
    world[id] = { pos, rot, scale };
    const pv = pivots[id] || [0, 0];
    if (!parent) { parts[id] = { pivot: r2(pv), pos: r2(pos), rot: r4(rot), scale: r4(scale), set_by_hand: false }; return; }
    const pw = world[parent];
    const local = rotate(sub(pos, pw.pos), -pw.rot).map((v) => v / pw.scale);
    parts[id] = { pivot: r2(pv), pos: r2(local), rot: r4(rot - pw.rot), scale: r4(scale / pw.scale), set_by_hand: false };
  };
  // Where a point of a part's image lands in the world, from its world placement.
  const toWorld = (id, p) => {
    const w = world[id];
    return [w.pos[0] + rotate(sub(p, pivots[id] || [0, 0]), w.rot)[0] * w.scale,
            w.pos[1] + rotate(sub(p, pivots[id] || [0, 0]), w.rot)[1] * w.scale];
  };
  // A limb: pivot at its top end; the child joint near its other end.
  const limbEnd = (id) => lerp2(pivots[id], extreme(shapes[id], [0, 1], 0.12), 0.9);
  const axisOf = (id) => angle(sub(limbEnd(id), pivots[id]));

  put("body", null, [0, 0], 0, 1);

  // Stem on the tip of the body, leaves and bud on top of the stem.
  if (shapes.stem) {
    const tip = sub(extreme(body, norm([0.3, -1]), 0.04), bp);
    put("stem", "body", [tip[0], tip[1] + 0.04 * H], 0.12, 0.2);
    const top = extreme(shapes.stem, [0, -1], 0.1);
    const stemTop = toWorld("stem", lerp2(top, pivots.stem, 0.08));
    if (shapes.leaf_left) put("leaf_left", "stem", stemTop, 0, 0.47);
    if (shapes.leaf_right) put("leaf_right", "stem", stemTop, 0, 0.47);
    if (shapes.bud) put("bud", "stem", stemTop, 0, 0.35);
  }

  // The body's edge on Pip's right side at a height, for the shoulder and hip.
  const edge = (f) => {
    const span = rowSpan(body, by0 + f * H) || [bx0, bx1];
    return (RIGHT < 0 ? span[0] : span[1]) - bp[0];
  };

  // Arm: shoulder just inside the edge, hanging down and a little out.
  if (shapes.arm_upper && shapes.arm_lower) {
    const sh = [edge(0.6) - RIGHT * 0.07 * W, wy(0.6)];
    const out = (deg) => (RIGHT < 0 ? 180 - deg : deg) * D;  // a direction, mirrored to Pip's right
    const au = out(78), al = out(86), sa = 0.2;
    put("arm_upper", "body", sh, au - axisOf("arm_upper"), sa);
    const elbow = toWorld("arm_upper", limbEnd("arm_upper"));
    put("arm_lower", "arm_upper", elbow, al - axisOf("arm_lower"), sa);
    // The wrist sits a little inside the forearm's end (the hand is drawn behind it), and the
    // hand is sized to the forearm: about twice its thickness across.
    const end = extreme(shapes.arm_lower, [0, 1], 0.12);
    const wrist = toWorld("arm_lower", lerp2(pivots.arm_lower, end, 0.84));
    const hand = shapes.hand_relaxed;
    const hb = hand ? bbox(hand) : [0, 0, 200, 200];
    const hs = (2.1 * thickness(shapes.arm_lower, pivots.arm_lower, end) * sa) / (hb[2] - hb[0]);
    put("hand", "arm_lower", wrist, al + Math.PI / 2, hs);  // the hand continues the forearm
  }

  // Leg: hip inside the body near the bottom, standing; foot flat.
  if (shapes.leg_upper && shapes.leg_lower) {
    const hip = [RIGHT * 0.17 * W, wy(0.9)];
    const out = (deg) => (RIGHT < 0 ? 180 - deg : deg) * D;
    put("leg_upper", "body", hip, out(84) - axisOf("leg_upper"), 0.17);
    const knee = toWorld("leg_upper", limbEnd("leg_upper"));
    put("leg_lower", "leg_upper", knee, out(92) - axisOf("leg_lower"), 0.17);
    if (shapes.foot) {
      const ankle = toWorld("leg_lower", limbEnd("leg_lower"));
      put("foot", "leg_lower", ankle, 0, 0.24);
    }
  }

  // Heart low on the chest, a little to Pip's left.
  if (shapes.heart) put("heart", "body", [-RIGHT * 0.1 * W, wy(0.8)], 0, 0.2);
  if (shapes.heart_glow) {
    parts.heart_glow = { pivot: r2(guessPivot(shapes.heart_glow, "centre")), pos: [0, 0], rot: 0, scale: 1, set_by_hand: false };
  }

  // Face: eyes, pupils, blush, cheek lift; the face art shares one scale.
  if (shapes.eye) {
    const es = 0.4;
    // The kit's _r face art is drawn for the viewer's right (see skeleton.js): place it there.
    put("eye", "body", [-RIGHT * 0.16 * W, wy(0.5)], 0, es);
    const eh = shapes.eye.h;
    if (shapes.pupil) put("pupil", "eye", toWorld("eye", [pivots.eye[0], pivots.eye[1] + 0.04 * eh]), 0, es * 0.8);
    if (shapes.cheek) put("cheek", "body", [-RIGHT * 0.17 * W, wy(0.5) + 0.62 * eh * es], 0, es);
    parts.brow = { pivot: [0, 0], pos: [0, r2([0, -0.72 * eh])[1]], rot: 0, scale: 1, set_by_hand: false };
    parts.lid_upper = { pivot: [0, 0], pos: [0, r2([0, -0.42 * eh])[1]], rot: 0, scale: 1, set_by_hand: false };
    parts.lid_lower = { pivot: [0, 0], pos: [0, r2([0, 0.44 * eh])[1]], rot: 0, scale: 1, set_by_hand: false };
    parts.eye_closed = { pivot: [0, 0], pos: [0, r2([0, 0.05 * eh])[1]], rot: 0, scale: 1, set_by_hand: false };
  }
  if (shapes.blush) put("blush", "body", [-RIGHT * 0.29 * W, wy(0.64)], 0, 0.3);
  const mouthScale = 0.3;
  parts.mouth = { pivot: [0, 0], pos: r2([0, wy(0.67)]), rot: 0, scale: mouthScale, set_by_hand: false };
  // The resting mouth comes from another parts set, drawn at its own size: match it to the
  // kit's mouths (a little narrower than the resting smile).
  if (shapes.mouth_closed && shapes.mouth_smile_small) {
    const want = 0.7 * (bbox(shapes.mouth_smile_small)[2] - bbox(shapes.mouth_smile_small)[0]);
    const have = bbox(shapes.mouth_closed)[2] - bbox(shapes.mouth_closed)[0];
    parts.mouth_closed.scale = r4(want / have);
  }

  // Shadow on the ground under the body (pos is set from the feet by the skeleton).
  if (shapes.shadow) parts.shadow = { pivot: r2(pivots.shadow), pos: [0, 0], rot: 0, scale: 0.62, set_by_hand: false };

  return { version: 1, parts };
}

// A saved rig, completed with the automatic guess: parts it lacks (new kit art) and parts
// still marked as the guess (set_by_hand false) take the current guess.
export function completeRig(saved, auto) {
  const parts = { ...auto.parts };
  for (const [id, p] of Object.entries(saved.parts || {})) {
    if (p.set_by_hand || !parts[id]) parts[id] = { ...parts[id], ...p };
  }
  return { version: 1, parts };
}
