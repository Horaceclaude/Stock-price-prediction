/* Technical indicators for the price chart, with the standard textbook definitions (the same as StockCharts, TA-Lib
   and most charting platforms). Pure functions: arrays in, arrays out (null where a value is not defined yet), so they
   can be tested outside the browser (tests/js/indicators.test.js).
     SMA(n)        simple average of the last n values
     EMA(n)        alpha = 2/(n+1), started with the SMA of the first n values
     Bollinger     SMA(20) +/- 2 standard deviations of the last 20 closes (population standard deviation)
     RSI(14)       Wilder (1978): average gain / average loss, first averages simple, then Wilder smoothing
     MACD          EMA(12) - EMA(26); signal = EMA(9) of MACD; histogram = MACD - signal
     ATR(14)       Wilder's average of the true range
     VWAP          sum of typical price x volume / sum of volume, restarted every trading session
     Stochastic    slow stochastic (Lane): %K = SMA(3) of 100 (close - lowest low 14) / (highest high 14 - lowest low 14),
                   %D = SMA(3) of %K; undefined while the 14-bar range is zero
     OBV           on-balance volume (Granville): add the volume on an up close, subtract it on a down close
     CMF(20)       Chaikin Money Flow: sum over 20 bars of volume x ((close - low) - (high - close)) / (high - low), divided by
                   the sum of the volume; a bar whose high equals its low counts 0; between -1 and +1
     Heikin Ashi   close = (O+H+L+C)/4, open = average of the previous Heikin Ashi open and close (first: (O+C)/2),
                   high / low = the extremes of high / low and the Heikin Ashi open and close */
