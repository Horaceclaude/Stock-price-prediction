// News judged by fixed rules, without any AI and without anybody's help. Reads headlines.json (made by engine/headlines.py from two
// public news feeds: analysts' actions, bad news found by key words, results dates) and the prices, and says for each security what
// counts. scripts/quick_grades.js and scripts/live_grades.js hand the result to the score (site/quickgrade.js).
//
// The rules (R below). Only news of the last 5 trading days counts:
//   1. an analyst downgrade takes off 3 points; one upgrade cancels one downgrade. An upgrade alone adds nothing
//   2. an analyst's cut of the price target by at least 5%, with the rating kept, takes off 2; one raise by at least 5% cancels one
//      cut. A raise alone adds nothing, nor does a cut whose size isn't said
//   3. bad news found by key words (an investigation, a recall, a break-in, a failed study, a lowered forecast ...) takes off 2;
//      it takes off 4, and the score can't pass 59, when the price confirms it: on the trading day before, of or after the news the
//      share did worse than its market by at least 3% and by at least 1.5 times its usual day's move
//   4. never more than 5 points in all
//   5. a results date named in an article is used when the site has none of its own
//   6. a fall is called industry-wide when the middle one of at least 8 stocks of the same industry and market fell at least 2%, and
//      at least half as much as this share, over the same 5 trading days (no points: it explains the fall)
const path = require("path");
const QG = require(path.join(__dirname, "../site/quickgrade.js"));
const isNum = (x) => typeof x === "number" && isFinite(x);
const R = { days: 5, down: -3, cut: -2, size: 0.05, word: -2, sure: -4, most: -5, drop: 0.03, atrs: 1.5, peers: 8, fell: -0.02, share: 0.5 };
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

