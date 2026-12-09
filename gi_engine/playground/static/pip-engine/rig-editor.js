// /rig: Pip fully assembled from the rig (or the automatic guess), one dot per part.
// Drag a dot to where the part bends or attaches (the art stays put); Shift-drag to move the
// part. Saves design/characters/pip-rig.json, the only file the body engine reads.

import { Graphics, Point } from "../vendor/pixi-8.23.0.min.mjs";
import { loadKit, loadRig, createStage, Pip } from "./pip.js";
import { PARTS, FAMILIES } from "./parts.js";
import { FACE_BASE } from "./skeleton.js";

const $ = (id) => document.getElementById(id);
const clone = (x) => JSON.parse(JSON.stringify(x));
const status = (text, kind = "") => { $("status").textContent = text; $("status").className = kind; };

const app = await createStage($("stage"), { transparent: true });
const kit = await loadKit();
const loaded = await loadRig(kit);
let rig = clone(loaded.rig);
const auto = loaded.auto;
const pip = new Pip(kit, rig, { life: false });
const dots = new Graphics();
app.stage.addChild(pip.root, dots);
status(loaded.saved ? "rig loaded from design/characters/pip-rig.json" : "no rig saved yet: this is the automatic guess", loaded.saved ? "" : "warn");
let dirty = false;

// Editable parts, Pip's right side only. node(): the node, sprite(): the image the pivot is on.
// Limbs are edited on Pip's right (the viewer's left), the face on the side its _r art is
// drawn for (the viewer's right); the other side mirrors them.
const sk = pip.sk, eye = sk.eyes[FACE_BASE], arm = sk.arms[0], leg = sk.legs[0];
const EDIT = {
  body: { node: () => sk.body, sprite: () => sk.mesh },
  stem: { part: () => sk.stem }, leaf_left: { part: () => sk.leafL }, leaf_right: { part: () => sk.leafR },
  bud: { part: () => sk.bud },
  arm_upper: { part: () => arm.nodes[0] }, arm_lower: { part: () => arm.nodes[1] }, hand: { family: () => arm.end },
  leg_upper: { part: () => leg.nodes[0] }, leg_lower: { part: () => leg.nodes[1] }, foot: { part: () => leg.nodes[2] },
  heart: { node: () => sk.heart.node, sprite: () => sk.heartDim },
  eye: { node: () => eye.eye.node, sprite: () => eye.white }, pupil: { part: () => eye.pupil },
  brow: { family: () => eye.brow }, lid_upper: { family: () => eye.lidUpper }, lid_lower: { family: () => eye.lidLower },
  eye_closed: { family: () => eye.closed },
  blush: { part: () => eye.blush }, cheek: { part: () => eye.cheek },
  mouth: { family: () => sk.mouth }, shadow: { part: () => sk.shadow },
};
for (const e of Object.values(EDIT)) {
  if (e.part) { e.node = () => e.part().node; e.sprite = () => e.part().sprite; }
}
const variantOf = {};  // family -> variant shown
for (const fam of Object.keys(FAMILIES)) variantOf[fam] = FAMILIES[fam][0][0];
variantOf.hand = "chin"; variantOf.mouth = "closed"; variantOf.lid_upper = "open"; variantOf.lid_lower = "smile";
let selected = "arm_upper";

// ---- layout and drawing -------------------------------------------------------------------
function layout() {
  pip.fit(app.screen.width, app.screen.height, 0.08);
  pip.update(0.001);
}

function showVariants() {
  for (const [fam, v] of Object.entries(variantOf)) {
    const f = EDIT[fam]?.family();
    if (!f) continue;
    f.node.visible = true;
    f.show(v);
    for (const s of Object.values(f.sprites)) s.alpha = 1;
  }
  eye.ball.visible = true;
  eye.closed.node.visible = selected === "eye_closed";
  eye.lidLower.node.visible = selected === "lid_lower";
}

// Dots: [{ id, kind: "pivot" | "tip", global }]
let dotList = [];
const P = new Point();
function globalOf(display, x, y) { P.set(x, y); const g = display.toGlobal(P); return { x: g.x, y: g.y }; }

function collectDots() {
  dotList = [];
  for (const id of Object.keys(EDIT)) {
    if (!rig.parts[id] && !FAMILIES[id]) continue;
    const e = EDIT[id];
    if (e.family) {
      const v = variantOf[id], s = e.family().sprites[v], r = rig.parts[`${id}_${v}`];
      if (!s || !r || !e.family().node.visible) continue;
      dotList.push({ id, kind: "pivot", global: globalOf(s, r.pivot[0], r.pivot[1]) });
      if (r.tip) dotList.push({ id, kind: "tip", global: globalOf(s, r.tip[0], r.tip[1]) });
    } else {
      dotList.push({ id, kind: "pivot", global: globalOf(e.node(), 0, 0) });
    }
  }
}

