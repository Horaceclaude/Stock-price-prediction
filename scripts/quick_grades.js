// The quick-trade score (site/quickgrade.js) for every security, written to <data>/quick_grades.json for the Quick
// trades page and the stock pages. Run after the data is in place: node scripts/quick_grades.js build/data
//
// It adds what one security alone can't know: the market's own last 5 days and the time of year, how much a fund moves with
// its index, how strong each security was over 12 months against all stocks of its market, the official company news and the
// ex-dividend dates ahead (filings.json), analysts' actions and bad news judged by fixed rules (headlines.json, scripts/news_rules.js) and the history tables (scripts/quick_stats.json, made by scripts/research/quick_stats.py;
// scripts/quick_midday.json, made by scripts/research/midday.py: the same score worked out during the day). Uses the site's default trading costs, so
// every reader sees the same ranking; a stock page prices it again with the reader's own costs.
const fs = require("fs");
const path = require("path");
const QG = require(path.join(__dirname, "../site/quickgrade.js"));
const NR = require(path.join(__dirname, "news_rules.js"));
const MP = require(path.join(__dirname, "../site/movepace.js"));
const idle = require(path.join(__dirname, "../site/pagecore.js")).idle;      // [days without a trade, the day of the last one]
const isNum = (x) => typeof x === "number" && isFinite(x);
const INDEX = { US: "US_SPY", HK: "HK_2800" };               // the fund that stands for each market
const MIN_PEERS = 50;                                        // strength is a place among at least this many stocks
const WINDOW = 4;                                            // the year-end rebound: signals with 4 or fewer trading days left in the year

// dividends the price source has missed (seen when the ex-dividend day itself had no price): added from the exchange's forms,
// so that a dividend day never looks like a fall
function paidDividends(P, rows) {
  const t = P.d.t, last = t[t.length - 1], div = P.div || [];
  for (const q of rows || []) {
    const d = QG.dayOf(q.x);
    if (d !== null && d <= last && isNum(q.a) && q.a > 0 && !div.some(([x]) => Math.abs(x - d) <= 5)) div.push([d, q.a]);
  }
  P.div = div.sort((a, b) => a[0] - b[0]);
}

// opts.market: one market only
function load(dir, statsFile, opts) {
  const o = opts || {}, read = (p) => { try { return JSON.parse(fs.readFileSync(path.join(dir, p), "utf8")); } catch (e) { return null; } };
  const stats = JSON.parse(fs.readFileSync(statsFile || path.join(__dirname, "quick_stats.json"), "utf8"));
  const items = [];
  items.stats = stats;
  items.filings = read("filings.json");
  items.headlines = read("headlines.json");                      // made by engine/headlines.py; null: never read
  items.ix = {};
  items.market = {};
  for (const m of Object.keys(stats.markets)) { if (!o.market || o.market === m) items.ix[m] = read(`prices/${INDEX[m]}.json`); }
  for (const it of read("index.json") || []) {
    if (o.market && it.m !== o.market) continue;
    const fid = it.id.replace(":", "_"), r = read(`stocks/${fid}.json`), P = read(`prices/${fid}.json`);
    if (P && P.d) paidDividends(P, ((items.filings || {}).dividends || {})[it.id]);
    items.push({ it, r, P });
  }
  return compare(items);
}

// what only a comparison shows: the market's own last 5 days, each security's strength among its market's stocks, and how much a
// fund moves with its index
function compare(items) {
  for (const [m, P] of Object.entries(items.ix)) items.market[m] = P ? QG.marketNow(P, m) : null;
  // strength: the share of the market's stocks with a lower 12-month return (the last month left out, ties count half). Only
  // stocks that can be traded are counted; funds get their place among the stocks
  const X = items.map((q) => (q.F = q.r && q.P && q.P.d ? QG.facts(q.P) : null));             // F: also used by news_rules.js
  const usual = (r, x) => { const usd = r.currency === "HKD" ? x.turnover / QG.PEG : x.turnover; return !((r.stale_days || 0) > 1) && x.turnover !== null && usd >= QG.MIN_TURNOVER_USD && x.atrPct >= 0.001 && x.atrPct <= 0.10; };
  const peers = {};
  items.forEach(({ r }, i) => { const x = X[i]; if (x && isNum(x.mom) && !r.is_etf && usual(r, x)) (peers[r.market] = peers[r.market] || []).push(x.mom); });
  for (const m of Object.keys(peers)) peers[m].sort((a, b) => a - b);
  // how much the market moves: the average |change| of its tradable stocks over 5, 20 and 250 full trading days (site/movepace.js)
  for (const [m, P] of Object.entries(items.ix)) {
    if (!items.market[m]) continue;
    const t = P.d.t, days = P.partial ? t.slice(0, -1) : t;
    items.market[m].size = MP.market(items.map(({ r }, i) => (X[i] && r.market === m && !r.is_etf && usual(r, X[i]) ? X[i].chg : null)).filter(Boolean), days);
  }
  const place = (v, xs) => { let lo = 0, eq = 0; for (const q of xs) { if (q < v) lo++; else if (q === v) eq++; else break; } return (lo + eq / 2) / xs.length; };
  items.forEach((x, i) => {
    const xs = x.r ? peers[x.r.market] : null;
    x.rs = X[i] && isNum(X[i].mom) && xs && xs.length >= MIN_PEERS ? place(X[i].mom, xs) : null;
    x.beta = x.r && x.r.is_etf ? QG.beta(x.P, items.ix[x.r.market]) : null;
  });
  return items;
}

