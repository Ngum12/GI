// A human character's skeleton: both views (front and 3/4) built from the rig, one shown at a
// time. Each view has frames that share the torso's transform (back arm, hips and legs, torso,
// head, front arm), so arms can go behind or in front of the body and the head while every
// shoulder stays on the torso.
//
// Coordinates for the actions are Pip's (skeleton.js): "R-space" angles and points in the
// torso's frame, as for the character's right side; the left side takes the same numbers
// mirrored. The front view's left limbs mirror the right ones' art; the 3/4 view has near and
// far art (facing left; mirrored to face right) and the side each one plays swaps with the
// facing. setArm / armIK / shoulder hide all of that from the actions.

import { Container, Sprite, Graphics, Texture, RenderTexture } from "../vendor/pixi-8.23.0.min.mjs";
import { SIDE_R, SIDE_L } from "./skeleton.js";
import { HAND_ART, HAND_ALIAS, EYE_UNITS, LIMB_UNITS, GROUPS, twinKey } from "./human-kit.js";
import { bbox } from "./autorig.js";
import { twoBoneIK, wrapAngle, clamp } from "./math.js";

const PI = Math.PI;
const SIDES = [SIDE_R, SIDE_L];

// One rigged image: a node whose origin is the pivot.
export class HPart {
  constructor(tex, key) {
    this.key = key;
    this.node = new Container();
    this.sprite = tex ? new Sprite(tex) : null;
    if (this.sprite) this.node.addChild(this.sprite);
    this.pos = [0, 0]; this.restRot = 0; this.restScale = 1; this.ok = false;
  }
  // mirrored: placed as the mirror image about x = mx (the parent's centre line); flip: the art
  // shows mirrored; twin: the art is its own mirrored drawing (its pivot is mirrored).
  apply(r, { mirrored = false, mx = 0, flip = false, twin = false } = {}) {
    this.ok = !!r;
    this.node.visible = !!r && (!this.sprite || !!this.sprite.texture);
    if (!r) return;
    const x = mirrored ? 2 * mx - r.pos[0] : r.pos[0];
    this.pos = [x, r.pos[1]];
    this.restRot = mirrored ? -r.rot : r.rot;
    this.restScale = r.scale;
    this.node.position.set(x, r.pos[1]);
    this.node.rotation = this.restRot;
    this.node.scale.set(r.scale);
    if (this.sprite) {
      this.sprite.pivot.set(twin ? this.sprite.texture.width - r.pivot[0] : r.pivot[0], r.pivot[1]);
      this.sprite.scale.set(flip ? -1 : 1, 1);
    }
  }
}

// A family (brows, lids, mouths, hands): one placement, one sprite per variant.
export class HFamily {
  constructor(variants, tex, key, { twin = false } = {}) {
    this.key = key;
    this.node = new Container();
    this.sprites = {}; this.list = [];
    for (const [v, texKey] of variants) {
      const t = tex[twin ? twinKey(texKey) : texKey] || tex[texKey];
      if (!t) continue;
      const s = new Sprite(t);
      s.visible = false; s.vScale = 1; s.flipX = 1;
      this.sprites[v] = s; this.list.push([v, s]);
      this.node.addChild(s);
    }
    this.current = null; this.flipped = false;
    this.pos = [0, 0]; this.restRot = 0; this.restScale = 1;
  }
  // place: the placement entry; prefix: the variants' key prefix. mirrored / mx: as HPart.
  // flipArt: the variants show mirrored (offsets mirrored too); twin: mirrored drawings.
  apply(P, place, prefix, { mirrored = false, mx = 0, flipArt = false, twin = false } = {}) {
    const r = P[place];
    if (r) {
      const x = mirrored ? 2 * mx - r.pos[0] : r.pos[0];
      this.pos = [x, r.pos[1]];
      this.restRot = mirrored ? -r.rot : r.rot;
      this.restScale = r.scale;
      this.node.position.set(x, r.pos[1]);
      this.node.rotation = this.restRot;
      this.node.scale.set(r.scale);
    }
    const m = mirrored || flipArt || twin;
    this.mirrorArt = m;  // variant offsets are mirrored (the rig editor needs to know)
    for (const [v, s] of this.list) {
      const vr = P[`${prefix}_${v}`];
      if (!vr) { s.ok = false; continue; }
      s.ok = true;
      s.pivot.set(twin ? s.texture.width - vr.pivot[0] : vr.pivot[0], vr.pivot[1]);
      s.position.set(m ? -vr.pos[0] : vr.pos[0], vr.pos[1]);
      s.rotation = m ? -vr.rot : vr.rot;
      s.vScale = vr.scale ?? 1;
      s.flipX = flipArt ? -1 : 1;
      s.scale.set(s.flipX * s.vScale, s.vScale);
    }
    this.current = null;
  }
  has(v) { return !!this.sprites[v]?.ok; }
  show(v, flip = false) {
    const s = this.sprites[v];
    if (!s || !s.ok) return false;
    if (this.current === v && this.flipped === flip) return true;
    for (const [, x] of this.list) { x.visible = x === s; x.alpha = 1; }
    s.scale.set((flip ? -1 : 1) * s.flipX * s.vScale, s.vScale);
    this.current = v; this.flipped = flip;
    return true;
  }
  // Two variants at once: b over a, b at alpha k (mouth blends).
  blend(a, b, k) {
    for (const [, x] of this.list) x.visible = false;
    const sa = this.sprites[a], sb = this.sprites[b];
    if (sa && sa.ok) { sa.visible = true; sa.alpha = 1; }
    if (sb && sb.ok && b !== a && k > 0.01) {
      sb.visible = true; sb.alpha = k;
      if (this.node.getChildIndex(sb) !== this.node.children.length - 1) this.node.setChildIndex(sb, this.node.children.length - 1);
    }
    this.current = k > 0.5 ? b : a;
  }
}

