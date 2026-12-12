// The teaching mat: the child teaches Pip by showing, with the tools children learn with. The
// rules (counting, snapping, the sentence) are in mat_model.js; this draws the mat as one SVG,
// moves things with a finger, plays soft sounds and makes the small snapshot kept with the
// teaching. Every number on the mat comes from the child's own taps.

import * as M from "./mat_model.js";

const ICONS = "/app/static/icons/icons.svg";
const NS = "http://www.w3.org/2000/svg";
const DRAG_PX = 10;  // a touch that moves less than this is a tap
const SNAP_W = 600;  // the snapshot's width in pixels
const PENTATONIC = [523, 587, 659, 784, 880, 1047, 1175, 1319, 1568, 1760];

const svg = (tag, attrs = {}, parent = null) => {
  const e = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
  if (parent) parent.append(e);
  return e;
};
const use = (id, size, parent, extra = {}) =>
  svg("use", { href: `${ICONS}#${id}`, x: -size / 2, y: -size / 2, width: size, height: size, ...extra }, parent);

// ---- gentle sounds (made here, nothing to download) ------------------------------------------
class Sounds {
  constructor() { this.ctx = null; this.on = true; }
  tone(freq, { dur = 0.14, vol = 0.07, at = 0 } = {}) {
    if (!this.on) return;
    try {
      this.ctx ||= new AudioContext();
      const t = this.ctx.currentTime + at;
      const o = this.ctx.createOscillator(), g = this.ctx.createGain();
      o.type = "sine"; o.frequency.value = freq;
      g.gain.setValueAtTime(0.0001, t);
      g.gain.exponentialRampToValueAtTime(vol, t + 0.015);
      g.gain.exponentialRampToValueAtTime(0.0001, t + dur);
      o.connect(g).connect(this.ctx.destination);
      o.start(t); o.stop(t + dur + 0.02);
    } catch { /* no audio: the mat still works */ }
  }
  count(n) { this.tone(PENTATONIC[(n - 1) % PENTATONIC.length]); }
  drop() { this.tone(392, { vol: 0.05 }); }
  snap() { this.tone(523, { vol: 0.05 }); this.tone(784, { vol: 0.05, at: 0.08 }); }
  reset() { this.tone(659, { vol: 0.04 }); this.tone(523, { vol: 0.04, at: 0.09 }); this.tone(392, { vol: 0.04, at: 0.18 }); }
  add() { this.tone(698, { vol: 0.04, dur: 0.1 }); }
}

export class Mat {
  // opts: t(key, vars), lang(), askWord(current) -> Promise<string|null>, onActivity(kind)
  constructor(root, opts) {
    this.root = root;
    this.opts = opts;
    this.sounds = new Sounds();
    this.board = root.querySelector(".board");
    this.fit();
    new ResizeObserver(() => { if (this.fit()) this.render(); }).observe(this.board.parentElement);
    this.tray = root.querySelector(".tray");
    this.choices = root.querySelector(".choices");
    this.hist = new M.History(M.emptyMat("maths"));
    this.toolbox = null;
    this.drag = null;
    this.board.addEventListener("pointerdown", (e) => this.down(e));
    this.board.addEventListener("pointermove", (e) => this.move(e));
    for (const ev of ["pointerup", "pointercancel"]) this.board.addEventListener(ev, (e) => this.up(e));
    this.symbols = fetch(ICONS).then((r) => r.text()).catch(() => "");
  }

  get state() { return this.hist.state; }

  // The mat's height follows the space it has (its width stays W).
  fit() {
    const r = this.board.parentElement.getBoundingClientRect();
    if (!r.width || !r.height) return false;
    const before = M.H;
    M.setHeight((M.W * r.height) / r.width);
    this.board.setAttribute("viewBox", `0 0 ${M.W} ${M.H}`);
    if (this.hist) M.keepInside(this.state);
    return before !== M.H;
  }
  t(k, v) { return this.opts.t(k, v); }

  // A fresh mat for a topic's toolbox ({id, tools, counters, sort, tag_pictures, match}).
  open(box) {
    this.toolbox = box;
    this.hist = new M.History(M.emptyMat(box.id));
    this.activeTool = null;
    this.buildTray();
    requestAnimationFrame(() => { this.fit(); this.render(); });
    this.render();
  }