// opts.web: { id: news judged by fixed rules } (scripts/news_rules.js); opts.left: { US: n } trading days left in the year (to look ahead)
function build(items, opts) {
  const o = opts || {}, F = items.filings || {}, checked = new Set(F.checked || []);
  // flat: trading days ahead on which the price is taken to stay as it is
  const later = (P, flat) => (flat ? Object.assign({}, P, { flat }) : P);
  const one = (x, left, flat) => {
    if (!x.r || !x.P) return null;
    const m = x.r.market, mk = flat && items.ix[m] ? Object.assign(QG.marketNow(later(items.ix[m], flat), m), { size: items.market[m].size }) : items.market[m];
    try {
      return QG.grade(x.r, later(x.P, flat), { stats: items.stats, market: mk, left, beta: x.beta, rs: x.rs, filings: (F.securities || {})[x.r.id], checked: checked.has(x.r.id), dividends: (F.dividends || {})[x.r.id], changes: (F.changes || {})[x.r.id], web: o.web && o.web[x.r.id] });
    } catch (e) { return null; }
  };
  const rows = items.map((x) => {
    const m = x.r && x.r.market, mk = m && items.market[m];
    const left = o.left && isNum(o.left[m]) ? o.left[m] : undefined, g = one(x, left);
    if (!g) return null;
    // the year's losers in the US, before their year-end days: the score they would have at the close on which those days start, if
    // every price stayed as it is until then
    const n = isNum(left) ? left : mk.left;
    let ahead = null;
    if (m === "US" && !g.core.fund && n > WINDOW && n <= 9) {
      const flat = Array.from({ length: n - WINDOW }, (_, i) => QG.tradingDay(QG.dayOf(mk.day), i + 1, m)), a = one(x, WINDOW, flat);
      if (a && a.core.x.y250 <= -0.20) ahead = { day: QG.iso(flat[flat.length - 1]), score: a.score, label: a.label, net: a.net, win: a.win, p1: a.core.odds.p1, pt: a.core.odds.pt, ps: a.core.odds.ps };
    }
    return { id: x.r.id, it: x.it, r: x.r, g, ahead };
  });
  return { rows };
}

const r1 = (x) => (isNum(x) ? Math.round(x * 10) / 10 : null), r2 = (x) => (isNum(x) ? Math.round(x * 100) / 100 : null);
const r4 = (x) => (isNum(x) ? Math.round(x * 1e4) / 1e4 : null), r5 = (x) => (isNum(x) ? Math.round(x * 1e5) / 1e5 : null);
const r7 = (x) => (isNum(x) ? Math.round(x * 1e7) / 1e7 : null);            // an average that is shown with two decimals in %: rounded only once
const r6 = (x) => (isNum(x) ? +x.toPrecision(6) : null);
const map = (o, f) => Object.fromEntries(Object.entries(o).map(([k, v]) => [k, f(v)]));

const exd = (q) => ({ x: q.x, a: isNum(q.a) ? r6(q.a) : null, raw: q.raw || null, u: q.u || null });

// what the news formula counted, without the zeros; those of the volume stay: no story in 24 hours (V = 0) isn't the same as a V nobody knows
const VOLUME = new Set(["v", "last", "month"]);
const some = (o) => Object.fromEntries(Object.entries(o || {}).filter(([k, v]) => v || v === "" || (v === 0 && VOLUME.has(k))));

