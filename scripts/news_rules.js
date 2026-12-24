// News judged by fixed rules, without any AI and without anybody's help. Reads headlines.json (made by engine/headlines.py from two
// public news feeds: analysts' actions, bad news found by key words, results dates) and the prices, and says for each security what
// counts. scripts/quick_grades.js and scripts/live_grades.js hand the result to the score (site/quickgrade.js).
// It only counts and measures; the points come from one formula, NEWSMATH.points in site/newsmath.js. Only news of the last 5
// trading days counts:
//   P, N   phrases of the two word lists (site/news_words.json) in the headlines about it: the lists of engine/newsfeed.py and the
//          key-word finds of headlines.json
//   V      stories of the last 24 hours against the usual day of the last 30 (none until those days have been read)
//   U, D   analysts' upgrades and downgrades; raised and cut price targets when they changed by at least 5%
//   K      the price confirms the headlines: on the trading day before, of or after one of them the share did at least 3% and at least
//          1.5 times its usual day's move better (or worse) than its market
// A danger found by key words (an investigation, a recall, a failed study ...) that the price confirms in the same way also keeps
// the score at 59 at most. A results date named in an article is used when the site has none of its own. A fall is called
// industry-wide when the middle one of at least 8 stocks of the same industry and market fell at least 2%, and at least half as much
// as this share, over the same 5 trading days (no points: it explains the fall)
const fs = require("fs");
const path = require("path");
const QG = require(path.join(__dirname, "../site/quickgrade.js")), NM = require(path.join(__dirname, "../site/newsmath.js"));
const isNum = (x) => typeof x === "number" && isFinite(x);
const R = { days: 5, size: 0.05, drop: 0.03, atrs: 1.5, peers: 8, fell: -0.02, share: 0.5 };
const J = (pro, plain) => (pro === plain ? pro : `${pro}\u2063${plain}`);

const KINDS = {                                                   // what the key words found: [in professional words, in simple words]
  credit: ["credit rating cut", "a rating agency trusts it less to pay back its debts"],
  probe: ["regulatory or legal action", "a regulator, a court or the police is after the company"],
  recall: ["product recall", "a product is being called back"],
  breach: ["cyber incident", "a computer break-in"],
  refused: ["regulator refused or delayed an approval", "a regulator said no, or made it wait"],
  trial: ["failed or halted study", "a study of its product failed or was stopped"],
  outlook: ["guidance cut or below expectations", "the company expects less than before, or less than people hoped"],
  books: ["accounting problem", "a problem with its accounts"],
  insolvent: ["insolvency or delisting risk", "it may run out of money or leave the exchange"],
  boss: ["unexpected change of CEO or CFO", "its boss or finance chief leaves unexpectedly"],
  short: ["short-seller report", "an investor who bets on a fall has published accusations"],
};
const ACTS = new Set(["down", "up", "cut", "raise", "start"]);
const SELL = /\b(?:sell|underweight|underperform(?:er)?|reduce|negative|trim)\b/i, HOLD = /\b(?:hold|neutral|equal[- ]?weight|(?:market |sector |peer )?perform(?:er)?|in[- ]?line|sector weight|mixed|fair value)\b/i;
const simple = (w) => (SELL.test(w) ? "sell" : HOLD.test(w) ? "hold" : "buy");
const money = (x, m) => (m === "HK" ? "HK$" : "$") + x.toLocaleString("en-US", { maximumFractionDigits: 2, minimumFractionDigits: x % 1 ? 2 : 0 });
const rated = (w) => { const a = `“${w}”`; return simple(w) === w ? a : `${a} (a “${simple(w)}”)`; };

// one analyst's action in words. An upgrade or downgrade always says whether a target price was given, and run (NEWSMATH.ran) what the
// price had done before it; both are only told, they give no points
const aimOf = (e, m) => { const usd = (x) => money(x, m).replace(/^\$/, "US$"), was = isNum(e.from) && e.from !== e.to ? ` (before: ${usd(e.from)})` : ""; return isNum(e.to) ? [`target given: ${usd(e.to)}${was}`, `target price given: ${usd(e.to)}${was}`] : ["no target given", "no target price given"]; };
function told(e, m, run) {
  const both = isNum(e.from) && isNum(e.to) && e.from !== e.to;
  if (e.k === "down" || e.k === "up") {
    const w = e.k === "down" ? ["downgraded the stock", "now thinks less of the share"] : ["upgraded the stock", "now thinks better of the share"];
    const a = e.was && e.now ? ` from “${e.was}” to “${e.now}”` : e.now ? ` to “${e.now}”` : "", b = e.was && e.now ? `: from ${rated(e.was)} to ${rated(e.now)}` : e.now ? `: ${rated(e.now)}` : "";
    const [p, q] = [0, 1].map((i) => `; ${aimOf(e, m)[i]}${run ? `; ${run[i]}` : ""}`);
    return J(`${e.firm} ${w[0]}${a}${p}`, `${e.firm} ${w[1]}${b}${q}`);
  }
  if (e.k === "start") return J(`${e.firm} started coverage${e.now ? ` with “${e.now}”` : ""}${isNum(e.to) ? `, price target ${money(e.to, m)}` : ""}`, `${e.firm} gave its first opinion${e.now ? `: ${rated(e.now)}` : ""}${isNum(e.to) ? `; its target price is ${money(e.to, m)}` : ""}`);
  const v = e.k === "cut" ? "cut" : "raised", from = both ? ` from ${money(e.from, m)} to ${money(e.to, m)}` : isNum(e.to) ? ` to ${money(e.to, m)}` : "", kept = e.now ? [`, rating “${e.now}”`, `; its opinion is ${rated(e.now)}`] : ["", ""];
  return J(`${e.firm} ${v} its price target${from}${kept[0]}`, `${e.firm} ${v} the price it expects in about a year${from}${kept[1]}`);
}

