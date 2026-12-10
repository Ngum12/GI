// A human character's art kit (design/characters/kits/<kit>, served per character pack) and
// the rig parts made from it. Two views: "front" and "q" (three-quarter; the art faces left
// and is mirrored to face right). Naming in the kit: _vl / _vr = the viewer's left / right in
// the front view; _near / _far in the 3/4 view. Limbs and hands are drawn for the character's
// right side only and mirrored for the left.
//
// Rig keys: f_* (front) and q_* (3/4) parts; families (brows, lids, mouths, hands) have one
// placement entry and one entry per variant ("f_brow" + "f_brow_raised"). Hands are shared by
// all views ("hand_wave_palm", "hand_count_3"); each view has its own hand placement.

import { Texture } from "../vendor/pixi-8.23.0.min.mjs";
import { analyse } from "./autorig.js";

export const VIEWS = ["front", "q"];
export const BROWS = ["neutral", "raised", "curious", "focused", "worried", "sad"];
export const LIDS_UP = ["open", "half", "closed"];
export const LIDS_LOW = ["relaxed", "smile"];
export const EYES_CLOSED = ["happy", "sleepy"];
export const MOUTHS = ["rest", "MBP", "FV", "TH", "L", "A", "E", "I", "O", "UW", "CH", "KT", "R", "S",
  "smile_small", "smile_big", "laugh", "surprised", "thinking", "worried", "sad"];
// Hand gestures drawn twice (palm and back); the wrist's rotation picks one.
export const GESTURES = ["relaxed", "wave", "fist", "thumbs_up", "point", "point_up", "chin", "scratch",
  "palm_up", "open", "chest"];
export const TEACH = ["count_1", "count_2", "count_3", "count_4", "count_5", "notebook_hold",
  "pencil_ready", "pencil_writing", "clap"];
// The action library's hand names -> this kit's.
export const HAND_ALIAS = { pencil_hold: "pencil_writing", pencil: "pencil_ready" };

// Where each hand's wrist is in its image (a direction from the centre), so the engine can
// stand every hand upright (wrist down, fingers up) at rotation 0. keep: use the art as drawn
// (rotation 0), flip: mirror it (a palm-up hand whose fingers then point away from the body).
// bias: + leans to the palm art, - to the back art; tip: the fingertip or pencil tip direction.
export const HAND_ART = {
  relaxed: { wrist: [0, -1] },
  wave: { wrist: [0, 1], bias: 0.3 },
  fist: { wrist: [0, 1] },
  thumbs_up: { wrist: [-0.45, 1] },
  point: { wrist: [-1, 0.3], bias: -0.3, tip: [1, -0.1] },
  point_up: { wrist: [0, 1], tip: [0, -1] },
  chin: { wrist: [-0.35, 1] },
  scratch: { wrist: [-0.5, 1], bias: -1.5 },
  palm_up: { wrist: [-1, 0.2], keep: true, flip: true, bias: 1.5 },
  open: { wrist: [0, -1], bias: 0.3 },
  chest: { wrist: [-0.6, 1], bias: -1.5 },
  count_1: { wrist: [0, 1] }, count_2: { wrist: [0, 1] }, count_3: { wrist: [0, 1] },
  count_4: { wrist: [0, 1] }, count_5: { wrist: [0, 1] },
  notebook_hold: { wrist: [1, 0.8] },
  pencil_ready: { wrist: [1, 0.9] },
  pencil_writing: { wrist: [1, 0.35], tip: [-1, 1] },
  clap: { wrist: [0, 1] },
};

const FRONT = { body: "body-front", face: "face-front", mouth: "mouth-front" };
const QUARTER = { body: "body-3q", face: "face-3q", mouth: "mouth-3q" };
export const GROUPS = { front: FRONT, q: QUARTER };

// Eye units: one per eye drawn. front: one unit for the viewer's left eye (the right one is its
// mirror, with its own _vr art); q: near and far.
export const EYE_UNITS = {
  front: [{ id: "f", art: "vl", twin: "vr" }],
  q: [{ id: "q_n", art: "near" }, { id: "q_f", art: "far" }],
};
// Limb chains: front has one (the right side; the left mirrors it); q has near and far.
export const LIMB_UNITS = {
  front: [{ id: "f", art: "" }],
  q: [{ id: "q_n", art: "_near", near: true }, { id: "q_f", art: "_far" }],
};