function drawDots() {
  dots.clear();
  if (!$("dots").checked || testing) return;
  for (const d of dotList) {
    const on = d.id === selected;
    const r = on ? 8 : 6;
    const fill = d.kind === "tip" ? 0x2f7de1 : handSet(d.id) ? 0x2e7d32 : 0xe0362a;
    dots.circle(d.global.x, d.global.y, r + 2).fill({ color: 0xffffff, alpha: 0.9 });
    dots.circle(d.global.x, d.global.y, r).fill({ color: fill, alpha: on ? 1 : 0.8 });
    if (on) dots.circle(d.global.x, d.global.y, r + 5).stroke({ width: 2, color: 0x2b2118 });
  }
}

const entryId = (id) => (EDIT[id].family ? `${id}_${variantOf[id]}` : id);
const handSet = (id) => !!rig.parts[entryId(id)]?.set_by_hand || !!rig.parts[id]?.set_by_hand;

// ---- editing --------------------------------------------------------------------------------
const rotate = (v, a) => [v[0] * Math.cos(a) - v[1] * Math.sin(a), v[0] * Math.sin(a) + v[1] * Math.cos(a)];
const round = (p) => [Math.round(p[0] * 10) / 10, Math.round(p[1] * 10) / 10];

// The rig entries whose pos is measured from a part's pivot.
const childrenOf = (id) => Object.keys(PARTS).filter((c) => PARTS[c].parent === id && rig.parts[c]);

function movePivot(id, g) {
  const e = EDIT[id];
  if (e.family) {
    const key = entryId(id), r = rig.parts[key], s = e.family().sprites[variantOf[id]];
    const p = s.toLocal(new Point(g.x, g.y));
    const d = [p.x - r.pivot[0], p.y - r.pivot[1]];
    const shift = rotate([d[0] * (r.scale ?? 1), d[1] * (r.scale ?? 1)], r.rot || 0);
    r.pivot = round([p.x, p.y]);
    r.pos = round([r.pos[0] + shift[0], r.pos[1] + shift[1]]);
    r.set_by_hand = true;
    return;
  }
  const r = rig.parts[id], s = e.sprite();
  // The body's art moves with its pivot: measure from where the drag started, not the art.
  const p = id === "body" && drag
    ? { x: drag.pivot0[0] + (g.x - drag.global.x) / pip.root.scale.x, y: drag.pivot0[1] + (g.y - drag.global.y) / pip.root.scale.y }
    : s.toLocal(new Point(g.x, g.y));
  // The mesh and plain sprites both sit at -pivot inside their node: local = image pixels.
  const d = [p.x - r.pivot[0], p.y - r.pivot[1]];
  r.pivot = round([r.pivot[0] + d[0], r.pivot[1] + d[1]]);
  if (id !== "body") {
    const shift = rotate([d[0] * r.scale, d[1] * r.scale], r.rot);
    r.pos = round([r.pos[0] + shift[0], r.pos[1] + shift[1]]);
  }
  for (const c of childrenOf(id)) {
    const cr = rig.parts[c];
    cr.pos = round([cr.pos[0] - d[0], cr.pos[1] - d[1]]);
  }
  if (id === "heart" && rig.parts.heart_glow) {
    const hg = rig.parts.heart_glow;
    hg.pivot = round([hg.pivot[0] + d[0], hg.pivot[1] + d[1]]);
  }
  r.set_by_hand = true;
}

function movePart(id, g) {
  const e = EDIT[id];
  const node = e.family ? e.family().node : e.node();
  if (id === "body" || !node.parent) return;
  const r = rig.parts[id];
  const p = node.parent.toLocal(new Point(g.x, g.y));
  r.pos = round([p.x, p.y]);
  r.set_by_hand = true;
}

function moveTip(id, g) {
  const key = entryId(id), r = rig.parts[key], s = EDIT[id].family().sprites[variantOf[id]];
  const p = s.toLocal(new Point(g.x, g.y));
  r.tip = round([p.x, p.y]);
  r.set_by_hand = true;
}

function changed() {
  dirty = true;
  pip.setRig(rig);
  pip.update(0.001);
  showVariants();
  refreshPanel();
  status("unsaved changes", "warn");
}

