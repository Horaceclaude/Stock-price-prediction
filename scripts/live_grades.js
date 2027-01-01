// The quick-trade score while a market trades. scripts/live_keeper.py runs this after every price refresh (every 5 minutes): the
// day so far becomes today's bar, the official company news of the day is added, and the whole score (site/quickgrade.js) is worked
// out again with the same rules as at the close.
//
//     node scripts/live_grades.js <site data folder> <live folder> <US|HK> [now, UTC seconds]
//
// Reads <live>/<market>/quotes.json (scripts/live_prices.py) and news.json (scripts/live_news.py), and the site's closing data
// (index.json, stocks/, prices/, filings.json), and <live>/headlines.json (engine/headlines.py: analysts' actions and bad news). Writes <live>/<market>/grades.json: the rows of quick_grades.json, each with "lv":
//   s    "live": worked out from today's trading; "wait": not traded yet today, so the last closing score still stands (today's news
//        counts); "done": the full update after the close is in, so this is today's closing score; "off": not updated, because fresh
//        data wasn't available: the row is the last good one, and "why" says why
//   t    time of the last trade; rd: when it was read; as: the newest trade of the whole market at that moment (all UTC seconds)
//   o,h,l,v  today's first price, high, low and volume; rv: that volume against the usual one by this time of the day; pc: the
//        previous close; dv: a dividend taken off it today
//   nl   today's low is the lowest price in this many trading days (20, 60 or 250)
//   lo   [minute, 1 or 0]: when it first fell to a low level today (it wasn't low at the last close), and whether it still is
//   cl   the closing score it started from; cp: that score's five parts
//   pv   [minute, score] of the update before, pp: its five parts when the score has changed; hi: today's scores as [minute, score],
//        one entry per change
//   src, ours  the source's previous close and ours, when "off" because they don't agree
//   nw   official news since the last close
// Minutes are minutes after midnight on the exchange's clock.
const fs = require("fs");
const path = require("path");
const QG = require(path.join(__dirname, "../site/quickgrade.js"));
const M = require(path.join(__dirname, "../site/metrics.js"));
const CAL = require(path.join(__dirname, "../site/calendar.js"));
const A = require(path.join(__dirname, "quick_grades.js"));
const NR = require(path.join(__dirname, "news_rules.js"));
const isNum = (x) => typeof x === "number" && isFinite(x);
const ZONE = { US: "America/New_York", HK: "Asia/Hong_Kong" };
const FUND = { US: "US:SPY", HK: "HK:2800" };                 // stands for its market, as in quick_grades.js
const LUNCH = [720, 780], NOON = 720;
const READ_S = 90;                    // a price counts as read at this update when it was read at most this long before it
const FINAL_S = { US: 300, HK: 1200 }; // read this long after the end of trading, a price is the day's last one (Hong Kong's come 15 minutes late)
const NEWS_S = 3600;                  // without a complete reading of the day's official news for this long, no Buy label
const MAX_DIV = 0.12;                 // a larger cut of the previous close is not taken to be a dividend (the largest of 2021-2026: 17%)
const MATCH = 0.8;                    // at least this share of the previous closes must be exactly ours, else a day is missing
// the share of a day's volume that has usually been traded by each minute of the day: medians of January 2024 to December 2026
// (hourly volumes against the day's volume; between the hours, five days of 5-minute bars). The closing auction ends the day
const VOLUME = {
  US: [[570, 0], [575, 0.035], [600, 0.093], [630, 0.155], [660, 0.207], [690, 0.266], [720, 0.315], [750, 0.357], [780, 0.398], [810, 0.437], [840, 0.486], [870, 0.523], [900, 0.573], [930, 0.63], [955, 0.7], [960, 0.816], [965, 1]],
  HK: [[570, 0], [575, 0.028], [600, 0.115], [630, 0.206], [660, 0.281], [690, 0.352], [720, 0.397], [780, 0.397], [810, 0.482], [840, 0.557], [870, 0.632], [900, 0.714], [930, 0.791], [960, 0.945], [970, 1]],
};

