/* Quick-trade score: is this security a good trade for 1 day to 1 week? Long trades only (buy, then sell).

   One score out of 100 (higher is always better), the weighted total of five scores out of 100:
   - liquidity 15%: the typical day's value traded and the estimated gap between buyers' and sellers' prices;
   - volatility 15%: the typical day's range (ATR 14) as a share of the price: enough to beat costs, not reckless;
   - trend and momentum 20%: price against its 20- and 50-day averages, their direction, the last month, overbought;
   - news and events 15%: results due within the week, a likely ex-dividend, news checked for the past 7 days;
   - reward for the risk 35%: the lower of two scores, the reward-to-risk ratio after costs and the expected result per
     unit of risk (the lower of the two expected values).
   The label comes only from the score: Buy 70-100, Watch 50-69, Avoid 0-49. Two caps are part of the score:
   at most 69 (so never a Buy) unless the expected value after costs is positive both ways it is measured, the
   reward-to-risk ratio after costs is at least 1.5, no results are due within the week, the news was checked and
   is not clearly negative; at most 49 for a stale price, no trading, too thin, too jumpy (ATR above 10%) or a
   leveraged or inverse fund.

   The chances come from real price history, not from a model. Each past week (about 5 years; a new test trade every
   5 trading days, so test weeks never overlap) starting in the same kind of trend as today plays out the same trade:
   stop and target the same number of typical day's ranges from the entry as today's plan. A gap through a level
   fills at the open; a day that touched both levels counts as the stop (we can't tell which came first, so the
   worse is assumed). The security's own weeks are blended with every other security's weeks from the same market
   in the same kind of trend; the weight on its own history is set by how much securities really differ, measured
   from the data (empirical Bayes).

   Pure functions. The nightly build (scripts/quick_grades.js) grades every security; the stock page shows that row
   and prices it again with the reader's own trading costs (finish). */
