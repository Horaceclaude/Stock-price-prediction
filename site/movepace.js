/* How fast does a name rise, how fast does it drop, and how likely is a sudden move of 3% or more in one day?

   Two different things, never mixed:
     measured  what its closing prices did over the last 20, 60 and 250 trading days. U: the average change of the rising days, D: the average
               size of the falling days, p and q: the shares of rising and falling days. Exactly: average day = p·U − q·D (proof in gauge())
     expected  for the next 5 trading days: U, D, and the chances of at least one sudden drop and of at least one sudden rise (a close 3% or
               more below, above the close before). Four formulas with the same few signs, fitted on every day since 2016
               (scripts/research/drops.py, weights in scripts/quick_stats.json "pace"); what they said and what came is stored beside them

   The signs: the average size of the name's own changes over 5, 20, 60 and 250 days and its typical day (ATR ÷ price), the average size of
   its market's changes over 5, 20 and 250 days, results due within the 5 days, and a market that has just fallen 3% in 5 days.

   week      where a stock stands 5 trading days later, bought at the next open: 3% or more higher, 3% or more lower, or in between. How likely a big
               move is comes from the same signs and is each stock's own; the share of rises among big moves is one number for its market. Tested on
               years the weights had not seen (week() of the same script; "week" in quick_stats.json). Funds did not pass that test and have none

   Pure functions, no clock. Used by site/quickgrade.js (the chance of a sudden drop earns or costs points), scripts/quick_grades.js and the pages.
   scripts/check_quick.py works the same numbers out a second time, in another language. */
