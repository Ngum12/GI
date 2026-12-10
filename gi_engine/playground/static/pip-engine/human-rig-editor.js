// /rig?character=<id>: a human character assembled from its rig (or the automatic guess), one
// view at a time (front or 3/4), one dot per part. Drag a dot to where the part bends or
// attaches (the art stays put); Shift-drag to move the part. Saves
// design/characters/packs/<id>/rig.json.

import { Graphics, Point } from "../vendor/pixi-8.23.0.min.mjs";
import { createStage } from "./pip.js";
import { PIP, listCharacters, loadCharacter, rememberCharacter } from "./character.js";

const $ = (id) => document.getElementById(id);
const clone = (x) => JSON.parse(JSON.stringify(x));
const status = (text, kind = "") => { $("status").textContent = text; $("status").className = kind; };
const rotate = (v, a) => [v[0] * Math.cos(a) - v[1] * Math.sin(a), v[0] * Math.sin(a) + v[1] * Math.cos(a)];
const round = (p) => [Math.round(p[0] * 10) / 10, Math.round(p[1] * 10) / 10];

const cid = new URLSearchParams(location.search).get("character") || PIP;
const app = await createStage($("stage"), { transparent: true });
const [ch, characters] = await Promise.all([loadCharacter(cid), listCharacters()]);
rememberCharacter(cid);
let rig = clone(ch.rig);
const auto = ch.auto, spec = ch.kit.spec;
const pip = ch.make({ life: false });
const sk = pip.sk;
const dots = new Graphics();
app.stage.addChild(pip.root, dots);
document.title = `${ch.name} rig editor`;
$("title").textContent = `${ch.name} rig editor`;
$("labLink").href = `/pip-lab?character=${encodeURIComponent(cid)}`;
for (const c of characters) $("charPick").append(new Option(c.name, c.id));
$("charPick").value = cid;
$("charPick").onchange = (e) => {
  if (dirty && !confirm("Leave without saving?")) { e.target.value = cid; return; }
  dirty = false;
  location.search = e.target.value === PIP ? "" : `?character=${encodeURIComponent(e.target.value)}`;
  if (e.target.value === PIP) location.href = "/rig";
};
status(ch.saved ? `rig loaded from ${ch.rigFile}` : "no rig saved yet: this is the automatic guess", ch.saved ? "" : "warn");
let dirty = false;

// The parent of each rig entry (parts and family placements), for keeping children in place.
const parentOf = {};
for (const [k, p] of Object.entries(spec.parts)) parentOf[k] = p.parent;
for (const [k, f] of Object.entries(spec.families)) if (f.parent) parentOf[k] = f.parent;
const childrenOf = (key) => Object.keys(parentOf).filter((c) => parentOf[c] === key && rig.parts[c]);

let view = "front";
let EDIT = {};
const variantOf = {};  // family key -> variant shown
let selected = null;

// The variant entry of a family: hands share "hand_<v>"; the others are "<family>_<v>".
const prefixOf = (key) => (EDIT[key]?.hand ? "hand" : key);
const entryId = (key) => (EDIT[key]?.family ? `${prefixOf(key)}_${variantOf[key]}` : key);
const handSet = (key) => !!rig.parts[entryId(key)]?.set_by_hand || !!rig.parts[key]?.set_by_hand;

function defaultVariant(key, fam) {
  const names = Object.keys(fam.sprites).filter((v) => fam.has(v));
  const want = key.endsWith("_mouth") ? "rest" : key.endsWith("_brow") ? "neutral" : key.endsWith("_lidup") ? "open"
    : EDIT[key].hand ? "open_palm" : null;
  return names.find((v) => v === want) || names.find((v) => want && v.startsWith(want)) || names[0];
}

function setView(name) {
  view = name;
  pip.showView(name);
  pip.update(0.001);
  EDIT = sk.editables(name);
  for (const [k, e] of Object.entries(EDIT)) if (e.family && !variantOf[k]) variantOf[k] = defaultVariant(k, e.family());
  if (!EDIT[selected]) selected = Object.keys(EDIT).find((k) => k.endsWith("_arm")) || Object.keys(EDIT)[0];
  buildParts();
  layout();
  refreshPanel();
}

