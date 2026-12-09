// Pip's skeleton: a tree of Pixi nodes built from the rig. Every node's origin is its pivot.
// The body is a mesh that squashes and stretches (area kept) and bends; whatever hangs on it
// moves with the deformation. Pip's right-side limbs are drawn from the kit, the left side is
// the same chain mirrored. Face parts use the kit's _r and _l art.
//
// Angles used by poses are in "R-space": body-local, as for Pip's right side. The left side
// takes the same numbers and shows them mirrored, so every gesture is symmetric for free.

import { Container, Sprite, MeshPlane, Texture } from "../vendor/pixi-8.23.0.min.mjs";
import { FAMILIES } from "./parts.js";
import { twoBoneIK, wrapAngle, clamp } from "./math.js";

export const SIDE_R = 0, SIDE_L = 1;
const MESH_X = 6, MESH_Y = 9;
const BODY_CHILDREN = ["stem", "heart", "eye", "blush", "cheek", "mouth", "arm_upper", "leg_upper"];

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
  apply(r, mirror = false, chainRoot = false) {
    if (!r) return;
    if (this.sprite) {
      const px = mirror && !chainRoot ? this.sprite.texture.width - r.pivot[0] : r.pivot[0];
      this.sprite.position.set(-px, -r.pivot[1]);
    }
    this.pos = [mirror ? -r.pos[0] : r.pos[0], r.pos[1]];
    this.restRot = mirror ? -r.rot : r.rot;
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
    for (const [v] of FAMILIES[fam]) {
      const t = tex[`${fam}_${v}${left ? "@l" : ""}`] || tex[`${fam}_${v}`];
      if (!t) continue;
      const s = new Sprite(t);
      s.visible = false;
      this.sprites[v] = s;
      this.node.addChild(s);
    }
    this.current = null;
  }
  apply(parts, mirror = false) {
    const r = parts[this.fam];
    if (r) {
      this.pos = [mirror ? -r.pos[0] : r.pos[0], r.pos[1]];
      this.restRot = mirror ? -r.rot : r.rot;
      this.node.position.set(this.pos[0], this.pos[1]);
      this.node.rotation = this.restRot;
      this.node.scale.set(r.scale);
    }
    for (const [v, s] of Object.entries(this.sprites)) {
      const vr = parts[`${this.fam}_${v}`];
      if (!vr) continue;
      const flip = mirror && this.left;
      s.pivot.set(flip ? s.texture.width - vr.pivot[0] : vr.pivot[0], vr.pivot[1]);
      s.position.set(flip ? -vr.pos[0] : vr.pos[0], vr.pos[1]);
      s.rotation = flip ? -vr.rot : vr.rot;
      s.scale.set(vr.scale ?? 1);
    }
  }
  has(v) { return !!this.sprites[v]; }
  show(v) {
    if (!this.sprites[v]) return false;
    if (this.current === v) return true;
    for (const [k, s] of Object.entries(this.sprites)) { s.visible = k === v; s.alpha = 1; }
    this.current = v;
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

    // Body mesh.
    this.mesh = new MeshPlane({ texture: tex.body, verticesX: MESH_X, verticesY: MESH_Y });
    this.meshRest = Float32Array.from(this.mesh.geometry.positions);

    // Chains, R and L.
    const chain = (ids, endFam) => [0, 1].map(() => {
      const nodes = ids.map((id) => new Part(tex[id]));
      for (let i = 1; i < nodes.length; i++) nodes[i - 1].node.addChild(nodes[i].node);
      const end = endFam ? new Family(endFam, tex) : null;
      if (end) nodes[nodes.length - 1].node.addChild(end.node);
      return { nodes, end };
    });
    this.arms = chain(["arm_upper", "arm_lower"], "hand");
    this.legs = chain(["leg_upper", "leg_lower", "foot"], null);

    // Stem with leaves and bud.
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
    this.eyes = [0, 1].map((side) => {
      const left = side === SIDE_L;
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
      return { eye, ball, white, pupil, closed, lidLower, lidUpper, brow, blush, cheek };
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

    this.squash = 0; this.bend = 0;
    this._v = [0, 0]; this._w = [0, 0]; this._ik = {};
  }

  // Place everything from the rig, at rest.
  applyRig(rig) {
    const P = rig.parts;
    this.rig = rig;
    const bp = P.body.pivot;
    this.pivot = bp;
    this.H = Math.max(40, bp[1]);
    this.mesh.position.set(-bp[0], -bp[1]);

    this.stem.apply(P.stem); this.leafL.apply(P.leaf_left); this.leafR.apply(P.leaf_right); this.bud.apply(P.bud);
    this.heart.apply(P.heart);
    const hd = P.heart.pivot, hg = (P.heart_glow || P.heart).pivot;
    this.heartDim.position.set(-hd[0], -hd[1]);
    this.heartLit.position.set(-hg[0], -hg[1]);
    this.heartGlowFx.scale.set((this.heartDim.texture.width * 2.4) / 128);

    for (const side of [SIDE_R, SIDE_L]) {
      const m = side === SIDE_L;
      const a = this.arms[side], l = this.legs[side];
      a.nodes[0].apply(P.arm_upper, m, true); a.nodes[1].apply(P.arm_lower);
      a.end.apply(P); a.end.show(a.end.current || "relaxed");
      l.nodes[0].apply(P.leg_upper, m, true); l.nodes[1].apply(P.leg_lower); l.nodes[2].apply(P.foot);
      const e = this.eyes[side];
      e.eye.apply(P.eye, m); e.pupil.apply(P.pupil, m);
      e.white.position.set(m ? -(e.white.texture.width - P.eye.pivot[0]) : -P.eye.pivot[0], -P.eye.pivot[1]);
      for (const f of [e.closed, e.lidLower, e.lidUpper, e.brow]) f.apply(P, m);
      e.blush.apply(P.blush, m); e.cheek.apply(P.cheek, m);
    }
    this.mouth.apply(P);
    this.shadow.apply(P.shadow);

    // What hangs on the body: its rest position in body pixels, moved by the deformation.
    this.attached = [];
    const attach = (part) => part && part.pos && this.attached.push({ node: part.node, x: part.pos[0], y: part.pos[1], part });
    attach(this.stem); attach(this.heart);
    for (const side of [SIDE_R, SIDE_L]) {
      attach(this.arms[side].nodes[0]); attach(this.legs[side].nodes[0]);
      const e = this.eyes[side];
      attach(e.eye); attach(e.blush); attach(e.cheek);
    }
    attach(this.mouth);

    this._geometry(P);
    this.pose = this.restPose();
    this.setArm(SIDE_R, this.rest.arm.u, this.rest.arm.l, this.rest.arm.h);
    this.setArm(SIDE_L, this.rest.arm.u, this.rest.arm.l, this.rest.arm.h);
    this.deform(0, 0);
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
    // Ankle at rest (R side), and the lowest point of the foot: the ground.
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
      const v = key.slice(5);
      const vs = r.scale ?? 1;
      rot((r.tip[0] - r.pivot[0]) * vs, (r.tip[1] - r.pivot[1]) * vs, r.rot || 0, this._v);
      this.tips[v] = [(this._v[0] + r.pos[0]) * arm.sHand, (this._v[1] + r.pos[1]) * arm.sHand];
    }
    // Face anchors (body pixels) used by gestures: chin, head side, chest.
    const mouth = P.mouth.pos;
    const eye = P.eye.pos;
    this.anchors = {
      chin: [mouth[0] + 0.12 * Math.abs(eye[0]) * Math.sign(arm.root[0]), mouth[1] + 0.07 * this.H],
      headSide: [arm.root[0] * 0.95, eye[1] - 0.32 * this.H],
      chest: [0, mouth[1] * 0.55],
      mouth, eye,
    };
  }

  restPose() { return { u: this.rest.arm.u, l: this.rest.arm.l, h: this.rest.arm.h }; }

  // Squash (+ taller, - flatter; area kept) and bend (top moves sideways, in body heights).
  deform(squash, bend) {
    this.squash = squash; this.bend = bend;
    const sy = 1 + squash, sx = 1 / sy, H = this.H;
    const pos = this.mesh.geometry.positions, rest = this.meshRest, [px, py] = this.pivot;
    for (let i = 0; i < pos.length; i += 2) {
      const x = rest[i] - px, y = rest[i + 1] - py;
      const h = clamp(-y / H, 0, 1.3);
      pos[i] = x * sx + bend * h * h * H + px;
      pos[i + 1] = y * sy + py;
    }
    this.mesh.geometry.getBuffer("aPosition").update();
    for (const a of this.attached) {
      const h = clamp(-a.y / H, 0, 1.3);
      a.node.position.set(a.x * sx + bend * h * h * H, a.y * sy);
    }
    // The stem leans with the slope of the bent top.
    this.stemSlope = Math.atan(2 * bend * clamp(-this.stem.pos[1] / H, 0, 1.3));
  }

  // Deformed body position of a rest body point (no allocation: writes out).
  deformPoint(x, y, out) {
    const sy = 1 + this.squash, h = clamp(-y / this.H, 0, 1.3);
    out[0] = x / sy + this.bend * h * h * this.H; out[1] = y * sy; return out;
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
    const a = this.rest.arm, root = this.arms[side].nodes[0].node.position;
    const rx = side === SIDE_L ? -root.x : root.x;
    twoBoneIK(rx, root.y, tx, ty, a.l1, a.l2, Math.sign(a.root[0]) || -1, this._ik);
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

  // R-space body point of a side's shoulder (deformed).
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