(function (root) {
  "use strict";
  const node = typeof module !== "undefined" && module.exports;
  const M = node ? require("./metrics.js") : root.METRICS;
  const IND = node ? require("./indicators.js") : root.IND;
  // every reason is written in both wordings, Pro and Plain, joined in one string (site/lang.js: L.join; L.dual shows it)
  const J = (node ? require("./lang.js") : root.L).join;
  const isNum = (x) => typeof x === "number" && isFinite(x);
  const clamp = (x, a, b) => Math.min(b, Math.max(a, x));

  const H = 5;                        // one week of trading days
  const STEP = 5;                     // a new test trade every 5 trading days: test weeks never overlap
  const PEG = 7.8;                    // HK dollars per US dollar (the peg: 7.75-7.85), to compare turnover across markets
  const W = { liquidity: 0.15, volatility: 0.15, trend: 0.20, news: 0.15, reward: 0.35 };
  const NAMES = { liquidity: J("Liquidity", "Easy to buy and sell? (liquidity)"), volatility: J("Volatility", "How much it moves (volatility)"), trend: J("Trend and momentum", "Which way it is heading (trend and momentum)"),
    news: J("News and events", "News and events"), reward: J("Reward for the risk", "Reward for the risk") };
  const BUY = 70, WATCH = 50;         // Buy 70-100, Watch 50-69, Avoid 0-49
  const CAP_GATE = 69, CAP_HARD = 49;
  const RR_MIN = 1.5;                 // the least reward-to-risk ratio, after costs, for a Buy
  const P_EDGE = 0.80;                // a Buy needs at least this confidence that each expected value, and the average edge over
                                      // the average stock, is really above zero after costs (one-sided, about 0.84 standard errors)
  const MIN_TURNOVER_USD = 2e5;       // below US$200,000 traded on a typical day: too thin
  const label = (s) => (!isNum(s) ? null : s >= BUY ? "Buy" : s >= WATCH ? "Watch" : "Avoid");
  const RANK = { Buy: 2, Watch: 1, Avoid: 0 };

  // standard normal distribution function (Abramowitz and Stegun 7.1.26, error below 1.5e-7)
  function Phi(z) {
    if (!isNum(z)) return null;
    const t = 1 / (1 + 0.3275911 * Math.abs(z) / Math.SQRT2);
    const y = 1 - ((((1.061405429 * t - 1.453152027) * t + 1.421413741) * t - 0.284496736) * t + 0.254829592) * t * Math.exp(-z * z / 2);
    return z >= 0 ? 0.5 * (1 + y) : 0.5 * (1 - y);
  }

  // ------------------------------------------------------------------ indicators over the whole history
  function series(d) {
    return { atr: IND.atr(d.h, d.l, d.c, 14), s20: IND.sma(d.c, 20), s50: IND.sma(d.c, 50), rsi: IND.rsi(d.c, 14) };
  }
  // trend points for a buyer on day k: 25 for each of four signs of an up-trend, minus 30 when overbought (RSI > 75)
  function trendAt(c, z, k) {
    const up = { above50: c[k] > z.s50[k], s20over50: z.s20[k] > z.s50[k], rising20: isNum(z.s20[k - 5]) && z.s20[k] > z.s20[k - 5], month: k >= 20 && c[k] > c[k - 20] };
    let pts = 0;
    for (const b of Object.values(up)) if (b) pts += 25;
    const overbought = isNum(z.rsi[k]) && z.rsi[k] > 75;
    if (overbought) pts -= 30;
    return { points: clamp(pts, 0, 100), up, overbought };
  }
  const bucketOf = (pts) => (pts >= 75 ? "up" : pts >= 40 ? "mixed" : "down");
  const zoneOf = (rsi) => (!isNum(rsi) ? "normal" : rsi < 30 ? "oversold" : rsi > 70 ? "overbought" : "normal");
  // the short-term state a test week starts in: kind of trend and RSI zone (9 states)
  const stateOf = (pts, rsi) => bucketOf(pts) + "/" + zoneOf(rsi);
  // (two different RSI limits: above 75 takes points off the trend's signs; the RSI zone calls above 70 overbought)
  const BUCKET_TEXT = { up: ["up-trend (3 or 4 of the 4 trend signs, RSI not above 75)", "a rising trend (3 or 4 of 4 signs point up, and it hasn't been bought too fast)"],
    mixed: ["mixed trend (2 signs, or RSI above 75)", "no clear trend (2 of 4 signs point up, or it has been bought very fast lately)"], down: ["down-trend (0 or 1 sign)", "a falling trend (at most 1 of 4 signs points up)"] };
  const ZONE_TEXT = { oversold: ["RSI below 30 (oversold)", "sold heavily lately (RSI below 30)"], overbought: ["RSI above 70 (overbought)", "bought heavily lately (RSI above 70)"], normal: ["RSI between 30 and 70 (neutral)", "neither sold nor bought unusually heavily (RSI between 30 and 70)"] };
  const st2 = (st, k) => { const [b, z] = String(st || "").split("/"); return `${(BUCKET_TEXT[b] || [b, b])[k]}, ${(ZONE_TEXT[z] || [z, z])[k]}`; };
  const stateText = (st) => J(st2(st, 0), st2(st, 1));

  // ------------------------------------------------------------------ chart facts on the last day
  function facts(d) {
    if (!d || !d.c || d.c.length < 80) return null;
    const z = series(d), c = d.c, v = d.v || [], n = c.length, k = n - 1;
    const tv = [];
    for (let i = Math.max(0, n - 20); i < n; i++) if (isNum(c[i]) && isNum(v[i])) tv.push(c[i] * v[i]);
    const tr = trendAt(c, z, k);
    return {
      close: c[k], atr: z.atr[k], atrPct: z.atr[k] / c[k], sma20: z.s20[k], sma20prev: z.s20[k - 5], sma50: z.s50[k], rsi: z.rsi[k],
      ret5: c[k] / c[k - 5] - 1, ret20: c[k] / c[k - 20] - 1, low10: Math.min(...d.l.slice(n - 10)), high20: Math.max(...d.h.slice(n - 20)),
      turnover: M.median(tv), day: d.t[k], trend: tr, bucket: bucketOf(tr.points), state: stateOf(tr.points, z.rsi[k]), z,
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
    let S = x.low10 - 0.25 * A, stopWhy = J("0.25 × ATR(14) below the 10-day low, where buying interest last appeared", "a quarter (0.25) of a typical day's range under the lowest price of the last 10 trading days, where buyers last stepped in");
    if (E - S < 0.75 * A) { S = E - A; stopWhy = J("1 × ATR(14) below the entry: the 10-day low is too close, within normal daily noise", "1 typical day's range under the entry: the recent low is too close to use, because a normal day's wobble would hit it"); }
    else if (E - S > 2.5 * A) { S = E - 1.5 * A; stopWhy = J("1.5 × ATR(14) below the entry: the 10-day low is too distant for a 1-week trade", "1.5 typical day's ranges under the entry: the recent low is too far away for a week's trade"); }
    S = M.roundToStep(r, S, -1);
    const risk = E - S;
    let T, targetWhy;
    const top = x.high20 - 0.1 * A;
    if (top - E >= 2 * risk) { T = E + 2 * risk; targetWhy = J("2 × the risk above the entry, below the 20-day high", "2 times as far above the entry as the stop is below it, and still under the highest price of the last 20 trading days"); }
    else if (top - E >= 1.5 * risk) { T = top; targetWhy = J("just below the 20-day high, the most recent resistance", "just under the highest price of the last 20 trading days, where sellers last appeared"); }
    else if (E >= x.high20 - 0.25 * A) { T = E + 2 * risk; targetWhy = J("2 × the risk above the entry: the price is at its 20-day high, so no recent resistance stands above it", "2 times as far above the entry as the stop is below it: the price is at its highest of the last 20 trading days, so no recent selling level stands above it"); }
    else { T = top; targetWhy = J("just below the 20-day high, less than 1.5 × the risk away: the price is testing resistance", "just under the highest price of the last 20 trading days, less than 1.5 times the risk away: the price is pushing against it"); }
    T = M.roundToStep(r, T, -1);
    if (!(T > E)) T = M.roundToStep(r, E + M.step(r), +1);
    const entryLo = M.roundToStep(r, Math.max(E - 0.25 * A, S + 0.5 * risk), +1);
    return { entry: E, entryLo: Math.min(entryLo, E), stop: S, target: T, rr: (T - E) / (E - S), ks: (E - S) / A, kt: (T - E) / A, stopWhy, targetWhy };
  }

  // ------------------------------------------------------------------ past weeks as test trades
  // every past week this security offers: entry at a day's close, then the next 5 trading days' open, high, low and
  // close, measured from the entry in typical day's ranges (ATR on the entry day), so securities and years compare
  function trials(d, z) {
    const out = [];
    if (!d || !d.c || d.c.length < 80) return out;
    z = z || series(d);
    const n = d.c.length, o = d.o || [];
    for (let k = n - 1 - H; k >= 60; k -= STEP) {
      const A = z.atr[k], E = d.c[k];
      if (!(A > 0) || !(E > 0) || !(A / E >= 1e-4) || !isNum(z.s50[k])) continue;
      const path = new Float64Array(4 * H);
      let ok = true;
      for (let j = 1; j <= H && ok; j++) {
        const hi = d.h[k + j], lo = d.l[k + j], cl = d.c[k + j];
        if (!isNum(hi) || !isNum(lo) || !isNum(cl) || !(hi >= lo) || !(lo > 0)) { ok = false; break; }
        let op = o[k + j];
        if (!isNum(op) || !(op > 0)) op = d.c[k + j - 1];     // no open on file: the previous close
        op = clamp(op, lo, hi);
        path[4 * j - 4] = (op - E) / A; path[4 * j - 3] = (hi - E) / A; path[4 * j - 2] = (lo - E) / A; path[4 * j - 1] = (cl - E) / A;
        if (Math.abs(path[4 * j - 3]) > 40 || Math.abs(path[4 * j - 2]) > 40) ok = false;   // a data error (an unadjusted split)
      }
      if (!ok) continue;
      out.push({ t: d.t[k], b: stateOf(trendAt(d.c, z, k).points, z.rsi[k]), path });
    }
    return out;
  }

  // one test trade with the stop ks and the target kt typical day's ranges from the entry; adds it to the tally S and
  // returns its result in units of the risk (a stop is -1, a target kt/ks; a gap through either fills at the open)
  function newTally() { return { n: 0, nt: 0, ns: 0, nn: 0, rt: 0, rs: 0, rn: 0, r2: 0 }; }
  // the result alone (no tally), for the market-average pass
  function result(path, ks, kt, off) {
    const b = off || 0;
    for (let j = 0; j < H; j++) {
      const op = path[b + 4 * j], hi = path[b + 4 * j + 1], lo = path[b + 4 * j + 2];
      if (op <= -ks) return op / ks;
      if (op >= kt) return op / ks;
      if (lo <= -ks) return -1;
      if (hi >= kt) return kt / ks;
    }
    return path[b + 4 * H - 1] / ks;
  }
  function play(S, path, ks, kt, off) {
    const b = off || 0;
    let code = 0, R = path[b + 4 * H - 1] / ks;
    for (let j = 0; j < H; j++) {
      const op = path[b + 4 * j], hi = path[b + 4 * j + 1], lo = path[b + 4 * j + 2];
      if (op <= -ks) { code = 2; R = op / ks; break; }       // opened below the stop: sold at the open
      if (op >= kt) { code = 1; R = op / ks; break; }        // opened above the target: sold at the open
      if (lo <= -ks) { code = 2; R = -1; break; }           // touched the stop (also when the target was touched the same day)
      if (hi >= kt) { code = 1; R = kt / ks; break; }
    }
    S.n++; S.r2 += R * R;
    if (code === 1) { S.nt++; S.rt += R; } else if (code === 2) { S.ns++; S.rs += R; } else { S.nn++; S.rn += R; }
    return R;
  }
  function summary(S) {
    if (!S || !S.n) return null;
    const mean = (S.rt + S.rs + S.rn) / S.n, v = S.n > 1 ? Math.max(0, (S.r2 - S.n * mean * mean) / (S.n - 1)) : null;
    return { n: S.n, pt: S.nt / S.n, ps: S.ns / S.n, pn: S.nn / S.n, Rt: S.nt ? S.rt / S.nt : null, Rs: S.ns ? S.rs / S.ns : null,
             Rn: S.nn ? S.rn / S.nn : null, mean, sd: isNum(v) ? Math.sqrt(v) : null };
  }

  // ------------------------------------------------------------------ own history blended with the market's
  // own, pool: summaries; tau2: how much securities' true average results really differ (between-security variance,
  // from the data); sePool: the pool's own uncertainty (its weekly averages move together with the market).
  // The weight on its own history is w = n / (n + sd^2 / tau2): more weeks and bigger true differences, more weight.
  function blend(own, pool, tau2, sePool) {
    if (!pool) return null;
    const n = own ? own.n : 0, sd = own && isNum(own.sd) ? own.sd : null;
    const w = n > 1 && sd > 0 && tau2 > 0 ? n / (n + (sd * sd) / tau2) : 0;
    const mix = (a, b) => w * (isNum(a) ? a : 0) + (1 - w) * (isNum(b) ? b : 0);
    const avg = (po, ro, pp, rp) => {
      const a = w * (isNum(po) ? po : 0), b = (1 - w) * (isNum(pp) ? pp : 0);
      return a + b > 0 ? (a * (isNum(ro) ? ro : 0) + b * (isNum(rp) ? rp : 0)) / (a + b) : null;
    };
    const O = own || {};
    const out = {
      w, n, nPool: pool.n, pt: mix(O.pt, pool.pt), ps: mix(O.ps, pool.ps), pn: mix(O.pn, pool.pn),
      Rt: avg(O.pt, O.Rt, pool.pt, pool.Rt), Rs: avg(O.ps, O.Rs, pool.ps, pool.Rs), Rn: avg(O.pn, O.Rn, pool.pn, pool.Rn),
      mean: mix(O.mean, pool.mean), ownMean: isNum(O.mean) ? O.mean : null, poolMean: pool.mean,
    };
    const v = (w > 0 ? 1 / (1 / tau2 + n / (sd * sd)) : 0) + (1 - w) * (1 - w) * (isNum(sePool) ? sePool * sePool : 0);
    out.sd = Math.sqrt(v);
    return out;
  }

  // the same blend for a plain average (the edge over the average stock in the same weeks): own, pool { n, mean, sd }
  // regimeVar: how much the edge itself moves from year to year (it is next week's edge that matters, not the average)
  function blendMean(own, pool, tau2, sePool, regimeVar) {
    if (!pool || !isNum(pool.mean)) return null;
    const n = own ? own.n : 0, sd = own && isNum(own.sd) ? own.sd : null;
    const w = n > 1 && sd > 0 && tau2 > 0 ? n / (n + (sd * sd) / tau2) : 0;
    const mean = w * (own && isNum(own.mean) ? own.mean : 0) + (1 - w) * pool.mean;
    const rv = isNum(regimeVar) && regimeVar > 0 ? regimeVar : 0;
    const v = (w > 0 ? 1 / (1 / tau2 + n / (sd * sd)) : 0) + (1 - w) * (1 - w) * (isNum(sePool) ? sePool * sePool : 0) + rv;
    return { w, n, nPool: pool.n, mean, sd: Math.sqrt(v), ownMean: own && isNum(own.mean) ? own.mean : null, poolMean: pool.mean, sePool, regimeVar: rv };
  }
  // the trend-and-momentum score: how this short-term state did in the next week against the average stock of its
  // market in the same weeks (0.1 x the risk better = 75, the same = 50, 0.1 x the risk worse = 25)
  const trendScore = (edgePool) => (isNum(edgePool) ? clamp(50 + 250 * edgePool, 0, 100) : 50);

  // the short-term model's rank (the site's nightly forecast models, Eq 90: 0-100 against the rest of the market, 50 =
  // average) is not a rating of its own. Where that market's model beat the average share after costs in years it had
  // not seen, with at least 80% confidence, the rank is turned into the chart record's unit (expected edge over the
  // average share, in units of this trade's risk, before costs) and the two edges are averaged half and half:
  //   model edge = c × (rank / 100 − ½),   c = g ÷ (0.45 × the market's median risk as a share of the price)
  // g: the model's out-of-sample result for its top 10% against the average share, before costs (weighted over its
  // holding periods); 0.45: how far the top 10%'s average rank sits above the middle, so a straight line through the
  // middle gives the top 10% exactly g. The same rank gives the same edge in risk units, so in % of the price it grows
  // with each share's own swings (alpha = volatility × IC × score, Grinold 1994). Costs are left out here because the
  // reward part already counts them (the pass test itself is after costs).
  const TOP_MID = 0.45;
  const modelRank = (r) => { const q = ((r || {}).short_term || {}).quick_score; return q && isNum(q.score) ? q.score : null; };
  const modelScale = (g, medianRisk) => (isNum(g) && g > 0 && medianRisk > 0 ? g / (TOP_MID * medianRisk) : null);
  // model: { ok, c } for the security's market (from the nightly build), or null
  function trendParts(edgePool, rank, model) {
    const chart = trendScore(edgePool), ec = isNum(edgePool) ? edgePool : 0;
    const use = !!(model && model.ok && isNum(model.c)) && isNum(rank);
    const em = use ? model.c * (rank / 100 - 0.5) : null;
    return { chart, rank: isNum(rank) ? rank : null, used: use, edgeChart: isNum(edgePool) ? edgePool : null, edgeModel: em,
             score: use ? clamp(50 + 250 * (0.5 * ec + 0.5 * em), 0, 100) : chart };
  }
  // does a market's model pass? q: quick.json "quick"[market] (horizon weights and the out-of-sample test of buying its
  // top 10% against the average share). Passes when the weighted average of the z-scores of the after-cost result
  // (result ÷ its standard error) is at least 0.8416 (80% one-sided confidence). g: the weighted result before costs.
  function modelEvidence(q) {
    const w = (q && q.weights) || {}, tests = (q && q.tests) || {};
    let zs = 0, zg = 0, gs = 0, ws = 0;
    for (const [h, wh] of Object.entries(w)) {
      const t = (tests[h] || {}).top_decile;
      if (!(wh > 0) || !t || !isNum(t.net_mean) || !(t.net_se > 0)) continue;
      zs += wh * t.net_mean / t.net_se; ws += wh;
      if (isNum(t.gross_mean) && t.gross_se > 0) { zg += wh * t.gross_mean / t.gross_se; gs += wh * t.gross_mean; }
    }
    const z = ws > 0 ? zs / ws : null, zGross = ws > 0 ? zg / ws : null;
    return { z, confidence: isNum(z) ? Phi(z) : null, ok: isNum(z) && z >= 0.8416, zGross, confidenceGross: isNum(zGross) ? Phi(zGross) : null,
             g: ws > 0 ? gs / ws : null, status: q && q.status };
  }

  // ------------------------------------------------------------------ news and events
  const dayISO = (t) => new Date(t * 86400000).toISOString().slice(0, 10);
  // starts neutral at 50. Checked results within the week: 10 and no Buy (a jump can skip the stop); checked results
  // 6-10 days away: -10; an estimated results date is shown (inside the week it blocks a Buy) but not scored. A checked
  // ex-dividend date in the coming week: -5 (one guessed from earlier years is shown, not scored).
  // web: { checked: "web" | "site", items: [{ date, source, title, url, effect, why }] }, each effect added.
  function news(r, P, day, web) {
    const st = r.short_term || {}, items = [];
    let score = 50, resultsInWindow = false;
    // results dates: one checked by hand (web.results) is scored; one the site estimates from past report dates is shown,
    // and inside the week it still blocks a Buy as a precaution, but it doesn't lower the score (estimates can be wrong)
    const n = st.results_in_trading_days;
    if (web && web.results) {
      const rd = Math.round(Date.parse(web.results + "T00:00:00Z") / 86400000);
      if (isFinite(rd) && rd >= day && rd <= day + 7) { resultsInWindow = true; items.push({ kind: "results", date: web.results, effect: null, why: J(`results due on ${web.results} (verified): the price can gap through the stop`, `results are due on ${web.results} (checked): the price can jump past the stop when they come out`) }); }
      else if (isFinite(rd) && rd > day + 7 && rd <= day + 14) { score -= 10; items.push({ kind: "results", date: web.results, effect: -10, why: J(`results due on ${web.results} (verified), shortly after the week`, `results are due on ${web.results} (checked), just after the week`) }); }
    } else if (st.next_results_date && isNum(n) && n >= 0) {
      if (n <= H) {
        resultsInWindow = true;
        items.push({ kind: "results", date: st.next_results_date, effect: 0, why: J(`results possibly around ${st.next_results_date} (estimated from past announcement dates, unconfirmed): blocks a Buy until verified; not scored`, `results may come out around ${st.next_results_date} (our guess from past dates, not confirmed): no Buy until someone checks; it doesn't change the score`) });
      } else if (n <= 2 * H) {
        items.push({ kind: "results", date: st.next_results_date, effect: 0, why: J(`results possibly around ${st.next_results_date}, shortly after the week (estimated from past announcement dates, unconfirmed; not scored)`, `results may come out around ${st.next_results_date}, just after the week (our guess from past dates, not confirmed; it doesn't change the score)`) });
      }
    }
    const divs = ((P && P.div) || []).filter((d) => d && d[1] > 0);
    if (web && web.exdiv) {
      // an ex-dividend date checked by hand: only one inside the next 7 calendar days counts
      const xd = Math.round(Date.parse(web.exdiv + "T00:00:00Z") / 86400000);
      if (isFinite(xd) && xd > day && xd <= day + 7) { score -= 5; items.push({ kind: "dividend", date: web.exdiv, effect: -5, why: J(`ex-dividend on ${web.exdiv} (verified): the price falls by the dividend on that day`, `from ${web.exdiv} (checked), new buyers no longer get the next dividend, so the price drops by about that amount that day (it goes "ex-dividend")`) }); }
    } else {
      // a dividend that went ex in this same week of an earlier year (a pattern, not a confirmed date), unless this
      // period's dividend has already gone ex (the last one is more recent than about half the usual gap)
      const gaps = divs.slice(-5).map((d, i, a) => (i ? d[0] - a[i - 1][0] : null)).filter((g) => g > 0).sort((a, b) => a - b);
      const gap = gaps.length ? gaps[Math.floor(gaps.length / 2)] : 365;
      const last = divs.length ? divs[divs.length - 1][0] : -1e9;
      const already = gap >= 60 && last <= day && last >= day - 0.6 * gap;
      let past = null;
      if (!already) for (const [t] of divs) for (let y = 1; y <= 3; y++) { const s = t + Math.round(365.25 * y); if (s >= day - 2 && s <= day + 9) past = t; }
      // a guess from earlier years is shown but not scored (around year-end many funds go ex a few days early or late)
      if (past !== null) items.push({ kind: "dividend", date: dayISO(past), effect: 0, why: J(`possible ex-dividend date this week: it went ex-dividend on ${dayISO(past)}, the same week of an earlier year (unconfirmed, not scored); the price falls by the dividend on that day`, `it may go "ex-dividend" this week (from that day, new buyers no longer get the next dividend and the price drops by about that amount): it did on ${dayISO(past)}, the same week of an earlier year. A guess, not a confirmed date, so it doesn't change the score`) });
    }
    for (const it of (web && web.items) || []) { if (isNum(it.effect)) score += it.effect; items.push(Object.assign({ kind: "news" }, it)); }
    if (resultsInWindow && web && web.results) score = Math.min(score, 10);
    return { score: clamp(score, 0, 100), items, resultsInWindow, checked: (web && web.checked) || null };
  }

  // ------------------------------------------------------------------ the security's own part (no other security needed)
  function core(r, P, I) {
    const x = P && P.d ? facts(P.d) : null;
    if (!r || !x || !isNum(x.atr) || !(x.atr > 0) || !isNum(x.sma50) || !(r.price > 0)) return null;
    const st = r.short_term || {};
    const lev = !!(r.etf && r.etf.leveraged_inverse), stale = (r.stale_days || 0) > 1;
    const usd = r.currency === "HKD" ? x.turnover / PEG : x.turnover;
    const liq = M.liquidity(r, P.d, I);
    // liquidity: turnover on a log scale (US$100K = 0 ... US$100M = 100) and the spread (0 = 100 ... 1% = 0)
    const Tn = isNum(usd) && usd > 0 ? clamp((Math.log10(usd) - 5) * 100 / 3, 0, 100) : 0;
    const Sp = clamp(100 * (1 - (st.spread || 0) / 0.01), 0, 100);
    let L = 0.5 * Tn + 0.5 * Sp - (isNum(liq.empty) && liq.empty >= 0.2 ? 20 : 0);
    if (stale) L = Math.min(L, 20);
    L = clamp(L, 0, 100);
    const p = plan(r, x);
    const hard = [];
    const pct = (z, dd = 1) => (isNum(z) ? (100 * z).toFixed(dd) + "%" : "–");
    if (stale) hard.push(J(`stale price: no trades for ${r.stale_days} days`, `nobody has traded it for ${r.stale_days} days, so its price is old`));
    if (!(x.turnover > 0)) hard.push(J("no trading in the last 20 days", "nobody traded it in the last 20 days"));
    else if (L < 30 || !(usd >= MIN_TURNOVER_USD)) { const q = `US$${Math.round(usd || 0).toLocaleString("en-US")}`; hard.push(J(`illiquid (liquidity score ${Math.round(L)} of 100, minimum 30; typical daily turnover about ${q}, minimum US$200,000; spread ${pct(st.spread, 2)})`, `too little traded (liquidity score ${Math.round(L)} of 100, at least 30 needed; on a typical day about ${q} changes hands, at least US$200,000 needed; gap between buying and selling price ${pct(st.spread, 2)})`)); }
    if (x.atrPct > 0.10) hard.push(J(`too volatile for a 1-week trade (ATR ${pct(x.atrPct)} of the price)`, `too jumpy for a week's trade (it moves about ${pct(x.atrPct)} on a typical day)`));
    if (!(x.atrPct >= 1e-4)) hard.push(J("negligible price movement (ATR below 0.01% of the price)", "the price hardly moves (less than 0.01% on a typical day)"));
    if (lev) hard.push(J("leveraged or inverse fund: daily resets multiply gains and losses, so over a week its return diverges from the index multiple (regulators warn these products are for experienced traders, typically for one day)", "a fund that multiplies or reverses an index's moves (leveraged or inverse): its gains and losses are multiplied and it starts again every day, so over a week it drifts away from the index (regulators warn these are for experienced traders, usually for one day)"));
    const sig5 = st.horizons && st.horizons["5"] && isNum(st.horizons["5"].sigma) ? st.horizons["5"].sigma : null;
    return {
      id: r.id, x, plan: p, L, Tn, Sp, empty: liq.empty, usd, lev, stale, hard, sig5,
      trend: x.trend, bucket: x.bucket, state: x.state, trials: x.atrPct >= 1e-4 && p.ks > 0 && p.kt > 0 ? trials(P.d, x.z) : [], asOf: r.price_date,
    };
  }

  // ------------------------------------------------------------------ the score, with costs (default or the reader's)
  // c: { E, S, T, atrPct, L, Tr, lev, hard[] }; est: blend(); nw: news(); cost: costs()
  function finish(c, est, nw, cost) {
    const E = c.E, S = c.S, T = c.T, risk = E - S, reward = T - E;
    const rr = reward / risk;
    const outlay = E * (1 + cost.buy), tCash = T * (1 - cost.sell), sCash = S * (1 - cost.sell);
    const rrNet = (tCash - outlay) / (outlay - sCash);
    const costPS = E * cost.roundTrip;                       // trading costs per share, buying and selling
    // volatility: the typical day's range in a sweet spot (1.5-4%), and at least 5 times the round-trip cost
    const a = c.atrPct, k = a / cost.roundTrip;
    const sweet = a <= 0.005 ? 0 : a < 0.015 ? (a - 0.005) / 0.01 * 100 : a <= 0.04 ? 100 : a < 0.10 ? (0.10 - a) / 0.06 * 100 : 0;
    let V = Math.min(sweet, clamp((k - 1) * 25, 0, 100));
    if (c.lev) V = Math.min(V, 50);
    const out = { rr, rrNet, costPS, costRatio: k, risk, reward };
    if (est) {
      out.costR = costPS / risk;
      out.evR = est.mean - out.costR;                          // whole plan: target, stop, or sold after 5 days
      out.evPS = est.mean * risk - costPS;                     // the same, per share
      out.p = est.pt + est.ps > 0 ? est.pt / (est.pt + est.ps) : null;   // target before stop, when one is hit
      out.evUserGross = isNum(out.p) ? out.p * reward - (1 - out.p) * risk : null;
      out.evUser = isNum(out.evUserGross) ? out.evUserGross - costPS : null;
      out.pBreak = (risk + costPS) / (reward + risk);         // the p at which that formula breaks even after costs
      out.p0 = risk / (reward + risk);                          // p with no edge at all (a fair coin-flip market)
      out.probPos = est.sd > 0 ? Phi(out.evR / est.sd) : out.evR > 0 ? 1 : 0;   // confidence the true result after costs is above 0
      out.evUserR = isNum(out.evUser) ? out.evUser / risk : null;
      // confidence that p is above the break-even p (that formula's EV after costs above 0): z = (target first) - p* x
      // (target or stop first), averaged; its standard error clustered by week (est.zse, from the nightly build)
      if (isNum(est.zse) && est.zse > 0 && isNum(out.p)) out.probUser = Phi((est.pt - out.pBreak * (est.pt + est.ps)) / est.zse);
      else out.probUser = isNum(out.evUser) ? (out.evUser > 0 ? 1 : 0) : null;
      if (est.edge) {
        out.edgeNet = est.edge.mean - out.costR;               // better than the average stock in the same weeks, after costs
        out.probEdge = est.edge.sd > 0 ? Phi(out.edgeNet / est.edge.sd) : out.edgeNet > 0 ? 1 : 0;
      }
    }
    const rwRR = clamp((rrNet - 0.5) * 50, 0, 100);                         // 0.5 : 1 = 0, 1.5 : 1 = 50, 2.5 : 1 = 100
    // the lower of the two expected values (both must hold for a Buy): -0.25 x risk = 0, 0 = 50, +0.25 x risk = 100
    const evLow = est ? Math.min(out.evR, isNum(out.evUserR) ? out.evUserR : out.evR) : null;
    const rwEV = est ? clamp(50 + 200 * evLow, 0, 100) : 0;
    // the weaker of the two counts: a far target is worth nothing if the trade loses on average, and a positive average
    // is worth little if the target is barely above the entry
    const Rw = Math.min(rwRR, rwEV);
    const subs = { liquidity: c.L, volatility: V, trend: c.Tr, news: nw.score, reward: Rw };
    const raw = Math.round(Object.entries(W).reduce((t, [key, w]) => t + w * subs[key], 0));
    const gates = [];
    if (!est) gates.push(J("no price history to estimate the probabilities", "not enough past prices to measure the chances"));
    else {
      const pc = (z) => (isNum(z) ? Math.round(100 * z) + "%" : "–"), need = Math.round(100 * P_EDGE) + "%", R = (v) => (isNum(v) ? (v >= 0 ? "+" : "") + v.toFixed(3) : "–");
      if (!(out.probPos >= P_EDGE)) gates.push(J(`expected value of the whole plan after costs (${R(out.evR)} × the risk) not clearly above zero: ${pc(out.probPos)} confidence, ${need} required`, `the average result of the whole plan after costs (${R(out.evR)} × the risk) isn't clearly above zero: we are ${pc(out.probPos)} sure, and need ${need}`));
      if (!(out.probUser >= P_EDGE)) gates.push(J(`expected value by p × reward − (1 − p) × risk after costs (${R(out.evUserR)} × the risk) not clearly above zero: ${pc(out.probUser)} confidence, ${need} required`, `the formula "chance of winning × gain − chance of losing × loss", after costs, gives ${R(out.evUserR)} × the risk, which isn't clearly above zero: we are ${pc(out.probUser)} sure, and need ${need}`));
      if (!(out.probEdge >= P_EDGE)) gates.push(J(`not clearly better than the average stock: ${pc(out.probEdge)} confidence that the average edge after costs is above zero, ${need} required`, `not clearly better than an average share: we are ${pc(out.probEdge)} sure that on average it does better after costs, and need ${need}`));
    }
    if (!(rrNet >= RR_MIN)) { const rr = isNum(rrNet) ? rrNet.toFixed(2) : "–"; gates.push(J(`reward-to-risk after costs ${rr} : 1, below the ${RR_MIN} : 1 minimum`, `for every 1 you risk you could gain only ${rr} after costs; at least ${RR_MIN} is needed (${RR_MIN} : 1)`)); }
    if (nw.resultsInWindow) gates.push(J("results are (or may be) due within the week", "the company reports results within the week, or may do: the price can jump that day"));
    if (nw.checked !== "web") gates.push(J("news not yet checked by a person: read the latest headlines first", "no person has checked the news yet: read the latest headlines first"));
    if (nw.score < 40) gates.push(J("negative news", "the news about it is bad"));
    let score = raw, cap = null;
    if (c.hard.length) { if (score > CAP_HARD) { score = CAP_HARD; cap = CAP_HARD; } }
    else if (gates.length) { if (score > CAP_GATE) { score = CAP_GATE; cap = CAP_GATE; } }
    return Object.assign(out, { score, raw, cap, label: label(score), subs, rwRR, rwEV, evLow, gates, hard: c.hard.slice() });
  }

  // the whole grade for one security, given the market's numbers for its trade (from the nightly build)
  function grade(r, P, I, ctx) {
    const o = ctx || {};
    const c = o.core || core(r, P, I);
    if (!c) return null;
    const cost = costs(r, o.fees), p = c.plan;
    const nw = news(r, P, c.x.day, o.web || { checked: "site", items: [] });
    const tr = trendParts(o.est && o.est.edge ? o.est.edge.poolMean : null, modelRank(r), o.model);
    const f = finish({ E: p.entry, S: p.stop, T: p.target, atrPct: c.x.atrPct, L: c.L, Tr: tr.score, lev: c.lev, hard: c.hard }, o.est || null, nw, cost);
    return Object.assign({ id: r.id, plan: p, cost, news: nw, est: o.est || null, core: c, trend: tr }, f);
  }

  // check that no security has a worse label than one with a lower score: rows [{ score, label }]
  function monotonic(rows) {
    const s = rows.filter((x) => isNum(x.score)).slice().sort((a, b) => b.score - a.score);
    const bad = [];
    for (let i = 1; i < s.length; i++) if (RANK[s[i].label] > RANK[s[i - 1].label]) bad.push([s[i - 1], s[i]]);
    for (const x of s) if (label(x.score) !== x.label) bad.push([x, x]);
    return bad;
  }

  // ------------------------------------------------------------------ how many shares, risking a set share of an account
  // account: { amount, currency ("USD" or the stock's), riskPct (0.01 = 1%), fx (HK dollars per US dollar) }
  // gap: how much worse than the stop an average stop-out was in past weeks (1.09 = 9% further, from opening gaps);
  // the size is set so that an average stop-out, not just a clean one, stays within the limit
  function size(g, r, account, gap) {
    if (!g || !g.plan) return null;
    const gf = isNum(gap) && gap > 1 ? gap : 1;
    const fx = isNum(account.fx) && account.fx > 0 ? account.fx : PEG;
    const toLocal = (v) => (account.currency === r.currency ? v : r.currency === "HKD" && account.currency === "USD" ? v * fx : r.currency === "USD" && account.currency === "HKD" ? v / fx : v);
    const accountLocal = toLocal(account.amount), budget = accountLocal * account.riskPct;
    const lot = r.board_lot > 1 ? r.board_lot : 1, p = g.plan, c = g.cost;
    const clean = p.entry * (1 + c.buy) - p.stop * (1 - c.sell);
    if (!(clean > 0)) return null;
    const perShare = clean * gf;
    const byRisk = Math.floor(budget / perShare / lot + 1e-9) * lot, byCash = Math.floor(accountLocal / (p.entry * (1 + c.buy)) / lot + 1e-9) * lot;
    const shares = Math.max(0, Math.min(byRisk, byCash));
    return { shares, lots: shares / lot, lot, notional: shares * p.entry, risk: shares * perShare, riskClean: shares * clean, budget, perShare, clean, gap: gf,
             oneLotRisk: lot * perShare, cashCapped: byCash < byRisk, accountLocal, currency: r.currency };
  }

  const API = { grade, core, finish, news, plan, facts, costs, trials, play, result, newTally, summary, blend, blendMean, trendScore, trendParts, modelRank, modelEvidence, modelScale, TOP_MID, size, monotonic, label, Phi,
                trendAt, bucketOf, zoneOf, stateOf, stateText, series, BUCKET_TEXT, ZONE_TEXT, H, STEP, PEG, W, NAMES, BUY, WATCH, CAP_GATE, CAP_HARD, RR_MIN, P_EDGE, MIN_TURNOVER_USD, RANK };
  if (node) module.exports = API;
  if (root && typeof window !== "undefined") root.QUICKGRADE = API;
})(typeof window !== "undefined" ? window : globalThis);