  // ---- the toolbox ---------------------------------------------------------------------------
  button(iconId, label, onClick, cls = "") {
    const b = document.createElement("button");
    b.className = `tool ${cls}`;
    b.type = "button";
    b.dataset.tool = iconId;
    b.innerHTML = `<svg aria-hidden="true"><use href="${ICONS}#${iconId}"/></svg><span></span>`;
    b.querySelector("span").textContent = label;
    b.onclick = onClick;
    return b;
  }

  buildTray() {
    const box = this.toolbox, out = [];
    const t = (k) => this.t(k);
    for (const tool of box.tools) {
      if (tool === "counters") {
        for (const obj of box.counters) out.push(this.button(obj, t(`obj_${obj}_one`), () => this.place("counter", { obj }), "counter"));
      } else if (tool === "circle") out.push(this.button("tool-circle", t("tool_circle"), () => this.place("circle")));
      else if (tool === "tenframe") out.push(this.button("tool-tenframe", t("tool_tenframe"), () => this.place("frame")));
      else if (tool === "numberline") out.push(this.button("tool-numberline", t("tool_numberline"), () => this.place("line")));
      else if (tool === "chapati") out.push(this.button("tool-chapati", t("tool_chapati"), () => this.place("chapati")));
      else if (tool === "sticks") {
        out.push(this.button("stick", t("tool_sticks"), () => this.place("stick")));
        out.push(this.button("tool-tie", t("tool_tie"), () => this.tieBundle()));
      } else if (tool === "hoops") out.push(this.button("tool-hoops", t("tool_hoops"), () => this.placeHoops()));
      else if (tool === "tags") out.push(this.chooser("tool-tag", t("tool_tags"), box.tag_pictures, (pic) => this.place("tagpic", { pic })));
      else if (tool === "arrows") out.push(this.button("tool-arrow", t("tool_arrows"), () => this.place("arrow")));
      else if (tool === "match") {
        out.push(this.chooser("tool-match", t("tool_match"), box.match, (pic) => this.place("card", { pic })));
        out.push(this.chooser("tool-words", t("tool_words"), box.match, (pic) => this.place("card", { word: t(`pic_${pic}`) }), { words: true }));
        out.push(this.button("edit", t("tool_own_word"), () => this.typed("card", "word")));
      } else if (tool === "tiles") out.push(this.button("tool-tiles", t("tool_tiles"), () => this.typed("tile", "word")));
    }
    if (box.sort?.length && box.tools.includes("hoops")) {
      out.splice(1, 0, this.chooser("leaf", t("tool_sort"), box.sort, (pic) => this.place("card", { pic })));
    }
    this.tray.replaceChildren(...out);
    this.choices.hidden = true;
  }

  // A tool with choices: its button opens a second row (pictures, or word cards).
  chooser(iconId, label, list, pick, { words = false } = {}) {
    const b = this.button(iconId, label, () => {
      const open = this.activeTool === b && !this.choices.hidden;
      for (const x of this.tray.querySelectorAll(".tool")) x.setAttribute("aria-expanded", "false");
      if (open) { this.choices.hidden = true; this.activeTool = null; return; }
      this.activeTool = b;
      b.setAttribute("aria-expanded", "true");
      this.choices.replaceChildren(...list.map((id) => {
        const c = words
          ? this.button("tool-words", this.t(`pic_${id}`), () => pick(id), "word")
          : this.button(id, this.t(`pic_${id}`), () => pick(id), "pic");
        return c;
      }));
      this.choices.hidden = false;
    }, "chooser");
    b.setAttribute("aria-expanded", "false");
    return b;
  }

  change(fn) {
    this.hist.push();
    const r = fn(this.state);
    this.render();
    return r;
  }

  place(kind, props = {}) {
    this.change((s) => M.add(s, kind, props));
    this.sounds.add();
    this.opts.onActivity?.("add");
  }

  placeHoops() {
    this.change((s) => {
      M.add(s, "hoop", { x: 260, y: 300 });
      M.add(s, "hoop", { x: 740, y: 300 });
    });
    this.sounds.add();
  }