(function (root) {
  "use strict";
  const isNum = (x) => typeof x === "number" && isFinite(x);

  function sma(xs, n) {
    const out = new Array(xs.length).fill(null);
    let sum = 0, cnt = 0;
    for (let i = 0; i < xs.length; i++) {
      sum += xs[i]; cnt++;
      if (cnt > n) { sum -= xs[i - n]; cnt--; }
      if (cnt === n) out[i] = sum / n;
    }
    return out;
  }

  // EMA over the defined part of xs (leading nulls are skipped), seeded with the SMA of its first n values
  function ema(xs, n) {
    const out = new Array(xs.length).fill(null);
    const a = 2 / (n + 1);
    let start = xs.findIndex(isNum);
    if (start < 0 || xs.length - start < n) return out;
    let prev = 0;
    for (let i = start; i < start + n; i++) prev += xs[i];
    prev /= n;
    out[start + n - 1] = prev;
    for (let i = start + n; i < xs.length; i++) {
      prev = a * xs[i] + (1 - a) * prev;
      out[i] = prev;
    }
    return out;
  }

  function bollinger(xs, n = 20, k = 2) {
    const mid = sma(xs, n), up = new Array(xs.length).fill(null), lo = new Array(xs.length).fill(null);
    for (let i = n - 1; i < xs.length; i++) {
      let ss = 0;
      for (let j = i - n + 1; j <= i; j++) ss += (xs[j] - mid[i]) ** 2;
      const sd = Math.sqrt(ss / n);
      up[i] = mid[i] + k * sd; lo[i] = mid[i] - k * sd;
    }
    return { mid, up, lo };
  }

  // without a single rise or fall RSI is 0 ÷ 0: no value (null), never 100
  function rsi(xs, n = 14) {
    const at = (g, l) => (l > 0 ? 100 - 100 / (1 + g / l) : g > 0 ? 100 : null);
    const out = new Array(xs.length).fill(null);
    if (xs.length <= n) return out;
    let g = 0, l = 0;
    for (let i = 1; i <= n; i++) { const d = xs[i] - xs[i - 1]; if (d > 0) g += d; else l -= d; }
    g /= n; l /= n;
    out[n] = at(g, l);
    for (let i = n + 1; i < xs.length; i++) {
      const d = xs[i] - xs[i - 1];
      g = (g * (n - 1) + Math.max(d, 0)) / n;
      l = (l * (n - 1) + Math.max(-d, 0)) / n;
      out[i] = at(g, l);
    }
    return out;
  }

  function macd(xs, fast = 12, slow = 26, sig = 9) {
    const ef = ema(xs, fast), es = ema(xs, slow);
    const line = xs.map((_, i) => (isNum(ef[i]) && isNum(es[i]) ? ef[i] - es[i] : null));
    const signal = ema(line, sig);
    const hist = line.map((v, i) => (isNum(v) && isNum(signal[i]) ? v - signal[i] : null));
    return { line, signal, hist };
  }

  function atr(h, l, c, n = 14) {
    const tr = c.map((_, i) => (i === 0 ? h[0] - l[0] : Math.max(h[i] - l[i], Math.abs(h[i] - c[i - 1]), Math.abs(l[i] - c[i - 1]))));
    const out = new Array(c.length).fill(null);
    if (c.length < n) return out;
    let a = 0;
    for (let i = 0; i < n; i++) a += tr[i];
    a /= n; out[n - 1] = a;
    for (let i = n; i < c.length; i++) { a = (a * (n - 1) + tr[i]) / n; out[i] = a; }
    return out;
  }

  // session = a key per bar (e.g. the local date); VWAP restarts when it changes. A bar whose volume isn't known (null) ends it for that
  // session: an average "by volume" without the volumes would only be the bar's own price. A bar in which nobody traded has volume 0
  function vwap(h, l, c, v, session) {
    const out = new Array(c.length).fill(null);
    let pv = 0, vv = 0, cur = null, known = true;
    for (let i = 0; i < c.length; i++) {
      if (session[i] !== cur) { pv = 0; vv = 0; known = true; cur = session[i]; }
      if (v[i] === null || v[i] === undefined) known = false;
      if (!known) continue;
      pv += (h[i] + l[i] + c[i]) / 3 * v[i]; vv += v[i];
      if (vv > 0) out[i] = pv / vv;
    }
    return out;
  }

  // SMA that is defined only where all n values are defined
  function smaDefined(xs, n) {
    const out = new Array(xs.length).fill(null);
    for (let i = n - 1; i < xs.length; i++) {
      let s = 0, ok = true;
      for (let j = i - n + 1; j <= i; j++) { if (!isNum(xs[j])) { ok = false; break; } s += xs[j]; }
      if (ok) out[i] = s / n;
    }
    return out;
  }

  function stochastic(h, l, c, n = 14, kSmooth = 3, dSmooth = 3) {
    const raw = new Array(c.length).fill(null);
    for (let i = n - 1; i < c.length; i++) {
      let hh = -Infinity, ll = Infinity;
      for (let j = i - n + 1; j <= i; j++) { if (h[j] > hh) hh = h[j]; if (l[j] < ll) ll = l[j]; }
      raw[i] = hh > ll ? (100 * (c[i] - ll)) / (hh - ll) : null;
    }
    const k = smaDefined(raw, kSmooth);
    return { k, d: smaDefined(k, dSmooth) };
  }

  // only bars with a known volume count; no value for a bar without one, or with fewer than three quarters of the window known
  function cmf(h, l, c, v, n = 20) {
    const out = new Array(c.length).fill(null);
    const mv = c.map((_, i) => (h[i] > l[i] && isNum(v[i]) ? ((2 * c[i] - l[i] - h[i]) / (h[i] - l[i])) * v[i] : 0));
    for (let i = n - 1; i < c.length; i++) {
      let a = 0, b = 0, m = 0;
      for (let j = i - n + 1; j <= i; j++) if (isNum(v[j])) { a += mv[j]; b += v[j]; m++; }
      if (isNum(v[i]) && 4 * m >= 3 * n && b > 0) out[i] = a / b;
    }
    return out;
  }

  // a price move with an unknown volume: no value on that bar, and the total goes on from the bar before
  function obv(c, v) {
    const out = new Array(c.length).fill(null);
    if (!c.length) return out;
    let s = 0;
    out[0] = 0;
    for (let i = 1; i < c.length; i++) {
      if (c[i] === c[i - 1]) { out[i] = s; continue; }
      if (!isNum(v[i])) continue;
      out[i] = s += c[i] > c[i - 1] ? v[i] : -v[i];
    }
    return out;
  }

  function heikinAshi(o, h, l, c) {
    const ho = new Array(c.length), hc = new Array(c.length), hh = new Array(c.length), hl = new Array(c.length);
    for (let i = 0; i < c.length; i++) {
      hc[i] = (o[i] + h[i] + l[i] + c[i]) / 4;
      ho[i] = i === 0 ? (o[0] + c[0]) / 2 : (ho[i - 1] + hc[i - 1]) / 2;
      hh[i] = Math.max(h[i], ho[i], hc[i]);
      hl[i] = Math.min(l[i], ho[i], hc[i]);
    }
    return { o: ho, h: hh, l: hl, c: hc };
  }

  const api = { sma, ema, bollinger, rsi, macd, atr, vwap, stochastic, obv, cmf, heikinAshi };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.IND = api;
})(typeof window !== "undefined" ? window : globalThis);