// Hands: each gesture has palm and back art; the wrist's rotation (and the gesture's bias)
// picks one, with a little hysteresis so it does not flicker.
export class HHand extends HFamily {
  constructor(variants, tex, key) { super(variants, tex, key); this.face = "back"; }
  base(v) { return HAND_ALIAS[v] || v; }
  artKey(v) {
    v = this.base(v);
    if (this.has(v)) return v;
    const a = `${v}_${this.face}`, b = `${v}_${this.face === "palm" ? "back" : "palm"}`;
    return this.has(a) ? a : this.has(b) ? b : null;
  }
  hasHand(v) { return !!this.artKey(v); }
  // h: the hand's R-space rotation (0: upright, fingers up).
  choose(v, h) {
    const art = HAND_ART[this.base(v)] || {};
    const score = Math.cos(h) + (art.bias || 0);
    if (this.face === "back" && score > 0.15) this.face = "palm";
    else if (this.face === "palm" && score < -0.15) this.face = "back";
  }
  showHand(v) {
    const k = this.artKey(v);
    if (!k) return null;
    this.show(k, !!HAND_ART[this.base(v)]?.flip);
    return k;
  }
}

// A lid drawn in code: skin above an arched edge with a lash line, sliding down over the eye.
function lidTexture(w, h, skin) {
  const c = document.createElement("canvas");
  const W = Math.ceil(w * 1.5), Hh = Math.ceil(h * 1.4);
  c.width = W; c.height = Hh;
  const g = c.getContext("2d");
  const lash = Math.max(2, h * 0.06), sag = h * 0.22;
  const edge = Hh - lash;  // the arch's ends
  g.fillStyle = `rgb(${skin.map((v) => Math.round(v)).join(",")})`;
  g.beginPath();
  g.moveTo(0, 0); g.lineTo(W, 0); g.lineTo(W, edge);
  g.quadraticCurveTo(W / 2, edge - 2 * sag, 0, edge);
  g.closePath(); g.fill();
  g.strokeStyle = "rgb(42,24,18)"; g.lineWidth = lash; g.lineCap = "round";
  g.beginPath(); g.moveTo(W * 0.04, edge - sag * 0.15); g.quadraticCurveTo(W / 2, edge - 2 * sag, W * 0.96, edge - sag * 0.15); g.stroke();
  const t = Texture.from(c);
  return { tex: t, anchorY: (edge - sag) / Hh, sag };
}

