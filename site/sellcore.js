/* "When to sell" maths for the stock page's When-to-sell card (site/sell.js). No server, no AI.

   It tries sell plans on thousands of possible futures and on the stock's real past, and counts each sale the way a
   real order fills:
   - a stop-loss or a take-profit order fills when the price touches its level during the day, and at the opening
     price when the market opens beyond the level (a gap: a stop can fill well below its level);
   - a trailing stop's level follows the highest price since you bought;
   - every sale pays this market's selling cost (half the bid-ask spread plus fees, and stamp duty in Hong Kong), and
     while you hold you collect the dividend yield.
   The futures come from three sources:
   - the site's own models (site/simcore.js): for 1 day to 1 month the short-term model (today's volatility, the
     stock's own past daily shocks, centred on the site's short-term forecast), for 3 months to a year the 1-year
     model. Each simulated day gets an opening gap and a high and a low: the gap takes this stock's measured overnight
     share of the day's variance, and the high and low are drawn from the Brownian bridge between the open and the
     close (the correction barrier-option pricing uses, so a touch during the day is counted);
   - real days: whole daily bars (gap, high, low, close) of the stock's last 5 years, drawn at random;
   - a bad stretch: whole daily bars from the stock's worst month (or year) in those 5 years, drawn at random.
   Also here: what each plan would already have done since your buy date, a backtest from every start day of the
   real history, and an accuracy check that rebuilds the tool's chances for each past day from the site's
   out-of-sample volatility forecast of that day and compares them with what really happened. Pure functions; tested
   in tests/test_sell.py. */
