// The teaching mat's rules (static/app/mat_model.js), in Node: no browser needed.
// usage: node mat_model.test.mjs   (exits 1 on a failure; run by tests/childapp/test_mat.py)
// The main property: no number appears on the mat or in the sentence for Pip that the child did
// not make by building, tapping or typing. Seeded random runs, so every run is the same.

import assert from "node:assert/strict";
import { fileURLToPath, pathToFileURL } from "node:url";
import { dirname, join } from "node:path";
import { readFileSync } from "node:fs";

const here = dirname(fileURLToPath(import.meta.url));
const root = join(here, "..", "..", "..");
const M = await import(pathToFileURL(join(root, "gi_engine/playground/static/app/mat_model.js")).href);

// The locale's words (app_en.yaml / app_fr.yaml), read without a YAML library: "key: "value"".
function strings(lang) {
  const out = {};
  const text = readFileSync(join(root, `content/locales/app_${lang}.yaml`), "utf8");
  for (const line of text.split("\n")) {
    const m = line.match(/^([a-z0-9_]+): "(.*)"$/);
    if (m) out[m[1]] = m[2].replace(/\\"/g, '"');
  }
  return out;
}
const words = { en: strings("en"), fr: strings("fr") };
const tr = (lang) => (k, v = {}) => (words[lang][k] ?? k).replace(/\{(\w+)\}/g, (_, x) => String(v[x]));
const say = (s, lang = "en") => M.sentence(s, tr(lang), lang);
const nums = (text) => text.match(/\d+/g) || [];

let passed = 0;
const failures = [];
function test(name, fn) {
  try { fn(); passed++; } catch (e) { failures.push(`${name}: ${e.message}`); }
}

function rng(seed) {
  let s = seed >>> 0;
  return () => { s = (s * 1664525 + 1013904223) >>> 0; return s / 2 ** 32; };
}

M.setHeight(620);

// ---- the child's own counting ------------------------------------------------------------------
test("tapping numbers things in the child's order; a counted one tapped again starts over", () => {
  const s = M.emptyMat("maths");
  const a = M.add(s, "counter"), b = M.add(s, "counter"), c = M.add(s, "counter");
  assert.deepEqual(M.tapCount(s, b.id), { n: 1 });
  assert.deepEqual(M.tapCount(s, a.id), { n: 2 });
  assert.equal(M.reached(s), 2);
  assert.deepEqual(M.tapCount(s, b.id), { reset: true });
  assert.deepEqual([a.n, b.n, c.n], [null, null, null]);
  assert.deepEqual(M.shownNumbers(s), []);
});

function twoCircles(s, left, right, obj = "bean") {
  const L = M.add(s, "circle", { x: 250, y: 300 }), R = M.add(s, "circle", { x: 750, y: 300 });
  const ls = Array.from({ length: left }, (_, k) => M.add(s, "counter", { obj, x: 220 + k * 30, y: 300 }));
  const rs = Array.from({ length: right }, (_, k) => M.add(s, "counter", { obj, x: 700 + k * 30, y: 300 }));
  return { L, R, ls, rs };
}

test("2 + 3 shown and counted: the child's sentence, and nothing Pip worked out", () => {
  const s = M.emptyMat("maths");
  const { ls, rs } = twoCircles(s, 2, 3);
  assert.equal(say(s), "");  // built, not counted: no numbers at all
  assert.deepEqual(M.shownNumbers(s), []);
  for (const c of [...ls, ...rs]) M.tapCount(s, c.id);
  assert.equal(say(s), "2 beans and 3 beans together, I counted 5");
});

test("a circle shows its number only when the child counted every thing in it", () => {
  const s = M.emptyMat("maths");
  const { L, R, ls, rs } = twoCircles(s, 2, 3);
  for (const c of ls) M.tapCount(s, c.id);
  M.tapCount(s, rs[0].id);
  assert.equal(M.countedIn(s, L), 2);
  assert.equal(M.countedIn(s, R), null);
  // The total of both circles (5) and the right circle's size (3) were never reached.
  assert.equal(say(s), "2 beans, I counted 3");
  assert.ok(!nums(say(s)).includes("5"));
  assert.deepEqual(M.shownNumbers(s).sort(), ["1", "2", "2", "3"]);
});

test("the child's miscount stays the child's: the sentence says what was counted", () => {
  const s = M.emptyMat("maths");
  const { ls, rs } = twoCircles(s, 2, 3);
  for (const c of [...ls, rs[0], rs[1]]) M.tapCount(s, c.id);  // one bean left out
  assert.equal(say(s), "2 beans, I counted 4");
});

test("mixed things in a circle are things; one is singular", () => {
  const s = M.emptyMat("maths");
  M.add(s, "circle", { x: 300, y: 300 });
  const a = M.add(s, "counter", { obj: "mango", x: 280, y: 300 });
  M.tapCount(s, a.id);
  assert.equal(say(s), "1 mango, I counted 1");
  const b = M.add(s, "counter", { obj: "stone", x: 320, y: 300 });
  M.tapCount(s, b.id);
  assert.equal(say(s), "2 things, I counted 2");
});

test("ten-frame: a counter dropped near snaps into a free cell; the frame waits for counting", () => {
  const s = M.emptyMat("maths");
  const f = M.add(s, "frame", { x: 500, y: 300 });
  const a = M.add(s, "counter", { x: 350, y: 270 }), b = M.add(s, "counter", { x: 352, y: 272 });
  assert.equal(M.drop(s, a.id), "frame");
  assert.equal(M.drop(s, b.id), "frame");
  assert.notDeepEqual([a.x, a.y], [b.x, b.y]);  // two cells, not one
  assert.equal(M.countedIn(s, f), null);
  M.tapCount(s, a.id); M.tapCount(s, b.id);
  assert.equal(say(s), "2 beans in the ten-frame, I counted 2");
});

test("sticks: the counted ones tie into a bundle of as many as the child counted", () => {
  const s = M.emptyMat("maths");
  const st = Array.from({ length: 4 }, () => M.add(s, "stick"));
  for (const x of st.slice(0, 3)) M.tapCount(s, x.id);
  const b = M.tie(s);
  assert.equal(b.n, 3);
  assert.equal(s.items.filter((i) => i.kind === "stick").length, 1);
  assert.equal(say(s), "I tied 3 sticks in a bundle");
  assert.equal(M.tie(s), null);  // nothing counted: nothing to tie
});

test("number line: hops in the child's order, no numbers on the line", () => {
  const s = M.emptyMat("maths");
  const l = M.add(s, "line");
  M.hop(s, l.id, 2); M.hop(s, l.id, 5); M.hop(s, l.id, 7);
  assert.equal(M.hop(s, l.id, 7), null);  // the same tick again is not a hop
  assert.equal(say(s), "I hopped 2 times on the number line");
  assert.deepEqual(M.shownNumbers(s), []);
});

test("chapati: the child cuts equal parts and colours them", () => {
  const s = M.emptyMat("maths");
  const c = M.add(s, "chapati");
  assert.equal(say(s), "");
  M.cut(s, c.id); M.cut(s, c.id); M.cut(s, c.id);
  assert.equal(say(s), "I cut the chapati into 4 equal parts");
  M.colour(s, c.id, 0);
  assert.equal(say(s), "I cut the chapati into 4 equal parts and coloured 1");
  M.colour(s, c.id, 0);
  assert.equal(c.on.length, 0);
});

test("science: hoops with the child's labels, tags, cause and effect", () => {
  const s = M.emptyMat("science");
  M.add(s, "hoop", { x: 260, y: 300, label: "living" });
  M.add(s, "hoop", { x: 740, y: 300 });
  M.add(s, "card", { pic: "cow", x: 250, y: 300 });
  M.add(s, "card", { pic: "plant", x: 280, y: 330 });
  M.add(s, "card", { pic: "stone", x: 740, y: 300 });
  M.add(s, "card", { pic: "sun", x: 500, y: 560 });  // outside both hoops: not said
  M.add(s, "tagpic", { pic: "plant", x: 500, y: 300, tags: { top: "leaf", bottom: "root" } });
  M.add(s, "arrow", { x: 500, y: 500, cause: "rain", effect: "grow" });
  M.add(s, "arrow", { x: 500, y: 560, cause: "sun" });  // not finished: not said
  assert.equal(say(s), "In living I put cow and plant. In the second hoop I put stone. On the plant I wrote leaf at the top and root at the bottom. Rain, so grow");
});

test("language: matched word cards and the sentence row, in the child's order", () => {
  const s = M.emptyMat("language");
  const cat = M.add(s, "card", { pic: "cat", x: 200, y: 200 });
  const w = M.add(s, "card", { word: "dog", x: 210, y: 230 });
  assert.equal(M.drop(s, w.id), "match");
  assert.equal(w.on, cat.id);
  M.add(s, "tile", { word: "big", x: 400, y: 400 });
  M.add(s, "tile", { word: "the", x: 100, y: 400 });
  M.add(s, "tile", { word: "cat", x: 250, y: 400 });
  assert.equal(say(s), "Dog goes with the cat. The cat big");
});

test("French: the same mat in the child's language", () => {
  const s = M.emptyMat("maths");
  const { ls, rs } = twoCircles(s, 2, 3, "stone");
  for (const c of [...ls, ...rs]) M.tapCount(s, c.id);
  assert.equal(say(s, "fr"), "2 cailloux et 3 cailloux ensemble, j'ai compté 5");
});

test("undo goes back one change at a time", () => {
  const h = new M.History(M.emptyMat("maths"));
  h.push(); M.add(h.state, "counter");
  h.push(); M.add(h.state, "counter");
  assert.equal(h.state.items.length, 2);
  h.undo();
  assert.equal(h.state.items.length, 1);
  h.undo(); h.undo();
  assert.equal(h.state.items.length, 0);
});

// ---- the property ------------------------------------------------------------------------------
// Random children: they add things, drag them anywhere, tap, re-tap, tie, hop, cut, colour and
// type words. What the child made is recorded from the actions alone; every number on the mat
// and in the sentence must be among them.
test("no number on the mat or in the sentence that the child did not make", () => {
  const typed = ["7", "12 legs", "one", "3 times", "sun", "99"];
  for (let seed = 1; seed <= 400; seed++) {
    const r = rng(seed);
    const pick = (xs) => xs[Math.floor(r() * xs.length)];
    const box = pick(["maths", "science", "language"]);
    const s = M.emptyMat(box);
    const made = new Set();
    const ids = (kind) => s.items.filter((i) => !kind || i.kind === kind).map((i) => i.id);
    for (let step = 0; step < 40; step++) {
      const what = r();
      if (what < 0.25) {
        const kind = pick(box === "maths" ? ["counter", "counter", "counter", "circle", "frame", "stick", "line", "chapati"]
          : box === "science" ? ["hoop", "card", "tagpic", "arrow"] : ["card", "tile"]);
        const props = { x: 40 + r() * 920, y: 40 + r() * 540 };
        if (kind === "counter") props.obj = pick(["bean", "mango", "bottletop", "stone"]);
        if (kind === "card") Object.assign(props, r() < 0.5 ? { pic: pick(["cow", "sun", "cat"]) } : { word: pick(typed) });
        if (kind === "hoop" && r() < 0.5) props.label = pick(typed);
        if (kind === "tile") props.word = pick(typed);
        if (kind === "arrow") Object.assign(props, { cause: pick(typed), effect: pick(typed) });
        if (kind === "tagpic") props.tags = { top: pick(typed) };
        for (const v of Object.values(props)) if (typeof v === "string") nums(v).forEach((n) => made.add(n));
        if (props.tags) nums(props.tags.top).forEach((n) => made.add(n));
        M.add(s, kind, props);
      } else if (what < 0.55 && ids().length) {
        const it = M.byId(s, pick(ids()));
        it.x = 40 + r() * 920; it.y = 40 + r() * 540;
        M.drop(s, it.id);
      } else if (what < 0.85) {
        const c = [...ids("counter"), ...ids("stick")];
        if (c.length) { const res = M.tapCount(s, pick(c)); if (res?.n) made.add(String(res.n)); }
      } else if (what < 0.9) {
        M.tie(s);
      } else if (what < 0.95 && ids("line").length) {
        const l = pick(ids("line"));
        M.hop(s, l, Math.floor(r() * M.LINE.ticks));
        made.add(String(M.byId(s, l).hops.length - 1));
      } else if (ids("chapati").length) {
        const c = pick(ids("chapati"));
        if (r() < 0.5) M.cut(s, c); else M.colour(s, c, Math.floor(r() * M.byId(s, c).parts));
        const ch = M.byId(s, c);
        made.add(String(ch.parts)); made.add(String(ch.on.length));
      }
      for (const n of M.shownNumbers(s)) assert.ok(made.has(n), `seed ${seed}: ${n} on the mat, made ${[...made]}`);
      for (const n of nums(say(s))) assert.ok(made.has(n), `seed ${seed}: ${n} in "${say(s)}", made ${[...made]}`);
    }
  }
});

console.log(JSON.stringify({ passed, failures }));
process.exit(failures.length ? 1 : 0);
