// Pip's light reactions: small symbols drawn in code in the face's own warm glow, rising out of
// the glass screen, and the child's three reaction buttons under Pip.
//
// What Pip reacts to comes from the server (gi_engine/playground/reactions.py and config.py):
// a turn's reaction, the moods that bring their own (thinking, asleep), and Pip's answer to a
// child's reaction. They show what Pip feels or did, never whether the child is right: there is
// no thumb, star, tick or cross to draw.
//
// Calm limits (the Gate): one burst per turn; none while the child types or speaks; none in the
// first second after a mood change (a burst waits, then gives up). One child reaction per 2 s:
// taps in between are ignored, not queued.

export const GLOW_RGB = "255,243,220";
const INK_RGB = "70,48,30";        // a faint warm shadow under each symbol, so it reads on a light wall
const SPRITE = 96;                 // px: each symbol is drawn once at this size, then scaled
const STAGGER = 0.13;              // s between the symbols of one burst
const SIZE = 0.62;                 // a symbol's size, of the screen panel's height
const RISE = 2.5, SWAY = 0.07, SWAY_PERIOD = 1.25, SPREAD = 0.3;   // of the panel's height / width
const FLIGHT = 0.75;               // s: a child's symbol flying from its button to Pip's screen
const PRESS = 0.12;                // s: a button's press feedback

// ---- the calm limits ------------------------------------------------------------------------
// Pure state, no drawing: kind "turn" (a turn's reaction, one per turn), "state" (thinking,
// asleep) or "answer" (Pip's answer to a child's reaction).
export class Gate {
  constructor(rules) {
    this.rules = rules;
    this.turn = null; this.turnBursts = 0;
    this.moodAt = -Infinity; this.typingUntil = -Infinity; this.speaking = false;
    this.childAt = -Infinity;
  }

  newTurn(turn) {
    if (turn === this.turn) return;
    this.turn = turn; this.turnBursts = 0;
  }

  moodChanged(now) { this.moodAt = now; }
  childTyping(until) { this.typingUntil = until; }
  childSpeaking(on) { this.speaking = on; }

  // null: it may show now. Else { reason, wait }: wait true means try again shortly.
  check(now, kind) {
    if (kind === "turn" && this.turnBursts >= this.rules.per_turn) return { reason: "one burst per turn", wait: false };
    if (now < this.typingUntil) return { reason: "child typing", wait: true };
    if (this.speaking) return { reason: "child speaking", wait: true };
    if (now - this.moodAt < this.rules.quiet_after_mood_s) return { reason: "mood just changed", wait: true };
    return null;
  }

  shown(kind) { if (kind === "turn") this.turnBursts += 1; }

  // A child's reaction button: true if it counts (and starts the 2 s gap).
  child(now) {
    if (now - this.childAt < this.rules.child_gap_s) return false;
    this.childAt = now;
    return true;
  }
}

