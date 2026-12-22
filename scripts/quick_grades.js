// The quick-trade score (site/quickgrade.js) for every security, written to <data>/quick_grades.json for the Quick
// trades page and the stock pages. Run after the data is in place: node scripts/quick_grades.js build/data
//
// Each security's planned trade is played out on past weeks: its own (same kind of trend as today) and every other
// security's in the same market and the same kind of trend (the pool). The weight on its own history comes from how
// much securities' true average results really differ (tau^2, method of moments: the spread of own-history averages
// around the pool, minus the part sampling noise alone would give). Uses the site's default trading costs, so every
// reader sees the same ranking; a stock page prices it again with the reader's own costs.
const fs = require("fs");
const path = require("path");
const QG = require(path.join(__dirname, "../site/quickgrade.js"));
const isNum = (x) => typeof x === "number" && isFinite(x);
const H4 = 4 * QG.H;
const yearOf = (day) => new Date(day * 86400000).getUTCFullYear();

function load(dir) {
  const read = (p) => { try { return JSON.parse(fs.readFileSync(path.join(dir, p), "utf8")); } catch (e) { return null; } };
  const index = read("index.json") || [];
  const items = [];
  // the short-term model's out-of-sample test per market (data/quick.json), to decide where its rank may count
  const qk = (read("quick.json") || {}).quick || {};
  items.model = Object.fromEntries(Object.entries(qk).map(([m, q]) => [m, QG.modelEvidence(q)]));
  for (const it of index) {
    const fid = it.id.replace(":", "_");
    const r = read(`stocks/${fid}.json`), P = read(`prices/${fid}.json`), I = read(`intraday/${fid}.json`);
    let c = null;
    try { c = r && P ? QG.core(r, P, I) : null; } catch (e) { c = null; }
    items.push({ it, r, P, c });
  }
  // where the model counts, the size of its edge: c = g ÷ (0.45 × the median risk share of the market's company shares)
  for (const [m, ev] of Object.entries(items.model)) {
    const risks = items.filter((x) => x.c && x.r && x.r.market === m && QG.modelRank(x.r) != null && x.c.plan && x.c.plan.entry > x.c.plan.stop)
      .map((x) => (x.c.plan.entry - x.c.plan.stop) / x.c.plan.entry).sort((a, b) => a - b);
    const n = risks.length;
    ev.medianRisk = n ? (n % 2 ? risks[(n - 1) / 2] : (risks[n / 2 - 1] + risks[n / 2]) / 2) : null;
    ev.c = ev.ok ? QG.modelScale(ev.g, ev.medianRisk) : null;
  }
  return items;
}