// what each stock did against its market on one trading day
function against(P, ix, day) {
  const a = QG.adjust(P.d, P.div), at = (t, d) => t.indexOf(d), i = at(P.d.t, day), k = at(ix.t, day);
  if (i < 1 || k < 1 || !(a.c[i - 1] > 0) || !(ix.c[k - 1] > 0)) return null;
  return a.c[i] / a.c[i - 1] - ix.c[k] / ix.c[k - 1];
}

// the worst day around a piece of news, when it is bad enough to confirm it: { day, x } or null; way 1: the best day for good news
function confirmed(P, ix, atrPct, d, way) {
  const t = ix.t, after = t.findIndex((x) => x >= d), i = after < 0 ? t.length : after;         // the first trading day of or after the news
  const s = way === 1 ? 1 : -1;
  let most = null;
  for (const k of [i - 1, i, t[i] === d ? i + 1 : -1]) if (k >= 0 && k < t.length) { const x = against(P, ix, t[k]); if (x !== null && (!most || s * x > s * most.x)) most = { day: t[k], x }; }
  return most && s * most.x >= Math.max(R.drop, R.atrs * (atrPct || 0)) ? most : null;
}

const SOURCE = (u) => (/defenseworld/.test(u || "") ? "Defense World (MarketBeat)" : /investing\.com/.test(u || "") ? "Investing.com" : "");
const pct = (x) => `${x < 0 ? "−" : "+"}${Math.abs(x * 100).toFixed(1)}%`;

// the news lists of the collector (engine/newsfeed.py): <folder>/news/state.json and <US_NVDA>.json. null: never collected
function feed(folder) {
  const read = (f) => { try { return JSON.parse(fs.readFileSync(path.join(folder, "news", f), "utf8")); } catch (e) { return null; } };
  const state = read("state.json");
  if (!state || !state.made) return null;
  return { made: state.made, now: Date.parse(state.made) / 1000, full: state.full || 0, get: (id) => read(`${id.replace(":", "_")}.json`), lists: NM.words() };
}

