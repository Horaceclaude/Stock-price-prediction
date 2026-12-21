/* Quick-trade grade: is this security a reasonable trade for 1 day to 1 week? Long trades only (buy, then sell).

   Six scores out of 10, and a total out of 100:
   - liquidity: the typical day's value traded and the gap between buyers' and sellers' prices;
   - volatility: the typical day's range (ATR) against the trading costs it has to beat, and against recklessness;
   - trend: price against its 20- and 50-day averages, their direction, the last month's move, not overbought;
   - levels: whether the chart gives a clear entry, a stop under a recent low and a target under a recent high;
   - events: results expected (or a dividend likely to go ex) within the week;
   - reward for the risk: the trade (entry, stop, target) played out on 4,000 possible next weeks from the site's own
     short-term model, with orders filling as real ones do (site/sellcore.js) and every trading cost paid; the
     expected result is measured in units of the money at risk.
   Verdict: "Reasonable trade" only when every condition holds: an expected gain after costs of at least a tenth of
   the money at risk (smaller edges are inside the model's own error: the market's normal drift alone gives most
   stocks a tiny positive figure), at least 1.5 : 1 after costs, liquid, enough but not reckless movement, an
   up-trend, no results due within the week, adequate model confidence, not a leveraged fund. "Watch" when it is
   close (liquid, up-trend, about break-even after costs): what would have to change is listed. "Avoid" otherwise,
   with the main reason. It never forces a pick: on most days few or no securities pass.

   Pure functions. The stock page and the nightly build (scripts/quick_grades.js) both use this file. */