// one analyst's action in words
function told(e, m) {
  const both = isNum(e.from) && isNum(e.to) && e.from !== e.to, up = both && e.to > e.from;
  const aim = both ? `, price target ${money(e.from, m)} to ${money(e.to, m)}` : isNum(e.to) ? `, price target ${money(e.to, m)}` : "";
  const goal = both ? `; its target price went ${up ? "up" : "down"} from ${money(e.from, m)} to ${money(e.to, m)}` : isNum(e.to) ? `; its target price is ${money(e.to, m)}` : "";
  if (e.k === "down" || e.k === "up") {
    const w = e.k === "down" ? ["downgraded the stock", "now thinks less of the share"] : ["upgraded the stock", "now thinks better of the share"];
    const a = e.was && e.now ? ` from “${e.was}” to “${e.now}”` : e.now ? ` to “${e.now}”` : "", b = e.was && e.now ? `: from ${rated(e.was)} to ${rated(e.now)}` : e.now ? `: ${rated(e.now)}` : "";
    return J(`${e.firm} ${w[0]}${a}${aim}`, `${e.firm} ${w[1]}${b}${goal}`);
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

// the worst day around a piece of news, when it is bad enough to confirm it: { day, x } or null
function confirmed(P, ix, atrPct, d) {
  const t = ix.t, after = t.findIndex((x) => x >= d), i = after < 0 ? t.length : after;         // the first trading day of or after the news
  let worst = null;
  for (const k of [i - 1, i, t[i] === d ? i + 1 : -1]) if (k >= 0 && k < t.length) { const x = against(P, ix, t[k]); if (x !== null && (!worst || x < worst.x)) worst = { day: t[k], x }; }
  return worst && worst.x <= -Math.max(R.drop, R.atrs * (atrPct || 0)) ? worst : null;
}

const SOURCE = (u) => (/defenseworld/.test(u || "") ? "Defense World (MarketBeat)" : /investing\.com/.test(u || "") ? "Investing.com" : "");
const pct = (x) => `${x < 0 ? "−" : "+"}${Math.abs(x * 100).toFixed(1)}%`;

// one security. it: its row in index.json; events: its rows in headlines.json; P: its daily prices; ix: the market's fund (daily
// prices adjusted for dividends); results: [day, link, day it was said]; now: the last trading day in the data
function one(it, events, P, ix, results) {
  const t = ix.t, last = t[t.length - 1], from = t[Math.max(0, t.length - 1 - R.days)], m = it.m, x = QG.facts(P), web = { items: [] };
  const fresh = (events || []).filter((e) => QG.dayOf(e.d) > from && (KINDS[e.k] || (e.firm && ACTS.has(e.k))));
  const big = (e) => isNum(e.from) && isNum(e.to) && e.from > 0 && Math.abs(e.to / e.from - 1) >= R.size - 1e-9;
  const spare = { down: fresh.filter((e) => e.k === "up").length, cut: fresh.filter((e) => e.k === "raise" && big(e)).length };
  let cause = null;
  for (const e of fresh.slice().sort((a, b) => (a.d < b.d ? -1 : 1))) {                         // oldest first: the newest ones are cancelled last
    const row = { date: e.d, source: SOURCE(e.u), url: e.u || null, title: "", effect: 0 };
    if (e.firm) {
      row.title = told(e, m);
      if (e.k === "cut" && !big(e)) row.why = isNum(e.from) ? J("less than 5%: no points", "less than 5% lower, so it costs nothing") : J("size not stated: no points", "we don't know by how much, so it costs nothing");
      else if (e.k === "down" || e.k === "cut") {
        if (spare[e.k] > 0) { spare[e.k]--; row.why = e.k === "down" ? J("offset by an upgrade", "cancelled by another bank that now thinks better of it") : J("offset by a target increase", "cancelled by another bank that raised its target"); }
        else { row.effect = R[e.k]; if (e.k === "down") cause = ["mixed", J(`partly fundamental: analyst downgrade (${e.firm}, ${e.d})`, `partly lasting: a bank now thinks less of the share (${e.firm}, ${e.d})`), e.u || null]; }
      }
    } else {
      const [a, b] = KINDS[e.k], sure = x && confirmed(P, ix, x.atrPct, QG.dayOf(e.d)), day = sure && QG.iso(sure.day);
      row.title = J(`${a} (key words): ${e.t || ""}`, `${b} (found by key words): ${e.t || ""}`);
      row.effect = sure ? R.sure : R.word;
      if (sure) {
        web.danger = J(`bad news found by key words (${a}, ${e.d}), confirmed by the price: ${pct(sure.x)} against its market on ${day}`, `bad news found by key words (${b}, ${e.d}), and the price agrees: on ${day} the share did ${pct(sure.x)} compared with its market`);
        web.cause = ["lasting", J(`company-specific bad news: ${a} (${e.d}), ${pct(sure.x)} against its market on ${day}`, `probably lasting: ${b} (${e.d}); on ${day} the share did ${pct(sure.x)} compared with its market`), e.u || null];
      }
    }
    web.items.push(row);
  }
  if (!web.cause && cause) web.cause = cause;
  web.items.reverse();
  if (results && QG.dayOf(results[0]) > last) web.results = { date: results[0], url: results[1] };
  return web;
}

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

// items: from quick_grades.load(); H: headlines.json or null. Returns { id: what counts for it }
function judge(items, H) {
  const out = {}, names = (H && H.names) || {}, results = (H && H.results) || {}, ix = {}, sec = industries(items);
  for (const [m, P] of Object.entries(items.ix)) if (P && P.d) ix[m] = { t: P.d.t, c: QG.adjust(P.d, P.div).c };
  for (const { it, r, P, F } of items) {
    if (!r || !P || !P.d || !ix[it.m]) continue;
    const w = names[it.id] || results[it.id] ? one(it, names[it.id], P, ix[it.m], results[it.id]) : { items: [] };
    const q = r.is_etf ? null : sec[`${it.m}|${it.sec}`], x = q && q.mid <= R.fell ? (F === undefined ? QG.facts(P) : F) : null;
    if (x && x.r5 <= R.fell && q.mid <= R.share * x.r5) w.industry = { name: it.sec, mid: q.mid, n: q.n };
    if (w.items.length || w.results || w.industry) out[it.id] = w;
  }
  return out;
}

module.exports = { R, KINDS, judge, one, told, confirmed, industries };