// Rig parts: key -> { tex, parent, guess }. Families: key -> { parent, variants: [[v, tex]] }.
export function partSpec(files) {
  const has = (group, name) => (files[group] || []).includes(`${name}.png`);
  const parts = {}, families = {};
  for (const view of VIEWS) {
    const g = GROUPS[view], p = view === "front" ? "f" : "q";
    const hips = has(g.body, "skirt") ? "skirt" : "shorts";
    parts[`${p}_torso`] = { tex: `${g.body}/torso`, parent: null };
    parts[`${p}_hips`] = { tex: `${g.body}/${hips}`, parent: `${p}_torso`, skirt: hips === "skirt" };
    parts[`${p}_badge`] = { tex: "body-front/badge_sprout", parent: `${p}_torso` };
    parts[`${p}_neck`] = { tex: `${g.face}/neck`, parent: `${p}_torso` };
    parts[`${p}_head`] = { tex: `${g.face}/head_base`, parent: `${p}_torso` };
    parts[`${p}_hair_back`] = { tex: `${g.face}/hair_back`, parent: `${p}_head` };
    parts[`${p}_hair_front`] = { tex: `${g.face}/hair_front`, parent: `${p}_head` };
    const single = view === "q" ? "" : "_vl";
    parts[`${p}_ear`] = { tex: `${g.face}/ear${single}`, parent: `${p}_head` };
    parts[`${p}_blush`] = { tex: `${g.face}/blush${single}`, parent: `${p}_head` };
    parts[`${p}_cheek`] = { tex: `${g.face}/cheeklift${single}`, parent: `${p}_head` };
    parts[`${p}_shadow`] = { tex: "body-front/ground_shadow", parent: null };
    for (const e of EYE_UNITS[view]) {
      parts[`${e.id}_eye`] = { tex: `${g.face}/eyewhite_${e.art}`, parent: `${p}_head` };
      parts[`${e.id}_iris`] = { tex: `${g.face}/iris_${e.art}`, parent: `${e.id}_eye` };
      const fam = (name, list, file) => {
        families[`${e.id}_${name}`] = { parent: `${e.id}_eye`, variants: list.map((v) => [v, `${g.face}/${file(v)}_${e.art}`]) };
      };
      fam("brow", BROWS, (v) => `brow_${v}`);
      fam("lidup", LIDS_UP, (v) => `lid_up_${v}`);
      fam("lidlow", LIDS_LOW, (v) => `lid_low_${v}`);
      fam("closed", EYES_CLOSED, (v) => `eye_closed_${v}`);
    }
    families[`${p}_mouth`] = { parent: `${p}_head`, variants: MOUTHS.map((v) => [v, `${g.mouth}/mouth_${v}`]) };
    for (const l of LIMB_UNITS[view]) {
      parts[`${l.id}_arm`] = { tex: `${g.body}/upper_arm${l.art}`, parent: `${p}_torso` };
      parts[`${l.id}_forearm`] = { tex: `${g.body}/forearm${l.art}`, parent: `${l.id}_arm` };
      families[`${l.id}_hand`] = { parent: `${l.id}_forearm`, shared: "hand" };
      parts[`${l.id}_leg`] = { tex: `${g.body}/upper_leg${l.art}`, parent: `${p}_torso` };
      parts[`${l.id}_shin`] = { tex: `${g.body}/lower_leg${l.art}`, parent: `${l.id}_leg` };
      parts[`${l.id}_shoe`] = { tex: view === "front" ? `${g.body}/shoe_front` : `${g.body}/shoe${l.art}`, parent: `${l.id}_shin` };
    }
  }
  const hands = [];
  for (const v of GESTURES) for (const side of ["palm", "back"]) hands.push([`${v}_${side}`, `hands-${side}/hand_${v}_${side}`]);
  for (const v of TEACH) hands.push([v, v === "clap" ? "hands-teach/hands_clap" : `hands-teach/hand_${v}`]);
  families.hand = { parent: null, variants: hands, placements: Object.keys(families).filter((k) => families[k].shared === "hand") };
  return { parts, families };
}

// The right-eye (vr) twin of a front face texture key.
export const twinKey = (key) => key.replace(/_vl$/, "_vr");

const FETCHES = 6;

// Every image of a character pack: textures (Pixi), shapes (for the automatic rig), the pack.
export async function loadHumanKit(cid) {
  const r = await fetch(`/api/character/${encodeURIComponent(cid)}`);
  if (!r.ok) throw new Error(`character ${cid}: ${r.status}`);
  const pack = await r.json();
  const list = [];
  for (const [group, names] of Object.entries(pack.files)) {
    for (const file of names) list.push({ key: `${group}/${file.replace(/\.png$/, "")}`, url: `/character-kit/${encodeURIComponent(cid)}/${group}/${file}` });
  }
  const bitmaps = {};
  let next = 0;
  const worker = async () => {
    while (next < list.length) {
      const x = list[next++];
      bitmaps[x.key] = await loadBitmap(x.url);
    }
  };
  await Promise.all(Array.from({ length: FETCHES }, worker));
  const skin = {}, badge = {};
  for (const view of VIEWS) {
    skin[view] = blendMouths(bitmaps, GROUPS[view]);
    const torso = bitmaps[`${GROUPS[view].body}/torso`];
    badge[view] = !!torso && hasBadge(torso);
  }
  const tex = {}, shapes = {};
  for (const [key, b] of Object.entries(bitmaps)) {
    tex[key] = Texture.from(b);
    shapes[key] = analyse(b);
  }
  return { pack, tex, shapes, skin, badge, files: pack.files, spec: partSpec(pack.files) };
}

