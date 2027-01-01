// Runs the website's chart and simulator math on inputs prepared by tests/test_site_js.py and writes the results.
//   node tests/js/run.js indicators|chartdata|short|year|stars|livemerge|livemerge2|rng|sell|liveday|livescore|cards|... in.json out.json
const fs = require("fs");
const path = require("path");
global.window = global.window || {};
require(path.join(__dirname, "../../site/lang.js"));      // both wordings of every text (Pro and Plain)
global.window.METRICS = require(path.join(__dirname, "../../site/metrics.js"));      // as in index.html: before every other part of the page
global.window.PAGECORE = require(path.join(__dirname, "../../site/pagecore.js"));
const IND = require(path.join(__dirname, "../../site/indicators.js"));
const SIM = require(path.join(__dirname, "../../site/simcore.js"));
const [mode, inp, outp] = process.argv.slice(2);
const d = JSON.parse(fs.readFileSync(inp, "utf8"));
let out;
if (mode === "indicators") {
  const { o, h, l, c, v, session } = d;
  out = { sma20: IND.sma(c, 20), ema20: IND.ema(c, 20), boll: IND.bollinger(c, 20, 2), rsi14: IND.rsi(c, 14),
          macd: IND.macd(c, 12, 26, 9), atr14: IND.atr(h, l, c, 14), vwap: IND.vwap(h, l, c, v, session),
          stoch: IND.stochastic(h, l, c, 14, 3, 3), obv: IND.obv(c, v), ha: IND.heikinAshi(o, h, l, c) };
} else if (mode === "short" || mode === "year") {
  const res = mode === "short" ? SIM.simulateShort(d.sim, d.h, d.n, d.seed) : SIM.simulateYear(d.year, d.n, d.seed);
  const H = res.h, n = res.n, endRaw = Array.from(res.levels.subarray((H - 1) * n));
  const o = SIM.outcomes(res, { up: d.up, down: d.down, seed: d.seed, cost: d.cost || 0 });
  out = { end_mean_raw: endRaw.reduce((a, b) => a + b, 0) / n, quantiles: o.quantiles, p_up: o.p_up,
          p_touch_up: o.p_touch_up, p_touch_down: o.p_touch_down, p_end_above: o.p_end_above, p_end_below: o.p_end_below, p_end_between: o.p_end_between,
          tamed_std: (() => { const t = SIM.tamed(res.levels.subarray((H - 1) * n)); const m = t.reduce((a, b) => a + b, 0) / n;
                              return Math.sqrt(t.reduce((a, b) => a + (b - m) ** 2, 0) / n); })() };
} else if (mode === "chartdata") {
  global.window = global.window || {};
  global.window.IND = IND;
  require(path.join(__dirname, "../../site/chart.js"));
  const PC = global.window.PCHART;
  out = { weekly: PC.weeklyFrom(d.daily), ranges: {}, ref: {} };
  for (const rg of ["1M", "3M", "6M", "YTD", "1Y", "3Y", "5Y", "MAX"]) {
    const s = PC.series(rg, d.P, null);
    out.ranges[rg] = { from: s.from, unit: s.unit, n: s.all.length, first_shown: (s.all.find((b) => b.time >= s.from) || {}).time };
  }
  const tr = PC.withDividends(d.P);
  out.total_return = { d_c: tr.d.c, w_c: tr.w ? tr.w.c : null };
  for (const rg of ["1D", "5D"]) {
    const s = PC.series(rg, d.P, d.I);
    out.ref[rg] = { ref: PC.refClose(s, d.P, s.all, s.bars, s.all.indexOf(s.bars[0]), d.I), n: s.bars.length, first: s.bars[0].t };
  }
  out.vwap = (d.live || []).map((I) => PC.vwapOf(PC.series("5D", d.P, I).bars, Infinity));
  // the line under the chart: { 1D, 5D, 1M } for each set of 5-minute bars
  out.measured = (d.live || []).map((I) => Object.fromEntries(["1D", "5D", "1M"].map((rg) => { const s = PC.series(rg, d.P, I), q = PC.measured(s, d.P, s.intraday ? s.bars : s.all.filter((b) => b.time >= s.from)); return [rg, { c: q.c, hi: q.hi, lo: q.lo, x: q.x && q.x.c }]; })));
} else if (mode === "stars") {
  global.window = global.window || {};
  require(path.join(__dirname, "../../site/simple.js"));
  out = d.cases.map((r) => { const s = global.window.SIMPLE.stars(r); return s ? { n: s.n, unc: s.unc, D: s.D } : null; });
} else if (mode === "livemerge") {
  global.window = global.window || {};
  require(path.join(__dirname, "../../site/live.js"));
  const m = global.window.LIVE.merge(d.P, d.I, d.L, d.market, d.q);
  out = m ? { d: m.P.d, i: m.I, upTo: m.upTo, bars: m.bars } : null;
} else if (mode === "livemerge2") {
  // several merges (with the market) and the market clock helpers
  global.window = global.window || {};
  const L = require(path.join(__dirname, "../../site/live.js"));
  out = { merges: d.merges.map((x) => { const m = L.merge(x.P, x.I, x.L, x.market); return m ? { d: m.P.d, i: m.I, daily: m.daily, extended: m.extended } : null; }),
          sessions: d.moments.map(([mk, iso]) => L.session(mk, new Date(iso)).name),
          opens: d.moments.map(([mk, iso]) => { const o = L.nextOpen(mk, new Date(iso)); return o ? o.toISOString() : null; }),
          lines: d.moments.map(([mk, iso]) => L.marketLine(mk, null, new Date(iso))),
          origin: (d.origins || []).map(([q, m, now]) => { const o = L.origin(q, m, new Date(now)); return [o.source, o.readAt, o.stale, L.unread(m, q[9], new Date(now))]; }),
          notes: (d.notes || []).map(([m, st, now]) => L.sourceNote(m, st, new Date(now))),
          withBars: (d.fixes || []).map((f) => L.withBars(f.q, f.bf, f.market)),
          patchBars: (d.fixes || []).map((f) => L.patchBars(f.bf, f.q)),
          zones: (d.zones || []).map(([mk, iso]) => { const z = L.zone(mk, new Date(iso)); return [z.abbr, z.utc, z.label]; }),
          barTimes: (d.barTimes || []).map(([mk, t]) => [new Date(L.barUTC(mk, t) * 1000).toISOString()]),
          updates: (d.updates || []).map(([mk, iso]) => { const u = L.nextUpdate(mk, new Date(iso)); return u ? u.toISOString() : null; }) };
} else if (mode === "sell") {
  // the When-to-sell math (site/sellcore.js): a list of tasks, each answered in order
  const S = require(path.join(__dirname, "../../site/sellcore.js"));
  const arr = (a) => Array.from(a);
  out = d.tasks.map((k) => {
    if (k.kind === "history") {
      const rel = S.realBars(k.d), B = S.barsFromHistory(rel, k.H);
      const r = S.runPlans(B, k.H, Object.assign({}, k.opt, { raw: true }));
      return { starts: B.starts, raw: r.raw, plans: r.plans, p_up: r.p_up, dip_median: r.dip_median, rel: { t: rel.t, g: rel.g, h: rel.h, l: rel.l, c: rel.c } };
    }
    if (k.kind === "bridge") {     // one day: closes N(0, v), then the gap, high and low drawn by barsFromModel
      const R = SIM.makeRng(k.seed), levels = new Float64Array(k.n), vars = new Float64Array(k.n).fill(k.v);
      for (let i = 0; i < k.n; i++) levels[i] = Math.sqrt(k.v) * R.normal();
      const B = S.barsFromModel({ h: 1, n: k.n, levels, vars, scale: 1 }, k.s, k.seed);
      let o = 0, l = 0, h = 0, bad = 0, same = 0;
      for (let i = 0; i < k.n; i++) {
        if (B.o[i] <= k.b) o++;
        if (B.l[i] <= k.b) l++;
        if (B.h[i] >= k.b2) h++;
        if (B.h[i] < Math.max(B.o[i], B.c[i]) - 1e-12 || B.l[i] > Math.min(B.o[i], B.c[i]) + 1e-12) bad++;
        if (B.c[i] === levels[i]) same++;
      }
      return { p_open: o / k.n, p_low: l / k.n, p_high: h / k.n, bad, same };
    }
    if (k.kind === "model") {      // the site's simulator plus bars: closes unchanged, highs and lows around them
      const res = SIM.simulateShort(k.sim, k.H, k.n, k.seed), B = S.barsFromModel(res, k.s, k.seed);
      let bad = 0, diff = 0;
      for (let j = 0; j < B.c.length; j++) {
        if (B.h[j] < Math.max(B.o[j], B.c[j]) - 1e-12 || B.l[j] > Math.min(B.o[j], B.c[j]) + 1e-12) bad++;
        diff = Math.max(diff, Math.abs(B.c[j] - res.levels[j]));
      }
      const r = S.runPlans(B, k.H, k.opt);
      return { bad, diff, p_up: r.p_up, plans: r.plans };
    }
    if (k.kind === "real") {       // bootstrap of real days: every step is one whole real day
      const rel = S.realBars(k.d), B = S.barsFromReal(rel, k.n, k.T, k.seed, k.from, k.to);
      return { o: arr(B.o), h: arr(B.h), l: arr(B.l), c: arr(B.c), n: B.n, T: B.T, rel: { g: rel.g, h: rel.h, l: rel.l, c: rel.c } };
    }
    if (k.kind === "worst") { const rel = S.realBars(k.d); return { w: S.worstStretch(rel, k.len), c: rel.c, t: rel.t }; }
    if (k.kind === "corr") {
      const rel = S.realBars(k.d);
      return { cases: k.cases.map(([vH, v1, a, H, rho, beta]) => S.corrected(vH, v1, a, H, rho, beta)), usual: S.usualVar(rel, rel.c.length - 1) };
    }
    if (k.kind === "replay") return S.replay(k.bars, k.buyDay, k.opt);
    if (k.kind === "absbars") return S.absBars(k.P);
    if (k.kind === "accuracy") return S.accuracy(S.realBars(k.d), k.opt);
    if (k.kind === "helpers") return { cost: k.st.map((x) => S.sellCost(x)), weekdays: k.days.map(([a, b]) => S.weekdaysBetween(a, b)),
                                       levels: S.levels(k.lv) };
    throw new Error("unknown task " + k.kind);
  });
} else if (mode === "audit") {
  // the fixes of the December 2026 audit: one volatility for every card, price steps, missing-data gating, costs,
  // small samples (site/metrics.js, site/fees.js and the cards that use them)
  global.window = global.window || {};
  global.window.SITE = global.window.SITE || { isNum: (x) => typeof x === "number" && isFinite(x), esc: (x) => String(x == null ? "" : x),
    pct: (x, d = 1) => (typeof x === "number" && isFinite(x) ? (x * 100).toFixed(d) + "%" : "–"), growthOn: () => false };
  global.window.PLAIN = global.window.PLAIN || { term: (k, l) => l };
  const M = require(path.join(__dirname, "../../site/metrics.js"));
  global.window.METRICS = M;
  const F = require(path.join(__dirname, "../../site/fees.js"));
  global.window.FEES = F;
  require(path.join(__dirname, "../../site/sim.js"));
  require(path.join(__dirname, "../../site/invest.js"));
  require(path.join(__dirname, "../../site/pro.js"));
  require(path.join(__dirname, "../../site/quick.js"));
  const W = global.window;
  out = {};
  if (d.vol) out.vol = d.vol.map((r) => {
    const keys = ["1", "3", "5", "10", "21", "year"];
    return { volFor: Object.fromEntries(keys.map((k) => [k, M.volFor(r, k)])), volYear: M.volYear(r), volOwn: M.volOwn(r),
             sim: Object.fromEntries(keys.map((k) => [k, W.SIMUI.defaultVol(r, k, "period")])),
             simYear: W.SIMUI.defaultVol(r, "5", "year"), simOwn: W.SIMUI.defaultVol(r, "5", "own"),
             outlook: Object.fromEntries(W.INVEST.rowsAfterCosts(r).map((x) => [x.h, x.vol])) };
  });
  if (d.ticks) out.ticks = d.ticks.map((t) => {
    const r = { market: t.market, price: t.price, is_etf: !!t.etf, price_step: t.price_step };
    return { step: M.step(r), decimals: M.decimals(M.step(r)), shown: (t.values || []).map((x) => M.price(r, x)),
             snapped: (t.values || []).map((x) => M.price(r, x, { snap: true })),
             up: (t.values || []).map((x) => M.roundToStep(r, x, +1)), down: (t.values || []).map((x) => M.roundToStep(r, x, -1)),
             apart: (t.pairs || []).map(([a, b]) => M.apart(r, a, b)) };
  });
  if (d.checks) out.checks = d.checks.map((r) => { const cs = W.PRO.checks(r, r); const t = W.PRO.tally(cs);
    return { marks: Object.fromEntries(cs.map((x) => [x.q, x.m])), texts: Object.fromEntries(cs.map((x) => [x.q, x.v])), tally: t, line: W.PRO.tallyText(t) }; });
  if (d.fees) out.fees = d.fees.map((c) => {
    const mem = {}; F.useStorage({ getItem: (k) => (k in mem ? mem[k] : null), setItem: (k, v) => { mem[k] = String(v); }, removeItem: (k) => { delete mem[k]; } });
    const r = c.r, s0 = F.get(r);
    if (c.set) F.set(r, c.set);
    const s = F.get(r);
    return { defaults: s0, settings: s, isDefault: F.isDefault(r, s), roundTrip: F.roundTrip(r, s, c.value), breakeven: F.breakeven(r, s, c.S0),
             after: Object.fromEntries(["1", "5", "252"].map((h) => [h, F.afterCosts(r, h, s)])), tradeValue: F.tradeValue(r, s) };
  });
  if (d.rates) out.rates = d.rates.map(([p, n]) => M.rate(p, n));
  if (d.card) {                                      // the lines of the Quick-trade card: { m, g, row }, with the real history tables
    const QG = global.window.QUICKGRADE = require(path.join(__dirname, "../../site/quickgrade.js")), plain = (h) => String(h).replace(/<[^>]*>/g, "");
    global.window.LIVESCORE = require(path.join(__dirname, "../../site/livescore.js")) || global.window.LIVESCORE;
    require(path.join(__dirname, "../../site/quicktrade.js"));
    const market = W.LIVESCORE.state;                          // st: a state of the market in place of the real one
    const stats = JSON.parse(fs.readFileSync(path.join(__dirname, "../../scripts/quick_stats.json"), "utf8")), G = { history: stats, market: { HK: { state: "yearend" }, US: { state: "yearend" } } }; W.LIVESCORE._set(G);
    out.card = d.card.map(({ m, g, row, sc, st }) => (W.LIVESCORE.state = st ? () => st : market, { head: plain(W.QTUI.headline(g, 100, m, row, G)), record: plain(W.QTUI.recordPanel(m, G)), people: plain(W.QTUI.peoplePanel(m, G)), checks: g.plan && row.od ? W.QTUI.checks(g, { market: m, currency: m === "US" ? "USD" : "HKD", board_lot: m === "US" ? 1 : 100 }, row, G).map((x) => [x[0], plain(x[1]), plain(x[2])]) : null, two: plain(W.QTUI.twoQuestions(g, row, sc)), year: plain(W.QTUI.yearendHTML(g, row, m, G)), pill: W.LIVESCORE.pill(g.label, m) + W.QTUI.warnOf(g, m, G), known: Object.keys(W.QTUI.LABEL).sort().join() === QG.LABELS.slice().sort().join() }));
  }
  if (d.rise) {                                      // can it rise or drop: { r, row, S (the market's record), fees (the reader's own) }: the card's block, the list's cell and the cost line
    const QG = global.window.QUICKGRADE = require(path.join(__dirname, "../../site/quickgrade.js"));
    global.window.LIVESCORE = require(path.join(__dirname, "../../site/livescore.js")) || global.window.LIVESCORE;
    require(path.join(__dirname, "../../site/quicktrade.js"));
    out.rise = d.rise.map(({ r, row, S, fees }) => {
      const mem = {}; F.useStorage({ getItem: (k) => (k in mem ? mem[k] : null), setItem: (k, v) => { mem[k] = String(v); }, removeItem: (k) => { delete mem[k]; } });
      if (fees) F.set(r, fees);
      const g = W.QTUI.priced(row), G = { history: { markets: { [r.market]: S } }, ninety: require(path.join(__dirname, "../../scripts/ninety.json")) };
      g.own = W.QTUI.own(row, r);
      return { score: g.score, label: g.label, own: g.own, usual: g.cost.roundTrip, card: W.QTUI.riseHTML(g, r, row, G), cell: global.window.LIVESCORE.rise({ m: r.market, t: r.is_etf ? "ETF" : "S" }, row, G), cost: W.QTUI.costHTML(g, row.f), move: QG.moveOf(S, r, row) };
    });
  }
  if (d.goodboth) out.goodboth = d.goodboth.map((x) => W.QUICK.goodBoth(...x));
  if (d.nobuy) { global.window.QUICKGRADE = require(path.join(__dirname, "../../site/quickgrade.js")); out.nobuy = d.nobuy.map(([m, rows, G]) => W.QUICK.noBuy(m, rows, G, ["now", "now"])); }
  if (d.quickorder) { global.window.QUICKGRADE = require(path.join(__dirname, "../../site/quickgrade.js")); out.quickorder = d.quickorder.map(([rows, sort]) => W.QUICK.order(rows, sort, "1").map((r) => r.id)); }
  if (d.quick) out.quick = d.quick.map((q) => ({ live: W.QUICK.liveTable(q), backtest: W.QUICK.backtestTable(q) }));
  if (d.gate) out.gate = d.gate.map(([r, net]) => M.quickGate(r, net));
  if (d.rank) out.rank = d.rank.map((s) => M.rankText(s));
  if (d.liq) out.liq = d.liq.map(([r, dd, I]) => M.liquidity(r, dd, I));
} else if (mode === "quickgrade") {
  // the quick-trade score (site/quickgrade.js) on hand-made securities, and position sizes; the history tables are the
  // real ones (scripts/quick_stats.json)
  const QG = require(path.join(__dirname, "../../site/quickgrade.js"));
  const stats = JSON.parse(fs.readFileSync(path.join(__dirname, "../../scripts/quick_stats.json"), "utf8"));
  out = d.cases.map((c) => {
    const g = QG.grade(c.r, c.P, Object.assign({ stats }, c.ctx), c.fees);
    return { g, size: g && c.account ? QG.size(g, c.r, c.account, c.gap) : null };
  });
} else if (mode === "qgcall") {
  // calls of site/quickgrade.js functions: { calls: [{ fn, args }] }; "@stats", "@US" and "@HK" stand for the history
  // tables and for one market's part of them; a name that isn't a function gives that constant
  const QG = require(path.join(__dirname, "../../site/quickgrade.js"));
  const stats = JSON.parse(fs.readFileSync(path.join(__dirname, "../../scripts/quick_stats.json"), "utf8"));
  const named = { "@stats": stats, "@US": stats.markets.US, "@HK": stats.markets.HK };
  out = d.calls.map((c) => (typeof QG[c.fn] !== "function" ? QG[c.fn] : QG[c.fn](...(c.args || []).map((a) => (typeof a === "string" && a in named ? named[a] : a)))));
} else if (mode === "qgbuild") {
  // the nightly build (scripts/quick_grades.js) on a folder of hand-made securities
  const B = require(path.join(__dirname, "../../scripts/quick_grades.js"));
  const QG = require(path.join(__dirname, "../../site/quickgrade.js"));
  const items = B.load(d.dir), res = B.build(items, d.opts || {});
  out = { market: items.market, rows: res.rows.map((x, i) => {
    if (!x) return null;
    // what a page does with a stored row: price it again with the same costs
    const row = JSON.parse(JSON.stringify(B.row(x))), again = QG.finish(QG.fromRow(row), { roundTrip: row.cost.rt });
    return { id: x.id, row, direct: x.g.score, again: { score: again.score, label: again.label }, rs: items[i].rs, beta: items[i].beta };
  }) };
  // the place of each security in its market today
  const placed = Object.fromEntries(out.rows.filter(Boolean).map((x) => [x.id, x.row]));
  B.places(placed);
  out.monotonic = QG.monotonic(out.rows.filter(Boolean).map((x) => ({ score: x.row.g, label: x.row.v }))).length;
} else if (mode === "livecall") {
  // calls of scripts/live_grades.js functions: { calls: [{ fn, args }] }
  const G = require(path.join(__dirname, "../../scripts/live_grades.js"));
  out = d.calls.map((c) => G[c.fn](...c.args));
} else if (mode === "liveday") {
  // the updates of one trading day: { dir, market, stats, steps: [{ now, quotes, news, dir }] }; stats: other history tables than the real ones; every step reads the closing data again and
  // gets the file of the step before, as the 5-minute job does
  const A = require(path.join(__dirname, "../../scripts/quick_grades.js")), G = require(path.join(__dirname, "../../scripts/live_grades.js"));
  let old = null;
  out = d.steps.map((s) => { old = JSON.stringify(G.live(A.load(s.dir || d.dir, d.stats || null, { market: d.market }), d.market, s.quotes, s.news, old && JSON.parse(old), s.now)); return JSON.parse(old); });
} else if (mode === "livescore") {
  // the page's view of the live scores (site/livescore.js): { views: [{ G, D, ST, now, ids }] } -> per market the state, its text in both
  // wordings and its warnings; per security which row is the current one, how it changed, and what the list and the card show
  const LS = require(path.join(__dirname, "../../site/livescore.js")), L = require(path.join(__dirname, "../../site/lang.js"));
  const was = global.window;                                       // the short line above the list is drawn by the page of the list
  global.window = { LIVESCORE: LS, L, METRICS: require(path.join(__dirname, "../../site/metrics.js")), QUICKGRADE: require(path.join(__dirname, "../../site/quickgrade.js")), SITE: { isNum: (x) => typeof x === "number" && isFinite(x), esc: L.esc, pct: String }, PLAIN: { term: (k, l) => l } };
  require(path.join(__dirname, "../../site/quick.js"));
  const line = global.window.QUICK.standLine;
  global.window = was;
  out = d.views.map((v) => {
    LS._set(v.G, Object.assign({ US: null, HK: null }, v.D), v.ST || null);
    const now = v.now * 1000, real = Date.now;
    Date.now = () => now;                                          // the page asks the clock itself in some places
    try {
      const m = {}, ids = {};
      for (const k of ["US", "HK"]) { const o = LS.state(k, now); m[k] = Object.assign({}, o, { d: undefined, live: !!o.d, text: LS.stateText(o), warnings: LS.warnings(o), html: LS.stateHTML(k, now), line: line(k) }); }
      for (const id of v.ids || []) {
        const g = LS.row(id), t = LS.track(id);
        ids[id] = { row: g, track: t && { day: t.day, hi: t.lv.hi }, move: LS.buyMove(id), marks: LS.marks(id, g), update: g && g.lv ? LS.change(g, g.lv, "update") : null, close: g && g.lv ? LS.change(g, g.lv, "close") : null,
                    cell: LS.moveCell(id, g), price: LS.priceCell(id, g), spark: t ? LS.spark(t.lv, id.slice(0, 2), t.day) : "", chart: t ? LS.chart(t.lv, id.slice(0, 2), t.day) : "", list: t ? LS.listHTML(t.lv, id.slice(0, 2)) : "",
                    box: LS.boxHTML({ id, market: id.slice(0, 2), currency: id[0] === "U" ? "USD" : "HKD", is_etf: false }, g, (x) => x.toFixed(2)) };
      }
      return { markets: m, ids, day: LS.dayHTML((id) => `<a>${id}</a>`) };
    } finally { Date.now = real; }
  });
} else if (mode === "newsrules") {
  // the fixed news rules (scripts/news_rules.js): { items: [{ it, r, P }], ix: { US: prices }, H: headlines.json, feed: { made, full,
  // docs: { id: news/<id>.json } } }, or { told: [events], market }
  const NR = require(path.join(__dirname, "../../scripts/news_rules.js"));
  out = d.told ? d.told.map((e) => NR.told(e, d.market)) : NR.judge(Object.assign(d.items, { ix: d.ix, feed: d.feed ? { made: d.feed.made, now: Date.parse(d.feed.made) / 1000, full: d.feed.full, get: (id) => d.feed.docs[id] || null, lists: require(path.join(__dirname, "../../site/newsmath.js")).words() } : null }), d.H);
} else if (mode === "newsmath") {
  // the news formulas (site/newsmath.js): { count: [[headline, names]], lists: own word lists or nothing, points: [inputs], volume: [[hr, now, full]], heads: [[items, names, since, now]] }
  const NM = require(path.join(__dirname, "../../site/newsmath.js")), C = d.lists ? NM.compile(d.lists) : NM.words();
  out = { count: (d.count || []).map(([t, n]) => NM.count(t, n, C)), points: (d.points || []).map((x) => NM.points(x)), volume: (d.volume || []).map((x) => NM.volume(...x)), W: NM.W, max: NM.MAX,
          heads: (d.heads || []).map(([items, names, since, now]) => NM.headlines(items, names, C, since, now)), patterns: C.en.length + C.zh.length,
          graded: (d.graded || []).map((x) => NM.graded(...x)), before: (d.before || []).map((x) => NM.before(...x)), notes: (d.notes || []).map((x) => NM.headNote(...x)) };
} else if (mode === "newscard") {
  // the news card (site/news.js): { text: [x for text()], volume: [[doc, now]], items: [[item, now]], papers: [[filings, day's list, id]], count: [x for text()] }
  const NW = require(path.join(__dirname, "../../site/news.js"));
  out = { text: (d.text || []).map((x) => NW.text(x)), volume: (d.volume || []).map((x) => NW.volume(...x)), items: (d.items || []).map((x) => NW.itemHTML(...x)), papers: (d.papers || []).map((x) => NW.papers(...x)), count: (d.count || []).map((x) => NW.count(x)), topicMax: NW.TOPIC_MAX };
} else if (mode === "brief") {
  // the Trading Signals Brief (site/brief.js): { cards: [x for build()], stamps: [[market, day, live time or null, now]], heads: [rows] }
  const BF = require(path.join(__dirname, "../../site/brief.js")), LV = require(path.join(__dirname, "../../site/live.js")), QG = require(path.join(__dirname, "../../site/quickgrade.js"));
  out = { cards: (d.cards || []).map((x) => { const b = BF.build(x); return b && Object.assign(b, { again: JSON.stringify(BF.build(JSON.parse(JSON.stringify(x)))) === JSON.stringify(b), html: BF.cardHTML(b, "", x) }); }),
          stamps: (d.stamps || []).map(([m, day, live, now]) => BF.stamp(m, QG.dayOf(day), live ? new Date(live) : null, LV.session(m, new Date(now)), (t) => LV.zone(m, t).abbr)),
          heads: (d.heads || []).map((r) => BF.headline(r)),
          ...(d.test ? { test: BF.TEST, verdicts: Object.fromEntries(["US", "HK"].map((m) => [m, Object.fromEntries(["ma", "boll", "vol", "lvl"].map((k) => [k, Object.fromEntries(Object.entries(BF.TEST[m][k]).map(([l, q]) => [l, BF.verdict(q)]))]))])) } : {}) };
} else if (mode === "cards" || mode === "lessons") {
  // functions of the tabs Trade, 1 year, Company and Score and of the math page by name: [["SIMPLE", "check", [arguments]], ...]
  global.window.SITE = { isNum: (x) => typeof x === "number" && isFinite(x), esc: (x) => String(x == null ? "" : x), pct: (x, n = 1) => (typeof x === "number" && isFinite(x) ? (x * 100).toFixed(n) + "%" : "–"), growthOn: () => false };
  global.window.PLAIN = { term: (k, pro, plain) => global.window.L(pro, plain || pro) };
  global.window.CALENDAR = require(path.join(__dirname, "../../site/calendar.js")); global.window.LIVE = require(path.join(__dirname, "../../site/live.js"));
  if (Array.isArray(d) && d[0] && d[0][0] === "ROWS") { const rows = d.shift()[1]; global.window.SITE.row = (id) => rows[id]; }           // [["ROWS", { id: line of the list }], ...]
  for (const f of ["pagecore", "metrics", "fees", "simcore", "sellcore", "words", "simple", "sim", "invest", "pro", "equations", "quickgrade", "school", "scoreboard"]) { const m = require(path.join(__dirname, `../../site/${f}.js`)); if (f === "metrics") global.window.METRICS = m; if (f === "fees") global.window.FEES = m; if (f === "sellcore") global.window.SELLCORE = m; if (f === "pagecore") global.window.PAGECORE = m; if (f === "quickgrade") global.window.QUICKGRADE = m; }
  // lessons: { records, ctx: { US, HK } } -> per record every lesson of the math page, and the numbers several lessons share with their words
  const SC = global.window.SCHOOL, scope = (r) => Object.fromEntries(Object.entries(SC.SCOPE).map(([k, [v, d, w]]) => { const x = v(r); return [k, { v: typeof x === "number" && isFinite(x) ? x : null, d, words: typeof w === "function" ? w(r) : w }]; }));
  if (mode === "lessons") out = d.records.map((r) => ({ id: r.id, scope: scope(r), dupont: SC.dupont(r), lessons: SC.lessons(r).map((l) => ({ id: l.id, eqs: l.eqs, title: l.title, html: SC.render(l.id, r, d.ctx[r.market]) })) }));
  else out = d.map(([o, f, a]) => { const r = o.split(".").reduce((x, k) => x[k], global.window)[f](...(a || [])); return r === undefined ? null : r; });
} else if (mode === "rng") {
  const R = SIM.makeRng(d.seed), u = [], z = [], t = [], p = [];
  for (let i = 0; i < d.n; i++) { u.push(R()); z.push(R.normal()); t.push(R.t(d.nu)); p.push(R.poisson(d.lam)); }
  out = { u, z, t, p };
}
fs.writeFileSync(outp, JSON.stringify(out));