(function (root) {
  "use strict";
  const isNum = (x) => typeof x === "number" && isFinite(x);
  const SUDDEN = 0.03, DAYS = 5, OWN = [5, 20, 60, 250], MARKET = [5, 20, 250], LEAST = [[250, 200], [60, 55]], MOST = 0.6, TINY = 1e-4, NAMES = 20;
  const SIGNS = ["own5", "own20", "own60", "own250", "range", "square", "market5", "market20", "market250", "results", "fell"], WHAT = ["up", "down", "drop", "rise"];

  // the change of each day against the close before. c: closes with dividends added back. Unknown next to a missing price, and beyond 60% (a split or a wrong price)
  const changes = (c) => c.map((v, i) => { const r = i && v > 0 && c[i - 1] > 0 ? v / c[i - 1] - 1 : null; return r !== null && Math.abs(r) <= MOST ? r : null; });
  // the average size of the known changes among the last n days up to day k, and how many are known
  function size(r, n, k) {
    let s = 0, m = 0;
    for (let i = Math.max(0, k - n + 1); i <= k; i++) if (r[i] !== null) { s += Math.abs(r[i]); m++; }
    return { v: m ? s / m : null, m };
  }
  // its own sizes on day k, or null: too few days with a price (at least 200 of the last 250 and 55 of the last 60 are needed)
  function own(r, k) {
    if (LEAST.some(([n, least]) => size(r, n, k).m < least)) return null;
    const out = OWN.map((n) => size(r, n, k));
    return out.every((x) => x.m) ? out.map((x) => x.v) : null;
  }

  // the market's sizes: each day's average |change| over its stocks, then the average over the last 5, 20 and 250 of the days.
  // rows: [{ t: [days], r: [changes] }] of the market's tradable stocks; days: the market's trading days, the last one is the day asked for
  function market(rows, days) {
    const last = days.slice(-MARKET[MARKET.length - 1]), at = new Map(last.map((t, i) => [t, i])), sum = new Float64Array(last.length), n = new Float64Array(last.length);
    for (const { t, r } of rows) for (let i = t.length - 1; i >= 0 && t[i] >= last[0]; i--) { const k = at.get(t[i]); if (k !== undefined && r[i] !== null) { sum[k] += Math.abs(r[i]); n[k]++; } }
    const out = MARKET.map((w) => { let s = 0, m = 0; for (let k = Math.max(0, last.length - w); k < last.length; k++) if (n[k] >= NAMES) { s += sum[k] / n[k]; m++; } return m ? s / m : null; });
    return out.every(isNum) ? out : null;
  }

  const size3 = (x) => Math.log(Math.max(x, TINY) / SUDDEN);                            // against 3%: 0 when it moves 3% on an average day
  // x: { own: [4 sizes], range: ATR ÷ price, market: [3 sizes], due: results within the 5 days, fell: the market lost 3% or more in 5 days }
  function signs(x) {
    if (!x || !x.own || !x.market || !(x.range > 0)) return null;
    const o = [...x.own, x.range].map(size3), mean = o.reduce((a, b) => a + b, 0) / o.length;
    return [...o, mean * mean, ...x.market.map(size3), x.due ? 1 : 0, x.fell ? 1 : 0];
  }
  // W: the weights of one market, { stock: { up: [first the constant, then one per sign], ... }, fund: ... }
  // -> { up, down: average size of a rising and of a falling day; drop, rise: the chances }, or null: not enough known
  function expect(W, x, fund) {
    const s = signs(x), w = W && W[fund ? "fund" : "stock"];
    if (!s || !w) return null;
    const sum = (b) => s.reduce((a, v, i) => a + b[i + 1] * v, b[0]);
    return { up: Math.exp(sum(w.up)), down: Math.exp(sum(w.down)), drop: 1 / (1 + Math.exp(-sum(w.drop))), rise: 1 / (1 + Math.exp(-sum(w.rise))) };
  }

  // W: { b: a constant and one weight per sign, split: the market's share of rises among big moves } -> { up, down: the chances to stand 3% or
  // more higher, lower }; the rest of 1 lies in between. null: unknown
  function week(W, x) {
    const s = signs(x);
    if (!s || !W || !W.b) return null;
    const far = 1 / (1 + Math.exp(-s.reduce((a, v, i) => a + W.b[i + 1] * v, W.b[0])));
    return { up: far * W.split, down: far * (1 - W.split) };
  }

  // the three chances as whole numbers that add up to 100; below half a percent "<1", and then the rest ">99" instead of a certain 100
  function outOf100(wk) {
    const [a, b] = wk.map((x) => Math.round(100 * x)), t = (n, x) => (!n && x > 0 ? "<1" : String(n)), m = 100 - a - b;
    return { up: t(a, 1), down: t(b, 1), mid: m === 100 ? ">99" : String(m), n: [a, b, m] };
  }

  /* what the last n days did. Proof that nothing is lost: the sum of all changes is the sum over the rising days minus the sum of the sizes of the falling
     days (an unchanged day adds 0). Divided by the number of days N: average day = (ups ÷ N) × (sum up ÷ ups) − (downs ÷ N) × (sum down ÷ downs)
     = p·U − q·D. balance = sum up ÷ (sum up + sum down) = p·U ÷ (p·U + q·D): the share of all movement that went up (Cutler's RSI ÷ 100).
     need: the share of rising days among the moving days at which rises and drops cancel out: U·s = D·(1 − s), so s = D ÷ (U + D) */
  function gauge(r, n) {
    const x = r.slice(-n).filter((v) => v !== null), ups = x.filter((v) => v > 0), downs = x.filter((v) => v < 0), add = (q) => q.reduce((a, b) => a + b, 0);
    if (!x.length) return null;
    const up = add(ups), down = -add(downs), U = ups.length ? up / ups.length : null, D = downs.length ? down / downs.length : null;
    return { days: x.length, ups: ups.length, downs: downs.length, up: U, down: D, ratio: U !== null && D !== null ? U / D : null, average: (up - down) / x.length,
             balance: up + down > 0 ? up / (up + down) : null, need: U !== null && D !== null ? D / (U + D) : null,
             drops: x.filter((v) => v <= -SUDDEN).length, rises: x.filter((v) => v >= SUDDEN).length };
  }
  // how many of the last n days up to day k closed 3% or more below the close before
  const drops = (r, n, k) => r.slice(Math.max(0, k - n + 1), k + 1).filter((v) => v !== null && v <= -SUDDEN).length;
  // the sudden moves among the last n days, newest first: [[day, change], ...]
  const sudden = (t, r, n) => r.map((v, i) => [t[i], v]).slice(-n).filter(([, v]) => v !== null && Math.abs(v) >= SUDDEN).reverse();

  const api = { SUDDEN, DAYS, OWN, MARKET, SIGNS, WHAT, changes, size, own, market, signs, expect, week, outOf100, gauge, drops, sudden };
  if (typeof module !== "undefined" && module.exports) module.exports = api; else root.MOVEPACE = api;
})(typeof window !== "undefined" ? window : globalThis);
