// The numbers behind the forecast of the next closing price (site/tomorrow.js), for every stock and fund, and the record of how it did.
//
//     node scripts/tomorrow.js build <data>              writes <data>/tomorrow/US.json and HK.json (every build of the website)
//     node scripts/tomorrow.js last <data> <live> [now]  (every round of the live job) keeps the forecasts as they stand in
//                                                        <live>/<market>/forecast.json until the opening of their day: the last ones before it stay
//     node scripts/tomorrow.js log <data> <store> <live> (full update, after build) puts those into <store>/tomorrow_log/, compares them with
//                                                        the closing prices, and writes <data>/tomorrow/record.json and last.json
//
// One file per market: { market, day: its last day with closing prices, funds, last: the index fund's last daily move (Hong Kong), stats, rows }.
// A row: p the last close, d the day of its last trade if older, old: trading days since, e the drift of a day, s the spread of a day, q the 80% range (both
// from the short-term model, natural logarithms), g 0 stock, 1 fund, 2 listed in both cities, b beta against SPY (US), w weights of the New
// York session (Hong Kong; tests/test_tomorrow.py compares them with scripts/research/tomorrow.py), o its US share, l its own last move,
// f: 1 when results are due within that day, x: [[day, dividend], ...] when it goes ex-dividend on one of the next two trading days,
// c: [day, kind] when a rights issue, a split or the like puts it on another price scale from that day on: no forecast then.
const fs = require("fs");
const path = require("path");
const zlib = require("zlib");
const T = require(path.join(__dirname, "../site/tomorrow.js"));
const CAL = require(path.join(__dirname, "../site/calendar.js"));
const isNum = (x) => typeof x === "number" && isFinite(x), ln = Math.log;
const DAYS = 750, MIN_DAYS = 60, HOLD = [4000, 300, 300], HOLD_INDEX = 20, HOLD_OWN = 100, TINY = 1e-10;       // as in scripts/research/tomorrow.py
const TWINS = { JD: "9618", HSBC: "0005", ONC: "6160", TCOM: "9961", PUK: "2378", MFC: "0945", BABA: "9988", NTES: "9999", HTHT: "1179", BIDU: "9888", YUMC: "9987", ZTO: "2057", BEKE: "2423", TME: "1698", LI: "2015", XPEV: "9868", NIO: "9866", EDU: "9901", MNSO: "9896", BILI: "9626", ZLAB: "9688" };
const KEEP_MONTHS = 3;                                       // single forecasts are kept this long, the results of each day for good
const iso = (n) => new Date(n * 864e5).toISOString().slice(0, 10), sig = (x, n = 6) => (isNum(x) ? +x.toPrecision(n) : null);

