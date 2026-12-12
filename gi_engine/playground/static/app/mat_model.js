// The teaching mat's state and rules, without the page (tested in Node: tests/childapp/e2e).
// Nothing here works out a number. A thing gets a number only when the child taps it (1, 2, 3...
// in the child's order; tapping a counted thing again starts the counting over). A circle, a
// ten-frame or a bundle shows how many things the child counted in it, and only once the child
// counted every one of them. The sentence for Pip is made only of what the child built, counted
// and typed: no total the child did not reach, no fact, no right or wrong.

export const W = 1000;  // the mat's coordinates (its SVG viewBox): a fixed width, and a height
export let H = 620;     // that follows the shape of the screen (setHeight)
export const H_MIN = 520;
export const H_MAX = 1500;

export function setHeight(h) {
  H = Math.round(Math.max(H_MIN, Math.min(H_MAX, h)));
  return H;
}

// Everything back inside the mat after it changed shape.
export function keepInside(state) {
  for (const i of state.items) {
    const r = Math.min(radius(i), 80);
    const ry = Math.min(radius(i), H / 2 - 10);  // a whole hoop or circle stays in view
    const moved = members(state, i).filter(() => ["circle", "hoop", "frame"].includes(i.kind));
    const [x0, y0] = [i.x, i.y];
    i.x = Math.max(r, Math.min(W - r, i.x));
    i.y = Math.max(ry, Math.min(H - ry, i.y));
    for (const m of moved) { m.x += i.x - x0; m.y += i.y - y0; }
  }
}
export const CIRCLE_R = 120;
export const HOOP_R = 170;
export const FRAME = { cols: 5, rows: 2, cell: 66 };
export const LINE = { ticks: 11, w: 760 };
export const CHAPATI_R = 110;
export const CHAPATI_MAX_PARTS = 12;
export const TAG_PLACES = ["top", "middle", "bottom", "left", "right"];
const UNDO_MAX = 60;

export function emptyMat(box) {
  return { box, seq: 0, items: [] };
}

const clone = (s) => JSON.parse(JSON.stringify(s));

// ---- placing things ------------------------------------------------------------------------
// A free spot for a new thing: a loose grid scan away from what is already there.
export function freeSpot(state, size = 70, { y0 = 60 } = {}) {
  const taken = state.items.map((i) => ({ x: i.x, y: i.y, r: radius(i) }));
  for (let y = y0; y < H - size / 2; y += size) {
    for (let x = size; x < W - size / 2; x += size) {
      if (taken.every((t) => Math.hypot(t.x - x, t.y - y) > t.r + size / 2)) return { x, y };
    }
  }
  return { x: W / 2 + (state.seq % 7) * 9, y: H / 2 + (state.seq % 5) * 9 };
}

export function radius(i) {
  return {
    circle: CIRCLE_R, hoop: HOOP_R, chapati: CHAPATI_R,
    frame: (FRAME.cols * FRAME.cell) / 2, line: LINE.w / 2, tagpic: 150, arrow: 180, bundle: 50,
  }[i.kind] ?? 34;
}

export function add(state, kind, props = {}) {
  const size = { circle: 2 * CIRCLE_R, hoop: 2 * HOOP_R, frame: 360, line: 800, chapati: 240, tagpic: 300, arrow: 380 }[kind] || 70;
  const spot = props.x !== undefined ? { x: props.x, y: props.y } : freeSpot(state, size, { y0: size / 2 + 10 });
  const item = { id: `m${++state.seq}`, kind, ...spot, ...defaults(kind), ...props };
  state.items.push(item);
  return item;
}

function defaults(kind) {
  switch (kind) {
    case "counter": return { obj: "bean", n: null };
    case "stick": return { n: null };
    case "line": return { hops: [] };
    case "chapati": return { parts: 1, on: [] };
    case "hoop": return { label: "" };
    case "tagpic": return { pic: "plant", tags: {} };
    case "arrow": return { cause: "", effect: "" };
    case "card": return { pic: null, word: null };
    case "tile": return { word: "" };
    case "bundle": return { n: 0 };
    default: return {};
  }
}

export const byId = (state, id) => state.items.find((i) => i.id === id);
export const remove = (state, id) => { state.items = state.items.filter((i) => i.id !== id); };

// ---- the child's counting --------------------------------------------------------------------
const countable = (i) => i.kind === "counter" || i.kind === "stick";

// A tap on a counter or a stick: the next number in the child's order, or, on one already
// counted, the counting starts over.
export function tapCount(state, id) {
  const it = byId(state, id);
  if (!it || !countable(it)) return null;
  if (it.n !== null) {
    for (const i of state.items) if (countable(i)) i.n = null;
    return { reset: true };
  }
  it.n = reached(state) + 1;
  return { n: it.n };
}