// One eye: white, iris and the code lid inside a mask the shape of the white; the kit's lids,
// closed eyes and brow on top.
class HEye {
  constructor(kit, view, unit, twin, side) {
    const g = GROUPS[view].face, art = twin ? unit.twin : unit.art;
    const tex = kit.tex;
    this.unit = unit.id; this.twin = twin; this.side = side;
    this.whiteKey = `${g}/eyewhite_${art}`;
    this.node = new Container();
    this.inner = new Container();
    this.white = new Sprite(tex[this.whiteKey] || Texture.EMPTY);
    this.iris = new HPart(tex[`${g}/iris_${art}`], `${unit.id}_iris`);
    const sh = kit.shapes[this.whiteKey];
    this.box = sh ? bbox(sh) : [0, 0, this.white.texture.width, this.white.texture.height];
    const bw = this.box[2] - this.box[0], bh = this.box[3] - this.box[1];
    this.lidArt = lidTexture(bw, bh, kit.skin[view]);
    this.lid = new Sprite(this.lidArt.tex);
    this.lid.anchor.set(0.5, this.lidArt.anchorY);
    this.mask = new Graphics();
    this.inner.addChild(this.white, this.iris.node, this.lid);
    this.inner.mask = this.mask;
    const fams = kit.spec.families;
    const fam = (name) => new HFamily(fams[`${unit.id}_${name}`].variants, tex, `${unit.id}_${name}`, { twin });
    this.closed = fam("closed"); this.lidLow = fam("lidlow"); this.lidUp = fam("lidup"); this.brow = fam("brow");
    this.node.addChild(this.inner, this.mask, this.closed.node, this.lidLow.node, this.lidUp.node, this.brow.node);
  }
  apply(P, mirrored, mx) {
    const r = P[`${this.unit}_eye`];
    this.ok = !!r;
    this.node.visible = !!r;
    if (!r) return;
    const tw = this.white.texture.width;
    const px = this.twin ? tw - r.pivot[0] : r.pivot[0];
    this.pivot = [px, r.pivot[1]];
    const x = mirrored ? 2 * mx - r.pos[0] : r.pos[0];
    this.pos = [x, r.pos[1]];
    this.node.position.set(x, r.pos[1]);
    this.node.rotation = mirrored ? -r.rot : r.rot;
    this.node.scale.set(r.scale);
    this.white.position.set(-px, -r.pivot[1]);
    this.iris.apply(P[`${this.unit}_iris`], { mirrored, mx: 0, twin: this.twin });
    this.irisRest = [...this.iris.pos];
    const opts = { mirrored, mx: 0, twin: this.twin };
    for (const [f, name] of [[this.closed, "closed"], [this.lidLow, "lidlow"], [this.lidUp, "lidup"], [this.brow, "brow"]]) {
      f.apply(P, `${this.unit}_${name}`, `${this.unit}_${name}`, opts);
    }
    // The mask and the lid's travel, in the eye's own pixels (origin at the pivot).
    const b = this.box;
    const x0 = (this.twin ? tw - b[2] : b[0]) - px, x1 = (this.twin ? tw - b[0] : b[2]) - px;
    const y0 = b[1] - r.pivot[1], y1 = b[3] - r.pivot[1];
    this.cx = (x0 + x1) / 2; this.cy = (y0 + y1) / 2; this.w = x1 - x0; this.h = y1 - y0;
    this.mask.clear().ellipse(this.cx, this.cy, this.w * 0.5, this.h * 0.5).fill(0xffffff);
    this.openY = y0 - this.lidArt.sag;
    this.shutY = y1 - this.h * 0.06;
    this.lid.position.set(this.cx, this.openY);
    this.lidUpRest = this.lidUp.pos[1];
  }
}