function layout() {
  pip.fit(app.screen.width, app.screen.height, 0.06);
  pip.update(0.001);
  showVariants();
}

function showVariants() {
  for (const [k, e] of Object.entries(EDIT)) {
    if (!e.family) continue;
    const f = e.family();
    f.node.visible = true;
    f.show(variantOf[k]);
    for (const s of Object.values(f.sprites)) s.alpha = 1;
  }
  for (const eye of sk.view.eyes) {
    eye.closed.node.visible = !eye.twin && selected === `${eye.unit}_closed`;
    eye.lidLow.node.visible = !eye.twin && selected === `${eye.unit}_lidlow`;
    eye.lid.position.y = eye.openY;
    eye.inner.visible = !eye.closed.node.visible;
  }
}

// Dots: [{ id, kind: "pivot" | "tip", global }]
let dotList = [];
const P = new Point();
function globalOf(display, x, y) { P.set(x, y); const g = display.toGlobal(P); return { x: g.x, y: g.y }; }

function shown(n) {
  for (; n; n = n.parent) if (!n.visible) return false;
  return true;
}

function collectDots() {
  dotList = [];
  for (const [id, e] of Object.entries(EDIT)) {
    if (e.family) {
      const f = e.family(), v = variantOf[id], s = f.sprites[v], r = rig.parts[entryId(id)];
      if (!s || !r || !shown(f.node)) continue;
      dotList.push({ id, kind: "pivot", global: globalOf(s, r.pivot[0], r.pivot[1]) });
      if (r.tip) dotList.push({ id, kind: "tip", global: globalOf(s, r.tip[0], r.tip[1]) });
    } else if (rig.parts[id] && shown(e.node())) {
      dotList.push({ id, kind: "pivot", global: globalOf(e.node(), 0, 0) });
    }
  }
}

function drawDots() {
  dots.clear();
  if (!$("dots").checked || testing) return;
  for (const d of dotList) {
    const on = d.id === selected, r = on ? 8 : 6;
    const fill = d.kind === "tip" ? 0x2f7de1 : handSet(d.id) ? 0x2e7d32 : 0xe0362a;
    dots.circle(d.global.x, d.global.y, r + 2).fill({ color: 0xffffff, alpha: 0.9 });
    dots.circle(d.global.x, d.global.y, r).fill({ color: fill, alpha: on ? 1 : 0.8 });
    if (on) dots.circle(d.global.x, d.global.y, r + 5).stroke({ width: 2, color: 0x2b2118 });
  }
}

// ---- editing --------------------------------------------------------------------------------
// A pivot moves on the art; the part's position moves with it so the art stays put, and its
// children's positions (measured from the pivot) move back.
function movePivot(id, g) {
  const e = EDIT[id];
  if (e.family) {
    // The variant's pivot lands where its sprite sits in the family node: put it under g.
    const f = e.family(), s = f.sprites[variantOf[id]], r = rig.parts[entryId(id)];
    const p = s.toLocal(new Point(g.x, g.y)), q = f.node.toLocal(new Point(g.x, g.y));
    r.pivot = round([p.x, p.y]);
    r.pos = round([f.mirrorArt ? -q.x : q.x, q.y]);
    r.set_by_hand = true;
    return;
  }
  // The sprite's local space is its image's pixels (it sits at -pivot inside its node).
  const r = rig.parts[id], p = e.sprite().toLocal(new Point(g.x, g.y));
  const d = [p.x - r.pivot[0], p.y - r.pivot[1]];
  r.pivot = round([r.pivot[0] + d[0], r.pivot[1] + d[1]]);
  if (parentOf[id]) {
    const shift = rotate([d[0] * r.scale, d[1] * r.scale], r.rot);
    r.pos = round([r.pos[0] + shift[0], r.pos[1] + shift[1]]);
  }
  for (const c of childrenOf(id)) {
    const cr = rig.parts[c];
    cr.pos = round([cr.pos[0] - d[0], cr.pos[1] - d[1]]);
  }
  r.set_by_hand = true;
}

function movePart(id, g) {
  const e = EDIT[id];
  const node = e.family ? e.family().node : e.node();
  if (!parentOf[id] || !node.parent || !rig.parts[id]) return;
  const r = rig.parts[id];
  const p = node.parent.toLocal(new Point(g.x, g.y));
  r.pos = round([p.x, p.y]);
  r.set_by_hand = true;
}