  tieBundle() {
    const b = this.change((s) => M.tie(s));
    if (b) { this.sounds.snap(); this.opts.onActivity?.("snap"); } else this.hist.undo();
    this.render();
  }

  async typed(kind, field) {
    const word = await this.opts.askWord("");
    if (!word) return;
    this.place(kind, { [field]: word });
  }

  undo() { this.hist.undo(); this.sounds.drop(); this.render(); }
  clear() {
    if (!this.state.items.length) return;
    this.change((s) => { s.items = []; });
    this.sounds.reset();
  }

  sentence() { return M.sentence(this.state, (k, v) => this.t(k, v), this.opts.lang()); }
  reached() { return M.reached(this.state); }
  get empty() { return this.state.items.length === 0; }

  // ---- fingers -------------------------------------------------------------------------------
  point(e) {
    const p = this.board.createSVGPoint();
    p.x = e.clientX; p.y = e.clientY;
    return p.matrixTransform(this.board.getScreenCTM().inverse());
  }

  down(e) {
    const g = e.target.closest("[data-id]");
    if (!g) return;
    e.preventDefault();
    this.board.setPointerCapture(e.pointerId);
    const it = M.byId(this.state, g.dataset.id);
    const p = this.point(e);
    const act = e.target.closest("[data-act]")?.dataset.act ?? null;
    this.drag = { id: it.id, act, x0: e.clientX, y0: e.clientY, p0: p, start: { x: it.x, y: it.y },
      riders: M.riders(this.state, it).map((r) => ({ id: r.id, x: r.x, y: r.y })), moved: false,
      before: JSON.parse(JSON.stringify(this.state)) };
    this.board.querySelector(`[data-id="${it.id}"]`)?.classList.add("held");
  }

  move(e) {
    const d = this.drag;
    if (!d) return;
    if (!d.moved && Math.hypot(e.clientX - d.x0, e.clientY - d.y0) < DRAG_PX) return;
    if (!d.moved && d.act && d.act !== "body") return;  // a sub-button: taps only
    d.moved = true;
    const p = this.point(e);
    const it = M.byId(this.state, d.id);
    const r = Math.min(M.radius(it), 80);
    const dx = p.x - d.p0.x, dy = p.y - d.p0.y;
    it.x = Math.max(r, Math.min(M.W - r, d.start.x + dx));
    it.y = Math.max(r * 0.6, Math.min(M.H - r * 0.6, d.start.y + dy));
    const mx = it.x - d.start.x, my = it.y - d.start.y;
    for (const rd of d.riders) { const ri = M.byId(this.state, rd.id); ri.x = rd.x + mx; ri.y = rd.y + my; }
    for (const id of [d.id, ...d.riders.map((x) => x.id)]) {
      const i = M.byId(this.state, id);
      this.board.querySelector(`[data-id="${id}"]`)?.setAttribute("transform", `translate(${i.x} ${i.y})`);
    }
    this.opts.onActivity?.("drag");
  }

  up(e) {
    const d = this.drag;
    if (!d) return;
    this.drag = null;
    try { this.board.releasePointerCapture(e.pointerId); } catch { /* already released */ }
    if (d.moved) {
      this.hist.past.push(d.before);
      const snapped = M.drop(this.state, d.id);
      if (snapped) this.sounds.snap(); else this.sounds.drop();
      this.opts.onActivity?.(snapped ? "snap" : "drop");
      this.render();
      return;
    }
    if (e.type === "pointercancel") { this.render(); return; }
    this.tap(d.id, d.act);
  }