// ---- the symbols ----------------------------------------------------------------------------
// Each draws in a 100 x 100 box, centred on (50, 50), filled or stroked by the caller's style.
const SHAPES = {
  heart(g) {
    g.beginPath();
    g.moveTo(50, 82);
    g.bezierCurveTo(14, 58, 12, 34, 30, 24);
    g.bezierCurveTo(41, 18, 49, 25, 50, 33);
    g.bezierCurveTo(51, 25, 59, 18, 70, 24);
    g.bezierCurveTo(88, 34, 86, 58, 50, 82);
    g.fill();
  },
  bulb(g) {
    g.lineWidth = 7; g.lineCap = "round"; g.lineJoin = "round";
    g.beginPath();
    g.moveTo(40, 66); g.bezierCurveTo(40, 56, 28, 52, 28, 38);
    g.arc(50, 38, 22, Math.PI, 0);
    g.bezierCurveTo(72, 52, 60, 56, 60, 66); g.closePath(); g.stroke();
    g.beginPath(); g.moveTo(41, 75); g.lineTo(59, 75); g.moveTo(44, 84); g.lineTo(56, 84); g.stroke();
    g.lineWidth = 5;
    g.beginPath(); g.moveTo(45, 50); g.lineTo(50, 42); g.lineTo(55, 50); g.stroke();
    for (const [x0, y0, x1, y1] of [[50, 4, 50, 9], [17, 16, 21, 20], [83, 16, 79, 20], [8, 40, 13, 40], [92, 40, 87, 40]]) {
      g.beginPath(); g.moveTo(x0, y0); g.lineTo(x1, y1); g.stroke();
    }
  },
  dots(g) {
    for (const x of [22, 50, 78]) { g.beginPath(); g.arc(x, 52, 9, 0, Math.PI * 2); g.fill(); }
  },
  question(g) {
    g.lineWidth = 10; g.lineCap = "round"; g.lineJoin = "round";
    g.beginPath();
    g.moveTo(32, 34); g.bezierCurveTo(32, 14, 68, 12, 68, 33);
    g.bezierCurveTo(68, 46, 50, 48, 50, 62);
    g.stroke();
    g.beginPath(); g.arc(50, 81, 6.5, 0, Math.PI * 2); g.fill();
  },
  sparkle(g) {  // a four-point glint
    g.beginPath();
    g.moveTo(50, 8); g.quadraticCurveTo(55, 45, 92, 50); g.quadraticCurveTo(55, 55, 50, 92);
    g.quadraticCurveTo(45, 55, 8, 50); g.quadraticCurveTo(45, 45, 50, 8);
    g.fill();
  },
  leaf(g) {
    g.beginPath();
    g.moveTo(22, 80); g.bezierCurveTo(16, 40, 46, 16, 84, 16); g.bezierCurveTo(84, 56, 58, 84, 22, 80);
    g.fill();
    g.save(); g.globalCompositeOperation = "destination-out"; g.lineWidth = 4; g.lineCap = "round";
    g.beginPath(); g.moveTo(26, 76); g.quadraticCurveTo(48, 50, 74, 26); g.stroke(); g.restore();
  },
  fog(g) {  // a soft puff
    g.globalAlpha = 0.75;
    for (const [x, y, r] of [[34, 58, 20], [52, 46, 24], [70, 58, 19], [50, 64, 20]]) {
      g.beginPath(); g.arc(x, y, r, 0, Math.PI * 2); g.fill();
    }
    g.globalAlpha = 1;
  },
  note(g) {  // an eighth note
    g.save(); g.translate(38, 74); g.rotate(-0.4);
    g.beginPath(); g.ellipse(0, 0, 14, 10, 0, 0, Math.PI * 2); g.fill(); g.restore();
    g.lineWidth = 6; g.lineCap = "round";
    g.beginPath(); g.moveTo(51, 70); g.lineTo(51, 14); g.stroke();
    g.beginPath(); g.moveTo(51, 14); g.bezierCurveTo(62, 26, 76, 30, 72, 50); g.stroke();
  },
  z(g) {
    g.lineWidth = 9; g.lineCap = "round"; g.lineJoin = "round";
    g.beginPath(); g.moveTo(28, 28); g.lineTo(72, 28); g.lineTo(28, 72); g.lineTo(72, 72); g.stroke();
  },
};
export const SYMBOLS = Object.keys(SHAPES);

// Symbols for the child's buttons (the same glowing line style, as SVG).
const BUTTON_ICONS = {
  heart: '<path d="M12 20.5C6 16.6 3.2 13.4 3.2 9.6A4.3 4.3 0 0 1 12 7.4a4.3 4.3 0 0 1 8.8 2.2c0 3.8-2.8 7-8.8 10.9z"/>',
  laugh: '<circle cx="12" cy="12" r="9"/><path d="M7.5 9.6l2 1.2-2 1.2M16.5 9.6l-2 1.2 2 1.2"/><path d="M7.6 14.4c1.3 2.6 7.5 2.6 8.8 0z"/>',
  wow: '<circle cx="12" cy="12" r="9"/><circle cx="9" cy="9.8" r="1.6"/><circle cx="15" cy="9.8" r="1.6"/><ellipse cx="12" cy="15.6" rx="2" ry="2.5"/>',
};
const BUTTON_SYMBOL = { heart: "heart", laugh: "note", wow: "sparkle" };  // what flies to Pip

function sprite(name) {
  const c = document.createElement("canvas");
  c.width = c.height = SPRITE;
  const g = c.getContext("2d");
  const shape = document.createElement("canvas");
  shape.width = shape.height = SPRITE;
  const s = shape.getContext("2d");
  const k = (SPRITE * 0.62) / 100, o = SPRITE * 0.19;
  s.setTransform(k, 0, 0, k, o, o);
  s.fillStyle = s.strokeStyle = `rgb(${GLOW_RGB})`;
  SHAPES[name](s);
  // A faint warm shadow (legible on a light wall), the bloom, then the sharp symbol.
  g.filter = `blur(${SPRITE * 0.05}px) brightness(0)`;
  g.globalAlpha = 0.28; g.drawImage(shape, 0, SPRITE * 0.02);
  g.filter = "none"; g.globalAlpha = 1;
  g.globalCompositeOperation = "source-atop"; g.fillStyle = `rgb(${INK_RGB})`; g.fillRect(0, 0, SPRITE, SPRITE);
  g.globalCompositeOperation = "source-over";
  g.filter = `blur(${SPRITE * (name === "fog" ? 0.07 : 0.045)}px)`;
  g.globalAlpha = 0.9; g.drawImage(shape, 0, 0);
  g.filter = "none"; g.globalAlpha = 1;
  if (name !== "fog") g.drawImage(shape, 0, 0);
  return c;
}

