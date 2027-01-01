/* Trading Signals Brief: five short rows on every stock page that say what the DAILY prices, the volume and the official papers show, each with one label (Bullish, Bearish or Neutral). Everything is worked out here, in the reader's browser,
   by fixed rules from real numbers: no AI writes any of it, the same numbers always give the same words, and a row without data says
   so or is left out. It is a summary of short-term chart and trading facts. It changes no score and no rating.

   build(x)   numbers in, texts out (pure; tested in tests/test_brief.py)
   render()   draws the card and keeps it up to date while the page is open

   Rules (all on daily bars; today's bar is included while the market trades; closes adjusted for splits and dividends, like the
   quick-trade score's):
     1 moving averages  MA5 with MA20, MA10 with MA60, MA50 with MA200. All pairs the same way = that label; two of three the same way
                        = that label only when one of them crossed that way in the last 5 trading days; else Neutral.
     2 bands and RSI    close above the upper Bollinger Band (20, 2) and RSI(12) above 70 = Bearish (overbought). Close below the lower band
                        and RSI(12) below 30 today or the day before, and RSI(12) rising = Bullish (recovery from oversold). Else Neutral.
     3 volume           last full day against the 20 days before it, and Chaikin Money Flow over 20 days. CMF from +0.05 = Bullish, to -0.05 =
                        Bearish; Neutral when the volume is under 0.7 of usual or the stock is hardly traded. A half day is not compared:
                        its volume is only shown, it is left out of the 20 days, and the last full day before it counts instead.
     4 key levels       the nearest low and high of the last 10, 20 and 60 trading days and of the last 365 days (a newer listing: of all its days).
                        Close above every high of the 60 days before = Bullish; below every low (dividends taken off) = Bearish; else Neutral.
     5 news             the news points of the quick-trade score without the point it takes off for a results date: from 6.5 of 10 =
                        Bullish, up to 3.5 = Bearish, else Neutral; one single word gives no label. First the largest reason for the label, then the newest official paper.
   Each row also carries a small tag, "Tested: no clear effect", "Tested: small effect" or "Not tested": what our own test (TEST, below)
   found in the 5 trading days after the label shown now. The tag changes no label.
   Not shown, because no public source gives it for automatic use: which brokers bought or sold, large and small orders, and the open
   contracts of options (the key levels take that place). The card says so. */