  async tap(id, act) {
    const it = M.byId(this.state, id);
    if (!it) return;
    if (it.kind === "counter" || it.kind === "stick") {
      const r = this.change((s) => M.tapCount(s, id));
      if (r?.reset) this.sounds.reset(); else if (r?.n) this.sounds.count(r.n);
      return;
    }
    if (it.kind === "line" && act?.startsWith("tick")) {
      this.hist.push();
      const made = M.hop(this.state, id, Number(act.slice(4)));
      if (made === null) this.hist.past.pop(); else this.sounds.count(made + 1);
      this.render();
      return;
    }
    if (it.kind === "chapati" && act === "cut") { this.change((s) => M.cut(s, id)); this.sounds.snap(); return; }
    if (it.kind === "chapati" && act?.startsWith("part")) { this.change((s) => M.colour(s, id, Number(act.slice(4)))); this.sounds.add(); return; }
    const field = it.kind === "hoop" && act === "label" ? ["label"]
      : it.kind === "arrow" && (act === "cause" || act === "effect") ? [act]
        : it.kind === "tagpic" && act?.startsWith("tag-") ? ["tags", act.slice(4)] : null;
    if (!field) { this.render(); return; }
    const now = field.length === 2 ? it.tags[field[1]] : it[field[0]];
    const word = await this.opts.askWord(now || "");
    if (word === null) return;
    this.change((s) => {
      const x = M.byId(s, id);
      if (field.length === 2) { if (word) x.tags[field[1]] = word; else delete x.tags[field[1]]; } else x[field[0]] = word;
    });
    this.sounds.add();
  }

  // ---- drawing -------------------------------------------------------------------------------
  render() {
    const s = this.state;
    const b = this.board;
    b.replaceChildren();
    svg("rect", { x: 0, y: 0, width: M.W, height: M.H, rx: 28, class: "felt" }, b);
    const order = ["hoop", "circle", "frame", "line", "chapati", "tagpic", "arrow", "bundle", "card", "tile", "stick", "counter"];
    const items = [...s.items].sort((a, c) => order.indexOf(a.kind) - order.indexOf(c.kind));
    for (const it of items) this.draw(it);
    this.root.querySelector(".mat-empty").hidden = s.items.length > 0;
    this.root.dataset.numbers = M.shownNumbers(s).join(" ");
    this.opts.onChange?.();
  }

  badge(g, n, x, y, r = 20) {
    const k = svg("g", { class: "badge", transform: `translate(${x} ${y})` }, g);
    svg("circle", { r }, k);
    svg("text", { y: 1, "dominant-baseline": "middle", "text-anchor": "middle" }, k).textContent = String(n);
  }

  word(g, text, x, y, w, h, act, cls = "word-box") {
    const k = svg("g", { class: `${cls}${text ? "" : " blank"}`, "data-act": act, transform: `translate(${x} ${y})` }, g);
    svg("rect", { x: -w / 2, y: -h / 2, width: w, height: h, rx: h / 2.6 }, k);
    const tx = svg("text", { "dominant-baseline": "middle", "text-anchor": "middle", y: 2 }, k);
    tx.textContent = text || "…";
    return k;
  }

