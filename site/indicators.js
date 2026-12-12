/* Technical indicators for the price chart, with the standard textbook definitions (the same as StockCharts, TA-Lib
   and most charting platforms). Pure functions: arrays in, arrays out (null where a value is not defined yet), so they
   can be tested outside the browser (tests/js/indicators.test.js).
     SMA(n)        simple average of the last n values
     EMA(n)        alpha = 2/(n+1), started with the SMA of the first n values
     Bollinger     SMA(20) +/- 2 standard deviations of the last 20 closes (population standard deviation)
     RSI(14)       Wilder (1978): average gain / average loss, first averages simple, then Wilder smoothing
     MACD          EMA(12) - EMA(26); signal = EMA(9) of MACD; histogram = MACD - signal
     ATR(14)       Wilder's average of the true range
     VWAP          sum of typical price x volume / sum of volume, restarted every trading session */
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

  function rsi(xs, n = 14) {
    const out = new Array(xs.length).fill(null);
    if (xs.length <= n) return out;
    let g = 0, l = 0;
    for (let i = 1; i <= n; i++) { const d = xs[i] - xs[i - 1]; if (d > 0) g += d; else l -= d; }
    g /= n; l /= n;
    out[n] = l === 0 ? 100 : 100 - 100 / (1 + g / l);
    for (let i = n + 1; i < xs.length; i++) {
      const d = xs[i] - xs[i - 1];
      g = (g * (n - 1) + Math.max(d, 0)) / n;
      l = (l * (n - 1) + Math.max(-d, 0)) / n;
      out[i] = l === 0 ? 100 : 100 - 100 / (1 + g / l);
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

  // session = a key per bar (e.g. the local date); VWAP restarts when it changes
  function vwap(h, l, c, v, session) {
    const out = new Array(c.length).fill(null);
    let pv = 0, vv = 0, cur = null;
    for (let i = 0; i < c.length; i++) {
      if (session[i] !== cur) { pv = 0; vv = 0; cur = session[i]; }
      const tp = (h[i] + l[i] + c[i]) / 3;
      pv += tp * (v[i] || 0); vv += v[i] || 0;
      out[i] = vv > 0 ? pv / vv : tp;
    }
    return out;
  }

  const api = { sma, ema, bollinger, rsi, macd, atr, vwap };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.IND = api;
})(typeof window !== "undefined" ? window : globalThis);