// The highest number the child has counted to (0: not counting).
export function reached(state) {
  return Math.max(0, ...state.items.filter(countable).map((i) => i.n ?? 0));
}

export function inside(container, thing) {
  if (container.kind === "frame") return thing.cell === container.id;
  return Math.hypot(container.x - thing.x, container.y - thing.y) <= radius(container) - 10;
}

export function members(state, container) {
  return state.items.filter((i) => i !== container && thingKinds(container).includes(i.kind) && inside(container, i));
}

function thingKinds(c) {
  return c.kind === "hoop" ? ["card"] : ["counter"];
}

// How many the child counted in a circle or a ten-frame: shown only when the child counted every
// thing in it. null: nothing to show.
export function countedIn(state, container) {
  const m = members(state, container);
  if (!m.length || m.some((i) => i.n === null)) return null;
  return m.length;
}

// ---- snapping --------------------------------------------------------------------------------
export function frameCells(f) {
  const out = [];
  const x0 = f.x - (FRAME.cols * FRAME.cell) / 2 + FRAME.cell / 2;
  const y0 = f.y - (FRAME.rows * FRAME.cell) / 2 + FRAME.cell / 2;
  for (let r = 0; r < FRAME.rows; r++) for (let c = 0; c < FRAME.cols; c++) out.push({ x: x0 + c * FRAME.cell, y: y0 + r * FRAME.cell, k: r * FRAME.cols + c });
  return out;
}

export function frameCell(f, thing) {
  const cells = frameCells(f);
  const best = cells.reduce((a, b) => (Math.hypot(b.x - thing.x, b.y - thing.y) < Math.hypot(a.x - thing.x, a.y - thing.y) ? b : a));
  return Math.hypot(best.x - thing.x, best.y - thing.y) <= FRAME.cell * 0.75 ? best : null;
}

// A thing let go: into a ten-frame's free cell, or beside the picture card a word card was
// dropped on, or into the sentence row. Returns what it snapped to (for the sound), or null.
export function drop(state, id) {
  const it = byId(state, id);
  if (!it) return null;
  if (it.kind === "counter") {
    it.cell = null;
    for (const f of state.items.filter((i) => i.kind === "frame")) {
      const cells = frameCells(f);
      const near = cells
        .map((c) => ({ c, d: Math.hypot(c.x - it.x, c.y - it.y) }))
        .filter(({ d }) => d <= FRAME.cell * 1.2)
        .sort((a, b) => a.d - b.d);
      const taken = new Set(state.items.filter((i) => i.kind === "counter" && i.cell === f.id && i !== it).map((i) => frameCell(f, i)?.k));
      const free = near.find(({ c }) => !taken.has(c.k));
      if (free) { it.x = free.c.x; it.y = free.c.y; it.cell = f.id; return "frame"; }
    }
    if (state.items.some((c) => c.kind === "circle" && inside(c, it))) return "circle";
  }
  if (it.kind === "card" && it.word) {
    it.on = null;
    const pic = state.items.find((p) => p.kind === "card" && p.pic && !p.word && Math.hypot(p.x - it.x, p.y - it.y) < 90);
    if (pic) { it.x = pic.x; it.y = pic.y + 78; it.on = pic.id; return "match"; }
  }
  if (it.kind === "card" && state.items.some((h) => h.kind === "hoop" && inside(h, it))) return "hoop";
  if (it.kind === "tile") { it.y = Math.round(it.y / 90) * 90 + 40; return "tile"; }
  return null;
}

// Things inside a container move with it.
export function riders(state, container) {
  if (!["circle", "hoop", "frame"].includes(container.kind)) return [];
  return members(state, container);
}

// ---- other tools -----------------------------------------------------------------------------
export function hop(state, lineId, tick) {
  const l = byId(state, lineId);
  if (!l || tick < 0 || tick >= LINE.ticks) return null;
  if (l.hops.at(-1) === tick) return null;
  l.hops.push(tick);
  return l.hops.length - 1;  // hops made (the first tap only puts the frog down)
}

export function cut(state, id) {
  const c = byId(state, id);
  if (!c) return;
  c.parts = c.parts >= CHAPATI_MAX_PARTS ? 1 : c.parts + 1;
  c.on = [];
}

export function colour(state, id, part) {
  const c = byId(state, id);
  if (!c || c.parts < 2) return;
  c.on = c.on.includes(part) ? c.on.filter((p) => p !== part) : [...c.on, part];
}

// The sticks the child counted, tied into one bundle: it holds as many as the child counted.
export function tie(state) {
  const loose = state.items.filter((i) => i.kind === "stick" && i.n !== null);
  if (!loose.length) return null;
  const x = loose.reduce((a, i) => a + i.x, 0) / loose.length;
  const y = loose.reduce((a, i) => a + i.y, 0) / loose.length;
  for (const s of loose) remove(state, s.id);
  for (const i of state.items) if (countable(i)) i.n = null;
  return add(state, "bundle", { x, y, n: loose.length });
}