  draw(it) {
    const s = this.state;
    const g = svg("g", { "data-id": it.id, "data-kind": it.kind, class: `item ${it.kind}`, transform: `translate(${it.x} ${it.y})` }, this.board);
    switch (it.kind) {
      case "counter":
        svg("circle", { r: 36, class: "hit" }, g);
        use(it.obj, 64, g);
        if (it.n !== null) this.badge(g, it.n, 26, -26);
        break;
      case "stick":
        svg("rect", { x: -26, y: -64, width: 52, height: 128, class: "hit" }, g);
        use("stick", 120, g);
        if (it.n !== null) this.badge(g, it.n, 22, -52);
        break;
      case "bundle":
        svg("rect", { x: -52, y: -64, width: 104, height: 128, class: "hit" }, g);
        use("bundle", 120, g);
        this.badge(g, it.n, 44, -54, 24);
        break;
      case "circle": {
        svg("circle", { r: M.CIRCLE_R, class: "ring", "data-act": "body" }, g);
        const n = M.countedIn(s, it);
        if (n !== null) this.badge(g, n, 0, -M.CIRCLE_R, 26);
        break;
      }
      case "frame": {
        const w = M.FRAME.cols * M.FRAME.cell, h = M.FRAME.rows * M.FRAME.cell;
        svg("rect", { x: -w / 2 - 8, y: -h / 2 - 8, width: w + 16, height: h + 16, rx: 14, class: "frame-back", "data-act": "body" }, g);
        for (const c of M.frameCells(it)) svg("rect", { x: c.x - it.x - M.FRAME.cell / 2 + 3, y: c.y - it.y - M.FRAME.cell / 2 + 3, width: M.FRAME.cell - 6, height: M.FRAME.cell - 6, rx: 8, class: "cell" }, g);
        const n = M.countedIn(s, it);
        if (n !== null) this.badge(g, n, w / 2 + 6, -h / 2 - 6, 26);
        break;
      }
      case "line": {
        const w = M.LINE.w, step = w / (M.LINE.ticks - 1);
        svg("rect", { x: -w / 2 - 30, y: -70, width: w + 60, height: 120, rx: 20, class: "line-back", "data-act": "body" }, g);
        svg("line", { x1: -w / 2, y1: 20, x2: w / 2, y2: 20, class: "rule" }, g);
        it.hops.slice(1).forEach((to, k) => {
          const from = it.hops[k];
          const x1 = -w / 2 + from * step, x2 = -w / 2 + to * step, mid = (x1 + x2) / 2, up = Math.min(60, 18 + Math.abs(x2 - x1) / 3);
          svg("path", { d: `M${x1},10 Q${mid},${10 - up * 2} ${x2},10`, class: "hop" }, g);
        });
        for (let k = 0; k < M.LINE.ticks; k++) {
          const x = -w / 2 + k * step;
          const tk = svg("g", { "data-act": `tick${k}`, class: "tick", transform: `translate(${x} 20)` }, g);
          svg("rect", { x: -step / 2, y: -40, width: step, height: 80, class: "hit" }, tk);
          svg("line", { x1: 0, y1: -16, x2: 0, y2: 16 }, tk);
        }
        if (it.hops.length) {
          const x = -w / 2 + it.hops.at(-1) * step;
          svg("circle", { cx: x, cy: -6, r: 16, class: "hopper" }, g);
        }
        break;
      }
      case "chapati": {
        const r = M.CHAPATI_R;
        svg("circle", { r, class: "chapati-base" }, g);
        for (let k = 0; k < it.parts; k++) {
          const a0 = (k / it.parts) * 2 * Math.PI - Math.PI / 2, a1 = ((k + 1) / it.parts) * 2 * Math.PI - Math.PI / 2;
          const d = it.parts === 1 ? `M0,${-r}A${r},${r} 0 1 1 -0.01,${-r}Z`
            : `M0,0L${r * Math.cos(a0)},${r * Math.sin(a0)}A${r},${r} 0 ${a1 - a0 > Math.PI ? 1 : 0} 1 ${r * Math.cos(a1)},${r * Math.sin(a1)}Z`;
          svg("path", { d, class: `part${it.on.includes(k) ? " on" : ""}`, "data-act": it.parts > 1 ? `part${k}` : "body" }, g);
        }
        const knife = svg("g", { "data-act": "cut", class: "knife", transform: `translate(${r * 0.95} ${r * 0.95})` }, g);
        svg("circle", { r: 40 }, knife);
        svg("path", { d: "M-18,16 L16,-18 M-6,4 L4,-6", class: "blade" }, knife);
        break;
      }
      case "hoop":
        svg("circle", { r: M.HOOP_R, class: "hoop-ring", "data-act": "body" }, g);
        this.word(g, it.label, 0, -M.HOOP_R + 6, 220, 64, "label", "label-box");
        break;
      case "card":
        if (it.pic) {
          svg("rect", { x: -58, y: -58, width: 116, height: 116, rx: 20, class: "card-back" }, g);
          use(it.pic, 84, g);
        } else this.word(g, it.word, 0, 0, Math.max(130, 22 * it.word.length + 40), 66, "body", "word-card");
        break;
      case "tagpic": {
        svg("rect", { x: -150, y: -150, width: 300, height: 300, rx: 30, class: "card-back", "data-act": "body" }, g);
        use(it.pic, 210, g, { class: "tag-picture" });
        const at = { top: [0, -118], middle: [0, 0], bottom: [0, 118], left: [-150, 40], right: [150, 40] };
        for (const pl of M.TAG_PLACES) {
          const [x, y] = at[pl];
          this.word(g, it.tags[pl] || "", x, y, 150, 56, `tag-${pl}`, "tag-box");
        }
        break;
      }
      case "arrow":
        svg("rect", { x: -190, y: -70, width: 380, height: 140, rx: 24, class: "line-back", "data-act": "body" }, g);
        this.word(g, it.cause, -105, 0, 150, 90, "cause", "word-box");
        svg("path", { d: "M-22,0 H22 M8,-16 L24,0 L8,16", class: "arrow-line" }, g);
        this.word(g, it.effect, 105, 0, 150, 90, "effect", "word-box");
        break;
      case "tile":
        this.word(g, it.word, 0, 0, Math.max(90, 22 * it.word.length + 36), 70, "body", "tile-box");
        break;
      default:
        break;
    }
  }

