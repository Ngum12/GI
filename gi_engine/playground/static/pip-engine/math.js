// Small maths for Pip's body engine: easing, springs, angles, two-bone IK. No allocations
// in the per-frame paths, so the frame loop stays cheap on slow phones.

export const clamp = (x, lo, hi) => (x < lo ? lo : x > hi ? hi : x);
export const lerp = (a, b, t) => a + (b - a) * t;
export const smooth = (t) => { t = clamp(t, 0, 1); return t * t * (3 - 2 * t); };
export const easeInOut = (t) => { t = clamp(t, 0, 1); return t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2; };
export const easeOut = (t) => { t = clamp(t, 0, 1); return 1 - Math.pow(1 - t, 3); };
export const easeIn = (t) => { t = clamp(t, 0, 1); return t * t * t; };
// Overshoots a little before settling: follow-through.
export const backOut = (t) => { t = clamp(t, 0, 1); const c = 1.6; return 1 + (c + 1) * Math.pow(t - 1, 3) + c * Math.pow(t - 1, 2); };

// Envelope: 0 -> 1 over `attack`, holds, 1 -> 0 over `release`, for an action of `length` s.
export function envelope(t, length, attack, release) {
  if (t <= 0 || t >= length) return 0;
  if (t < attack) return easeInOut(t / attack);
  if (t > length - release) return easeInOut((length - t) / release);
  return 1;
}

// Anticipation then action: dips to -a (wind-up) during the first `wind` of the move, then
// goes to 1 with a small overshoot.
export function anticipate(t, wind = 0.25, a = 0.18) {
  t = clamp(t, 0, 1);
  if (t < wind) return -a * Math.sin((t / wind) * Math.PI * 0.5);
  return lerp(-a, 1, backOut((t - wind) / (1 - wind)));
}

export const wrapAngle = (a) => {
  while (a > Math.PI) a -= 2 * Math.PI;
  while (a < -Math.PI) a += 2 * Math.PI;
  return a;
};

// A damped spring toward a moving target (semi-implicit Euler, stable at 30-144 fps).
export class Spring {
  constructor(value = 0, stiffness = 120, damping = 14) {
    this.value = value; this.velocity = 0; this.target = value;
    this.k = stiffness; this.c = damping;
  }
  step(dt) {
    const steps = dt > 1 / 50 ? 2 : 1;  // keep it stable when a frame is late
    const h = dt / steps;
    for (let i = 0; i < steps; i++) {
      const a = this.k * (this.target - this.value) - this.c * this.velocity;
      this.velocity += a * h;
      this.value += this.velocity * h;
    }
    return this.value;
  }
  snap(v) { this.value = this.target = v; this.velocity = 0; }
}

// Two-bone IK in a plane. Given the root (shoulder) and a target, and bone lengths l1, l2,
// returns the world angles of bone 1 and bone 2 (radians). bend = +1 / -1 picks the elbow side.
export function twoBoneIK(rx, ry, tx, ty, l1, l2, bend, out) {
  let dx = tx - rx, dy = ty - ry;
  let d = Math.hypot(dx, dy);
  const max = (l1 + l2) * 0.999, min = Math.abs(l1 - l2) * 1.001 + 1e-6;
  if (d > max) { dx *= max / d; dy *= max / d; d = max; }
  if (d < min) { const s = min / Math.max(d, 1e-6); dx *= s; dy *= s; d = min; }
  const base = Math.atan2(dy, dx);
  const cosA = clamp((l1 * l1 + d * d - l2 * l2) / (2 * l1 * d), -1, 1);
  const a1 = base - bend * Math.acos(cosA);
  const ex = rx + Math.cos(a1) * l1, ey = ry + Math.sin(a1) * l1;
  const a2 = Math.atan2(ry + dy - ey, rx + dx - ex);
  out.a1 = a1; out.a2 = a2; out.reach = d / (l1 + l2);
  return out;
}

// A seeded random stream (mulberry32): the life layer is random but repeatable in tests.
export function rng(seed = 1) {
  let s = seed >>> 0;
  return () => {
    s = (s + 0x6D2B79F5) >>> 0;
    let t = s;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}