// items from load(); opts.cutoff: use only test weeks that start before this day (days since 1970), for an
// out-of-sample check; opts.web: { id: { checked: "web", items: [...] } } news checked by hand
function build(items, opts) {
  const o = opts || {};
  const cut = isNum(o.cutoff) ? o.cutoff : Infinity;
  // every test week, grouped by market (each tagged with its short-term state)
  const count = {}, states = {};
  let dmin = Infinity, dmax = -Infinity;
  items.forEach(({ r, c }) => { if (c) for (const t of c.trials) if (t.t < cut) { count[r.market] = (count[r.market] || 0) + 1; dmin = Math.min(dmin, t.t); dmax = Math.max(dmax, t.t); if (!(t.b in states)) states[t.b] = Object.keys(states).length; } });
  const G = {};
  for (const m of Object.keys(count)) G[m] = { paths: new Float64Array(count[m] * H4), owner: new Int32Array(count[m]), day: new Int32Array(count[m]), state: new Int16Array(count[m]), n: 0, R: new Float64Array(count[m]) };
  items.forEach(({ r, c }, i) => {
    if (!c) return;
    const g = G[r.market];
    for (const t of c.trials) {
      if (!(t.t < cut)) continue;
      g.paths.set(t.path, g.n * H4); g.owner[g.n] = i; g.day[g.n] = t.t; g.state[g.n] = states[t.b]; g.n++;
    }
  });
  const span = isFinite(dmax) ? dmax - dmin + 1 : 1;
  const split = dmax - 365;                                   // the last year of test weeks, against the years before
  const aSum = new Float64Array(span), aCnt = new Int32Array(span);      // every security that week: the market average
  const pSum = new Float64Array(span), pCnt = new Int32Array(span), xSum = new Float64Array(span);   // the pool that week: result, and edge
  const zSum = new Float64Array(span), zCnt = new Int32Array(span);   // that week: target first - p* x (target or stop first)
  const clustered = (sum, cnt, minN) => {
    const wk = [];
    for (let d = 0; d < span; d++) if (cnt[d] >= minN) wk.push(sum[d] / cnt[d]);
    if (wk.length < 3) return { se: null, weeks: wk.length };
    const m = wk.reduce((a, b) => a + b, 0) / wk.length;
    return { se: Math.sqrt(wk.reduce((a, b) => a + (b - m) ** 2, 0) / (wk.length - 1) / wk.length), weeks: wk.length };
  };
  const res = items.map(({ r, c }, i) => {
    if (!c) return null;
    const g = G[r.market], si = states[c.state];
    const ks = c.plan.ks, kt = c.plan.kt;
    if (!g || si === undefined || !(ks > 0 && kt > 0 && isFinite(ks) && isFinite(kt))) return { own: null, pool: null };
    // pass 1: this trade on every week of every security in the market, and each week's market average
    aSum.fill(0); aCnt.fill(0);
    for (let j = 0; j < g.n; j++) { const R = QG.result(g.paths, ks, kt, j * H4); g.R[j] = R; const d = g.day[j] - dmin; aSum[d] += R; aCnt[d]++; }
    // pass 2: weeks in the same state: its own and the pool's, each result and its edge over that week's average
    const own = QG.newTally(), pool = QG.newTally(), oe = { n: 0, s: 0, s2: 0 }, pe = { n: 0, s: 0, s2: 0 };
    const ys = {}, yw = {};                                   // the pool's edge by calendar year, and weeks per year
    // the break-even p of p x reward - (1 - p) x risk after the site's default costs
    const E = c.plan.entry, risk = E - c.plan.stop, reward = c.plan.target - E, pB = (risk + E * QG.costs(r).roundTrip) / (reward + risk);
    const tR = kt / ks - 1e-12;
    pSum.fill(0); pCnt.fill(0); xSum.fill(0); zSum.fill(0); zCnt.fill(0);
    let zTot = 0, zN = 0;
    // the same numbers in two periods (before / within the last year), to see whether its own difference from the pool repeats
    const per = [[0, 0, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0]];   // [own R sum, n, own edge sum], ... per period x (own, pool)
    const P2 = (o, k) => per[o * 2 + k];
    for (let j = 0; j < g.n; j++) {
      if (g.state[j] !== si) continue;
      const k2 = g.day[j] >= split ? 1 : 0, ow = g.owner[j] === i ? 0 : 1, a2 = P2(ow, k2), ex2 = g.R[j] - aSum[g.day[j] - dmin] / aCnt[g.day[j] - dmin];
      a2[0] += g.R[j]; a2[1]++; a2[2] += ex2;
      const d = g.day[j] - dmin, ex = g.R[j] - aSum[d] / aCnt[d];
      const Rj = g.R[j], z = (Rj >= tR ? 1 : 0) - pB * (Rj >= tR || Rj <= -1 + 1e-12 ? 1 : 0);
      zSum[d] += z; zCnt[d]++; zTot += z; zN++;
      if (g.owner[j] === i) { QG.play(own, g.paths, ks, kt, j * H4); oe.n++; oe.s += ex; oe.s2 += ex * ex; }
      else {
        const R = QG.play(pool, g.paths, ks, kt, j * H4); pe.n++; pe.s += ex; pe.s2 += ex * ex; pSum[d] += R; pCnt[d]++; xSum[d] += ex;
        const y = yearOf(g.day[j]); (ys[y] = ys[y] || [0, 0])[0] += ex; ys[y][1]++;
      }
    }
    const stat = (e) => (e.n ? { n: e.n, mean: e.s / e.n, sd: e.n > 1 ? Math.sqrt(Math.max(0, (e.s2 - e.n * (e.s / e.n) ** 2) / (e.n - 1))) : null } : null);
    const cR = clustered(pSum, pCnt, 3), cX = clustered(xSum, pCnt, 3);
    // the standard error of the average z, clustered by week (the sandwich formula: weeks are the independent units)
    let zse = null;
    if (zN > 30) { const zm = zTot / zN; let ss = 0; for (let d = 0; d < span; d++) if (zCnt[d]) ss += (zSum[d] - zCnt[d] * zm) ** 2; zse = Math.sqrt(ss) / zN; }
    // how much the edge of this state moves from year to year beyond chance (an edge can fade or flip): the spread of
    // the yearly averages minus the part the sampling error of a year's average alone would give
    for (let d = 0; d < span; d++) if (pCnt[d] >= 3) { const y = yearOf(d + dmin); yw[y] = (yw[y] || 0) + 1; }
    const yrs = Object.keys(ys).filter((y) => ys[y][1] >= 30 && yw[y] >= 8);
    let regimeVar = 0;
    if (yrs.length >= 3 && isNum(cX.se)) {
      const mY = yrs.map((y) => ys[y][0] / ys[y][1]), mm = mY.reduce((a, b) => a + b, 0) / mY.length;
      const between = mY.reduce((a, b) => a + (b - mm) ** 2, 0) / (mY.length - 1);
      const sampling = yrs.reduce((a, y) => a + cX.se ** 2 * cX.weeks / yw[y], 0) / yrs.length;
      regimeVar = Math.max(0, between - sampling);
    }
    const diff = (k, col) => { const o = P2(0, k), q = P2(1, k); return o[1] >= 5 && q[1] >= 30 ? o[col] / o[1] - q[col] / q[1] : null; };
    const rep2 = { r: [diff(0, 0), diff(1, 0)], e: [diff(0, 2), diff(1, 2)] };
    return { own: QG.summary(own), pool: QG.summary(pool), ownEdge: stat(oe), poolEdge: stat(pe), sePool: cR.se, seEdge: cX.se, weeks: cR.weeks, regimeVar, zse, zMean: zN ? zTot / zN : null, zN, rep2,
             years: Object.fromEntries(yrs.map((y) => [y, Math.round(1e4 * ys[y][0] / ys[y][1]) / 1e4])) };
  });
  // how much securities really differ, per market: only the part of a security's own difference from the pool that
  // repeats in a later period counts (the average of earlier gap x last-year gap; noise in two separate periods does not
  // repeat, so it averages out). The usual one-period estimate (spread of the gaps minus sampling noise) is kept for
  // reference; it counts noise that never repeats.
  const tau2 = {}, tauInfo = {};
  for (const m of ["US", "HK"]) {
    for (const [key, ok, pk, rk] of [["result", "own", "pool", "r"], ["edge", "ownEdge", "poolEdge", "e"]]) {
      const d2 = [], v = [], cross = [];
      items.forEach(({ r }, i) => {
        const x = res[i];
        if (!x || r.market !== m) return;
        if (x[ok] && x[pk] && x[ok].n >= 10 && isNum(x[ok].sd)) { d2.push((x[ok].mean - x[pk].mean) ** 2); v.push(x[ok].sd ** 2 / x[ok].n); }
        const rr2 = x.rep2 && x.rep2[rk];
        if (rr2 && isNum(rr2[0]) && isNum(rr2[1])) cross.push(rr2[0] * rr2[1]);
      });
      const md2 = d2.length ? d2.reduce((a, b) => a + b, 0) / d2.length : 0, mv = v.length ? v.reduce((a, b) => a + b, 0) / v.length : 0;
      const cov = cross.length ? cross.reduce((a, b) => a + b, 0) / cross.length : 0;
      const seCov = cross.length > 2 ? Math.sqrt(cross.reduce((a, b) => a + (b - cov) ** 2, 0) / (cross.length - 1) / cross.length) : null;
      tau2[m + ":" + key] = Math.max(0, cov);
      tauInfo[m + ":" + key] = { securities_repeat: cross.length, repeat_cov: cov, repeat_cov_se: seCov, tau2: tau2[m + ":" + key],
                                 one_period: { securities: d2.length, mean_sq_gap: md2, mean_noise: mv, tau2: Math.max(0, md2 - mv) } };
    }
  }
  // the grade
  const rows = items.map(({ it, r, P, c }, i) => {
    if (!c) return null;
    const x = res[i] || {};
    let est = x.pool ? QG.blend(x.own, x.pool, tau2[r.market + ":result"] || 0, x.sePool) : null;
    if (est) { est.edge = QG.blendMean(x.ownEdge, x.poolEdge, tau2[r.market + ":edge"] || 0, x.seEdge, x.regimeVar); est.zse = x.zse; }
    let g = null;
    const model = ((o.model || items.model || {})[r.market]) || null;
    try { g = QG.grade(r, P, null, { core: c, est, web: o.web && o.web[r.id], model }); } catch (e) { g = null; }
    return g ? { id: r.id, it, r, c, g, own: x.own, pool: x.pool, ownEdge: x.ownEdge, poolEdge: x.poolEdge, sePool: x.sePool, seEdge: x.seEdge, weeks: x.weeks, regimeVar: x.regimeVar, years: x.years, zse: x.zse, zMean: x.zMean, zN: x.zN } : null;
  });
  return { rows, tau2, tauInfo, groups: Object.fromEntries(Object.entries(G).map(([k, g]) => [k, g.n])), states: Object.keys(states) };
}