  // ---- the snapshot kept with the teaching ---------------------------------------------------
  // The mat as a small PNG: the SVG with its pictures inlined, drawn on a canvas.
  async snapshot() {
    if (this.empty) return null;
    const text = await this.symbols;
    const doc = new DOMParser().parseFromString(text || "<svg xmlns='http://www.w3.org/2000/svg'/>", "image/svg+xml");
    const copy = this.board.cloneNode(true);
    copy.setAttribute("xmlns", NS);
    copy.setAttribute("width", SNAP_W);
    copy.setAttribute("height", Math.round((SNAP_W * M.H) / M.W));
    const need = new Set();
    for (const u of copy.querySelectorAll("use")) {
      const id = (u.getAttribute("href") || "").split("#")[1];
      need.add(id);
      u.setAttribute("href", `#${id}`);
    }
    const defs = svg("defs", {}, null);
    for (const id of need) { const sym = doc.getElementById(id); if (sym) defs.append(document.importNode(sym, true)); }
    const style = svg("style", {}, null);
    style.textContent = snapshotStyle();
    copy.prepend(defs);
    copy.prepend(style);
    const blob = new Blob([new XMLSerializer().serializeToString(copy)], { type: "image/svg+xml" });
    const url = URL.createObjectURL(blob);
    try {
      const img = new Image();
      await new Promise((ok, no) => { img.onload = ok; img.onerror = no; img.src = url; });
      const c = document.createElement("canvas");
      c.width = SNAP_W; c.height = Math.round((SNAP_W * M.H) / M.W);
      c.getContext("2d").drawImage(img, 0, 0, c.width, c.height);
      return c.toDataURL("image/png");
    } catch { return null; } finally { URL.revokeObjectURL(url); }
  }
}

// The mat's look inside the snapshot (the page's CSS does not reach an SVG image).
function snapshotStyle() {
  return `text{font:800 26px Nunito,system-ui,sans-serif;fill:#3b2a1e}
.felt{fill:#f3e7d3}.hit{fill:transparent}.badge circle{fill:#3f6b2e}.badge text{fill:#fffaf2;font-size:24px}
.ring{fill:rgba(111,74,51,.06);stroke:#6f4a33;stroke-width:5;stroke-dasharray:18 12}
.frame-back{fill:#fffaf2;stroke:#6f4a33;stroke-width:4}.cell{fill:#f6efe4;stroke:#c9b49a;stroke-width:3}
.line-back{fill:rgba(255,250,242,.6)}.rule,.tick line{stroke:#4f3424;stroke-width:6;stroke-linecap:round}
.hop{fill:none;stroke:#3f6b2e;stroke-width:5;stroke-dasharray:10 8}.hopper{fill:#3f6b2e}
.chapati-base{fill:#e9c27a}.part{fill:#e9c27a;stroke:#8a5a2b;stroke-width:4}.part.on{fill:#7fa860}
.knife circle{fill:#fffaf2;stroke:#6f4a33;stroke-width:4}.blade{stroke:#4f3424;stroke-width:7;stroke-linecap:round}
.hoop-ring{fill:rgba(63,107,46,.06);stroke:#3f6b2e;stroke-width:7}
svg{fill:currentColor}.card,.tagpic{color:#3f6b2e}.card-back{fill:#fffaf2;stroke:#e6d8c4;stroke-width:4}.tag-picture{color:#3f6b2e}
.word-box rect,.label-box rect,.tag-box rect,.word-card rect,.tile-box rect{fill:#fffaf2;stroke:#6f4a33;stroke-width:4}
.blank rect{stroke-dasharray:10 8;fill:rgba(255,250,242,.7)}.blank text{fill:#6b5443}
.arrow-line{fill:none;stroke:#4f3424;stroke-width:8;stroke-linecap:round;stroke-linejoin:round}`;
}
