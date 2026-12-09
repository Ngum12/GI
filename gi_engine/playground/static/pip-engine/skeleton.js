// Pip's skeleton: a tree of Pixi nodes built from the rig. Every node's origin is its pivot.
// The body is a mesh that squashes and stretches (area kept), bends and turns; whatever hangs
// on it moves with it. Limbs are drawn for Pip's right side (the viewer's left) and mirrored
// for the left. Face art is the other way round: the kit's _r face art is drawn for the
// viewer's right (the brows' thick inner ends point left), so the rig places the face parts
// on that side and the other side mirrors them with the _l art.
//
// Angles used by poses are in "R-space": body-local, as for Pip's right side. The left side
// takes the same numbers and shows them mirrored, so every gesture is symmetric for free.
//
// Turning (2.5D, no new art): turn -1..1 swings the body about 30 degrees. Each attachment has
// a depth (0 = on the outline, 1 = on the front of the body); deep ones slide across with the
// rotation of a cylinder, face parts on the far side narrow, the far arm and leg go behind.

import { Container, Sprite, MeshPlane, Texture, RenderTexture } from "../vendor/pixi-8.23.0.min.mjs";
import { FAMILIES } from "./parts.js";
import { twoBoneIK, wrapAngle, clamp } from "./math.js";

export const SIDE_R = 0, SIDE_L = 1;
export const FACE_BASE = SIDE_L;  // the side the kit's _r face art is drawn for
export const TURN_ANGLE = 30 * Math.PI / 180;
const SIDES = [SIDE_R, SIDE_L];
const MESH_X = 6, MESH_Y = 9;
const DEPTH = { stem: 0.3, heart: 1, eye: 0.95, blush: 0.9, cheek: 0.92, mouth: 1, arm: 0.5, leg: 0.4 };
const BODY_NARROW = 0.06;  // the body gets this much narrower at a full turn

const rot = (x, y, a, out) => {
  const c = Math.cos(a), s = Math.sin(a);
  out[0] = x * c - y * s; out[1] = x * s + y * c; return out;
};

// One rigged image: a node whose origin is the pivot.
class Part {
  constructor(tex) {
    this.node = new Container();
    this.sprite = tex ? new Sprite(tex) : null;
    if (this.sprite) this.node.addChild(this.sprite);
  }
  // mirror: the part sits on the mirrored side. art: its image is the mirrored (_l) art.
  // chainRoot: mirror by scaling the node, so the whole chain below follows.
  apply(r, mirror = false, chainRoot = false, art = mirror && !chainRoot) {
    if (!r) return;
    if (this.sprite) {
      const px = art ? this.sprite.texture.width - r.pivot[0] : r.pivot[0];
      this.sprite.position.set(-px, -r.pivot[1]);
    }
    this.pos = [mirror ? -r.pos[0] : r.pos[0], r.pos[1]];
    this.restRot = mirror ? -r.rot : r.rot;
    this.restScale = r.scale;
    this.node.position.set(this.pos[0], this.pos[1]);
    this.node.rotation = this.restRot;
    this.node.scale.set(chainRoot && mirror ? -r.scale : r.scale, r.scale);
  }
}