// one row of quick_grades.json: what the pages show and what they need to price it again with a reader's costs. The score
// is worked out from the rounded numbers in the row, so the page always gets exactly the same one.
function row(x, P) {
  const g = x.g, c = g.core, f = c.x, p = g.plan, d = c.odds, nw = c.news, s = f.support;
  const out = {
    pts: { moment: r2(c.moment.score), strength: r2(c.strength.score), odds: null, news: r2(nw.score), safety: r2(c.safety.score) },
    mo: map(c.moment.parts, r2), lift: c.moment.lift ? [c.moment.lift[0], r2(c.moment.lift[1])] : undefined, st: map(c.strength.parts, r2), rise: null, sf: map(c.safety.parts, r2),
    kind: c.kind, lp: r2(c.low.score),                        // what is going on now; how low (0-30; the pages show it as 0-10)
    // e: the price the plan is measured from; c: the last close, when a dividend lies in between (ex)
    plan: { e: r6(p.entry), c: p.close !== p.entry ? r6(p.close) : undefined, s: r6(p.stop), t1: r6(p.t1), t: r6(p.target), ks: r4(p.ks), rr: r2(p.rr) },
    ex: c.ex ? { next: c.ex.next.map(exd), later: c.ex.later.map(exd), off: r6(c.ex.off) } : undefined,
    change: c.change ? { q: { k: c.change.q.k, x: c.change.q.x, n: c.change.q.n, per: c.change.q.per, p: c.change.q.p, d: c.change.q.d, u: c.change.q.u }, ahead: c.change.ahead ? 1 : 0 } : undefined,
    f: { atr: r6(f.atr), atrp: r5(f.atrPct), r1: r5(f.r1), r5: r5(f.r5), r20: r5(f.r20), r250: r5(f.r250), s20: r6(f.s20), s50: r6(f.s50), s200: r6(f.s200), d20: r5(f.d20), d50: r5(f.d50), d200: r5(f.d200),
         sd: f.drops20, rsi: r1(f.rsi), rsi2: r1(f.rsi2), rs: r4(c.rs), mom: r5(f.mom), a200: f.above200 ? 1 : 0, o200: f.trend50 ? 1 : 0, vr: r2(f.brk.vr), sup: s ? [r6(s.p), r2(s.gap), s.w, QG.iso(s.t)] : null, hi: r6(f.high), dd: r5(f.dd), to: isNum(f.turnover) ? Math.round(f.turnover) : null, usd: isNum(c.usd) ? Math.round(c.usd) : null, dv: f.div20 > 0 ? r6(f.div20) : null },
    od: { sit: c.sit, n: d.n, days: d.days, p1: r4(d.p1), pt: r4(d.pt), ps: r4(d.ps), pn: r4(d.pn), rt: r5(d.rt), rs: r5(d.rs), rn: r5(d.rn), up: r4(d.up), dn: r4(d.down), gain: d.gain.map(r4) },
    ev: { g: r7(c.ev.gross), se: r7(c.ev.se), u: c.ev.usual ? c.ev.usual.map(r7) : undefined, st: c.ev.steps.map(([k, v]) => [k, r6(v)]) },
    // expected for the next 5 trading days: average rising day, average falling day, chance of a sudden drop, of a sudden rise (3% or more in a day)
    mv: c.pace ? [r5(c.pace.up), r5(c.pace.down), r4(c.pace.drop), r4(c.pace.rise)] : undefined,
    // a stock's own chances to stand 3% or more higher, 3% or more lower 5 trading days later (none for a fund)
    wk: c.pace && c.pace.week ? [r4(c.pace.week.up), r4(c.pace.week.down)] : undefined,
    nw: { pts: nw.pts, cause: nw.cause, why: nw.why, note: nw.note.length ? nw.note : undefined, eq: some(nw.eq), ch: nw.checked },
    // the record this kind of moment belongs to, what its past Buys made on average before costs (none: it has not earned the label), and how a Buy is sold
    rec: c.record, buy: isNum(c.buy) ? r7(c.buy) : undefined, sell: c.sell ? { s: r6(c.sell.s), line: c.sell.line.map(r6) } : undefined,
    due: c.due, nodate: c.known ? undefined : 1, state: c.state, isLow: c.isLow ? 1 : 0, beta: c.fund ? r2(c.beta) : undefined,
    cost: { b: r6(g.cost.buy), s: r6(g.cost.sell), rt: r6(g.cost.roundTrip) },
    idle: (P && idle(P.d)) || undefined, gates: c.gates, risk: c.risk.length ? c.risk : undefined, no: c.no.length ? c.no : undefined, danger: c.danger.length ? c.danger : undefined, hard: c.hard, lev: c.lev ? 1 : 0, d: c.asOf,
    ahead: x.ahead ? { day: x.ahead.day, g: x.ahead.score, v: x.ahead.label, net: r5(x.ahead.net), win: r4(x.ahead.win), p1: r4(x.ahead.p1), pt: r4(x.ahead.pt), ps: r4(x.ahead.ps) } : undefined,
  };
  const q = QG.finish(QG.fromRow(out), { roundTrip: out.cost.rt });
  out.pts.odds = r2(q.points.odds); out.rise = map(q.rise, r2);
  Object.assign(out.ev, { net: r7(q.net), conf: r4(q.conf), win: r4(q.win) });
  return Object.assign({ g: q.score, v: q.label, raw: q.raw, cap: q.cap }, out);
}