const FMT = {};
// a moment on the exchange's clock: { date, day (days since 1970), min (minutes after midnight) }
function clock(sec, market) {
  const f = FMT[market] || (FMT[market] = new Intl.DateTimeFormat("en-GB", { timeZone: ZONE[market], year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", hourCycle: "h23" }));
  const p = Object.fromEntries(f.formatToParts(new Date(sec * 1000)).map((x) => [x.type, x.value])), date = `${p.year}-${p.month}-${p.day}`;
  return { date, day: QG.dayOf(date), min: (+p.hour % 24) * 60 + +p.minute };
}
function volumeShare(market, min) {
  const V = VOLUME[market];
  if (min >= V[V.length - 1][0]) return 1;
  for (let i = 1; i < V.length; i++) if (min <= V[i][0]) return V[i - 1][1] + (V[i][1] - V[i - 1][1]) * Math.max(0, min - V[i - 1][0]) / (V[i][0] - V[i - 1][0]);
  return 1;
}

// does the price source's previous close belong to our last close? On an ex-dividend day the source lowers it by the dividend.
// r: { market, is_etf }; ours: our last close; before: the close of the day before it; prev: the source's; paid: a dividend announced
// for today (Hong Kong) or null; pays: it has paid a dividend in the last 400 days. Returns { same: exactly ours, dv: dividend or 0 },
// or { why } when it doesn't fit
function previousClose(r, ours, before, prev, paid, pays) {
  if (!(ours > 0) || !(prev > 0)) return { why: "close" };
  const gap = ours - prev, tick = M.tableTick(r.market, ours, r.is_etf);
  if (paid > 0 && Math.abs(gap - paid) <= Math.max(0.25 * paid, 2 * tick)) return { dv: gap };
  if (Math.abs(gap) <= Math.max(0.0006 * ours, 1.01 * tick)) return { same: Math.abs(gap) <= 0.0006 * ours, dv: 0 };
  if (gap < 0) return -gap <= 0.005 * ours ? { dv: 0 } : { why: "close" };                    // another source of the closing price
  if (before > 0 && Math.abs(prev - before) <= 0.0006 * before) return { why: "close" };          // the source is a day behind
  return pays && gap <= MAX_DIV * ours ? { dv: gap } : { why: "close" };                          // a split, or one of the two is wrong
}

// the day so far as today's bar: changes P (daily prices), and r (the price and its date) when given
function addToday(P, r, bar, today, partial, dv) {
  const d = P.d;
  d.t.push(today); d.c.push(bar.c); d.h.push(bar.h); d.l.push(bar.l);
  if (d.o) d.o.push(bar.o);
  if (d.v) d.v.push(isNum(bar.v) ? bar.v : null);
  P.partial = partial;
  if (dv > 0) P.div = (P.div || []).concat([[today, dv]]);
  if (!r) return;
  r.price = bar.c; r.price_date = QG.iso(today); r.stale_days = 0;
  const st = r.short_term;
  if (st && isNum(st.results_in_trading_days)) st.results_in_trading_days = Math.max(1, st.results_in_trading_days - 1);     // results expected today may still come
}

// one filing, whichever list it comes from (as in scripts/live_news.py)
const filingKey = (q) => { const m = /\/data\/\d+\/(\d{18})\//.exec(q.u || ""); return m ? m[1] : q.u || [q.d, q.t, q.k].join(" "); };
function mergeNews(items, news) {
  const F = (items.filings = items.filings || {}), S = (F.securities = F.securities || {});
  for (const [id, rows] of Object.entries((news && news.securities) || {})) {
    const have = new Set((S[id] || []).map(filingKey)), add = rows.filter((q) => !have.has(filingKey(q)));
    if (add.length) S[id] = add.concat(S[id] || []).sort((a, b) => (`${b.d} ${b.t || ""}` > `${a.d} ${a.t || ""}` ? 1 : -1));
  }
}
// what is new since the last close: filed after the close of that day (16:00; earlier on half days), or later
function sinceClose(filings, base, market) {
  const fresh = {}, end = QG.closeTime(QG.iso(base), market);
  for (const [id, rows] of Object.entries(filings.securities || {})) { const q = rows.filter((x) => { const d = QG.dayOf(x.d); return d !== null && (d > base || (d === base && String(x.t || "") >= end)) && x.k !== "buyback"; }); if (q.length) fresh[id] = q; }
  return fresh;
}
// today's news that came out after the last trade we have: that price can't include it yet
function newerThanPrice(items, date, lastTrade) {
  for (const [id, rows] of Object.entries(items.filings.securities)) {
    const hm = lastTrade[id];
    if (hm) rows.forEach((x, i) => { if (x.d === date && String(x.t || "") > hm) rows[i] = Object.assign({}, x, { after: 1 }); });
  }
}

const rowsOf = (items) => { const out = {}, web = NR.judge(items, items.headlines); A.build(items, { web }).rows.forEach((x, i) => { if (x) out[items[i].it.id] = A.row(x, items[i].P); }); return out; };
const isLow = (g) => !!(g && (g.isLow || g.kind === "dip"));
const partsOf = (g) => [g.pts.moment, g.pts.strength, g.pts.odds, g.pts.news, g.pts.safety];

// the longest of 20, 60 and 250 trading days in which today's low is the lowest price (dividends taken off)
function newLow(P) {
  const a = QG.adjust(P.d, P.div), k = a.l.length - 1;
  let out = 0;
  for (const w of [20, 60, 250]) { if (k < w) break; let lo = Infinity; for (let i = k - w; i < k; i++) lo = Math.min(lo, a.l[i]); if (a.l[k] < lo) out = w; else break; }
  return out;
}

// items: from A.load(dir, null, { market }); quotes, news, old: the files on the live branch (old: the update before); now: UTC seconds
function live(items, market, quotes, news, old, now) {
  const at = clock(now, market), hours = CAL.hours(at.date, market), Q = (quotes && quotes.q) || {}, today = at.day;
  const ix = items.ix[market], base = ix && ix.d ? ix.d.t[ix.d.t.length - 1] : null;
  const same = old && old.day === at.date, was = (same && old.rows) || {}, paid = (items.filings || {}).dividends || {};
  const close = A.choose(rowsOf(items));                           // the score at the last close, with the same rules and data
  const doc = { version: 5, rules: items.stats.made, live: 1, market, generated: new Date(now * 1000).toISOString().slice(0, 19) + "Z", day: at.date, base: base === null ? null : QG.iso(base), min: at.min,
                half: hours.half, from: (same && old.from) || (base === null ? null : QG.iso(base)), asof: null, over: false, off: null };
  const done = base !== null && base >= today;                     // today's closing prices are in the site's data already
  const session = !done && !CAL.closed(at.date, market) && at.min >= hours.open;            // trading has begun, or has ended today
  const fresh = session && quotes && quotes.today === at.date;
  const end = now - (at.min * 60 + (now % 60)) + hours.close * 60, auction = end + (hours.end - hours.close) * 60;
  // a price counts when it was read at this update, or when it is the day's last one: read long enough after the end of trading
  const read = (q) => !!q && q[0] > 0 && (q[9] >= now - READ_S || q[9] >= auction + FINAL_S[market]), traded = (q) => q[3] > 0 && clock(q[2], market).day === today;
  const quiet = new Set((fresh && Date.parse(quotes.generated) / 1000 >= now - READ_S && quotes.quiet) || []);         // read now: nobody has traded them today

  // how far the prices go: the newest trade of all, never later than the end of the regular session
  const times = fresh ? Object.entries(Q).filter(([id, q]) => id[0] !== "_" && read(q) && traded(q)).map(([, q]) => q[2]) : [];
  if (times.length) doc.asof = Math.min(times.reduce((a, b) => Math.max(a, b), 0), auction);
  const asMin = doc.asof ? clock(doc.asof, market).min : null;
  doc.over = done || (session && at.min >= hours.close && (market === "US" || (asMin !== null && asMin >= hours.close)));
  const partial = !doc.over;

  const state = {}, bars = {}, exact = [0, 0];
  for (const { it, r, P } of items) {
    const id = it.id, q = Q[id];
    if (!r || !P || !P.d) continue;
    if (done || !session) { state[id] = { s: done ? "done" : "wait" }; continue; }
    // not traded yet today, unless it had a score from today's trading before: then the source's answer is an old one
    const none = quiet.has(id) || (fresh && read(q) && !traded(q)), had = was[id] && was[id].lv && was[id].lv.hi && was[id].lv.hi.length;
    if (none && !had) { state[id] = { s: "wait" }; continue; }
    if (none || !fresh || !read(q)) { state[id] = { s: "off", why: "source" }; continue; }
    const n = P.d.c.length, ann = (paid[id] || []).find((x) => x.x === at.date);
    const pc = previousClose({ market, is_etf: r.is_etf }, P.d.c[n - 1], P.d.c[n - 2], q[1], ann ? ann.a : null, (P.div || []).some(([t]) => t >= today - 400));
    if (P.d.t[n - 1] !== base) pc.why = "history";
    exact[1]++; if (pc.same) exact[0]++;
    if (pc.why) { state[id] = { s: "off", why: pc.why, pc: q[1], ours: P.d.c[n - 1] }; continue; }
    const o = q[5] > 0 ? q[5] : q[3];
    state[id] = { s: "live", dv: pc.dv };
    bars[id] = { o, h: Math.max(o, q[3], q[6] || 0), l: Math.min(o, q[3], q[7] || Infinity), c: q[3], v: q[8] > 0 ? q[8] : null };         // it has traded today: a volume of 0 is one the source doesn't have
  }
  // the whole market can't be worked out: no prices, our daily prices don't end on the day before, or no price for the index fund
  const some = Object.keys(bars).length, all = Object.values(state), silent = all.filter((z) => z.why === "source").length;
  if (session && (!fresh || (!some && silent > all.length / 2))) doc.off = "source";
  else if (session && exact[1] >= 50 && exact[0] < MATCH * exact[1]) doc.off = "history";
  else if (some && !bars[FUND[market]]) doc.off = "index";
  if (doc.off) for (const id of Object.keys(state)) state[id] = { s: "off", why: doc.off };

  // the official news of the day; without a complete reading in the last hour nobody can say there is none
  const lastRead = news && news.read_utc ? Date.parse(news.read_utc) / 1000 : 0, newsOk = now - lastRead <= NEWS_S;
  mergeNews(items, news);
  const hhmm = (sec) => QG.hm(clock(sec, market).min);
  newerThanPrice(items, at.date, Object.fromEntries(Object.keys(state).filter((id) => state[id].s === "live").map((id) => [id, hhmm(Q[id][2])])));
  const filed = sinceClose(items.filings, base === null ? today : base, market);
  if (!newsOk) items.filings.checked = [];
  // a security nobody has traded yet today keeps the score of the last close, with today's news: worked out before today's prices come in
  const still = some && all.some((z) => z.s === "wait") ? rowsOf(items) : null;

  const extra = {};
  if (!doc.off) for (const { it, r, P } of items) {
    const b = bars[it.id];
    if (!b) continue;
    // on a half day the volume is compared with that of a normal day up to the same time
    const v = (P.d.v || []).slice(-20).filter(isNum), usual = v.length ? v.reduce((p, q) => p + q, 0) / v.length : 0, share = hours.half ? volumeShare(market, Math.min(asMin, hours.close)) : partial ? volumeShare(market, asMin) : 1;
    addToday(P, r, b, today, partial, state[it.id].dv);
    extra[it.id] = { rv: b.v > 0 && usual > 0 && share > 0.02 ? Math.round(100 * b.v / (share * usual)) / 100 : null, nl: newLow(P) || undefined };
  }
  if (!doc.off && some) addToday(ix, null, bars[FUND[market]], today, partial, state[FUND[market]].dv);
  A.compare(items);

  const rows = rowsOf(items), none = () => Object.fromEntries(QG.LABELS.map((k) => [k, 0])), counts = none(), then = none(), n = { live: 0, wait: 0, done: 0, off: 0 };
  // after a change of the rules during the day the earlier labels followed other rules ("its score went from 68 to 68"): the day's list starts again
  const alike = same && old.rules === doc.rules, moves = (alike && old.moves) || [], out = {}, before = (id) => { const w = was[id]; return w && w.lv && w.lv.hi && w.lv.hi.length ? w : null; };     // the last score worked out from today's trading
  for (const { it } of items) {
    const id = it.id, z = state[id];
    if (z && rows[id] && close[id]) out[id] = z.s === "off" ? Object.assign({}, before(id) || close[id]) : (z.s === "wait" && still && still[id]) || rows[id];
  }
  // the day's Buys keep their places until the close, as long as they still meet the conditions; the closing prices give a new list
  A.choose(out, doc.over ? null : new Set(Object.entries(Object.keys(was).length && old.rules === doc.rules ? was : close).filter(([, g]) => g.v === "Buy").map(([id]) => id)));
  for (const { it } of items) {
    const id = it.id, z = state[id], q = Q[id], c0 = close[id], g = out[id];
    if (!g) continue;
    const prev = before(id);
    let lv;
    if (z.s === "off") lv = Object.assign({}, prev ? prev.lv : { cl: c0.g, cp: partsOf(c0) }, { s: "off", why: z.why, src: z.pc, ours: z.ours });
    else {
      lv = { s: z.s, cl: z.s === "done" && prev ? prev.lv.cl : c0.g, cp: z.s === "done" && prev ? prev.lv.cp : partsOf(c0) };
      if (z.s === "live") {
        const b = bars[id], x = extra[id];
        Object.assign(lv, { at: at.min, t: Math.min(q[2], auction), rd: q[9], as: doc.asof, o: b.o, h: b.h, l: b.l, v: b.v || null, rv: x.rv, nl: x.nl, pc: q[1], dv: z.dv > 0 ? +z.dv.toPrecision(5) : undefined });
      } else if (prev) for (const k of ["at", "t", "rd", "as", "o", "h", "l", "v", "rv", "nl", "pc", "dv"]) lv[k] = prev.lv[k];
      if (z.s === "live" || prev) {
        const m = z.s === "live" ? at.min : hours.close, hi = prev ? prev.lv.hi : [], last = hi[hi.length - 1];
        lv.hi = !last || last[1] !== g.g ? hi.concat([[m, g.g]]) : hi;
        if (prev) { lv.pv = [prev.lv.at, prev.g]; if (prev.g !== g.g) lv.pp = partsOf(prev); }
        if (prev && prev.lv.lo) lv.lo = prev.lv.lo;
        if (!isLow(c0) && z.s === "live" && (isLow(g) || lv.lo)) lv.lo = [lv.lo ? lv.lo[0] : m, isLow(g) ? 1 : 0];
        const from = alike && prev ? prev : c0;
        if (from.v !== g.v && (from.v === "Buy" || g.v === "Buy")) moves.push([m, id, from.v, g.v, from.g, g.g]);
      }
      if (filed[id]) lv.nw = filed[id].slice(0, 4);
    }
    g.lv = lv;
    n[z.s]++; counts[g.v]++; then[QG.label(lv.cl, g.no)]++;
  }
  A.places(out);
  const upd = (same && old.updates) || [], best = Object.entries(out).sort(([, a], [, b]) => b.g + b.raw / 1000 - (a.g + a.raw / 1000));
  if (n.live && partial) upd.push([at.min, n.live, n.off, counts.Buy, counts.Watch]);
  // the two fixed updates of the day: the lunch break in Hong Kong (the last update before 13:00, with the prices of 12:00) and
  // noon in New York (the first one from 12:00 on)
  const snaps = (same && old.snaps) || {}, snap = () => ({ min: at.min, asof: doc.asof, counts, live: n.live, moved: Object.values(out).filter((g) => g.lv.s === "live" && QG.label(g.lv.cl, g.no) !== g.v).length, top: best.slice(0, 10).map(([id, g]) => [id, g.g, g.v]) });
  if (n.live && partial && hours.lunch && at.min >= LUNCH[0] && at.min < LUNCH[1]) snaps.lunch = snap();
  if (n.live && partial && market === "US" && at.min >= NOON && !snaps.noon) snaps.noon = snap();
  // the last update with fresh prices: [minute, newest trade, when it was made]
  doc.last = n.live ? [at.min, doc.asof, doc.generated] : (same && old.last) || null;
  return Object.assign(doc, { index: items.market[market], headlines: A.headlinesRead(items.headlines), news: { read_utc: (news && news.read_utc) || null, ok: newsOk, missed: (news && news.missed) || [], filed: Object.values(filed).reduce((s, x) => s + x.length, 0) },
    n, counts, then, updates: upd, moves, snaps, rows: out });
}

if (require.main === module) {
  const [dir, folder, market] = process.argv.slice(2), now = +process.argv[5] || Math.floor(Date.now() / 1000), t0 = Date.now();
  const read = (f) => { try { return JSON.parse(fs.readFileSync(path.join(folder, market, f), "utf8")); } catch (e) { return null; } };
  const items = A.load(dir, null, { market });
  if (!items.length || !items.ix[market]) { console.error("no closing data for " + market); process.exit(1); }
  try { items.headlines = JSON.parse(fs.readFileSync(path.join(folder, "headlines.json"), "utf8")); } catch (e) { /* never read: the pages say so */ }
  items.feed = NR.feed(folder);
  const doc = live(items, market, read("quotes.json"), read("news.json"), read("grades.json"), now);
  const bad = QG.monotonic(Object.values(doc.rows).map((x) => ({ score: x.g, label: x.v })));
  if (bad.length || !Object.keys(doc.rows).length) { console.error("label order check failed or no rows", bad.slice(0, 3)); process.exit(1); }
  const file = path.join(folder, market, "grades.json");
  fs.writeFileSync(file + ".tmp", JSON.stringify(doc)); fs.renameSync(file + ".tmp", file);
  console.log(JSON.stringify({ market, day: doc.day, base: doc.base, from: doc.from, off: doc.off, over: doc.over, live: doc.n.live, waiting: doc.n.wait, done: doc.n.done, not_updated: doc.n.off, counts: doc.counts, news_ok: doc.news.ok, seconds: +((Date.now() - t0) / 1000).toFixed(1) }));
}

module.exports = { live, clock, volumeShare, previousClose, addToday, mergeNews, sinceClose, newLow, filingKey, VOLUME };