async function loadBitmap(url, tries = 3) {
  for (let i = 1; ; i++) {
    try {
      const r = await fetch(url);
      if (!r.ok) throw new Error(`${url}: ${r.status}`);
      return await createImageBitmap(await r.blob());
    } catch (e) {
      if (i >= tries) throw e;
      await new Promise((ok) => setTimeout(ok, 150 * i));
    }
  }
}

// Mouth patches (nose to chin) are laid over the head art: match their skin to the head's and
// fade their top cut, so no seam shows. Returns the head's skin colour [r, g, b].
function blendMouths(bitmaps, g) {
  const head = bitmaps[`${g.face}/head_base`];
  if (!head) return [200, 120, 70];
  const skin = meanColour(head, 0.35, 0.65);
  for (const [key, b] of Object.entries(bitmaps)) {
    if (!key.startsWith(`${g.mouth}/`)) continue;
    const patch = meanColour(b, 0.05, 0.3);
    const k = skin.map((c, i) => (patch[i] > 0 ? c / patch[i] : 1));
    const c = document.createElement("canvas");
    c.width = b.width; c.height = b.height;
    const x = c.getContext("2d", { willReadFrequently: true });
    x.drawImage(b, 0, 0);
    const img = x.getImageData(0, 0, c.width, c.height), d = img.data;
    // The top cut is the first opaque row: its first rows go, then skin (not the nose's
    // outline) fades in over the next 12% of the patch.
    let top = -1;
    for (let y = 0; y < c.height && top < 0; y++) for (let i = 0; i < c.width; i++) if (d[(y * c.width + i) * 4 + 3] > 128) { top = y; break; }
    const fade = c.height * 0.12;
    for (let y = 0; y < c.height; y++) {
      const a = Math.min(1, Math.max(0, (y - top - 3) / fade)), s = a * a * (3 - 2 * a);
      for (let i = 0; i < c.width; i++) {
        const o = (y * c.width + i) * 4;
        d[o] = Math.min(255, d[o] * k[0]); d[o + 1] = Math.min(255, d[o + 1] * k[1]); d[o + 2] = Math.min(255, d[o + 2] * k[2]);
        if (y < top + 3) d[o + 3] = 0;
        else if (s < 1 && Math.abs(d[o] - skin[0]) + Math.abs(d[o + 1] - skin[1]) + Math.abs(d[o + 2] - skin[2]) < 60) d[o + 3] *= s;
      }
    }
    x.putImageData(img, 0, 0);
    bitmaps[key] = c;
  }
  return skin;
}

// Mean colour of the opaque pixels in a band of rows (fractions of the height), the middle
// half of each row only (away from the outline).
function meanColour(source, y0, y1) {
  const w = source.width, h = source.height;
  const c = document.createElement("canvas");
  c.width = w; c.height = h;
  const x = c.getContext("2d", { willReadFrequently: true });
  x.drawImage(source, 0, 0);
  const d = x.getImageData(0, 0, w, h).data;
  let r = 0, g = 0, b = 0, n = 0;
  for (let y = Math.floor(h * y0); y < Math.floor(h * y1); y++) {
    for (let i = Math.floor(w * 0.3); i < Math.floor(w * 0.7); i++) {
      const o = (y * w + i) * 4;
      if (d[o + 3] < 250) continue;
      r += d[o]; g += d[o + 1]; b += d[o + 2]; n++;
    }
  }
  return n ? [r / n, g / n, b / n] : [0, 0, 0];
}

// True when the torso art already carries the sprout badge (bright leaf-green pixels).
export function hasBadge(source) {
  const w = source.width, h = source.height;
  const c = document.createElement("canvas");
  c.width = w; c.height = h;
  const x = c.getContext("2d", { willReadFrequently: true });
  x.drawImage(source, 0, 0);
  const d = x.getImageData(0, 0, w, h).data;
  let green = 0, all = 0;
  for (let o = 0; o < d.length; o += 16) {
    if (d[o + 3] < 200) continue;
    all++;
    if (d[o + 1] > 130 && d[o + 1] > d[o] + 25 && d[o + 1] > d[o + 2] + 50) green++;
  }
  return all > 0 && green / all > 0.003;
}