// one security. it: its row in index.json; events: its rows in headlines.json; P: its daily prices; ix: the market's fund (daily
// prices adjusted for dividends); results: [day, link, day it was said]; N: feed(), or null
function one(it, events, P, ix, results, N) {
  const t = ix.t, last = t[t.length - 1], from = t[Math.max(0, t.length - 1 - R.days)], m = it.m, x = QG.facts(P), web = { items: [] }, atr = x ? x.atrPct : 0;
  const fresh = (events || []).filter((e) => QG.dayOf(e.d) > from && (KINDS[e.k] || (e.firm && ACTS.has(e.k))));
  const big = (e) => isNum(e.from) && isNum(e.to) && e.from > 0 && Math.abs(e.to / e.from - 1) >= R.size - 1e-9, many = (k) => fresh.filter((e) => e.firm && e.k === k && (k === "up" || k === "down" || big(e))).length;
  const q = { up: many("up"), down: many("down"), raised: many("raise"), cut: many("cut"), p: 0, n: 0, of: 0, v: null, last: null, month: null, k: 0, at: null, since: QG.iso(from) };
  const adj = QG.adjust(P.d, P.div);
  for (const e of fresh.slice().sort((a, b) => (a.d < b.d ? 1 : -1))) {                         // newest first
    const row = { date: e.d, source: SOURCE(e.u), url: e.u || null, title: "" };
    if (e.firm) {
      const run = e.k === "up" || e.k === "down" ? NM.ran(NM.before(P.d.t, adj.c, QG.dayOf(e.d))) : null, [ta, tb] = run ? [0, 1].map((i) => `${aimOf(e, m)[i]}; ${run[i]}`) : [];
      row.title = told(e, m, run);
      if (run) { web.act = web.act || {}; web.act[e.k] = web.act[e.k] || J(`${e.firm}, ${e.d}: ${ta}`, `${e.firm}, ${e.d}: ${tb}`); }                      // the newest of each kind
      if ((e.k === "cut" || e.k === "raise") && !big(e)) row.why = isNum(e.from) ? J("less than 5%: not counted", "less than 5%, so it doesn't count") : J("size not stated: not counted", "we don't know by how much, so it doesn't count");
      if (e.k === "down" && !web.cause) web.cause = ["mixed", J(`partly fundamental: analyst downgrade (${e.firm}, ${e.d}); ${ta}`, `partly lasting: a bank now thinks less of the share (${e.firm}, ${e.d}); ${tb}`), e.u || null];
    } else {
      const [a, b] = KINDS[e.k], sure = x && confirmed(P, ix, atr, QG.dayOf(e.d)), day = sure && QG.iso(sure.day);
      row.title = J(`${a} (key words): ${e.t || ""}`, `${b} (found by key words): ${e.t || ""}`);
      if (sure && !web.danger) {
        web.danger = J(`bad news found by key words (${a}, ${e.d}), confirmed by the price: ${pct(sure.x)} against its market on ${day}`, `bad news found by key words (${b}, ${e.d}), and the price agrees: on ${day} the share did ${pct(sure.x)} compared with its market`);
        web.sure = { d: e.d, u: e.u || null, title: J(`${a} confirmed by the price (${e.d})`, `${b}, and the price agrees (${e.d})`), cause: ["lasting", J(`company-specific bad news: ${a} (${e.d}), ${pct(sure.x)} against its market on ${day}`, `probably lasting: ${b} (${e.d}); on ${day} the share did ${pct(sure.x)} compared with its market`), e.u || null] };
      }
    }
    web.items.push(row);
  }
  if (web.sure) web.cause = web.sure.cause;
  // the headlines: only from a list that was read on or after the last trading day, or old news would pass for new
  const doc = N && Math.floor(N.now / 86400) >= last ? N.get(it.id) : null, own = NM.events(fresh);
  if (N && Math.floor(N.now / 86400) >= last) q.at = N.made;
  if (doc || own.length) {
    const h = NM.headlines(own.concat((doc || {}).items || []), ((doc || {}).nm || []).concat(it.s), (N || (LISTS = LISTS || { lists: NM.words() })).lists, from, N ? N.now : Infinity), s = Math.sign(h.p - h.n);
    Object.assign(q, { p: h.p, n: h.n, of: h.of });
    if (s && x) for (const e of h.list) if (Math.sign(e.p - e.n) === s) { const c = confirmed(P, ix, atr, QG.dayOf(e.d.slice(0, 10)), s); if (c) { q.k = s; q.day = QG.iso(c.day); q.x = Math.round(c.x * 1e4) / 1e4; break; } }
  }
  if (doc) { const v = NM.volume(doc.hr, N.now, N.full); Object.assign(q, { v: v.v === null ? null : Math.round(v.v * 100) / 100, last: v.last, month: v.month }); }
  web.eq = q;
  if (results && QG.dayOf(results[0]) > last) web.results = { date: results[0], url: results[1] };
  return web;
}
let LISTS = null;

// how each industry of a market did over the last 5 trading days: { "US|Utilities": { mid, n } }
function industries(items) {
  const by = {};
  for (const { it, r, P, F } of items) {
    if (!r || !P || !P.d || r.is_etf || !it.sec || /mixed|unclear/i.test(it.sec)) continue;
    const x = F === undefined ? QG.facts(P) : F;
    if (x && isNum(x.r5)) (by[`${it.m}|${it.sec}`] = by[`${it.m}|${it.sec}`] || []).push(x.r5);
  }
  const out = {};
  for (const [k, v] of Object.entries(by)) if (v.length >= R.peers) { v.sort((a, b) => a - b); const h = v.length >> 1; out[k] = { mid: v.length % 2 ? v[h] : (v[h - 1] + v[h]) / 2, n: v.length }; }
  return out;
}

// items: from quick_grades.load() (items.feed: feed() or nothing); H: headlines.json or null. Returns { id: what counts for it }
function judge(items, H) {
  const out = {}, names = (H && H.names) || {}, results = (H && H.results) || {}, N = items.feed || null, ix = {}, sec = industries(items);
  for (const [m, P] of Object.entries(items.ix)) if (P && P.d) ix[m] = { t: P.d.t, c: QG.adjust(P.d, P.div).c };
  for (const { it, r, P, F } of items) {
    if (!r || !P || !P.d || !ix[it.m]) continue;
    const w = names[it.id] || results[it.id] || N ? one(it, names[it.id], P, ix[it.m], results[it.id], N) : { items: [] };
    const q = r.is_etf ? null : sec[`${it.m}|${it.sec}`], x = q && q.mid <= R.fell ? (F === undefined ? QG.facts(P) : F) : null;
    if (x && x.r5 <= R.fell && q.mid <= R.share * x.r5) w.industry = { name: it.sec, mid: q.mid, n: q.n };
    if (w.items.length || w.results || w.industry || w.eq) out[it.id] = w;
  }
  return out;
}

module.exports = { R, KINDS, feed, judge, one, told, confirmed, industries };