// An arm or a leg: upper and lower bone, then the hand family or the shoe. flip: the chain's
// angles are the mirror of R-space (it plays the side that is drawn mirrored).
class Limb {
  constructor(kit, unit, view, { arm, flipArt, flip }) {
    const tex = kit.tex, spec = kit.spec;
    this.arm = arm; this.flipArt = flipArt; this.flip = flip; this.unit = unit.id;
    const k = arm ? ["arm", "forearm", "hand"] : ["leg", "shin", "shoe"];
    this.keys = k.map((x) => `${unit.id}_${x}`);
    this.upper = new HPart(tex[spec.parts[this.keys[0]]?.tex], this.keys[0]);
    this.lower = new HPart(tex[spec.parts[this.keys[1]]?.tex], this.keys[1]);
    if (arm) this.end = new HHand(spec.families.hand.variants, tex, this.keys[2]);
    else this.end = new HPart(tex[spec.parts[this.keys[2]]?.tex], this.keys[2]);
    // Hands tuck behind the forearm and the forearm behind the sleeve; the shoe goes over the sock.
    this.lower.node.addChildAt(this.end.node, arm ? 0 : this.lower.node.children.length);
    this.upper.node.addChildAt(this.lower.node, 0);
  }
  apply(P, mirrored, mx) {
    const f = this.flipArt;
    this.upper.apply(P[this.keys[0]], { mirrored, mx, flip: f });
    this.lower.apply(P[this.keys[1]], { mirrored, mx: 0, flip: f });
    if (this.arm) this.end.apply(P, this.keys[2], "hand", { mirrored, mx: 0, flipArt: this.flip });
    else this.end.apply(P[this.keys[2]], { mirrored, mx: 0, flip: f });
    this.ok = this.upper.ok && this.lower.ok;
    const lp = this.lower.pos, ep = this.end.pos;
    this.axU = Math.atan2(lp[1], lp[0]); this.axL = Math.atan2(ep[1], ep[0]);
    this.l1 = Math.hypot(lp[0], lp[1]) * this.upper.restScale;
    this.l2 = Math.hypot(ep[0], ep[1]) * this.upper.restScale * this.lower.restScale;
    this.s2 = this.upper.restScale * this.lower.restScale;
    // Rest: container-frame bone directions and the end's rotation.
    this.restAu = this.upper.restRot + this.axU;
    this.restAl = this.upper.restRot + this.lower.restRot + this.axL;
    this.restH = this.upper.restRot + this.lower.restRot + this.end.restRot;
  }
  // Container frame: bone directions Au, Al and the end's rotation Hr.
  setC(Au, Al, Hr) {
    this.upper.node.rotation = Au - this.axU;
    this.lower.node.rotation = (Al - this.axL) - (Au - this.axU);
    this.end.node.rotation = Hr - (Al - this.axL);
    this.Au = Au; this.Al = Al; this.Hr = Hr;
  }
  toC(a) { return this.flip ? PI - a : a; }
  rotC(h) { return this.flip ? -h : h; }
  rest() {
    return { u: this.toC(this.restAu), l: this.toC(this.restAl), h: this.flip ? -this.restH : this.restH };
  }
}

export class HumanSkeleton {
  constructor(kit) {
    this.kit = kit;
    this.tex = kit.tex;
    this.root = new Container();  // origin: the ground under the waist
    this.shadow = new HPart(kit.tex["body-front/ground_shadow"], "shadow");
    this.body = new Container();
    this.root.addChild(this.shadow.node, this.body);
    this.views = {};
    for (const view of ["front", "q"]) this.views[view] = this._buildView(view);
    this.view = this.views.front;
    this.mirror = 1;
    this.turn = 0;
    this._v = [0, 0]; this._ik = {}; this._pt = { x: 0, y: 0 };
  }