// the day's Buys: of the names of a market that meet every condition of one, the QG.PICKS with the highest 12-month return (the last
// month left out). held: ids that keep their place as long as they still meet the conditions (during a trading day, so that the list
// doesn't change with every price); the others are held at 64 points, and pk says why
function choose(rows, held) {
  const by = {}, keep = (id) => (held && held.has(id) ? 1 : 0), up = (g) => (isNum(g.f.mom) ? g.f.mom : -Infinity);
  for (const [id, g] of Object.entries(rows)) if (g.v === "Buy") (by[id.split(":")[0]] = by[id.split(":")[0]] || []).push([id, g]);
  for (const xs of Object.values(by)) {
    const strong = ([a, x], [b, y]) => (up(x) === up(y) ? (a < b ? -1 : 1) : up(y) - up(x)), place = new Map(xs.sort(strong).map(([id], i) => [id, i + 1]));
    xs.sort((a, b) => keep(b[0]) - keep(a[0]) || strong(a, b)).forEach(([id, g], i) => {
      const known = isNum(g.f.mom);
      g.pk = [i < QG.PICKS && known ? 1 : 0, known ? place.get(id) : null, xs.length];
      if (g.pk[0]) return;
      const q = QG.finish(QG.fromRow(g), { roundTrip: g.cost.rt });
      g.g = q.score; g.v = q.label; g.cap = q.cap;
    });
  }
  return rows;
}

// the place in its market today, best first: by the score, then by the sum of the parts before a limit, then by the average result
const best = (g) => g.g + g.raw / 1000 + g.ev.net / 10;
function places(rows) {
  const by = {};
  for (const [id, g] of Object.entries(rows)) (by[id.split(":")[0]] = by[id.split(":")[0]] || []).push(g);
  for (const xs of Object.values(by)) xs.sort((a, b) => best(b) - best(a)).forEach((g, i) => { g.rk = [i + 1, xs.length]; });
}

// what its closing prices did, for the card "Rise speed vs. drop speed": over 20, 60 and 250 trading days [days with a known change, rising days,
// falling days, average rising day, average size of a falling day, sudden drops, sudden rises, average day], and its newest sudden moves:
// [day, change, the market's change that day, 1 if its results came out on that day or on the trading day before]
function moves(x, index, results) {
  const { t, r } = x.chg, of = index ? new Map(index.chg.t.map((d, i) => [d, index.chg.r[i]])) : new Map(), out = new Set((results || []).map((q) => (Array.isArray(q) ? q[0] : q)));
  const w = Object.fromEntries([20, 60, 250].map((n) => [n, t.length > n ? MP.gauge(r, n) : null]).filter(([, q]) => q).map(([n, q]) => [n, [q.days, q.ups, q.downs, r7(q.up), r7(q.down), q.drops, q.rises, r7(q.average)]]));
  const near = (d) => { const k = t.indexOf(d); for (let i = (k > 0 ? t[k - 1] : d); i <= d; i++) if (out.has(i)) return 1; return 0; };
  return { day: QG.iso(t[t.length - 1]), w, last: MP.sudden(t, r, 250).slice(0, 12).map(([d, v]) => [QG.iso(d), r5(v), r5(of.get(d)), near(d)]) };
}