// A x = y for a symmetric positive matrix (Cholesky)
function solve(A, y) {
  const n = y.length, L = A.map((r) => r.slice()), x = y.slice();
  for (let i = 0; i < n; i++) {
    for (let j = 0; j <= i; j++) { let s = L[i][j]; for (let k = 0; k < j; k++) s -= L[i][k] * L[j][k]; L[i][j] = i === j ? Math.sqrt(s) : s / L[j][j]; }
  }
  for (let i = 0; i < n; i++) { let s = x[i]; for (let k = 0; k < i; k++) s -= L[i][k] * x[k]; x[i] = s / L[i][i]; }
  for (let i = n - 1; i >= 0; i--) { let s = x[i]; for (let k = i + 1; k < n; k++) s -= L[k][i] * x[k]; x[i] = s / L[i][i]; }
  return x;
}
const zeros = (n, m) => Array.from({ length: n }, () => new Array(m).fill(0));
// sums of X'X and X'y over the rows with a known y
function sums(X, y) {
  const K = X[0].length, A = zeros(K, K), b = new Array(K).fill(0);
  let n = 0;
  for (let t = 0; t < X.length; t++) {
    const x = X[t], v = y[t];
    if (!isNum(v)) continue;
    n++;
    for (let i = 0; i < K; i++) { b[i] += x[i] * v; for (let j = 0; j <= i; j++) A[i][j] += x[i] * x[j]; }
  }
  for (let i = 0; i < K; i++) for (let j = 0; j < i; j++) A[j][i] = A[i][j];
  return { A, b, n };
}
// the same fit as weights() in scripts/research/tomorrow.py, for one name. X: days x 7, y: the next day's log move or null; index: that of the
// index fund; own: days x 3 or null
function fit(X, y, index, own, hold) {
  const K = X[0].length, G = fit.of === X && fit.index === index ? fit.G : (fit.of = X, fit.index = index, fit.G = (() => {
    const all = sums(X, X.map(() => 0)), S = all.A.map((r, i) => r.map((v, j) => v / X.length + (i === j ? TINY : 0))), q = sums(X, index);
    return { S, w: solve(all.A.map((r, i) => r.map((v, j) => v + HOLD_INDEX * S[i][j])), q.b) };
  })());
  let up = 0, down = 0;
  y.forEach((v, t) => { if (isNum(v)) { const i = index[t] || 0; up += v * i; down += i * i; } });
  const beta = up / Math.max(down, 1e-9), Z = own ? X.map((x, t) => x.concat(own[t])) : X, q = sums(Z, y);
  if (q.n < MIN_DAYS) return null;
  const N = Z[0].length, b0 = G.w.map((v) => v * beta), rhs = q.b.slice();
  for (let i = 0; i < K; i++) for (let j = 0; j < K; j++) { q.A[i][j] += hold * G.S[i][j]; rhs[i] += hold * G.S[i][j] * b0[j]; }
  if (own) {
    const mean = [0, 0, 0];
    y.forEach((v, t) => { if (isNum(v)) for (let i = 0; i < 3; i++) mean[i] += own[t][i] ** 2 / q.n; });
    for (let i = K; i < N; i++) q.A[i][i] += HOLD_OWN * (mean[i - K] + TINY);
  }
  return solve(q.A, rhs);
}

const table = (P) => { const at = new Map(); if (P && P.d) P.d.t.forEach((t, i) => at.set(t, i)); return at; };
// one US price in Hong Kong's rhythm: for each Hong Kong day the moves of the sessions before the next opening, as moves() in the research
function moves(days, U) {
  const d = U.d, out = days.map(() => [0, 0]);
  let i = 0;
  for (let k = 0; k + 1 < days.length; k++) {
    while (i < d.t.length && d.t[i] < days[k]) i++;
    let j = i;
    while (j < d.t.length && d.t[j] < days[k + 1]) j++;
    if (j > i && i > 0) out[k] = [ln(d.c[j - 1] / d.o[i]) || 0, ln(d.o[i] / d.c[i - 1]) || 0];
  }
  return out;
}
const next = (P, at, days) => days.map((t, k) => {            // log move from each day to the next one, null when one of the two has no trade
  if (k + 1 >= days.length) return null;
  const i = at.get(t), j = at.get(days[k + 1]), d = P.d;
  if (i === undefined || j === undefined || !(d.c[i] > 0) || !(d.c[j] > 0) || (d.v && isNum(d.v[i]) && d.v[i] <= 0)) return null;
  const x = ln(d.c[j] / d.c[i]);
  return Math.abs(x) > T.MOST ? null : x;
});

