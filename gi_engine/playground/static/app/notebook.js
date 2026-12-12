// Pip's notebook: draws what the child taught, from the page /app/api/notebook builds out of
// Pip's memory (gi_engine/childapp/notebook.py). Every number drawn is one the child gave, in the
// child's own words; nothing is worked out here and nothing is marked right or wrong. A box for
// the child's answer has as many empty places as the child said, never the real answer.

const ICONS = "/app/static/icons/icons.svg";
const NS = "http://www.w3.org/2000/svg";
const MAX_SHOWN = 30;  // newest first; older pages are still in Pip's memory
const SIGN = { plus: "+", minus: "−", eq: "=" };

const el = (tag, cls, text) => {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text;
  return e;
};

function icon(id, cls = "") {
  const s = document.createElementNS(NS, "svg");
  s.setAttribute("aria-hidden", "true");
  if (cls) s.setAttribute("class", cls);
  const u = document.createElementNS(NS, "use");
  u.setAttribute("href", `${ICONS}#${id}`);
  s.append(u);
  return s;
}

// One of the child's numbers: that many things (up to the server's limit), a fraction bar, or
// the child's number on a tile when it is too big or not whole.
function amount(v, picture, { empty = false } = {}) {
  const box = el("figure", empty ? "amount answer" : "amount");
  if (v.fraction) {
    const [top, parts] = v.fraction;
    const bars = el("div", "bars");
    const whole = Math.max(1, Math.ceil(top / parts));
    if (parts <= 12 && whole <= 3) {
      for (let b = 0; b < whole; b++) {
        const bar = el("div", "bar");
        for (let i = 0; i < parts; i++) bar.append(el("span", b * parts + i < top ? "on" : ""));
        bars.append(bar);
      }
      box.append(bars);
    } else box.classList.add("tile");
  } else if (v.count !== null && v.count !== undefined) {
    const group = el("div", empty ? "group places" : "group");
    group.style.setProperty("--n", Math.ceil(Math.sqrt(Math.max(v.count, 1))));
    for (let i = 0; i < v.count; i++) group.append(empty ? el("span", "place") : thing(picture));
    box.append(group);
  } else box.classList.add("tile");
  box.append(el("figcaption", "said", v.text));
  return box;
}

function thing(picture) {
  return picture ? icon(picture, "thing") : el("span", "dot");
}

function sum(d, sign) {
  const row = el("div", "sum");
  row.append(amount(d.a, d.picture));
  if (d.b) row.append(el("span", "sign", sign), amount(d.b, d.picture));
  if (d.result) row.append(el("span", "sign", SIGN.eq), amount(d.result, d.picture, { empty: true }));
  return row;
}

function drawing(d) {
  const box = el("div", `drawing ${d.shape}`);
  if (d.shape === "plus" || d.shape === "minus") box.append(sum(d, SIGN[d.shape]));
  else if (d.shape === "double" || d.shape === "half") {
    // The child's own word for it ("double", "half of"): no factor is written.
    const row = el("div", "sum");
    row.append(el("span", "sign word", d.words), amount(d.a, d.picture));
    if (d.result) row.append(el("span", "sign", SIGN.eq), amount(d.result, d.picture, { empty: true }));
    box.append(row);
  } else if (d.shape === "compare") {
    const row = el("div", "sum");
    row.append(amount(d.a, d.picture), el("span", "sign word", d.words), amount(d.b, d.picture));
    box.append(row);
  } else box.append(amount(d.a, d.picture));
  return box;
}

function card(e, { fresh, byId, child }) {
  const c = el("li", "page");
  if (fresh) c.classList.add("new");
  if (e.fuzzy) c.classList.add("fuzzy");
  if (e.status === "superseded") c.classList.add("old");
  if (e.drawing) c.append(drawing(e.drawing));
  else c.append(icon(e.picture || "notebook", "picture"));
  c.append(el("p", "words", e.words));
  const by = e.status === "superseded" ? byId.get(e.replaced_by) : null;
  if (by) {
    // Crossed out by the child's correction (the child's own animal and words), never by Pip.
    c.append(el("span", "strike"));
    const fix = el("p", "fix");
    fix.append(icon(child || "notebook", "who"), el("span", "", by.words));
    c.append(fix);
  }
  return c;
}

export class Notebook {
  constructor(root, t) {
    this.root = root;
    this.t = t;
    this.seen = null;  // ids already shown: the rest pop in
    this.child = null;
  }

  reset(child) {
    this.seen = null;
    this.child = child;
    this.root.querySelector(".pages").replaceChildren();
    this.root.querySelector(".tryout").replaceChildren();
  }

  render(pg) {
    const byId = new Map(pg.entries.map((e) => [e.id, e]));
    const first = this.seen === null;
    const seen = this.seen || new Set();
    const shown = pg.entries.slice(-MAX_SHOWN).reverse();
    const list = this.root.querySelector(".pages");
    list.replaceChildren(
      ...shown.map((e) => card(e, { fresh: !first && !seen.has(e.id), byId, child: this.child })),
    );
    this.seen = new Set(pg.entries.map((e) => e.id));
    this.root.querySelector(".empty").hidden = pg.entries.length > 0;
    const tryout = this.root.querySelector(".tryout");
    tryout.replaceChildren();
    if (pg.tryout) {
      const c = el("div", "page tried new");
      c.append(el("h3", "", this.t("notebook_tryout")), drawing(pg.tryout.drawing));
      c.append(el("p", "words", pg.tryout.words));
      tryout.append(c);
    }
  }
}