// ---- pointer --------------------------------------------------------------------------------
let drag = null;
app.stage.eventMode = "static";
app.stage.hitArea = app.screen;
app.stage.on("pointerdown", (ev) => {
  if (testing) return;
  const g = ev.global;
  let best = null, bestD = 16;
  for (const d of dotList) {
    const dist = Math.hypot(d.global.x - g.x, d.global.y - g.y) - (d.id === selected ? 4 : 0);
    if (dist < bestD) { best = d; bestD = dist; }
  }
  if (!best) return;
  select(best.id);
  drag = { ...best, shift: ev.shiftKey, pivot0: [...(rig.parts[best.id]?.pivot || [0, 0])] };
});
app.stage.on("pointermove", (ev) => {
  if (!drag) return;
  const g = { x: ev.global.x, y: ev.global.y };
  if (drag.kind === "tip") moveTip(drag.id, g);
  else if (drag.shift) movePart(drag.id, g);
  else movePivot(drag.id, g);
  changed();
});
const endDrag = () => { drag = null; };
app.stage.on("pointerup", endDrag);
app.stage.on("pointerupoutside", endDrag);

// ---- panel ----------------------------------------------------------------------------------
function buildParts() {
  $("parts").innerHTML = "";
  for (const id of Object.keys(EDIT)) {
    const b = document.createElement("button");
    b.textContent = id.replace("_", " ");
    b.dataset.id = id;
    b.onclick = () => select(id);
    $("parts").append(b);
  }
}

function select(id) {
  selected = id;
  showVariants();
  refreshPanel();
}

const logScale = (v) => Math.log2(v);
function refreshPanel() {
  for (const b of $("parts").children) {
    b.classList.toggle("on", b.dataset.id === selected);
    b.classList.toggle("hand", handSet(b.dataset.id));
  }
  const e = EDIT[selected];
  const r = rig.parts[selected];
  $("variantRow").hidden = !e.family;
  $("variantTune").hidden = !e.family;
  if (e.family) {
    const sel = $("variant");
    if (sel.dataset.fam !== selected) {
      sel.innerHTML = "";
      for (const [v] of FAMILIES[selected]) if (rig.parts[`${selected}_${v}`]) sel.append(new Option(v, v));
      sel.dataset.fam = selected;
    }
    sel.value = variantOf[selected];
    const vr = rig.parts[entryId(selected)] || {};
    $("vscale").value = logScale(vr.scale ?? 1); $("vscaleV").value = (vr.scale ?? 1).toFixed(2);
    $("vrot").value = ((vr.rot || 0) * 180) / Math.PI; $("vrotV").value = `${$("vrot").value}°`;
  }
  if (r) {
    $("scale").value = logScale(r.scale); $("scaleV").value = r.scale.toFixed(3);
    $("rot").value = (r.rot * 180) / Math.PI; $("rotV").value = `${Math.round($("rot").value)}°`;
  }
  $("scale").disabled = $("rot").disabled = !r || selected === "body";
  const parent = PARTS[selected]?.parent;
  $("partNote").textContent = `${selected}${parent ? `, hangs on ${parent}` : ""}. ${handSet(selected) ? "Set by hand." : "Automatic guess."}`;
}

$("variant").onchange = (e) => { variantOf[selected] = e.target.value; showVariants(); refreshPanel(); };
$("scale").oninput = (e) => { const r = rig.parts[selected]; r.scale = +(2 ** +e.target.value).toFixed(4); r.set_by_hand = true; changed(); };
$("rot").oninput = (e) => { const r = rig.parts[selected]; r.rot = +((+e.target.value * Math.PI) / 180).toFixed(4); r.set_by_hand = true; changed(); };
$("vscale").oninput = (e) => { const r = rig.parts[entryId(selected)]; r.scale = +(2 ** +e.target.value).toFixed(4); r.set_by_hand = true; changed(); };
$("vrot").oninput = (e) => { const r = rig.parts[entryId(selected)]; r.rot = +((+e.target.value * Math.PI) / 180).toFixed(4); r.set_by_hand = true; changed(); };

$("save").onclick = async () => {
  const r = await fetch("/api/rig", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(rig) });
  if (r.ok) { dirty = false; status("saved to design/characters/pip-rig.json", "ok"); }
  else status(`not saved: ${JSON.stringify((await r.json().catch(() => ({}))).detail || r.status)}`, "warn");
};
$("reset").onclick = () => {
  if (!confirm("Reset every dot and part to the automatic guess? (Nothing is saved until you press Save.)")) return;
  rig = clone(auto);
  changed();
};
let testing = false;
$("wave").onclick = async () => {
  if (testing) return;
  testing = true;
  await pip.play("wave", { side: 0 });
  await pip.play("wave", { side: 1 });
  testing = false;
  pip.setRig(rig); pip.update(0.001); showVariants();
};
window.addEventListener("beforeunload", (e) => { if (dirty) { e.preventDefault(); e.returnValue = ""; } });

app.ticker.add((tk) => {
  if (testing) pip.update(tk.deltaMS / 1000);
  else showVariants();
  collectDots();
  drawDots();
});
buildParts();
layout();
showVariants();
refreshPanel();
app.renderer.on("resize", layout);
window.rigEditor = { pip, get rig() { return rig; }, movePivot, select, changed, dots: () => dotList };
window.pipReady = true;