  _buildView(name) {
    const kit = this.kit, tex = kit.tex, spec = kit.spec;
    const p = name === "front" ? "f" : "q";
    const part = (k) => new HPart(tex[spec.parts[`${p}_${k}`]?.tex], `${p}_${k}`);
    const V = { name, p, container: new Container() };
    V.frames = {};
    for (const f of ["back", "lower", "torso", "head", "front"]) { V.frames[f] = new Container(); V.container.addChild(V.frames[f]); }
    V.torso = part("torso"); V.badge = part("badge"); V.neck = part("neck"); V.hips = part("hips");
    V.skirt = !!spec.parts[`${p}_hips`]?.skirt;
    V.torso.node.addChild(V.badge.node);
    V.frames.torso.addChild(V.neck.node, V.torso.node);
    V.frames.lower.addChild(V.hips.node);  // legs go under it (below)
    // Head: hair back, ears, the head, the face (mouth, cheeks, eyes), hair front.
    V.head = part("head");
    V.face = new Container();
    V.hairBack = part("hair_back"); V.hairFront = part("hair_front");
    V.ears = [part("ear")];
    V.blush = [part("blush")]; V.cheek = [part("cheek")];
    V.mouth = new HFamily(spec.families[`${p}_mouth`].variants, tex, `${p}_mouth`);
    V.eyes = [];
    for (const unit of EYE_UNITS[name]) {
      V.eyes.push(new HEye(kit, name, unit, false, name === "front" ? SIDE_R : unit.id === "q_f" ? SIDE_R : SIDE_L));
      if (unit.twin) V.eyes.push(new HEye(kit, name, unit, true, SIDE_L));
    }
    if (name === "front") {
      const twin = (k) => new HPart(tex[twinKey(spec.parts[`f_${k}`].tex)], `f_${k}`);
      V.ears.push(twin("ear")); V.blush.push(twin("blush")); V.cheek.push(twin("cheek"));
    }
    const headNode = V.head.node;
    headNode.removeChild(V.head.sprite);
    headNode.addChild(V.hairBack.node);
    if (name === "front") for (const e of V.ears) headNode.addChild(e.node);
    headNode.addChild(V.head.sprite);
    if (name !== "front") for (const e of V.ears) headNode.addChild(e.node);
    headNode.addChild(V.face);
    V.face.addChild(V.mouth.node);
    for (const b of V.blush) V.face.addChild(b.node);
    for (const c of V.cheek) V.face.addChild(c.node);
    const eyes = name === "front" ? V.eyes : [...V.eyes].reverse();  // far eye first
    for (const e of eyes) V.face.addChild(e.node);
    headNode.addChild(V.hairFront.node);
    V.frames.head.addChild(headNode);
    // Limbs. Front: right (viewer's left) and its mirror. 3/4: near (in front) and far (behind).
    V.limbs = {};
    if (name === "front") {
      const u = LIMB_UNITS.front[0];
      V.arms = [new Limb(kit, u, name, { arm: true, flipArt: false, flip: false }), new Limb(kit, u, name, { arm: true, flipArt: true, flip: true })];
      V.legs = [new Limb(kit, u, name, { arm: false, flipArt: false, flip: false }), new Limb(kit, u, name, { arm: false, flipArt: true, flip: true })];
      for (const a of V.arms) V.frames.front.addChild(a.upper.node);
      for (const l of V.legs) V.frames.lower.addChildAt(l.upper.node, 0);
    } else {
      const [n, f] = LIMB_UNITS.q;
      V.near = { arm: new Limb(kit, n, name, { arm: true, flipArt: false, flip: true }), leg: new Limb(kit, n, name, { arm: false, flipArt: false, flip: true }) };
      V.far = { arm: new Limb(kit, f, name, { arm: true, flipArt: false, flip: false }), leg: new Limb(kit, f, name, { arm: false, flipArt: false, flip: false }) };
      V.frames.back.addChild(V.far.arm.upper.node);
      V.frames.front.addChild(V.near.arm.upper.node);
      V.frames.lower.addChildAt(V.near.leg.upper.node, 0);
      V.frames.lower.addChildAt(V.far.leg.upper.node, 0);
      V.arms = [V.far.arm, V.near.arm]; V.legs = [V.far.leg, V.near.leg];  // facing left
    }
    this.body.addChild(V.container);
    V.container.visible = false;
    return V;
  }

  // Place everything from the rig, at rest.
  applyRig(rig) {
    const P = rig.parts;
    this.rig = rig;
    for (const V of Object.values(this.views)) this._applyView(V, P);
    this.setView("front", 1);
    this._metrics();
  }