(function () {
  "use strict";
  const node = typeof module !== "undefined" && module.exports;
  const L = node ? require("./lang.js") : window.L, IND = node ? require("./indicators.js") : window.IND, M = node ? require("./metrics.js") : window.METRICS;
  const QG = node ? require("./quickgrade.js") : window.QUICKGRADE, CAL = node ? require("./calendar.js") : window.CALENDAR;
  const isNum = (x) => typeof x === "number" && isFinite(x), esc = L.esc;
  const BULL = "Bullish", BEAR = "Bearish", FLAT = "Neutral";
  const PAIRS = [[5, 20], [10, 60], [50, 200]], FRESH = 5, CMF_ON = 0.05, WEAK = 0.7, HEAVY = 1.5, CAP = 95;
  const WINDOWS = [10, 20, 60], YEAR = 365;               // the lows and highs looked at: trading days, and days for the year (as in the key numbers)
  const NEWS_UP = 6.5, NEWS_DOWN = 3.5;                   // news points from which a label is given: one or two single words don't reach them
  const MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  const md = (t) => { const d = new Date(t * 86400000); return `${MON[d.getUTCMonth()]} ${d.getUTCDate()}`; };          // day number -> "Dec 23"
  const mdy = (iso) => { const t = QG.dayOf(iso); return t === null ? iso : `${md(t)}, ${iso.slice(0, 4)}`; };
  const pct = QG.pct, f1 = (x) => x.toFixed(1), f2 = (x) => x.toFixed(2);
  const signed = (x, d) => { const a = Math.abs(x).toFixed(d); return (+a === 0 ? "" : x > 0 ? "+" : "−") + a; };
  const cap = (s) => s.charAt(0).toUpperCase() + s.slice(1);
  const list = (xs) => (xs.length < 2 ? xs.join("") : xs.slice(0, -1).join(", ") + " and " + xs[xs.length - 1]);
  function count(n) {                                     // 232567085 -> "232.6 million"
    for (const [k, w] of [[1e9, "billion"], [1e6, "million"]]) if (n >= k) return `${(n / k).toFixed(1)} ${w}`;
    return Math.round(n).toLocaleString("en-US");
  }

  // ------------------------------------------------------------------ 1. moving averages
  function averages(x) {
    const { a, n, k } = x, use = [], short = [];
    for (const [f, s] of PAIRS) {
      if (n < s) { short.push(s); continue; }
      const F = IND.sma(a.c, f), S = IND.sma(a.c, s), dif = (i) => (isNum(F[i]) && isNum(S[i]) ? F[i] - S[i] : null), now = dif(k);
      const eps = 1e-9 * a.c[k], sg = (v) => (v > eps ? 1 : v < -eps ? -1 : 0), side = sg(now);
      // the last bar on which the order changed (the averages may touch without crossing)
      let cross = null;
      for (let i = k - 1; side && i >= 0 && cross === null; i--) {
        const d = dif(i);
        if (d === null) break;
        if (sg(d) === -side) { cross = i + 1; while (sg(dif(cross)) !== side) cross++; }
      }
      use.push({ f, s, F: F[k], S: S[k], side, cross, fresh: cross !== null && k - cross < FRESH });
    }
    if (!use.length) return { key: "ma", stance: FLAT, tags: ["daily"], none: true, pairs: use, short,
      text: [`Moving-average crossovers unavailable: only ${n} trading day${n === 1 ? "" : "s"} of prices so far (at least 20 are needed).`, `The price averages can't be compared yet: there ${n === 1 ? "is only 1 trading day" : `are only ${n} trading days`} of prices so far (at least 20 are needed).`] };
    const sum = use.reduce((q, p) => q + p.side, 0), need = use.length === 3 ? 3 : use.length, major = Math.sign(sum), all = Math.abs(sum) === need;
    const helped = use.some((p) => p.fresh && p.side === major);
    // one pair alone (a very new listing) needs a fresh cross
    const stance = major && (use.length === 1 ? helped : all || (use.length === 3 && helped)) ? (major > 0 ? BULL : BEAR) : FLAT;
    const word = (p) => (p.side > 0 ? "above" : p.side < 0 ? "below" : "level with"), v = x.av;
    const fresh = use.filter((p) => p.fresh), old = use.filter((p) => !p.fresh);
    const pro = [], plain = [];
    if (fresh.length) {
      const kinds = [...new Set(fresh.map((p) => (p.side > 0 ? "golden cross" : "death cross")))];
      pro.push(`Fresh ${list(kinds)}: ${list(fresh.map((p) => `MA${p.f} ${v(p.F)} crossed ${word(p)} MA${p.s} ${v(p.S)} (${md(a.t[p.cross])})`))}.`);
      plain.push(`${cap(list(fresh.map((p, i) => `the ${p.f}-day ${i ? "one" : "average price"} (${v(p.F)}) ${p.side > 0 ? "rose above" : "fell below"} the ${p.s}-day one (${v(p.S)}) on ${md(a.t[p.cross])}`)))}: a fresh ${list(kinds.map((w) => `"${w}"`))}.`);
    }
    if (old.length) {
      const tail = fresh.length ? "" : `; no new cross in the last ${FRESH} trading days`;
      pro.push(`${list(old.map((p) => `MA${p.f} ${v(p.F)} is ${word(p)} MA${p.s} ${v(p.S)}`))}${tail}.`);
      plain.push(`${cap(list(old.map((p, i) => `the ${p.f}-day ${i || fresh.length ? "one" : "average price"} (${v(p.F)}) is ${word(p)} the ${p.s}-day one (${v(p.S)})`)))}${tail}.`);
    }
    if (short.length) {
      pro.push(`${list(short.map((s) => `MA${s}`))} left out: only ${n} trading days of prices so far.`);
      plain.push(`The ${list(short.map((s) => `${s}-day`))} average${short.length > 1 ? "s are" : " is"} left out: there are only ${n} trading days of prices so far.`);
    }
    return { key: "ma", stance, tags: ["daily"], text: [pro.join(" "), plain.join(" ")], pairs: use, fresh: fresh.length > 0, short };
  }

  // ------------------------------------------------------------------ 2. Bollinger Bands and RSI(12)
  const zone = (r) => (r > 70 ? 2 : r < 30 ? 0 : 1);
  const ZONE = [["oversold (<30)", "very low (under 30)"], ["neutral (30–70)", "normal (30 to 70)"], ["overbought (>70)", "very high (over 70)"]], ZW = ["oversold", "neutral", "overbought"], ZP = ["very low", "normal", "very high"];
  function bands(x, trend) {
    const { a, n, k, px, av, word } = x, b = IND.bollinger(a.c, 20, 2), R = IND.rsi(a.c, 12);
    if (n < 21 || !isNum(b.up[k]) || !isNum(R[k]) || !isNum(R[k - 1])) return { key: "boll", stance: FLAT, tags: ["daily"], none: true, text: [`Bollinger Bands and RSI(12) need at least 21 trading days of prices; there are ${n}.`, `The usual price range and the RSI(12) need at least 21 trading days of prices; there are ${n}.`] };
    const c = a.c[k], up = b.up[k], lo = b.lo[k], flat = !(up - lo > 1e-9 * c), B = flat ? null : (c - lo) / (up - lo), r = R[k], r0 = R[k - 1];
    const hi = !flat && c > up, low = !flat && c < lo;
    const lowNow = low && r < 30, lowBefore = isNum(b.lo[k - 1]) && a.c[k - 1] < b.lo[k - 1] && r0 < 30, rising = r > r0;
    const stance = hi && r > 70 ? BEAR : (lowNow || lowBefore) && rising ? BULL : FLAT;
    const at = hi ? "above" : low ? "below" : "inside", z = zone(r), z0 = zone(r0), same = f1(r) === f1(r0);
    const move = same ? `RSI(12) stayed at ${f1(r)}` : `RSI(12) ${r > r0 ? "rose" : "fell"} from ${f1(r0)} to ${f1(r)}`;
    const pro = [], plain = [];
    if (flat) return { key: "boll", stance: FLAT, tags: ["daily"], none: true, c, up, lo, B: null, rsi: null, text: [`${word[0]} ${px(c)}: no price change in 20 trading days, so Bollinger Bands and RSI(12) have no meaning.`, `The ${word[1]} is ${px(c)}: it has not changed in 20 trading days, so there is no usual range and no RSI(12) to compare it with.`] };
    {
      pro.push(`${word[0]} ${px(c)} is ${hi ? `above the upper Bollinger Band ${av(up)}` : low ? `below the lower Bollinger Band ${av(lo)}` : `inside the Bollinger Bands ${av(lo)}–${av(up)}`} (%B ${f2(B).replace("-", "−")}).`);
      plain.push(`The ${word[1]} (${px(c)}) is ${hi ? `above the top of its usual range, ${av(up)}` : low ? `below the bottom of its usual range, ${av(lo)}` : `inside its usual range of ${av(lo)} to ${av(up)}`} (Bollinger Band, %B ${f2(B).replace("-", "−")}).`);
    }
    const end = z === z0 ? [`, ${z === 1 ? "still neutral (30–70)" : `still ${ZONE[z][0]}`}`, `, still ${ZONE[z][1]}`] : [`, moving from ${ZW[z0]} into ${ZONE[z][0]}`, `, going from ${ZP[z0]} to ${ZONE[z][1]}`];
    const strong = stance === BEAR && trend === BULL, wait = lowNow && !rising;
    pro.push(`${move}${end[0]}${strong ? "; in a strong uptrend it can stay overbought for days" : wait ? "; no recovery yet" : ""}.`);
    plain.push(`${move}${end[1]}${strong ? "; while the trend is this strong it can stay very high for days" : wait ? "; it has not started to recover yet" : ""}.`);
    return { key: "boll", stance, tags: ["daily"], text: [pro.join(" "), plain.join(" ")], c, up, lo, B, rsi: r, rsi0: r0, at };
  }

  // ------------------------------------------------------------------ 3. volume (a proxy for who is buying and selling)
  // A half day has fewer hours, so it is neither compared with full days nor part of their average. A volume the source has not sent
  // (null; in files from before December 2026 also a 0 on a half day) is not known: such a day is left out, and never called a day without trading
  const halfDay = (t, market) => (CAL ? CAL.halfText(new Date(t * 864e5).toISOString().slice(0, 10), market) : null);
  function volume(x) {
    const { full, thin } = x, half = (i) => halfDay(full.t[i], x.market), v = (full.v || []).map((q, i) => (isNum(q) && !(q === 0 && half(i)) ? q : null)), n = v.length;
    let k = n - 1;
    while (k >= 0 && !(v[k] > 0)) k--;
    // the average of the 20 full days before day j, among the last 30; null without them
    const usual = (j) => { const b = []; for (let i = j - 1; i >= Math.max(0, j - 30) && b.length < 20; i--) if (v[i] !== null && !half(i)) b.push(v[i]); return b.length === 20 ? b.reduce((p, q) => p + q, 0) / 20 : null; };
    const avg = usual(k), short = k >= 0 ? half(k) : null;
    if (!(avg > 0) || k < 0) return { key: "vol", stance: FLAT, tags: ["volume proxy"], none: true, text: ["Volume data unavailable: at least 21 trading days with volume are needed.", "We have no volume (number of shares traded) for at least 21 trading days, so this can't be said."] };
    const cut = (q) => q.slice(0, k + 1), ratio = v[k] / avg, C = IND.cmf(cut(full.h), cut(full.l), cut(full.c), cut(v), 20)[k];
    const ch20 = full.c[k - 20] > 0 ? full.c[k] / full.c[k - 20] - 1 : null, last = k - 1 - v.slice(0, Math.max(k, 0)).reverse().findIndex((q, i) => q !== null && !half(k - 1 - i));
    // the check for weak volume needs a full day: on a half day it is the last full day before it (not known: the label stays Neutral)
    const was = short ? (usual(last) > 0 ? v[last] / usual(last) : null) : ratio, weak = was !== null && was < WEAK, held = weak || was === null;
    const dir = isNum(C) ? (C >= CMF_ON ? 1 : C <= -CMF_ON ? -1 : 0) : 0, stance = held || thin || !dir ? FLAT : dir > 0 ? BULL : BEAR;
    const since = v.slice(k + 1), quiet = since.filter((q) => q === 0).length, unsaid = since.length - quiet, how = weak ? "weak" : was >= HEAVY ? "heavy" : "about usual";
    const tail = [(quiet ? `; no shares traded in the ${quiet} session${quiet === 1 ? "" : "s"} since` : "") + (unsaid ? `; volume of the ${unsaid === 1 ? "" : unsaid + " "}${quiet ? "other " : ""}session${unsaid === 1 ? "" : "s"} since not reported yet` : ""),
      (quiet ? `; in the ${quiet} trading day${quiet === 1 ? "" : "s"} since, nobody traded it` : "") + (unsaid ? `; for the ${unsaid === 1 ? "" : unsaid + " "}${quiet ? "other " : ""}trading day${unsaid === 1 ? "" : "s"} since, we don't know the number yet` : "")];
    const low = (s) => s.charAt(0).toLowerCase() + s.slice(1);
    const pro = [short ? `Volume on ${md(full.t[k])} was ${count(v[k])} shares (${low(short[0])}), not comparable with full days (average ${count(avg)})${tail[0]}${was === null ? "" : `; the last full day, ${md(full.t[last])}, had ${f2(was)}× its average (${how})`}.`
      : `Volume on ${md(full.t[k])} was ${count(v[k])} shares, ${f2(ratio)}× the 20-day average (${how})${tail[0]}.`];
    const plain = [short ? `On ${md(full.t[k])}, ${count(v[k])} shares were traded (${low(short[1])}), which can't be compared with full days (usually ${count(avg)})${tail[1]}${was === null ? "" : `; the last full day, ${md(full.t[last])}, had ${f2(was)} times its average (${how})`}.`
      : `On ${md(full.t[k])}, ${count(v[k])} shares were traded, ${f2(ratio)} times the 20-day average (${how})${tail[1]}.`];
    if (isNum(C)) {
      const c2 = signed(+C.toFixed(2), 2), split = isNum(ch20) && Math.abs(ch20) >= 0.02 && dir && Math.sign(ch20) !== dir;
      const div = split ? [`, a divergence from the price (${pct(ch20, 1, true)} in 20 days)`, `, although the price ${ch20 > 0 ? "rose" : "fell"} (${pct(ch20, 1, true)} in 20 days)`] : ["", ""];
      pro.push(`CMF-20 is ${c2}: ${dir > 0 ? "buying pressure" : dir < 0 ? "selling pressure" : "no clear pressure"}${div[0]}${thin ? "; hardly traded, so treat it with caution" : ""}.`);
      plain.push(`Money flow (CMF-20) is ${c2}: ${dir > 0 ? "buyers look stronger" : dir < 0 ? "sellers look stronger" : "neither buyers nor sellers look stronger"}${div[1]}${thin ? "; hardly traded, so be careful with this" : ""}.`);
    }
    return { key: "vol", stance, tags: ["daily", "volume proxy"].concat(thin ? ["hardly traded"] : []), text: [pro.join(" "), plain.join(" ")], day: full.t[k], v: v[k], avg, ratio: short ? null : ratio, half: !!short, cmf: C, weak, dir, ch20 };
  }

  // ------------------------------------------------------------------ 4. key levels
  function levels(x) {
    const { raw, a, n, k, price, px, plan } = x, atr = IND.atr(a.h, a.l, a.c, 14)[k], min = isNum(atr) ? 0.25 * atr : 0;
    // the nearest low below and the nearest high above the price that are at least a quarter of a typical day away: prices really
    // traded, as on the chart and on quote pages (the quick-trade score takes dividends off earlier lows first)
    let sup = null, res = null;
    // less than a year of prices: all of them count, or a higher price just before the last 20 or 60 days would be left out
    const y0 = M.yearFrom(raw.t), spans = WINDOWS.filter((w) => n >= w).map((w) => [w, n - w]).concat(y0 >= 0 ? [[YEAR, y0]] : n > 1 && !WINDOWS.includes(n) ? [[n, 0]] : []);
    for (const [w, from] of spans) {
      let lo = from, hi = from;
      for (let i = from; i < n; i++) { if (raw.l[i] <= raw.l[lo]) lo = i; if (raw.h[i] >= raw.h[hi]) hi = i; }
      const s = { p: raw.l[lo], t: raw.t[lo], w }, r = { p: raw.h[hi], t: raw.t[hi], w };
      if (price - s.p >= min && s.p < price && (!sup || s.p > sup.p + 1e-12)) sup = s;
      if (r.p - price >= min && r.p > price && (!res || r.p < res.p - 1e-12)) res = r;
    }
    let stance = FLAT;
    if (n > 60) {
      let top = -Infinity, bot = Infinity;
      for (let i = k - 60; i < k; i++) { top = Math.max(top, raw.h[i]); bot = Math.min(bot, a.l[i]); }      // a fall that is only a dividend doesn't count
      stance = price > top ? BULL : price < bot ? BEAR : FLAT;
    }
    const nm = (w) => (w === YEAR ? "52-week" : `${w}-day`), year = (t) => new Date(t * 86400000).getUTCFullYear(), on = (t) => md(t) + (year(t) === year(raw.t[k]) ? "" : `, ${year(t)}`);
    const gap = (v) => pct(Math.abs(v / price - 1), 1), longest = (spans[spans.length - 1] || [0])[0], span = longest === YEAR ? ["the past year", "about a year"] : longest ? [`the last ${longest} trading days`, `${longest} trading days`] : ["the few days of prices", "the few days of prices we have"];
    const pro = [], plain = [];
    const S = sup ? [`support ${px(sup.p)} (${nm(sup.w)} low, ${on(sup.t)}) is ${gap(sup.p)} below the price`, `the nearest floor (support) is ${px(sup.p)}, ${gap(sup.p)} lower (${nm(sup.w)} low, ${on(sup.t)})`] : [`no earlier low in ${span[0]} is below the price`, `the price is at or near its lowest in ${span[1]}, so there is no earlier floor below it`];
    const R = res ? [`resistance ${px(res.p)} (${nm(res.w)} high, ${on(res.t)}) is ${gap(res.p)} above`, `the nearest ceiling (resistance) is ${px(res.p)}, ${gap(res.p)} higher (${nm(res.w)} high, ${on(res.t)})`] : [`no earlier high in ${span[0]} is above the price`, `the price is at or near its highest in ${span[1]}, so there is no earlier ceiling above it`];
    const br = stance === BULL ? ["Breakout above the highs of the last 60 days; ", "It broke above every price of the 60 days before; "] : stance === BEAR ? ["Breakdown below the lows of the last 60 days; ", "It fell below every price of the 60 days before; "] : null;
    if (!sup && !res) { pro.push(`The price hardly moved in ${span[0]}: no earlier low or high is far enough away to use.`); plain.push(`The price hardly moved in ${span[0]}, so there is no floor or ceiling to name.`); }
    else { pro.push(`${br ? br[0] : ""}${br ? S[0] : cap(S[0])}; ${R[0]}.`); plain.push(`${br ? br[1] : ""}${br ? S[1] : cap(S[1])}; ${R[1]}.`); }
    const lines = [];
    if (sup) lines.push([sup.p, "Support", "Floor"]);
    if (res) lines.push([res.p, "Resistance", "Ceiling"]);
    if (plan && isNum(plan.target) && isNum(plan.stop)) {
      const rel = (v) => pct(v / price - 1, 1, true);
      if (plan.line) {                                                       // a Buy has no target: it is sold by its own rule (site/quickgrade.js, sellRule)
        pro.push(`{qt} (${plan.label}, ${plan.score}/100): no fixed target; sold at the first close above the 5-day average, at the latest on the 5th trading day; emergency stop ${px(plan.stop)} (${rel(plan.stop)}).`);
        plain.push(`{qt} (${plan.label}, ${plan.score}/100): no fixed target. Sell at the end of the first day that closes above its 5-day average price, at the latest on the 5th trading day; emergency stop at ${px(plan.stop)} (${rel(plan.stop)}).`);
        lines.push([plan.stop, "Emergency stop", "Emergency stop"]);
        return { key: "lvl", stance, tags: ["key levels"], text: [pro.join(" "), plain.join(" ")], sup, res, lines };
      }
      const two = isNum(plan.t1) && plan.t1 < plan.target;
      pro.push(`{qt} (${plan.label}, ${plan.score}/100): target ${two ? `${px(plan.t1)}–${px(plan.target)} (${rel(plan.t1)} to ${rel(plan.target)})` : `${px(plan.target)} (${rel(plan.target)})`}, stop-loss ${px(plan.stop)} (${rel(plan.stop)}).`);
      plain.push(`{qt} (${plan.label}, ${plan.score}/100): aim ${two ? `${px(plan.t1)}–${px(plan.target)} (${rel(plan.t1)} to ${rel(plan.target)})` : `${px(plan.target)} (${rel(plan.target)})`}, sell at ${px(plan.stop)} (${rel(plan.stop)}) to limit a loss.`);
      lines.push([plan.target, "Target", "Target"], [plan.stop, "Stop-loss", "Stop-loss"]);
    }
    return { key: "lvl", stance, tags: ["key levels"], text: [pro.join(" "), plain.join(" ")], sup, res, lines };
  }

  // ------------------------------------------------------------------ 5. news: the largest reason, the newest official paper, the next results
  const ROUTINE = new Set(["buyback", "report6k"]);                          // filed all the time, not news by themselves
  // x.news: the news part of the quick-trade score, or null: { at: points of 10, pts: [[text, points, link, "due" for the results date or
  // "words" for the headlines]], p, n: good and bad words counted }
  function catalyst(x) {
    const text = [[], []], link = [], say = (p, q) => { text[0].push(p); text[1].push(q); }, N = x.news, parts = ((N || {}).pts || []).filter((q) => q[3] !== "due");
    // a results date says that a jump is likely, not in which direction: its point is given back before the label is chosen
    const at = N && isNum(N.at) ? N.at + (N.pts || []).reduce((s, q) => s + (q[3] === "due" ? -q[1] : 0), 0) : null;
    const seen = at === null ? FLAT : at >= NEWS_UP - 1e-9 ? BULL : at <= NEWS_DOWN + 1e-9 ? BEAR : FLAT, side = seen === BULL ? 1 : -1;
    const [t, , u, sort] = parts.filter((q) => Math.sign(q[1]) === side).sort((p, q) => Math.abs(q[1]) - Math.abs(p[1]))[0] || [null];
    const single = seen !== FLAT && sort === "words" && Math.abs((N.p || 0) - (N.n || 0)) < 2, stance = single ? FLAT : seen;
    if (seen !== FLAT) {
      const [p, q] = L.split(t || "").map((w) => cap(w.replace(/( \((?:key words|found by key words)\)): .*$/s, "$1").replace(/^(\d{4}-\d\d-\d\d)/, (d) => md(QG.dayOf(d))).replace(/\.$/, "")));
      if (t) { say(`${p}${single ? ": one word alone gives no label" : ""}.`, `${q}${single ? ": one word alone is too little to call the news good or bad" : ""}.`); if (u) link.push([u, "Open the source", "Open the source"]); }
    } else if (parts.length) say(`Headlines and analysts give ${f1(at)} of 10 news points: too close to the middle for a label.`, `The headlines and analysts give ${f1(at)} of 10 news points: too close to the middle to call it good or bad.`);
    const F = x.filings, mk = x.market, src = mk === "HK" ? "HKEX" : "SEC", T = x.a.t, from = T[Math.max(0, T.length - 1 - 5)];
    const next = () => {                                                       // two sentences at most: the date goes into the second one when there are two already
      if (!x.due || !x.due.date) return;
      const on = `${x.due.sure ? "on" : "around"} ${mdy(x.due.date)}`, k = text[0].length - 1;
      if (x.due.notice) return k < 1 ? say(`Early company notice expected ${on}.`, `It may give an early notice about its figures ${on}.`) : void [0, 1].forEach((i) => { text[i][k] = text[i][k].replace(/\.$/, i ? `; it may give an early notice about its figures ${on}.` : `; early company notice expected ${on}.`); });
      if (k < 1) return say(`Results due ${on}.`, `Its next results come out ${on}.`);
      text[0][k] = text[0][k].replace(/\.$/, `; results due ${on}.`); text[1][k] = text[1][k].replace(/\.$/, `; its next results come out ${on}.`);
    };
    const done = (none, tag) => ({ key: "news", stance, tags: ["news"].concat(tag ? [tag] : []), none: none && !parts.length, text: [text[0].join(" "), text[1].join(" ")], link, at });
    if (x.fund) { say("A fund files no company news; its price follows the holdings it tracks.", "A fund has no company news of its own: its price follows what it holds."); return done(false); }
    if (!F || !F.checked) { const was = F && F.asked ? [` (last checked ${F.asked})`, `; last tried ${F.asked}`] : ["", ""]; say(`${src} filings unavailable for this company${was[0]}.`, `We could not read this company's official papers (${src})${was[1]}.`); next(); return done(true); }
    const rows = (F.rows || []).filter((r) => r && r.d && !ROUTINE.has(r.k)).slice().sort((p, q) => (q.d + (q.t || "")).localeCompare(p.d + (p.t || ""))), top = rows[0];
    const kind = (r) => L.split(QG.KIND[r.k] || QG.KIND.update), day = (r) => md(QG.dayOf(r.d));
    if (top && QG.dayOf(top.d) > from) {
      const [p, q] = kind(top), form = top.f ? ` (${top.f})` : "";
      say(`${day(top)}${top.t ? ` ${top.t}` : ""}: ${p}${form}, filed with the ${src}.`, `${day(top)}${top.t ? ` ${top.t}` : ""}: ${q}, an official paper${form} at the ${src}.`);
    } else {
      const was = top ? [` (latest: ${kind(top)[0]}, ${day(top)})`, ` (the latest: ${kind(top)[1]}, ${day(top)})`] : ["", ""];
      say(`No material filing found in the last 5 trading days${was[0]}.`, `No important official paper found in the last 5 trading days${was[1]}.`);
    }
    if (top && top.u && !link.some((q) => q[0] === top.u)) link.push([top.u, "Open the filing", "Open the paper"]);
    next();
    return done(false, src);
  }

  // ------------------------------------------------------------------ the tag of each row: did this label mean anything in the past?
  // One test, run once on Dec 23, 2026; the numbers stand still until somebody runs it again. Stocks only, label at the close, bought at the
  // next open, sold at the close of the 5th day. from, to: first and last day of a label. cost: of buying and selling, in %. For each label:
  // [cases, result against the average stock of the market on the same days in %, its t-value, the same against stocks of the same days that
  //  move about as much, its t-value, the first result in the years 2015 to 2019]
  const TEST = { run: "2026-12-23", bar: 3, hint: 2, turnover: 2e5, usd: { US: 1, HK: 7.8 }, move: [0.001, 0.1], days: 50, news: "2026-12-23",      // left out: under US$200,000 a day (HK$7.8 each), a typical day of under 0.1% or over 10%, under 50 days of prices
    US: { name: "US", from: "2020-01-02", to: "2026-12-14", cost: 0.05,
      ma: { Bullish: [513744, 0.009, 0.31, 0.030, 1.24, -0.021], Bearish: [289222, 0.003, 0.06, -0.031, -0.89, 0.024] },
      boll: { Bullish: [14951, -0.121, -0.96, -0.120, -1.02, -0.104], Bearish: [44439, -0.038, -0.43, -0.035, -0.47, -0.109] },
      vol: { Bullish: [419646, 0.036, 1.46, 0.047, 2.29, -0.027], Bearish: [345113, -0.024, -0.81, -0.032, -1.31, 0.042] },
      lvl: { Bullish: [64672, -0.077, -1.18, -0.057, -1.00, -0.080], Bearish: [34164, 0.120, 0.97, 0.023, 0.24, 0.107] } },
    HK: { name: "Hong Kong", from: "2020-01-02", to: "2026-12-15", cost: 0.40,
      ma: { Bullish: [255529, 0.210, 4.90, 0.181, 5.11, 0.119], Bearish: [283204, -0.119, -3.22, -0.098, -3.16, -0.049] },
      boll: { Bullish: [10675, -0.103, -1.18, -0.090, -1.06, -0.114], Bearish: [29721, 0.256, 1.64, 0.240, 1.58, 0.031] },
      vol: { Bullish: [201052, 0.033, 0.98, 0.009, 0.31, 0.011], Bearish: [190520, -0.074, -2.17, -0.064, -2.22, 0.009] },
      lvl: { Bullish: [26051, 0.158, 1.19, 0.155, 1.16, -0.015], Bearish: [30088, -0.106, -1.29, -0.060, -0.84, 0.001] } } };
  const NONE = "Tested: no clear effect", SMALL = "Tested: small effect", NOT = "Not tested";
  // decided before the test: a t-value of 3 or more and the same direction in 2015-2019 = an effect; 2 or more = a weak hint; else nothing
  const verdict = ([, d, t, , , was]) => (Math.abs(t) >= TEST.bar && d * was > 0 ? "effect" : Math.abs(t) >= TEST.hint ? "hint" : "");
  function proof(row, x) {
    const no = (p, q) => ({ tag: NOT, text: [p, q] }), T = TEST[x.market], cell = T && T[row.key] && T[row.key][row.stance];
    if (row.none) return no("This row has no data, so there is no label to test.", "This row has no data, so there is nothing to test.");
    if (row.key === "news") return no(`Not tested yet: there is no archive of old headlines to test this label on. This site has been collecting its own since ${mdy(TEST.news)}; a first test makes sense after about a year.`,
      `Not tested yet: we have no archive of old headlines. We have been collecting them since ${mdy(TEST.news)}, and need about a year of them for a first test.`);
    if (x.fund) return no("The test covered stocks only, not funds.", "We tested these labels on stocks only, not on funds.");
    if (!cell) return no("Only the labels Bullish and Bearish were tested. Neutral makes no claim about the next days.", "We tested only the labels Bullish and Bearish. Neutral says nothing about the next days, so there is nothing to test.");
    const tv = M.liquidity({ market: x.market }, x.full).turnover, day = (IND.atr(x.a.h, x.a.l, x.a.c, 14)[x.k] || 0) / x.a.c[x.k];
    if (x.n < TEST.days || !(tv >= TEST.turnover * TEST.usd[x.market]) || !(day >= TEST.move[0] && day <= TEST.move[1])) return no("The test left out stocks like this one: under about US$200,000 traded a day, fewer than 50 days of prices, or a typical day's move below 0.1% or above 10%.",
      "Our test left out stocks like this one: hardly traded (under about US$200,000 a day), very new (fewer than 50 days of prices), or with a usual day's move below 0.1% or above 10%.");
    const [n, d, t, d2, t2, was] = cell, v = verdict(cell), P = (q) => pct(q / 100, 2, true), sgn = (q) => signed(q, 1), W = (q) => `${Math.abs(q).toFixed(2)}% ${q < 0 ? "worse" : "better"}`, my = (iso) => { const q = mdy(iso); return `${q.slice(0, 3)} ${q.slice(-4)}`; };
    const cost = T.cost.toFixed(2), span = `${my(T.from)} to ${my(T.to)}`, cases = n.toLocaleString("en-US");
    const pro = [`${T.name} stocks, ${span}: in the 5 trading days after a ${row.stance} label in this row, the return was ${P(d)} against the average ${T.name} stock of the same days (t = ${sgn(t)}, ${cases} cases) and ${P(d2)} against stocks of similar volatility (t = ${sgn(t2)}).`];
    const plain = [`We tested this label on ${T.name} stocks, ${span}. In the 5 trading days after ${row.stance} in this row, they did ${W(d)} than the average ${T.name} stock (t-value ${sgn(t)}, ${cases} cases) and ${W(d2)} than stocks that move about as much (t-value ${sgn(t2)}).`];
    if (v === "effect") { pro.push(`Clearer than chance, but smaller than the cost of a trade (about ${cost}%).`); plain.push(`That is probably not luck, but it is less than buying and selling costs (about ${cost}%).`); }
    else if (v) { pro.push(`Only a weak hint that may be luck (an effect needs a t-value of ${TEST.bar})${d * was > 0 ? "" : ", and in 2015–2019 the sign was the other way"}. It is smaller than the cost of a trade (about ${cost}%).`); plain.push(`This is only a weak hint and may be luck (we ask for a t-value of ${TEST.bar})${d * was > 0 ? "" : "; from 2015 to 2019 it went the other way"}. It is less than buying and selling costs (about ${cost}%).`); }
    else { pro.push(`Not distinguishable from luck (an effect needs a t-value of ${TEST.bar}).`); plain.push(`That can easily be luck (we ask for a t-value of ${TEST.bar}), so this label alone says little about the next days.`); }
    if (row.key === "lvl") { pro.push("Tested was only the 60-day breakout or breakdown, not the support, resistance, target and stop-loss prices."); plain.push("We tested only the break of the 60-day high or low, not the floor, ceiling, target and stop-loss prices."); }
    return { tag: v ? SMALL : NONE, text: [pro.join(" "), plain.join(" ")] };
  }

  // ------------------------------------------------------------------ the one-sentence headline (never longer than 95 characters)
  // [Pro noun phrase, is it plural, Plain clause]
  const SAY = {
    ma: { Bullish: ["bullish moving averages", 1, "the short-term trend is up"], Bearish: ["bearish moving averages", 1, "the short-term trend is down"] },
    cross: { Bullish: ["bullish MA crossovers", 1, "the short-term trend is up"], Bearish: ["bearish MA crossovers", 1, "the short-term trend is down"] },     // with a cross in the last 5 days
    boll: { Bullish: ["a rebound from oversold RSI", 0, "it is recovering from a deep low"], Bearish: ["overbought RSI", 0, "the price has run up fast"] },
    vol: { Bullish: ["buying pressure", 0, "buyers look stronger"], Bearish: ["selling pressure", 0, "sellers look stronger"] },
    lvl: { Bullish: ["a 60-day breakout", 0, "it broke its 60-day high"], Bearish: ["a 60-day breakdown", 0, "it broke its 60-day low"] },
    news: { Bullish: ["positive news", 0, "recent news is good"], Bearish: ["negative news", 0, "recent news is bad"] },
  };
  const ORDER = ["ma", "boll", "lvl", "news", "vol"];                         // most telling first
  function headline(rows) {
    const by = Object.fromEntries(rows.map((r) => [r.key, r])), pick = (s) => ORDER.filter((q) => by[q] && by[q].stance === s && !by[q].none).map((q) => SAY[q === "ma" && by.ma.pairs.some((p) => p.fresh && p.side === (s === BULL ? 1 : -1)) ? "cross" : q][s]);
    const weak = !!(by.vol && by.vol.weak), up = pick(BULL), dn = pick(BEAR), any = rows.some((r) => !r.none && r.key !== "news");
    if (!any) return ["Not enough price history for daily signals yet", "There are not enough daily prices yet to say anything"];
    const pro = (u, d, w, most) => {
      const plural = (xs) => xs.length > 1 || xs[0][1];
      if (u.length && d.length) return `${cap(list(u.map((q) => q[0])))} contrast${plural(u) ? "" : "s"} with ${list(d.map((q) => q[0]).concat(w ? ["weak volume"] : []))}`;
      const one = u.length ? u : d;
      if (one.length) return `${cap(list(one.map((q) => q[0])))}${w ? ` on weak volume` : ""}, with no ${u.length ? "bearish" : "bullish"} signal`;
      const why = [by.ma && !by.ma.none ? "moving averages show no direction" : "", by.boll && !by.boll.none ? "RSI is not extreme" : "", by.vol && !by.vol.none ? (w ? "volume is weak" : "volume shows no pressure") : ""].filter(Boolean);
      return why.length ? `No clear signal: ${list(why.slice(0, most))}` : "No clear signal: too little price history so far";
    };
    const simple = (u, d, w, most) => {
      const few = "few shares are changing hands";
      if (u.length && d.length) return `${cap(list(u.map((q) => q[2])))}, but ${list(d.map((q) => q[2]).concat(w ? [few] : []))}`;
      const one = u.length ? u : d;
      if (one.length) return `${cap(list(one.map((q) => q[2])))}${w ? `, but ${few}` : `, and nothing here points ${u.length ? "down" : "up"}`}`;
      const why = [by.ma && !by.ma.none ? "the averages show no direction" : "", by.vol && !by.vol.none ? (w ? few : "neither buyers nor sellers look stronger") : ""].filter(Boolean);
      return why.length ? `Nothing clear: ${list(why.slice(0, most))}` : "Nothing clear yet: there are too few days of prices so far";
    };
    const fit = (f) => {                                                       // the least telling parts go first, until it fits
      let u = up.slice(0, 2), d = dn.slice(0, 2), w = weak, most = 3;
      for (;;) {
        const s = f(u, d, w, most);
        if (s.length <= CAP) return s;
        if (d.length > 1 && d.length >= u.length) d = d.slice(0, -1); else if (u.length > 1) u = u.slice(0, -1); else if (!u.length && !d.length && most > 1) most--; else if (w) w = false; else return s;
      }
    };
    return [fit(pro), fit(simple)];
  }

  /* x: { market, fund, P (daily file, today's live bar added when there is one), live (is the last bar today's unfinished one), full (the
     official daily file, for the volume), thin, r (the stock page's data, for its price step), plan, filings, news, due } */
  function build(x) {
    const d = x.P && x.P.d;
    if (!d || !d.c || !d.c.length) return null;
    const a = QG.adjust(d, x.P.div), n = a.c.length, k = n - 1, px = (v) => M.price(x.r, v), av = (v) => (a.c[k] >= 5 ? M.fmt(v, 2) : px(v));      // averages: two decimals from a price of 5 up
    const ctx = Object.assign({}, x, { a, raw: d, n, k, px, av, price: a.c[k], full: x.full || d, word: x.live ? ["Price", "price now"] : ["Close", "closing price"] });
    const ma = averages(ctx), rows = [ma, bands(ctx, ma.stance), volume(ctx), levels(ctx), catalyst(ctx)];
    rows.forEach((r) => { r.proof = proof(r, ctx); });
    const count2 = (s) => rows.filter((r) => r.stance === s && !r.none).length;
    return { rows, headline: headline(rows), counts: { Bullish: count2(BULL), Bearish: count2(BEAR), Neutral: count2(FLAT) }, price: a.c[k], day: a.t[k], n };
  }

  // the line under the headline: how fresh the numbers are. live: { at (moment of the last price), } or null
  function stamp(market, day, live, sess, zoneOf) {
    const kind = "Daily signals (separate from 5m chart)";
    const state = { regular: sess.half ? "market open, half day" : "market open", lunch: "lunch break", pre: "pre-market", before: "market closed", post: sess.half ? "market closed (half day)" : "market closed", after: sess.half ? "market closed (half day)" : "market closed", weekend: "market closed (weekend)", holiday: "market closed (holiday)" }[sess.name] || "";
    if (live) {
      const q = { year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", hourCycle: "h23", timeZone: market === "HK" ? "Asia/Hong_Kong" : "America/New_York" };
      const p = Object.fromEntries(new Intl.DateTimeFormat("en-US", q).formatToParts(live).map((x) => [x.type, x.value]));      // a Hong Kong share: Hong Kong time; a US one: New York time
      return `Updated: ${MON[+p.month - 1]} ${+p.day} ${p.hour}:${p.minute} ${market === "HK" ? "HKT" : zoneOf ? zoneOf(live) : "ET"} · ${kind} · ${state}`;
    }
    const wait = sess.name === "regular" || sess.name === "lunch" ? "market open, no newer price has reached this page yet" : state;
    return `Official close: ${QG.iso(day)} · ${kind} · ${wait}`;
  }

  // ------------------------------------------------------------------ words explained (one sentence each)
  const TERMS = [
    ["MA5, MA20 …", "Moving average: the mean closing price of the last 5, 20, … trading days.", "The average closing price of the last 5, 20, … trading days; it smooths out the daily ups and downs."],
    ["With dividends taken off", "Averages, bands and RSI use closes lowered by the dividends paid since, so a payout is not read as a fall; on a dividend payer they are a little lower than averages of the plain prices.", "When a company pays a dividend, its price drops by about that amount. The averages here take that out, so a payout doesn't look like a fall. That makes them a little lower than on some other sites."],
    ["Golden cross / death cross", "A shorter moving average crossing above (golden) or below (death) a longer one.", "Golden cross: the short average climbs above the long one, so prices have been rising lately; death cross: the opposite."],
    ["Bollinger Band", "The 20-day average plus and minus two standard deviations of the closing price; %B is where the price sits between the two (0 = lower, 1 = upper).", "The range the price has mostly stayed in over the last 20 days; above the top or below the bottom is unusual."],
    ["RSI(12)", "Relative strength index over 12 days (0–100): average gain against average loss; above 70 is called overbought, below 30 oversold.", "A 0-to-100 gauge of how fast the price rose or fell in the last 12 days; over 70 means up very fast, under 30 means down very fast."],
    ["CMF", "Chaikin Money Flow: volume-weighted position of the close within each day's range over 20 days (−1 to +1).", "Shows whether the price tends to end the day near its high (above 0, buyers stronger) or near its low (below 0, sellers stronger)."],
    ["Volume proxy", "An estimate of buying or selling pressure from price and volume only; it is not a record of who traded.", "A guess about buyers and sellers from prices and share counts; nobody tells this site who bought or sold."],
    ["Support / resistance", "An earlier low below the price, or an earlier high above it, where trading turned before.", "A price below where a fall stopped before (floor), or above where a rise stopped before (ceiling)."],
    ["Tested / Not tested", "What our own test found in the 5 trading days after the label shown. It used closing prices; while the market is open the label can still change. An effect counts from a t-value of 3 (the size of a result divided by its uncertainty). Tap the tag for the numbers.", "We checked what past prices did in the 5 trading days after this label. The t-value says how clearly a result differs from luck; we ask for 3 or more. The test used closing prices, and while the market is open a label can still change. Tap the tag to see the numbers."],
    ["Open interest", "The number of option contracts that are open, that is, not yet closed or expired.", "How many option contracts are still running at the end of the day."],
  ];
  const RULES = [
    ["Moving averages: all pairs in the same order gives the label; two of three only with a cross in the last 5 trading days; else Neutral.", "Averages: when all pairs agree, that is the label. When only two of three agree, one of them must have crossed in the last 5 trading days. Else Neutral."],
    ["Bands and RSI: close above the upper band and RSI(12) above 70 = Bearish; below the lower band with RSI(12) below 30 and rising = Bullish; else Neutral.", "Range and RSI: above the range with RSI(12) over 70 = Bearish (it rose very fast). Below the range with RSI(12) under 30 and turning up = Bullish. Else Neutral."],
    ["Volume: CMF-20 of at least +0.05 = Bullish, −0.05 or lower = Bearish; Neutral when volume is under 0.7× usual (on a half day: that of the last full day) or the stock is hardly traded.", "Volume: CMF-20 of +0.05 or more = Bullish, −0.05 or less = Bearish. Neutral when fewer than 0.7 times the usual shares traded (on a half day, the last full day counts), or when it is hardly traded at all."],
    ["Key levels: above every high of the previous 60 days = Bullish; below every low = Bearish; else Neutral.", "Key levels: higher than every price of the 60 days before = Bullish, lower than every one = Bearish. Else Neutral."],
    ["News: the news points of the quick-trade score, without the point it takes off when results are due: 6.5 of 10 or more = Bullish, 3.5 or less = Bearish, else Neutral. One word alone in the headlines gives no label.", "News: the news points of the quick-trade score (without the point it takes off when results are due). 6.5 of 10 or more = Bullish, 3.5 or less = Bearish. Else Neutral. One good or bad word alone gives no label."],
  ];

  // ------------------------------------------------------------------ the card
  const PILL = { ma: ["Indicators", "Indicators"], boll: ["Indicators", "Indicators"], vol: ["Chart", "Chart"], lvl: ["Levels", "Levels"], news: ["News", "News"] };
  const TIP = { ma: ["Show these moving averages on the chart (daily bars); click again to go back", "Draw these averages on the price chart above; click again to go back"], boll: ["Show the Bollinger Bands and RSI(12) on the chart (daily bars); click again to go back", "Draw the usual range and the RSI(12) on the price chart above; click again to go back"],
    vol: ["Show volume and CMF-20 on the chart (daily bars); click again to go back", "Draw the volume and the money-flow gauge on the price chart above; click again to go back"],
    lvl: ["Draw support, resistance, target and stop-loss on the chart; click again to go back", "Draw the floor, ceiling, target and stop-loss on the price chart above; click again to go back"], news: ["Go to news and videos about this security", "Go to the news and videos about it, further down"] };
  const TAG = { daily: ["daily", "daily"], "volume proxy": ["volume proxy", "volume proxy"], "hardly traded": ["hardly traded", "hardly traded"], "key levels": ["key levels", "key levels"], news: ["news", "news"] };
  const view = (row, P) => {                               // what the chart shows for a row
    const since = P.div && P.div.length ? P.div.some(([t]) => t > P.d.t[Math.max(0, P.d.t.length - 200)]) : false;
    if (row.key === "ma") return { overlays: [...new Set(row.pairs.flatMap((p) => [p.f, p.s]))].sort((p, q) => p - q).map((n) => "sma" + n), panes: ["vol"], totalReturn: since };
    if (row.key === "boll") return { overlays: ["boll"], panes: ["rsi12"], totalReturn: since };
    if (row.key === "vol") return { overlays: [], panes: ["vol", "cmf"], totalReturn: false };
    return { overlays: [], panes: ["vol"], lines: (row.lines || []).map(([p, a, b]) => ({ price: p, title: [a, b] })), totalReturn: false };
  };
  function rowHTML(row) {
    const [a, b] = row.text.map((t) => esc(t).replace("{qt}", `<a href="#qt-card" data-go="qt-card">Quick-trade check</a>`));
    const tags = row.tags.map((t) => `<span class="tb-tag">${esc((TAG[t] || [t])[0])}</span>`).join("");
    const links = (row.link || []).filter(([u]) => /^https:\/\//.test(u)).map(([u, p, q]) => ` <a href="${esc(u)}" target="_blank" rel="noopener">${L(p, q)} ↗</a>`).join("");
    return `<div class="tb-row" data-row="${row.key}"><span class="tb-st tb-${row.none ? "none" : row.stance}">${row.none ? L("No data", "No data") : row.stance}</span> <span class="tb-tags">${tags}<button type="button" class="tb-tag tb-proof" data-proof="${row.key}" aria-expanded="false" aria-controls="tb-why-${row.key}">${row.proof.tag}</button></span> ${L(a, b)}${links} <button type="button" class="tb-pill" data-act="${row.key}" aria-pressed="false"${L.attr("title", TIP[row.key][0], TIP[row.key][1])}>${PILL[row.key][0]}<span aria-hidden="true"> ›</span></button><div class="tb-why" id="tb-why-${row.key}" hidden>${L(esc(row.proof.text[0]), esc(row.proof.text[1]))}</div></div>`;
  }
  const ICON = `<svg class="tb-ico" viewBox="0 0 20 20" aria-hidden="true"><path d="M2 14l4-5 3 3 4-7 5 6" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/><circle cx="13" cy="5" r="1.8" fill="currentColor"/></svg>`;
  function cardHTML(B, line, x) {
    const c = B.counts, noise = M.signalToNoise(x.r), thin = x.thin;
    const nz = !noise ? ["", ""] : noise.ratio === null ? [" The model's expected gain for one day is zero or below before costs: a daily move is all noise.", " For a single day the model expects no gain at all before costs: a daily move is only noise."]
      : [` 1-day signal ≈ 1/${noise.ratio} of a typical daily move: mostly random noise.`, ` For one day, the expected gain is only about 1/${noise.ratio} of a typical daily move: mostly luck.`];
    const slip = thin ? [" Hardly traded: orders may fill at worse prices than shown (slippage).", " Hardly traded: your order may get a worse price than shown (slippage)."] : ["", ""];
    const gaps = [["Broker seat flow unavailable on current public feed", "Which brokers bought or sold: not available from any free public source this site can read"], ["Large and small orders: trade sizes unavailable, so the volume row is a proxy", "Big and small orders: nobody publishes them for free, so the volume row is only an estimate"],
      ["Options open interest: no free source allows automatic use, so key price levels are shown instead", "Options (open interest): no free source allows a program to read them, so the card shows key price levels instead"]];
    return `<div class="card tb"><div class="tb-head"><h2>${ICON}<span>${"Trading Signals Brief"}</span></h2><span class="tb-count">${c.Bullish} Bullish · ${c.Bearish} Bearish · ${c.Neutral} Neutral</span></div>
      <p class="tb-line">${L(esc(B.headline[0]), esc(B.headline[1]))}</p>
      <p class="tb-when">${esc(line)}</p>
      <div class="tb-rows">${B.rows.map(rowHTML).join("")}</div>
      <p class="tb-foot">${L(`Daily technical and flow data only; for fundamentals and valuation see <a href="#top" data-go="top">Score &amp; Confidence</a> above.${nz[0]}${slip[0]}`, `This only sums up daily prices, trading and news. For the business and its value, see <a href="#top" data-go="top">Score &amp; Confidence</a> above.${nz[1]}${slip[1]}`)}</p>
      <details class="tb-more"><summary>${L("? Terms and rules", "? Plain English: what these words mean")}</summary>
        <dl>${TERMS.map(([t, p, q]) => `<dt>${esc(t)}</dt><dd>${L(esc(p), esc(q))}</dd>`).join("")}</dl>
        <p><b>${L("How each label is set (fixed rules, no AI)", "How each label is chosen (fixed rules, no AI)")}</b></p><ul>${RULES.map(([p, q]) => L.li(esc(p), esc(q))).join("")}</ul>
        <p>${L("These patterns are widely watched, but on their own they predict the next days only weakly. The site's rating and quick-trade score are not changed by this card.", "Many traders watch these patterns, but on their own they say little about the next days. This card changes neither the site's rating nor its quick-trade score.")}</p></details>
      <details class="tb-more tb-gaps"><summary>${L("Not shown: no public data", "What is missing, and why")}</summary><ul>${gaps.map(([p, q]) => L.li(esc(p), esc(q))).join("")}</ul></details></div>`;
  }

  // ------------------------------------------------------------------ in the page
  const files = {};
  const json = (path) => (files[path] = files[path] || fetch("data/" + path, { cache: "no-cache" }).then((q) => (q.ok ? q.json() : null)).catch(() => null));
  function render(el, r) {
    if (!el) return;
    const LV = window.LIVE, LS = window.LIVESCORE, r0 = r;
    let P0 = null, I0 = null, X = null, B = null, busy = false, again = false;
    const go = (id) => { if (window.SITE && window.SITE.openPart) { window.SITE.openPart(id); return; } const t = id === "top" ? document.querySelector("#app .card") : document.getElementById(id); if (t) t.scrollIntoView({ behavior: "smooth", block: "start" }); };
    async function draw() {
      if (busy) { again = true; return; }
      busy = true;
      try {
        const [bf, q, F] = await Promise.all([LV ? LV.bars(r0) : null, LV ? LV.quote(r0) : null, r0.is_etf ? null : json("filings.json"), LS ? LS.load([r0.market], false, r0.id) : null]);
        const m = LV && bf ? LV.merge(P0, I0, bf, r0.market, q) : null, live = !!(m && m.daily), P = live ? m.P : P0, row = LS ? LS.row(r0.id) : null;
        let plan = null;
        if (row && row.plan && !row.change && window.QTUI) { try { const g = window.QTUI.priced(row); plan = { target: g.plan.target, t1: g.plan.t1, stop: g.plan.stop, line: g.plan.line, label: g.label, score: g.score }; } catch (e) { plan = null; } }
        const liq = M.liquidity(r0, P0.d, I0), nw = (row || {}).nw || {}, np = ((row || {}).pts || {}).news;
        const F1 = F ? { rows: (F.securities || {})[r0.id] || [], checked: (F.checked || []).includes(r0.id), asked: (F.generated_utc || "").slice(0, 10) } : null;
        X = { r: r0, market: r0.market, fund: !!r0.is_etf, P, live, full: P0.d, thin: liq.low, plan,
              filings: F1, news: isNum(np) ? { at: np, pts: nw.pts || [], p: (nw.eq || {}).p, n: (nw.eq || {}).n } : null, due: (row || {}).due || null };
        B = build(X);
        if (!B) { el.innerHTML = ""; return; }
        const now = new Date(), S = LV ? LV.session(r0.market, now) : { name: "after" };
        let at = null;
        if (live) {                                       // the moment of the last regular-session price
          const reg = []; for (let i = 0; i < m.I.t.length; i++) if (!(m.I.x && m.I.x[i]) && LV.sessionOfBar(r0.market, m.I.t[i]) === "regular") reg.push(m.I.t[i]);
          const bar = LV.barUTC(r0.market, reg[reg.length - 1]);
          at = new Date(1000 * (q && q.session === "regular" && q.time >= bar && q.time < bar + 600 ? q.time : Math.min(bar + 300, now / 1000)));
        }
        const opened = el.querySelectorAll("details"), was = [...opened].map((d) => d.open), on = (el.querySelector(".tb-pill[aria-pressed=true]") || { dataset: {} }).dataset.act;
        const why = [...el.querySelectorAll("[data-proof][aria-expanded=true]")].map((b) => b.dataset.proof);
        el.innerHTML = cardHTML(B, stamp(r0.market, B.day, at, S, (d) => LV.zone(r0.market, d).abbr), X);
        el.querySelectorAll("details").forEach((d, i) => { if (was[i]) d.open = true; });
        if (on) press(on, true);
        why.forEach((k) => explain(k, true));
      } finally { busy = false; if (again) { again = false; draw(); } }
    }
    const press = (key, on) => el.querySelectorAll(".tb-pill").forEach((b) => { const me = on && b.dataset.act === key; b.classList.toggle("on", me); if (b.dataset.act !== "news") b.setAttribute("aria-pressed", me ? "true" : "false"); });
    const explain = (key, open) => { const b = el.querySelector(`[data-proof="${key}"]`), t = el.querySelector(`#tb-why-${key}`); if (b && t) { b.setAttribute("aria-expanded", open ? "true" : "false"); t.hidden = !open; } };      // the numbers behind a tag
    el.onclick = (e) => {
      const a = e.target.closest("[data-go]"), b = e.target.closest("[data-act]"), t = e.target.closest("[data-proof]");
      if (t) { explain(t.dataset.proof, t.getAttribute("aria-expanded") !== "true"); return; }
      if (a) { e.preventDefault(); go(a.dataset.go); return; }
      if (!b || !B) return;
      const key = b.dataset.act;
      if (key === "news") { go("news-card"); return; }
      const on = b.getAttribute("aria-pressed") !== "true", row = B.rows.find((q) => q.key === key);
      document.dispatchEvent(new CustomEvent("pchart:focus", { detail: { id: r0.id, view: on ? view(row, X.P) : null } }));
      press(key, on);
      if (on) go("price-chart");
    };
    const onData = (e) => {                                // the chart has read this security's prices
      if (!document.body.contains(el)) { document.removeEventListener("pchart:data", onData); return; }
      if (!e.detail || e.detail.id !== r0.id) return;
      P0 = e.detail.P; I0 = e.detail.I; draw();
    };
    document.addEventListener("pchart:data", onData);
    const onNone = (e) => {                                // no price file: the card says so instead of missing without a word
      if (!document.body.contains(el)) { document.removeEventListener("pchart:none", onNone); return; }
      if (e.detail && e.detail.id === r0.id && !B) el.innerHTML = `<div class="card tb"><div class="tb-head"><h2>${ICON}<span>Trading Signals Brief</span></h2></div><p>${e.detail.failed ? L("Unavailable: the price history could not be loaded.", "Not available right now: the prices could not be loaded. Try again in the chart above.") : L("Unavailable: no price history for this security yet.", "Not available yet: this site has no price history for it.")}</p></div>`;
    };
    document.addEventListener("pchart:none", onNone);
    const onChart = (e) => {                               // the reader changed the chart by hand: no pill is "on" any more
      if (!document.body.contains(el)) { document.removeEventListener("pchart:unfocus", onChart); return; }
      if (e.detail && e.detail.id === r0.id) press("", false);
    };
    document.addEventListener("pchart:unfocus", onChart);
    if (el._stop) el._stop();
    el._stop = LV ? LV.watch((ch) => { if (!document.body.contains(el)) { el._stop(); return; } if (ch[r0.market] && P0) draw(); }) : null;
  }

  const API = { build, headline, stamp, render, view, TERMS, RULES, CAP, cardHTML, TEST, verdict };
  if (node) module.exports = API; else window.BRIEF = API;
})();