// ---- the bursts -----------------------------------------------------------------------------
export class Reactions {
  // rules: /api/companion's "reactions"; random: the companion's seeded source.
  constructor(rules, random) {
    this.rules = rules;
    this.random = random;
    this.gate = new Gate(rules);
    this.sprites = {};
    this.live = [];        // symbols in the air: drawn in the companion's image pixels
    this.flying = [];      // a child's symbols on their way to Pip: drawn in page pixels
    this.pending = [];     // bursts waiting for the calm limits
    this.onLog = null;     // (record) => void: every reaction shown or held back
  }

  _sprite(name) { return (this.sprites[name] ||= sprite(name)); }

  // A reaction to show when the calm limits allow: name from rules.symbols.
  want(name, kind, now) {
    if (!this.rules.symbols[name]) return;
    this.pending = this.pending.filter((p) => p.kind !== kind);  // the newest of a kind wins
    this.pending.push({ name, kind, at: now });
  }

  // Each frame: show what may show, drop what waited too long.
  update(dt, now, reduced) {
    const keep = [];
    for (const p of this.pending) {
      const no = this.gate.check(now, p.kind);
      if (!no) { this._burst(p.name, now, reduced); this.gate.shown(p.kind); this._log(p, true, null); }
      else if (no.wait && now - p.at < this.rules.wait_s) keep.push(p);
      else this._log(p, false, no.reason);
    }
    this.pending = keep;
    for (const s of this.live) s.t += dt;
    this.live = this.live.filter((s) => s.t < s.life);
    for (const f of this.flying) f.t += dt;
    const landed = this.flying.filter((f) => f.t >= f.dur);
    this.flying = this.flying.filter((f) => f.t < f.dur);
    for (const f of landed) f.onLand?.();
  }

  _log(p, shown, reason) {
    this.onLog?.({ who: "pip", name: p.name, kind: p.kind, shown, reason });
  }

  _burst(name, now, reduced) {
    const list = this.rules.symbols[name];
    const zz = name === "zz";
    list.forEach((sym, i) => {
      const r = this.random;
      this.live.push({
        sym, t: -i * (zz ? 0.9 : STAGGER),
        life: zz ? this.rules.zz.life_s : this.rules.life_s,
        dim: zz ? 0.55 : 1, slow: zz ? 0.55 : 1,
        dx: (zz ? 0.18 + 0.12 * i : (r() - 0.5) * 2 * SPREAD), phase: r() * Math.PI * 2,
        size: (sym === "sparkle" ? 0.7 : sym === "z" ? 0.75 - 0.15 * i : 1) * (0.9 + 0.2 * r()),
        fog: sym === "fog", still: reduced,
      });
    });
  }

  // Draw the symbols in the air over the screen panel [x, y, w, h] (image pixels).
  draw(g, panel) {
    const [x, y, w, h] = panel;
    for (const s of this.live) {
      if (s.t < 0) continue;
      const u = s.t / s.life;
      const fadeIn = Math.min(1, s.t / 0.18), fadeOut = u < 0.55 ? 1 : 1 - (u - 0.55) / 0.45;
      let alpha = s.dim * fadeIn * Math.max(0, fadeOut);
      let px, py, size = h * SIZE * s.size;
      if (s.still) {  // reduced motion: appear and fade in place
        px = x + w * (0.5 + s.dx * 0.6); py = y - h * 0.32;
      } else {
        const rise = h * RISE * s.slow * (1 - (1 - u) * (1 - u));
        px = x + w * (0.5 + s.dx * u) + w * SWAY * Math.sin((s.t * 2 * Math.PI) / SWAY_PERIOD + s.phase);
        py = y + h * 0.18 - rise;
        size *= 0.78 + 0.32 * u;
      }
      if (s.fog) { size *= 1 + 0.9 * u; alpha *= 1 - u * 0.5; }  // the puff spreads and clears
      if (alpha <= 0.01) continue;
      g.globalAlpha = alpha;
      g.drawImage(this._sprite(s.sym), px - size / 2, py - size / 2, size, size);
    }
    g.globalAlpha = 1;
  }

  // A child's symbol on its way from (x0, y0) to the screen (page pixels, from to()).
  fly(sym, x0, y0, to, reduced, onLand) {
    this.flying.push({ sym, x0, y0, to, t: 0, dur: reduced ? 0.6 : FLIGHT, still: reduced, onLand });
  }