  _applyView(V, P) {
    const p = V.p;
    V.torso.apply(P[`${p}_torso`]);
    const tr = P[`${p}_torso`];
    V.scale = tr ? tr.scale : 1;
    // The frames carry the torso's own transform; the torso node itself sits at the origin.
    V.torso.node.position.set(0, 0); V.torso.node.scale.set(1); V.torso.node.rotation = 0;
    V.badge.apply(P[`${p}_badge`]);
    V.badge.node.visible = V.badge.ok && !this.kit.badge[V.name];
    V.neck.apply(P[`${p}_neck`]);
    V.hips.apply(P[`${p}_hips`]);
    V.head.apply(P[`${p}_head`]);
    V.headRest = [...V.head.pos];
    V.hairBack.apply(P[`${p}_hair_back`]); V.hairFront.apply(P[`${p}_hair_front`]);
    // Twins mirror about the head's centre line.
    const hw = V.head.sprite?.texture.width || 0, hp = P[`${p}_head`]?.pivot || [0, 0];
    const hmx = hw / 2 - hp[0];
    V.ears[0].apply(P[`${p}_ear`]); V.blush[0].apply(P[`${p}_blush`]); V.cheek[0].apply(P[`${p}_cheek`]);
    if (V.ears[1]) {
      V.ears[1].apply(P.f_ear, { mirrored: true, mx: hmx, twin: true });
      V.blush[1].apply(P.f_blush, { mirrored: true, mx: hmx, twin: true });
      V.cheek[1].apply(P.f_cheek, { mirrored: true, mx: hmx, twin: true });
    }
    V.mouth.apply(P, `${p}_mouth`, `${p}_mouth`);
    for (const e of V.eyes) e.apply(P, e.twin, hmx);
    // Limbs: the front view's left side mirrors the right about the torso's centre line.
    const tw = V.torso.sprite?.texture.width || 0, tp = tr?.pivot || [0, 0];
    const tmx = tw / 2 - tp[0];
    for (const l of [...V.arms, ...V.legs]) l.apply(P, V.name === "front" && l.flipArt, tmx);
    V.shadowRig = P[`${p}_shadow`];
    // Rest pose and the ground under the shoes (frame pixels, from the waist).
    const shown = V.container.visible;
    V.container.visible = true;
    for (const f of Object.values(V.frames)) { f.position.set(0, 0); f.rotation = 0; }
    for (const l of V.legs) { const r = l.rest(); l.setC(l.toC(r.u), l.toC(r.l), l.rotC(r.h)); }
    let low = 0;
    for (const l of V.legs) {
      const s = l.end.sprite;
      if (!s || !l.ok) continue;
      const b = s.getBounds();
      for (const [x, y] of [[b.minX, b.maxY], [b.maxX, b.maxY]]) {
        const q = V.frames.lower.toLocal({ x, y });
        low = Math.max(low, q.y);
      }
    }
    V.ground = low;  // in frame pixels (times the frame's scale on screen)
    V.ankles = V.legs.map((l) => {
      const q = V.frames.lower.toLocal(l.end.node.getGlobalPosition());
      return [q.x, q.y];
    });
    V.container.visible = shown;
  }

  // Show a view; mirror -1 shows the 3/4 art facing right.
  setView(name, mirror = 1) {
    const V = this.views[name];
    if (this.view !== V) { this.view.container.visible = false; this.view = V; }
    V.container.visible = true;
    this.mirror = name === "q" ? mirror : 1;
    V.container.scale.set(this.mirror, 1);
    for (const f of Object.values(V.frames)) f.scale.set(V.scale);
    this._sideLimbs();
    this._metrics();
  }

  // Which chain plays which side: front R/L; 3/4 facing left: far = R, near = L (swapped
  // when facing right).
  _sideLimbs() {
    const V = this.view;
    if (V.name === "front") { this.arms = V.arms; this.legs = V.legs; return; }
    const left = this.mirror > 0;
    this.arms = left ? [V.far.arm, V.near.arm] : [V.near.arm, V.far.arm];
    this.legs = left ? [V.far.leg, V.near.leg] : [V.near.leg, V.far.leg];
  }

