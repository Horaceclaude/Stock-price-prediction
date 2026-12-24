/* Price simulation core for the stock page's simulator: the same two methods the nightly model uses, redrawn in the
   browser so a visitor can rerun them, change the horizon and test a target or a stop price. No server, no AI.

   Short horizons (1, 3, 5, 21 trading days) follow engine/pipeline/shortterm.py `_simulate` (Eq 82, filtered historical
   simulation): each day's shock is drawn from the stock's own past standardized daily shocks (512 order statistics,
   interpolated) and scaled by a GJR-GARCH variance that reacts to the shocks; the paths are then centered and scaled so
   their end has exactly the mean and variance of the site's short-term forecast (the most extreme 0.1% on each side
   pulled in first, as in the engine).
   One year follows engine/equations/simulation.py `monte_carlo_1y`: GJR-GARCH with Student-t shocks (at least 4
   degrees of freedom), Merton jumps and calm/stressed regimes, centered and scaled the same way, dividends taken out.

   Touching a price between two daily closes is counted with the Brownian-bridge probability
   exp(-2 (b - x0)(b - x1) / v) (the standard correction in barrier-option Monte Carlo), so a 1-day "touch" includes
   the move during the day. Pure functions; tested in tests/js/simcore.test.js against the engine's own numbers. */
