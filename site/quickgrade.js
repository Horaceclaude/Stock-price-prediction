/* Quick-trade score: is now a good moment for a trade of up to one week (5 trading days)? What professionals look for is not
   "a low price that must rise" but a good moment in a strong stock, with odds that pay for the costs, a reason, and a loss
   that is limited beforehand. Long trades only: buy at the next open, sell at the target, at the stop, or after 5 trading days.

   Score (0-100, higher is always better): five parts that only add points, and the most points add up to exactly 100:
     moment   0-30  is now a good moment? 10 is an ordinary day. A short dip in a strong rising stock, a breakout on heavy
                    volume, good results (Hong Kong) and the year-end rebound of the year's losers (US) earn more; a price
                    that has just run away earns less
     strength 0-20  its 12-month return against all stocks of its market, and its trend
     odds     0-20  chance of a gain after costs, average result after costs
     news     0-10  5 is neutral; one formula from counted words, analysts' actions, official papers and dates (site/newsmath.js)
     safety   0-20  chance of a sudden drop (a close 3% or more below the close before, within 5 trading days: site/movepace.js), support below
                    the price, results due, turnover
   The label comes only from the score: Buy 65-100, Watch 60-64, Avoid 0-59. Buy must be earned by each kind of moment (kinds in
   scripts/quick_stats.json): its trades passed a bar written down beforehand on years nobody had looked at (2000-2014), and still made money
   after costs since 2018. So far only US stocks have earned it, not the year's losers at the turn of the year, not funds, not Hong Kong.
   A Buy is sold in the way that was tested, not at the targets (sellRule): at the close of the first day that closes above its 5-day average,
   at the latest on the 5th trading day, or at the emergency stop 3 typical days below the last close before the purchase.
   Where trades of 60 to 64 points made no money after costs, every Watch carries a warning that says so (warning). Four limits are part of the score:
   - at most 49 when it can't be traded sensibly (old price, thin trading, very jumpy, hardly moves, leveraged or inverse fund,
     price pinned to a takeover offer);
   - at most 59 when a sudden drop within 5 trading days has a chance above 40%, or its chance isn't known (less than 200 days of prices), or
     when it has dropped suddenly on 4 or more of its last 20 trading days;
   - at most 59 when bad news found by key words in the last 5 trading days is confirmed by the price (scripts/news_rules.js);
   - at most 64 (so never a Buy) unless this kind of moment has earned the Buy label, the reader's own costs leave something of the average
     gain of past Buys, the whole market isn't falling, the next results date is known and not within the week, a fall didn't come with
     results, there is no bad official news, new shares or takeover, and the official company news could be read.
   Until December 31, 2026 the line was 70 and a Buy had to come out ahead with fixed targets and stops; nothing did. Since January 1, 2027 the
   chance of a sudden drop counts, in place of the chances of +8% and -8%. How both rules were found and tested: scripts/research/buys.py
   (ideas D, E and F) and docs/QUICK_TRADE_GRADE.md.

   The chances come from history, not from a feeling: scripts/research/quick_stats.py replayed this same trade on every
   stock and fund of the site since 2015 and stored how it ended after each kind of moment (scripts/quick_stats.json).
   Price changes are measured with dividends added back, so a dividend day doesn't look like a fall.

   Pure functions. The nightly build (scripts/quick_grades.js) works out every security from closing prices, and
   scripts/live_grades.js does it again every 5 minutes while a market trades, with the day so far as today's bar (P.partial);
   the stock page shows that row and prices it again with the reader's own trading costs (finish). */