  // Sizes and body points the actions use, for the view shown (frame pixels, R-space).
  _metrics() {
    const V = this.view;
    const T = this.kit.shapes[this.kit.spec.parts[`${V.p}_torso`]?.tex];
    const tb = T ? bbox(T) : [0, 0, 200, 300];
    this.H = Math.max(40, tb[3] - tb[1]);
    this.R = Math.max(20, (tb[2] - tb[0]) / 2);
    const a = this.arms[SIDE_R];
    if (!a || !a.ok) return;
    const rest = a.rest();
    const sh = this.shoulder(SIDE_R, [0, 0]);
    this.rest = { arm: { ...rest, l1: a.l1, l2: a.l2, root: sh, sHand: a.s2 * a.end.restScale } };
    // Hand length: the relaxed hand at the family's scale.
    const relaxed = a.end.sprites.relaxed_back || a.end.sprites.relaxed_palm;
    this.handLen = relaxed ? relaxed.texture.height * this.rest.arm.sHand * relaxed.vScale : 40;
    // Body points, from the head and torso at rest (R side: x toward the viewer's left).
    const head = V.head.pos, hs = V.head.restScale, hp = this.rig.parts[`${V.p}_head`]?.pivot || [0, 0];
    const hb = this.kit.shapes[this.kit.spec.parts[`${V.p}_head`].tex];
    const box = hb ? bbox(hb) : [0, 0, 200, 260];
    const headPt = (fx, fy) => [head[0] + (box[0] + fx * (box[2] - box[0]) - hp[0]) * hs, head[1] + (box[1] + fy * (box[3] - box[1]) - hp[1]) * hs];
    const toR = (pt) => [this.mirror * pt[0], pt[1]];
    const mouth = V.mouth.pos;
    const mouthY = head[1] + mouth[1] * hs;
    const eye = V.eyes[0];
    const eyeY = eye ? head[1] + eye.pos[1] * hs : mouthY - 0.15 * this.H;
    const chin = toR(headPt(0.5, 0.97));
    const side = headPt(V.name === "front" ? 0.02 : 0.15, 0.2);
    this.anchors = {
      chin: [chin[0] - 0.03 * this.R, chin[1]],
      headSide: [-Math.abs(toR(side)[0] - chin[0]) + chin[0], side[1]],
      chest: [0, -0.68 * this.H],
      heart: [0.3 * this.R, -0.62 * this.H],
      mouth: toR([head[0] + mouth[0] * hs, mouthY]),
      eyeY,
      leaf: toR(headPt(0.5, -0.1)),
      eye: toR([head[0] + (eye ? eye.pos[0] : 0) * hs, eyeY]),
    };
    // Fingertips / pencil tip in the hand's frame (frame pixels, hand art upright).
    this.tips = {};
    for (const [name, key] of [["point", "point_back"], ["point_up", "point_up_back"], ["pencil_hold", "pencil_writing"]]) {
      const r = this.rig.parts[`hand_${key}`];
      if (!r || !r.tip) continue;
      const vs = r.scale ?? 1, c = Math.cos(r.rot || 0), s = Math.sin(r.rot || 0);
      const dx = (r.tip[0] - r.pivot[0]) * vs, dy = (r.tip[1] - r.pivot[1]) * vs;
      this.tips[name] = [(dx * c - dy * s + r.pos[0]) * this.rest.arm.sHand, (dx * s + dy * c + r.pos[1]) * this.rest.arm.sHand];
    }
  }

  // ---- per frame ---------------------------------------------------------------------------
  // The upper frames (torso, head, arms) and the lower one (hips, legs).
  placeFrames(ux, uy, urot, lx, ly, lrot, breath = 0) {
    const V = this.view, m = this.mirror;
    for (const k of ["back", "torso", "head", "front"]) {
      const f = V.frames[k];
      f.position.set(m * ux, uy); f.rotation = m * urot;
    }
    V.frames.lower.position.set(m * lx, ly); V.frames.lower.rotation = m * lrot;
    V.torso.sprite.scale.set(V.torso.sprite.scale.x, 1 + breath);
  }

  // Arm from R-space angles: upper bone u, lower bone l, hand art rotation h.
  setArm(side, u, l, h) {
    const a = this.arms[side];
    if (a && a.ok) a.setC(a.toC(u), a.toC(l), a.rotC(h));
  }
  hand(side) { return this.arms[side]?.end; }
  // The shoulder slides a little toward far targets (R-space offsets).
  slideShoulder(side, dx, dy) {
    const a = this.arms[side];
    if (!a) return;
    const s = this._rToC(side);
    a.upper.node.position.set(a.upper.pos[0] + s * dx, a.upper.pos[1] + dy);
  }
  // R-space x -> frame x: mirrored for the side drawn mirrored (and again for a mirrored view).
  _rToC(side) { return (side === SIDE_L ? -1 : 1) * this.mirror; }

  shoulder(side, out) {
    const a = this.arms[side];
    const p = a.upper.node.position;
    out[0] = this._rToC(side) * p.x; out[1] = p.y;
    return out;
  }

  armIK(side, tx, ty, out) {
    const a = this.arms[side];
    this.shoulder(side, this._v);
    twoBoneIK(this._v[0], this._v[1], tx, ty, a.l1, a.l2, -1, this._ik);
    const r = this.rest.arm;
    out.u = r.u + wrapAngle(this._ik.a1 - r.u);
    out.l = out.u + wrapAngle(this._ik.a2 - out.u);
    out.reach = this._ik.reach;
    return out;
  }