(function (root) {
  "use strict";

  // ---------------------------------------------------------------- random numbers (seeded, reproducible)
  function hashSeed(s) {
    let h = 1779033703 ^ String(s).length;
    for (let i = 0; i < String(s).length; i++) { h = Math.imul(h ^ String(s).charCodeAt(i), 3432918353); h = (h << 13) | (h >>> 19); }
    return h >>> 0;
  }
  // xoshiro128** seeded through splitmix32
  function makeRng(seed) {
    let x = typeof seed === "number" ? seed >>> 0 : hashSeed(seed);
    const sm = () => { x = (x + 0x9e3779b9) >>> 0; let z = x; z = Math.imul(z ^ (z >>> 16), 0x85ebca6b); z = Math.imul(z ^ (z >>> 13), 0xc2b2ae35); return (z ^ (z >>> 16)) >>> 0; };
    let a = sm(), b = sm(), c = sm(), d = sm();
    const next = () => {
      const r = Math.imul(((Math.imul(b, 5) << 7) | (Math.imul(b, 5) >>> 25)), 9) >>> 0;
      const t = b << 9;
      c ^= a; d ^= b; b ^= c; a ^= d; c ^= t; d = (d << 11) | (d >>> 21);
      return r;
    };
    const R = () => (next() + 0.5) / 4294967296;           // uniform on (0, 1), never exactly 0 or 1
    let spare = null;
    R.normal = () => {                                       // Marsaglia polar method
      if (spare !== null) { const v = spare; spare = null; return v; }
      let u, v, s;
      do { u = 2 * R() - 1; v = 2 * R() - 1; s = u * u + v * v; } while (s >= 1 || s === 0);
      const m = Math.sqrt(-2 * Math.log(s) / s);
      spare = v * m; return u * m;
    };
    R.gamma = (k) => {                                       // Marsaglia & Tsang (2000)
      if (k < 1) return R.gamma(k + 1) * Math.pow(R(), 1 / k);
      const d = k - 1 / 3, c2 = 1 / Math.sqrt(9 * d);
      for (;;) {
        let z, v;
        do { z = R.normal(); v = 1 + c2 * z; } while (v <= 0);
        v = v * v * v;
        const u = R();
        if (u < 1 - 0.0331 * z ** 4 || Math.log(u) < 0.5 * z * z + d * (1 - v + Math.log(v))) return d * v;
      }
    };
    R.t = (nu) => R.normal() / Math.sqrt(2 * R.gamma(nu / 2) / nu);   // Student-t with nu degrees of freedom
    R.poisson = (lam) => { if (lam <= 0) return 0; const L = Math.exp(-lam); let k = 0, p = 1; do { k++; p *= R(); } while (p > L); return k - 1; };
    return R;
  }

  // ---------------------------------------------------------------- helpers
  function quantileSorted(s, p) {                            // numpy's default (linear) quantile
    if (!s.length) return NaN;
    const h = (s.length - 1) * p, lo = Math.floor(h), hi = Math.min(lo + 1, s.length - 1);
    return s[lo] + (h - lo) * (s[hi] - s[lo]);
  }
  function sortedCopy(a) { return Float64Array.from(a).sort(); }
  function tameBounds(a, q = 0.001) { const s = sortedCopy(a); return [quantileSorted(s, q), quantileSorted(s, 1 - q)]; }
  function tamed(a, q = 0.001) { const [lo, hi] = tameBounds(a, q); return Float64Array.from(a, (x) => Math.min(Math.max(x, lo), hi)); }
  function meanOf(a) { let s = 0; for (let i = 0; i < a.length; i++) s += a[i]; return s / a.length; }
  function stdOf(a) { const m = meanOf(a); let s = 0; for (let i = 0; i < a.length; i++) s += (a[i] - m) ** 2; return Math.sqrt(s / a.length); }
  function drawShock(R, pts) { const u = R() * (pts.length - 1), lo = Math.floor(u); return pts[lo] + (u - lo) * (pts[Math.min(lo + 1, pts.length - 1)] - pts[lo]); }

  // ---------------------------------------------------------------- short horizons (engine: shortterm._simulate)
  function simulateShort(sim, h, n, seed) {
    const hz = sim.h[String(h)];
    if (!hz) throw new Error("no forecast for " + h + " days");
    const R = makeRng(seed), g = sim.garch, pool = sim.shocks && sim.shocks.length >= 50 ? sim.shocks : null;
    const nu = g && g.nu ? g.nu : 1e6, tScale = !pool && nu < 1e5 ? Math.sqrt(nu / (nu - 2)) : 1;
    const jumps = sim.jumps || {}, lam = pool ? 0 : (jumps.lambda || 0) / 252;
    const levels = new Float64Array(h * n), vars = new Float64Array(h * n);
    const hv = new Float64Array(n).fill(g ? g.var0 : hz.var / h), cum = new Float64Array(n);
    for (let t = 0; t < h; t++) {
      for (let i = 0; i < n; i++) {
        const z = pool ? drawShock(R, pool) : nu < 1e5 ? R.t(nu) / tScale : R.normal();
        const eps = Math.sqrt(hv[i]) * z;
        let r = eps;
        if (lam > 0) { const k = R.poisson(lam); if (k > 0) r += (jumps.mu_j || 0) * k + (jumps.sigma_j || 0) * Math.sqrt(Math.max(k, 1)) * R.normal(); }
        vars[t * n + i] = hv[i];
        if (g) hv[i] = g.omega + (g.alpha + g.gamma * (eps < 0)) * eps * eps + g.beta * hv[i];
        cum[i] += r;
        levels[t * n + i] = cum[i];
      }
    }
    const sd = stdOf(tamed(levels.subarray((h - 1) * n)));
    const scale = sd > 0 ? Math.sqrt(hz.var) / sd : 1;
    for (let t = 0; t < h; t++) {
      const row = levels.subarray(t * n, (t + 1) * n), m = meanOf(row), drift = hz.mu * (t + 1) / h;
      for (let i = 0; i < n; i++) row[i] = (row[i] - m) * scale + drift;
    }
    return { kind: "short", h, n, levels, vars, scale, mu: hz.mu, variance: hz.var, q: 0 };
  }

  // ---------------------------------------------------------------- one year (engine: simulation.monte_carlo_1y)
  function simulateYear(y, n, seed, T = 252) {
    const R = makeRng(seed), sigDaily = Math.sqrt(y.var / T);
    let stay = null, mult = [1, 1], state = new Uint8Array(n);
    const rg = y.regimes;
    if (rg && rg.transition) {
      stay = [0, 1].map((k) => Math.pow(Math.min(Math.max(rg.transition[k][k], 1e-6), 1 - 1e-6), 1 / 5));
      const ss = rg.stationary_stress == null ? 0.2 : rg.stationary_stress;
      const meanVar = (1 - ss) * rg.sigma[0] ** 2 + ss * rg.sigma[1] ** 2;
      mult = rg.sigma.map((s) => s / Math.sqrt(meanVar));
      for (let i = 0; i < n; i++) state[i] = R() < (rg.p_stress_now || 0) ? 1 : 0;
    }
    const g = y.garch, nu = g ? Math.max(g.nu || 1e6, 4) : 1e6, tScale = nu < 1e5 ? Math.sqrt(nu / (nu - 2)) : 1;
    const hv = new Float64Array(n).fill(g ? g.var0 : sigDaily ** 2), cap = 25 * sigDaily ** 2 + 1e-12;
    const jumps = y.jumps || {}, lam = (jumps.lambda || 0) / 252;
    const levels = new Float64Array(T * n), vars = new Float64Array(T * n), cum = new Float64Array(n);
    for (let t = 0; t < T; t++) {
      for (let i = 0; i < n; i++) {
        const z = nu < 1e5 ? R.t(nu) / tScale : R.normal();
        const base = Math.sqrt(hv[i]) * z, m = mult[state[i]];
        let r = base * m;
        if (lam > 0) { const k = R.poisson(lam); if (k > 0) r += (jumps.mu_j || 0) * k + (jumps.sigma_j || 0) * Math.sqrt(Math.max(k, 1)) * R.normal(); }
        vars[t * n + i] = hv[i] * m * m;
        if (g) hv[i] = Math.min(g.omega + (g.alpha + g.gamma * (base < 0)) * base * base + g.beta * hv[i], cap);
        if (stay && R() > stay[state[i]]) state[i] = 1 - state[i];
        cum[i] += r;
        levels[t * n + i] = cum[i];
      }
    }
    const fin = tamed(levels.subarray((T - 1) * n)), sd = stdOf(fin);
    const scale = sd > 0 ? Math.sqrt(y.var) / sd : 1;
    for (let t = 0; t < T; t++) {
      const row = levels.subarray(t * n, (t + 1) * n), m = meanOf(tamed(row)), drift = (y.mu - (y.q || 0)) * (t + 1) / T;
      for (let i = 0; i < n; i++) row[i] = (row[i] - m) * scale + drift;
    }
    return { kind: "year", h: T, n, levels, vars, scale, mu: y.mu, variance: y.var, q: y.q || 0 };
  }

  // ---------------------------------------------------------------- what the paths say
  // up / down: price levels as multiples of today's price (e.g. 1.1 and 0.9); cost: round-trip cost (share)
  function outcomes(res, opt = {}) {
    const { h, n, levels, vars, scale } = res;
    // counts use the raw end values (taming only steadies the quantiles: it would hide the most extreme 0.1%)
    const end = levels.subarray((h - 1) * n), s = sortedCopy(tamed(end));
    const bU = opt.up ? Math.log(opt.up) : null, bD = opt.down ? Math.log(opt.down) : null;
    const R = makeRng((opt.seed || 1) + 7919), cost = opt.cost || 0;
    let up = 0, gain = 0, endU = 0, endD = 0, endIn = 0, hitU = 0, hitD = 0, firstU = 0, firstD = 0, tie = 0;
    const mins = new Float64Array(n);
    for (let i = 0; i < n; i++) {
      const e = end[i];
      if (e > 0) up++;
      if (Math.exp(e) - 1 - cost > 0) gain++;
      if (bU !== null && e >= bU) endU++;
      if (bD !== null && e <= bD) endD++;
      if (bU !== null && bD !== null && e > bD && e < bU) endIn++;
      let x0 = 0, tu = -1, td = -1, mn = 0;
      for (let t = 0; t < h; t++) {
        const x1 = levels[t * n + i], v = vars[t * n + i] * scale * scale;
        if (x1 < mn) mn = x1;
        if (bU !== null && tu < 0 && (x1 >= bU || (v > 0 && R() < Math.exp(-2 * (bU - x0) * (bU - x1) / v)))) tu = t;
        if (bD !== null && td < 0 && (x1 <= bD || (v > 0 && R() < Math.exp(-2 * (x0 - bD) * (x1 - bD) / v)))) td = t;
        x0 = x1;
      }
      mins[i] = mn;
      if (tu >= 0) hitU++;
      if (td >= 0) hitD++;
      if (tu >= 0 && (td < 0 || tu < td)) firstU++;
      else if (td >= 0 && (tu < 0 || td < tu)) firstD++;
      else if (tu >= 0 && tu === td) tie++;
    }
    const qs = [0.01, 0.05, 0.1, 0.25, 0.5, 0.75, 0.9, 0.95, 0.99];
    const p = (k) => k / n;
    return {
      n, quantiles: Object.fromEntries(qs.map((q) => [q, Math.exp(quantileSorted(s, q))])),
      p_up: p(up), p_gain_after_costs: p(gain), p_end_above: bU === null ? null : p(endU), p_end_below: bD === null ? null : p(endD),
      p_end_between: bU === null || bD === null ? null : p(endIn),
      p_touch_up: bU === null ? null : p(hitU), p_touch_down: bD === null ? null : p(hitD),
      p_up_first: bU === null || bD === null ? null : p(firstU + tie / 2), p_down_first: bU === null || bD === null ? null : p(firstD + tie / 2),
      median_worst_drop: Math.expm1(quantileSorted(sortedCopy(mins), 0.5)),
      worst_drop_1_in_20: Math.expm1(quantileSorted(sortedCopy(mins), 0.05)),
      se: (pp) => Math.sqrt(Math.max(pp * (1 - pp), 0) / n),
    };
  }

  // the path of each percentile through time (for the bands), and a few individual paths to draw
  function bands(res, qs = [0.05, 0.25, 0.5, 0.75, 0.95]) {
    const { h, n, levels } = res, out = qs.map(() => new Float64Array(h));
    for (let t = 0; t < h; t++) {
      const s = sortedCopy(tamed(levels.subarray(t * n, (t + 1) * n)));
      qs.forEach((q, k) => { out[k][t] = Math.exp(quantileSorted(s, q)); });
    }
    return { qs, values: out };
  }
  function samplePaths(res, k = 50) {
    const { h, n, levels } = res, step = Math.max(1, Math.floor(n / k)), out = [];
    for (let i = 0; i < n && out.length < k; i += step) {
      const p = new Float64Array(h);
      for (let t = 0; t < h; t++) p[t] = Math.exp(levels[t * n + i]);
      out.push(p);
    }
    return out;
  }

  const api = { makeRng, hashSeed, quantileSorted, tamed, simulateShort, simulateYear, outcomes, bands, samplePaths };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.SIMCORE = api;
})(typeof window !== "undefined" ? window : globalThis);