  drawFlying(g, size) {
    for (const f of this.flying) {
      const [x1, y1] = f.to();
      const u = Math.min(1, f.t / f.dur);
      let px, py, alpha;
      if (f.still) { px = x1; py = y1; alpha = Math.sin(u * Math.PI); }
      else {
        const e = 1 - (1 - u) * (1 - u);
        px = f.x0 + (x1 - f.x0) * e;
        py = f.y0 + (y1 - f.y0) * e - Math.sin(u * Math.PI) * size * 1.6;  // a soft arc
        alpha = Math.min(1, u * 6) * (u > 0.8 ? (1 - u) / 0.2 : 1);
      }
      const s = size * (f.still ? 1 : 1.15 - 0.35 * u);
      g.globalAlpha = Math.max(0, alpha);
      g.drawImage(this._sprite(f.sym), px - s / 2, py - s / 2, s, s);
    }
    g.globalAlpha = 1;
  }

  get busy() { return this.live.length + this.flying.length + this.pending.length; }
}

// ---- the child's buttons --------------------------------------------------------------------
const BUTTON_CSS = `.pip-react{position:absolute;left:50%;bottom:3%;transform:translateX(-50%);display:flex;gap:clamp(8px,3cqw,16px);z-index:2}
.pip-react[hidden]{display:none}
.pip-react button{width:clamp(48px,9cqw,60px);height:clamp(48px,9cqw,60px);min-width:48px;min-height:48px;border-radius:50%;border:1.5px solid rgba(${GLOW_RGB},.55);
  background:radial-gradient(circle at 50% 40%,rgba(52,38,26,.78),rgba(24,17,11,.82));padding:0;cursor:pointer;
  display:grid;place-items:center;box-shadow:0 2px 10px rgba(40,28,16,.25),inset 0 0 10px rgba(${GLOW_RGB},.12);
  touch-action:manipulation;-webkit-tap-highlight-color:transparent;transition:transform ${PRESS}s}
.pip-react button:active,.pip-react button.pressed{transform:scale(.9)}
.pip-react button:focus-visible{outline:3px solid rgba(${GLOW_RGB},.9);outline-offset:2px}
.pip-react svg{width:56%;height:56%;fill:none;stroke:rgb(${GLOW_RGB});stroke-width:1.7;stroke-linecap:round;stroke-linejoin:round;
  filter:drop-shadow(0 0 2px rgba(${GLOW_RGB},.9)) drop-shadow(0 0 5px rgba(${GLOW_RGB},.45))}
.pip-react button[data-name=heart] svg path{fill:rgba(${GLOW_RGB},.9)}
@media (prefers-reduced-motion: reduce){.pip-react button{transition:none}}`;

// The row of buttons (names from rules.child); labels: { heart: "...", ... } from the cues.
// onPick(name, button) runs on every press (the gate decides whether it counts).
export function childButtons(container, names, labels, onPick) {
  if (!document.getElementById("pip-react-style")) {
    const st = document.createElement("style");
    st.id = "pip-react-style"; st.textContent = BUTTON_CSS;
    document.head.append(st);
  }
  const row = document.createElement("div");
  row.className = "pip-react";
  row.setAttribute("role", "group");
  for (const name of names) {
    const b = document.createElement("button");
    b.type = "button";
    b.dataset.name = name;
    b.setAttribute("aria-label", labels?.[name] || name);
    b.innerHTML = `<svg viewBox="0 0 24 24" aria-hidden="true">${BUTTON_ICONS[name] || ""}</svg>`;
    b.addEventListener("pointerdown", (e) => {
      e.stopPropagation();
      b.classList.add("pressed");
      setTimeout(() => b.classList.remove("pressed"), PRESS * 1000);
      onPick(name, b);
    });
    b.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); onPick(name, b); } });
    row.append(b);
  }
  container.append(row);
  return row;
}

export const flightSymbol = (name) => BUTTON_SYMBOL[name] || "sparkle";

// ---- the log --------------------------------------------------------------------------------
// Every reaction a page shows (or holds back) goes to the server's log (research data), with
// this page's own session id; with a GI loaded the server logs it under the GI's session and
// turn instead.
export function logReactions(pip, url = "/api/reactions") {
  const raw = globalThis.crypto?.randomUUID?.() || `${Date.now()}-${Math.floor(performance.now())}`;
  const page = `page-${raw}`.replace(/[^A-Za-z0-9_-]/g, "").slice(0, 64);
  pip.onReaction = (r) => {
    const turn = typeof r.turn === "string" && r.turn.startsWith("page:") ? Number(r.turn.slice(5)) : null;
    fetch(url, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ who: r.who, name: r.name, kind: r.kind, shown: r.shown, reason: r.reason, page_session: page, turn }),
    }).catch(() => {});
  };
  return page;
}
