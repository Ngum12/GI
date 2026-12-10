// First guess of a human character's rig, for both views, from the shapes of the kit images:
// every pivot (shoulder, elbow, wrist, hip, knee, ankle, neck, jaw, eye centres, the top cut of
// each mouth patch) and a full assembly in the proportions of the character sheets. The rig
// editor only has to fix what looks wrong. Same coordinates as Pip's rig (autorig.js): pos is
// where a part's pivot sits in its parent's image pixels, relative to the parent's pivot.
//
// World frame while guessing: the front torso's image pixels, origin at its pivot (the waist).
// The 3/4 view is scaled so its torso is as tall as the front one.

import { bbox, extreme } from "./autorig.js";
import { HAND_ART, EYE_UNITS, LIMB_UNITS } from "./human-kit.js";

const D = Math.PI / 180;
const r1 = (v) => Math.round(v * 10) / 10;
const r2 = (p) => [r1(p[0]), r1(p[1])];
const r4 = (v) => Math.round(v * 1e4) / 1e4;
const sub = (a, b) => [a[0] - b[0], a[1] - b[1]];
const lerp2 = (a, b, t) => [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t];
const angle = (v) => Math.atan2(v[1], v[0]);
const len = (v) => Math.hypot(v[0], v[1]);
const rotate = (v, a) => [v[0] * Math.cos(a) - v[1] * Math.sin(a), v[0] * Math.sin(a) + v[1] * Math.cos(a)];
const norm = ([x, y]) => { const l = Math.hypot(x, y) || 1; return [x / l, y / l]; };

// Proportions from the character sheets, in torso heights (H) or widths (W).
const P = {
  hipsTop: 1.04,       // waistband width / torso hem width
  hipsY: -0.06,        // waistband top above the hem (H)
  neckW: 0.36, neckY: 0.05,
  headW: 1.08, chinY: 0.11,
  upperArm: 0.62, forearm: 0.42, hand: 0.33, shoulderY: 0.09, shoulderIn: 0.1,
  upperLeg: 0.7, lowerLeg: 0.45, shoe: 0.42, hipX: 0.2,
  eyeW: 0.25, eyeX: 0.23, irisW: 0.8, blushW: 0.2, earH: 0.24, hairW: 1.22, hairUp: 0.2,
  hairBackQ: 1.22,     // 3/4: the hair's right edge, in head widths from the head's left
  qNear: 1, qFar: 0.94,  // 3/4: near and far limbs' lengths against the front's
};

// Opaque span [left, right] of the image row at y (image pixels), or null.
function rowSpan(shape, y) {
  const j = Math.min(shape.gh - 1, Math.max(0, Math.floor(y / shape.sy)));
  let a = -1, b = -1;
  for (let i = 0; i < shape.gw; i++) if (shape.mask[j * shape.gw + i]) { if (a < 0) a = i; b = i; }
  return a < 0 ? null : [a * shape.sx, (b + 1) * shape.sx];
}

// The centre of the first opaque row: where a mouth patch is cut.
function topCentre(shape) {
  const [, y0] = bbox(shape);
  const s = rowSpan(shape, y0 + 0.5 * shape.sy) || [0, shape.w];
  return [(s[0] + s[1]) / 2, y0];
}

// Lay a mouth patch on the head: the scale and offset (head pixels) that best line up the
// patch's jaw outline with the head's. Returns { s, dx, dy } (patch pixel p -> head p*s + d).
export function fitPatch(head, patch) {
  const hb = bbox(head), pb = bbox(patch);
  const rowsH = new Map();
  for (let y = Math.floor(hb[1]); y < hb[3]; y++) { const s = rowSpan(head, y); if (s) rowsH.set(y, s); }
  const rowsP = [];
  for (let j = 0; j < patch.gh; j++) {
    const y = (j + 0.5) * patch.sy;
    if (y < pb[1] + 0.12 * (pb[3] - pb[1])) continue;
    const s = rowSpan(patch, y);
    if (s) rowsP.push([y, s[0], s[1]]);
  }
  const hw = hb[2] - hb[0], hh = hb[3] - hb[1], pw = pb[2] - pb[0];
  const cx = (hb[0] + hb[2]) / 2;
  let best = { e: Infinity, s: hw / pw, dx: 0, dy: hb[1] + hh * 0.4 };
  for (let s = 0.6; s <= 1.4; s += 0.02) {
    const dx0 = cx - ((pb[0] + pb[2]) / 2) * s;
    for (let dx = dx0 - 0.08 * hw; dx <= dx0 + 0.08 * hw; dx += 2) {
      for (let dy = hb[1] + 0.15 * hh; dy <= hb[1] + 0.75 * hh; dy += 2) {
        let e = 0;
        for (const [y, a, b] of rowsP) {
          const h = rowsH.get(Math.floor(dy + y * s));
          e += h ? Math.abs(h[0] - (dx + a * s)) + Math.abs(h[1] - (dx + b * s)) : 60;
        }
        e /= rowsP.length || 1;
        if (e < best.e) best = { e, s, dx, dy };
      }
    }
  }
  return best;
}