(function (root) {
  "use strict";
  const node = typeof module !== "undefined" && module.exports;
  const M = node ? require("./metrics.js") : root.METRICS;
  const IND = node ? require("./indicators.js") : root.IND;
  const CAL = node ? require("./calendar.js") : root.CALENDAR;
  const NM = node ? require("./newsmath.js") : root.NEWSMATH;
  const MP = node ? require("./movepace.js") : root.MOVEPACE;
  // every reason is written in both wordings, Pro and Plain, joined in one string (site/lang.js: L.join; L.dual shows it)
  const J = (node ? require("./lang.js") : root.L).join;
  const isNum = (x) => typeof x === "number" && isFinite(x);
  const clamp = (x, a, b) => Math.min(b, Math.max(a, x));
  const part = (x, w) => (isNum(x) ? w[0] * clamp((x - w[1]) / (w[2] - w[1]), 0, 1) : 0);     // 0 points at w[1], all w[0] points at w[2]
  const pct = (x, d = 1, sign = false) => M.pct(x, d, sign).replace("-", "−");      // the site's one rule for percentages (site/metrics.js)

  const H = 5;                         // the longest holding time: one week of trading days
  const K1 = 1, KT = 2;                // the target range: 1 and 2 typical days (ATR) above the last close
  const SHARP = 0.08;                  // a sharp rise: 8% or more
  const PEG = 7.8;                     // HK dollars per US dollar (the peg: 7.75-7.85), to compare turnover across markets
  const PARTS = { moment: 30, strength: 20, odds: 20, news: 10, safety: 20 };        // the most points of each part: 100 together
  const NAMES = { moment: J("Entry timing", "Is now a good moment?"), strength: J("Relative strength and trend", "Is it one of the strong ones?"),
    odds: J("Probability and size of the gain", "How likely and how big is a gain?"), news: J("News", "News"), safety: J("Downside protection", "How safe is it if things go wrong?") };
  // the points, the same numbers as in scripts/research/quick_stats.py (tests/test_quick_grade.py compares them)
  // how low the price is: points (30 in all), and the value that earns all of them; it counts for up to 5 points of the moment
  const LOW = { drop5: [10, 0.10], drop20: [5, 0.20], avg20: [5, 0.10], rsi: [5, 25], support: [5] };
  const MOMENT = { usual: 10, dip: 20, depth: [20, 5], strong: [0.5, 0.9], rebound: 5, breakout: [15, 5, 1.5, 3], good: { HK: 28 }, run: [10, 0.05, 0.15, 70, 85], loser: 30 };
  const STRENGTH = { rank: 14, above200: 3, trend50: 3 };
  const ODDS = { win: [10, 0.44, 0.56], avg: [10, -0.003, 0.004] };             // points, the value that earns none, the value that earns all
  const NEWS = NM.W;                   // the formula and its weights: site/newsmath.js
  const SAFETY = { sudden: [12, 0.40, 0.05], support: 2, due: 3, turnover: 3 };
  const SUDDEN_MOST = 0.40;            // a name with a higher chance of a sudden drop within 5 trading days is not for quick trades,
  const SUDDEN_RUN = [4, 20];          // nor one with this many sudden drops in so many trading days: since 2018, half of them had another one within 5 days
  const BUY = 65, WATCH = 60, CAP_GATE = 64, CAP_NEWS = 59, CAP_RISK = 59, CAP_HARD = 49;
  const PICKS = 6;                     // a market has at most this many Buys a day: the ones that rose most over 12 months (tested: scripts/research/buys.py, idea E)
  const EXIT_STOP = 3;                 // a Buy's emergency stop: this many typical days below the last close before the purchase
  const P_SURE = 0.95;                 // where no kind of moment has earned the Buy label: the confidence that the average result after costs is above zero that would be needed
  const CALM = 0.6;                    // the average result is never taken to be more than 0.6 of a typical day's move
  const EXPLAIN = 12;                  // from this many of the 30 "how low" points on, the page explains why the price is low
  const MIN_TURNOVER_USD = 2e5;        // below US$200,000 traded on a typical day: too thin
  const LABELS = ["Buy", "Watch", "Avoid"], UNPROVEN = "No tested gain after costs";          // UNPROVEN: the word of December 24 to 28, 2026 for such a Watch; only in older files
  // no: the words this market's scores have not earned (a list; none: all are earned). A Buy that isn't earned is a Watch; a Watch that
  // isn't earned stays a Watch, with the warning beside it (the owner's choice of December 28, 2026)
  const label = (s, no) => (!isNum(s) ? null : s >= BUY && !(no && no.includes("Buy")) ? "Buy" : s >= WATCH ? "Watch" : "Avoid");
  const RANK = { Buy: 2, Watch: 1, Avoid: 0 };
  // the words a market's scores have not earned. Buy: no kind of moment has (kinds, run() of scripts/research/quick_stats.py). Watch: at least 300
  // past trades that scored 60 to 64 made money on average after costs in the held-out years (test_oos)
  const MIN_CASES = 300, SURE_T = 2;
  function unearned(S) {
    const q = ((S || {}).test_oos || []).find((b) => b.label === "Watch") || {}, no = [];
    if (!Object.values((S || {}).kinds || {}).some((k) => k.ok)) no.push("Buy");
    if (!(q.n >= MIN_CASES && q.net > 0)) no.push("Watch");
    return no;
  }
  // which record a security belongs to: the year's losers in its last days, funds, or all other stocks
  const kindOf = (fund, loser) => (loser ? "yearend" : fund ? "fund" : "other");
  // what past Buys of a proven kind made on average before costs: the lower one of the two records. null: not proven
  const buyGross = (K) => (K && K.ok ? Math.min(K.now.gross, K.old.net + K.old.cost) : null);
  // why a kind of moment has no Buy label, as part of a sentence [Pro, Plain]; null: it has one
  function whyNot(S, m, k) {
    const K = ((S || {}).kinds || {})[k] || {}, q = K.now || {}, there = m === "HK" ? "Hong Kong" : "US";
    if (K.ok) return null;
    const who = { yearend: ["the year's losers in its last trading days", "shares that fell a lot this year, bought in its last trading days"], fund: [`${there} funds`, `${there} funds (ETFs)`], other: [`${there} stocks`, `${there} shares`] }[k];
    if (!(q.n >= MIN_CASES)) return [`no Buy label for ${who[0]}: too few past cases with ${BUY} points or more (${(q.n || 0).toLocaleString("en-US")} since 2018)`, `no Buy for ${who[1]} for now: too few past cases with ${BUY} points or more (${(q.n || 0).toLocaleString("en-US")} since 2018) to prove anything`];
    const n = q.n.toLocaleString("en-US"), a = pct(q.net, 2, true), t = (q.net_t || 0).toFixed(1).replace("-", "−"), sold = ["sold by the rule that is used for Buys", "sold in the same way as our Buys"];
    if (!(q.net > 0 && q.net_t >= SURE_T)) return [`no Buy label for ${who[0]}: ${n} past trades with ${BUY} points or more since 2018, ${sold[0]}, returned ${a} on average after costs (t ${t}; 2 is required)`,
      `no Buy for ${who[1]} for now: since 2018, ${n} past trades with ${BUY} points or more, ${sold[1]}, ended at ${a} on average after costs. ${q.net > 0 ? "That can still be luck" : "That is no gain"}`];
    const g = Object.values((q.strict || {}).rows || {}), of = (x) => Math.round(100 * x), few = k === "yearend" ? [` (only ${g.length} year ends, ${q.days} days)`, ` (but they come from only ${g.length} year ends)`] : ["", ""];
    return [`no Buy label for ${who[0]}: ${n} past trades with ${BUY} points or more since 2018 returned ${a} on average after costs${few[0]}, but the rule has not been tested on years nobody had looked at before`,
      `no Buy for ${who[1]} for now: since 2018, ${n} past trades with ${BUY} points or more made ${a} on average after costs${few[1]}. That has not been tested on years we had never looked at`];
  }
  // what is said about Watch in a market whose scores of 60 to 64 made no money after costs in those years: [the short words, the same with
  // its numbers], both in the two wordings; null where Watch is earned. name: the market as the page writes it. The number is the average of
  // the whole market, so it never stands in a stock's row (the owner's choice of December 28, 2026): lists show it once, in QTUI.recordPanel
  function warning(S, name) {
    if (!unearned(S).includes("Watch")) return null;
    const b = ((S || {}).test_oos || []).find((x) => x.label === "Watch") || {}, n = b.n || 0, few = n < MIN_CASES || !isNum(b.net), flat = !few && Math.abs(b.net) < 0.00005, y = `2020–${String((S || {}).last || "").slice(0, 4)}`;
    const place = name === "US" ? "the US" : name;
    const more = few ? J(`too few past trades with 60 to 64 points in ${name} to judge them`, `too few past trades with 60 to 64 points in ${name} to know what they are worth`)
      : J(`past ${name} trades that scored 60 to 64 returned ${pct(b.net, 2, true)} on average after costs (${n.toLocaleString("en-US")} trades, ${y}, held-out years); Watch here means one of the better scores, not an expected profit`,
        `past ${name} trades with 60 to 64 points ${flat ? "made nothing" : `ended at ${pct(b.net, 2, true)}`} on average after costs (${n.toLocaleString("en-US")} trades, ${y})${b.net_t > -SURE_T ? ", too close to zero to call it a loss or a gain" : ""}. Watch here means one of the better scores, not that it will make money`);
    return [`${few ? "too few past trades" : "not proven"} in ${place}`, more];
  }

  // standard normal distribution function (Abramowitz and Stegun 7.1.26, error below 1.5e-7)
  function Phi(z) {
    if (!isNum(z)) return null;
    const t = 1 / (1 + 0.3275911 * Math.abs(z) / Math.SQRT2);
    const y = 1 - ((((1.061405429 * t - 1.453152027) * t + 1.421413741) * t - 0.284496736) * t + 0.254829592) * t * Math.exp(-z * z / 2);
    return z >= 0 ? 0.5 * (1 + y) : 0.5 * (1 - y);
  }

  // ------------------------------------------------------------------ days
  const DAY = 86400000;
  const iso = (t) => new Date(t * DAY).toISOString().slice(0, 10);
  const dayOf = (s) => { const t = Date.parse(String(s || "").slice(0, 10) + "T00:00:00Z"); return isFinite(t) ? Math.round(t / DAY) : null; };
  const dow = (t) => (((t + 4) % 7) + 7) % 7;                          // 0 = Sunday (day 0, Jan 1, 1970, was a Thursday)
  // no trading on day t: the exchanges' own list (site/calendar.js), and by rule around the turn of any year (the score's past tests)
  function closed(t, market) {
    if (dow(t) === 0 || dow(t) === 6 || CAL.holiday(iso(t), market)) return true;
    const x = iso(t), y = +x.slice(0, 4), md = x.slice(5), xmas = dow(dayOf(`${y}-12-25`)), ny = dow(dayOf(`${y}-01-01`));
    if (md === "12-25" || md === "01-01") return true;
    if (market === "HK") return (md === "12-26") || (md === "12-27" && (xmas === 0 || xmas === 6)) || (md === "01-02" && ny === 0);
    return (md === "12-24" && xmas === 6) || (md === "12-26" && xmas === 0) || (md === "01-02" && ny === 0);
  }
  // trading days left in the year after day t (0 on the last one)
  function leftInYear(t, market) {
    const end = dayOf(iso(t).slice(0, 4) + "-12-31");
    let n = 0;
    for (let q = t + 1; q <= end; q++) if (!closed(q, market)) n++;
    return n;
  }
  // trading days after day a, up to and with day b
  function tradingDays(a, b, market) { let n = 0; for (let q = a + 1; q <= b; q++) if (!closed(q, market)) n++; return n; }
  // trading days from the last price of a stock's file to its next results; null: no date
  function toResults(r) {
    const a = dayOf(r.price_date), b = dayOf((r.short_term || {}).next_results_date);
    return a === null || b === null || b <= a ? null : tradingDays(a, b, r.market);
  }
  function tradingDay(t, k, market) { let q = t; while (k > 0) { q++; if (!closed(q, market)) k--; } return q; }

  // ------------------------------------------------------------------ prices with dividends added back
  // every price before an ex-dividend day is lowered by that dividend's share of the price, so the last price stays as it is
  function adjust(d, div) {
    const n = d.c.length, f = new Float64Array(n).fill(1);
    for (const [t, amt] of div || []) {
      let k = 0;
      while (k < n && d.t[k] < t) k++;
      if (k <= 0 || k >= n || !(amt > 0) || !(d.c[k - 1] > 0) || amt / d.c[k - 1] > 0.5) continue;
      f[k - 1] *= 1 - amt / d.c[k - 1];
    }
    for (let k = n - 2; k >= 0; k--) f[k] *= f[k + 1];
    const m = (xs) => xs.map((v, i) => (isNum(v) ? v * f[i] : v));
    return { t: d.t, o: m(d.o || d.c), h: m(d.h), l: m(d.l), c: m(d.c), v: d.v || [] };
  }

  // ------------------------------------------------------------------ how low: chart facts on the last day
  // P.partial: the last bar is a day that is still trading, so its volume doesn't count for the usual turnover
  // P.flat: trading days ahead on which the price is taken to stay as it is (to look ahead): the changes over 5, 20 and 250 days
  // are then measured up to the last of them; the averages, the RSI, the typical day and the support stay those of today
  function facts(P) {
    const d = P && P.d, flat = (P && P.flat) || [], skip = flat.length;
    if (!d || !d.c || d.c.length < 60) return null;
    const a = adjust(d, P.div), c = a.c, n = c.length, k = n - 1;
    const avg = (w) => { if (n < w) return null; let s = 0; for (let i = n - w; i < n; i++) s += c[i]; return s / w; };
    const ret = (w) => { const j = Math.min(k, k - w + skip); return j >= 0 && c[j] > 0 ? c[k] / c[j] - 1 : null; };
    const atr = IND.atr(a.h, a.l, c, 14)[k], rsi = IND.rsi(c, 14)[k];
    if (!isNum(atr) || !(c[k] > 0)) return null;
    const lowest = (w) => { let j = n - w; for (let i = n - w; i < n; i++) if (a.l[i] <= a.l[j]) j = i; return { p: a.l[j], t: a.t[j], w }; };
    // support: the nearest of the 10-, 20-, 60- and 250-day lows that is at least a quarter of a typical day below the price
    let sup = null;
    for (const w of [10, 20, 60, 250]) {
      if (n < w) continue;
      const s = lowest(w), gap = (c[k] - s.p) / atr;
      if (gap >= 0.25 && (!sup || gap < sup.gap - 1e-12)) sup = Object.assign(s, { gap });
    }
    let hi = -Infinity;
    for (let i = Math.max(0, n - 250); i < n; i++) hi = Math.max(hi, a.h[i]);
    const tv = [], whole = P.partial ? n - 1 : n;                                                                         // a volume of null: not known, so the day doesn't count
    for (let i = Math.max(0, whole - 20); i < whole; i++) if (isNum(d.c[i]) && isNum(d.v && d.v[i])) tv.push(d.c[i] * d.v[i]);
    const paid = (w) => (P.div || []).reduce((s, [t, amt]) => s + (t > d.t[Math.max(0, k - w)] && t <= d.t[k] && amt > 0 ? amt : 0), 0);
    // the 12-month change at the last full close: it decides who is one of the year's losers, as in the test, so that a price moving around
    // the 20% line during the day doesn't switch a label on and off
    const kf = P.partial && !skip ? k - 1 : k, j250 = Math.min(kf, kf - 250 + skip), y250 = j250 >= 0 && c[j250] > 0 && c[kf] > 0 ? c[kf] / c[j250] - 1 : null;
    const s20 = avg(20), s50 = avg(50), s200 = avg(200), rel = (s) => (isNum(s) ? c[k] / s - 1 : null);
    // how much it moves, for the chance of a sudden drop: at the last full close, and during a trading day with the day so far as well
    const chg = MP.changes(c), sizes = (P.partial ? [k - 1, k] : [k]).map((j) => ({ own: MP.own(chg, j), range: IND.atr(a.h, a.l, c, 14)[j] / c[j] }));
    // a close is above its 5-day average exactly when it is above the average of the 4 closes before it: that price for the last bar's day, and for the next one
    const four = (j) => (j >= 3 ? (c[j] + c[j - 1] + c[j - 2] + c[j - 3]) / 4 : null);
    return { close: c[k], line: [four(k - 1), four(k)], atr, atrPct: atr / c[k], rsi, r1: ret(1), r5: ret(5), r20: ret(20), r250: ret(250), y250, s20, s50, s200, d20: rel(s20), d50: rel(s50), d200: rel(s200),
             rsi2: IND.rsi(c, 2)[k], above200: isNum(s200) && c[k] > s200, trend50: isNum(s50) && isNum(s200) && s50 > s200, brk: skip ? { on: false, vr: null } : breakout(a, k), top: n >= 250 && c[k] >= 0.97 * hi,
             mom: n > 252 && c[k - 252] > 0 && c[k - 21] > 0 ? c[k - 21] / c[k - 252] - 1 : null,        // 12 months without the last one
             sizes, drops20: Math.max(...(P.partial ? [k - 1, k] : [k]).map((j) => MP.drops(chg, SUDDEN_RUN[1], j))), chg: { t: a.t.slice(-251), r: chg.slice(-251) }, support: sup, high: hi, dd: c[k] / hi - 1, div5: paid(5), div20: paid(20), turnover: M.median(tv), idle: [tv.filter((v) => !(v > 0)).length, tv.length], day: skip ? flat[skip - 1] : d.t[k], days: skip ? d.t.concat(flat) : d.t };
  }

  // a breakout: the close is above every high of the 50 days before, on at least 1.5 times their average volume, out of a quiet
  // spell (yesterday the closes of the last 20 days were spread about as little as at any time in 120 days)
  function breakout(a, k) {
    // days whose volume the source did not send are left out of the average; at least 40 of the 50 must be known
    const v = (a.v || []).slice(Math.max(0, k - 50), k).filter(isNum), vr = k >= 50 && isNum(a.v[k]) && v.length >= 40 ? a.v[k] / (v.reduce((p, q) => p + q, 0) / v.length) : null;
    if (k < 139 || !isNum(vr)) return { on: false, vr };
    const width = (j) => { let m = 0, q = 0; for (let i = j - 19; i <= j; i++) m += a.c[i] / 20; for (let i = j - 19; i <= j; i++) q += (a.c[i] - m) ** 2 / 20; return Math.sqrt(q) / m; };
    let top = -Infinity, calm = Infinity;
    for (let i = k - 50; i < k; i++) top = Math.max(top, a.h[i]);
    for (let j = k - 120; j < k; j++) calm = Math.min(calm, width(j));
    return { on: a.c[k] >= top && vr >= MOMENT.breakout[2] && width(k - 1) <= 1.25 * calm, vr };
  }

  // how low: 0-30 points
  function lowPoints(x) {
    const fall = (v, w) => (isNum(v) ? w[0] * clamp(-v / w[1], 0, 1) : 0);
    const p = { drop5: fall(x.r5, LOW.drop5), drop20: fall(x.r20, LOW.drop20), avg20: fall(x.d20, LOW.avg20), rsi: isNum(x.rsi) ? LOW.rsi[0] * clamp((50 - x.rsi) / LOW.rsi[1], 0, 1) : 0,
                support: x.support ? LOW.support[0] * clamp((3 - x.support.gap) / 2, 0, 1) : 0 };
    return { score: Object.values(p).reduce((a, b) => a + b, 0), parts: p };
  }
  // "low": the kind of fall the history tables look at
  const isLow = (x, fund) => (isNum(x.rsi) && x.rsi < 30) || (fund ? x.r5 <= -0.04 || x.r20 <= -0.10 : x.r5 <= -0.05 || x.r20 <= -0.15);
  // stop: a quarter of a typical day under the nearest support, never closer than 1 or further than 2 typical days; 1.5 without one
  const stopDist = (x) => clamp(x.support && x.support.gap <= 1.75 ? x.support.gap + 0.25 : 1.5, 1, 2);

  // the market's own last 5 days and the time of year: which kind of week it is
  function marketNow(P, market) {
    const x = facts(P);
    if (!x) return null;
    const left = leftInYear(x.day, market);
    return { day: iso(x.day), r5: x.r5, left, state: stateOf(x.r5, left) };
  }
  const stateOf = (r5, left) => (r5 <= -0.05 ? "fall5" : r5 <= -0.03 ? "fall3" : left <= 9 ? "yearend" : "normal");
  const lostYear = (x) => (isNum(x.y250) ? x.y250 : isNum(x.r250) ? x.r250 : 0);
  // the moments professionals trade. rs: the share of the market's stocks with a lower 12-month return (scripts/quick_grades.js)
  function setups(x, o) {
    const { fund, market, left, rs, news } = o, trend = !!(x.above200 && x.trend50), bad = !fund && !!(news.bad || news.shares);
    const good = !fund && !!news.results && x.r5 >= 0.05 && !bad, brk = !fund && !!(x.brk && x.brk.on);
    return { trend, bad, good, brk, dip: trend && isNum(x.rsi2) && x.rsi2 < 5 && isNum(rs) && rs >= (fund ? 0.5 : 0.7), loser: market === "US" && !fund && left <= 4 && lostYear(x) <= -0.20,
             hot: !fund && (x.r5 >= 0.08 || rsiUp(x) > 75) && !good && !brk, high: !fund && !!x.top && trend && !brk };
  }

  // what is going on now, in a few words, for the card and the list
  const SETUP = {
    due: J("Results due within 5 trading days", "Its results come out within a week"), sell: J("Market-wide sell-off", "The whole market is falling"),
    results: J("Decline on results", "It fell after its results"), newshares: J("Decline on bad news or new shares", "It fell after bad news or a sale of new shares"),
    loser: J("Year-end rebound candidate", "One of the year's losers, in the days when they often bounce"), good: J("Strong reaction to results", "It jumped after good results"),
    break: J("Breakout on high volume", "It broke out to a new high with heavy trading"), dip: J("Pullback in a strong uptrend", "Short dip in a strong, rising price"),
    dipping: J("Pullback developing in a strong uptrend", "Starting to dip in a strong, rising price"),
    own10: J("Down 10% or more in 5 trading days", "It fell 10% or more in 5 trading days"), own5: J("Down 5–10% in 5 trading days", "It fell 5–10% in 5 trading days"), slide: J("Low after a decline", "Low after a fall"),
    hot: J("Extended after a sharp rise", "It has just run up: late to buy"), high: J("Near its 250-day high in an uptrend", "Near its highest price in 250 trading days, and rising"),
    strong: J("Strong uptrend, no entry signal", "Strong and rising, but no special moment"), none: J("No set-up", "Nothing special now"),
  };
  function setupKind(x, o, dip) {        // dip: the points earned for a short dip (0-20)
    const s = o.set, k = { sell10: "sell", f_sell: "sell", f_dip: "dip", f_low: "slide", f_none: "none" }[o.sit] || o.sit;
    if (k === "due" || k === "sell") return k;
    if (s.loser && ranUp(x) < 0.5) return "loser";
    if (k !== "none") return k;
    if (dip >= MOMENT.dip / 4) return "dipping";
    if (x.r5 >= 0.08 || rsiUp(x) > 75) return "hot";
    if (x.top && s.trend) return "high";
    return s.trend && isNum(o.rs) && o.rs >= 0.7 ? "strong" : "none";
  }

  const over = (v, a, b) => (isNum(v) ? clamp((v - a) / (b - a), 0, 1) : 0);
  // RSI compares rises with falls, not with the price: a money-market fund that creeps up 0.3% a month, or a share that moved once, has an RSI near 100.
  // So a high RSI is a run-up only when the price is at least 2% higher than 20 trading days ago (in the past prices this changes 1 stock-day in 10,000)
  const ROSE = 0.02, rsiUp = (x) => (isNum(x.rsi) && x.r20 >= ROSE ? x.rsi : 0);
  // how far the price has just run away: 0 (up to +5% in 5 trading days and RSI(14) 70) to 1 (from +15% or RSI 85)
  const ranUp = (x) => Math.max(over(x.r5, MOMENT.run[1], MOMENT.run[2]), over(rsiUp(x), MOMENT.run[3], MOMENT.run[4]));

  // is now a good moment? (0-30, 10 is an ordinary day)
  function momentPart(x, o, low) {
    const Q = MOMENT, s = o.set, up = ranUp(x);
    const p = { usual: Q.usual, dip: Q.dip * over(x.rsi2, ...Q.depth) * over(o.rs, ...Q.strong) * (s.trend ? 1 : 0), low: Q.rebound * low / 30 };
    const good = s.good && isNum(Q.good[o.market]);
    p.run = good || s.brk ? 0 : -Q.run[0] * up;
    p[p.dip > p.low ? "low" : "dip"] = 0;                              // the larger of the two counts
    let score = p.usual + p.dip + p.low + p.run, lift = null;
    const least = (k, v) => { if (v > score) { score = v; lift = [k, v]; } };        // at least this many points
    if (s.brk) least("break", Q.breakout[0] + Q.breakout[1] * over(x.brk.vr, Q.breakout[2], Q.breakout[3]));
    if (good) least("good", Q.good[o.market]);
    if (s.loser) least("loser", Q.usual + (Q.loser - Q.usual) * (1 - up));             // the rebound of a loser that has already run up is partly over
    return { score: clamp(score, 0, PARTS.moment), parts: p, lift };
  }

  // is it one of the strong ones? (0-20)
  function strengthPart(x, rs) {
    const p = { rank: STRENGTH.rank * (isNum(rs) ? rs : 0), above200: x.above200 ? STRENGTH.above200 : 0, trend50: x.trend50 ? STRENGTH.trend50 : 0 };
    return { score: p.rank + p.above200 + p.trend50, parts: p };
  }

  // how much a fund moves with its market's index: slope over the last 250 days, held between 0 and 1
  function beta(P, IX) {
    if (!P || !P.d || !IX || !IX.d) return null;
    const a = adjust(P.d, P.div), b = adjust(IX.d, IX.div), at = new Map(b.t.map((t, i) => [t, i]));
    const xs = [], ys = [];
    for (let i = Math.max(1, a.t.length - 250); i < a.t.length; i++) {
      const j = at.get(a.t[i]), j0 = at.get(a.t[i - 1]);
      if (j === undefined || j0 === undefined || !(a.c[i - 1] > 0) || !(b.c[j0] > 0)) continue;
      ys.push(Math.log(a.c[i] / a.c[i - 1])); xs.push(Math.log(b.c[j] / b.c[j0]));
    }
    const n = xs.length;
    if (n < 60) return null;
    const mx = xs.reduce((s, v) => s + v, 0) / n, my = ys.reduce((s, v) => s + v, 0) / n;
    let sxy = 0, sxx = 0;
    for (let i = 0; i < n; i++) { sxy += (xs[i] - mx) * (ys[i] - my); sxx += (xs[i] - mx) ** 2; }
    return sxx > 0 ? clamp(sxy / sxx, 0, 1) : null;
  }

  // ------------------------------------------------------------------ official company news of the last 5 trading days
  const BAD = new Set(["bankrupt", "restate", "delist", "default", "impair", "cyber", "late", "legal"]), SHARES = new Set(["dilute", "offer"]);
  const KIND = {
    bankrupt: J("bankruptcy filing", "it filed for bankruptcy"), restate: J("past accounts can no longer be relied on", "its past accounts can't be relied on"),
    delist: J("exchange listing notice (delisting risk)", "the exchange warned it could lose its listing"), default: J("debt default or acceleration", "it broke a loan agreement or must repay a loan early"),
    impair: J("material impairment", "it wrote down the value of something it owns"), cyber: J("material cybersecurity incident", "a serious computer attack"),
    late: J("late financial report", "its financial report is late"), legal: J("investigation or legal action", "an investigation or court case"),
    results: J("financial results", "its results"), warn: J("profit warning", "a warning that profit will be lower"), good: J("positive profit alert", "a notice that profit will be higher"),
    dilute: J("new shares (placing, rights issue or convertible)", "it is selling new shares, so each old share owns less"), offer: J("prospectus for new securities (shares or bonds)", "it is selling new shares or bonds"),
    control: J("change of control", "it has new owners in charge"), restruct: J("restructuring", "it is reorganizing (often closures or job cuts)"), deal: J("material agreement or transaction", "it signed or closed a big deal"),
    endeal: J("termination of a material agreement", "a big contract ended"), auditor: J("change of auditor", "it changed the firm that checks its accounts"), people: J("management or board change", "a change of bosses or directors"),
    debt: J("new debt", "it borrowed money"), update: J("business update", "a business update"), report6k: J("Form 6-K report", "a report to the SEC (Form 6-K)"), takeover: J("takeover or privatization", "a takeover offer"),
    unusual: J("statement on unusual price or volume movements", "a statement about unusual price moves"), halt: J("trading halt or suspension", "trading was paused"), inside: J("inside information", "important company news (\"inside information\")"),
    buyback: J("share buyback", "it bought back its own shares"),
  };
  const hm = (min) => `${String(Math.floor(min / 60)).padStart(2, "0")}:${String(min % 60).padStart(2, "0")}`;
  const closeTime = (date, market) => hm(CAL.hours(date, market).close);      // "16:00", earlier on half days
  // rows: the security's filings (filings.json); t: its trading days. A filing after the close belongs to the next trading day.
  function official(rows, t, checked, resultDays, market = "US") {
    const k = t.length - 1, from = t[Math.max(0, k - H)], out = { checked: !!checked, results: null, bad: null, shares: null, other: [], pending: null, buyback: null, good: null, takeover: null, older: null };
    const from20 = t[Math.max(0, k - 20)];
    for (const r of rows || []) {
      const d = dayOf(r.d), q = d === null ? null : d + (String(r.t || "") >= closeTime(iso(d), market) ? 1 : 0);
      if (q === null || q <= from) {                                 // older than 5 trading days: no points; only a takeover, and what a 20-day fall began with
        if (r.k === "takeover" && !out.takeover) out.takeover = r;
        if (q !== null && q > from20 && !out.older && (r.k === "results" || BAD.has(r.k) || SHARES.has(r.k))) out.older = r;
        continue;
      }
      if (r.k === "results" && (q > t[k] || r.after)) out.pending = out.pending || r;            // published after this price (r.after: later on the same day): not in it yet
      else if (r.k === "results") out.results = out.results || r;
      else if (BAD.has(r.k)) out.bad = out.bad || r;
      else if (SHARES.has(r.k)) out.shares = out.shares || r;
      else if (r.k === "takeover") out.takeover = out.takeover || r;
      else if (r.k === "buyback") out.buyback = out.buyback || r;
      else if (r.k === "good") { out.good = out.good || r; out.other.push(r); }
      else out.other.push(r);
    }
    const past = (a, b) => (resultDays || []).filter((x) => x > a && x <= b).pop();      // the results calendar knows days the lists may miss
    if (!out.results) { const q = past(from, t[k]); if (q !== undefined) out.results = { d: iso(q), k: "results", u: null }; }
    if (!out.older) { const q = past(from20, from); if (q !== undefined) out.older = { d: iso(q), k: "results", u: null }; }
    return out;
  }

  // the kind of moment: the first that applies, as in the history tables
  function situation(o) {
    const { x, fund, state, due, news, set } = o, sell = state === "fall3" || state === "fall5", low = isLow(x, fund);
    if (fund) return sell ? "f_sell" : set.dip ? "f_dip" : low ? "f_low" : "f_none";
    if (due) return "due";
    if (sell) return x.r5 <= -0.10 ? "sell10" : "sell";
    if (low && news.results) return "results";
    if (low && set.bad) return "newshares";
    if (set.good) return "good";
    if (set.brk) return "break";
    if (set.dip) return "dip";
    if (x.r5 <= -0.10) return "own10";
    if (x.r5 <= -0.05) return "own5";
    return low ? "slide" : "none";
  }

  // ------------------------------------------------------------------ the average result, step by step
  // S: one market's part of quick_stats.json. Every step is a measured average, shrunk by its own uncertainty; the standard error
  // is the one before shrinking, plus that of the trade against its index (gap_se). A sign's effect is measured in typical days
  // (ATR), so it moves a jumpy stock's average more than a calm one's.
  // usual: the same with an ordinary week's market average; at the turn of the year we must be sure with that one too (few
  // year-ends exist, so nobody can say that their higher average is more than luck)
  function expected(S, o) {
    const { x, fund, state, sit, rank, rs, set } = o, low = isLow(x, fund), b = fund ? (isNum(o.beta) ? o.beta : 0) : 1;
    const B = S.base[state], steps = [["market", B[0] * b]];
    let v = (B[1] * b) ** 2 + (S.gap_se || 0) ** 2;
    if (!fund && S.gap) steps.push(["gap", S.gap]);
    const sign = (k, on, w = 1) => { const e = S.effects[k]; if (on && e && w > 0) { steps.push([k, w * e[0] * x.atrPct]); v += (w * e[1] * x.atrPct) ** 2; } };
    if (!fund) {
      for (const k of ["own5", "own10", "slide", "results", "sell10"]) sign(k, sit === k);
      sign("newshares", low && set.bad && sit !== "due");
      for (const k of ["dip", "good", "hot", "high"]) sign(k, set[k]);
      sign("loser", set.loser, 1 - ranUp(x));                          // it fades as the price runs up
      sign("break", set.brk);
      sign("strong", isNum(rs) && rs >= 0.9);
      sign("weak", isNum(rs) && rs <= 0.1);
      sign("rank_low", low && isNum(rank) && rank < 0.5);
      sign("rank_high", isNum(rank) && rank > 0.9);
    }
    steps.push(["plan", S.plan]);
    let gross = steps.reduce((s, q) => s + q[1], 0);
    const most = CALM * x.atrPct;
    if (gross > most) { steps.push(["calm", most - gross]); gross = most; }
    const normal = (q) => expected(S, Object.assign({}, o, { state: "normal" }, q)), u = state === "yearend" ? normal() : null;
    // third: also without the year's losers' rebound, which was measured at the turn of the year only (shown on the page, not used for the label)
    return { gross, se: Math.sqrt(v), steps, usual: u && [u.gross, u.se].concat(!fund && set.loser ? [normal({ set: Object.assign({}, set, { loser: false }) }).gross] : []) };
  }

  // the past results of this trade after this kind of moment, re-weighted (exponential tilting) so that their average is the
  // expected result; the chances then belong to that average. rows: [share, result, first target, target, stop] per result
  // band, results in typical days
  function tilt(rows, n, ev) {
    let th = 0, w = null;
    for (let i = 0; i < 60; i++) {
      let s = 0, m = 0, q = 0;
      w = rows.map((r) => { const y = r[1] * n, u = r[0] * Math.exp(th * y); s += u; m += u * y; q += u * y * y; return u; });
      m /= s;
      w = w.map((u) => u / s);
      if (Math.abs(m - ev) < 1e-8) break;
      th += clamp((ev - m) / Math.max(q / s - m * m, 1e-9), -60, 60);
    }
    return w;
  }
  const CURVE = [0, 0.0005, 0.001, 0.002, 0.003, 0.004, 0.006, 0.01, 0.015, 0.02, 0.03];       // costs at which the chance of a gain is stored
  function curveAt(grid, y, x) {
    if (x <= grid[0]) return y[0];
    for (let i = 1; i < grid.length; i++) if (x <= grid[i]) return y[i - 1] + (y[i] - y[i - 1]) * (x - grid[i - 1]) / (grid[i] - grid[i - 1]);
    return y[y.length - 1];
  }
  // stats: quick_stats.json; sit: the kind of moment; ks: stop distance and n: ATR / price; ev: average result before costs
  function odds(stats, market, sit, ks, n, ev) {
    const T = stats.markets[market].situations, t = T[sit] || T[String(sit).startsWith("f_") ? "f_none" : "none"], S = stats.stops, m = clamp(n, 1e-3, 1);
    let j = 0;
    while (j < S.length - 2 && ks > S[j + 1]) j++;
    const g = clamp((ks - S[j]) / (S[j + 1] - S[j]), 0, 1), o = { p1: 0, pt: 0, ps: 0, pn: 0, rt: 0, rs: 0, rn: 0, gain: CURVE.map(() => 0) };
    for (const [s, share] of [[S[j], 1 - g], [S[j + 1], g]]) {
      if (!(share > 0)) continue;
      const rows = t.h[s.toFixed(1)], w = tilt(rows, m, ev);
      rows.forEach((r, i) => {
        const u = share * w[i], y = r[1] * m, pn = 1 - r[3] - r[4];
        o.p1 += u * r[2]; o.pt += u * r[3]; o.ps += u * r[4]; o.pn += u * pn; o.rt += u * r[3] * y; o.rs += u * r[4] * y; o.rn += u * pn * y;
        // the share of the band above each cost (bands are 0.2 typical days wide, evenly filled)
        const lo = Math.floor(r[1] * 5 + 1e-9) / 5;
        CURVE.forEach((c, q) => { o.gain[q] += u * (Math.abs(r[1]) < 3.4 ? clamp((lo + 0.2 - c / m) / 0.2, 0, 1) : y > c ? 1 : 0); });
      });
    }
    o.rt = o.pt > 0 ? o.rt / o.pt : null; o.rs = o.ps > 0 ? o.rs / o.ps : null; o.rn = o.pn > 0 ? o.rn / o.pn : null;
    const x = SHARP / m, beyond = x > stats.grid[stats.grid.length - 1];
    return Object.assign(o, { up: beyond ? 0 : curveAt(stats.grid, t.up, x), down: beyond ? 0 : curveAt(stats.grid, t.dn, x), n: t.n, days: t.days, sit });
  }

  // ------------------------------------------------------------------ costs: half the spread + fees, each way
  // defaults are the site's published assumptions (the nightly ranking uses them); a reader's own settings
  // (site/fees.js) can be passed as { exchange, brokerage, minComm, value }
  const halfSpread = (r) => { const sp = (r.short_term || {}).spread; return (isNum(sp) ? sp : (r.market === "HK" ? 0.001 : 0.0005)) / 2; };
  function costs(r, fs) {
    const st = r.short_term || {}, half = halfSpread(r);
    let fee = isNum(st.fees_per_side) ? st.fees_per_side : (r.market === "HK" ? 0.0014 : 0.00001);
    if (fs && isNum(fs.exchange)) {
      const v = isNum(fs.value) && fs.value > 0 ? fs.value : 10000;
      fee = fs.exchange + Math.max(fs.minComm || 0, (fs.brokerage || 0) * v) / v;
    }
    return { buy: half + fee, sell: half + fee, roundTrip: 2 * (half + fee) };
  }

  // ------------------------------------------------------------------ the plan: entry, stop, target range
  // levels sit on prices the exchange accepts at that price: Hong Kong's table of price steps, whole US cents
  const at = (r, x) => ({ market: r.market, price: x, is_etf: !!r.is_etf });
  const level = (r, x, dir) => M.roundToStep(at(r, x), x, dir);
  const show = (r, x) => M.price(at(r, x), x);
  // off: a dividend the next buyer no longer gets. The price opens lower by about that much, so everything is measured from there.
  function plan(r, x, off) {
    const C = M.snap(r.price, M.step(r)), E = off > 0 && off < C / 2 ? C - off : C, A = x.atr, ks = stopDist(x), step = M.step(at(r, E));
    const S = Math.min(level(r, E - ks * A, -1), level(r, E - step, -1)), T1 = Math.max(level(r, E + K1 * A, -1), level(r, E + step, 1)), T2 = Math.max(level(r, E + KT * A, -1), level(r, T1 + step, 1));
    return { entry: E, close: C, stop: S, t1: T1, target: T2, ks, rr: (T2 - E) / (E - S) };
  }

  // ex-dividend dates inside the trade (filings.json: { x date, a HK dollars per share or null, raw as announced, u }).
  // next: on the day we would buy; later: while we would hold it (then we get the dividend, and the price falls by about as much)
  // today: we would buy now, during day t, not at the next open
  function exDividend(rows, t, market, today) {
    const day1 = today ? t : tradingDay(t, 1, market), end = tradingDay(t, H, market), next = [], later = [];
    for (const q of rows || []) { const d = dayOf(q.x); if (d === null || d <= t || d > end) continue; (d <= day1 ? next : later).push(q); }
    const known = next.filter((q) => isNum(q.a) && q.a > 0);
    return next.length || later.length ? { next, later, off: known.reduce((a, q) => a + q.a, 0), unknown: next.length > known.length } : null;
  }

  // Announced days from which a share is another thing (filings.json, "changes": { k kind, x first day, n new shares for every per held at p HK
  // dollars, f the factor by which the older prices were corrected }). ahead: the first one inside the trade; open: one that has just passed and
  // isn't in the older prices yet (a split is: the price source itself corrects the older prices for it)
  function shareChange(rows, t, market) {
    const end = tradingDay(t, H, market);
    for (const q of (rows || []).slice().sort((a, b) => (a.x < b.x ? -1 : 1))) {
      const d = dayOf(q.x);
      if (d === null || d > end) continue;
      if (d > t) return { q, ahead: true };
      if (!isNum(q.f) && q.k !== "split" && q.k !== "merge") return { q, ahead: false };
    }
    return null;
  }
  // what one share should be worth after new shares at a price below the market's, or for nothing: the exchange works it out in the same way
  function afterRights(q, price) {
    const more = q.n > 0 && q.per > 0 && (q.k === "bonus" || q.p > 0) ? q.n / q.per : 0, v = more ? (price + more * (q.p || 0)) / (1 + more) : null;
    return v && v < price ? v : null;
  }
  const CHANGE = {
    rights: ["a rights issue: from that day a buyer no longer gets the right to the new shares", "it sells new shares to its shareholders, and from that day a buyer no longer gets the right to them"],
    offer: ["an open offer of new shares: from that day a buyer no longer gets the right to them", "it offers new shares to its shareholders, and from that day a buyer no longer gets the right to them"],
    bonus: ["a bonus issue: from that day a buyer no longer gets the free shares", "it gives free shares to its shareholders, and from that day a buyer no longer gets them"],
    split: ["a share split: one share becomes several, and each costs that much less", "one share becomes several, and each costs that much less"],
    merge: ["a share consolidation: several shares become one, which costs that much more", "several shares become one, and it costs that much more"],
    gift: ["a distribution in kind: from that day a buyer no longer gets the shares or units it hands out", "it hands out shares or units of something else, and from that day a buyer no longer gets them"],
  };
  function changeSays(c, r, price) {
    const { q } = c, w = CHANGE[q.k] || CHANGE.rights, to = c.ahead && isNum(price) ? afterRights(q, price) : null, cur = r.currency || "HKD";
    const terms = q.n > 0 && q.per > 0 ? [` (${q.n} new share${q.n === 1 ? "" : "s"} for every ${q.per}${q.p > 0 && q.k !== "bonus" ? ` at ${cur} ${q.p}` : ""})`, ` (${q.n} new share${q.n === 1 ? "" : "s"} for every ${q.per}${q.p > 0 && q.k !== "bonus" ? `, for ${cur} ${q.p} each` : ""})`] : ["", ""];
    const at = to ? [`; by the terms the price goes from ${cur} ${show(r, price)} to about ${show(r, to)} on that day (${pct(to / price - 1)})`, `; if nothing else happens, the price goes from ${cur} ${show(r, price)} to about ${show(r, to)} on that day (${pct(to / price - 1)})`] : ["", ""];
    return c.ahead ? J(`new price scale from ${q.x}, inside a 1-week trade: ${w[0]}${terms[0]}${at[0]}. That is no loss in itself, but no stop, target or forecast holds across that day`,
      `from ${q.x}, within a week, one share is worth something else: ${w[1]}${terms[1]}${at[1]}. That alone is no loss, but no stop, target or forecast works across that day`)
      : J(`new price scale since ${q.x}: ${w[0]}${terms[0]}. The older prices are not corrected for it yet, so no rise or fall can be measured`, `since ${q.x} one share is worth something else: ${w[1]}${terms[1]}. The older prices are not corrected for it yet, so we can't tell how far it rose or fell`);
  }

  // the year-end rebound of the year's losers in the US: how much better they did than comparable stocks on average (the number of
  // the test table; without it, every year counts by its number of cases, 50 at most), and in how many years they did
  function losersEdge(S) {
    const years = (S || {}).losers || [], w = years.map((q) => Math.min(q.n, 50)), sum = w.reduce((a, q) => a + q, 0);
    const T = (S || {}).tested || {}, all = ((T.loser || {}).all || {}).alike, late = (T.loser_up || {}).all;       // late: those that had already run up
    return { avg: all ? all[0] : sum ? years.reduce((a, q, i) => a + q.extra * w[i], 0) / sum : null, up: years.filter((q) => q.extra > 0).length, years, late: late && late.net && late.alike ? late : null };
  }

  // ------------------------------------------------------------------ news (0-10, neutral 5), why it is low, and what could make it rise
  // o: { r, x, fund, market, state, left, low, news: official(), due, web }. web: news judged by fixed rules (scripts/news_rules.js)
  function newsPart(S, o) {
    const { x, fund, market, state, left, low, news, web } = o, pts = [], why = [], us = market === "US";
    const add = (text, p, link, key) => pts.push([text, p, link || null].concat(key ? [key] : []));
    const kind = (q) => KIND[q.k] || J(q.k, q.k), two = (s) => { const i = s.indexOf("\u2063"); return i < 0 ? [s, s] : [s.slice(0, i), s.slice(i + 1)]; };
    const src = us ? "SEC" : "HKEXnews", said = (q) => two(kind(q)), sell = state === "fall3" || state === "fall5", loser = us && !fund && lostYear(x) <= -0.20, set = o.set || {};
    let cause = null;                                                 // why it is low: [kind, text, link]
    if (low || set.dip || o.lowScore >= EXPLAIN) {
      if (news.bad) { const [a, b] = said(news.bad); cause = ["lasting", J(`company-specific bad news: ${a} (${src}, ${news.bad.d})`, `probably lasting: bad company news, ${b} (${src}, ${news.bad.d})`), news.bad.u]; }
      else if (news.shares) { const [a, b] = said(news.shares); cause = ["lasting", J(`supply of new securities: ${a} (${src}, ${news.shares.d})`, `probably lasting: ${b} (${src}, ${news.shares.d})`), news.shares.u]; }
      else if (news.results) cause = ["lasting", J(`new fundamental information: results published ${news.results.d}`, `probably lasting: the company reported results on ${news.results.d}, so the price moved on real news`), news.results.u];
      else if (sell) cause = ["temporary", J(`market-wide decline (index ${pct(o.mk, 1, true)} over 5 trading days)`, `more likely temporary: the whole market fell (${pct(o.mk, 1, true)} in 5 trading days)`), null];
      else if (news.older && !fund && x.r20 <= -0.08) { const q = news.older, [a, b] = said(q); cause = ["mixed", J(`partly fundamental: the ${pct(x.r20, 1, true)} over 20 trading days includes the reaction to ${a} (${q.d})`, `partly lasting: the ${pct(x.r20, 1, true)} over 20 trading days includes the days after ${q.k === "results" ? "its results came out" : "this news: " + b} (${q.d})`), q.u]; }
      else if (news.other.length) { const q = news.other[0], [a, b] = said(q); cause = ["unclear", J(`unclear: company announcement within 5 trading days (${a}, ${src}, ${q.d}); read it`, `not clear: the company published something in the last 5 trading days (${b}, ${src}, ${q.d}), so read it`), q.u]; }
      else if (fund) cause = ["unclear", J("the fall of what the fund holds; no company filings apply to a fund", "not clear: a fund falls because the things it holds fall; funds have no company news of their own"), null];
      else if (news.checked && us) cause = ["temporary", J(`no official company news within 5 trading days (${src})`, `more likely temporary: no official company news in the last 5 trading days (${src})`), null];
      else if (news.checked) cause = ["unclear", J(`no official company news within 5 trading days (${src}); in the Hong Kong test data such declines did not rebound more than other stocks`, `not clear: no official company news in the last 5 trading days (${src}), but in our Hong Kong tests such falls didn't bounce more than other shares`), null];
      else cause = ["unknown", J("unknown: official filings could not be read", "unknown: the official company news could not be read"), null];
      if (loser && left <= 9 && cause[0] === "temporary") cause[1] = J(two(cause[1])[0] + "; year-end tax-loss selling is a likely extra cause", two(cause[1])[1] + "; people selling losers before the year ends, to pay less tax, probably adds to it");
    }
    // the two news feeds explain a fall better than "no official news", but never replace official bad news or results
    if (cause && cause[0] !== "lasting" && web && web.cause) cause = web.cause;
    else if (cause && !sell && !fund && (cause[0] === "temporary" || cause[0] === "unclear") && web && web.industry) {
      const q = web.industry, mid = pct(q.mid, 1, true), me = pct(x.r5, 1, true), off = us && news.checked ? ["; no official company news within 5 trading days", "; no official company news in the last 5 trading days"] : ["", ""];
      cause = ["mixed", J(`industry-wide: the median ${us ? "US" : "Hong Kong"} ${q.name} stock here (${q.n} of them) returned ${mid} over 5 trading days, this one ${me}${off[0]}`, `partly lasting: its whole industry fell. The middle one of ${q.n} ${us ? "US" : "Hong Kong"} shares in “${q.name}” made ${mid} in 5 trading days, this one ${me}${off[1]}`), null];
    }
    // the points: one formula (site/newsmath.js). B, R and M were measured on the years since 2015, the other weights are judgment
    const q = (web && web.eq) || {}, paper = low && !fund && (news.bad || news.shares) ? news.bad || news.shares : null, sure = web && web.sure, due = o.due;
    const eq = NM.points({ p: q.p, n: q.n, v: q.v, up: q.up, down: q.down, raised: q.raised, cut: q.cut, k: q.k, e: due ? 1 : 0, b: paper || sure ? 1 : 0, r: low && !fund && news.results ? 1 : 0, m: low && sell ? 1 : 0 }), T = eq.terms;
    const n2 = (v) => v.toFixed(2).replace("-", "−"), some = (n, one, more) => `${n} ${n === 1 ? one : more}`;
    if (T.tone) add(J(`headline tone: P ${q.p}, N ${q.n}, T ${n2(NM.tone(q.p, q.n))}${isNum(q.v) ? `, volume V ${q.v}` : ""} (${some(q.of, "headline", "headlines")}, 5 trading days)`,
      `words in ${some(q.of, "headline", "headlines")} of the last 5 trading days: ${some(q.p, "good one", "good ones")}, ${some(q.n, "bad one", "bad ones")}`), T.tone, null, "words");
    const act = two((((web || {}).act || {})[q.up > q.down ? "up" : "down"]) || "").map((s) => (s ? `; newest: ${s}` : ""));                        // with its target price and the return before it
    if (T.analysts) add(J(`analyst ratings: ${some(q.up, "upgrade", "upgrades")}, ${some(q.down, "downgrade", "downgrades")}${act[0]}`, `analysts: ${some(q.up, "bank thinks", "banks think")} better of it than before, ${some(q.down, "bank", "banks")} worse${act[1]}`), T.analysts);
    if (T.targets) add(J(`price targets (changes of 5% or more): ${q.raised} raised, ${q.cut} cut`, `target prices changed by 5% or more: ${q.raised} up, ${q.cut} down`), T.targets);
    if (T.confirm) add(J(`the price confirms the headlines: ${pct(q.x, 1, true)} against its market on ${q.day}`, `the price agrees with the headlines: on ${q.day} it did ${pct(q.x, 1, true)} compared with its market`), T.confirm);
    if (T.event) add(due.after ? J("results just published, not in the price yet", "its results have just come out and the price doesn't include them yet") : due.notice ? J(`early company notice expected around ${due.date}`, `it may give an early notice about its figures around ${due.date}`) : J(`results or a legally required report due by ${due.date}`, `its results or a report required by law come out by about ${due.date}`), T.event, null, "due");
    if (T.bad) { const [a, b] = paper ? said(paper) : two(sure.title); add(paper ? J(`${a} (${paper.d})`, `${b} (${paper.d})`) : J(a, b), T.bad, paper ? paper.u : sure.u); }
    if (T.results) add(J(`the fall came with results (${news.results.d})`, `the fall came with its results (${news.results.d})`), T.results, news.results.u);
    if (T.market) add(J("the fall is market-wide", "the whole market fell, not just this one"), T.market);
    // what could make it rise: first the kind of moment, with its own record
    const rec = (k) => ((S.tested || {})[k] || {}).all, seen = (k, pro, plain) => {
      const q = rec(k);
      if (!q || !q.net || !q.extra) return;
      const n = q.n.toLocaleString("en-US"), a = pct(q.net[0], 2, true), e = pct(q.extra[0], 2, true), g = pct(q.gain, 0);
      why.push([J(`${pro}: ${n} past cases in this market since 2015 returned ${a} on average after costs within 5 trading days, ${e} against the average stock on the same days; ${g} ended with a gain`,
        `${plain}: since 2015 this happened ${n} times in this market. Within 5 trading days it made ${a} on average after costs, ${e} compared with the average share on the same days; ${g} of them ended with a gain`), null]);
    };
    if (set.dip && !fund) seen("dip", "Short pullback in a strong uptrend", "A short dip in a strong, rising share");
    if (set.brk) seen("break", "Breakout from a quiet range on high volume", "It broke out of a quiet spell with heavy trading");
    if (set.good) seen("good", "Good reaction to results", "Its price jumped after its results");
    if (state === "yearend") { const Y = S.base.yearend_raw, y = Y.all[0] <= Y.since2003[0] ? Y.all : Y.since2003, z = us ? ["S&P 500", "the US market (S&P 500)"] : ["Hang Seng Index", "the Hong Kong market (Hang Seng Index)"];
      why.push([J(`Turn of the year: signals in the last 10 sessions of the year were followed by an average ${z[0]} return of ${pct(y[0], 2, true)} over 5 trading days (${y[2]} years, positive in ${y[3]}), against ${pct(y[4], 2, true)} in ordinary weeks of the same years`, `The turn of the year: bought in the last 10 trading days of a year, ${z[1]} made ${pct(y[0], 2, true)} on average in 5 trading days (${y[2]} years, a gain in ${y[3]} of them), against ${pct(y[4], 2, true)} in ordinary weeks of the same years`), null]); }
    if (sell) why.push([J(`Rebound after a market-wide decline: after index falls of this size the next 5 trading days averaged ${pct(S.base[state][3], 2, true)}, with large losses in crashes`, `A bounce after the whole market fell: after falls this big, the next 5 trading days made ${pct(S.base[state][3], 2, true)} on average, but with big losses in crashes`), null]);
    if (loser && left <= 9) { const { avg: edge, up, years: L, late } = losersEdge(S), jumped = ranUp(x) > 0 && late, two = L.slice(-2).map((q) => `${pct(q.extra, 1, true)} in ${q.year}`).join(", ");
      why.push([J(`Year-end rebound of the year's losers (${pct(x.r250, 0, true)} over 12 months): bought in the last 5 trading days of the year, they beat comparable stocks by ${pct(edge, 2)} on average, in ${up} of ${L.length} years (the last two: ${two})${left > 4 ? `; the window opens at the close of ${iso(tradingDay(x.day, left - 4, market))}` : "; the window is open"}${jumped ? `. This one has already run up (${pct(x.r5, 1, true)} over 5 trading days, RSI(14) ${Math.round(x.rsi)}): ${late.n} such cases beat comparable stocks by only ${pct(late.alike[0], 2)} and returned ${pct(late.net[0], 2, true)} after costs, so its extra points fade` : ""}`,
        `The year's losers often bounce at the turn of the year (this one: ${pct(x.r250, 0, true)} in 12 months): bought in the last 5 trading days of the year, they did ${pct(edge, 2)} better than similar shares on average, in ${up} of ${L.length} years (the last two: ${two})${left > 4 ? `; those days start at the close of ${iso(tradingDay(x.day, left - 4, market))}` : "; those days are now"}${jumped ? `. But this one has already jumped (${pct(x.r5, 1, true)} in 5 trading days, 14-day RSI ${Math.round(x.rsi)}): the ${late.n} that had done so did only ${pct(late.alike[0], 2)} better than similar shares and made ${pct(late.net[0], 2, true)} after costs, so it gets fewer extra points` : ""}`), null]); }
    if (news.good) why.push([J(`Positive profit alert (${news.good.d})`, `It said its profit will be higher (${news.good.d})`), news.good.u]);
    if (news.buyback) why.push([J(`The company is buying back its own shares (${news.buyback.d})`, `The company is buying back its own shares (${news.buyback.d})`), news.buyback.u]);
    if (!why.length) why.push([J("No specific catalyst found; a rise would have to come from an ordinary rebound", "No special reason found: a rise would have to be an ordinary bounce"), null]);
    // each analyst's action and each find by key words, with its link: they are counted together above
    const note = ((web && web.items) || []).map((it) => { const t = two(it.title), w = two(it.why || ""); return [J(`${it.date}: ${t[0]}${w[0] ? ` (${w[0]})` : ""}`, `${it.date}: ${t[1]}${w[1] ? ` (${w[1]})` : ""}`), it.url || null]; });
    return { score: eq.score, sum: eq.sum, eq: Object.assign({}, q, { e: due ? 1 : 0, b: paper || sure ? 1 : 0, r: low && !fund && news.results ? 1 : 0, m: low && sell ? 1 : 0 }), pts, cause, why, note, checked: fund ? "fund" : news.checked ? "official" : "no" };
  }

  // results due within the next 5 trading days: the site's estimate, or a date named in a news article when that is in these days
  function resultsDue(r, x, news, web) {
    const st = r.short_term || {};
    if (news.pending) return { date: news.pending.d + (news.pending.after && news.pending.t ? " " + news.pending.t : ""), sure: true, after: true };
    const d = dayOf(st.next_results_date), n = d === null ? null : tradingDays(x.day, d, r.market), said = web && web.results ? dayOf(web.results.date) : null;
    if (r.is_etf || news.results) return null;
    if (said !== null && said > x.day && said <= x.day + 7) return { date: web.results.date, sure: false, said: true };
    if (st.next_results_date && isNum(n) && n >= 1 && n <= H) return { date: st.next_results_date, sure: false };
    const e = dayOf(st.next_notice_date), k = e === null ? null : tradingDays(x.day, e, r.market);          // an early notice, weeks before the results
    if (isNum(k) && k >= 1 && k <= H) return { date: st.next_notice_date, sure: false, notice: true };
    const by = legalDate(r, x);
    return by ? { date: iso(by), sure: false, law: true } : null;
  }

  // the last day the law allows for the next report, when it is within the next 7 days and no results have come out since that
  // period ended: in the US 40 days after a quarter and 60 after a year (large companies, forms 10-Q and 10-K); in Hong Kong 2
  // months after a half-year and 3 after a year (results). x.reported: the last known results day; without one nobody can say
  const LAW = { US: (k) => [3 * k, k % 4 ? 40 : 60], HK: (k) => (k % 2 ? null : [3 * k, k % 4 ? 61 : 90]) };
  function legalDate(r, x) {
    const y = dayOf(r.fiscal_year_end), rule = LAW[r.market];
    if (r.is_etf || y === null || !rule || !isNum(x.reported)) return null;
    const at = new Date(y * DAY);
    for (let k = 1; k <= 8; k++) {
      const q = rule(k);
      if (!q) continue;
      const end = Math.round(Date.UTC(at.getUTCFullYear(), at.getUTCMonth() + q[0] + (at.getUTCDate() > 15 ? 1 : 0), 0) / DAY), by = end + q[1];
      if (by > x.day && by <= x.day + 7) return x.reported > end ? null : by;
    }
    return null;
  }

  // is the day of its next results known? The site's estimate, a date in a news article and results that have just come out all count.
  // It isn't for most foreign companies on US exchanges: their filings (Form 6-K) don't say which report holds results
  const dateKnown = (r, news, web) => !!(r.is_etf || news.pending || news.results || (web && web.results) || (r.short_term || {}).next_results_date);

  // how fast it is expected to rise and drop, and the chances of sudden moves within 5 trading days (site/movepace.js). During a trading day a
  // large move today raises them at once; a quiet morning doesn't lower them, because the day isn't over: the higher chance of a drop counts
  function pace(S, x, mk, fund, due) {
    const all = (x.sizes || []).map((q) => { const s = { own: q.own, range: q.range, market: mk.size, due: !!due, fell: mk.r5 <= -0.03 }, e = MP.expect((S.pace || {}).b, s, fund); return e && { ...e, week: fund ? null : MP.week(S.week, s) }; }).filter(Boolean);
    return all.length ? all.reduce((a, b) => (b.drop > a.drop ? b : a)) : null;
  }

  // ------------------------------------------------------------------ how safe is it if things go wrong? (0-20, more is safer)
  // sudden: the chance of a sudden drop; null: not known, no points
  function safetyPart(o) {
    const { x, sudden, due, known, usd } = o;
    const p = { sudden: part(sudden, SAFETY.sudden), support: x.support ? SAFETY.support : 0, due: due || !known ? 0 : SAFETY.due,
                turnover: isNum(usd) && usd > 0 ? SAFETY.turnover * clamp(Math.log(Math.max(usd, MIN_TURNOVER_USD) / MIN_TURNOVER_USD) / Math.log(25), 0, 1) : 0 };
    return { score: p.sudden + p.support + p.due + p.turnover, parts: p };
  }

  // ------------------------------------------------------------------ everything about one security that doesn't depend on costs
  // ctx: { stats, market: marketNow(), beta, rs (strength: share of the market's stocks with a lower 12-month return), filings: [rows],
  //        checked, dividends: [ex-dividend dates], web }
  function core(r, P, ctx) {
    const x = facts(P), mk = ctx.market, S = ctx.stats && ctx.stats.markets[r.market];
    if (!x || !mk || !S || !(r.price > 0) || !(x.atr > 0)) return null;
    const fund = !!r.is_etf, lev = !!(r.etf && r.etf.leveraged_inverse), stale = (r.stale_days || 0) > 1;
    const usd = x.turnover === null ? null : r.currency === "HKD" ? x.turnover / PEG : x.turnover, left = isNum(ctx.left) ? ctx.left : mk.left, state = stateOf(mk.r5, left);
    const news = official(ctx.filings, x.days, ctx.checked, (P.results || []), r.market), web = ctx.web || null, seen = (P.results || []).filter((d) => d <= x.day), due = resultsDue(r, Object.assign({}, x, { reported: seen.length ? seen[seen.length - 1] : null }), news, web), known = dateKnown(r, news, web);
    const q = ((r.short_term || {}).quick_score || {}).score, rank = isNum(q) ? q / 100 : null, low = isLow(x, fund);
    const lo = lowPoints(x), rs = isNum(ctx.rs) ? ctx.rs : null;
    const o = { r, x, fund, market: r.market, state, left, low, lowScore: lo.score, news, due, web, mk: mk.r5, rank, rs, beta: ctx.beta };
    o.set = setups(x, o);
    o.sit = situation(o);
    const ex = exDividend(ctx.dividends, x.day, r.market, !!P.partial);
    const mo = momentPart(x, o, lo.score), pl = plan(r, x, ex ? ex.off : 0), ev = expected(S, o), od = odds(ctx.stats, r.market, o.sit, pl.ks, x.atrPct, ev.gross);
    const hard = [];
    if (stale) hard.push(J(`stale price: no trades for ${r.stale_days} days`, `nobody has traded it for ${r.stale_days} days, so its price is old`));
    if (x.turnover === null) hard.push(J("traded volume not reported, so liquidity can't be checked", "we don't know how much of it is traded, so we can't tell how easily it can be sold"));
    else if (!(x.turnover > 0)) {
      const [none, all] = x.idle || [0, 0];
      hard.push(none < all ? J(`illiquid: no trade on ${none} of the last ${all} days`, `too little traded: on ${none} of the last ${all} days nobody traded it`)
        : J(`no trading in the last ${all || 20} days`, `nobody traded it in the last ${all || 20} days`));
    }
    else if (!(usd >= MIN_TURNOVER_USD)) { const t = `US$${Math.round(usd || 0).toLocaleString("en-US")}`; hard.push(J(`illiquid: typical daily turnover about ${t}, minimum US$200,000`, `too little traded: on a typical day about ${t} changes hands; at least US$200,000 is needed`)); }
    if (x.atrPct > 0.10) hard.push(J(`too volatile for a 1-week trade (ATR ${pct(x.atrPct)} of the price; maximum 10%)`, `too jumpy for a week's trade: it moves about ${pct(x.atrPct)} on a typical day (10% at most)`));
    if (!(x.atrPct >= 0.001)) hard.push(J("negligible price movement (ATR below 0.1% of the price)", "the price hardly moves (less than 0.1% on a typical day), so there is nothing to gain"));
    if (news.takeover && x.atrPct < 0.01) hard.push(J(`takeover offer (official document of ${news.takeover.d}): the price is pinned to the offer (ATR ${pct(x.atrPct)} of the price)`, `a takeover offer (official paper of ${news.takeover.d}) holds the price almost still (it moves about ${pct(x.atrPct)} on a typical day), so there is little left to gain`));
    const change = shareChange(ctx.changes, x.day, r.market);
    if (change) hard.unshift(changeSays(change, r, r.price));             // the reason that matters most comes first
    if (lev) hard.push(J("leveraged or inverse fund: daily resets multiply gains and losses, so over a week its return diverges from the index multiple (regulators warn these products are for experienced traders, typically for one day)", "a fund that multiplies or reverses an index's moves (leveraged or inverse): its gains and losses are multiplied and it starts again every day, so over a week it drifts away from the index (regulators warn these are for experienced traders, usually for one day)"));
    // what stands in the way of a Buy, whatever the costs
    const gates = [];
    if (state === "fall3" || state === "fall5") gates.push(J(`market-wide decline (index ${pct(mk.r5, 1, true)} over 5 trading days, limit −3%): rebounds are positive on average but not reliable, and losses cluster in crashes`, `the whole market is falling (${pct(mk.r5, 1, true)} in 5 trading days; the limit is −3%): bounces make money on average, but not reliably, and in crashes many of them lose at once`));
    if (due) gates.push(due.after ? J(`results published after this price (${due.date}): it has not reacted yet`, `its results came out after this price (${due.date}), so the price doesn't include them yet`)
      : due.said ? J(`results expected on ${due.date} (date from a news article, unconfirmed): the price can gap through the stop`, `results may come out on ${due.date} (a news article says so, not confirmed): the price can jump past the stop`)
        : due.notice ? J(`early company notice on its figures expected around ${due.date}, as last year: the price can gap through the stop`, `it may give an early notice about its figures around ${due.date}, as it did last year: the price can jump past the stop`)
        : due.law ? J(`no results found since the period ended, and the law's last day is about ${due.date}: the price can gap through the stop`, `we haven't seen its latest results yet, and the law wants them by about ${due.date}: the price can jump past the stop`)
        : J(`results expected around ${due.date} (estimated from past announcement dates, unconfirmed): the price can gap through the stop`, `results may come out around ${due.date} (our guess from past dates, not confirmed): the price can jump past the stop`));
    if (!known) gates.push(J("next results date unknown to our sources: check it first, because the price can gap through the stop on that day", "we don't know when its next results come out, so check the date first: the price can jump past the stop on that day"));
    if (!fund && low && news.results) gates.push(J(`the fall came with results (${news.results.d}): such falls rebound less than others`, `the fall came with its results (${news.results.d}): such falls bounce less than others`));
    if (!fund && (news.bad || news.shares)) { const w = news.bad || news.shares, i = KIND[w.k].split("\u2063"); gates.push(J(`official news: ${i[0]} (${w.d})`, `official company news: ${i[1] || i[0]} (${w.d})`)); }
    if (news.takeover && x.atrPct >= 0.01) gates.push(J(`takeover or privatization under way (official document of ${news.takeover.d}): the price follows the offer`, `a takeover is under way (official paper of ${news.takeover.d}), so the price now follows the offer`));
    if (!fund && !news.checked) gates.push(J("official company filings could not be read", "the official company news could not be read"));
    if (ex && ex.unknown) gates.push(J(`ex-dividend on ${ex.next[0].x}, amount not announced: the price levels can't be adjusted for it`, `from ${ex.next[0].x} a buyer no longer gets its dividend, and the amount isn't announced yet, so the price levels here may be too high`));
    // real bad news of the last 5 trading days, found by key words and confirmed by the price
    const danger = [];
    if (web && web.danger) danger.push(web.danger);
    const pc = pace(S, x, mk, fund, due), risk = [];
    if (!pc) risk.push(J("chance of a sudden drop (3% or more in a day) unknown: fewer than 200 of the last 250 trading days have a price", "we can't tell how likely a sudden drop (3% or more in a day) is: fewer than 200 of its last 250 trading days have a price"));
    else if (pc.drop > SUDDEN_MOST) risk.push(J(`${pct(pc.drop, 0)} chance of a sudden drop (3% or more in a day) within 5 trading days; the limit for a quick trade is ${pct(SUDDEN_MOST, 0)}`, `a sudden drop (3% or more in one day) is too likely: about ${Math.round(100 * pc.drop)} in 100 within a week; for a quick trade we allow at most ${Math.round(100 * SUDDEN_MOST)} in 100`));
    if (x.drops20 >= SUDDEN_RUN[0]) risk.push(J(`${x.drops20} sudden drops (3% or more in a day) in the last ${SUDDEN_RUN[1]} trading days; from ${SUDDEN_RUN[0]} on it is not for quick trades: about half of such stocks dropped suddenly again within 5 trading days (US, since 2018)`, `it dropped suddenly (3% or more in one day) on ${x.drops20} of its last ${SUDDEN_RUN[1]} trading days. With ${SUDDEN_RUN[0]} or more we keep it out of quick trades: since 2018, about half of such US shares dropped suddenly again within 5 trading days`));
    const kk = kindOf(fund, o.set.loser), no = whyNot(S, r.market, kk);
    if (no) gates.push(J(...no));
    return { id: r.id, x, fund, lev, stale, hard, danger, gates, usd, ex, change, plan: pl, ev, odds: od, low: lo, isLow: low, sit: o.sit, kind: setupKind(x, o, mo.parts.dip), state, left, due, known, news: newsPart(S, o), set: o.set, moment: mo, strength: strengthPart(x, rs), no: unearned(S), record: kk, buy: buyGross((S.kinds || {})[kk]), sell: !fund && ((S.kinds || {}).other || {}).ok ? sellRule(r, x, pl) : null,
             safety: safetyPart({ x, sudden: pc ? pc.drop : null, due, known, usd }), pace: pc, risk, rank, rs, beta: ctx.beta, asOf: r.price_date };
  }

  // ------------------------------------------------------------------ can it rise or drop? (moves() of scripts/research/quick_stats.py)
  // How often did stocks (or funds) with such a score end higher 5 trading days later, before costs, and how far away did they end?
  // S: the market's record (quick_stats.json); score: as shown; atrp: a typical day's move ÷ price; hard: what makes it untradable, if anything
  // -> { up: the chance that it ends higher, se: its standard error, avg: the same for the average one, lo, hi: 8 of 10 past cases ended
  //      between these changes, lean: -2 to 2, 0 where the chance can't be told from 50% }, or null: not measured for such a security
  const LEAN_T = 2, LEAN_FAR = 0.05;
  function move(S, fund, score, atrp, hard) {
    const M = ((S || {}).moves || {})[fund ? "fund" : "stock"];
    if (!M || !(M.at || []).length || !isNum(score) || !(atrp > 0) || (hard || []).length) return null;
    // between two groups on a straight line; from 65 on the value of the Buys, and nothing below borrows from them (at_score of the script)
    const X = M.at, n = X.length, low = X.filter((a) => a < BUY).length;
    const at = (y) => { if (score >= BUY) return y[n - 1]; if (score <= X[0]) return y[0]; for (let i = 1; i < low; i++) if (score <= X[i]) return y[i - 1] + (y[i] - y[i - 1]) * (score - X[i - 1]) / (X[i] - X[i - 1]); return y[Math.max(0, low - 1)]; };
    const up = M.up + at(M.add), se = Math.hypot(M.se, at(M.add_se)), d = up - 0.5, side = Math.abs(d) < LEAN_T * se ? 0 : Math.sign(d);
    return { up, se, avg: M.up, lo: M.lo * atrp, hi: M.hi * atrp, lean: side * (Math.abs(d) >= LEAN_FAR ? 2 : 1), checked: M };
  }
  const LEAN = { "2": J("Leans up", "More likely to rise"), "1": J("Slight lean up", "A little more likely to rise"), "0": J("No lean: about even", "About even: it can go either way"),
                 "-1": J("Slight lean down", "A little more likely to drop"), "-2": J("Leans down", "More likely to drop") };
  // the same from a row of quick_grades.json. A share that becomes another thing within these days (a rights issue, a split) has no such number
  const moveOf = (S, r, row) => (row.change ? null : move(S, r.is_etf, row.g, (row.f || {}).atrp, row.hard));

  // ------------------------------------------------------------------ the score, with costs (default or the reader's)
  // c: { moment, strength, news, safety (points), gross, se, usual ([average, standard error] with an ordinary week's odds, or null),
  //      gain (curve), hard[], risk[] (a sudden drop is too likely), danger[], gates[], no: words this market's scores have not earned,
  //      pick: null, or for a name that meets every other condition of a Buy: [1: it is one of the day's Buys, 0: not; its place by 12-month strength; of how many],
  //      buy: what past Buys of this kind made on average before costs (null: the kind has not earned the label), m: the market (or not given) }
  function finish(c, cost) {
    const net = c.gross - cost.roundTrip, sure = (g, se) => (se > 0 ? Phi((g - cost.roundTrip) / se) : g > cost.roundTrip ? 1 : 0);
    const now = sure(c.gross, c.se), usual = c.usual ? sure(c.usual[0], c.usual[1]) : 1, conf = Math.min(now, usual), win = curveAt(CURVE, c.gain, Math.max(0, cost.roundTrip));
    const odds = { win: part(win, ODDS.win), avg: part(net, ODDS.avg) };
    // points with two decimals, as the card shows them: whoever adds them up gets the same score
    const two = (x) => Math.round(x * 100) / 100;
    const points = { moment: two(c.moment), strength: two(c.strength), odds: two(odds.win + odds.avg), news: two(c.news), safety: two(c.safety) };
    const sum = two(points.moment + points.strength + points.odds + points.news + points.safety), raw = Math.round(sum);
    const hard = c.hard.slice(), risk = c.risk || [], danger = c.danger || [], gates = [...risk, ...danger];
    // a kind of moment that has earned the label needs no other proof, only costs that leave something of what past Buys made on average
    if (isNum(c.buy)) {
      if (!(c.buy > cost.roundTrip)) gates.push(J(`transaction costs of ${pct(cost.roundTrip, 2)} exceed what past Buys returned on average before costs (${pct(c.buy, 2, true)})`, `your costs of ${pct(cost.roundTrip, 2)} to buy and sell are more than what past Buys made on average before costs (${pct(c.buy, 2, true)})`));
    } else if (!(net > 0)) gates.push(J(`negative expected value: ${pct(net, 2, true)} on average after costs of ${pct(cost.roundTrip, 2)}`, `on average this trade loses money: ${pct(net, 2, true)} after costs of ${pct(cost.roundTrip, 2)}`));
    else if (!(conf >= P_SURE)) {
      const few = conf < 0.01 ? "less than 1%" : `only ${Math.floor(100 * conf)}%`, wk = usual < now ? [", counted with an ordinary week for the market", ", counted with an ordinary week for the whole market"] : ["", ""];
      gates.push(J(`expected value after costs ${pct(net, 2, true)}, with ${few} confidence that it is above zero${wk[0]} (${Math.round(100 * P_SURE)}% required)`, `the average result after costs is ${pct(net, 2, true)}, but we are ${few} sure that it is really above zero${wk[1]} (${Math.round(100 * P_SURE)}% is needed)`));
    }
    gates.push(...c.gates);
    if (c.pick && !c.pick[0]) gates.push(notPicked(c.pick));
    let score = raw, cap = null;
    const most = hard.length ? CAP_HARD : risk.length ? CAP_RISK : danger.length ? CAP_NEWS : gates.length ? CAP_GATE : 100;
    if (score > most) { score = most; cap = most; }
    if (!hard.length && score < BUY && !cap) {
      // where the scores have not earned the word Buy (unearned), 65 would not be enough either: that is the reason, not the number
      const there = c.m === "HK" ? "in Hong Kong" : c.m === "US" ? "in the US" : "in this market";
      gates.unshift((c.no || []).includes("Buy") ? J(`score ${raw}; no score earns a Buy label ${there} at present: past trades with high scores returned no reliable gain after costs`, `it scores ${raw}, but ${there} no score gives a Buy for now: past trades with high scores made no reliable gain after costs`)
        : J(`score ${raw}: at least ${BUY} is required`, `it scores ${raw}; at least ${BUY} is needed`));
    }
    // usual: the average result after costs in an ordinary week (at the turn of the year only)
    return { score, raw, sum, cap, label: label(score, c.no), points, rise: odds, net, conf, seasonal: !!c.usual && usual < now, usual: c.usual ? c.usual[0] - cost.roundTrip : null, plain: c.usual && isNum(c.usual[2]) ? c.usual[2] - cost.roundTrip : null, win, hard, gates };
  }

  // why a name with enough points is not one of the day's Buys
  function notPicked([, place, of]) {
    const full = place && place <= PICKS ? [`; the ${PICKS} places are taken, and a Buy keeps its place until the close while it has ${BUY} points`, `. The ${PICKS} places are taken: a Buy keeps its place until the market closes, as long as it has ${BUY} points`] : ["", ""];
    return place ? J(`not one of today's Buys: ${of} names have ${BUY} points or more, and only the ${PICKS} strongest over 12 months get the label; this one is number ${place}${full[0]}`,
      `it has enough points, but we name at most ${PICKS} Buys a day: the ${PICKS} that rose most over 12 months (the last month left out). ${of} names have enough points, and this one is number ${place} of them${full[1]}`)
      : J(`not one of today's Buys: its 12-month strength is unknown (less than a year of prices), and the ${PICKS} strongest get the label`, `it has enough points, but we name only the ${PICKS} that rose most over 12 months, and this one has less than a year of prices`);
  }

  // the whole grade for one security
  function grade(r, P, ctx, fees) {
    const c = core(r, P, ctx);
    if (!c) return null;
    const cost = costs(r, fees);
    return Object.assign({ id: r.id, core: c, plan: c.plan, cost }, finish({ moment: c.moment.score, strength: c.strength.score, news: c.news.score, safety: c.safety.score, gross: c.ev.gross, se: c.ev.se, usual: c.ev.usual, gain: c.odds.gain, hard: c.hard, risk: c.risk, danger: c.danger, gates: c.gates, no: c.no, buy: c.buy, m: r.market }, cost));
  }

  // the numbers finish() needs, from a row of quick_grades.json
  const fromRow = (row) => ({ moment: row.pts.moment, strength: row.pts.strength, news: row.pts.news, safety: row.pts.safety, gross: row.ev.g, se: row.ev.se, usual: row.ev.u || null, gain: row.od.gain, hard: row.hard || [], risk: row.risk || [], danger: row.danger || [], gates: row.gates || [], no: row.no || [], buy: row.buy, m: row.m, pick: row.pk || null });

  // does a market's short-term model (Eq 90) pass its own test? q: quick.json "quick"[market] (horizon weights and the
  // out-of-sample test of buying its top 10% against the average share). Passes when the weighted average of the z-scores of
  // the after-cost result (result ÷ its standard error) is at least 0.8416 (80% one-sided confidence).
  function modelEvidence(q) {
    const w = (q && q.weights) || {}, tests = (q && q.tests) || {};
    let zs = 0, ws = 0;
    for (const [h, wh] of Object.entries(w)) {
      const t = (tests[h] || {}).top_decile;
      if (!(wh > 0) || !t || !isNum(t.net_mean) || !(t.net_se > 0)) continue;
      zs += wh * t.net_mean / t.net_se; ws += wh;
    }
    const z = ws > 0 ? zs / ws : null;
    return { z, confidence: isNum(z) ? Phi(z) : null, ok: isNum(z) && z >= 0.8416, status: q && q.status };
  }

  // check that no security has a worse label than one with a lower score: rows [{ score, label }]
  function monotonic(rows) {
    const s = rows.filter((x) => isNum(x.score)).slice().sort((a, b) => b.score - a.score);
    const bad = [];
    for (let i = 1; i < s.length; i++) if (RANK[s[i].label] > RANK[s[i - 1].label]) bad.push([s[i - 1], s[i]]);
    for (const x of s) if (x.score >= BUY && x.label === "Watch" ? false : label(x.score) !== x.label) bad.push([x, x]);        // a Watch from 65 on: Buy isn't earned there
    return bad;
  }

  // ------------------------------------------------------------------ how a Buy is sold (quick_exit of scripts/research/quick_stats.py)
  // for somebody who buys now: s the emergency stop; line: [the last bar's day, the next trading day]: a close above it is a close above the
  // 5-day average, so the position is sold at that close. A dividend that leaves the price before the next open lowers the levels too
  function sellRule(r, x, pl) {
    const E = pl.entry, k = E / pl.close, step = M.step(at(r, E));
    return { s: Math.min(level(r, E - EXIT_STOP * x.atr, -1), level(r, E - step, -1)), line: x.line.map((v, i) => (isNum(v) ? (i ? v * k : v) : null)) };
  }
  // for somebody who has bought: P the stock's prices (as for facts), day the day of the purchase (a day number). Follows the rule from
  // that day to the last bar; a purchase on the trading day after the last bar counts too (n = 0). null: the day is not in the prices. -> { n: trading days held with the last bar, stop, last: the 5th day,
  // out: { t, p, why: "stop" | "line" | "time" } once the rule has sold, line: the price that decides on the next close }
  function follow(P, day, market) {
    const d = P && P.d;
    if (!d || !d.c || d.c.length < 30) return null;
    const a = adjust(d, P.div), c = a.c, n = c.length, k = a.t.findIndex((t) => t >= day), i0 = k < 0 && !P.partial && day === tradingDay(a.t[n - 1], 1, market) ? n : k;
    if (i0 < 15 || (i0 < n && a.t[i0] !== day) || !(c[i0 - 1] > 0)) return null;
    const atr = IND.atr(a.h, a.l, c, 14)[i0 - 1], whole = P.partial ? n - 1 : n, last = tradingDay(a.t[i0 - 1], H, market);
    if (!isNum(atr)) return null;
    const stop = c[i0 - 1] - EXIT_STOP * atr, before = (i) => (c[i - 1] + c[i - 2] + c[i - 3] + c[i - 4]) / 4;
    let out = null;
    for (let i = i0; i < n && !out; i++) {
      if (i > i0 && a.o[i] <= stop) out = { t: a.t[i], p: a.o[i], why: "stop" };
      else if (a.l[i] <= stop) out = { t: a.t[i], p: stop, why: "stop" };
      else if (i < whole && c[i] > before(i)) out = { t: a.t[i], p: c[i], why: "line" };
      else if (i < whole && (i - i0 + 1 >= H || a.t[i] >= last)) out = { t: a.t[i], p: c[i], why: "time" };
    }
    return { n: n - i0, stop, last, out, line: before(whole), partial: !!P.partial, start: day };
  }

  // ------------------------------------------------------------------ how many shares, risking a set share of an account
  // account: { amount, currency ("USD" or the stock's), riskPct (0.01 = 1%), fx (HK dollars per US dollar),
  //            fees: the reader's own { exchange, brokerage, minComm }, if any: the broker's fee is then the one for this order's size }
  // gap: how much worse than the stop an average stop-out was in past weeks (1.09 = 9% further, from opening gaps);
  // the size is set so that an average stop-out, not just a clean one, stays within the limit
  function size(g, r, account, gap) {
    if (!g || !g.plan) return null;
    const gf = isNum(gap) && gap > 1 ? gap : 1;
    const fx = isNum(account.fx) && account.fx > 0 ? account.fx : PEG;
    const toLocal = (v) => (account.currency === r.currency ? v : r.currency === "HKD" && account.currency === "USD" ? v * fx : r.currency === "USD" && account.currency === "HKD" ? v / fx : v);
    const accountLocal = toLocal(account.amount), budget = accountLocal * account.riskPct;
    const lot = r.board_lot > 1 ? r.board_lot : 1, p = g.plan, c = g.cost;
    // what grows with every share; and the broker's fee per order on top, a percentage or the minimum, whichever is more
    const fs = account.fees, up = fs ? halfSpread(r) + fs.exchange : c.buy, down = fs ? halfSpread(r) + fs.exchange : c.sell, pc = (fs || {}).brokerage || 0, min = (fs || {}).minComm || 0;
    const each = p.entry * (1 + up) - p.stop * (1 - down), fee = (n, x) => Math.max(min, pc * n * x);
    if (!(each > 0)) return null;
    const loss = (n) => (n > 0 ? n * each + fee(n, p.entry) + fee(n, p.stop) : 0), pay = (n) => n * p.entry * (1 + up) + fee(n, p.entry);
    // the most shares within a limit: a fee is the higher of two lines, so the limit holds when it holds for every mix of them
    const most = (limit, slope, orders) => Math.floor(Math.min(...orders.reduce((a, x) => a.flatMap(([s, f]) => [[s + pc * x, f], [s, f + min]]), [[slope, 0]]).map(([s, f]) => (limit - f) / s)) / lot + 1e-9) * lot;
    const byRisk = most(budget / gf, each, [p.entry, p.stop]), byCash = most(accountLocal, p.entry * (1 + up), [p.entry]);
    const shares = Math.max(0, Math.min(byRisk, byCash));
    return { shares, lots: shares / lot, lot, notional: shares * p.entry, risk: loss(shares) * gf, riskClean: loss(shares), budget, gap: gf, minFee: shares > 0 && min > pc * shares * p.entry ? min : 0,
             oneLotRisk: loss(lot) * gf, oneLotCost: pay(lot), cashCapped: byCash < byRisk, accountLocal, currency: r.currency };
  }

  const API = { grade, core, finish, fromRow, modelEvidence, facts, adjust, breakout, lowPoints, isLow, stopDist, marketNow, stateOf, beta, official, setups, setupKind, SETUP, ranUp, momentPart, strengthPart, situation, expected, tilt, odds, curveAt, newsPart,
                resultsDue, legalDate, dateKnown, losersEdge, whyNot, kindOf, buyGross, sellRule, follow, safetyPart, exDividend, plan, show, costs, size, monotonic, label, unearned, warning, UNPROVEN, LABELS, Phi, leftInYear, tradingDay, tradingDays, toResults, closed, iso, dayOf, hm, closeTime, part, pct, KIND, CURVE, H, K1, KT, SHARP, PEG, PARTS, NAMES, LOW, MOMENT, STRENGTH, ODDS,
                NEWS, SAFETY, SUDDEN_MOST, SUDDEN_RUN, BUY, WATCH, PICKS, CAP_GATE, CAP_NEWS, CAP_RISK, CAP_HARD, EXIT_STOP, P_SURE, CALM, MIN_TURNOVER_USD, RANK, move, moveOf, outOf100: MP.outOf100, LEAN };
  if (node) module.exports = API;
  if (root && typeof window !== "undefined") root.QUICKGRADE = API;
})(typeof window !== "undefined" ? window : globalThis);