// A family (hands, mouths, brows, lids): one placement, one sprite per variant.
class Family {
  constructor(fam, tex, left = false) {
    this.fam = fam; this.left = left;
    this.node = new Container();
    this.sprites = {};
    this.list = [];
    for (const [v] of FAMILIES[fam]) {
      const t = tex[`${fam}_${v}${left ? "@l" : ""}`] || tex[`${fam}_${v}`];
      if (!t) continue;
      const s = new Sprite(t);
      s.visible = false;
      this.sprites[v] = s;
      this.list.push([v, s]);
      this.node.addChild(s);
    }
    this.current = null; this.flipped = false;
  }
  apply(parts, mirror = false) {
    const r = parts[this.fam];
    if (r) {
      this.pos = [mirror ? -r.pos[0] : r.pos[0], r.pos[1]];
      this.restRot = mirror ? -r.rot : r.rot;
      this.restScale = r.scale;
      this.node.position.set(this.pos[0], this.pos[1]);
      this.node.rotation = this.restRot;
      this.node.scale.set(r.scale);
    }
    for (const [v, s] of this.list) {
      const vr = parts[`${this.fam}_${v}`];
      if (!vr) continue;
      const flip = mirror && this.left;
      s.pivot.set(flip ? s.texture.width - vr.pivot[0] : vr.pivot[0], vr.pivot[1]);
      s.position.set(mirror ? -vr.pos[0] : vr.pos[0], vr.pos[1]);
      s.rotation = mirror ? -vr.rot : vr.rot;
      s.vScale = vr.scale ?? 1;
      s.scale.set(s.vScale);
    }
    this.flipped = false;
  }
  has(v) { return !!this.sprites[v]; }
  // flip: show the art mirrored about its pivot (a hand turned the other way).
  show(v, flip = false) {
    const s = this.sprites[v];
    if (!s) return false;
    if (this.current === v && this.flipped === flip) return true;
    for (const [, x] of this.list) { x.visible = x === s; x.alpha = 1; }
    s.scale.set(flip ? -s.vScale : s.vScale, s.vScale);
    this.current = v; this.flipped = flip;
    return true;
  }
}

export class Skeleton {
  constructor(tex) {
    this.tex = tex;
    this.root = new Container();  // origin: the ground under the body pivot
    this.shadow = new Part(tex.shadow);
    this.body = new Container();
    this.root.addChild(this.shadow.node, this.body);

    this.mesh = new MeshPlane({ texture: tex.body, verticesX: MESH_X, verticesY: MESH_Y });
    this.meshRest = Float32Array.from(this.mesh.geometry.positions);

    // Chains, R and L. The hand sits behind the lower arm: the wrist tucks under its end.
    const chain = (ids, endFam) => SIDES.map(() => {
      const nodes = ids.map((id) => new Part(tex[id]));
      for (let i = 1; i < nodes.length; i++) nodes[i - 1].node.addChild(nodes[i].node);
      const end = endFam ? new Family(endFam, tex) : null;
      if (end) nodes[nodes.length - 1].node.addChildAt(end.node, 0);
      return { nodes, end, behind: false };
    });
    this.arms = chain(["arm_upper", "arm_lower"], "hand");
    this.legs = chain(["leg_upper", "leg_lower", "foot"], null);

    this.stem = new Part(tex.stem);
    this.leafL = new Part(tex.leaf_left);
    this.leafR = new Part(tex.leaf_right);
    this.bud = new Part(tex.bud);
    this.stem.node.addChild(this.bud.node, this.leafL.node, this.leafR.node);

    // Heart: a soft glow drawn in code, the dim heart, the glowing heart over it.
    this.heart = new Part(null);
    this.heartGlowFx = new Sprite(glowTexture());
    this.heartGlowFx.anchor.set(0.5);
    this.heartGlowFx.blendMode = "add";
    this.heartDim = new Sprite(tex.heart);
    this.heartLit = new Sprite(tex.heart_glow || tex.heart);
    this.heart.node.addChild(this.heartGlowFx, this.heartDim, this.heartLit);

    // Face: eyes (white + pupil in a ball that closes), lids, brows; blush, cheeks, mouth.
    this.face = new Container();
    this.eyes = SIDES.map((side) => {
      const left = side !== FACE_BASE;  // the mirrored side shows the _l art
      const k = (key) => (left ? tex[key + "@l"] || tex[key] : tex[key]);
      const eye = new Part(null);
      const ball = new Container();
      const white = new Sprite(k("eye"));
      const pupil = new Part(k("pupil"));
      ball.addChild(white, pupil.node);
      const closed = new Family("eye_closed", tex, left);
      const lidLower = new Family("lid_lower", tex, left);
      const lidUpper = new Family("lid_upper", tex, left);
      const brow = new Family("brow", tex, left);
      eye.node.addChild(ball, closed.node, lidLower.node, lidUpper.node, brow.node);
      const blush = new Part(k("blush"));
      const cheek = new Part(k("cheek"));
      return { eye, ball, white, pupil, closed, lidLower, lidUpper, brow, blush, cheek, mirrored: left };
    });
    this.mouth = new Family("mouth", tex);
    for (const e of this.eyes) this.face.addChild(e.blush.node, e.cheek.node);
    for (const e of this.eyes) this.face.addChild(e.eye.node);
    this.face.addChild(this.mouth.node);

    this.body.addChild(
      this.legs[SIDE_L].nodes[0].node, this.legs[SIDE_R].nodes[0].node,
      this.stem.node, this.mesh, this.heart.node, this.face,
      this.arms[SIDE_L].nodes[0].node, this.arms[SIDE_R].nodes[0].node,
    );

    this.squash = 0; this.bend = 0; this.turn = 0;
    this._v = [0, 0]; this._ik = {};
    this.bodyShape = null;  // the body's opaque pixels (autorig.analyse), for its width per height
  }

