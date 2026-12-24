/* One source for numbers several cards on a stock page show, so each is worked out once and shown the same way:
   - price steps (tick sizes) and how many decimals a price needs (summary, chart, simulator, sell tool);
   - volatility: total (all price moves) for each period, the 1-year figure the summaries quote, and the stock's own
     share of it (beyond the market);
   - liquidity (daily turnover, 5-minute slots without trades, estimated spread);
   - the short-term model rank's old gate and rank words (kept for the track-record tests; no longer shown as a rating);
   - the small-sample rule for win rates (fewer than 20 results: no percentage).
   Pure functions; the tests load this file too (module.exports). */
(function (root) {
  "use strict";
  const isNum = (x) => typeof x === "number" && isFinite(x);

  // ------------------------------------------------------------------ price steps
  // Hong Kong shares and REITs after HKEX's minimum-spread reduction (phase 1, 4 Aug 2025; phase 2, 3 Aug 2026:
  // HK$0.50-10 in 0.005 steps); exchange traded products have their own finer table. US: one cent, 0.01 cent below $1.
  // The same tables as engine/equations/microstructure.py.
  const HK_TICKS = [[0.25, 0.001], [0.5, 0.005], [10, 0.005], [20, 0.01], [50, 0.02], [100, 0.05], [200, 0.1], [500, 0.2],
                    [1000, 0.5], [2000, 1], [5000, 2], [Infinity, 5]];
  const HK_ETP_TICKS = [[1, 0.001], [5, 0.002], [10, 0.005], [20, 0.01], [100, 0.02], [200, 0.05], [500, 0.1], [1000, 0.2],
                        [2000, 0.5], [Infinity, 1]];
  function tableTick(market, price, etf) {
    if (!isNum(price) || price <= 0) return market === "HK" ? 0.001 : 0.01;
    if (market !== "HK") return price < 1 ? 0.0001 : 0.01;
    for (const [up, t] of (etf ? HK_ETP_TICKS : HK_TICKS)) if (price < up) return t;
    return 5;
  }
  // the step a price is shown in, the smallest one that can be ordered. US prices of one dollar and more: whole cents (the price source also
  // sends half cents and finer, made between buyers and sellers; nobody can order at those). Elsewhere the engine's price_step, from the
  // prices of the last 40 days, never coarser than the exchange's table at today's price; without it, the table alone
  function step(r) {
    const s = r && r.price_step, t = tableTick(r && r.market, r && r.price, r && r.is_etf);
    return isNum(s) && s > 0 && !(r.market === "US" && r.price >= 1) ? Math.min(s, t) : t;
  }
  function decimalsOf(x) {
    let d = 0;
    while (d < 6 && Math.abs(x * Math.pow(10, d) - Math.round(x * Math.pow(10, d))) > 1e-9) d++;
    return d;
  }
  const decimals = (st) => Math.max(2, decimalsOf(st));           // at least cents; more when the step needs them
  const snap = (x, st) => (isNum(x) && isNum(st) && st > 0 ? +(Math.round(x / st) * st).toFixed(decimalsOf(st) + 1) : x);
  function fmt(x, dec) {
    return isNum(x) ? x.toLocaleString(undefined, { minimumFractionDigits: dec, maximumFractionDigits: dec }) : "–";
  }
  // a price of this stock, with the decimals its step needs (2.205, not 2.21 or 2.20)
  function price(r, x, opt) {
    const st = step(r), d = decimals(st);
    return fmt((opt || {}).snap ? snap(x, st) : x, d);
  }
  // a price on a list page (home, Quick trades): rows carry m (market), p (price), t ("ETF" for funds)
  const listPrice = (x, v) => price({ market: x.m, price: x.p, is_etf: x.t === "ETF", price_step: x.ps }, isNum(v) ? v : x.p);
  // a level such as a target or a stop, put on a price the market can actually trade at
  const roundToStep = (r, x, dir) => {
    const st = step(r);
    if (!isNum(x)) return x;
    const k = dir > 0 ? Math.ceil(x / st - 1e-9) : dir < 0 ? Math.floor(x / st + 1e-9) : Math.round(x / st);
    return +(k * st).toFixed(decimalsOf(st));
  };
  // more than one step apart (with room for rounding noise)
  const apart = (r, a, b) => isNum(a) && isNum(b) && Math.abs(a - b) > step(r) * 1.001;

  // ------------------------------------------------------------------ volatility
  const DAYS = { "1": 1, "3": 3, "5": 5, "10": 10, "21": 21, "63": 63, "126": 126, "252": 252, year: 252 };
  const PERIOD = { "1": "the next trading day", "3": "the next 3 trading days", "5": "the next week", "10": "the next 2 weeks",
                   "21": "the next month", "252": "the next year", year: "the next year" };
  // total volatility (all price moves) for a whole year: the figure the summaries, the bear/base/bull cases and the
  // 1-year simulator use
  function volYear(r) {
    const v = (((r || {}).forecast || {}).volatility || {}).sigma_1y;
    if (isNum(v)) return v;
    const y = ((((r || {}).short_term || {}).sim || {}).year || {}).var;
    return isNum(y) && y > 0 ? Math.sqrt(y) : null;
  }
  // total volatility forecast for one period, as a yearly rate (the Short-term outlook's typical move and the
  // simulator's default for that period come from this)
  function volFor(r, key) {
    if (key === "year" || key === "252") return volYear(r);
    const days = DAYS[key];
    const h = ((((r || {}).short_term || {}).sim || {}).h || {})[key];
    if (h && isNum(h.var) && h.var > 0 && days) return Math.sqrt(h.var * 252 / days);
    const hz = (((r || {}).short_term || {}).horizons || {})[key];
    return hz && isNum(hz.sigma) && days ? hz.sigma * Math.sqrt(252 / days) : null;
  }
  // the stock's own swings, beyond the market's (idiosyncratic), over a year: total x the square root of the
  // stock-specific share of its variance (risk split)
  function volOwn(r) {
    const s = volYear(r), sp = ((r || {}).risk_split || {}).specific;
    return isNum(s) && isNum(sp) && sp >= 0 && sp <= 1 ? s * Math.sqrt(sp) : null;
  }
  const volPeriod = (key) => PERIOD[key] || "this period";

  // ------------------------------------------------------------------ liquidity
  // the middle value; with an even count, the average of the two middle values (the textbook definition)
  function median(xs) {
    const s = xs.filter(isNum).slice().sort((a, b) => a - b), n = s.length;
    if (!n) return null;
    return n % 2 ? s[(n - 1) / 2] : (s[n / 2 - 1] + s[n / 2]) / 2;
  }
  const SESSION_BARS = { HK: 66, US: 78 };              // 5-minute slots in a regular session
  const HALF_BARS = { HK: 30, US: 42 };                 // and on a half day (Hong Kong 09:30-12:00, New York 09:30-13:00)
  const LOW_TURNOVER = { HK: 5e6, US: 1e6 };            // median daily value traded (local currency)
  // d: daily bars {c, v}; I: intraday bars {t, v, x}; returns the measures and whether trading is thin
  // the first bar of the past year (365 days up to `end`, a day number; the last bar's day without one), or -1 when the prices don't
  // reach back that far.
  // One window for the key numbers and the signals card, so both name the same 52-week high and low
  function yearFrom(t, end) {
    const last = end || t[t.length - 1]; let i = t.length;
    while (i > 0 && t[i - 1] > last - 365) i--;
    return i < t.length && t[i] <= last - 355 ? i : -1;
  }
  function liquidity(r, d, I) {
    const out = { turnover: null, empty: null, spread: (((r || {}).short_term) || {}).spread, low: false, why: [] };
    if (d && d.c && d.v) {
      const n = d.c.length, tv = [];
      for (let i = Math.max(0, n - 20); i < n; i++) if (isNum(d.c[i]) && isNum(d.v[i])) tv.push(d.c[i] * d.v[i]);
      if (tv.length >= 5) out.turnover = median(tv);
    }
    if (I && I.t && I.t.length) {
      // the last complete session: regular-session bars of the last day with bars (pre/after-hours left out)
      const day = (t) => Math.floor(t / 86400), last = day(I.t[I.t.length - 1]);
      const inSession = (t) => { const m = (t % 86400) / 60; return (r || {}).market === "HK" ? (m >= 570 && m < 720) || (m >= 780 && m < 960) : m >= 570 && m < 960; };
      let bars = 0;
      for (let i = 0; i < I.t.length; i++) if (day(I.t[i]) === last && !(I.x && I.x[i]) && inSession(I.t[i]) && (I.v[i] || 0) > 0) bars++;
      // a half day (Christmas Eve, for example) has fewer slots, so they are counted from the exchange's own hours of that day
      const C = typeof window !== "undefined" && window.CALENDAR ? window.CALENDAR : typeof require === "function" ? require("./calendar.js") : null, mk = (r || {}).market;
      const half = C && (mk === "HK" || mk === "US") && C.half(new Date(last * 86400000).toISOString().slice(0, 10), mk), slots = half ? HALF_BARS[mk] : SESSION_BARS[mk] || 78;
      if (bars > 0) out.empty = Math.max(0, Math.min(1, 1 - bars / slots));
    }
    const m = (r || {}).market, low = LOW_TURNOVER[m] || 1e6;
    if (isNum(out.turnover) && out.turnover < low) out.why.push("turnover");
    if (isNum(out.empty) && out.empty >= 0.2) out.why.push("empty");
    if (isNum(out.spread) && out.spread >= 0.005) out.why.push("spread");
    out.low = out.why.length > 0;
    return out;
  }

  // ------------------------------------------------------------------ Quick score: rank in words, and its gate
  function rankText(score) {
    if (!isNum(score)) return "";
    return score >= 50 ? `Top ${Math.max(1, 100 - Math.round(score))}% vs peers today` : `Bottom ${Math.max(1, Math.round(score))}% vs peers today`;
  }
  // net: expected return after costs for the Quick score's periods (1, 3, 5 days), with the costs the reader set.
  // The ring is muted, and a warning shown, when none of them is above zero, or when the confidence is low / the
  // uncertainty extreme.
  const GATE_TEXT = { negative: "Negative expected return after fees — not a short-term buy signal", lowconf: "Low confidence — insufficient edge" };
  function quickGate(r, net) {
    const sc = (r || {}).scorecard || {}, vals = Object.values(net || {}).filter(isNum);
    const best = vals.length ? Math.max(...vals) : null;
    const lowConf = sc.confidence === "Low" || ((sc.uncertainty || {}).level === "Extreme");
    const reasons = [];
    if (isNum(best) && best <= 0) reasons.push("negative");
    if (lowConf) reasons.push("lowconf");
    return { muted: reasons.length > 0, reason: reasons[0] || null, reasons, best, text: reasons.length ? GATE_TEXT[reasons[0]] : "",
             texts: reasons.map((k) => GATE_TEXT[k]) };
  }
  // the next day's expected gain against its typical move ("1/41": the random swing is 41 times bigger)
  function signalToNoise(r) {
    const d1 = ((((r || {}).short_term || {}).horizons) || {})["1"];
    if (!d1 || !isNum(d1.sigma) || !isNum(d1.expected_gross)) return null;
    if (d1.expected_gross <= 0) return { ratio: null, text: "1-day expected gain is zero or below before costs — the daily move is all noise" };
    const k = Math.round(d1.sigma / d1.expected_gross);
    return { ratio: k, text: `1-day signal ≈ 1/${k} of a typical daily move — mostly random noise` };
  }

  // ------------------------------------------------------------------ small samples
  const MIN_N = 20;
  // a win rate only from 20 results or more; below that the count, said plainly
  function rate(p, n, d) {
    if (!isNum(n) || n < MIN_N) return `n = ${isNum(n) ? n : 0} (insufficient sample)`;
    return isNum(p) ? (p * 100).toFixed(d == null ? 0 : d) + "%" : "–";
  }

  // the same, in both wordings, for the page (rate() stays the Pro one)
  function rateHTML(p, n, d) {
    const W = typeof window !== "undefined" && window.L ? window.L : (a) => a, k = isNum(n) ? n : 0;
    if (k < MIN_N) return W(rate(p, n, d), `only ${k} result${k === 1 ? "" : "s"} so far (too few to judge)`);
    return rate(p, n, d);
  }

  const API = { tableTick, step, decimals, decimalsOf, snap, fmt, price, listPrice, roundToStep, apart, volYear, volFor, volOwn, volPeriod,
                liquidity, yearFrom, median, rankText, quickGate, signalToNoise, rate, rateHTML, MIN_N, DAYS };
  if (typeof module !== "undefined" && module.exports) module.exports = API;
  if (root) root.METRICS = API;
})(typeof window !== "undefined" ? window : null);