// ---- what the mat shows ----------------------------------------------------------------------
// Every number visible on the mat, as text (the test: each one the child made).
export function shownNumbers(state) {
  const out = [];
  for (const i of state.items) {
    if (countable(i) && i.n !== null) out.push(String(i.n));
    if (i.kind === "circle" || i.kind === "frame") { const n = countedIn(state, i); if (n !== null) out.push(String(n)); }
    if (i.kind === "bundle") out.push(String(i.n));
    for (const w of [i.label, i.cause, i.effect, i.word, ...Object.values(i.tags || {})]) {
      if (w) out.push(...(String(w).match(/\d+/g) || []));
    }
  }
  return out;
}

// ---- the sentence for Pip --------------------------------------------------------------------
// t(key, vars): the locale's words. Only what the child built, counted and typed.
export function sentence(state, t, lang) {
  const list = (xs) => new Intl.ListFormat(lang, { type: "conjunction" }).format(xs);
  const plural = (n) => new Intl.PluralRules(lang).select(n) === "one" ? "one" : "other";
  const things = (objs, n) => {
    const kinds = [...new Set(objs)];
    return t(`obj_${kinds.length === 1 ? kinds[0] : "thing"}_${plural(n)}`);
  };
  const parts = [];
  const sorted = (kind) => state.items.filter((i) => i.kind === kind).sort((a, b) => a.x - b.x || a.y - b.y);
  if (state.box === "maths") {
    const groups = [];
    for (const c of sorted("circle")) {
      const n = countedIn(state, c);
      if (n !== null) groups.push(t("mat_group", { n, things: things(members(state, c).map((i) => i.obj), n) }));
    }
    if (groups.length > 1) parts.push(t("mat_together", { groups: list(groups) }));
    else if (groups.length) parts.push(groups[0]);
    for (const f of sorted("frame")) {
      const n = countedIn(state, f);
      if (n !== null) parts.push(t("mat_frame", { n, things: things(members(state, f).map((i) => i.obj), n) }));
    }
    for (const b of sorted("bundle")) parts.push(t("mat_bundle", { n: b.n }));
    for (const l of sorted("line")) {
      const n = l.hops.length - 1;
      if (n > 0) parts.push(t(`mat_hops_${plural(n)}`, { n }));
    }
    for (const c of sorted("chapati")) {
      if (c.parts < 2) continue;
      parts.push(c.on.length ? t("mat_chapati_on", { parts: c.parts, on: c.on.length }) : t("mat_chapati", { parts: c.parts }));
    }
    const n = reached(state);
    if (n > 0) parts.push(t("mat_counted", { n }));
    return capital(parts.join(", "));
  }
  if (state.box === "science") {
    sorted("hoop").forEach((h, k) => {
      const m = members(state, h).filter((c) => c.pic).map((c) => t(`pic_${c.pic}`));
      if (m.length) parts.push(t("mat_hoop", { hoop: h.label || t(`hoop_${Math.min(k + 1, 2)}`), things: list(m) }));
    });
    for (const p of sorted("tagpic")) {
      const tags = TAG_PLACES.filter((pl) => p.tags[pl]).map((pl) => t("mat_tag", { word: p.tags[pl], place: t(`place_${pl}`) }));
      if (tags.length) parts.push(t("mat_tags", { picture: t(`pic_${p.pic}`), tags: list(tags) }));
    }
    for (const a of sorted("arrow")) if (a.cause && a.effect) parts.push(t("mat_arrow", { cause: a.cause, effect: a.effect }));
    return parts.map(capital).join(". ");
  }
  // language: matched cards, then the sentence row
  for (const w of sorted("card").filter((c) => c.word && c.on)) {
    const p = byId(state, w.on);
    if (p) parts.push(t("mat_match", { word: w.word, picture: t(`pic_${p.pic}`) }));
  }
  const row = state.items.filter((i) => i.kind === "tile" && i.word).sort((a, b) => a.y - b.y || a.x - b.x);
  if (row.length) parts.push(row.map((i) => i.word).join(" "));
  return parts.map(capital).join(". ");
}

const capital = (s) => (s ? s[0].toLocaleUpperCase() + s.slice(1) : s);

// ---- undo ------------------------------------------------------------------------------------
export class History {
  constructor(state) { this.past = []; this.state = state; }
  push() { this.past.push(clone(this.state)); if (this.past.length > UNDO_MAX) this.past.shift(); }
  undo() { if (this.past.length) this.state = this.past.pop(); return this.state; }
  get canUndo() { return this.past.length > 0; }
}