// The full first guess. kit: { shapes, spec } from loadHumanKit().
export function autoRigHuman(kit) {
  const S = kit.shapes, spec = kit.spec;
  const parts = {};
  const world = {};  // key -> { pos, rot, scale, pivot }
  const pivots = {};
  const shapeOf = (key) => S[spec.parts[key]?.tex];

  const put = (key, worldPos, rot, scale, pivot) => {
    pivot = pivot || pivots[key] || [0, 0];
    pivots[key] = pivot;
    world[key] = { pos: worldPos, rot, scale, pivot };
    const parent = spec.parts[key]?.parent;
    if (!parent) { parts[key] = entry(pivot, worldPos, rot, scale); return; }
    const pw = world[parent];
    const local = rotate(sub(worldPos, pw.pos), -pw.rot).map((v) => v / pw.scale);
    parts[key] = entry(pivot, local, rot - pw.rot, scale / pw.scale);
  };
  const entry = (pivot, pos, rot, scale) => ({ pivot: r2(pivot), pos: r2(pos), rot: r4(rot), scale: r4(scale), set_by_hand: false });
  // A point of a part's image in the world.
  const toWorld = (key, p) => {
    const w = world[key];
    const v = rotate(sub(p, w.pivot), w.rot);
    return [w.pos[0] + v[0] * w.scale, w.pos[1] + v[1] * w.scale];
  };
  const fam = (key, worldPos, rot, scale, parentKey) => {
    const pw = world[parentKey];
    const local = rotate(sub(worldPos, pw.pos), -pw.rot).map((v) => v / pw.scale);
    parts[key] = entry([0, 0], local, rot - pw.rot, scale / pw.scale);
    world[key] = { pos: worldPos, rot, scale, pivot: [0, 0] };
  };
  const variants = (key, pivotOf) => {
    for (const [v, tex] of spec.families[key].variants) {
      if (S[tex]) parts[`${key}_${v}`] = entry(pivotOf(S[tex]), [0, 0], 0, 1);
    }
  };
  // A limb: pivot at its top end; the next joint near its other end.
  const top = (sh) => extreme(sh, [0, -1], 0.14);
  const end = (sh, piv) => lerp2(piv, extreme(sh, [0, 1], 0.12), 0.92);
  const limb = (key, worldPos, dirDeg, length) => {
    const sh = shapeOf(key);
    const piv = top(sh), e = end(sh, piv);
    const scale = length / Math.max(1, len(sub(e, piv)));
    put(key, worldPos, dirDeg * D - angle(sub(e, piv)), scale, piv);
    return toWorld(key, e);
  };

  // ---- front -------------------------------------------------------------------------------
  const front = { T: shapeOf("f_torso") };
  const [tx0, ty0, tx1, ty1] = bbox(front.T);
  const W = tx1 - tx0, H = ty1 - ty0;
  layout("f", front.T, 1, { W, H, eyes: EYE_UNITS.front, limbs: LIMB_UNITS.front });
  // ---- 3/4 ---------------------------------------------------------------------------------
  const qT = shapeOf("q_torso");
  if (qT) {
    const qb = bbox(qT);
    layout("q", qT, H / (qb[3] - qb[1]), { W, H, eyes: EYE_UNITS.q, limbs: LIMB_UNITS.q });
  }

  // ---- hands (shared by every view) ---------------------------------------------------------
  for (const [v, tex] of spec.families.hand.variants) {
    const sh = S[tex];
    if (!sh) continue;
    const base = v.replace(/_(palm|back)$/, "");
    const art = HAND_ART[base] || { wrist: [0, 1] };
    const w = norm(art.wrist);
    const [bx0, by0, bx1, by1] = bbox(sh);
    const c = [(bx0 + bx1) / 2, (by0 + by1) / 2];
    // Inside the wrist stub, so it tucks under the forearm.
    const pivot = lerp2(extreme(sh, w, 0.1), c, 0.12);
    const e = entry(pivot, [0, 0], art.keep ? 0 : Math.PI / 2 - Math.atan2(w[1], w[0]), 1);
    if (art.tip) e.tip = r2(extreme(sh, norm(art.tip), 0.04));
    parts[`hand_${v}`] = e;
  }
  return { version: 1, parts };

  // One view's layout. p: key prefix; T: torso shape; ts: torso scale (to the front's size).
  function layout(p, T, ts, { W: FW, H: FH, eyes, limbs }) {
    const [x0, y0, x1, y1] = bbox(T);
    const tw = (x1 - x0) * ts, th = (y1 - y0) * ts;
    const q = p === "q";
    put(`${p}_torso`, [0, 0], 0, ts, [(x0 + x1) / 2, y1]);
    const tW = (x) => (x - (x0 + x1) / 2) * ts;  // torso image x -> world x
    const tH = (y) => (y - y1) * ts;

    // Hips: the waistband as wide as the hem, just above it.
    const hips = shapeOf(`${p}_hips`);
    let hipsH = 0.3 * FH;
    if (hips) {
      const hb = bbox(hips);
      const band = rowSpan(hips, hb[1] + 0.06 * (hb[3] - hb[1])) || [hb[0], hb[2]];
      const hem = rowSpan(T, y1 - 0.05 * (y1 - y0)) || [x0, x1];
      const s = (P.hipsTop * (hem[1] - hem[0]) * ts) / Math.max(1, band[1] - band[0]);
      put(`${p}_hips`, [tW((hem[0] + hem[1]) / 2), P.hipsY * FH], 0, s, [(band[0] + band[1]) / 2, hb[1]]);
      hipsH = (hb[3] - hb[1]) * s;
    }
    // Badge (shown only where the torso art has none): on the left chest.
    const badge = shapeOf(`${p}_badge`);
    if (badge) {
      const bb = bbox(badge);
      put(`${p}_badge`, [q ? 0.05 * tw : 0.22 * tw, -0.72 * th], 0, (0.17 * tw) / (bb[2] - bb[0]), [(bb[0] + bb[2]) / 2, (bb[1] + bb[3]) / 2]);
    }
    // Neck at the collar, head on the neck (pivot at the jaw).
    const collar = extreme(T, [0, -1], 0.1);
    const cx = tW(collar[0]);
    const neck = shapeOf(`${p}_neck`);
    if (neck) {
      const nb = bbox(neck);
      put(`${p}_neck`, [cx, -th + P.neckY * th], 0, (P.neckW * FW) / (nb[2] - nb[0]), extreme(neck, [0, 1], 0.12));
    }
    const head = shapeOf(`${p}_head`);
    const hb = bbox(head);
    const hw = hb[2] - hb[0], hh = hb[3] - hb[1];
    const fhb = bbox(shapeOf("f_head"));
    // Both views' heads are as tall as each other; the front one is P.headW torso widths wide.
    const hs = q ? (P.headW * FW * (fhb[3] - fhb[1])) / (fhb[2] - fhb[0]) / hh : (P.headW * FW) / hw;
    const jaw = [(hb[0] + hb[2]) / 2 + (q ? -0.08 * hw : 0), hb[3] - 0.06 * hh];
    put(`${p}_head`, [cx + (q ? -0.05 * FW : 0), -th - P.chinY * FH], 0, hs, jaw);
    const hx = (f) => hb[0] + f * hw, hy = (f) => hb[1] + f * hh;  // head image point

    // Mouth patches: fitted to the head outline; each variant pivots at its top cut.
    const rest = S[spec.families[`${p}_mouth`].variants.find(([v]) => v === "rest")?.[1]];
    let mouthTop = hy(0.42);
    if (rest) {
      const f = fitPatch(head, rest);
      const tc = topCentre(rest);
      mouthTop = f.dy + tc[1] * f.s;
      fam(`${p}_mouth`, toWorld(`${p}_head`, [f.dx + tc[0] * f.s, mouthTop]), 0, hs * f.s, `${p}_head`);
      variants(`${p}_mouth`, topCentre);
    }

    // Eyes, just above the nose (the top of the mouth patch).
    const ref = shapeOf(`${eyes[0].id}_eye`);
    const eb = bbox(ref);
    const es = (P.eyeW * hw * hs) / (eb[2] - eb[0]);  // world scale of the face parts
    const eyeH = (eb[3] - eb[1]) * es / hs;            // eye height in head pixels
    const eyeY = mouthTop - 0.08 * eyeH;
    const eyeX = { f: hx(0.5 - P.eyeX), q_n: hx(0.53), q_f: hx(0.26) };
    for (const e of eyes) {
      const sh = shapeOf(`${e.id}_eye`);
      if (!sh) continue;
      const b = bbox(sh);
      const ew = b[2] - b[0], eh = b[3] - b[1];
      put(`${e.id}_eye`, toWorld(`${p}_head`, [eyeX[e.id], eyeY]), 0, es, [(b[0] + b[2]) / 2, (b[1] + b[3]) / 2]);
      const iris = shapeOf(`${e.id}_iris`);
      if (iris) {
        const ib = bbox(iris);
        put(`${e.id}_iris`, toWorld(`${e.id}_eye`, [(b[0] + b[2]) / 2, (b[1] + b[3]) / 2 + 0.03 * eh]), 0,
          es * (P.irisW * ew) / (ib[2] - ib[0]), [(ib[0] + ib[2]) / 2, (ib[1] + ib[3]) / 2]);
      }
      const at = (dy) => toWorld(`${e.id}_eye`, [(b[0] + b[2]) / 2, (b[1] + b[3]) / 2 + dy * eh]);
      const centreOf = (s) => { const x = bbox(s); return [(x[0] + x[2]) / 2, (x[1] + x[3]) / 2]; };
      for (const [name, dy] of [["brow", -0.82], ["lidup", -0.4], ["lidlow", 0.42], ["closed", 0.05]]) {
        fam(`${e.id}_${name}`, at(dy), 0, es, `${e.id}_eye`);
        variants(`${e.id}_${name}`, centreOf);
      }
    }
    // Blush and cheek lift under the (near) eye; ears on the side of the head.
    const lead = eyes[0].id;
    const eyeWorld = world[`${lead}_eye`]?.pos || toWorld(`${p}_head`, [hx(0.3), eyeY]);
    const centre = (s) => { const x = bbox(s); return [(x[0] + x[2]) / 2, (x[1] + x[3]) / 2]; };
    const blush = shapeOf(`${p}_blush`);
    if (blush) {
      const bb = bbox(blush);
      put(`${p}_blush`, [eyeWorld[0] - (q ? -0.02 : 0.06) * hw * hs, eyeWorld[1] + 0.62 * eyeH * hs], 0,
        (P.blushW * hw * hs) / (bb[2] - bb[0]), centre(blush));
    }
    const cheek = shapeOf(`${p}_cheek`);
    if (cheek) put(`${p}_cheek`, [eyeWorld[0], eyeWorld[1] + 0.5 * eyeH * hs], 0, es, centre(cheek));
    const ear = shapeOf(`${p}_ear`);
    if (ear) {
      const eb2 = bbox(ear);
      const row = rowSpan(head, eyeY + 0.1 * hh) || [hb[0], hb[2]];
      const ex = q ? hx(0.7) : row[0] + 0.02 * hw;
      put(`${p}_ear`, toWorld(`${p}_head`, [ex, eyeY + 0.12 * hh]), 0, (P.earH * hh * hs) / (eb2[3] - eb2[1]), centre(ear));
    }
    // Hair: as wide as the sheets show, its top above the head; both pieces pivot on the head's
    // centre so they sway together. Front: centred on the head. 3/4 (facing left): the hair's
    // mass is at the back of the head, so its right edge lines up just behind the head's.
    const crown = toWorld(`${p}_head`, [hx(0.5), hy(0.45)]);
    const back = shapeOf(`${p}_hair_back`);
    let hairScale = hs;
    if (back) {
      const bb = bbox(back);
      hairScale = (P.hairW * hw * hs) / (bb[2] - bb[0]);
      const topW = toWorld(`${p}_head`, [hx(q ? P.hairBackQ : 0.5), hy(-P.hairUp)]);
      const ax = q ? bb[2] : (bb[0] + bb[2]) / 2;
      const pivot = [ax + (crown[0] - topW[0]) / hairScale, bb[1] + (crown[1] - topW[1]) / hairScale];
      put(`${p}_hair_back`, crown, 0, hairScale, pivot);
    }
    const frontHair = shapeOf(`${p}_hair_front`);
    if (frontHair) {
      const fb = bbox(frontHair);
      const topW = toWorld(`${p}_head`, [hx(q ? P.hairBackQ : 0.5), hy(-P.hairUp + 0.03)]);
      const ax = q ? fb[2] : (fb[0] + fb[2]) / 2;
      const pivot = [ax + (crown[0] - topW[0]) / hairScale, fb[1] + (crown[1] - topW[1]) / hairScale];
      put(`${p}_hair_front`, crown, 0, hairScale, pivot);
    }

    // Arms: the shoulder just inside the torso's edge; the right one hangs down and a little out.
    const shY = y0 + P.shoulderY * (y1 - y0);
    const span = rowSpan(T, shY) || [x0, x1];
    for (const l of limbs) {
      const near = !!l.near;
      const k = q ? (near ? P.qNear : P.qFar) : 1;
      // Front: the character's right (the viewer's left). 3/4 (facing left): near = viewer's right.
      const sx = q ? (near ? tW(span[1]) - P.shoulderIn * tw : tW(span[0]) + 1.6 * P.shoulderIn * tw) : tW(span[0]) + P.shoulderIn * tw;
      const down = q ? (near ? 86 : 95) : 100;
      if (shapeOf(`${l.id}_arm`)) {
        const elbow = limb(`${l.id}_arm`, [sx, tH(shY)], down, P.upperArm * FH * k);
        const fa = `${l.id}_forearm`;
        const fsh = shapeOf(fa);
        if (fsh) {
          const fpiv = top(fsh), fe = extreme(fsh, [0, 1], 0.12);
          const al = (down - 4 * Math.sign(down - 90)) * D;
          put(fa, elbow, al - angle(sub(fe, fpiv)), (P.forearm * FH * k) / Math.max(1, len(sub(lerp2(fpiv, fe, 0.92), fpiv))), fpiv);
          const wrist = toWorld(fa, lerp2(fpiv, fe, 0.88));
          const relaxed = S["hands-back/hand_relaxed_back"] || S["hands-palm/hand_relaxed_palm"];
          const hl = relaxed ? bbox(relaxed)[3] - bbox(relaxed)[1] : 260;
          fam(`${l.id}_hand`, wrist, al + Math.PI / 2, (P.hand * FH * k) / hl, fa);
        }
      }
      // Legs from the hips; the shoe on the ankle.
      const hipX = q ? (near ? 0.12 : -0.14) * FW : -P.hipX * FW;
      const hipY = P.hipsY * FH + 0.28 * hipsH;
      if (shapeOf(`${l.id}_leg`)) {
        const legDown = q ? 90 : 92;
        const knee = limb(`${l.id}_leg`, [hipX, hipY], legDown, P.upperLeg * FH * k);
        const ankle = limb(`${l.id}_shin`, knee, 90, P.lowerLeg * FH * k);
        const shoe = shapeOf(`${l.id}_shoe`);
        if (shoe) {
          const sb = bbox(shoe);
          // Front shoes stand on their sock; side shoes (3/4) have the sock at one end.
          const sock = extreme(shoe, [0, -1], 0.12);
          put(`${l.id}_shoe`, [ankle[0], ankle[1] - 0.04 * FH], 0, (P.shoe * FH * k) / (sb[3] - sb[1]), [sock[0], sock[1] + 0.06 * (sb[3] - sb[1])]);
        }
      }
    }
    // The ground shadow: wider than the hips (its place is set from the feet).
    const shadow = shapeOf(`${p}_shadow`);
    if (shadow) {
      const sb = bbox(shadow);
      put(`${p}_shadow`, [0, 0], 0, (1.5 * FW) / (sb[2] - sb[0]), [(sb[0] + sb[2]) / 2, (sb[1] + sb[3]) / 2]);
    }
  }
}

// A saved rig, completed with the guess: parts it lacks and parts still marked as the guess.
export function completeHumanRig(saved, auto) {
  const parts = { ...auto.parts };
  for (const [id, p] of Object.entries(saved.parts || {})) {
    if (p.set_by_hand || !parts[id]) parts[id] = { ...parts[id], ...p };
  }
  return { version: 1, parts };
}