  // Half the body's width at a body-pixel height (from the pivot), measured from the pivot.
  halfWidth(y) {
    const sh = this.bodyShape;
    if (!sh) return this.R;
    const j = clamp(Math.floor((this.pivot[1] + y) / sh.sy), 0, sh.gh - 1);
    let a = -1, b = -1;
    for (let i = 0; i < sh.gw; i++) if (sh.mask[j * sh.gw + i]) { if (a < 0) a = i; b = i; }
    if (a < 0) return this.R * 0.3;
    const px = this.pivot[0];
    return Math.max(10, Math.min(px - a * sh.sx, (b + 1) * sh.sx - px));
  }

  // Place everything from the rig, at rest.
  applyRig(rig) {
    const P = rig.parts;
    this.rig = rig;
    const bp = P.body.pivot;
    this.pivot = bp;
    this.H = Math.max(40, bp[1]);
    this.R = Math.max(20, Math.min(bp[0], this.tex.body.width - bp[0]) * 0.95);  // body half-width
    this.mesh.position.set(-bp[0], -bp[1]);

    this.stem.apply(P.stem); this.leafL.apply(P.leaf_left); this.leafR.apply(P.leaf_right); this.bud.apply(P.bud);
    this.heart.apply(P.heart);
    const hd = P.heart.pivot, hg = (P.heart_glow || P.heart).pivot;
    this.heartDim.position.set(-hd[0], -hd[1]);
    this.heartLit.position.set(-hg[0], -hg[1]);
    this.heartGlowFx.scale.set((this.heartDim.texture.width * 2.4) / 128);

    for (const side of SIDES) {
      const m = side === SIDE_L;
      const a = this.arms[side], l = this.legs[side];
      a.nodes[0].apply(P.arm_upper, m, true); a.nodes[1].apply(P.arm_lower);
      a.end.apply(P); a.end.current = null;
      l.nodes[0].apply(P.leg_upper, m, true); l.nodes[1].apply(P.leg_lower); l.nodes[2].apply(P.foot);
      const e = this.eyes[side], fm = side !== FACE_BASE;
      e.eye.apply(P.eye, fm); e.pupil.apply(P.pupil, fm);
      e.white.position.set(fm ? -(e.white.texture.width - P.eye.pivot[0]) : -P.eye.pivot[0], -P.eye.pivot[1]);
      for (const f of [e.closed, e.lidLower, e.lidUpper, e.brow]) f.apply(P, fm);
      e.blush.apply(P.blush, fm); e.cheek.apply(P.cheek, fm);
    }
    this.mouth.apply(P);
    this.shadow.apply(P.shadow);

    // What hangs on the body: rest position in body pixels and depth, moved by the deformation.
    this.attached = [];
    const attach = (part, depth, narrow = false) => part && part.pos &&
      this.attached.push({ node: part.node, x: part.pos[0], y: part.pos[1], depth, narrow, sx: part.restScale,
        R: this.halfWidth(part.pos[1]) * 0.92 });
    attach(this.stem, DEPTH.stem); attach(this.heart, DEPTH.heart, true);
    for (const side of SIDES) {
      attach(this.arms[side].nodes[0], DEPTH.arm); attach(this.legs[side].nodes[0], DEPTH.leg);
      const e = this.eyes[side];
      attach(e.eye, DEPTH.eye, true); attach(e.blush, DEPTH.blush, true); attach(e.cheek, DEPTH.cheek, true);
    }
    attach(this.mouth, DEPTH.mouth);  // the face narrows the mouth itself (it also pops)
    // Chain roots keep their mirrored scale: remember the sign.
    for (const a of this.attached) a.sign = Math.sign(a.node.scale.x) || 1;

    this._geometry(P);
    this.setArm(SIDE_R, this.rest.arm.u, this.rest.arm.l, this.rest.arm.h);
    this.setArm(SIDE_L, this.rest.arm.u, this.rest.arm.l, this.rest.arm.h);
    this.deform(0, 0, 0);
    this.body.position.set(0, -this.ground);
    this.body.rotation = 0;
  }

