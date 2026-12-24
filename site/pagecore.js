/* The parts of the pages that need no browser, so tests/test_layout.py can run them in Node: which page and tab an address
   means, on which tab each block of a stock's page is, the search, how long ago something was, and which price the header
   shows. An old price is never shown as the current one: shown() says so in a sentence of its own. */
(function () {
  "use strict";
  const isNum = (x) => typeof x === "number" && isFinite(x);

  // ------------------------------------------------------------------ a stock's page: its tabs, and what is where
  const TABS = [["overview", "Overview"], ["trade", "Trade"], ["year", "1 year"], ["news", "News"], ["company", "Company"], ["score", "Score"]];
  // the blocks a link can point to ("#qt-card"): the tab that must be open to see them
  const PLACE = { "price-chart": "overview", "key-numbers": "overview", "signals-card": "overview", "short-answer": "overview", "in-plain-words": "overview",
    "qt-card": "trade", "st-card": "trade", "sell-card": "trade", "sim-card": "trade", "lev-card": "trade",
    "year-card": "year", "size-card": "year", "fan-card": "year", "built-card": "year", "news-card": "news", "experts-card": "news",
    "pro-card": "company", "report-card": "company", "value-card": "company", "score-card": "score", "vm-card": "score", "methods-card": "score", "model-card": "score" };
  const PAGES = ["", "quick", "experts", "watch", "invest", "learn", "pro", "maths", "method", "track"], ALSO = { watchlist: "watch" };       // ALSO: a name people type for a page

  // "#/stock/HK%3A0939/trade" -> { page: "stock", id: "HK:0939", tab: "trade" }; null: not an address of this site
  function address(hash) {
    let h = String(hash || "#/");
    try { h = decodeURIComponent(h); } catch (e) { /* a broken % sign: read it as it is */ }
    if (h === "#") h = "#/";
    if (!h.startsWith("#/")) return null;
    const [page, ...rest] = h.slice(2).replace(/\/$/, "").split("/");
    if (page === "stock") { const tab = (rest[1] || "").toLowerCase(); return { page, id: rest[0] || "", tab: TABS.some(([k]) => k === tab) ? tab : "overview" }; }
    if (page === "maths") return { page, arg: rest.length ? rest.join("/") : null };
    return PAGES.includes(ALSO[page] || page) && !rest.length ? { page: ALSO[page] || page || "home" } : { page: "unknown", text: page };
  }
  const stockHref = (id, tab) => "#/stock/" + encodeURIComponent(id) + (tab && tab !== "overview" ? "/" + tab : "");

  // ------------------------------------------------------------------ search
  // 939, 0939, 00939, HK:0939 and 0939.HK are the same share
  function normalise(s) {
    s = String(s || "").trim().toUpperCase().replace(/\.HK$/, "").replace(/^HK:|^US:/, "");
    return /^\d{1,5}$/.test(s) ? String(parseInt(s, 10)).padStart(4, "0") : s;
  }
  function search(index, text, n) {
    if (!index || !String(text || "").trim()) return [];
    const t = normalise(text), low = text.trim().toLowerCase();
    const exact = index.filter((x) => x.s.toUpperCase() === t);
    const pre = index.filter((x) => x.s.toUpperCase().startsWith(t) && !exact.includes(x));
    const name = index.filter((x) => (x.n || "").toLowerCase().includes(low) && !exact.includes(x) && !pre.includes(x));
    return exact.concat(pre, name).slice(0, n || 12);
  }
  // names or codes that look like a text that was not found: one letter or digit different, or a word of the name
  function near(index, text, n) {
    const t = normalise(text), words = String(text || "").toLowerCase().split(/[^a-z0-9]+/).filter((w) => w.length > 2 && !/^\d+$/.test(w));
    const off = (s) => { if (Math.abs(s.length - t.length) > 1) return 9; let i = 0; while (i < s.length && s[i] === t[i]) i++; return s.slice(i + 1) === t.slice(i + 1) || s.slice(i + 1) === t.slice(i) || s.slice(i) === t.slice(i + 1) ? 1 : 9; };
    return (index || []).map((x) => [words.some((w) => (x.n || "").toLowerCase().split(/[^a-z0-9]+/).some((y) => y === w || (w.length > 3 && y.startsWith(w.slice(0, 4))))) ? 2 : off(x.s.toUpperCase()), x])
      .filter(([d]) => d < 9).sort((a, b) => a[0] - b[0] || (b[1].mc || 0) - (a[1].mc || 0)).slice(0, n || 5).map(([, x]) => x);
  }

  // ------------------------------------------------------------------ words
  // how long ago something happened, never in long minutes ("576 min ago")
  function ago(d, now) {
    const m = Math.max(0, Math.round(((now === undefined ? Date.now() : now) - new Date(d).getTime()) / 60000)), h = Math.round(m / 60), days = Math.round(h / 24);
    return m < 1 ? "just now" : m < 60 ? m + " min ago" : h < 36 ? h + (h === 1 ? " hour ago" : " hours ago") : days + (days === 1 ? " day ago" : " days ago");
  }
  const noLive = (day) => [`Last good price: official close of ${day}. Live prices are not available now.`, `Last good price: the official closing price of ${day}. Live prices are not available now.`];
  const notYet = (day) => [`Last good price: official close of ${day}. No trade of today has reached this site yet.`, `Last good price: the official closing price of ${day}. No price of today has reached this site yet.`];
  // read: the last reading; its day is left out when it is the day of the price
  const oldPrice = (at, read) => {
    const d = (/^[A-Z][a-z]{2} \d+ [A-Z][a-z]+, /.exec(at) || [""])[0], r = read && d && read.startsWith(d) ? read.slice(d.length) : read;
    return [`Last good price, from ${at}: no newer usable price has come in for this security${r ? ` since ${r}` : " for too long"}. The price now can be different.`, `This is the last good price, from ${at}. We could not get a newer one${r ? ` since ${r}` : " for too long"}, so the price now can be different.`];
  };
  // how old a price is while the market trades: "25 minutes old (10:40 HKT)"; under 10 minutes only its time
  function age(at, sec, now) {
    const m = Math.floor(((now === undefined ? Date.now() : now) / 1000 - sec) / 60);
    if (!at || !(sec > 0) || !(m >= 10)) return at;
    return `${m < 100 ? m + " minutes" : Math.round(m / 60) + " hours"} old` + (at.includes("(") ? `, from ${at}` : ` (${at})`);
  }
  // one market's prices on a list: [Pro, Plain], or null when all is well. h: LIVE.health(market), or a stand-in; day: the last official
  // close. After the close (or in the lunch break) it warns too when the readings stopped before the end and that day's official close is not there
  function marketWarning(h, day) {
    if (!h || (!h.open && !(h.stale && h.readAt && h.ended > day))) return null;
    if (h.missing || (h.stale && !h.readAt)) return [`Last good prices: official closes of ${day}. Live prices are not available now.`, `Last good prices: the official closing prices of ${day}. Live prices are not available now.`];
    return h.stale ? [`Last good prices, read ${h.readAt}. No newer ones have been delivered.`, `Last good prices, read ${h.readAt}. No newer ones have come in since then.`] : null;
  }

  // ------------------------------------------------------------------ which price the header shows
  /* r: the stock's file. q: LIVE.quote(r), a price newer than the official close, or null. h: { open, missing, stale }.
     prev: the official close of the trading day before r.price_date. ses: LIVE.session(market), { name, date }.
     Result: price, ch (the change of that trading day), kind (live, lunch, prov = closing price not final yet, close = official,
     last = the last good one, pre, post), extra (a trade before the opening or after the closing), warn ([Pro, Plain] or null),
     at (when it is from; for a live price of 10 minutes or more with its age), clock (the same without the age). now: for the tests */
  function shown(r, q, h, prev, ses, now) {
    const close = { price: r.price, ch: prev > 0 ? r.price / prev - 1 : null, kind: "close", date: r.price_date, at: "", clock: "", source: "", readAt: "", warn: null, extra: null };
    if (!q) {
      if (h && h.open) { close.kind = "last"; close.warn = h.missing || h.stale ? noLive(r.price_date) : notYet(r.price_date); }
      return close;
    }
    const src = { at: q.at, clock: q.at, source: q.source || "", readAt: q.readAt || "" }, out = (price, ch, kind, more) => Object.assign({ price, ch: isNum(ch) ? ch : null, kind, date: q.date, warn: null, extra: null }, src, more);
    if (q.stale) return out(q.price, q.change, "last", { warn: oldPrice(q.at, q.readAt) });
    if (q.session === "pre") {
      const x = { price: q.price, ch: q.change, kind: "pre", at: q.at };
      return q.prev > 0 && Math.abs(q.prev / r.price - 1) < 5e-4 ? Object.assign(close, { extra: x, source: src.source, readAt: src.readAt }) : out(q.price, q.change, "pre");
    }
    if (q.session === "post") {
      if (q.date === r.price_date) return Object.assign(close, { source: src.source, readAt: src.readAt, extra: { price: q.price, ch: r.price > 0 ? q.price / r.price - 1 : null, kind: "post", at: q.at } });
      return q.reg > 0 ? out(q.reg, q.regChange, "prov", { extra: { price: q.price, ch: q.price / q.reg - 1, kind: "post", at: q.at } }) : out(q.price, q.change, "post");
    }
    const today = ses && q.date === ses.date, live = today && ses.name === "regular";
    return out(q.price, q.change, live ? "live" : today && ses.name === "lunch" ? "lunch" : "prov", live ? { at: age(q.at, q.time, now) } : null);
  }
  // the same decision for a row of a list. x: { p, pd }; q: a row of LIVE.quotes(market).q
  function rowPrice(x, q, h, ses) {
    if (!q || !x.pd || q.date < x.pd) return { price: x.p, ch: null, kind: "close", extra: null, at: "" };
    if (q.date === x.pd && q.session !== "post") return { price: x.p, ch: q.prev > 0 && x.p > 0 ? x.p / q.prev - 1 : null, kind: "close", extra: null, at: "" };
    return shown({ price: x.p, price_date: x.pd }, q, h, q.date === x.pd ? q.prev : null, ses);
  }

  const API = { TABS, PLACE, address, stockHref, normalise, search, near, ago, age, marketWarning, shown, rowPrice };
  if (typeof module !== "undefined" && module.exports) module.exports = API; else window.PAGECORE = API;
})();