  // Legs keep the feet where they stand at rest (body pixels), tucked up by `tuck` in a jump.
  // Knees bend outward in the front view, forward in the 3/4 view.
  plantLegs(tuck = 0) {
    const V = this.view, S = V.scale;
    for (let i = 0; i < V.legs.length; i++) {
      const l = V.legs[i];
      if (!l.ok) continue;
      const [ax, ay] = V.ankles[i];
      this._pt.x = this.mirror * ax * S; this._pt.y = ay * S - tuck;
      const t = V.frames.lower.toLocal(this._pt, this.body);
      const root = l.upper.node.position;
      const bend = V.name === "front" ? (root.x < 0 ? -1 : 1) : -1;
      twoBoneIK(root.x, root.y, t.x, t.y, l.l1, l.l2, bend, this._ik);
      const r = l.rest();
      const Au = l.toC(r.u) + wrapAngle(this._ik.a1 - l.toC(r.u));
      const Al = Au + wrapAngle(this._ik.a2 - Au);
      l.setC(Au, Al, l.rotC(r.h) - V.frames.lower.rotation * this.mirror);
    }
  }

  // Global (canvas) point -> R-space-ready body coordinates (the upper frame, unmirrored).
  toBody(gx, gy, out) {
    this._pt.x = gx; this._pt.y = gy;
    const q = this.view.frames.front.toLocal(this._pt);
    out[0] = this.mirror * q.x; out[1] = q.y;
    return out;
  }
  fromBody(x, y, out) {
    this._pt.x = this.mirror * x; this._pt.y = y;
    const g = this.view.frames.front.toGlobal(this._pt);
    out[0] = g.x; out[1] = g.y;
    return out;
  }

  // A hand's tip (pointing finger, pencil) now, in canvas pixels.
  tipGlobal(side, name) {
    const a = this.arms[side];
    const k = name === "pencil_hold" ? "pencil_writing" : name === "point" ? (a.end.face === "palm" ? "point_palm" : "point_back") : `${name}_${a.end.face}`;
    const r = this.rig.parts[`hand_${k}`], s = a.end.sprites[k];
    if (!r || !r.tip || !s) return null;
    this._pt.x = r.tip[0]; this._pt.y = r.tip[1];
    const g = s.toGlobal(this._pt);
    return { x: g.x, y: g.y };
  }

  // Every texture drawn once off screen, so nothing uploads when an action starts.
  warmUp(renderer) {
    const all = new Container();
    for (const t of new Set(Object.values(this.tex))) { const s = new Sprite(t); s.scale.set(0.01); all.addChild(s); }
    const target = RenderTexture.create({ width: 4, height: 4 });
    renderer.render({ container: all, target });
    for (const V of Object.values(this.views)) {
      const was = V.container.visible;
      V.container.visible = true;
      renderer.render({ container: this.root, target });
      V.container.visible = was;
    }
    all.destroy({ children: true });
    target.destroy(true);
  }

  // Editable parts of a view for the rig editor: key -> { node, sprite | family, parent }.
  editables(name) {
    const V = this.views[name], out = {};
    const add = (part, extra = {}) => { if (part) out[part.key] = { node: () => part.node, sprite: () => part.sprite, ...extra }; };
    add(V.torso, { sprite: () => V.torso.sprite, frame: () => V.frames.torso });
    add(V.hips); add(V.badge); add(V.neck); add(V.head); add(V.hairBack); add(V.hairFront);
    add(V.ears[0]); add(V.blush[0]); add(V.cheek[0]);
    out[V.mouth.key] = { family: () => V.mouth };
    for (const e of V.eyes) {
      if (e.twin) continue;
      out[`${e.unit}_eye`] = { node: () => e.node, sprite: () => e.white, eye: e };
      add(e.iris);
      for (const f of [e.brow, e.lidUp, e.lidLow, e.closed]) out[f.key] = { family: () => f };
    }
    const limbs = name === "front" ? [V.arms[0], V.legs[0]] : [V.near.arm, V.near.leg, V.far.arm, V.far.leg];
    for (const l of limbs) {
      add(l.upper); add(l.lower);
      if (l.arm) out[l.keys[2]] = { family: () => l.end, hand: true };
      else add(l.end);
    }
    out[`${V.p}_shadow`] = { node: () => this.shadow.node, sprite: () => this.shadow.sprite };
    return out;
  }
}