const r4 = (x) => (isNum(x) ? Math.round(x * 1e4) / 1e4 : null);
const r6 = (x) => (isNum(x) ? +x.toPrecision(6) : null);
const r1 = (x) => (isNum(x) ? Math.round(x * 10) / 10 : null);

// one row of quick_grades.json: what the pages show and what they need to price it again with a reader's costs
function row(x) {
  const g = x.g, c = x.c, p = g.plan, f = c.x, e = g.est || {};
  return {
    g: g.score, v: g.label, raw: g.raw, cap: g.cap,
    sub: Object.fromEntries(Object.entries(g.subs).map(([k, v]) => [k, r4(v)])),   // the stock page re-prices from these: keep the precision
    plan: { e: r6(p.entry), lo: r6(p.entryLo), s: r6(p.stop), t: r6(p.target), rr: r4(p.rr), ks: r4(p.ks), kt: r4(p.kt), sw: p.stopWhy, tw: p.targetWhy },
    est: g.est ? { n: e.n, np: e.nPool, w: r4(e.w), pt: r4(e.pt), ps: r4(e.ps), pn: r4(e.pn), rt: r4(e.Rt), rs: r4(e.Rs), rn: r4(e.Rn), m: r4(e.mean), sd: r4(e.sd), om: r4(e.ownMean), pm: r4(e.poolMean), zse: r6(e.zse),
                   edge: e.edge ? { m: r4(e.edge.mean), sd: r4(e.edge.sd), w: r4(e.edge.w), om: r4(e.edge.ownMean), pm: r4(e.edge.poolMean), se: r4(e.edge.sePool),
                                    rv: r6(e.edge.regimeVar), yrs: x.years || null } : null } : null,
    ev: { evr: r4(g.evR), evps: r6(g.evPS), p: r4(g.p), evu: r6(g.evUser), evug: r6(g.evUserGross), pb: r4(g.pBreak), p0: r4(g.p0), pp: r4(g.probPos), rrn: r4(g.rrNet), cps: r6(g.costPS),
          edge: r4(g.edgeNet), pe: r4(g.probEdge), cr: r4(g.costR), pu: r4(g.probUser), evur: r4(g.evUserR) },
    f: { atr: r6(f.atr), atrp: r4(f.atrPct), to: Math.round(f.turnover || 0), tousd: Math.round(c.usd || 0), sp: r4((x.r.short_term || {}).spread), em: r4(c.empty),
         s20: r6(f.sma20), s20p: r6(f.sma20prev), s50: r6(f.sma50), rsi: r4(f.rsi), r5: r4(f.ret5), r20: r4(f.ret20), hi: r6(f.high20), lo: r6(f.low10),
         cr: r4(g.costRatio), sig5: r4(c.sig5), tn: r1(c.Tn), sps: r1(c.Sp) },
    tr: { pts: c.trend.points, b: c.bucket, st: c.state, up: c.trend.up, ob: c.trend.overbought,
          cs: r1(g.trend && g.trend.chart), mr: g.trend ? g.trend.rank : null, mu: !!(g.trend && g.trend.used),
          ec: g.trend ? r6(g.trend.edgeChart) : null, me: g.trend ? r6(g.trend.edgeModel) : null,
          md: ((((x.r.short_term || {}).quick_score) || {}).drivers || []).map((d) => [d.text, d.up ? 1 : 0, d.f]).slice(0, 3) },   // text, direction, signal
    news: { s: g.news.score, rw: g.news.resultsInWindow, ch: g.news.checked, items: g.news.items },
    cost: { b: r6(g.cost.buy), s: r6(g.cost.sell), rt: r6(g.cost.roundTrip) },
    gates: g.gates, hard: g.hard, lev: c.lev, d: c.asOf,
  };
}