  // Bone axes, lengths and rest angles of the chains; the ground under the feet.
  _geometry(P) {
    const ang = (p) => Math.atan2(p[1], p[0]);
    const len = (p) => Math.hypot(p[0], p[1]);
    const arm = { root: P.arm_upper.pos, s1: P.arm_upper.scale, s2: P.arm_upper.scale * P.arm_lower.scale };
    arm.axU = ang(P.arm_lower.pos); arm.axL = ang(P.hand.pos);
    arm.l1 = len(P.arm_lower.pos) * arm.s1; arm.l2 = len(P.hand.pos) * arm.s2;
    arm.sHand = arm.s2 * P.hand.scale;
    arm.u = P.arm_upper.rot + arm.axU;
    arm.l = P.arm_upper.rot + P.arm_lower.rot + arm.axL;
    arm.h = P.arm_upper.rot + P.arm_lower.rot + P.hand.rot;
    const leg = { root: P.leg_upper.pos, s1: P.leg_upper.scale, s2: P.leg_upper.scale * P.leg_lower.scale };
    leg.axU = ang(P.leg_lower.pos); leg.axL = ang(P.foot.pos);
    leg.l1 = len(P.leg_lower.pos) * leg.s1; leg.l2 = len(P.foot.pos) * leg.s2;
    leg.u = P.leg_upper.rot + leg.axU;
    leg.l = P.leg_upper.rot + P.leg_lower.rot + leg.axL;
    leg.h = P.leg_upper.rot + P.leg_lower.rot + P.foot.rot;
    const knee = [leg.root[0] + Math.cos(leg.u) * leg.l1, leg.root[1] + Math.sin(leg.u) * leg.l1];
    leg.ankle = [knee[0] + Math.cos(leg.l) * leg.l2, knee[1] + Math.sin(leg.l) * leg.l2];
    const fs = leg.s2 * P.foot.scale, ft = this.tex.foot, fp = P.foot.pivot;
    let low = -Infinity;
    for (const [cx, cy] of [[0, 0], [ft.width, 0], [ft.width, ft.height], [0, ft.height]]) {
      rot((cx - fp[0]) * fs, (cy - fp[1]) * fs, leg.h, this._v);
      low = Math.max(low, leg.ankle[1] + this._v[1]);
    }
    this.ground = low;
    this.rest = { arm, leg };
    // Fingertips / pencil tip in the hand's frame (body pixels, hand art upright).
    this.tips = {};
    for (const [key, r] of Object.entries(P)) {
      if (!key.startsWith("hand_") || !r.tip) continue;
      const vs = r.scale ?? 1;
      rot((r.tip[0] - r.pivot[0]) * vs, (r.tip[1] - r.pivot[1]) * vs, r.rot || 0, this._v);
      this.tips[key.slice(5)] = [(this._v[0] + r.pos[0]) * arm.sHand, (this._v[1] + r.pos[1]) * arm.sHand];
    }
    // Body points used by gestures, in R-space (the R side is at x * sign(arm root)).
    const out = Math.sign(arm.root[0]) || -1;
    const mouth = P.mouth.pos, eyeY = P.eye.pos[1], heart = P.heart.pos;
    const top = this.stem.pos;
    this.anchors = {
      chin: [out * 0.05 * this.R, mouth[1] + 0.08 * this.H],
      headSide: [out * 0.85 * this.R, eyeY - 0.3 * this.H],
      chest: [0, (mouth[1] + heart[1]) / 2 + 0.02 * this.H],
      heart, mouth, eyeY,
      leaf: [top[0], top[1] - 0.04 * this.H],  // body-local: actions mirror it per side
    };
  }