(function (root) {
  "use strict";
  const SC = typeof module !== "undefined" && module.exports ? require("./simcore.js") : root.SIMCORE;
  const LN = Math.log;
  const PLANS = ["now", "keep", "stop", "take", "bracket", "trail", "half"];
  // A one-day move beyond x4 or -75% is treated as a data error (for example a stock code reused by another company)
  // and never drawn as a "real day".
  const JUMP = LN(4);
  // Volatility correction. The site's volatility forecast reacts too strongly: on 250 out-of-sample days of 1,058
  // stocks, when it was 2 to 4 times a stock's usual level the real squared moves were about 0.7 of it, and in calm
  // spells they were bigger than forecast (a Mincer-Zarnowitz slope below 1). Pulling the next-day forecast towards
  // the stock's usual level, v' = v^BETA * usual^(1 - BETA), with BETA fitted on the first half of those days, made the
  // chances of touching a stop or a take-profit closer to what happened on the second half (lower Brier score for every
  // event tested, in both markets, next day and 1 week). For longer periods the correction is passed on through a
  // volatility that returns to the usual level at the stock's own GARCH persistence.
  const BETA = 0.6;

  // ---------------------------------------------------------------- real bars
  // daily bars of a prices file ({t, o, h, l, c}) relative to the previous close, as logs; close: the day's close
  function realBars(d) {
    const out = { t: [], g: [], h: [], l: [], c: [], close: [] };
    if (!d || !d.c) return out;
    for (let k = 1; k < d.c.length; k++) {
      const p = d.c[k - 1], c = d.c[k];
      if (!(p > 0) || !(c > 0)) continue;
      const o = d.o && d.o[k] > 0 ? d.o[k] : c;
      const h = Math.max(d.h && d.h[k] > 0 ? d.h[k] : c, o, c), l = Math.min(d.l && d.l[k] > 0 ? d.l[k] : c, o, c);
      out.t.push(d.t[k]); out.g.push(LN(o / p)); out.h.push(LN(h / p)); out.l.push(LN(l / p)); out.c.push(LN(c / p));
      out.close.push(c);
    }
    return out;
  }
  // absolute bars, oldest first: the weekly part (older history) then the daily part
  function absBars(P) {
    const out = [];
    const add = (b, weekly) => {
      if (!b || !b.c) return;
      for (let k = 0; k < b.c.length; k++) {
        const c = b.c[k];
        if (!(c > 0)) continue;
        const o = b.o && b.o[k] > 0 ? b.o[k] : c;
        out.push({ t: b.t[k], o, h: Math.max(b.h && b.h[k] > 0 ? b.h[k] : c, o, c), l: Math.min(b.l && b.l[k] > 0 ? b.l[k] : c, o, c), c, weekly });
      }
    };
    add(P && P.w, true); add(P && P.d, false);
    return out;
  }
  // the stretch of `len` real days with the biggest fall (from the close before its first day to its last close)
  function worstStretch(rel, len) {
    const n = rel.c.length;
    if (!(len >= 1) || n < len) return null;
    const c = (k) => (Math.abs(rel.c[k]) > JUMP ? 0 : rel.c[k]);     // data errors count as no move
    let s = 0;
    for (let k = 0; k < len; k++) s += c(k);
    let best = s, at = 0;
    for (let k = len; k < n; k++) { s += c(k) - c(k - len); if (s < best) { best = s; at = k - len + 1; } }
    return { from: at, to: at + len, ret: Math.expm1(best), t0: rel.t[at], t1: rel.t[at + len - 1] };
  }

  // ---------------------------------------------------------------- futures as daily bars
  // bars: {n, T, o, h, l, c}, each Float64Array(n * T) laid out [day * n + path], logs relative to today's price
  function newBars(n, T) {
    return { n, T, o: new Float64Array(n * T), h: new Float64Array(n * T), l: new Float64Array(n * T), c: new Float64Array(n * T) };
  }
  // the simulator's closes (SIMCORE result) with an opening gap and the day's high and low
  function barsFromModel(res, share, seed) {
    const T = res.h, n = res.n, lv = res.levels, vr = res.vars, sc2 = (res.scale || 1) ** 2;
    const s = Math.min(Math.max(isFinite(share) ? share : 0.35, 0), 0.95);
    const R = SC.makeRng(((seed >>> 0) + 104729) >>> 0), B = newBars(n, T);
    for (let i = 0; i < n; i++) {
      let x0 = 0;
      for (let t = 0; t < T; t++) {
        const j = t * n + i, x1 = lv[j], v = Math.max((vr ? vr[j] : 0) * sc2, 1e-12);
        // overnight gap and day move: independent, the gap carrying share s of the day's variance; given the day's
        // total, the gap is normal with mean s * total and variance s (1 - s) v
        const o = x0 + s * (x1 - x0) + Math.sqrt(s * (1 - s) * v) * R.normal();
        const w = (1 - s) * v, d2 = (x1 - o) * (x1 - o);
        B.o[j] = o; B.c[j] = x1;
        // highest and lowest point of a Brownian bridge from o to x1 with variance w (inverse of its known law)
        B.h[j] = 0.5 * (o + x1 + Math.sqrt(d2 - 2 * w * LN(R())));
        B.l[j] = 0.5 * (o + x1 - Math.sqrt(d2 - 2 * w * LN(R())));
        x0 = x1;
      }
    }
    return B;
  }
  // whole real days drawn at random (from the rel days from..to-1, data errors left out)
  function barsFromReal(rel, n, T, seed, from, to) {
    const a = from || 0, b = to == null ? rel.c.length : to, ok = [];
    for (let k = a; k < b; k++) if (Math.abs(rel.c[k]) <= JUMP && Math.abs(rel.g[k]) <= JUMP) ok.push(k);
    const span = ok.length;
    const R = SC.makeRng(((seed >>> 0) + 7) >>> 0), B = newBars(n, T), x = new Float64Array(n);
    for (let t = 0; t < T; t++) {
      for (let i = 0; i < n; i++) {
        const k = ok[Math.floor(R() * span)], j = t * n + i, x0 = x[i];
        B.o[j] = x0 + rel.g[k]; B.h[j] = x0 + rel.h[k]; B.l[j] = x0 + rel.l[k]; B.c[j] = x[i] = x0 + rel.c[k];
      }
    }
    return B;
  }
  // every start day of the real history (enter at a day's close), with the H real days that followed
  function barsFromHistory(rel, H, step) {
    const N = rel.c.length, st = [], every = step || 1;
    for (let s = 0; s + H < N; s += every) st.push(s);
    const n = st.length, B = newBars(n, H);
    for (let i = 0; i < n; i++) {
      let x = 0;
      for (let t = 0; t < H; t++) {
        const k = st[i] + 1 + t, j = t * n + i;
        B.o[j] = x + rel.g[k]; B.h[j] = x + rel.h[k]; B.l[j] = x + rel.l[k]; B.c[j] = x = x + rel.c[k];
      }
    }
    B.starts = st;
    return B;
  }

  // ---------------------------------------------------------------- the sell plans
  // opt: S0 price now; shares; ref the price the % levels are measured from; stop, take, trail as shares of a price
  // (0.08 = 8%; 0 = no such order); peak0 highest price since you bought (trailing stop); cost selling cost (share of
  // the sale); divDaily dividend per day held (share of the price); paid price paid per share; limit loss limit
  // (share); raw: also return every path's result
  function runPlans(B, H, opt) {
    const n = B.n, S0 = opt.S0, sh = opt.shares > 0 ? opt.shares : 0, cost = opt.cost || 0, dv = opt.divDaily || 0;
    const ref = opt.ref > 0 ? opt.ref : S0;
    const bS = opt.stop > 0 && opt.stop < 1 ? LN(ref * (1 - opt.stop) / S0) : -Infinity;
    const bT = opt.take > 0 ? LN(ref * (1 + opt.take) / S0) : Infinity;
    const trK = opt.trail > 0 && opt.trail < 1 ? LN(1 - opt.trail) : -Infinity;
    const pk0 = LN(Math.max(opt.peak0 > 0 ? opt.peak0 : S0, S0) / S0);
    const paidV = sh * (opt.paid > 0 ? opt.paid : S0), lim = opt.limit > 0 ? opt.limit : null;
    const cash = (x) => S0 * Math.exp(x) * (1 - cost);
    const val = {}, sold = {}, now = {}, early = {}, firstX = {};
    for (const p of PLANS) { val[p] = new Float64Array(n); sold[p] = new Uint8Array(n); now[p] = new Uint8Array(n); early[p] = new Uint8Array(n); firstX[p] = new Float64Array(n); }
    const endX = new Float64Array(n), dip = new Float64Array(n), div = new Float64Array(H + 1);
    const at = (arr, t, i) => arr[t * n + i];

    for (let i = 0; i < n; i++) {
      const xe = at(B.c, H - 1, i);
      endX[i] = xe;
      // dividends collected per share while holding through the close of day t (cumulative; div[0] = 0)
      let mn = 0;
      for (let t = 0; t < H; t++) { const c = at(B.c, t, i); div[t + 1] = div[t] + dv * S0 * Math.exp(c); const l = at(B.l, t, i); if (l < mn) mn = l; }
      dip[i] = mn;
      const record = (p, value, x, day) => { val[p][i] = value; if (day >= 0) { sold[p][i] = 1; now[p][i] = day === 0 ? 1 : 0; firstX[p][i] = x; early[p][i] = xe > x ? 1 : 0; } };
      const keepValue = sh * (cash(xe) + div[H]);

      // sell now; keep until the end of the period (sold at the last close)
      record("now", sh * cash(0), 0, 0);
      val.keep[i] = keepValue;

      // a single resting order: day 0 is today (already past the level: sells at today's price)
      const single = (p, below, above) => {
        if (0 <= below) return record(p, sh * cash(0), 0, 0);
        if (0 >= above) return record(p, sh * cash(0), 0, 0);
        for (let t = 0; t < H; t++) {
          const o = at(B.o, t, i);
          let x = null;
          if (o <= below || o >= above) x = o;                         // the market opens past the level
          else {
            const hitD = at(B.l, t, i) <= below, hitU = at(B.h, t, i) >= above;
            if (hitD && hitU) x = o - below <= above - o ? below : above; // both in one day: the nearer one first
            else if (hitD) x = below;
            else if (hitU) x = above;
          }
          if (x !== null) return record(p, sh * (cash(x) + div[t]), x, t + 1);
        }
        val[p][i] = keepValue;
      };
      single("stop", bS, Infinity);
      single("take", -Infinity, bT);
      single("bracket", bS, bT);

      // trailing stop: its level follows the highest price since you bought (up to the day before, and the open)
      const trailFrom = (t0, pk, qty) => {           // returns [cash for qty shares, day sold or -1, log price]
        for (let t = t0; t < H; t++) {
          const o = at(B.o, t, i);
          if (o <= pk + trK) return [qty * (cash(o) + div[t]), t + 1, o];
          const lvl = Math.max(pk, o) + trK;
          if (at(B.l, t, i) <= lvl) return [qty * (cash(lvl) + div[t]), t + 1, lvl];
          pk = Math.max(pk, at(B.h, t, i));
        }
        return [qty * (cash(xe) + div[H]), -1, null];
      };
      if (0 <= pk0 + trK) record("trail", sh * cash(0), 0, 0);
      else { const [v, d, x] = trailFrom(0, pk0, sh); if (d > 0) record("trail", v, x, d); else val.trail[i] = v; }

      // half at the take-profit level, the other half then on the trailing stop (from the next day)
      {
        const half = sh / 2;
        let k1 = -1, x1 = null, pk = pk0;
        if (0 >= bT) { k1 = 0; x1 = 0; }
        else {
          for (let t = 0; t < H; t++) {
            const o = at(B.o, t, i);
            if (o >= bT) { k1 = t + 1; x1 = o; }
            else if (at(B.h, t, i) >= bT) { k1 = t + 1; x1 = bT; }
            if (k1 > 0) { pk = Math.max(pk, at(B.h, t, i)); break; }
            pk = Math.max(pk, at(B.h, t, i));
          }
        }
        if (k1 < 0) val.half[i] = keepValue;
        else {
          const first = half * (cash(x1) + (k1 > 0 ? div[k1 - 1] : 0));
          let rest;
          if (k1 === 0 && 0 <= pk0 + trK) rest = half * cash(0);
          else rest = trailFrom(k1, Math.max(pk, x1), half)[0];
          record("half", first + rest, x1, k1);
        }
      }
    }

    // ------------------------------------------------------------ what the paths say
    const share = (a) => { let k = 0; for (let i = 0; i < n; i++) k += a[i]; return k / n; };
    const plans = {};
    for (const p of PLANS) {
      const s = Float64Array.from(val[p]).sort();
      let m = 0, below = 0, over = 0;
      for (let i = 0; i < n; i++) { m += val[p][i]; if (val[p][i] < paidV) below++; if (lim !== null && val[p][i] < paidV * (1 - lim)) over++; }
      plans[p] = { sold: share(sold[p]), now: share(now[p]), early: share(early[p]), mean: m / n,
                   median: SC.quantileSorted(s, 0.5), p5: SC.quantileSorted(s, 0.05), p95: SC.quantileSorted(s, 0.95),
                   below_paid: below / n, over_limit: lim === null ? null : over / n };
    }
    // the price at the end and the deepest dip on the way (for the "keep" plan)
    let up = 0, endBelowPaid = 0;
    const pp = opt.paid > 0 ? opt.paid : S0;
    for (let i = 0; i < n; i++) { if (endX[i] > 0) up++; if (S0 * Math.exp(endX[i]) < pp) endBelowPaid++; }
    const ds = Float64Array.from(dip).sort();
    const out = { H, n, plans, p_up: up / n, p_end_below_paid: endBelowPaid / n,
                  dip_median: Math.expm1(SC.quantileSorted(ds, 0.5)), dip_1_in_20: Math.expm1(SC.quantileSorted(ds, 0.05)),
                  levels: { stop: isFinite(bS) ? S0 * Math.exp(bS) : null, take: isFinite(bT) ? S0 * Math.exp(bT) : null,
                            trail: isFinite(trK) ? S0 * Math.exp(pk0 + trK) : null } };
    if (opt.raw) out.raw = Object.fromEntries(PLANS.map((p) => [p, Array.from(val[p])]));
    return out;
  }

  // ---------------------------------------------------------------- what already happened since the buy date
  // bars: absolute bars (absBars); buyDay: day number of the purchase; checks from the first bar after it
  function replay(bars, buyDay, opt) {
    const paid = opt.paid, ref = opt.ref > 0 ? opt.ref : paid;
    const sL = opt.stop > 0 && opt.stop < 1 ? ref * (1 - opt.stop) : -Infinity, tL = opt.take > 0 ? ref * (1 + opt.take) : Infinity;
    const tr = opt.trail > 0 && opt.trail < 1 ? 1 - opt.trail : 0, lim = opt.limit > 0 ? paid * (1 - opt.limit) : -Infinity;
    const after = bars.filter((b) => b.t > buyDay);
    if (!after.length) return null;
    const fill = (b, lvl, down) => (down ? (b.o <= lvl ? b.o : lvl) : (b.o >= lvl ? b.o : lvl));
    const out = { from: after[0].t, weekly: after.some((b) => b.weekly), bars: after.length, stop: null, take: null, bracket: null, trail: null,
                  half: null, limit: null, peak: paid, peak_day: null, low: Infinity, low_day: null, last: after[after.length - 1].c };
    let pk = paid, halfDone = false, pkHalf = null;
    for (const b of after) {
      if (!out.stop && b.l <= sL) out.stop = { t: b.t, price: fill(b, sL, true) };
      if (!out.take && b.h >= tL) out.take = { t: b.t, price: fill(b, tL, false) };
      if (!out.bracket) {
        const hS = b.l <= sL, hT = b.h >= tL;
        if (b.o <= sL) out.bracket = { t: b.t, price: b.o, which: "stop" };
        else if (b.o >= tL) out.bracket = { t: b.t, price: b.o, which: "take" };
        else if (hS && hT) out.bracket = b.o - sL <= tL - b.o ? { t: b.t, price: sL, which: "stop" } : { t: b.t, price: tL, which: "take" };
        else if (hS) out.bracket = { t: b.t, price: sL, which: "stop" };
        else if (hT) out.bracket = { t: b.t, price: tL, which: "take" };
      }
      if (!out.trail && tr > 0) {
        if (b.o <= pk * tr) out.trail = { t: b.t, price: b.o };
        else { const lvl = Math.max(pk, b.o) * tr; if (b.l <= lvl) out.trail = { t: b.t, price: lvl }; }
      }
      // half at the take-profit level, the rest on the trailing stop from the next bar
      if (!out.half) {
        if (!halfDone) { if (b.h >= tL) { halfDone = { t: b.t, price: fill(b, tL, false) }; pkHalf = Math.max(pk, b.h); } }
        else if (tr > 0) {
          if (b.o <= pkHalf * tr) out.half = { t: halfDone.t, price: halfDone.price, t2: b.t, price2: b.o };
          else { const lvl = Math.max(pkHalf, b.o) * tr; if (b.l <= lvl) out.half = { t: halfDone.t, price: halfDone.price, t2: b.t, price2: lvl }; }
          pkHalf = Math.max(pkHalf, b.h);
        }
      }
      if (!out.limit && b.c <= lim) out.limit = { t: b.t, close: b.c };
      if (b.h > out.peak) { out.peak = b.h; out.peak_day = b.t; }
      if (b.l < out.low) { out.low = b.l; out.low_day = b.t; }
      pk = Math.max(pk, b.h);
    }
    if (!out.half && halfDone) out.half = { t: halfDone.t, price: halfDone.price, t2: null, price2: null };
    out.half_open = !!halfDone && (!out.half || out.half.t2 === null);
    return out;
  }

  // ---------------------------------------------------------------- volatility correction
  // the stock's usual daily variance on day `end` (rel index): mean squared daily move of the 250 days up to and
  // including it, its wildest 1% and data errors left out; null with fewer than 120 days
  function usualVar(rel, end) {
    const a = [];
    for (let k = Math.max(0, end - 249); k <= end; k++) { const c = rel.c[k]; if (Math.abs(c) <= JUMP) a.push(c * c); }
    if (a.length < 120) return null;
    a.sort((x, y) => x - y);
    const n = Math.floor(a.length * 0.99);
    let s = 0;
    for (let i = 0; i < n; i++) s += a[i];
    return s / n;
  }
  // H days of variance that start at v1 a day and return to the usual level a at persistence rho
  function pathVar(v1, a, H, rho) { return H * a + (v1 - a) * (rho >= 1 ? H : (1 - Math.pow(rho, H)) / (1 - rho)); }
  function persistence(g) { return g ? Math.min(Math.max((g.alpha || 0) + (g.gamma || 0) / 2 + (g.beta || 0), 0.8), 0.995) : 0.97; }
  // the corrected H-day variance: vH (the site's forecast for H days) times the change the correction makes to a
  // path that starts at the next-day forecast v1; also the corrected next-day variance (for the paths' shape)
  // (the corrected next-day variance stays within 1/16 and 16 times the usual level, i.e. a typical move within a
  // quarter and 4 times the usual one: forecasts far outside that came from data errors in the tests)
  function corrected(vH, v1, a, H, rho, beta) {
    const b = beta == null ? BETA : beta;
    if (!(a > 0) || !(v1 > 0) || !(vH > 0) || b === 1) return { vH, v1 };
    const v1c = Math.min(Math.max(Math.pow(v1, b) * Math.pow(a, 1 - b), a / 16), 16 * a);
    return { vH: vH * pathVar(v1c, a, H, rho) / pathVar(v1, a, H, rho), v1: v1c };
  }

  // ---------------------------------------------------------------- accuracy check on the real past
  // For every past day with the site's out-of-sample volatility forecast (the combined forecast made the day before by
  // models fitted only on earlier days; exported nightly as short_term.sim.oos): rebuild the chances the way the tool
  // makes them today (the same simulator, rescaled to that day's forecast, the same opening gaps and Brownian-bridge
  // highs and lows) of touching the stop and the take-profit within H days and of ending higher, then look at what
  // the real bars did. opt: H, stop, take (shares, measured from each day's close), oos {t, v}, sim {garch, shocks,
  // jumps} (the shape of the paths), mu (expected log return over H days), share, m paths per day, seed
  function accuracy(rel, opt) {
    const H = opt.H, m = opt.m || 200, oos = opt.oos, sim = opt.sim || {}, N = rel.c.length;
    if (!oos || !oos.t || !oos.v || !(H >= 1)) return null;
    const vAt = new Map();
    oos.t.forEach((t, k) => vAt.set(t, oos.v[k]));
    const s = Math.min(Math.max(isFinite(opt.share) ? opt.share : 0.35, 0), 0.95);
    const bS = opt.stop > 0 && opt.stop < 1 ? LN(1 - opt.stop) : -Infinity, bT = opt.take > 0 ? LN(1 + opt.take) : Infinity;
    const rows = [], when = [];
    const rho = persistence(sim.garch), beta = opt.beta == null ? BETA : opt.beta;
    for (let st = 0; st + H < N; st++) {
      const v = vAt.get(rel.t[st + 1]);                  // the forecast for the day after the entry, made at its close
      if (!(v > 0)) continue;
      // the site's H-day forecast is not stored for past days: a path from the next-day forecast that returns to the
      // usual level at the stock's persistence stands in for it; then the same correction as the tool
      const a = usualVar(rel, st);
      const c = a ? corrected(pathVar(v, a, H, rho), v, a, H, rho, beta) : { vH: v * H, v1: v };
      const seed = ((opt.seed || 1) + Math.imul(st + 1, 7919)) >>> 0;
      const day = { garch: sim.garch ? Object.assign({}, sim.garch, { var0: c.v1 }) : null, shocks: sim.shocks, jumps: sim.jumps || {},
                    h: { [String(H)]: { mu: opt.mu || 0, var: c.vH } } };
      const B = barsFromModel(SC.simulateShort(day, H, m, seed), s, seed);
      let cS = 0, cT = 0, cU = 0;
      for (let i = 0; i < m; i++) {
        let hS = false, hT = false;
        for (let t = 0; t < H; t++) { const j = t * m + i; if (B.l[j] <= bS) hS = true; if (B.h[j] >= bT) hT = true; }
        if (hS) cS++;
        if (hT) cT++;
        if (B.c[(H - 1) * m + i] > 0) cU++;
      }
      let x = 0, rS = false, rT = false;
      for (let t = 0; t < H; t++) {
        const k = st + 1 + t;
        if (x + rel.l[k] <= bS) rS = true;
        if (x + rel.h[k] >= bT) rT = true;
        x += rel.c[k];
      }
      rows.push([cS / m, rS ? 1 : 0, cT / m, rT ? 1 : 0, cU / m, x > 0 ? 1 : 0]);
      when.push(rel.t[st]);
    }
    if (rows.length < 30) return null;
    const event = (a, b) => {
      let sp = 0, so = 0, brier = 0, brier0 = 0;
      const n = rows.length;
      for (const r of rows) { sp += r[a]; so += r[b]; }
      const base = so / n;
      for (const r of rows) { brier += (r[a] - r[b]) ** 2; brier0 += (base - r[b]) ** 2; }
      const bins = Array.from({ length: 10 }, () => ({ n: 0, said: 0, happened: 0 }));
      for (const r of rows) { const k = Math.min(9, Math.floor(r[a] * 10)); bins[k].n++; bins[k].said += r[a]; bins[k].happened += r[b]; }
      return { said: sp / n, happened: base, brier: brier / n, brier_base: brier0 / n,
               bins: bins.map((q, k) => ({ lo: k / 10, hi: (k + 1) / 10, n: q.n, said: q.n ? q.said / q.n : null, happened: q.n ? q.happened / q.n : null })) };
    };
    return { days: rows.length, from: when[0], to: when[when.length - 1], H, m, beta,
             stop: isFinite(bS) ? event(0, 1) : null, take: isFinite(bT) ? event(2, 3) : null, up: event(4, 5) };
  }

  // Did the site's own model keep its two promises on the days it was tested on: 80% of the ends inside its range, and 5% below its
  // bad-case price? x: short_term.range_check[days]; each has the nightly run's Kupiec test (a result this far off by chance alone in
  // fewer than 1 of 20 cases = not kept). With fewer than 100 tests, less than 5 bad cases are expected: twice as many could still be
  // chance, so "kept" is not claimed. Returns { off: [names], few (bad cases), fewRange (ends outside the range), seen, due }
  function promises(x) {
    if (!x || !(x.n > 0) || typeof x.pass !== "boolean") return null;
    const b = x.breach_05_rate, known = typeof b === "number" && isFinite(b), k = known ? Math.round(b * x.n) : null, off = [];
    const ll = (p) => (x.n - k) * LN(1 - Math.min(Math.max(p, 1e-12), 1 - 1e-12)) + k * LN(Math.min(Math.max(p, 1e-12), 1 - 1e-12));
    const miss = known && (typeof x.kupiec_05_pvalue === "number" ? x.kupiec_05_pvalue <= 0.05 : -2 * (ll(0.05) - ll(k / x.n)) > 3.8415), few = x.n * 0.05 < 5;
    if (!x.pass) off.push(x.inside_rate < 0.8 ? "narrow" : "wide");
    if (miss && b > 0.05) off.push("often");
    if (miss && b < 0.05 && !few) off.push("rarely");
    return { off, few: few || !known, fewRange: x.n * 0.2 < 5, seen: k, due: 0.05 * x.n };
  }

  // ---------------------------------------------------------------- small helpers for the page
  // the price levels a plan uses, as prices
  function levels(opt) {
    const ref = opt.ref > 0 ? opt.ref : opt.S0, pk = Math.max(opt.peak0 > 0 ? opt.peak0 : opt.S0, opt.S0);
    return { stop: opt.stop > 0 && opt.stop < 1 ? ref * (1 - opt.stop) : null, take: opt.take > 0 ? ref * (1 + opt.take) : null,
             trail: opt.trail > 0 && opt.trail < 1 ? pk * (1 - opt.trail) : null, peak: pk };
  }
  // the share of a market's selling cost: half the spread plus the fees of one side (they include stamp duty)
  function sellCost(st) {
    if (!st) return 0;
    const spread = isFinite(st.spread) ? st.spread : 0, fees = isFinite(st.fees_per_side) ? st.fees_per_side : 0;
    if (spread || fees) return spread / 2 + fees;
    return isFinite(st.round_trip_cost) ? st.round_trip_cost / 2 : 0;
  }
  // trading days (Monday to Friday) from day number a (exclusive) to b (inclusive); days are counted from 1970-01-01
  function weekdaysBetween(a, b) {
    let k = 0;
    for (let d = a + 1; d <= b; d++) { const wd = (d + 4) % 7; if (wd !== 0 && wd !== 6) k++; }
    return k;
  }

  const api = { PLANS, BETA, JUMP, realBars, absBars, worstStretch, newBars, barsFromModel, barsFromReal, barsFromHistory, runPlans,
                replay, accuracy, promises, usualVar, pathVar, persistence, corrected, levels, sellCost, weekdaysBetween };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.SELLCORE = api;
})(typeof window !== "undefined" ? window : globalThis);