function build(dir, only) {
  const read = (f) => { try { return JSON.parse(fs.readFileSync(path.join(dir, f), "utf8")); } catch (e) { return null; } };
  const stats = JSON.parse(fs.readFileSync(path.join(__dirname, "tomorrow_stats.json"), "utf8")).markets, index = read("index.json") || [], papers = read("filings.json") || {}, filings = papers.dividends || {}, changes = papers.changes || {};
  const prices = (id) => read(`prices/${id.replace(":", "_")}.json`), out = {};
  const US = Object.fromEntries(T.FUNDS.map((f) => [f, prices(f)])), here = new Set(index.map((x) => x.id));
  for (const m of ["US", "HK"]) {
    const I = m === "US" ? US[T.INDEX.US] : prices(T.INDEX.HK);
    if (!I || !I.d) continue;
    const days = I.d.t, day = days[days.length - 1], date = iso(day), n = days.length, target = T.nextDay(date, m), doc = { market: m, day: date, made: new Date().toISOString().slice(0, 19) + "Z", stats: { [m]: stats[m] }, funds: {}, last: 0, rows: {} };
    const from = Math.max(0, n - 1 - DAYS), to = n - 2, idx = next(I, table(I), days);              // as in the test: the newest day used is the one before last
    let X = null;
    const since = (P) => { const d = P.d, i = d.t.findIndex((t) => t >= day), k = i < 0 ? d.t.length : i, end = T.nextDay(date, "HK"); return { pc: d.c[k - 1], s: d.t.slice(k).map((t, q) => [iso(t), d.o[k + q], d.c[k + q]]).filter((x) => x[0] < end) }; };
    if (m === "HK" && T.FUNDS.every((f) => US[f] && US[f].d)) {
      const F = T.FUNDS.map((f) => moves(days, US[f]));
      X = days.map((_, k) => F.flatMap((x) => x[k]).concat(k > 0 && isNum(idx[k - 1]) ? idx[k - 1] : 0));
      T.FUNDS.forEach((f) => { doc.funds[f] = since(US[f]); });
      doc.last = X[n - 1][2 * T.FUNDS.length];
    }
    const Xw = X && X.slice(from, to), yw = idx.slice(from, to).map((v) => (isNum(v) ? v : 0));
    for (const it of index) {
      if (it.m !== m || (only && !only.has(it.id))) continue;
      const P = prices(it.id), r = read(`stocks/${it.id.replace(":", "_")}.json`), h = r && (((r.short_term || {}).horizons || {})["1"]), q = h && h.price_quantiles;
      if (!P || !P.d || !P.d.t.length || !h || !(h.sigma > 0) || !q || !(r.price > 0) || !(q["0.1"] > 0)) continue;
      const d = P.d, k = d.t.length - 1, p = d.c[k], fund = it.t === "ETF", row = { p: sig(p, 9), e: sig(h.expected_gross), s: sig(h.sigma), q: [sig(ln(q["0.1"] / r.price)), sig(ln(q["0.9"] / r.price))], g: fund ? 1 : 0 };
      // days without a trade can carry a price, too: the last real trade counts (an unknown volume is taken for one)
      let l = k;
      while (l >= 0 && d.v && isNum(d.v[l]) && d.v[l] <= 0) l--;
      const seen = l < 0 ? "1970-01-01" : iso(d.t[l]), old = T.daysBetween(seen, date, m);
      if (h.includes_results) row.f = 1;
      if (old) { row.d = seen; row.old = old; }
      const own = next(P, table(P), days), y = own.slice(from, to);
      if (m === "US") {
        let a = 0, b = 0;
        y.forEach((v, t) => { if (isNum(v)) { a += v * yw[t]; b += yw[t] ** 2; } });
        row.b = b > 0 ? sig(a / b, 4) : 0;
      } else if (Xw) {
        const u = Object.keys(TWINS).find((c) => TWINS[c] === it.s && here.has("US:" + c)), U = u && prices("US:" + u);
        let z = null;
        if (U && U.d) { const mv = moves(days, U); z = mv.map((x, t) => x.concat(t > 0 && isNum(own[t - 1]) ? own[t - 1] : 0)); }
        const w = fit(Xw, y, yw, z && z.slice(from, to), HOLD[z ? 2 : fund ? 1 : 0]);
        if (w) {
          row.w = w.map((v) => sig(v, 5));
          if (z) { row.g = 2; row.o = "US:" + u; row.l = sig(z[n - 1][2]); doc.funds[row.o] = since(U); }
        }
      }
      // what changes the price by itself on the next two trading days (while the market is open, the forecast is for the day after): dividends a
      // buyer no longer gets then ...
      const soon = [target, T.nextDay(target, m)], ex = soon.map((day) => [day, sig((filings[it.id] || []).filter((x) => x.x === day && isNum(x.a) && x.a > 0).reduce((s, x) => s + x.a, 0))]).filter((x) => x[1] > 0 && x[1] < p / 2);
      if (ex.length) row.x = ex;
      // ... and a share on another price scale (a rights issue, a split), or one that was changed and isn't corrected yet: no forecast from the old price
      const c = (changes[it.id] || []).filter((x) => x.x <= soon[1] && (x.x > date || (!isNum(x.f) && x.k !== "split" && x.k !== "merge"))).sort((a, b) => (a.x < b.x ? -1 : 1))[0];
      if (c) row.c = [c.x, c.k];
      doc.rows[it.id] = row;
    }
    out[m] = doc;
  }
  return out;
}

