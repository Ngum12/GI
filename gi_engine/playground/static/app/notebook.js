// Pip's notebook, a book of pages: what the child taught, from the page /app/api/notebook builds
// out of Pip's memory (gi_engine/childapp/notebook.py), one page per day and topic, with the
// snapshot of the mat the child showed Pip. Every number drawn is one the child gave, in the
// child's own words; nothing is worked out here and nothing is marked right or wrong. A box for
// the child's answer has as many empty places as the child said, never the real answer. When the
// child changed their mind, the old idea fades with the child's own animal and a small eraser:
// never red, never a cross, and never Pip's doing.

const ICONS = "/app/static/icons/icons.svg";
const NS = "http://www.w3.org/2000/svg";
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

function card(e, { fresh, byId, child, t }) {
  const c = el("li", "page-item");
  if (fresh) c.classList.add("new");
  if (e.fuzzy) c.classList.add("fuzzy");
  if (e.snapshot) {
    const img = el("img", "snapshot");
    img.src = e.snapshot;
    img.alt = "";
    img.loading = "lazy";
    c.append(img);
  }
  // A snapshot is the child's own picture of it: no drawing is made over it.
  if (e.drawing && !e.snapshot) c.append(drawing(e.drawing));
  else if (!e.snapshot) c.append(icon(e.picture || "notebook", "picture"));
  c.append(el("p", "words", e.words));
  for (const how of e.how || []) {
    const h = el("p", "how");
    h.append(el("span", "how-label", t("notebook_how")), el("span", "", how));
    c.append(h);
  }
  const by = e.status === "superseded" ? byId.get(e.replaced_by) : null;
  if (by) {
    // The child changed their mind: the old idea fades, with the child's animal and an eraser.
    c.classList.add("changed");
    const fix = el("p", "fix");
    fix.append(icon(child || "notebook", "who"), icon("eraser", "eraser"), el("span", "said", t("notebook_changed")), el("span", "new-words", by.words));
    c.append(fix);
  }
  return c;
}

// Pages: one per day and topic, in the order they were taught.
export function pages(entries) {
  const out = [];
  const at = new Map();
  for (const e of entries) {
    const key = `${e.day || ""}|${e.topic || ""}`;
    if (!at.has(key)) { at.set(key, out.length); out.push({ day: e.day, topic: e.topic, entries: [] }); }
    out[at.get(key)].entries.push(e);
  }
  return out;
}

export class Notebook {
  constructor(root, t, lang) {
    this.root = root;
    this.t = t;
    this.lang = lang;
    this.seen = null;  // ids already shown: the rest pop in
    this.child = null;
    this.pg = null;
    this.at = 0;
    root.querySelector(".prev").onclick = () => this.turn(-1);
    root.querySelector(".next").onclick = () => this.turn(1);
  }

  reset(child) {
    this.seen = null;
    this.child = child;
    this.pg = null;
    this.at = 0;
    this.root.querySelector(".pages").replaceChildren();
    this.root.querySelector(".tryout").replaceChildren();
  }

  render(pg) {
    const first = this.pg === null;
    const old = this.pg ? pages(this.pg.entries).length : 0;
    this.pg = pg;
    const all = pages(pg.entries);
    if (first || this.at >= old - 1) this.at = Math.max(0, all.length - 1);  // follow the newest page
    this.draw(first);
  }

  turn(by) {
    if (!this.pg) return;
    const n = pages(this.pg.entries).length;
    this.at = Math.max(0, Math.min(n - 1, this.at + by));
    this.draw(true);
  }

  draw(quiet) {
    const pg = this.pg;
    const byId = new Map(pg.entries.map((e) => [e.id, e]));
    const all = pages(pg.entries);
    const page = all[this.at] || { entries: [] };
    const seen = this.seen || new Set();
    const list = this.root.querySelector(".pages");
    list.replaceChildren(...page.entries.map((e) => card(e, { fresh: !quiet && !seen.has(e.id), byId, child: this.child, t: this.t })));
    this.seen = new Set(pg.entries.map((e) => e.id));
    this.root.querySelector(".empty").hidden = pg.entries.length > 0;
    const head = this.root.querySelector(".page-head");
    head.querySelector(".topic").textContent = page.topic ? this.t(`topic_${page.topic}`) : this.t("notebook_other");
    head.querySelector(".day").textContent = page.day ? dayName(page.day, this.lang()) : "";
    head.hidden = !pg.entries.length;
    this.root.querySelector(".prev").disabled = this.at <= 0;
    this.root.querySelector(".next").disabled = this.at >= all.length - 1;
    const dots = this.root.querySelector(".dots");
    dots.replaceChildren(...all.map((_, k) => el("span", k === this.at ? "dot on" : "dot")));
    const tryout = this.root.querySelector(".tryout");
    tryout.replaceChildren();
    if (pg.tryout && this.at === all.length - 1) {
      const c = el("div", "page-item tried new");
      c.append(el("h3", "", this.t("notebook_tryout")), drawing(pg.tryout.drawing));
      c.append(el("p", "words", pg.tryout.words));
      tryout.append(c);
    }
  }
}

function dayName(day, lang) {
  const d = new Date(`${day}T12:00:00Z`);
  return new Intl.DateTimeFormat(lang, { weekday: "long", day: "numeric", month: "long", timeZone: "UTC" }).format(d);
}