// when the two news feeds with analysts' actions were last read, for the pages: { us, world, names }; null: never
const headlinesRead = (H) => (H && H.read ? { us: H.read.us || null, world: H.read.world || null, names: Object.keys(H.names || {}).length } : null);

if (require.main === module) {
  const dir = process.argv[2] || "build/data", t0 = Date.now(), items = load(dir);
  items.feed = NR.feed(process.argv[3] || dir);                  // the folder that holds news/, the lists made by engine/newsfeed.py; null: never collected
  const web = NR.judge(items, items.headlines);
  const B = build(items, { web });
  const rows = {}, counts = Object.assign(Object.fromEntries(QG.LABELS.map((k) => [k, 0])), { none: 0 });
  B.rows.forEach((x, i) => { if (x) rows[items[i].it.id] = row(x, items[i].P); else counts.none++; });
  for (const q of Object.values(choose(rows))) counts[q.v]++;
  places(rows);
  const bad = QG.monotonic(Object.values(rows).map((x) => ({ score: x.g, label: x.v })));
  if (bad.length) { console.error("label order check failed", bad.slice(0, 3)); process.exit(1); }
  if (!Object.keys(rows).length) { console.error("no security could be scored"); process.exit(1); }
  const F = items.filings || {};
  // the 1-year score of each security (Cautious, Growth-friendly), whole numbers as the pages show them: for information beside
  // the quick-trade score, it takes no part in it
  const whole = (v) => (isNum(v) ? Math.round(v) : null), year = Object.fromEntries(items.map((x) => x.it).filter((it) => rows[it.id] && isNum(it.sc)).map((it) => [it.id, [whole(it.sc), whole(isNum(it.sc2) ? it.sc2 : it.sc)]]));
  const out = {
    generated: new Date().toISOString(), version: 5, horizon_days: QG.H, parts: QG.PARTS, ranges: { Buy: [QG.BUY, 100], Watch: [QG.WATCH, QG.BUY - 1], Avoid: [0, QG.WATCH - 1] }, unearned: map(items.stats.markets, QG.unearned),
    picks: QG.PICKS, caps: { gate: QG.CAP_GATE, news: QG.CAP_NEWS, risk: QG.CAP_RISK, hard: QG.CAP_HARD }, sudden_most: QG.SUDDEN_MOST, sudden_run: QG.SUDDEN_RUN, sure: QG.P_SURE, market: items.market,
    history: { made: items.stats.made, markets: map(items.stats.markets, ({ situations, ...m }) => m), midday: (() => { try { return JSON.parse(fs.readFileSync(path.join(__dirname, "quick_midday.json"), "utf8")).markets; } catch (e) { return undefined; } })() },
    filings: { read_utc: F.generated_utc || null, read: F.read || {}, checked: (F.checked || []).length, dividends_read: F.dividends_read || null },
    costs: "the site's default trading costs (spread estimate, fees and stamp duty)", headlines: headlinesRead(items.headlines), sudden: (() => { try { return JSON.parse(fs.readFileSync(path.join(__dirname, "sudden_moves.json"), "utf8")); } catch (e) { return undefined; } })(),
    ninety: (() => { try { return JSON.parse(fs.readFileSync(path.join(__dirname, "ninety.json"), "utf8")); } catch (e) { return undefined; } })(), counts, year, rows,
  };
  fs.writeFileSync(path.join(dir, "quick_grades.json"), JSON.stringify(out));
  // for a share's own page: the same in two small files, everything but the rows (about.json) and its own row
  fs.mkdirSync(path.join(dir, "score"), { recursive: true });
  const small = (name, x) => fs.writeFileSync(path.join(dir, "score", name + ".json"), JSON.stringify(x));
  small("about", Object.assign({}, out, { year: undefined, rows: {} }));
  const at = new Map(items.map((x) => [x.it.id, x])), core = new Map(B.rows.filter(Boolean).map((x) => [x.id, x.g.core.x]));
  for (const id of Object.keys(rows)) small(id.replace(":", "_"), { generated: out.generated, rows: { [id]: rows[id] }, moves: moves(core.get(id), core.get(INDEX[id.slice(0, 2)].replace("_", ":")), at.get(id).P.results) });
  console.log(`quick-trade scores: ${Object.keys(rows).length} securities in ${((Date.now() - t0) / 1000).toFixed(1)}s`, JSON.stringify(counts), JSON.stringify(items.market), "official news read:", JSON.stringify(F.read || {}));
}

module.exports = { load, compare, build, row, choose, places, headlinesRead, INDEX };