  // x of a body point at depth z after turning: a point on a cylinder of radius R (the body's
  // half-width at that height). It never goes past the outline.
  turnX(x, z, R = this.R) {
    if (!this.turn || !z) return x;
    const s = clamp(x / R, -0.97, 0.97);
    const a = clamp(Math.asin(s) + this.turn * TURN_ANGLE * z, -1.2, 1.2);
    return x + (R * Math.sin(a) - x) * z;
  }

  // Squash (+ taller, - flatter; area kept), bend (top moves sideways), turn (-1..1).
  deform(squash, bend, turn = this.turn) {
    this.squash = squash; this.bend = bend; this.turn = turn;
    const sy = 1 + squash, sx = (1 / sy) * (1 - BODY_NARROW * Math.abs(turn)), H = this.H;
    const pos = this.mesh.geometry.positions, rest = this.meshRest, [px, py] = this.pivot;
    for (let i = 0; i < pos.length; i += 2) {
      const x = rest[i] - px, y = rest[i + 1] - py;
      const h = clamp(-y / H, 0, 1.3);
      pos[i] = x * sx + bend * h * h * H + px;
      pos[i + 1] = y * sy + py;
    }
    this.mesh.geometry.getBuffer("aPosition").update();
    const th = turn * TURN_ANGLE;
    for (const a of this.attached) {
      const h = clamp(-a.y / H, 0, 1.3);
      const x = this.turnX(a.x, a.depth, a.R) * (1 / sy);
      a.node.position.set(x + bend * h * h * H, a.y * sy);
      if (a.narrow) {
        // Face parts on the far side narrow as they turn away (cos of the surface angle).
        const phi = Math.asin(clamp(a.x / a.R, -0.95, 0.95));
        const f = clamp(Math.cos(phi + th * a.depth) / Math.cos(phi), 0.55, 1.08);
        a.node.scale.x = a.sign * a.sx * f;
      }
    }
    this.stemSlope = Math.atan(2 * bend * clamp(-this.stem.pos[1] / H, 0, 1.3));
    // The far arm and leg go behind: the side toward which Pip turns (its x * turn > 0).
    for (const side of SIDES) {
      const x = this.arms[side].nodes[0].pos[0];
      const far = x * turn > 0 && Math.abs(turn) > 0.22, near = Math.abs(turn) < 0.12 || x * turn < 0;
      const arm = this.arms[side];
      if (far && !arm.behind) { this.body.setChildIndex(arm.nodes[0].node, this.body.getChildIndex(this.mesh)); arm.behind = true; }
      else if (near && arm.behind) { this.body.setChildIndex(arm.nodes[0].node, this.body.children.length - 1); arm.behind = false; }
    }
    const lr = this.legs[SIDE_R].nodes[0].node, ll = this.legs[SIDE_L].nodes[0].node;
    const farLeg = turn * this.legs[SIDE_R].nodes[0].pos[0] > 0 ? lr : ll;  // drawn first: behind
    if (this.body.getChildIndex(farLeg) > this.body.getChildIndex(farLeg === lr ? ll : lr)) {
      this.body.swapChildren(lr, ll);
    }
  }