if (require.main === module) {
  const dir = process.argv[2] || "build/data";
  const t0 = Date.now();
  const items = load(dir);
  // news checked by hand (scripts/news_checks.json): applied for 7 days after the check, then dropped
  let web = {};
  try {
    const nc = JSON.parse(fs.readFileSync(path.join(__dirname, "news_checks.json"), "utf8"));
    const last = Math.max(...items.filter((x) => x.c).map((x) => x.c.x.day));
    const on = Math.round(Date.parse(nc.checked_on + "T00:00:00Z") / 86400000);
    if (isFinite(on) && last - on <= 7 && last - on >= -1) for (const [id, v] of Object.entries(nc.securities || {})) web[id] = Object.assign({ checked: "web" }, v);
  } catch (e) { web = {}; }
  const B = build(items, { web });
  const rows = {}, counts = { Buy: 0, Watch: 0, Avoid: 0, none: 0 };
  B.rows.forEach((x, i) => { if (!x) { counts.none++; return; } rows[items[i].it.id] = row(x); counts[x.g.label]++; });
  const bad = QG.monotonic(Object.values(rows).map((x) => ({ score: x.g, label: x.v })));
  if (bad.length) { console.error("label order check failed", bad.slice(0, 3)); process.exit(1); }
  const out = {
    generated: new Date().toISOString(), version: 2, horizon_days: QG.H, weights: QG.W, ranges: { Buy: [QG.BUY, 100], Watch: [QG.WATCH, QG.BUY - 1], Avoid: [0, QG.WATCH - 1] },
    caps: { gate: QG.CAP_GATE, hard: QG.CAP_HARD }, rr_min: QG.RR_MIN, p_edge: QG.P_EDGE, tau2: B.tau2, tau_info: B.tauInfo, pool_weeks: B.groups,
    model: items.model || {},
    costs: "the site's default trading costs (spread estimate, fees and stamp duty)",
    news: "site data (results dates estimated from past report dates; past ex-dividend weeks), plus news checked by hand for some securities (scripts/news_checks.json, kept for 7 days)",
    news_checked: Object.keys(web).length,
    counts, rows,
  };
  fs.writeFileSync(path.join(dir, "quick_grades.json"), JSON.stringify(out));
  console.log(`quick-trade grades: ${Object.keys(rows).length} securities in ${((Date.now() - t0) / 1000).toFixed(1)}s`, JSON.stringify(counts), "tau2", JSON.stringify(B.tau2));
}

module.exports = { load, build, row };