// ------------------------------------------------------------------ the record: what was forecast, and what came
const COLUMNS = ["target", "id", "made", "from", "price", "lo", "hi", "up", "kind"];
const json = (f) => { try { return JSON.parse(fs.readFileSync(f, "utf8")); } catch (e) { return null; } };
const put = (f, x) => { fs.writeFileSync(f + ".tmp", x); fs.renameSync(f + ".tmp", f); };
const stamp = (ms) => new Date(ms).toISOString().slice(0, 16) + "Z", wall = (c) => Date.parse(`${c.date}T00:00:00Z`) + c.min * 60000;
const openMs = (date, m) => { const at = Date.parse(date + "T09:30:00Z"); return at + (at - wall(T.clock(at, m))); };          // the opening (9:30 on both exchanges)
// the forecasts of every name whose market is closed now: only what was said before the opening counts later
function last(dir, live, now) {
  const Q = Object.fromEntries(["US", "HK"].map((m) => [m, (json(path.join(live, m, "quotes.json")) || {}).q])), out = {};
  for (const m of ["US", "HK"]) {
    const D = json(path.join(dir, "tomorrow", m + ".json"));
    if (!D || T.phase(m, D.day, now).name !== "closed") continue;
    const rows = {};
    let target = null;
    for (const id of Object.keys(D.rows)) { const f = T.forecast(D, id, Q[m], Q.US, now); if (!f.none) { target = f.target; rows[id] = [sig(f.from, 9), sig(f.price, 7), sig(f.lo, 7), sig(f.hi, 7), sig(f.up, 4), f.kind]; } }
    if (!target || now >= openMs(target, m)) continue;
    fs.mkdirSync(path.join(live, m), { recursive: true });
    put(path.join(live, m, "forecast.json"), JSON.stringify({ target, made: stamp(now), rows }));
    out[m] = [target, Object.keys(rows).length];
  }
  return out;
}