  // Arm from R-space angles: upper bone u, lower bone l, hand art rotation h (0 = as drawn).
  setArm(side, u, l, h) {
    const a = this.rest.arm, n = this.arms[side].nodes;
    const ur = u - a.axU, lr = l - u + a.axU - a.axL, hr = h - l + a.axL;
    n[0].node.rotation = side === SIDE_L ? -ur : ur;
    n[1].node.rotation = lr;
    this.arms[side].end.node.rotation = hr;
  }

  // Two-bone IK in R-space for an arm: wrist to (tx, ty). Returns { u, l } near rest angles.
  armIK(side, tx, ty, out) {
    const a = this.rest.arm;
    this.shoulder(side, this._v);
    twoBoneIK(this._v[0], this._v[1], tx, ty, a.l1, a.l2, Math.sign(a.root[0]) || -1, this._ik);
    out.u = a.u + wrapAngle(this._ik.a1 - a.u);
    out.l = out.u + wrapAngle(this._ik.a2 - out.u);
    out.reach = this._ik.reach;
    return out;
  }

  // Leg IK: ankle to (tx, ty) in R-space body coordinates, foot art kept at world angle footRot.
  legIK(side, tx, ty, footRot) {
    const g = this.rest.leg, n = this.legs[side].nodes, root = n[0].node.position;
    const rx = side === SIDE_L ? -root.x : root.x;
    twoBoneIK(rx, root.y, tx, ty, g.l1, g.l2, Math.sign(g.root[0]) || -1, this._ik);
    const u = g.u + wrapAngle(this._ik.a1 - g.u), l = u + wrapAngle(this._ik.a2 - u);
    const ur = u - g.axU, lr = l - u + g.axU - g.axL;
    n[0].node.rotation = side === SIDE_L ? -ur : ur;
    n[1].node.rotation = lr;
    n[2].node.rotation = footRot - (ur + lr);
  }

  // R-space body point of a side's shoulder (deformed, turned, with any shoulder offset).
  shoulder(side, out) {
    const p = this.arms[side].nodes[0].node.position;
    out[0] = side === SIDE_L ? -p.x : p.x; out[1] = p.y; return out;
  }

  // Global (canvas) point -> body coordinates, and back. The root is never rotated.
  toBody(gx, gy, out) {
    const r = this.root, b = this.body;
    const x = (gx - r.x) / r.scale.x - b.x, y = (gy - r.y) / r.scale.y - b.y;
    return rot(x, y, -b.rotation, out);
  }
  fromBody(x, y, out) {
    const r = this.root, b = this.body;
    rot(x, y, b.rotation, out);
    out[0] = (out[0] + b.x) * r.scale.x + r.x; out[1] = (out[1] + b.y) * r.scale.y + r.y;
    return out;
  }

  // Every texture Pip may show, drawn once off screen so the GPU has them before any action.
  warmUp(renderer) {
    const all = new Container();
    const seen = new Set();
    const add = (t) => { if (t && !seen.has(t)) { seen.add(t); const s = new Sprite(t); s.scale.set(0.01); all.addChild(s); } };
    for (const t of Object.values(this.tex)) add(t);
    add(glowTexture());
    const target = RenderTexture.create({ width: 4, height: 4 });
    renderer.render({ container: all, target });
    renderer.render({ container: this.root, target });
    all.destroy({ children: true });
    target.destroy(true);
  }
}

// A soft radial glow, drawn once on a canvas.
let glowTex = null;
function glowTexture() {
  if (glowTex) return glowTex;
  const c = document.createElement("canvas");
  c.width = c.height = 128;
  const g = c.getContext("2d");
  const grad = g.createRadialGradient(64, 64, 0, 64, 64, 64);
  grad.addColorStop(0, "rgba(255,220,120,0.9)");
  grad.addColorStop(0.35, "rgba(255,190,90,0.45)");
  grad.addColorStop(1, "rgba(255,170,60,0)");
  g.fillStyle = grad;
  g.fillRect(0, 0, 128, 128);
  glowTex = Texture.from(c);
  return glowTex;
}