(function (root) {
  "use strict";
  const node = typeof module !== "undefined" && module.exports;
  const M = node ? require("./metrics.js") : root.METRICS;
  const SIM = node ? require("./simcore.js") : root.SIMCORE;
  const SC = node ? require("./sellcore.js") : root.SELLCORE;
  const IND = node ? require("./indicators.js") : root.IND;
  const isNum = (x) => typeof x === "number" && isFinite(x);
  const clamp = (x, a, b) => Math.min(b, Math.max(a, x));

  const H = 5;                       // one week of trading days
  const PATHS = 4000;
  const PEG = 7.8;                   // HK dollars per US dollar (the peg: 7.75-7.85), to compare turnover across markets
  const W = { liquidity: 0.15, volatility: 0.15, trend: 0.15, levels: 0.15, events: 0.10, reward: 0.30 };
  const EDGE_R = 0.10;               // the smallest expected gain after costs, in units of the money at risk, worth a trade
  const NAMES = { liquidity: "Liquidity", volatility: "Volatility", trend: "Trend", levels: "Clear levels", events: "Events this week", reward: "Reward for the risk" };

  // ------------------------------------------------------------------ chart facts from the daily bars
  function facts(d) {
    if (!d || !d.c || d.c.length < 60) return null;
    const k0 = Math.max(0, d.c.length - 300);
    const c = d.c.slice(k0), h = d.h.slice(k0), l = d.l.slice(k0), v = (d.v || []).slice(k0);
    const n = c.length, k = n - 1;
    const atr = IND.atr(h, l, c, 14), s20 = IND.sma(c, 20), s50 = IND.sma(c, 50), rsi = IND.rsi(c, 14);
    const tv = [];
    for (let i = Math.max(0, n - 20); i < n; i++) if (isNum(c[i]) && isNum(v[i])) tv.push(c[i] * v[i]);
    return {
      close: c[k], atr: atr[k], atrPct: atr[k] / c[k], sma20: s20[k], sma20prev: s20[k - 5], sma50: s50[k], rsi: rsi[k],
      ret5: c[k] / c[k - 5] - 1, ret20: c[k] / c[k - 20] - 1,
      low10: Math.min(...l.slice(n - 10)), high20: Math.max(...h.slice(n - 20)), turnover: M.median(tv), day: d.t[d.t.length - 1],
    };
  }

  // ------------------------------------------------------------------ costs: half the spread + fees, each way
  // defaults are the site's published assumptions (the nightly ranking uses them); a reader's own settings
  // (site/fees.js) can be passed as { exchange, brokerage, minComm, value }
  function costs(r, fs) {
    const st = r.short_term || {}, half = (isNum(st.spread) ? st.spread : (r.market === "HK" ? 0.001 : 0.0005)) / 2;
    let fee = isNum(st.fees_per_side) ? st.fees_per_side : (r.market === "HK" ? 0.0014 : 0.00002);
    if (fs && isNum(fs.exchange)) {
      const v = isNum(fs.value) && fs.value > 0 ? fs.value : 10000;
      fee = fs.exchange + Math.max(fs.minComm || 0, (fs.brokerage || 0) * v) / v;
    }
    return { buy: half + fee, sell: half + fee, roundTrip: 2 * (half + fee) };
  }

  // ------------------------------------------------------------------ the plan: entry, stop, target
  function plan(r, x) {
    const A = x.atr, E = M.snap(r.price, M.step(r));
    let clarity = 10, S = x.low10 - 0.25 * A, stopWhy = "a quarter of a typical day's range under the lowest price of the last 10 trading days";
    if (E - S < 0.75 * A) { S = E - A; stopWhy = "one typical day's range (ATR) under the entry: the recent low is too close to use"; clarity -= 2; }
    else if (E - S > 2.5 * A) { S = E - 1.5 * A; stopWhy = "1.5 typical day's ranges under the entry: the recent low is too far away for a week's trade"; clarity -= 3; }
    S = M.roundToStep(r, S, -1);
    const risk = E - S;
    let T, targetWhy;
    const top = x.high20 - 0.1 * A;
    if (top - E >= 2 * risk) { T = E + 2 * risk; targetWhy = "twice the risk above the entry, under the 20-day high (a level a week can reach)"; }
    else if (top - E >= 1.5 * risk) { T = top; targetWhy = "just under the highest price of the last 20 trading days"; }
    else if (E >= x.high20 - 0.25 * A) { T = E + 2 * risk; targetWhy = "twice the risk above the entry: the price is at its 20-day high, so there is no recent level above it"; clarity -= 2; }
    else { T = top; targetWhy = "just under the 20-day high, which is less than 1.5 times the risk away: the price is pressing against it"; clarity -= 5; }
    T = M.roundToStep(r, T, -1);
    if (!(T > E)) T = M.roundToStep(r, E + M.step(r), +1);
    const entryLo = M.roundToStep(r, Math.max(E - 0.25 * A, S + 0.5 * risk), +1);
    return { entry: E, entryLo: Math.min(entryLo, E), stop: S, target: T, rr: (T - E) / (E - S), stopWhy, targetWhy, clarity: clamp(clarity, 0, 10) };
  }

  // ------------------------------------------------------------------ the trade on 4,000 possible next weeks
  function simulate(r, P, p, cost, paths) {
    const st = r.short_term || {}, sim = st.sim;
    if (!sim || !sim.h || !sim.h[String(H)] || !(p.stop > 0)) return null;
    // the same volatility correction as the When-to-sell tool (tested on 1,058 stocks for touch chances)
    const rel = SC.realBars(P.d);
    const usual = SC.usualVar(rel, rel.c.length - 1), rho = SC.persistence(sim.garch), v1 = sim.h["1"] ? sim.h["1"].var : null;
    const c = usual && v1 ? SC.corrected(sim.h[String(H)].var, v1, usual, H, rho) : null;
    const use = c ? Object.assign({}, sim, { garch: sim.garch ? Object.assign({}, sim.garch, { var0: c.v1 }) : sim.garch,
                                            h: Object.assign({}, sim.h, { [String(H)]: Object.assign({}, sim.h[String(H)], { var: c.vH }) }) }) : sim;
    const seed = SIM.hashSeed(r.id + ":quickgrade");
    const res = SIM.simulateShort(use, H, paths || PATHS, seed);
    const share = st.gaps && isNum(st.gaps.share_of_variance) ? st.gaps.share_of_variance : 0.35;
    const B = SC.barsFromModel(res, share, seed);
    const E = p.entry;
    // the short-term model's paths already earn the expected total return (dividends included): none added
    const out = SC.runPlans(B, H, { S0: E, shares: 1, ref: E, stop: (E - p.stop) / E, take: (p.target - E) / E, peak0: E,
                                    cost: cost.sell, divDaily: 0, paid: E, raw: true });
    const vals = out.raw.bracket, n = vals.length, tCash = p.target * (1 - cost.sell), sCash = p.stop * (1 - cost.sell);
    let nt = 0, ns = 0, sum = 0;
    for (let i = 0; i < n; i++) { const v = vals[i]; sum += v; if (v >= tCash * (1 - 1e-9)) nt++; else if (v <= sCash * (1 + 1e-9)) ns++; }
    const outlay = E * (1 + cost.buy), ev = sum / n / outlay - 1, riskPct = (outlay - sCash) / outlay;
    return { pTarget: nt / n, pStop: ns / n, pNeither: 1 - (nt + ns) / n, ev, riskPct, evR: ev / riskPct,
             rrNet: (tCash - outlay) / (outlay - sCash), volCorrected: !!c, paths: n };
  }

  // ------------------------------------------------------------------ events within the week
  const dayISO = (t) => new Date(t * 86400000).toISOString().slice(0, 10);
  function events(r, P, day) {
    const st = r.short_term || {}, notes = [];
    let score = 10;
    const n = st.results_in_trading_days;
    if (st.next_results_date && isNum(n) && n >= 0) {
      if (n <= H) { score = 2; notes.push(`results expected around ${st.next_results_date} (about ${n} trading day${n === 1 ? "" : "s"} away): the price can jump`); }
      else if (n <= 2 * H) { score = 7; notes.push(`results expected around ${st.next_results_date}, just after the week`); }
    }
    // a dividend that went ex in this same week of the year in one of the last 3 years (a pattern, not a confirmed date)
    let past = null;
    for (const [t, amt] of (P && P.div) || []) {
      for (let y = 1; y <= 3; y++) { const s = t + Math.round(365.25 * y); if (s >= day - 2 && s <= day + 9 && amt > 0) past = t; }
    }
    if (past !== null) { score = Math.max(0, score - 2); notes.push(`possible ex-dividend: one went ex on ${dayISO(past)}, the same week of an earlier year (not a confirmed date)`); }
    return { score, notes, exDivHint: past !== null ? dayISO(past) : null };
  }

  // ------------------------------------------------------------------ the grade
  function grade(r, P, I, opt) {
    const o = opt || {};
    const x = P && P.d ? facts(P.d) : null;
    if (!r || !x || !isNum(x.atr) || !isNum(x.sma50) || !(r.price > 0)) return null;
    const st = r.short_term || {}, cost = costs(r, o.fees);
    const lev = !!(r.etf && r.etf.leveraged_inverse), stale = (r.stale_days || 0) > 1;
    // liquidity: turnover on a log scale (US$100K = 0 ... US$100M = 10) and the spread (0 = 10 ... 1% = 0)
    const usd = r.currency === "HKD" ? x.turnover / PEG : x.turnover;
    const liq = M.liquidity(r, P.d, I);
    const T = isNum(usd) && usd > 0 ? clamp((Math.log10(usd) - 5) * 10 / 3, 0, 10) : 0;
    const Sp = clamp(10 * (1 - (st.spread || 0) / 0.01), 0, 10);
    let L = 0.5 * T + 0.5 * Sp - (isNum(liq.empty) && liq.empty >= 0.2 ? 2 : 0);
    if (stale) L = Math.min(L, 2);
    L = clamp(L, 0, 10);
    // volatility: the typical day's range in a sweet spot (1.5-4%), and at least 5 times the round trip cost
    const a = x.atrPct, k = a / cost.roundTrip;
    const sweet = a <= 0.005 ? 0 : a < 0.015 ? (a - 0.005) / 0.01 * 10 : a <= 0.04 ? 10 : a < 0.10 ? (0.10 - a) / 0.06 * 10 : 0;
    let V = Math.min(sweet, clamp((k - 1) * 2.5, 0, 10));
    if (lev) V = Math.min(V, 5);
    // trend (for a buyer)
    let Tr = 0;
    const up = { above50: x.close > x.sma50, s20over50: x.sma20 > x.sma50, rising20: isNum(x.sma20prev) && x.sma20 > x.sma20prev, month: x.ret20 > 0 };
    for (const b of Object.values(up)) if (b) Tr += 2.5;
    const overbought = isNum(x.rsi) && x.rsi > 75;
    if (overbought) Tr -= 3;
    Tr = clamp(Tr, 0, 10);
    // levels
    const p = plan(r, x);
    const Lv = p.clarity;
    // events
    const ev = events(r, P, x.day);
    const Ev = stale ? 0 : ev.score;
    // reward for the risk
    const s = simulate(r, P, p, cost, o.paths);
    // half for the expected result after costs (0 at -0.25 x the risk, 5 at break-even, 10 at +0.25), half for the
    // reward-to-risk ratio after costs (0 at 0.5 : 1, 5 at 1.5 : 1, 10 at 2.5 : 1)
    const Rw = s ? 0.5 * clamp(5 + 20 * s.evR, 0, 10) + 0.5 * clamp((s.rrNet - 0.5) * 5, 0, 10) : 0;
    const subs = { liquidity: L, volatility: V, trend: Tr, levels: Lv, events: Ev, reward: Rw };
    const score = Math.round(10 * Object.entries(W).reduce((t, [key, w]) => t + w * subs[key], 0));
    // verdict: every condition, or what is missing; "Avoid" carries its main reason first
    const sc = r.scorecard || {}, lowConf = sc.confidence === "Low" || ((sc.uncertainty || {}).level === "Extreme");
    const need = [], hard = [];
    const pct = (z, d = 1) => (isNum(z) ? (100 * z).toFixed(d) + "%" : "–");
    const px = (z) => M.price(r, z);
    const turnTxt = `typical day ${r.currency} ${Math.round(x.turnover || 0).toLocaleString("en-US")} traded, spread ${pct(st.spread, 2)}`;
    if (stale) hard.push(`no trades for ${r.stale_days} days: the price is stale`);
    if (!(x.turnover > 0) || !(x.atr > 0)) hard.push("no trading in the last 20 days");
    else if (L < 3 || T < 1) hard.push(`too thinly traded (${turnTxt})`);
    if (a > 0.10) hard.push(`too jumpy for a week's trade (typical day's range ${pct(a)})`);
    if (!s) hard.push("no short-term model for it yet");
    if (lev) hard.push("a leveraged or inverse fund: gains and losses are multiplied and reset daily (not for a beginner's quick trade)");
    if (s && s.evR < EDGE_R) {
      // the gain needed: a tenth of the money at risk. It comes from the site's short-term model (its signals), so a
      // different entry price alone hardly changes it; lower costs do
      const want = pct(EDGE_R * s.riskPct, 2);
      need.push(s.evR <= 0
        ? `costs and risk outweigh the expected gain: the model's expected 1-week result after costs is ${pct(s.ev, 2)}; it would need at least +${want} (a tenth of the ${pct(s.riskPct, 1)} at risk)${cost.roundTrip > 0.003 ? `, which the ${pct(cost.roundTrip, 2)} round trip makes hard` : ""}. That comes from stronger short-term signals (a higher Quick score with a positive expected result), not from a different price`
        : `the edge is too small to trust: the model's expected 1-week result after costs is +${pct(s.ev, 2).replace("-", "")}, ${s.evR.toFixed(2)} × the risk; it would need at least +${want} (a tenth of the ${pct(s.riskPct, 1)} at risk). That comes from stronger short-term signals, not from a different price`);
    }
    if (s && s.rrNet < 1.5) need.push(`only ${s.rrNet.toFixed(1)} : 1 after costs (needs 1.5 : 1): a pull-back to about ${px(M.roundToStep(r, (p.target * (1 - cost.sell) + 2 * p.stop * (1 - cost.sell)) / (3 * (1 + cost.buy)), -1))} with the same stop and target would give 2 : 1`);
    if (L < 6 && L >= 3) need.push(`liquidity is only fair (${turnTxt})`);
    if (V < 5) need.push(a < 0.015 || k < 5 ? `moves too little for its costs (typical day ${pct(a)} vs a round trip of ${pct(cost.roundTrip, 2)})` : `too jumpy (typical day ${pct(a)})`);
    if (Tr < 5) need.push(!up.above50 ? `trend: a close above its 50-day average (${px(x.sma50)})${!up.rising20 ? " and a rising 20-day average" : ""}` : overbought ? "trend: overbought (RSI above 75), wait for a pause" : "trend: a rising 20-day average and a positive month");
    if (Ev < 7) need.push(ev.notes.length ? `events: ${ev.notes[0]}; wait until after it` : "events: stale prices");
    if (lowConf) need.push(`the site's confidence in this security is ${sc.confidence || "–"}${(sc.uncertainty || {}).level ? ` (uncertainty ${sc.uncertainty.level})` : ""}`);
    if (score < 60 && !need.length) need.push(`overall score ${score} (needs 60)`);
    // close enough to watch: tradable, in an up-trend, about break-even after costs
    const close = L >= 6 && Tr >= 5 && s && s.evR > -0.05 && V >= 3;
    const verdict = hard.length ? "Avoid" : !need.length ? "Reasonable trade" : close ? "Watch" : "Avoid";
    const main = hard[0] || (verdict === "Avoid" ? (L < 6 ? need.find((t) => t.startsWith("liquidity")) : V < 3 ? need.find((t) => t.startsWith("moves") || t.startsWith("too jumpy")) : Tr < 5 ? need.find((t) => t.startsWith("trend")) : s && s.evR <= -0.05 ? need.find((t) => t.startsWith("costs")) : null) || need[0] : null);
    return {
      id: r.id, score, verdict, main, subs, plan: p, sim: s, cost, hard, need, events: ev.notes, exDivHint: ev.exDivHint,
      facts: { atr: x.atr, atrPct: a, turnover: x.turnover, turnoverUSD: usd, spread: st.spread, empty: liq.empty, sma20: x.sma20, sma20prev: x.sma20prev, sma50: x.sma50,
               rsi: x.rsi, ret5: x.ret5, ret20: x.ret20, high20: x.high20, low10: x.low10, costRatio: k },
      asOf: r.price_date, stale, leveraged: lev, lowConfidence: lowConf,
    };
  }

  // ------------------------------------------------------------------ how many shares, risking a set share of an account
  // account: { amount, currency ("USD" or the stock's), riskPct (0.01 = 1%), fx (HK dollars per US dollar) }
  function size(g, r, account) {
    if (!g || !g.plan) return null;
    const fx = isNum(account.fx) && account.fx > 0 ? account.fx : PEG;
    const toLocal = (v) => (account.currency === r.currency ? v : r.currency === "HKD" && account.currency === "USD" ? v * fx : r.currency === "USD" && account.currency === "HKD" ? v / fx : v);
    const accountLocal = toLocal(account.amount), budget = accountLocal * account.riskPct;
    const lot = r.board_lot > 1 ? r.board_lot : 1, p = g.plan, c = g.cost;
    const perShare = p.entry * (1 + c.buy) - p.stop * (1 - c.sell);
    if (!(perShare > 0)) return null;
    const byRisk = Math.floor(budget / perShare / lot + 1e-9) * lot, byCash = Math.floor(accountLocal / (p.entry * (1 + c.buy)) / lot + 1e-9) * lot;
    const shares = Math.max(0, Math.min(byRisk, byCash));
    return { shares, lots: shares / lot, lot, notional: shares * p.entry, risk: shares * perShare, budget, perShare, oneLotRisk: lot * perShare,
             cashCapped: byCash < byRisk, accountLocal, currency: r.currency };
  }

  const API = { grade, size, plan, facts, costs, simulate, events, H, PATHS, PEG, W, NAMES, EDGE_R };
  if (node) module.exports = API;
  if (root && typeof window !== "undefined") root.QUICKGRADE = API;
})(typeof window !== "undefined" ? window : globalThis);