function readLog(file) {
  const rows = new Map();
  if (fs.existsSync(file)) for (const l of zlib.gunzipSync(fs.readFileSync(file)).toString().trim().split("\n").slice(1)) { const c = l.split(","); rows.set(c[0] + "|" + c[1], c); }
  return rows;
}
function log(dir, store, live) {
  const folder = path.join(store, "tomorrow_log"), months = {}, month = (t) => (months[t.slice(0, 7)] = months[t.slice(0, 7)] || readLog(path.join(folder, t.slice(0, 7) + ".csv.gz")));
  fs.mkdirSync(folder, { recursive: true });
  const D = Object.fromEntries(["US", "HK"].map((m) => [m, json(path.join(dir, "tomorrow", m + ".json"))])), book = json(path.join(folder, "days.json")) || {}, lastOf = json(path.join(folder, "last.json")) || {};
  let added = 0;
  for (const m of ["US", "HK"]) {
    const F = json(path.join(live, m, "forecast.json"));
    if (!F || !F.rows || book[m + " " + F.target] || !(Date.parse(F.made) < openMs(F.target, m))) continue;
    for (const [id, r] of Object.entries(F.rows)) { month(F.target).set(F.target + "|" + id, [F.target, id, F.made, ...r].map(String)); added++; }
  }
  // the days that have ended: each once
  fs.readdirSync(folder).filter((f) => f.endsWith(".csv.gz")).forEach((f) => month(f));
  const due = {};
  for (const rows of Object.values(months)) for (const c of rows.values()) { const m = c[1].slice(0, 2), key = m + " " + c[0]; if (D[m] && c[0] <= D[m].day && !book[key]) (due[key] = due[key] || []).push(c); }
  for (const [key, cases] of Object.entries(due).sort()) {
    const s = { n: 0, right: 0, moved: 0, up: 0, miss: 0, miss0: 0, inside: 0, said: 0 }, t = Date.parse(key.slice(3) + "T00:00:00Z") / 864e5;
    for (const c of cases) {
      const P = json(path.join(dir, "prices", c[1].replace(":", "_") + ".json")), i = P && P.d ? P.d.t.indexOf(t) : -1, [from, price, lo, hi, up] = c.slice(3, 8).map(Number);
      if (i < 1 || !(P.d.c[i] > 0) || !(P.d.c[i - 1] > 0) || (P.d.v && P.d.v[i] === 0)) continue;                    // no trade on that day
      const px = P.d.c[i] * (Math.abs(ln(P.d.c[i - 1] / from)) > 0.05 ? from / P.d.c[i - 1] : 1), y = ln(px / from);       // after a split the old prices were changed: back to the scale of the forecast
      if (Math.abs(y) > T.MOST) continue;
      const inside = px >= lo && px <= hi;
      s.n++; s.miss += Math.abs(px - price) / from; s.miss0 += Math.abs(px - from) / from; s.inside += inside ? 1 : 0;
      if (Math.abs(y) > 1e-9) { s.moved++; s.right += (up >= 0.5) === (y > 0) ? 1 : 0; s.up += y > 0 ? 1 : 0; s.said += Math.max(up, 1 - up); }
      lastOf[c[1]] = [c[0], from, price, lo, hi, sig(px, 9)];
    }
    if (s.n) book[key] = Object.assign(s, { miss: sig(s.miss, 6), miss0: sig(s.miss0, 6), said: sig(s.said, 6) });
  }
  put(path.join(folder, "days.json"), JSON.stringify(book)); put(path.join(folder, "last.json"), JSON.stringify(lastOf));
  const keep = Object.keys(months).sort().slice(-KEEP_MONTHS);
  for (const [k, rows] of Object.entries(months)) {
    const file = path.join(folder, k + ".csv.gz");
    if (!keep.includes(k)) fs.rmSync(file, { force: true });
    else if (rows.size) put(file, zlib.gzipSync(COLUMNS.join(",") + "\n" + [...rows.values()].map((c) => c.join(",")).join("\n") + "\n"));
  }
  put(path.join(dir, "tomorrow", "record.json"), JSON.stringify(record(book))); put(path.join(dir, "tomorrow", "last.json"), JSON.stringify(lastOf));
  return { added, days: Object.keys(due).sort() };
}
// all days together, per market: { since, last, days, n, right, up, miss, miss0, inside, better: days on which more than half were right }
function record(book) {
  const out = {};
  for (const [key, s] of Object.entries(book).sort()) {
    const [m, day] = key.split(" "), o = (out[m] = out[m] || { since: day, last: day, days: 0, better: 0, n: 0, moved: 0, right: 0, up: 0, miss: 0, miss0: 0, inside: 0, said: 0 });
    o.last = day; o.days++; if (s.moved && s.right / s.moved > .5) o.better++;
    for (const k of ["n", "moved", "right", "up", "miss", "miss0", "inside", "said"]) o[k] += s[k];
  }
  for (const o of Object.values(out)) { for (const k of ["right", "up", "said"]) o[k] = sig(o[k] / o.moved, 4); for (const k of ["miss", "miss0", "inside"]) o[k] = sig(o[k] / o.n, 4); }
  return out;
}

if (require.main === module) {
  const [what, dir, other, third] = process.argv.slice(2), t0 = Date.now();
  if (what === "build") {
    const B = build(dir);
    if (!Object.keys(B).length) { console.error("no closing prices"); process.exit(1); }
    fs.mkdirSync(path.join(dir, "tomorrow"), { recursive: true });
    for (const [m, doc] of Object.entries(B)) put(path.join(dir, "tomorrow", m + ".json"), JSON.stringify(doc));
    console.log("next close:", Object.entries(B).map(([m, d]) => `${m} ${Object.keys(d.rows).length} names, closing prices of ${d.day}`).join("; "), `${((Date.now() - t0) / 1000).toFixed(1)}s`);
  } else if (what === "last") console.log(JSON.stringify({ forecasts: last(dir, other, third ? +third * 1000 : Date.now()) }));
  else if (what === "log") console.log("record of the forecasts:", JSON.stringify(log(dir, other, third)));
  else { console.error("build, last or log"); process.exit(1); }
}

module.exports = { build, fit, moves, solve, last, log, record, readLog, openMs, TWINS };
