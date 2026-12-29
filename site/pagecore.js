/* The parts of the pages that need no browser, so tests/test_layout.py can run them in Node: which page and tab an address
   means, on which tab each block of a stock's page is, the search, how long ago something was, and which price the header
   shows. An old price is never shown as the current one: shown() says so in a sentence of its own. */
(function () {
  "use strict";
  const isNum = (x) => typeof x === "number" && isFinite(x);
  const L = typeof module !== "undefined" && module.exports ? require("./lang.js") : window.L;

  // ------------------------------------------------------------------ a stock's page: its tabs, and what is where
  const TABS = [["overview", "Overview"], ["trade", "Trade"], ["year", "1 year"], ["news", "News"], ["company", "Company"], ["score", "Score"]];
  // the blocks a link can point to ("#qt-card"): the tab that must be open to see them
  const PLACE = { "price-chart": "overview", "key-numbers": "overview", "signals-card": "overview", "short-answer": "overview", "in-plain-words": "overview",
    "qt-card": "trade", "st-card": "trade", "sell-card": "trade", "sim-card": "trade", "lev-card": "trade",
    "year-card": "year", "size-card": "year", "fan-card": "year", "built-card": "year", "news-card": "news", "experts-card": "news",
    "pro-card": "company", "report-card": "company", "value-card": "company", "score-card": "score", "vm-card": "score", "methods-card": "score", "model-card": "score" };
  const PAGES = ["", "quick", "experts", "watch", "invest", "learn", "pro", "math", "method", "track"];
  const ALSO = { watchlist: "watch", maths: "math" };       // us-ok: another address people type, and an old one

  // "#/stock/HK%3A0939/trade" -> { page: "stock", id: "HK:0939", tab: "trade" }; null: not a page but a block of one ("#qt-card")
  function address(hash) {
    let h = String(hash || "#/");
    try { h = decodeURIComponent(h); } catch (e) { /* a broken % sign: read it as it is */ }
    if (h === "#") h = "#/";
    if (!h.startsWith("#/")) return null;
    const [first, ...rest] = h.slice(2).replace(/\/$/, "").split("/"), page = Object.prototype.hasOwnProperty.call(ALSO, first) ? ALSO[first] : first;
    if (page === "stock" && (rest[0] || "").trim()) { const tab = (rest[1] || "").toLowerCase(); return { page, id: rest[0] || "", tab: TABS.some(([k]) => k === tab) ? tab : "overview" }; }
    if (page === "math") return { page, arg: rest.length ? rest.join("/") : null };
    return PAGES.includes(page) && !rest.length ? { page: page || "home" } : { page: "unknown", text: first };
  }
  const stockHref = (id, tab) => "#/stock/" + encodeURIComponent(id) + (tab && tab !== "overview" ? "/" + tab : "");

  // ------------------------------------------------------------------ search
  // 939, 0939, 00939, HK:0939 and 0939.HK are the same share
  function normalize(s) {
    s = String(s || "").trim().toUpperCase().replace(/\.HK$/, "").replace(/^HK:|^US:/, "");
    return /^\d{1,5}$/.test(s) ? String(parseInt(s, 10)).padStart(4, "0") : s;
  }
  // other names of a company (Google, 騰訊) come from data/names.json, made by scripts/search_names.py:
  // { n: { id: "name;name" }, t, s: traditional characters and their simplified forms, same: { a code not covered: the company's other listing } }
  const CJK = /[\u3400-\u9fff]/;
  // small letters without accents, apostrophes and dots; everything else between the words becomes one space
  function fold(text, names) {
    let t = String(text || "").normalize("NFKC").toLowerCase().normalize("NFD").replace(/[\u0300-\u036f'’`.]/g, "");
    if (names && names.t && CJK.test(t)) { if (!names.map) names.map = new Map([...names.t].map((c, i) => [c, [...names.s][i]])); t = [...t].map((c) => names.map.get(c) || c).join(""); }
    return t.replace(/([\u3400-\u9fff]+)/g, " $1 ").replace(/[^a-z0-9\u3400-\u9fff]+/g, " ").trim();
  }
  // people say Alibaba for "Alibaba Group Holding Ltd", 比亚迪 for 比亚迪股份
  const FORM = new Set("inc incorporated corp corporation co company companies ltd limited plc holdings holding group sa nv ag se lp llc adr ads the com de".split(" "));
  const core = (s) => { const w = s.split(" "); while (w.length > 1 && FORM.has(w[w.length - 1])) w.pop(); return w.join("").replace(/(?:控股|集团|股份|有限公司)+$/, ""); };
  // every row with its names in that form; made once for each list
  const made = new WeakMap();
  function entries(index, names) {
    let m = made.get(index);
    if (!m || m.names !== names) {
      m = { names, xs: index.map((x) => {
        const all = [x.n || ""].concat(names && names.n && names.n[x.id] ? names.n[x.id].split(";") : []).map((s) => fold(s, names));
        return { x, code: x.s.toUpperCase(), short: fold(x.s).replace(/ /g, ""), all, core: all.map(core), close: all.map((s) => s.replace(/ /g, "")), words: all.flatMap((s) => s.split(" ")) };
      }) };
      made.set(index, m);
    }
    return m.xs;
  }
  // how well a security fits the typed words, in any order: 0 the code itself ... 7 a part inside a name; 9 not at all
  function fit(e, q) {
    if (q.code === e.code || q.close === e.short) return 0;
    const isCode = (w) => normalize(w) === e.code || w === e.short, market = (w) => w === String(e.x.m || "").toLowerCase(), starts = (w) => e.words.some((y) => y.startsWith(w));
    const inside = (w) => (CJK.test(w) || w.length > 2) && e.close.some((y) => y.includes(w)), all = (f) => q.words.every((w) => market(w) || f(w));
    if (q.words.some(isCode) && all((w) => isCode(w) || starts(w) || inside(w))) return 1;
    if (e.close.includes(q.close) || e.core.includes(q.close)) return 2;
    if (q.words.length === 1 && (e.code.startsWith(q.code) || e.short.startsWith(q.close))) return 3;
    const text = q.words.join(" ");
    if (e.all.some((y) => (y + " ").startsWith(text + " "))) return 4;
    if (e.close.some((y) => y.startsWith(q.close)) || (all(starts) && e.all.some((y) => y.startsWith(q.words[0])))) return 5;
    if (all(starts)) return 6;
    return all(inside) || (CJK.test(q.close) && e.close.some((y) => y.length > 1 && CJK.test(y) && q.close.includes(y))) ? 7 : 9;
  }
  function search(index, text, n, names) {
    if (!index || !String(text || "").trim()) return [];
    const look = (t) => {
      const words = fold(t, names).split(" ").filter(Boolean), q = { code: normalize(t), words, close: words.join("") };
      if (!words.length) return [];
      return entries(index, names).map((e, i) => [fit(e, q), thin(e.x) ? 1 : 0, i, e.x]).filter((r) => r[0] < 9).sort((a, b) => a[0] - b[0] || a[1] - b[1] || a[2] - b[2]).map((r) => r[3]);
    };
    let out = look(text);
    if (!out.length) { const t = String(text).replace(/\b(?:stocks?|shares?|prices?|company|etf)\b/gi, " "); if (t.trim() && t !== text) out = look(t); }     // "tencent share price"
    return out.slice(0, n || 12);
  }
  // a code this site does not cover, of a company whose other listing it does: { code, row }, or null
  function twin(index, text, names) {
    const code = normalize(text), id = names && names.same && names.same[code], row = id && (index || []).find((x) => x.id === id);
    return row && !index.some((x) => x.s.toUpperCase() === code) ? { code, row } : null;
  }
  // how many typing slips lie between two words: a letter wrong, missing, too many, or two swapped; more than `most`: 9
  function slips(a, b, most) {
    if (Math.abs(a.length - b.length) > most) return 9;
    let two = [], one = Array.from({ length: b.length + 1 }, (_, j) => j);
    for (let i = 1; i <= a.length; i++) {
      const row = [i];
      for (let j = 1; j <= b.length; j++) {
        row[j] = Math.min(one[j] + 1, row[j - 1] + 1, one[j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1));
        if (i > 1 && j > 1 && a[i - 1] === b[j - 2] && a[i - 2] === b[j - 1]) row[j] = Math.min(row[j], two[j - 2] + 1);
      }
      two = one; one = row;
    }
    return one[b.length] <= most ? one[b.length] : 9;
  }
  // names or codes that look like a text that was not found, for "Did you mean ...": one slip in a word of 4 to 6 letters or in a code, two in a
  // longer word; then names with a word that begins the same. The larger company first
  function near(index, text, n, names) {
    const code = normalize(text), words = fold(text, names).split(" ").filter((w) => w.length > 2 && !/^\d+$/.test(w) && !FORM.has(w)), whole = words.join("");
    const most = (w) => (w.length > 6 ? 2 : w.length > 3 ? 1 : 0);
    const far = (e) => {
      const c = slips(code, e.code, 1), w = words.map((x) => Math.min(...e.words.concat(e.core).filter(Boolean).map((y) => (y === x ? 0 : y.length > 3 ? slips(x, y, most(x)) : 9))));
      const by = Math.min(words.length ? Math.max(...w) : 9, whole.length > 3 ? Math.min(...e.core.map((y) => (y.length > 3 ? slips(whole, y, most(whole)) : 9))) : 9);
      return by < 9 ? by : c < 9 ? 3 : words.some((x) => x.length > 3 && e.words.some((y) => y.startsWith(x.slice(0, 4)))) ? 4 : words.some((x) => e.words.includes(x)) ? 4 : 9;
    };
    return entries(index || [], names).map((e) => [far(e), e.x]).filter(([d]) => d < 9).sort((a, b) => a[0] - b[0] || (b[1].mc || 0) * (b[1].m === "HK" ? 1 / 7.8 : 1) - (a[1].mc || 0) * (a[1].m === "HK" ? 1 / 7.8 : 1)).slice(0, n || 5).map(([, x]) => x);
  }

  // nobody trades it: its price stands still, which says nothing about its risk or its chances. td: the days with trades among the last 60
  // (engine/pipeline/analyze.py). A data file without td: a share, not a fund, whose usual day is under 0.05% up or down
  function thin(x) { return isNum(x.td) ? x.td < 30 : x.t !== "ETF" && isNum(x.s1) && x.s1 < 0.0005; }

  // ------------------------------------------------------------------ words
  // a moment in New York time, or in Hong Kong time for a Hong Kong security: "Dec 24, 2026, 12:00 New York time"
  function siteTime(iso, market) {
    const d = new Date(iso);
    return !iso || isNaN(d) ? "unknown" : `${L.date(d, { year: 1, market })}, ${L.clock(d, market)} ${L.place(market)}`;
  }
  // how long ago something happened, never in long minutes ("576 min ago")
  function ago(d, now) {
    const m = Math.max(0, Math.round(((now === undefined ? Date.now() : now) - new Date(d).getTime()) / 60000)), h = Math.round(m / 60), days = Math.round(h / 24);
    return m < 1 ? "just now" : m < 60 ? m + " min ago" : h < 36 ? h + (h === 1 ? " hour ago" : " hours ago") : days + (days === 1 ? " day ago" : " days ago");
  }
  const noLive = (iso, day = L.days(iso)) => [`Last good price: official close of ${day}. Live prices are not available now.`, `Last good price: the official closing price of ${day}. Live prices are not available now.`];
  const notYet = (iso, day = L.days(iso)) => [`Last good price: official close of ${day}. No trade of today has reached this site yet.`, `Last good price: the official closing price of ${day}. No price of today has reached this site yet.`];
  // read: the last reading; its day is left out when it is the day of the price
  const oldPrice = (at, read) => {
    const d = (/^[A-Z][a-z]{2} [A-Z][a-z]+ \d+, /.exec(at) || [""])[0], r = read && d && read.startsWith(d) ? read.slice(d.length) : read;
    return [`Last good price, from ${at}: no newer usable price has come in for this security${r ? ` since ${r}` : " for too long"}. The price now can be different.`, `This is the last good price, from ${at}. We could not get a newer one${r ? ` since ${r}` : " for too long"}, so the price now can be different.`];
  };
  // how old a price is while the market trades: "25 minutes old (10:40 HKT)"; under 10 minutes only its time
  function age(at, sec, now) {
    const m = Math.floor(((now === undefined ? Date.now() : now) / 1000 - sec) / 60);
    if (!at || !(sec > 0) || !(m >= 10)) return at;
    return `${m < 100 ? m + " minutes" : Math.round(m / 60) + " hours"} old (${at})`;
  }
  // one market's prices on a list: [Pro, Plain], or null when all is well. h: LIVE.health(market), or a stand-in; day: the last official
  // close. After the close (or in the lunch break) it warns too when the readings stopped before the end and that day's official close is not there
  function marketWarning(h, day) {
    if (!h || (!h.open && !(h.stale && h.readAt && h.ended > day))) return null;
    if (h.missing || (h.stale && !h.readAt)) return [`Last good prices: official closes of ${L.days(day)}. Live prices are not available now.`, `Last good prices: the official closing prices of ${L.days(day)}. Live prices are not available now.`];
    return h.stale ? [`Last good prices, read ${h.readAt}. No newer ones have been delivered.`, `Last good prices, read ${h.readAt}. No newer ones have come in since then.`] : null;
  }

  // ------------------------------------------------------------------ which price the header shows
  /* r: the stock's file. q: LIVE.quote(r), a price newer than the official close, or null. h: { open, missing, stale }.
     prev: the official close of the trading day before r.price_date. ses: LIVE.session(market), { name, date }.
     r.price_source: where the official close comes from (engine); files from before Dec 26, 2026 don't say it.
     Result: price, ch (the change of that trading day), kind (live, lunch, prov = closing price not final yet, close = official,
     last = the last good one, pre, post), extra (a trade before the opening or after the closing), warn ([Pro, Plain] or null),
     at (when it is from; for a live price of 10 minutes or more with its age), clock (the same without the age). now: for the tests */
  // The close a live price is measured against. For US stocks the live source gives its last 5-minute trade of the day before, which is up to
  // a quarter of a percent away from the official closing price (Dec 24, 2026: 41 of 585 by more than 0.06%). So the official one counts when
  // the site has it: ours, of day date, the last trading day before the quote's. Further apart (a split, a dividend): the source's own
  const CALENDAR = () => (typeof window !== "undefined" && window.CALENDAR) || require("./calendar.js");
  function dayBefore(q, ours, date, market) {
    if (market !== "US" || !(ours > 0) || !(q.prev > 0) || !date || !(q.date > date) || Math.abs(q.prev / ours - 1) > 0.0025) return q.prev;
    for (let t = Date.parse(date) + 864e5; t < Date.parse(q.date); t += 864e5) if (!CALENDAR().closed(new Date(t).toISOString().slice(0, 10), market)) return q.prev;
    return ours;
  }
  const since = (price, base) => (price > 0 && base > 0 ? price / base - 1 : null);
  function shown(r, q, h, prev, ses, now) {
    const close = { price: r.price, ch: prev > 0 ? r.price / prev - 1 : null, kind: "close", date: r.price_date, at: "", clock: "", source: r.price_source || "", readAt: "", warn: null, extra: null };
    if (!q) {
      if (h && h.open) { close.kind = "last"; close.warn = h.missing || h.stale ? noLive(r.price_date) : notYet(r.price_date); }
      return close;
    }
    const base = dayBefore(q, r.price, r.price_date, r.market), change = since(q.price, base);
    const src = { at: q.at, clock: q.at, source: q.source || "", readAt: q.readAt || "" }, out = (price, ch, kind, more) => Object.assign({ price, ch: isNum(ch) ? ch : null, kind, date: q.date, warn: null, extra: null }, src, more);
    if (q.stale) return out(q.price, change, "last", { warn: oldPrice(q.at, q.readAt) });
    if (q.session === "pre") {
      const x = { price: q.price, ch: change, kind: "pre", at: q.at, source: src.source };
      return q.prev > 0 && (base === r.price || Math.abs(q.prev / r.price - 1) < 5e-4) ? Object.assign(close, { extra: x, source: close.source || src.source, readAt: src.readAt }) : out(q.price, change, "pre");
    }
    if (q.session === "post") {
      if (q.date === r.price_date) return Object.assign(close, { source: close.source || src.source, readAt: src.readAt, extra: { price: q.price, ch: r.price > 0 ? q.price / r.price - 1 : null, kind: "post", at: q.at, source: src.source } });
      return q.reg > 0 ? out(q.reg, since(q.reg, base), "prov", { extra: { price: q.price, ch: q.price / q.reg - 1, kind: "post", at: q.at } }) : out(q.price, change, "post");
    }
    const today = ses && q.date === ses.date, live = today && ses.name === "regular";
    return out(q.price, change, live ? "live" : today && ses.name === "lunch" ? "lunch" : "prov", live ? { at: age(q.at, q.time, now) } : null);
  }
  // a Buy or Watch whose newest price outside the regular hours is already at or below its stop. g: the grade with its plan; day: of the score's price
  function belowStop(q, g, day) {
    if (!q || !(q.price > 0) || !g || !g.plan || !(g.label === "Buy" || g.label === "Watch") || !(q.session === "pre" || q.session === "post")) return false;
    const stop = g.plan.stop !== undefined ? g.plan.stop : g.plan.s;
    return (q.date > day || (q.date === day && q.session === "post")) && stop > 0 && q.price <= stop;
  }

  // the same decision for a row of a list. x: { p, pd }; q: a row of LIVE.quotes(market).q
  // x.pc: the official close of the trading day before; lists from before that field existed take the live source's
  function rowPrice(x, q, h, ses) {
    const before = x.pc > 0 ? x.pc : q && q.prev;
    if (!q || !x.pd || q.date < x.pd) return { price: x.p, ch: null, kind: "close", extra: null, at: "" };
    if (q.date === x.pd && q.session !== "post") return { price: x.p, ch: since(x.p, before), kind: "close", extra: null, at: "" };
    return shown({ price: x.p, price_date: x.pd, market: x.m }, q, h, q.date === x.pd ? before : null, ses);
  }

  // nobody has traded it lately: the closing price of today is an old price then. d: the daily bars of the price file (t = day number, v = shares
  // traded, null when nobody has reported them; none at all: the source sends no volumes). A day with a price range had trades. [trading days without a trade, the day of the last trade or null when it isn't known]; null: traded, or not known
  function idle(d) {
    const v = (d && d.v) || [];
    let k = v.length;
    while (k > 0 && v[k - 1] === 0 && d.h[k - 1] === d.l[k - 1]) k--;
    return k === v.length || !v.some((x) => x > 0) ? null : [v.length - k, v[k - 1] > 0 ? new Date(d.t[k - 1] * 864e5).toISOString().slice(0, 10) : null];
  }
  const lastTrade = ([n, iso]) => (iso ? `last trade ${L.date(iso, { year: 1 })}` : `no trade for ${n}+ trading days`);
  const idleWarn = ([n, iso]) => (iso ? [`Last trade: ${L.date(iso, { year: 1 })}. No trade in the ${n === 1 ? "trading day" : `${n} trading days`} since: this is an old price, not a current one.`, `The last trade was on ${L.date(iso, { year: 1 })}. Nobody has traded it in the ${n === 1 ? "trading day" : `${n} trading days`} since then, so this is an old price, not the price now.`]
    : [`No trade for at least ${n} trading days: this is an old price, not a current one.`, `Nobody has traded it for at least ${n} trading days, so this is an old price, not the price now.`]);
  // under "About this price": no trade, so no closing auction set this price. day: of the newest price file; price: as shown
  const idleAbout = ([, iso], day, price) => [`${price} is the last price our source gives; it was not set in a closing auction, because nobody traded on ${day}. ${iso ? `Last trade: ${L.date(iso, { year: 1 })}.` : "The day of the last trade isn't known."}`,
    `${price} is the last price our source gives. Nobody traded it on ${day}, so that day had no real closing price. ${iso ? `The last trade was on ${L.date(iso, { year: 1 })}.` : "We don't know the day of the last trade."}`];

  // the one-year score is lower than its points when a limit applies (score_limits() in engine/pipeline/score.py): why, as [Pro, Plain], or null
  const safe = (s) => String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;");
  function limited(sc) {
    const xs = (sc.limits || []).filter((x) => x.at_most === sc.score);
    if (!xs.length) return null;
    const why = (k) => xs.map((x) => safe(x.why[k])).join("; ");
    return [`Score limited to ${sc.score.toFixed(0)} (the points add up to ${sc.points.toFixed(1)}): ${why(0)}.`, `The points add up to ${sc.points.toFixed(1)}, but the score stops at ${sc.score.toFixed(0)}: ${why(1)}.`];
  }

  // the order "best quick-trade score first", the same on every page: the score, then the points before a limit, then the average result
  const best = (g) => g.g + (g.raw || 0) / 1000 + (((g.ev || {}).net) || 0) / 10;

  // a file of the site that could not be loaded: "data unavailable" and the time of the last full update, never "not yet".
  // updated: that time, set by app.js; a page that doesn't know it yet asks for the small file with it and fills the gap
  const lastFull = () => (API.updated ? `Last full update: ${safe(siteTime(API.updated))}.` : "The time of the last full update isn't known.");
  let asked = null;
  function lastUpdate() {
    if (!API.updated && typeof document !== "undefined") asked = asked || fetch("data/meta.json", { cache: "no-cache" }).then((x) => (x.ok ? x.json() : null)).catch(() => null).then((m) => {
      API.updated = API.updated || (m || {}).generated_utc || null; asked = null;
      document.querySelectorAll("[data-last-full]").forEach((e) => { e.textContent = lastFull(); });
    });
    return `<span data-last-full>${lastFull()}</span>`;
  }
  function gone(what, plain, more) {
    const when = lastUpdate();
    return `<p class="warn-text">⚠ ${L(`${what}: data unavailable, the file could not be loaded.`, `${plain || what}: data unavailable. We couldn't load the file.`)} ${when}${more ? " " + L(...more) : ""} ${L("Reload the page to try again.", "Reload the page to try again.")}</p>`;
  }

  const API = { gone, lastUpdate, best, updated: null, limited, TABS, PLACE, address, stockHref, normalize, search, twin, near, thin, ago, age, siteTime, marketWarning, dayBefore, shown, rowPrice, belowStop, idle, lastTrade, idleWarn, idleAbout };
  if (typeof module !== "undefined" && module.exports) module.exports = API; else window.PAGECORE = API;
})();