function moveTip(id, g) {
  const r = rig.parts[entryId(id)], s = EDIT[id].family().sprites[variantOf[id]];
  const p = s.toLocal(new Point(g.x, g.y));
  r.tip = round([p.x, p.y]);
  r.set_by_hand = true;
}

function changed() {
  dirty = true;
  pip.setRig(rig);
  pip.showView(view);
  pip.update(0.001);
  EDIT = sk.editables(view);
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
  drag = { ...best, shift: ev.shiftKey };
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
const label = (id) => id.replace(/^(f|q)_/, "").replace(/^n_/, "near ").replace(/^f_/, "far ").replace(/_/g, " ");
function buildParts() {
  $("parts").innerHTML = "";
  for (const id of Object.keys(EDIT)) {
    if (!rig.parts[id] && !EDIT[id].family) continue;
    const b = document.createElement("button");
    b.textContent = label(id);
    b.title = id;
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
  if (!e) return;
  const r = rig.parts[selected];
  $("variantRow").hidden = !e.family;
  $("variantTune").hidden = !e.family;
  if (e.family) {
    const sel = $("variant"), f = e.family();
    if (sel.dataset.fam !== selected) {
      sel.innerHTML = "";
      for (const v of Object.keys(f.sprites)) if (f.has(v)) sel.append(new Option(v, v));
      sel.dataset.fam = selected;
    }
    sel.value = variantOf[selected];
    const vr = rig.parts[entryId(selected)] || {};
    $("vscale").value = logScale(vr.scale ?? 1); $("vscaleV").value = (vr.scale ?? 1).toFixed(2);
    $("vrot").value = ((vr.rot || 0) * 180) / Math.PI; $("vrotV").value = `${Math.round($("vrot").value)}°`;
  }
  if (r) {
    $("scale").value = logScale(r.scale); $("scaleV").value = r.scale.toFixed(3);
    $("rot").value = (r.rot * 180) / Math.PI; $("rotV").value = `${Math.round($("rot").value)}°`;
  }
  $("scale").disabled = $("rot").disabled = !r;
  const parent = parentOf[selected];
  $("partNote").textContent = `${selected}${parent ? `, hangs on ${parent}` : ""}. ${handSet(selected) ? "Set by hand." : "Automatic guess."}`;
}

$("viewPick").onchange = (e) => setView(e.target.value);
$("variant").onchange = (e) => { variantOf[selected] = e.target.value; showVariants(); refreshPanel(); };
$("scale").oninput = (e) => { const r = rig.parts[selected]; r.scale = +(2 ** +e.target.value).toFixed(4); r.set_by_hand = true; changed(); };
$("rot").oninput = (e) => { const r = rig.parts[selected]; r.rot = +((+e.target.value * Math.PI) / 180).toFixed(4); r.set_by_hand = true; changed(); };
$("vscale").oninput = (e) => { const r = rig.parts[entryId(selected)]; r.scale = +(2 ** +e.target.value).toFixed(4); r.set_by_hand = true; changed(); };
$("vrot").oninput = (e) => { const r = rig.parts[entryId(selected)]; r.rot = +((+e.target.value * Math.PI) / 180).toFixed(4); r.set_by_hand = true; changed(); };

$("save").onclick = async () => {
  const r = await fetch(`/api/character/${encodeURIComponent(cid)}/rig`, {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(rig),
  });
  if (r.ok) { dirty = false; status(`saved to ${ch.rigFile}`, "ok"); }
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
  pip.setRig(rig); pip.showView(view); pip.update(0.001); showVariants();
};
window.addEventListener("beforeunload", (e) => { if (dirty) { e.preventDefault(); e.returnValue = ""; } });

app.ticker.add((tk) => {
  if (testing) pip.update(tk.deltaMS / 1000);
  else showVariants();
  collectDots();
  drawDots();
});
setView("front");
app.renderer.on("resize", layout);
window.rigEditor = { pip, get rig() { return rig; }, movePivot, movePart, select, changed, setView, dots: () => dotList };
window.pipReady = true;
