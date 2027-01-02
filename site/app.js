/* Stock Price Prediction - static front end. Reads the JSON written nightly by engine/run.py.
   Every text has two wordings (site/lang.js): L(Pro, Plain). */
(function () {
  "use strict";
  const L = window.L;
  function uncTitle(u, etf, hidden) {   // Eq 89: what the uncertainty rating is made of; [Pro, Plain]
    const p = u.parts || {}, pc = (x) => (x == null ? "n/a" : "±" + Math.round(Math.expm1(x) * 100) + "%");
    const pv = p.price == null ? "n/a" : Math.round(p.price * 100) + "%", mk = hidden || p.market == null ? "n/a" : Math.round(Math.expm1(2 * p.market) * 100) + "%";
    if (etf) return ["Uncertainty of this fund's outcome (Eq 89). An ETF has no value estimate, so this is its annualized price volatility (" + pv + "). Higher uncertainty lowers the confidence and the suggested position size.",
      "How uncertain this fund's outcome is. An ETF has no value estimate, so this is its typical yearly price swing (volatility " + pv + "). Higher uncertainty lowers the confidence and the suggested position size."];
    return ["Width of the range of plausible values (Eq 89). Dispersion between valuation models: " + pc(p.models) + "; gap between price and fair value: " + mk + (hidden || p.market == null ? "" : " (larger over smaller)") + "; price volatility adds " + pc(p.price) + ". Higher uncertainty lowers the confidence and the suggested position size.",
      "How wide the range of sensible values is. Value models disagree by " + pc(p.models) + "; the price and the fair value differ by " + mk + (hidden || p.market == null ? "" : " (the larger above the smaller)") + "; yearly price swings add " + pc(p.price) + ". Higher uncertainty lowers the confidence and the suggested position size."];
  }
  const app = document.getElementById("app");
  const C = window.PAGECORE;
  const state = { index: null, meta: null, stocks: {}, markets: {}, live: {}, market: "ALL", rating: "ALL", kind: "ALL", sort: "sc", shown: 50, more: false, filters: false,
    byId() { if (this._of !== this.index) { this._by = new Map((this.index || []).map((x) => [x.id, x])); this._of = this.index; } return this._by; } };
  // how the reader set the list on the front page, kept in this tab for a reload
  const LIST_KEYS = ["market", "rating", "kind", "sort", "shown", "more", "filters"], tabStore = (k) => { try { return JSON.parse(sessionStorage.getItem(k) || "{}") || {}; } catch (e) { return {}; } };
  const keepTab = (k, v) => { try { sessionStorage.setItem(k, JSON.stringify(v)); } catch (e) { /* private browsing: this page only */ } };
  const keepList = () => keepTab("list", Object.fromEntries(LIST_KEYS.map((k) => [k, state[k]])));
  { const was = tabStore("list"); LIST_KEYS.forEach((k) => { if (typeof was[k] === typeof state[k]) state[k] = was[k]; }); }
  const RATING_COLOR = { "Strong Buy": "var(--good)", "Buy": "var(--good)", "Hold": "var(--warning)",
    "Reduce": "var(--serious)", "Avoid": "var(--critical)" };
  const RATING_ICON = { "Strong Buy": "▲▲", "Buy": "▲", "Hold": "■", "Reduce": "▼", "Avoid": "▼▼" };
  const PROFILE_NAMES = { conservative: "Conservative", balanced: "Balanced", aggressive: "Aggressive" };

  // ---------------------------------------------------------------- helpers
  const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const isNum = (x) => typeof x === "number" && isFinite(x);
  const pct = (x, d = 1, sign = false) => window.METRICS.pct(x, d, sign);      // the site's one rule for percentages (site/metrics.js)
  const num = (x, d = 2) => isNum(x) ? x.toLocaleString(undefined, { minimumFractionDigits: d, maximumFractionDigits: d }) : "–";
  const money = (x, c, d = 2) => isNum(x) ? (c ? c + " " : "") + num(x, d) : "–";
  // a list row's price (or a quote for it) with the decimals of the stock's price step (site/metrics.js)
  const lp = (x, v) => (isNum(v === undefined ? x.p : v) ? (x.c ? x.c + " " : "") + (window.METRICS ? window.METRICS.listPrice(x, v) : num(v === undefined ? x.p : v, 2)) : "–");
  const compact = (x, c) => {
    if (!isNum(x)) return "–";
    const a = Math.abs(x), u = a >= 1e12 ? [1e12, "T"] : a >= 1e9 ? [1e9, "B"] : a >= 1e6 ? [1e6, "M"] : a >= 1e3 ? [1e3, "K"] : [1, ""];
    return (c ? c + " " : "") + (x / u[0]).toFixed(u[1] ? 2 : 0) + u[1];
  };
  const cls = (x) => isNum(x) ? (x > 0 ? "pos" : x < 0 ? "neg" : "") : "";
  const badge = (r) => r ? `<span class="badge"><span class="dot" style="background:${RATING_COLOR[r]}"></span>${RATING_ICON[r]} ${esc(r)}</span>` : "";
  const fileId = (id) => id.replace(":", "_");
  // ---------------------------------------------------------------- value method: the visitor's choice, kept in this browser
  const VM_KEY = "valueMethod";
  const vmode = () => { try { return localStorage.getItem(VM_KEY) === "growth" ? "growth" : "cautious"; } catch (e) { return "cautious"; } };
  const growthOn = () => vmode() === "growth";
  // a stock file seen through the chosen method: the rest of the site keeps reading r.scorecard and r.fair_value
  function viewStock(r) {
    r = window.METRICS.honest(r);                 // no company value where the number of shares behind it can't be trusted
    if (!r || !growthOn() || !r.scorecard_growth) return r;
    return Object.assign({}, r, { scorecard: r.scorecard_growth, fair_value: r.fair_value_growth || r.fair_value,
      scorecard_cautious: r.scorecard, fair_value_cautious: r.fair_value, value_method: "growth" });
  }
  const viewRow = (x) => growthOn() && x.rt2 ? Object.assign({}, x, { sc: x.sc2, rt: x.rt2, up: x.up2 }) : x;
  function valueSwitch(available) {
    const m = available ? vmode() : "cautious";
    return `<div class="vmode"><b>${L("Valuation method:", "Value method:")}</b> <span class="seg">
        <button type="button" data-vm="cautious" aria-pressed="${m === "cautious"}" class="${m === "cautious" ? "on" : ""}">Cautious</button><button type="button" data-vm="growth" aria-pressed="${m === "growth"}" class="${m === "growth" ? "on" : ""}" ${available ? "" : "disabled"}>Growth-friendly</button></span>
        ${available ? "" : `<span class="muted">${L("Growth-friendly becomes available after the next nightly update.", "Growth-friendly appears after the next nightly update.")}</span>`}
        <details class="vm-help"><summary>${L("How the two methods differ", "What's the difference?")}</summary>
          ${L.p("<b>Cautious</b> (default): values a company on its after-tax operating profit (NOPAT; a peak year counts only half), with growth fading every year toward about 3%, reinvestment tied to growth, and half of the excess return over the cost of capital retained in the long run. Suitable for most companies, but tends to undervalue exceptional fast growers.",
            "<b>Cautious</b> (the default): values a company on its operating profit after tax (a peak year counts only half), with growth slowing every year toward about 3%, reinvesting what that growth needs, and keeping half of its edge over the cost of capital (what its money costs a year) in the long run. It suits most companies but tends to undervalue exceptional fast growers.")}
          ${L.p("<b>Growth-friendly</b>: starts from the latest year's after-tax operating profit, extrapolates recent revenue growth (capped at 25% a year) for 5 years before it fades, retains three quarters of the excess return, uses a lower discount rate (crash years overstate risk) and next year's earnings. Closer to analysts' estimates for fast growers, but too generous when a boom ends, for example semiconductor or commodity companies at a cycle peak.",
            "<b>Growth-friendly</b>: starts from the latest year's operating profit after tax, keeps the recent sales growth (up to 25% a year) for 5 years before it slows, lets the company keep three quarters of its edge, uses a calmer discount rate (crash years make shares look riskier) and next year's profits. Closer to analysts' values for fast growers, but too generous when a boom ends, for example chip or commodity companies at a peak.")}
          ${L.p("Only the valuation part of the score changes (up to 10 of the 100 points); risk, trend and the forecast are unaffected. Values are compared with the market's typical gap under the same method, so some ratings rise and some fall. The choice applies site-wide and is stored in this browser.",
            "Only the value part of the score changes (up to 10 of the 100 points); risk, trend and the forecast stay the same. Values are compared with the market's typical gap under the same method, so some ratings go up and some go down. Your choice applies to every page and is remembered in this browser.")}
        </details></div>`;
  }
  function bindValueSwitch(root) {
    (root || document).querySelectorAll("[data-vm]").forEach((b) => b.onclick = () => {
      if (b.dataset.vm === vmode()) return;
      try { localStorage.setItem(VM_KEY, b.dataset.vm); } catch (e) { /* private browsing: this page only */ }
      redraw();
    });
  }
  window.SITE = { painted: () => painted(), esc, isNum, pct, num, money, cls, badge, ago: C.ago, vmode, growthOn, viewStock, valueSwitch, bindValueSwitch, openPart, need: (...n) => need(...n),
                  meta: () => state.meta || {}, row: (id) => state.byId().get(id) };   // shared with the other page scripts
  const T = (k, pro, plain) => window.PLAIN.term(k, pro, plain);
  // ------------------------------------------------------------------ data and scripts
  async function getJSON(path) {
    // index.html has already asked for the first page's data; every later call asks again
    const E = window.EARLY || {}, early = E["data/" + path]; delete E["data/" + path];
    const r = await (early || fetch("data/" + path, { cache: "no-cache" }));
    if (!r.ok) throw Object.assign(new Error(path + " " + r.status), { status: r.status });
    return r.json();
  }
  async function loadIndex() {
    if (!state.indexRaw) {
      state.indexAsked = state.indexAsked || Promise.all([getJSON("index.json"), getJSON("meta.json")]);
      try { [state.indexRaw, state.meta] = await state.indexAsked; window.PAGECORE.updated = (state.meta || {}).generated_utc || null; } finally { state.indexAsked = null; }
    }
    if (state.indexMode !== vmode()) { state.index = state.indexRaw.map(viewRow); state.indexMode = vmode(); }
  }
  async function loadMarket(m) {
    if (!state.markets[m]) { try { state.markets[m] = await getJSON("markets/" + m + ".json"); } catch (e) { state.markets[m] = null; } }
    return state.markets[m];
  }
  // scripts that only some pages use are fetched when such a page is opened; index.html has the ones every page needs
  const PARTS = {
    lists: ["newsmath.js", "movepace.js", "quickgrade.js", "livescore.js"],
    news: ["simple.js", "experts.js"],
    stories: ["simple.js", "newsmath.js", "movepace.js", "quickgrade.js", "news.js", "experts.js"],
    stock: ["simple.js", "fees.js", "indicators.js", "newsmath.js", "movepace.js", "quickgrade.js", "livescore.js", "newsbox.js", "tomorrow.js", "nextclose.js", "pacebox.js", "quicktrade.js", "brief.js", "vendor/lightweight-charts.standalone.production.js", "chart.js"],
    trade: ["simple.js", "fees.js", "simcore.js", "sellcore.js", "sim.js", "sell.js", "invest.js"],
    year: ["simple.js", "fees.js", "invest.js"],
    board: ["scoreboard.js"],
    company: ["simple.js", "experts.js", "pro.js"],
    score: ["simple.js", "equations.js", "school.js"],
    math: ["simple.js", "newsmath.js", "movepace.js", "quickgrade.js", "equations.js", "school.js"],
    quick: ["newsmath.js", "movepace.js", "quickgrade.js", "livescore.js", "fees.js", "tomorrow.js", "nextclose.js", "pacebox.js", "quicktrade.js", "quick.js"],
    learn: ["simple.js", "pro.js"],
  };
  const got = {};
  const script = (f) => got[f] || (got[f] = new Promise((ok, no) => {
    const s = document.createElement("script");
    s.src = f; s.async = false;                             // in this order, each needs the ones before it
    s.onload = ok; s.onerror = () => { delete got[f]; s.remove(); no(new Error(f)); };
    document.head.appendChild(s);
  }));
  const need = (...names) => Promise.all([...new Set(names.flatMap((n) => PARTS[n]))].map(script));

  // ------------------------------------------------------------------ search
  const q = document.getElementById("q"), sug = document.getElementById("suggest");
  if (window.matchMedia && matchMedia("(max-width: 640px)").matches) for (const k of ["placeholder", "data-lp-placeholder", "data-ln-placeholder"]) q.setAttribute(k, "Search");     // the long hint doesn't fit a phone's bar
  let active = -1, matches = [], other = null, guess = false, asked = 0;     // guess: nothing was found, the matches only look like it
  const TRY = L("Try a ticker (AAPL, 0700) or part of a company name (Tencent).", "Try a code (AAPL, 0700) or part of a name (Tencent).");
  // other names of the companies (Google, 騰訊): 15 kB, asked for at the first key press. Without them the search knows codes and official names
  let names = null, namesAsked = null;
  const loadNames = () => namesAsked || (namesAsked = getJSON("names.json").then((d) => { names = d; }, (e) => { if (!e.status) namesAsked = null; }));
  // a code that is not covered, of a company whose other listing is: other = { code, row }
  const otherListing = (t) => (t.row.m === "US" ? L(`${esc(t.code)} (Hong Kong) is not covered. ${esc(t.row.s)} is the same company's US listing, quoted in US dollars.`, `We don't cover ${esc(t.code)} in Hong Kong. ${esc(t.row.s)} is the US listing of the same company, with its price in US dollars.`)
    : L(`${esc(t.code)} (US) is not covered. ${esc(t.row.s)} is the same company's Hong Kong listing, quoted in Hong Kong dollars.`, `We don't cover ${esc(t.code)} in the US. ${esc(t.row.s)} is the Hong Kong listing of the same company, with its price in Hong Kong dollars.`));
  function renderSuggest() {
    const text = q.value.trim(), empty = !matches.length && text;
    sug.innerHTML = (other ? `<p class="small">${otherListing(other)}</p>` : guess ? `<p class="small">${L(`“${esc(text)}” is not covered by this site. Did you mean:`, `We don't have “${esc(text)}” on this site. Did you mean:`)}</p>` : "") + matches.map((x, i) => `<a role="option" id="sg${i}" aria-selected="${i === active}" class="${i === active ? "active" : ""}" href="${C.stockHref(x.id)}">
      <span class="sg-n"><b>${esc(x.s)}</b>${x.t === "ETF" ? ' <span class="tag">ETF</span>' : ""} ${esc(x.n)}</span><span class="muted small">${esc(x.m)} · ${esc(x.rt)}</span></a>`).join("")
      + (empty ? `<p class="small"><b>${L(`“${esc(text)}” is not covered by this site.`, `We don't have “${esc(text)}” on this site.`)}</b> ${TRY}</p>` : "");
    const open = !!(matches.length || empty);
    sug.style.display = open ? "block" : "none";
    q.setAttribute("aria-expanded", open ? "true" : "false");
    if (active >= 0) { q.setAttribute("aria-activedescendant", "sg" + active); document.getElementById("sg" + active).scrollIntoView({ block: "nearest" }); } else q.removeAttribute("aria-activedescendant");
  }
  const closeSuggest = () => { asked++; sug.style.display = "none"; active = -1; q.setAttribute("aria-expanded", "false"); q.removeAttribute("aria-activedescendant"); };
  function look() {
    other = C.twin(state.index, q.value, names); matches = C.search(state.index, q.value, 12, names);
    guess = !matches.length && !other;
    if (guess) { matches = q.value.trim().length > 2 ? C.near(state.index, q.value, 5, names) : []; guess = !!matches.length; }
    if (other) matches = [other.row].concat(matches.filter((x) => x !== other.row));
    active = -1; renderSuggest();
  }
  // whole: wait for the other names too (Enter needs the final answer)
  async function lookup(whole) {
    const me = ++asked;
    try { await Promise.all([loadIndex(), whole === true ? loadNames() : 0]); } catch (e) { sug.innerHTML = `<p class="small">${L("The list of securities could not be loaded. Check the connection and try again.", "The list could not be loaded. Check your internet connection and try again.")}</p>`; sug.style.display = "block"; return false; }
    if (me !== asked) return false;
    look();
    if (!names) loadNames().then(() => { if (names && me === asked && active < 0) look(); });
    return true;
  }
  q.addEventListener("input", lookup);
  q.addEventListener("focus", () => { if (q.value.trim()) lookup(); });
  q.addEventListener("keydown", async (e) => {
    if (e.isComposing) return;                              // still choosing a Chinese character
    if (e.key === "ArrowDown") { active = Math.min(active + 1, matches.length - 1); renderSuggest(); e.preventDefault(); }
    else if (e.key === "ArrowUp") { active = Math.max(active - 1, 0); renderSuggest(); e.preventDefault(); }
    else if (e.key === "Escape") closeSuggest();
    else if (e.key === "Enter" && q.value.trim()) {
      if (active >= 0 && matches[active]) { go(matches[active].id); return; }
      if (!await lookup(true)) return;
      const t = q.value.trim();
      if (matches.length && !other && !guess) go(matches[0].id); else { endSearch(); location.hash = "#/stock/" + encodeURIComponent(t); }       // the page of a code that is not covered names the other listing
    }
  });
  // a result was chosen; the page may be open already, so the address does not always change
  function endSearch() { closeSuggest(); q.value = ""; q.blur(); }
  sug.addEventListener("click", (e) => { const a = e.target.closest("a"); if (!a || e.ctrlKey || e.metaKey || e.shiftKey) return; endSearch(); if (a.getAttribute("href") === location.hash) window.scrollTo(0, 0); });
  document.addEventListener("click", (e) => { if (!e.target.closest(".search")) closeSuggest(); });
  function go(id) { endSearch(); const to = C.stockHref(id); if (location.hash === to) window.scrollTo(0, 0); else location.hash = to; }
  // an address or a search text that is no security of this site: what looks like it, and examples
  async function notFound(box, text, stop) {
    await loadNames();                                      // resolves in any case
    if (stop && stop()) return;
    const t = C.twin(state.index, text, names), found = t ? [] : C.search(state.index, text, 5, names), xs = t ? [t.row] : found.length ? found : C.near(state.index, text, 5, names);
    box.innerHTML = `<div class="card"><h1>${L("Not covered", "Not on this site yet")}</h1>
      ${t ? `<p>${otherListing(t)}</p>` : L.p(`“${esc(text)}” is not in the coverage universe. ${TRY}`, `We don't cover “${esc(text)}” yet. The site adds more shares over time. ${TRY}`)}
      ${t ? "<div data-list></div>" : xs.length ? `<p><b>${L("Similar names or tickers:", "Did you mean one of these?")}</b></p><div data-list></div>` : ""}
      <p class="btns"><button type="button" class="btn primary" data-search>${L("Search again", "Search again")}</button> <a class="btn" href="#/">${L("All rankings", "See the whole list")}</a></p></div>`;
    if (xs.length) drawList(box.querySelector("[data-list]"), xs, { short: true });
  }
  // an address that is no page of this site
  function noPage(box) {
    box.innerHTML = `<div class="card"><h1>Page not found</h1>
      ${L.p("There is no page at this address. The link may be outdated or mistyped.", "There is no page at this address. The link may be old, or it has a typing mistake.")}
      <p class="btns"><a class="btn primary" href="#/">${L("Go to the rankings (home)", "Go to the home page")}</a> <button type="button" class="btn" data-search>${L("Search a security", "Search a share or fund")}</button></p></div>`;
  }
  // something could not be loaded: say so without file names, and offer to try again
  function failed(box, again) {
    box.innerHTML = `<div class="card"><h1>${L("This page could not be loaded", "This page could not be loaded")}</h1>
      ${L.p("Its data did not arrive. Check the internet connection and try again. If the site has just been updated, wait a minute first.", "Its numbers did not arrive. Check your internet connection, then try again. If that doesn't help, wait a minute: the site may be updating.")}
      <p class="small muted">${C.lastUpdate()}</p>
      <p><button type="button" class="btn primary" data-retry>${L("Try again", "Try again")}</button></p></div>`;
    box.querySelector("[data-retry]").onclick = again;
  }

  // ------------------------------------------------------------------ the live feed, and what must be said about it
  // LIVE.health(market): are the live files there, is the market trading, is the last reading too old? (a stand-in for an older live.js)
  async function health(m, fresh) {
    const LV = window.LIVE;
    if (LV.health) return LV.health(m, undefined, fresh);
    const open = LV.session(m).name === "regular", d = await LV.quotes(m);
    return { open, missing: !d, readAt: "", stale: open && !d, note: null };
  }
  const two = (p, f) => L((f || esc)(p[0]), (f || esc)(p[1]));
  const warnHTML = (p) => `<p class="warnline"><span aria-hidden="true">⚠</span> ${two(p)}</p>`;
  const arrow = (x) => (x > 0 ? "▲ " : x < 0 ? "▼ " : "");
  const upDown = (x) => (isNum(x) ? (x > 0 ? "up" : x < 0 ? "dn" : "") : "");
  // no arrow and no color at a change that prints as 0.00%
  const change = (x, d) => { const n = d === undefined ? 2 : d, y = isNum(x) ? +(x * 100).toFixed(n) : null; return y === null ? "" : `<span class="${upDown(y)}">${arrow(y)}${pct(y === 0 ? 0 : x, n, true)}</span>`; };
  // both markets in one line each: open or closed, when the prices were checked, and a warning when they are not today's
  async function marketLines(el, fresh) {
    const LV = window.LIVE, st = await LV.status(fresh), hs = await Promise.all(["HK", "US"].map((m) => health(m, fresh === "kept" ? fresh : false)));
    if (!document.body.contains(el)) return;
    const ms = (st && st.markets) || {}, pd = (state.meta || {}).price_dates || {};
    const html = ["HK", "US"].map((m, i) => {
      const h = hs[i], warn = C.marketWarning(h, pd[m] || "–"), u = ms[m] && ms[m].updated;
      return `<div><span class="live-dot ${h.open && !warn ? "on" : ""}"></span>${LV.marketLineHTML(m, ms[m])}${u && h.open && !warn ? ` ${L(`Quotes refreshed ${C.ago(u)}.`, `Prices checked ${C.ago(u)}.`)}` : ""}${warn ? warnHTML(warn) : ""}${h.note && !warn ? `<div class="muted">${two(h.note)}</div>` : ""}</div>`;
    }).join("");
    fill(el, () => { el.innerHTML = html; el.style.minHeight = "44px"; });
  }

  // ------------------------------------------------------------------ lists of securities (Home, Watchlist, similar names)
  const lvTag = (x) => (x.li ? ` <span class="tag warn"${L.attr("title", "Leveraged or inverse fund (daily reset)", "A fund that multiplies or reverses the index's moves and starts again every day")}>${isNum(x.lv) ? x.lv + "×" : "L/I"}</span>` : "");
  const subLine = (x) => esc(x.m) + " · " + (x.t === "ETF" ? esc(String(x.sec || "ETF").replace(/^ETF: ?/, "ETF · ")) : esc(x.sec || "–"));
  // the price of a row: the newest one, and the change of its trading day; an old price is marked as such
  function priceCell(x) {
    const by = state.live[x.m], qq = by && by.q && by.q[x.id], p = C.rowPrice({ m: x.m, p: x.p, pc: x.pc, pd: x.pd || ((state.meta || {}).price_dates || {})[x.m] || "" }, qq, by && by.h, window.LIVE ? window.LIVE.session(x.m) : null);
    const T1 = { live: ["Live quote, delayed", "The latest price, a little late"], lunch: ["Last trade before the lunch break", "The last price before the lunch break"], prov: ["Close, provisional", "The closing price, not final yet"], close: ["Official close", "The official closing price"], last: ["Last good price", "The last good price"], pre: ["Pre-market quote", "A price from before the opening"], post: ["After-hours quote", "A price from after the closing"] }[p.kind];
    const ex = p.extra ? [`; ${p.extra.kind === "pre" ? "pre-market" : "after hours"}: ${lp(x, p.extra.price)} (${pct(p.extra.ch, 1, true)}) at ${p.extra.at}`, `; ${p.extra.kind === "pre" ? "before the opening" : "after the closing"}: ${lp(x, p.extra.price)} (${pct(p.extra.ch, 1, true)}), from ${p.extra.at}`] : ["", ""];
    const when = p.clock ? [` at ${p.clock}`, `, from ${p.clock}`] : [x.pd ? ` of ${L.days(x.pd)}` : "", x.pd ? ` of ${L.days(x.pd)}` : ""];
    // no change to show: the price is a closing price; which day's is said instead
    const day = x.pd && isNum(x.p) ? L.date(x.pd) : "", old = x.idle && p.kind === "close" ? C.lastTrade(x.idle) : "";
    return `<span${L.attr("title", T1[0] + when[0] + ex[0] + (old && `; ${old}`), T1[1] + when[1] + ex[1] + (old && `; ${old}`))}><span class="r-px">${p.kind === "last" ? "⚠ " : ""}${lp(x, p.price)}</span><span class="small r-ch">${old ? old : C.thin(x) && !p.ch ? "no change" : change(p.ch) || (day ? `close, ${day}` : "–")}</span></span>`;
  }
  // a price that stands still because nobody trades says nothing about the risk or the chances: a warning takes the place of those numbers
  const THIN = ["Fewer than half of the last 60 trading days had any trade. The price stands still because nobody trades, not because the security is safe; volatility and probabilities can't be estimated from it.",
    "On most of the last 60 trading days nobody bought or sold it. Its price stands still for that reason, not because it is safe, so its usual move and its chances are unknown."];
  const thinTag = (x) => (C.thin(x) ? `<div><span class="tag warn"${L.attr("title", THIN[0], THIN[1])}>${L("Low liquidity", "Hardly traded")}</span></div>` : "");
  const moreButton = () => `<button type="button" class="btn phone-only${state.more ? " on" : ""}" data-more aria-pressed="${!!state.more}">${L("More numbers", "More numbers")}</button>`;
  /* rows of securities, the same everywhere: name and market, price and today's change, score and rating, star. On a phone each
     row is two lines; "More numbers" adds the other four. short: only the numbers every row has (small lists) */
  function listHTML(rows, o) {
    const num2 = (cl, a, b, v) => `<td class="num r-x"><span class="ml">${L(a, b)}</span><span class="${cl}">${v}</span></td>`;
    return `<table class="rows${o.short ? " short" : ""}${state.more ? " more" : ""}"><thead><tr><th>${L("Security", "Name")}</th><th class="num">${o.short ? "Price" : L("Price, day change", "Price, change that day")}</th><th class="num">${o.short ? "Score" : L("Score (0–100)", "Score (out of 100)")}</th><th>Rating</th>${o.short ? "" : `
        <th class="num r-x">${L("1-day volatility (1σ)", "Typical 1-day move")}</th><th class="num r-x">${L("Expected 1-week return, net of costs", "1-week average result (after costs)")}</th><th class="num r-x">${L("Expected 1-year return", "1-year average result")}</th><th class="num r-x">${L("P(price up, 1 year)", "Chance the price is higher in 1 year")}</th>`}<th><span class="sr">Watchlist</span></th></tr></thead>
      <tbody>${rows.map((x) => `<tr class="click" data-id="${esc(x.id)}"><td class="r-n"><a href="${C.stockHref(x.id)}"><b>${esc(x.s)}</b> ${esc(x.n)}</a>${lvTag(x)}<div class="muted small r-sub">${subLine(x)}</div>${thinTag(x)}</td>
        <td class="num r-p" data-lp="${esc(x.id)}">${priceCell(x)}</td><td class="num r-s"><b>${num(x.sc, 0)}</b></td><td class="r-r">${badge(x.rt)}</td>${o.short ? "" :
        num2("", "Volatility, 1 day", "Typical 1-day move", C.thin(x) ? "unknown" : isNum(x.s1) ? "±" + pct(x.s1, 1) : "–") + num2(C.thin(x) ? "" : cls(x.w1), "1 week, net", "1 week, average", C.thin(x) ? "unknown" : pct(x.w1, 2, true)) + num2(C.thin(x) ? "" : cls(x.er), "1 year, with dividends", "1 year, average with dividends", C.thin(x) ? "unknown" : pct(x.er, 1, true)) + num2("", "P(price up), 1 year", "Chance: price up in 1 year", C.thin(x) ? "unknown" : pct(x.pu, 0))}
        <td class="r-w">${window.WATCH.button(x.id, x.n || x.s)}</td></tr>`).join("")}</tbody></table>`;
  }
  document.addEventListener("click", (e) => {
    if (!e.target.closest || !e.target.closest("[data-more]")) return;
    state.more = !state.more; keepList();
    document.querySelectorAll("[data-more]").forEach((b) => { b.setAttribute("aria-pressed", state.more); b.classList.toggle("on", state.more); });
    document.querySelectorAll("table.rows:not(.short)").forEach((t) => t.classList.toggle("more", state.more));
  });
  function drawList(el, rows, o) { el.innerHTML = listHTML(rows, o || {}); liveRows(); }
  // the live prices of every list on the page; kept up to date while a list is open
  let rowWatch = null;
  // after the next picture on the screen (at once when the page is in the background, where nothing is painted)
  const painted = () => new Promise((ok) => { if (document.hidden) ok(); else requestAnimationFrame(() => setTimeout(ok, 0)); });
  let reading = null, readAt = 0;
  // writing out the times of some 1,000 prices keeps a slow phone busy for seconds: the page is painted first, each market gets its own
  // turn, and all lists of a page (and the next filter) share one reading for a minute; new live files are read as soon as they are there
  function readRows(fresh) {
    if (reading && !fresh && Date.now() - readAt < 60000) return reading;
    readAt = Date.now();
    reading = (async () => {
      const LV = window.LIVE, ms = ["US", "HK"], qs = [];
      for (const m of ms) { await painted(); qs.push(await LV.quotes(m, fresh)); }
      const hs = await Promise.all(ms.map((m) => health(m, fresh === "kept" ? fresh : false)));
      ms.forEach((m, i) => { state.live[m] = { q: qs[i] && qs[i].q, h: hs[i], mood: mood(m, hs[i]) }; });
    })();
    reading.catch(() => { reading = null; });
    return reading;
  }
  async function liveRows(fresh) {
    const LV = window.LIVE;
    if (!LV) return;
    if (!rowWatch) {
      const off = [LV.watch(() => { if (document.querySelector("[data-lp]")) liveRows(true); else rowWatch(); }), LV.beat ? LV.beat(judge) : () => {}];
      rowWatch = () => { off.forEach((f) => f()); rowWatch = null; };
    }
    await readRows(fresh);
    const idx = state.byId();
    document.querySelectorAll("[data-lp]").forEach((td) => { const x = idx.get(td.dataset.lp); if (x) td.innerHTML = priceCell(x); });
    const strip = document.getElementById("live-strip");
    if (strip) marketLines(strip, fresh);
  }
  // once a minute, without a request: the lines on the markets by the clock, and the rows when a market's prices have become old, or it has
  // opened or closed (writing out 1,000 rows every minute would keep a slow phone busy)
  const mood = (m, h) => [h.open, h.stale, h.missing, window.LIVE.session(m).name].join();
  async function judge() {
    if (!document.querySelector("[data-lp]")) { if (rowWatch) rowWatch(); return; }
    const ms = Object.keys(state.live), hs = await Promise.all(ms.map((m) => health(m, "kept"))), strip = document.getElementById("live-strip");
    if (ms.some((m, i) => state.live[m].mood !== mood(m, hs[i]))) return liveRows("kept");
    if (strip) marketLines(strip, "kept");
  }
  // what the reader looks at stays where it is on the screen, although something above it changes. find(): that thing, before and after
  function still(find, change) {
    const a = find(), y = a ? a.getBoundingClientRect().top : 0;
    change();
    const b = a && find(), d = b ? b.getBoundingClientRect().top - y : 0;
    if (Math.abs(d) < 0.5) return;
    window.scrollBy(0, d);
    if (held !== null) held += d;
  }
  // a block of the page gets its content: when it stands above what the reader sees, what they see stays in place
  function fill(el, change) {
    const a = el.getBoundingClientRect().top < barHeight() ? document.elementFromPoint(window.innerWidth / 2, barHeight() + 140) : null;
    still(() => (a && a !== app && app.contains(a) ? a : null), () => { change(); el.dataset.full = "1"; });
  }
  // the blocks of the front page that are filled later keep the height of the last visit until then, so that Back and a reload find the same place
  const LATER = ["live-strip", "top-quick", "experts-home"], heights = tabStore("heights");
  const room = (id, h) => `style="min-height:${heights[id] && heights[id][0] === window.innerWidth ? heights[id][1] : h}px"`;
  function measure() { LATER.forEach((id) => { const el = document.getElementById(id); if (el && el.dataset.full) heights[id] = [window.innerWidth, el.offsetHeight]; }); keepTab("heights", heights); }
  document.addEventListener("click", (e) => {                // the whole row opens the page; the name in it is a real link
    const tr = e.target.closest && e.target.closest("tr[data-id]");
    if (!tr || e.target.closest("a, button, summary, input, select, label") || String(window.getSelection ? window.getSelection() : "")) return;
    go(tr.dataset.id);
  });

  // ------------------------------------------------------------------ home: the state of the markets, the reader's list, the best few, all of them
  const SORTS = {      // [Pro, Plain], order
    sc: [["Score (high to low)", "Score (best first)"], (x) => -(x.sc || 0)],
    w1: [["1-week expected return after costs", "1-week average result after costs (best first)"], (x) => -(isNum(x.w1) ? x.w1 : -9)],
    calm: [["Lowest 1-day volatility", "Calmest next day (smallest typical move)"], (x) => isNum(x.s1) && !C.thin(x) ? x.s1 : 9],
    wild: [["Highest 1-day volatility", "Biggest next-day moves"], (x) => -(isNum(x.s1) ? x.s1 : 0)],
    er: [["1-year expected return", "1-year average result (best first)"], (x) => -(isNum(x.er) ? x.er : -9)],
  };
  const PAGE_ROWS = 50;
  const seen = (k) => { try { return localStorage.getItem(k) === "1"; } catch (e) { return false; } };
  async function homePage(box) {
    await loadIndex();
    // the best five, without funds that use borrowed money and without what nobody trades
    const best = () => listHTML(state.index.filter((x) => !x.li && !C.thin(x)).sort((a, b) => (b.sc || 0) - (a.sc || 0)).slice(0, 5), { short: true });
    box.innerHTML = `
      <h1>${L("Stocks and ETFs, scored", "Stocks and funds, best first")}</h1>
      <div id="live-strip" class="small muted" ${room("live-strip", 44)}></div>
      ${seen("introClosed") ? "" : `<div class="card plain intro"><p><b>${L("New here?", "New here?")}</b> ${L(`Read the <a href=\"#/learn\">Beginner's guide</a> (${window.PLAIN.MINUTES.guide} minutes), or search a ticker above.`, `Start with the <a href=\"#/learn\">Beginner's guide</a> (${window.PLAIN.MINUTES.guide} minutes).`)}</p><button type="button" class="close" data-close-intro aria-label="Close this message">✕</button></div>`}
      <div class="card" id="home-watch"></div>
      <div class="grid g2">
        <div class="card"><h2>${L("Highest scores, 1-year horizon", "Best 5 scores for the next year")}</h2><div id="top-year">${best()}</div></div>
        <div class="card"><h2>${L("Highest quick-trade scores, up to 5 trading days", "Best 5 scores for a quick trade (up to a week)")}</h2><div id="top-quick" ${room("top-quick", 320)}></div></div>
      </div>
      <p><a class="btn primary big" href="#/invest">${L("Invest my money: build a portfolio for your amount", "Invest my money: get a plan for your amount")}</a></p>
      <p class="notice small">${L("Model estimates from public data: probabilities, not guarantees, and not investment advice. <a href=\"#/method\">Methodology</a>.", "These are computer estimates from public data: odds, not promises, and not advice on what to buy. <a href=\"#/method\">How it works</a>.")}</p>
      <div id="experts-home" ${room("experts-home", 120)}></div>
      <div class="card" id="all">
        <h2>${L("Rankings", "Every share and fund, in order")}</h2>
        <div id="all-list"></div>
      </div>`;
    const close = box.querySelector("[data-close-intro]");
    if (close) close.onclick = () => { try { localStorage.setItem("introClosed", "1"); } catch (e) { /* private browsing */ } close.parentElement.remove(); };
    drawAll(box);
    const watched = homeWatch(box);
    liveRows();
    // another value method: only the scores are written again, and the switch stays under the finger
    let calls = null;                                       // draws the experts' card: it shows this site's scores too
    again = async () => {
      await loadIndex();
      if (!document.body.contains(box)) return;
      if (calls) calls();
      still(() => box.querySelector("#all-list [data-vm]"), () => { box.querySelector("#top-year").innerHTML = best(); watched(true); drawAll(box); });
      liveRows();
      const b = box.querySelector(`#all-list [data-vm="${vmode()}"]`);
      if (b) b.focus({ preventScroll: true });
    };
    // the two blocks that need more files come after the rest is on the screen
    const later = (el, f) => { const io = new IntersectionObserver((es) => { if (es.some((e) => e.isIntersecting)) { io.disconnect(); f(el); } }, { rootMargin: "300px" }); io.observe(el); };
    later(box.querySelector("#top-quick"), topQuick);
    later(box.querySelector("#experts-home"), calls = async (el = box.querySelector("#experts-home")) => { const d = document.createElement("div"); try { await need("news"); await window.EXPERTS.homeCard(d); } catch (e) { /* only an extra */ } fill(el, () => { el.replaceChildren(...d.childNodes); el.style.minHeight = ""; }); });
  }
  function homeWatch(box) {
    let drawn = null;                                       // the list as it was drawn. A star taken away leaves its row, so the next row does not slide under the finger
    const show = (all) => {
      const el = box.querySelector("#home-watch");
      if (!el || !document.body.contains(el)) { document.removeEventListener("watch:change", show); return; }
      const idx = state.byId(), xs = window.WATCH.list().map((id) => idx.get(id)).filter(Boolean), link = el.querySelector("[data-all]"), text = L(`All ${xs.length}`, `See all ${xs.length}`);
      if (all !== true && drawn && drawn.length && xs.every((x) => drawn.includes(x.id))) { if (link) link.innerHTML = text; return; }
      drawn = xs.map((x) => x.id);
      el.classList.toggle("hint", !xs.length);
      el.innerHTML = xs.length ? `<h2>${L("Watchlist", "Your Watchlist")}</h2><div data-list></div>${xs.length > 5 ? `<p><a class="btn" href="#/watch" data-all>${text}</a></p>` : ""}`
        : `<p class="small"><span aria-hidden="true">☆</span> ${L("Select the star next to a security to keep it here.", "Tap the star next to any share to keep it here.")}</p>`;
      if (xs.length) drawList(el.querySelector("[data-list]"), xs.slice(0, 5), { short: true });
    };
    document.addEventListener("watch:change", show);
    show();
    return show;
  }
  async function topQuick(el) {
    try {
      await need("lists");
      const LS = window.LIVESCORE, G = await LS.load(["US", "HK"]);
      if (!document.body.contains(el)) return;
      const rows = G && G.rows ? state.index.filter((x) => !x.li).map((x) => [LS.row(x.id), x]).filter(([g, x]) => g && isNum(g.g) && !C.thin(x)).sort((a, b) => C.best(b[0]) - C.best(a[0])).slice(0, 5) : [];
      if (!G || !G.rows) { el.innerHTML = C.gone("Quick-trade scores", "The quick-trade scores"); return; }
      if (!rows.length) { el.innerHTML = `<p class="muted small">${L("Quick-trade scores appear after the next update.", "The quick-trade scores appear after the next update.")}</p>`; return; }
      const html = `<table class="rows short"><thead><tr><th>${L("Security", "Name")}</th><th class="num">Price</th><th class="num">Score</th><th>Label</th><th><span class="sr">Watchlist</span></th></tr></thead><tbody>${rows.map(([g, x]) => `<tr class="click" data-id="${esc(x.id)}"><td class="r-n"><a href="${C.stockHref(x.id, "trade")}"><b>${esc(x.s)}</b> ${esc(x.n)}</a><div class="muted small r-sub">${subLine(x)}</div><div class="small r-ud">${LS.rise(x, g, G)}</div></td><td class="num r-p" data-lp="${esc(x.id)}">${priceCell(x)}</td><td class="num r-s"><b>${g.g}</b></td><td class="r-r">${LS.pill(g.v, x.m)}</td><td class="r-w">${window.WATCH.button(x.id, x.n || x.s)}</td></tr>`).join("")}</tbody></table>
        ${L.p("▲ ▼: a stock's own probability to stand 3% or more higher (▲) or lower (▼) after 5 trading days; the rest lies in between. Behind it: the range of the middle 80%. Funds show only the range.", "▲ ▼: out of 100 weeks like this one, how often the share ends 3% or more higher (▲) or 3% or more lower (▼); the rest lies in between. Behind it: how far 8 out of 10 of them move. Funds show only that range.", "small muted")}
        <p class="small"><a href="#/quick">${L("All quick trades, with target range and stop-loss", "See all quick trades, with target price and stop")}</a></p>`;
      fill(el, () => { el.innerHTML = html; el.style.minHeight = ""; });
    } catch (e) { el.innerHTML = C.gone("Quick-trade scores", "The quick-trade scores"); }
  }
  // the whole list with its filters; only this block is drawn again when a filter changes
  function drawAll(box) {
    const el = box.querySelector("#all-list");
    let rows = state.index.filter((x) => (state.market === "ALL" || x.m === state.market) && (state.rating === "ALL" || x.rt === state.rating) && (state.kind === "ALL" || (state.kind === "ETF") === (x.t === "ETF")));
    const key = (SORTS[state.sort] || SORTS.sc)[1];
    rows = rows.slice().sort((a, b) => key(a) - key(b));
    const tab = (k, v, cur, label) => `<button type="button" class="${cur === v ? "on" : ""}" aria-pressed="${cur === v}" data-f="${k}" data-v="${v}">${label}</button>`;
    const left = rows.length - state.shown;
    el.innerHTML = `
      <div class="tabs" role="group" aria-label="Market">${tab("market", "ALL", state.market, "All markets")}${tab("market", "US", state.market, "United States")}${tab("market", "HK", state.market, "Hong Kong")}</div>
      <div class="controls"><label>${L("Sort by", "Put in order of")}<select id="sort">${Object.entries(SORTS).map(([k, v]) => L.opt(k, v[0][0], v[0][1], k === state.sort)).join("")}</select></label>
        ${moreButton()}</div>
      <details class="filters"${state.filters ? " open" : ""}><summary>${L("Filters and valuation method", "More choices: funds, ratings, value method")}</summary>
        <div class="tabs" role="group" aria-label="Stocks or ETFs">${tab("kind", "ALL", state.kind, "Stocks and ETFs")}${tab("kind", "S", state.kind, "Stocks")}${tab("kind", "ETF", state.kind, "ETFs")}</div>
        <div class="tabs" role="group" aria-label="Rating">${["ALL", "Strong Buy", "Buy", "Hold", "Reduce", "Avoid"].map((k) => tab("rating", k, state.rating, k === "ALL" ? "All ratings" : k)).join("")}</div>
        ${valueSwitch(!!(state.indexRaw[0] || {}).rt2)}</details>
      <p class="small muted" aria-live="polite">${L(`${rows.length.toLocaleString()} securities.`, `${rows.length.toLocaleString()} shares and funds.`)}</p>
      ${rows.length ? listHTML(rows.slice(0, state.shown), {}) : `<p class="muted">${L("No security matches these filters.", "Nothing matches these choices.")}</p>`}
      ${left > 0 ? `<p><button type="button" class="btn" data-next>${L(`Show ${Math.min(PAGE_ROWS, left)} more (${left.toLocaleString()} remaining)`, `Show ${Math.min(PAGE_ROWS, left)} more (${left.toLocaleString()} left)`)}</button></p>` : ""}
      <details class="small"><summary>${L("Column definitions", "What the columns mean")}</summary>
        ${L.p("Ranked on the 1-year model. For holding periods of up to 5 trading days, see <a href=\"#/quick\">Quick trades</a>: every security ranked by one score, with its set-up, target range, probability and stop-loss.", "These rank by the next year. Trading for up to a week (5 trading days) instead? See <a href=\"#/quick\">Quick trades</a>: every stock and fund, best moment first, with how far it could rise, how likely that is, and when to sell to limit a loss.")}
        ${L.p("Price: latest live quote with the day's change when the market has traded since the last full update, otherwise the last close and its change on the day before. 1-day volatility is one standard deviation: about two days in three move less than this. The orange tag marks leveraged or inverse ETFs. The expected 1-year return includes dividends and is a mean, pulled up by a few very good outcomes; the probability counts the price alone. So a security can show a positive mean and a probability below 50%.",
          "Price: the latest price from the live feed when the market has traded since the last full update, otherwise the last closing price; below it, how much it changed that day. A typical 1-day move is what about 2 days in 3 stay within. The orange tag marks funds that use borrowed money or bet on falls (leveraged or inverse ETFs). The 1-year average counts dividends, and a few very good outcomes pull it up; the chance counts the price alone. That is why a stock can have a good average and still a chance below 50%: in the most likely case its price is a little lower, and you get the dividends.")}</details>`;
    el.querySelectorAll("[data-f]").forEach((b) => b.onclick = () => { state[b.dataset.f] = b.dataset.v; state.shown = PAGE_ROWS; drawAll(box); liveRows(); el.querySelector(`[data-f="${b.dataset.f}"][data-v="${b.dataset.v}"]`).focus({ preventScroll: true }); });
    el.querySelector("#sort").onchange = (e) => { state.sort = e.target.value; state.shown = PAGE_ROWS; drawAll(box); liveRows(); el.querySelector("#sort").focus({ preventScroll: true }); };
    el.querySelector(".filters").ontoggle = (e) => { state.filters = e.target.open; keepList(); };
    keepList();
    const next = el.querySelector("[data-next]");
    if (next) next.onclick = () => { const n = state.shown; state.shown += PAGE_ROWS; drawAll(box); liveRows(); const a = el.querySelectorAll("tbody tr")[n]; if (a) a.querySelector("a").focus({ preventScroll: true }); };
    bindValueSwitch(el);
  }

  // ---------------------------------------------------------------- fan chart
  // it starts from the last official close, the price the nightly forecast knows (day: its date)
  function fanChart(el, fan, price, ccy, fmtP, day) {
    fmtP = fmtP || ((v) => num(v, 2));     // a price with the stock's own decimals
    const W = Math.round(Math.max(290, Math.min(720, el.clientWidth || 720))), slim = W < 560, H = slim ? 270 : 320, ml = slim ? 46 : 70, mr = slim ? 6 : 18, mt = 14, mb = 38;      // as wide as its place, so the letters keep their size on a phone
    const pts = [{ day: 0, q25: price, q50: price, q100: price, q250: price, q500: price, q750: price, q900: price, q950: price, q975: price }].concat(fan);
    const lo = Math.min(...pts.map((p) => p.q25), price) * 0.97, hi = Math.max(...pts.map((p) => p.q975), price) * 1.03;
    const x = (d) => ml + (d / 252) * (W - ml - mr), y = (v) => mt + (1 - (v - lo) / (hi - lo)) * (H - mt - mb);
    const area = (a, b) => pts.map((p) => `${x(p.day)},${y(p[a])}`).join(" ") + " " + pts.slice().reverse().map((p) => `${x(p.day)},${y(p[b])}`).join(" ");
    const ticks = [];
    const step = niceStep((hi - lo) / 5);
    for (let v = Math.ceil(lo / step) * step; v <= hi; v += step) ticks.push(v);
    const months = [0, 3, 6, 9, 12];
    el.innerHTML = `<div class="chart-wrap"><svg viewBox="0 0 ${W} ${H}" role="img"${L.attr("aria-label", "1-year price forecast: fan chart of the simulated distribution", "Chart of the possible prices over the next year: darker bands are more likely")}>
      ${ticks.map((v) => `<line x1="${ml}" x2="${W - mr}" y1="${y(v)}" y2="${y(v)}" stroke="var(--border)" stroke-width="1"/>
        <text x="${ml - 8}" y="${y(v) + 4}" text-anchor="end" font-size="12" fill="var(--text-secondary)">${num(v, v < 10 ? 2 : 0)}</text>`).join("")}
      ${months.map((m) => `<text x="${x(m * 21)}" y="${H - 12}" text-anchor="${m === months[months.length - 1] ? "end" : "middle"}" font-size="12" fill="var(--text-secondary)">${m === 0 ? "Last close" : L.svg("+" + m + "m", m + (slim ? " mo." : " months"))}</text>`).join("")}
      <polygon points="${area("q25", "q975")}" fill="var(--band-95)" stroke="var(--surface-1)" stroke-width="1"/>
      <polygon points="${area("q100", "q900")}" fill="var(--band-80)" stroke="var(--surface-1)" stroke-width="1"/>
      <polygon points="${area("q250", "q750")}" fill="var(--band-50)" stroke="var(--surface-1)" stroke-width="1"/>
      <line x1="${ml}" x2="${W - mr}" y1="${y(price)}" y2="${y(price)}" stroke="var(--ref-line)" stroke-width="1.5" stroke-dasharray="5 4"/>
      <polyline points="${pts.map((p) => `${x(p.day)},${y(p.q500)}`).join(" ")}" fill="none" stroke="var(--median)" stroke-width="2" stroke-linejoin="round"/>
      <text x="${W - mr}" y="${y(pts[pts.length - 1].q500) - 8}" text-anchor="end" font-size="12" fill="var(--text-primary)">${L.svg(`Median ${fmtP(pts[pts.length - 1].q500)}`, `Middle ${fmtP(pts[pts.length - 1].q500)}`)}</text>
      <line class="xh" x1="0" x2="0" y1="${mt}" y2="${H - mb}" stroke="var(--text-secondary)" stroke-width="1" style="display:none"/>
      <rect x="${ml}" y="${mt}" width="${W - ml - mr}" height="${H - mt - mb}" fill="transparent" class="hit"/>
    </svg><div class="tooltip"></div></div>
    <div class="legend"><span><i style="background:var(--median);height:3px"></i>${L("Median path", "Middle path")}</span><span><i style="background:var(--band-50)"></i>${L("50% interval", "50% range: half of the simulated futures")}</span>
      <span><i style="background:var(--band-80)"></i>${L("80% interval", "80% range: 8 out of 10 futures")}</span><span><i style="background:var(--band-95)"></i>${L("95% interval", "95% range: 19 out of 20 futures")}</span>
      <span><i style="background:none;border-top:2px dashed var(--ref-line);height:0"></i>${L("Last close", "Last closing price")}${day ? `, ${esc(day)}:` : ""} ${money(price, ccy)}</span></div>`;
    const svg = el.querySelector("svg"), tip = el.querySelector(".tooltip"), xh = el.querySelector(".xh");
    svg.addEventListener("mousemove", (ev) => {
      const r = svg.getBoundingClientRect(), sx = (ev.clientX - r.left) / r.width * W;
      let best = pts[0];
      pts.forEach((p) => { if (Math.abs(x(p.day) - sx) < Math.abs(x(best.day) - sx)) best = p; });
      xh.setAttribute("x1", x(best.day)); xh.setAttribute("x2", x(best.day)); xh.style.display = "";
      const mo = Math.round(best.day / 21);
      tip.innerHTML = `<b>${best.day === 0 ? "Last close" : L("Month " + mo, "In " + mo + " month" + (mo === 1 ? "" : "s"))}</b><br>${L("Median", "Middle")} ${money(best.q500, ccy)}
        <br>50%: ${num(best.q250)} – ${num(best.q750)}<br>80%: ${num(best.q100)} – ${num(best.q900)}<br>95%: ${num(best.q25)} – ${num(best.q975)}`;
      tip.style.display = "block";
      const px = x(best.day) / W * r.width;
      tip.style.left = Math.min(px + 12, r.width - 190) + "px"; tip.style.top = "10px";
    });
    svg.addEventListener("mouseleave", () => { tip.style.display = "none"; xh.style.display = "none"; });
  }
  function niceStep(raw) {
    const p = Math.pow(10, Math.floor(Math.log10(raw))), f = raw / p;
    return (f < 1.5 ? 1 : f < 3 ? 2 : f < 7 ? 5 : 10) * p;
  }

  // ---------------------------------------------------------------- equation value formatting
  const PCT = new Set([1, 5, 9, 16, 17, 18, 19, 20, 21, 22, 24, 27, 28, 29, 35, 36, 37, 39, 40, 41, 42, 43, 45, 46, 47, 48, 51, 55, 79, 80, 81]);
  const MONEY = new Set([6, 7, 8, 10, 25]);
  const BIG = new Set([4, 38]);
  function eqValue(n, e, ccy) {
    if (!e || e.value === undefined || e.value === null) return "–";
    const v = e.value;
    if (typeof v === "string" || typeof v === "boolean") return esc(v);
    if (n === 31) return pct(Math.exp(v) - 1, 1, true);
    if (PCT.has(n)) return pct(v, 2);
    if (MONEY.has(n)) return money(v, ccy);
    if (BIG.has(n)) return compact(v, ccy);
    return num(v, Math.abs(v) >= 100 ? 0 : 3);
  }
  // the parts of a detail that is itself a list (factor names, holding periods, the Beneish ratios): [Pro, Plain]
  const NEST = { alpha: ["α (intercept)", "unexplained return"], MKT: ["MKT (market)", "the whole market"], SMB: ["SMB (size)", "small companies"], HML: ["HML (value)", "cheap companies"],
    RMW: ["RMW (profitability)", "profitable companies"], CMA: ["CMA (investment)", "companies that invest cautiously"], WML: ["WML (momentum)", "past winners"],
    1: ["1 day", "1 day"], 3: ["3 days", "3 days"], 5: ["1 week", "1 week"],
    DSRI: ["DSRI (receivables)", "customers paying later"], GMI: ["GMI (gross margin)", "falling margins"], AQI: ["AQI (asset quality)", "doubtful assets"], SGI: ["SGI (sales growth)", "sales growth"],
    DEPI: ["DEPI (depreciation)", "slower write-downs"], SGAI: ["SGAI (overheads)", "rising running costs"], TATA: ["TATA (accruals)", "profit without cash"], LVGI: ["LVGI (leverage)", "rising debt"] };
  function detailList(d) {
    if (!d) return "";
    const nk = (k) => { const v = NEST[k]; return v ? L(esc(v[0]), esc(v[1])) : esc(k); };
    return Object.entries(d).filter(([, v]) => v !== null && v !== undefined).map(([k, v]) => {
      const val = typeof v === "number" ? (Math.abs(v) >= 1000 ? compact(v) : num(v, 4)) :
        typeof v === "boolean" ? (v ? "yes" : "no") :
        typeof v === "object" ? Object.entries(v).map(([a, b]) => `${nk(a)}: ${typeof b === "number" ? num(b, 3) : esc(b)}`).join(", ") : esc(v);
      const n = window.WORDS ? window.WORDS.key(k) : [k.replace(/_/g, " "), k.replace(/_/g, " ")];
      return `<div class="small"><span class="muted">${L(esc(n[0]), esc(n[1]))}:</span> ${val}</div>`;
    }).join("");
  }
  // ------------------------------------------------------------------ a stock's page: the header, six tabs, one block of cards per tab
  let cur = null;                 // the stock's page that is open: { id, mode, tab, r, raw, box, drawn, goTo }
  const VM = (g) => (g ? "Growth-friendly" : "Cautious");
  const longDay = (iso) => L.date(iso, { weekday: 1, year: 1 });
  // "SIC73" and the like are code numbers of the US regulator: only shown in the Pro wording
  const groupLine = (r) => { const s = r.sector || "", g = r.peer_group || ""; return L(esc([s, g && g !== s ? "peer group " + g : ""].filter(Boolean).join(" · ")), esc(s || (/^SIC/.test(g) ? "" : g))); };

  function headHTML(r, raw) {
    const sc = r.scorecard, u = sc.uncertainty ? uncTitle(sc.uncertainty, r.is_etf, window.METRICS.valueUnknown(r)) : null, o = raw.scorecard_growth ? (growthOn() ? raw.scorecard : raw.scorecard_growth) : null;
    return `<div class="card head" id="stock-head">
      <div class="hd-top"><div class="hd-name"><h1>${esc(r.name)} <span class="muted">${esc(r.symbol)}</span></h1>
        <div class="muted small">${r.market === "HK" ? "Hong Kong · " + esc(r.symbol) + ".HK" : "United States · " + esc(r.symbol)} · ${r.is_etf ? "ETF · " + esc((r.etf || {}).category || "") : groupLine(r)}</div></div>
        ${window.WATCH.button(r.id, r.name || r.symbol, true)}</div>
      <div id="hero-price">${priceHTML(r, C.shown(r, null, null, null, null))}</div>
      <div id="price-warn"></div>
      <div class="hd-scores">
        <a class="hd-score" href="${C.stockHref(r.id, "score")}"${L.attr("title", "Score on the 1-year model, 0-100. Opens the scorecard.", "The score for keeping it about a year, 0-100 (higher is better). Opens the score, point by point.")}>${scoreRing(sc.score)}
          <span class="muted small">${L("1-year horizon", "To keep for about a year")}</span> ${badge(sc.rating)}</a>
        <div id="qt-ring" class="quick-ring hd-score"><span class="score-ring skel round"></span><span class="muted small">${L("Quick trade (up to 5 trading days)", "Quick trade: a good moment to buy it for a week?")}</span></div>
      </div>
      <details class="hd-more small"><summary><span>${L("Confidence", "Confidence")} <b>${esc(sc.confidence)}</b></span>${u ? ` <span>Uncertainty <b>${esc(sc.uncertainty.level)}</b></span>` : ""} <span>Data coverage <b>${pct(sc.coverage, 0)}</b></span></summary>
        <p><b>Confidence:</b> ${window.PLAIN.meaning("confidence")}</p>${u ? `<p><b>Uncertainty:</b> ${L(esc(u[0]), esc(u[1]))}</p>` : ""}<p><b>Data coverage:</b> ${window.PLAIN.meaning("coverage")}</p>
        ${r.is_etf || !o ? "" : `<p>${L(`<b>Valuation method:</b> ${VM(growthOn())}. Under ${VM(!growthOn())}: <b>${esc(o.rating)}</b> (${num(o.score, 0)}/100)${o.rating === sc.rating ? ", the same rating" : ""}.`, `<b>Value method:</b> ${VM(growthOn())}. With ${VM(!growthOn())} it would get <b>${esc(o.rating)}</b> (${num(o.score, 0)}/100)${o.rating === sc.rating ? ", the same rating" : ""}.`)} <a href="#vm-card">${L("Change", "Change")}</a></p>`}</details>
      ${C.limited(sc) ? L.p(...C.limited(sc), "small") : ""}
      ${sc.red_flags.map((f) => `<p class="flag">⚠ ${window.WORDS ? window.WORDS.show(f) : esc(f)}</p>`).join("")}
      <div id="liq-badge" class="small"></div>
    </div>`;
  }

  // the header's price: the newest one, the change of its trading day, when it is from and where it comes from. [Pro, Plain]
  const KIND = {
    live: ["Live, delayed", "Newest price, a little late"], lunch: ["Lunch break: last trade", "Lunch break: the last price of the morning"], prov: ["Close, provisional", "Closing price, not final yet"],
    close: ["Official close", "Closing price"], last: ["Last good price · not current", "Last good price · not the price now"], pre: ["Pre-market", "Before the opening"], post: ["After hours", "After the closing"],
  };
  const P = (r, x) => pxf(r, window.METRICS.snap(x, window.METRICS.step(r)));
  function priceHTML(r, p) {
    const hk = r.market === "HK", k = KIND[p.kind], x = p.extra, apart = !!(x && x.source && x.source !== p.source), when = p.kind === "close" || (p.kind === "last" && !p.at) ? longDay(p.date) : p.kind === "prov" ? longDay(p.date) : esc(p.at);
    const upd = hk ? "16:40 HKT, on a half day 12:40" : "16:25 New York time, on a half day 13:25";
    const hh = (window.CALENDAR && window.CALENDAR.half(r.price_date, r.market)) ? (hk ? "12:08–12:10" : "13:00") : hk ? "16:08–16:10" : "16:00";       // on a half day the auction comes earlier
    const auction = hk ? [`closing auction, ends ${hh} HKT`, `set in the closing auction, which ends ${hh} Hong Kong time`] : [`closing auction, ${hh} New York time`, `set in the closing auction at ${hh} New York time`];
    return `<div class="px"><b class="px-now">${P(r, p.price)}</b> <b class="px-ch">${change(p.ch)}</b></div>
      <div class="small muted">${p.idle ? `${L("Old price", "Old price")} · ${C.lastTrade(p.idle)}` : `${two(k)} · ${when}`}${p.source ? ` · Source: ${esc(p.source)}` : ""}</div>
      ${x ? `<div class="small">${two(KIND[x.kind])}: <b>${P(r, x.price)}</b> ${change(x.ch)} <span class="muted">${esc(x.at)}${apart ? ` · Source: ${esc(x.source)}` : ""}</span></div>` : ""}
      ${r.stale_days > 1 ? `<div class="small flag">${L(`price ${r.stale_days} days old`, `this price is ${r.stale_days} days old`)}</div>` : ""}
      <details class="small px-more"><summary>ⓘ ${L("About this price", "About this price")}</summary>
        ${p.idle ? L.p(...C.idleAbout(p.idle, longDay(r.price_date), P(r, r.price))) : L.p(`Official close of ${esc(longDay(r.price_date))}: ${P(r, r.price)} (${auction[0]}). The change is measured against the previous trading day's close${x ? `, that of the ${x.kind === "pre" ? "pre-market" : "after-hours"} price against the close shown above it` : ""}.`,
          `The official closing price of ${esc(longDay(r.price_date))} is ${P(r, r.price)}, ${auction[1]}. The change is since the closing price of the trading day before${x ? `; for the price ${x.kind === "pre" ? "before the opening" : "after the closing"} it is since the closing price above it` : ""}.`)}
        ${p.source ? L.p(`Source: ${esc(p.source)}${p.readAt && !apart ? `; last read at ${esc(p.readAt)}` : ""}.`, `The price comes from ${esc(p.source)}${p.readAt && !apart ? `; this site last read it at ${esc(p.readAt)}` : ""}.`) : ""}
        ${apart ? L.p(`Source of the ${x.kind === "pre" ? "pre-market" : "after-hours"} price: ${esc(x.source)}${p.readAt ? `; last read at ${esc(p.readAt)}` : ""}.`, `The price ${x.kind === "pre" ? "before the opening" : "after the closing"} comes from ${esc(x.source)}${p.readAt ? `; this site last read it at ${esc(p.readAt)}` : ""}.`) : ""}
        ${L.p(`Live quotes are delayed${hk ? " by at least 15 minutes" : ""}. The quick-trade score is recalculated with every price update in trading hours; the other ratings use official closing prices, recalculated by the full update after each close (${upd}).`,
          `Live prices are a little late${hk ? " (at least 15 minutes)" : ""}. The quick-trade score is worked out again with every price update in trading hours; the other ratings use official closing prices, and the full update after each day's close (${upd}) works them out again.`)}
        <div id="price-check"></div></details>`;
  }

  // the numbers people look up first; only what the site's own files have
  function keyNumbers(r, p, lq) {
    const M = window.METRICS, d = p && p.d, n = d && d.c ? d.c.length - 1 : -1, w = (x) => M.price(r, x), tile = (a, b, v, s) => `<div class="stat"><div class="label">${L(a, b)}</div><div class="value">${v}</div>${s ? `<div class="muted small">${s}</div>` : ""}</div>`;
    const day = lq && lq.date > r.price_date && lq.session !== "pre", fresh = day && lq.high > 0 && lq.low > 0, out = [];
    // a half day is named, and a volume that nobody has reported (yet) is not "none"
    const iso = day ? lq.date : n >= 0 ? isoDay(d.t[n]) : "", ht = iso ? (window.LIVE || window.CALENDAR).halfText(iso, r.market) : null, half = ht ? `<br>${L(ht[0], ht[1])}` : "";
    const none = n >= 0 && (d.v[n] === null || d.v[n] === undefined || (ht && !day && !d.v[n] && d.h[n] === d.l[n])), bare = n >= 0 && (((p.close_only || []).includes(d.t[n])) || (none && d.h[n] === d.l[n]));
    if (fresh) out.push(tile("Day range", "Lowest and highest today", `${w(lq.low)} – ${w(lq.high)}`)); else if (n >= 0) out.push(tile("Day range", "Lowest and highest that day", bare ? L("not reported", "not known") : `${w(d.l[n])} – ${w(d.h[n])}`, longDay(isoDay(d.t[n]))));
    const from = n >= 0 ? M.yearFrom(d.t) : -1;                  // the same window as the signals card
    if (from >= 0) { let lo = Infinity, hi = -Infinity; for (let i = from; i <= n; i++) { lo = Math.min(lo, d.l[i]); hi = Math.max(hi, d.h[i]); }
      if (fresh) { lo = Math.min(lo, lq.low); hi = Math.max(hi, lq.high); }
      const now = day && lq.price > 0 ? lq.price : r.price;
      out.push(tile("52-week range", "Lowest and highest in a year", `${w(lo)} – ${w(hi)}`, now > 0 ? L(`${pct(now / hi - 1, 0, true)} from the high`, `now ${pct(now / hi - 1, 0, true)} from the highest`) : "")); }
    const before = day ? lq.prev : n >= 0 ? prevClose(r, d) : null;
    if (before > 0) out.push(tile("Previous close", "Closing price the day before", w(before)));
    if (day && lq.volume > 0) out.push(tile("Volume today", "Shares traded today", compact(lq.volume), L("so far", "so far") + half));
    else if (day) out.push(tile("Volume today", "Shares traded today", L("not reported yet", "not known yet"), half.slice(4)));
    else if (n >= 0) { const v = d.v[n]; out.push(tile("Volume", "Shares traded that day", none ? L("not reported yet", "not known yet") : v > 0 ? compact(v) : L("none", "none"), longDay(isoDay(d.t[n])) + half)); }
    const rc = r.shares_per_receipt, whole = isNum(r.market_cap);
    if (whole) out.push(tile("Market value", "What the whole company costs", compact(r.market_cap, r.currency), rc && rc !== 1 ? L(`last close; 1 US receipt (ADS) = ${rc} shares`, `at the last close. What you buy in the US is a receipt (ADS): one stands for ${rc} shares`) : L("at the last close", "at the last close")));
    else if (M.valueUnknown(r)) out.push(tile("Market value and P/E", "What the whole company costs", L("not known", "not known"), M.valueWhy(r)));
    // price to earnings: the company's price over the profit of its last full year (both from its own reports)
    const f = r.financials || {}, y = (f.years || []).slice(-1)[0], fx = isNum(f.fx_to_trading) ? f.fx_to_trading : !f.currency || f.currency === r.currency ? 1 : null, ni = y && isNum(y.net_income) && fx ? y.net_income * fx : null;
    if (whole && ni !== null) out.push(tile("P/E, last full year", "Price compared with a year's profit (P/E)", ni > 0 ? `${(r.market_cap / ni).toLocaleString(undefined, { maximumFractionDigits: 1, minimumFractionDigits: 1 })}×` : L("n/a: loss", "none: it made a loss"), `${L("year to", "year to")} ${longDay(y.year)}${lossSince(f, y, ni)}`));
    const dv = M.dividends(r, p);
    out.push(tile("Dividend yield", "Dividends a year", M.say(dv.say), dv.note[0] ? M.say(dv.note) : ""));
    const nx = (r.short_term || {}).next_results_date;
    if (nx) out.push(tile("Next results (expected)", "Next results come out around", esc(longDay(nx))));
    const gone = n < 0 ? `<p class="small muted">${p === undefined ? L("Price range and volume: unavailable, the price file could not be loaded.", "The highest, lowest and traded numbers are not available right now: the price file could not be loaded.") : L("Price range and volume: unavailable, no price history yet.", "The highest, lowest and traded numbers are not available yet: this site has no price history for it.")}</p>` : "";
    return `<div class="card" id="key-numbers"><h2>${L("Key numbers", "Key numbers")}</h2>${gone}<div class="grid kn">${out.join("")}</div></div>`;
  }
  // the profit is that of the last full year: say so when a newer report shows a loss (Fiserv, fall 2026)
  const lossSince = (f, y, ni) => { const c = f.latest_change || {}; return ni > 0 && c.earn_now < 0 && c.period_end > y.year ? L(`; the latest report (to ${longDay(c.period_end)}) shows a loss`, `. Careful: its newest report (up to ${longDay(c.period_end)}) shows a loss`) : ""; };
  // the close of the trading day before the last close. A file in which that day is missing doesn't give it: a change over two days
  // would be shown as one day's
  function prevClose(r, d) {
    const days = d.t.map(isoDay), i = days.lastIndexOf(r.price_date);
    if (i < 1) return null;
    let k = d.t[i] - 1; while (window.CALENDAR && window.CALENDAR.closed(isoDay(k), r.market)) k--;
    return window.CALENDAR && r.price_date >= "2026-12-01" && days[i - 1] !== isoDay(k) ? null : d.c[i - 1];          // from where the calendar knows every holiday
  }
  const isoDay = (t) => new Date(t * 86400000).toISOString().slice(0, 10);

  async function stockPage(box, id, tab, stop) {
    const ready = need("stock");                              // the scripts and the data are asked for at the same time
    let r;
    if (state.stocks[id]) r = state.stocks[id];
    else {
      try { r = await getJSON("stocks/" + fileId(id) + ".json"); }
      catch (e) {
        if (e.status !== 404) throw e;
        await loadIndex();
        if (stop()) return;
        const same = state.index.filter((x) => x.s.toUpperCase() === C.normalize(id));      // "#/stock/0939" or "#/stock/aapl"
        if (same.length === 1 && same[0].id !== id) { location.replace(C.stockHref(same[0].id, tab)); return; }
        if (state.byId().get(id)) throw e;                  // the site covers it, only its file did not arrive
        setTitle("Not covered"); await notFound(box, id, stop); return;
      }
      state.stocks[id] = r = window.METRICS.honest(r);
    }
    if (stop()) return;
    const raw = r;
    r = viewStock(r);
    cur = { id, mode: vmode(), tab: "", r, raw, box, drawn: {}, goTo: null };
    const links = C.TABS.map(([k, name]) => `<a href="${C.stockHref(id, k)}" data-tab="${k}">${k === "company" && r.is_etf ? "Fund" : name}</a>`).join("");
    box.innerHTML = `${headHTML(r, raw)}
      <div id="tabs-top"></div><nav class="stabs scroll-x" aria-label="Parts of this page">${links}</nav>
      ${C.TABS.map(([k, name]) => `<section class="panel" id="panel-${k}" aria-label="${name}" hidden></section>`).join("")}`;
    // the name, the price and the ratings need no other script: they are on the screen while the chart's are still on their way
    box.querySelector("#panel-" + tab).innerHTML = `<div class="skel card" style="height:480px"></div>`; box.querySelector("#panel-" + tab).hidden = false;
    const me = cur;
    await ready;
    if (stop() || cur !== me) return;
    livePrice(me);
    // the quick-trade score belongs to the header too, so its card is made at once and waits on its tab
    box.querySelector("#panel-trade").innerHTML = `<div id="qt-card"></div><div data-rest></div>`;
    window.QTUI.render(box.querySelector("#qt-card"), r);
    await openTab(tab);
  }

  // show one tab; its cards are made the first time it is opened and then stay, so nothing typed or opened in them is lost
  async function openTab(tab) {
    const me = cur, box = me.box;
    me.tab = tab;
    box.querySelectorAll(".panel").forEach((x) => { x.hidden = x.id !== "panel-" + tab; });
    box.querySelectorAll(".stabs a").forEach((a) => { const on = a.dataset.tab === tab; if (on) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current"); if (on) { const s = a.parentElement; s.scrollLeft = a.offsetLeft - (s.clientWidth - a.offsetWidth) / 2; } });
    if (!me.drawn[tab]) {
      const panel = box.querySelector("#panel-" + tab);
      me.drawn[tab] = (async () => {
        const rest = tab === "trade" ? panel.querySelector("[data-rest]") : panel;
        rest.innerHTML = `<div class="skel card" style="height:480px"></div>`;
        try { if (tab === "news") await need("stories"); else if (PARTS[tab]) await need(tab); await DRAW[tab](rest, me); }
        catch (e) { me.drawn[tab] = null; failed(rest, () => openTab(tab)); if (window.console) console.error(e); }
      })();
    }
    await me.drawn[tab];
  }
  // "#qt-card" and other links to a block: open its tab first, then go there
  function openPart(id) {
    const at = C.PLACE[id];
    if (cur && at && at !== cur.tab && document.body.contains(cur.box)) { cur.goTo = id; location.hash = C.stockHref(cur.id, at); return; }
    const el = document.getElementById(id === "top" ? "stock-head" : id);
    if (!el) return;
    if (el.tagName === "DETAILS") el.open = true;
    for (let d = el.closest("details"); d; d = d.parentElement.closest("details")) d.open = true;
    el.scrollIntoView({ behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth", block: "start" });
  }
  document.addEventListener("click", (e) => {
    const a = e.target.closest && e.target.closest('a[href^="#"]');
    if (!a || a.getAttribute("href").startsWith("#/") || e.defaultPrevented) return;
    e.preventDefault();
    if ("skip" in a.dataset) { app.focus(); return; }
    openPart(a.getAttribute("href").slice(1));
  });

  // ------------------------------------------------------------------ wide tables on a small screen: none is cut off without a word
  // class "stack": each row becomes a small block, every value with its column's name. Any other table that does not fit
  // keeps its first column in place and says that it can be moved sideways.
  function fitTable(t) {
    if (t.classList.contains("rows") || t.closest(".slist")) return;
    if (t.classList.contains("stack") && t.tHead && !t.dataset.named) {
      t.dataset.named = "1";
      const names = [...t.tHead.rows[t.tHead.rows.length - 1].cells].map((x) => x.innerHTML.trim());
      for (const b of t.tBodies) for (const row of b.rows) [...row.cells].forEach((x, i) => { const len = x.textContent.trim().length; if (i && len && len <= 14 && !x.children.length) x.classList.add("in-line"); if (i && len && names[i] && x.colSpan === 1) x.insertAdjacentHTML("afterbegin", `<span class="ml">${names[i]}</span>`); });
    }
    let w = t.parentElement;
    if (!t.offsetParent || !w) return;                                      // in a closed part: looked at when it opens
    const hint = w.previousElementSibling && w.previousElementSibling.classList.contains("swipe-hint") ? w.previousElementSibling : null;
    const wide = t.offsetWidth > w.clientWidth + 1 || t.scrollWidth > t.offsetWidth + 1;
    if (wide && !w.classList.contains("swipe")) {
      if (w.children.length > 1 || !["auto", "scroll"].includes(getComputedStyle(w).overflowX)) { w = document.createElement("div"); t.replaceWith(w); w.append(t); }
      w.classList.add("swipe"); w.tabIndex = 0;
      if (!hint) w.insertAdjacentHTML("beforebegin", `<p class="swipe-hint small muted">Swipe the table sideways for more →</p>`);
      else hint.hidden = false;
    } else if (!wide && w.classList.contains("swipe")) { w.classList.remove("swipe"); if (hint) hint.hidden = true; }
  }
  let fitting = 0;
  const fitAll = () => { if (!fitting) fitting = requestAnimationFrame(() => { fitting = 0; app.querySelectorAll("table").forEach(fitTable); }); };
  new MutationObserver((ms) => { if (ms.some((m) => [...m.addedNodes].some((n) => n.nodeType === 1 && (n.tagName === "TABLE" || n.querySelector("table"))))) fitAll(); }).observe(app, { childList: true, subtree: true });
  app.addEventListener("toggle", fitAll, true);
  addEventListener("resize", fitAll); addEventListener("wording:change", fitAll);

  // the header's price, its warnings, the small copy in the top bar and the key numbers, kept up to date while the page is open
  function livePrice(me) {
    const { r, box } = me, LV = window.LIVE, $ = (id) => box.querySelector("#" + id), CLOSE = ["official close ", "official closing price of "].map((t) => t + L.days(r.price_date));
    const px = { hero: { price: r.price, what: CLOSE }, chart: null };
    let file = null, prev = null;
    // the header's price against the chart's latest bar: more than one price step apart is pointed out, with why
    function check() {
      const el = $("price-check"), c = px.chart, h = px.hero;
      if (!el) return;
      if (!c || !window.METRICS.apart(r, h.price, c.close)) { el.innerHTML = ""; return; }
      const cw = Array.isArray(c.what) ? c.what : [c.what, c.what], step = window.METRICS.price(r, window.METRICS.step(r));
      el.innerHTML = `<p>${L(`The chart's last bar (${esc(cw[0])}) closed at ${pxf(r, c.close)}, more than one price step (${step}) from the ${esc(h.what[0])} shown above: different timestamps or feeds (the official close is set by the closing auction; the 5-minute bars end with the last trade).`,
        `The chart's latest bar (${esc(cw[1])}) ended at ${pxf(r, c.close)}, more than one price step (${step}) away from the ${esc(h.what[1])} shown above. They come from different moments or sources (the official closing price is set in the closing auction; the chart's 5-minute bars end with the last trade).`)}</p>`;
    }
    const alive = () => document.body.contains(box);
    let shownHTML = "";
    // fresh "kept": judged again by the clock (LIVE.beat), without a request; the page is only touched when something reads differently
    async function draw(fresh) {
      const kept = fresh === "kept", q = LV ? await LV.quote(r, fresh) : null, h = LV ? await health(r.market, kept ? fresh : false) : null, ses = LV ? LV.session(r.market) : null;
      if (!alive()) return;
      const p = C.shown(r, q, h, prev, ses), old = file && (p.kind === "close" || p.kind === "last") && p.date === r.price_date ? C.idle(file.d) : null;
      if (old) { p.idle = old; p.warn = C.idleWarn(old); }
      if (LV && p.kind === "close" && !p.source) { p.source = await LV.closeSource(r); if (!alive()) return; }
      const hero = $("hero-price"), open = !!(hero.querySelector("details") || {}).open, x = p.extra, html = priceHTML(r, p), all = html + JSON.stringify([p.warn, h && h.note]);
      if (kept && all === shownHTML) return;
      shownHTML = all;
      hero.innerHTML = html;
      hero.querySelector("details").open = open;
      $("price-warn").innerHTML = (p.warn ? warnHTML(p.warn) : "") + (h && h.note && !p.warn ? `<p class="small muted">${two(h.note)}</p>` : "");
      const last = x || p, k = KIND[last.kind].map((t) => t.charAt(0).toLowerCase() + t.slice(1));
      px.hero = q ? { price: last.price, what: [`${k[0]} quote at ${q.at}`, `price from ${q.at} (${k[1]})`] } : { price: r.price, what: CLOSE };
      check();
      setTitle(`${r.name} ${r.symbol} · ${P(r, p.price)}`, true);
      const mini = document.getElementById("top-mini");
      mini.href = C.stockHref(r.id); mini.innerHTML = `<b>${esc(r.symbol)}</b> <span>${p.warn ? "⚠ " : ""}${window.METRICS.price(r, window.METRICS.snap(p.price, window.METRICS.step(r)))}</span> <span class="small">${change(p.ch)}</span>`;
      const kn = $("key-numbers"); if (kn && file && !kept) kn.outerHTML = keyNumbers(r, file, q);
    }
    draw(false);
    // the day's change comes from the site's own price file, the one the chart reads
    window.PCHART.files(r).then(async ([f, five]) => {
      if (!alive()) return;
      if (f && f.d && f.d.c) {
        file = me.file = f;
        const slot = $("key-slot");
        prev = prevClose(r, f.d);
        if (slot) slot.outerHTML = keyNumbers(r, f, null);
      } else { const slot = $("key-slot"); if (slot) slot.outerHTML = keyNumbers(r, f, null); }
      if (prev === null && LV) { const all = await LV.quotes(r.market), lq = all && all.q[r.id]; if (lq && lq.date === r.price_date && lq.prev > 0) prev = lq.prev; }      // without a price file: the close before, from the live feed
      draw(false);
      // thin trading: daily value traded, 5-minute slots without a trade, estimated spread
      const el = $("liq-badge"), Q = window.METRICS.liquidity(r, (f || {}).d, five);
      if (!Q.low) return;
      const parts = [], ccy = r.currency;
      if (Q.why.includes("turnover")) parts.push([`typical daily turnover only ${compact(Q.turnover, ccy)}`, `on a typical day only ${compact(Q.turnover, ccy)} of it is traded`]);
      if (Q.why.includes("empty")) parts.push([`no trades in ${pct(Q.empty, 0)} of the last session's 5-minute intervals`, `in ${pct(Q.empty, 0)} of the last session's 5-minute slots nobody traded it`]);
      if (Q.why.includes("spread")) parts.push([`estimated bid-ask spread ${pct(Q.spread, 2)}`, `the estimated gap between buying and selling prices is ${pct(Q.spread, 2)}`]);
      const j = (i) => esc(parts.map((y) => y[i]).join("; "));
      el.innerHTML = `<span class="pill pill-warn">${L("Low liquidity", "Hardly traded")}</span> ${L(`${j(0)}. Orders may execute at worse prices than displayed (slippage), and larger orders can move the price.`, `${j(1)}. Your order may be filled at a worse price than shown (slippage), and a bigger order can move the price.`)}`;
    });
    if (LV) { const off = LV.watch((ch) => { if (!alive()) { off(); return; } if (ch[r.market]) draw(true); }), stop = LV.beat ? LV.beat(() => { if (alive()) draw("kept"); else stop(); }) : null; }
    const onLast = (e) => { if (!alive()) { document.removeEventListener("pchart:last", onLast); return; } if (e.detail && e.detail.id === r.id) { px.chart = e.detail; check(); } };
    document.addEventListener("pchart:last", onLast);
    // when the price has scrolled away, the top bar shows it instead of the site's name
    if (window.IntersectionObserver) {
      const io = new IntersectionObserver((es) => { if (!alive()) { io.disconnect(); return; } const out = !es[0].isIntersecting && es[0].boundingClientRect.top < 60; document.body.classList.toggle("mini", out); document.getElementById("top-mini").hidden = !out; }, { rootMargin: "-60px 0px 0px 0px" });
      io.observe($("hero-price"));
    }
  }


  // the cards of each tab. DRAW[tab](el, me): el is the tab's own part of the page
  const DRAW = {
    overview(el, me) {
      const { r } = me;
      el.innerHTML = `<div id="short-answer">${window.SIMPLE.verdictCard(r)}</div>
        <div id="price-chart"></div>
        <div id="signals-card"></div>
        ${me.file ? keyNumbers(r, me.file, null) : `<div id="key-slot" class="card skel" style="height:230px"></div>`}
        <div id="grades-card">${window.SIMPLE.gradesCard(r)}</div>
        <div class="card plain" id="in-plain-words"><h2>${L("Summary", "In plain words")}</h2>${window.PLAIN.summary(r)}</div>`;
      window.BRIEF.render(el.querySelector("#signals-card"), r);      // before the chart, which announces the prices it has read
      window.PCHART.render(el.querySelector("#price-chart"), r);
      window.QTUI.row(r);                                            // the quick-trade answer among the four, from the card already made
    },
    trade(el, me) {
      const { r } = me, I = window.INVEST;
      // three tools, each closed behind its name and one line about it; worked out when first opened
      const tool = (id, name, line, inner) => `<details class="card tool" id="tool-${id}"><summary><span class="tool-t"><h2>${name}</h2><span class="small muted">${line}</span></span><span class="btn" aria-hidden="true"><span class="t-open">Open</span><span class="t-close">Close</span></span></summary>${inner}</details>`;
      const lev = I.leverageCard(r);
      el.innerHTML = `${I.shortTermCard(r)}
        ${tool("sell", `🚪 ${L("When to sell: exit-strategy simulation", "When to sell")}`, L("Stop-loss, take-profit and trailing stop compared on the same simulated paths, for your position.", "Type how many shares you hold and what you paid. It compares ways to sell them: at a loss limit, at a gain, or later."), `<div id="sell-card"></div>`)}
        ${tool("sim", `🎲 ${L("Price simulator (Monte Carlo)", "Price simulator")}`, L("Probability of reaching a target or a stop within the period you choose.", "Type a price you hope for and a price to get out at. It shows how likely each one is."), `<div id="sim-card"></div>`)}
        ${lev ? tool("lev", `⚖️ ${L("Leverage check (buying on margin)", "Buying with borrowed money (leverage)?")}`, L("Magnified P&amp;L, margin-call price and its probability.", "See how borrowing makes gains and losses bigger, and when the broker would force you to sell."), lev) : ""}`;
      const first = (id, fn) => { const d = el.querySelector("#tool-" + id); if (d) d.addEventListener("toggle", () => { if (d.open && !d.dataset.on) { d.dataset.on = "1"; fn(); } }); };
      first("sell", () => window.SELLUI.render(el.querySelector("#sell-card"), r));
      first("sim", () => window.SIMUI.render(el.querySelector("#sim-card"), r));
      I.wireBudget(r); I.wireLeverage(r);
    },
    year(el, me) {
      const { r } = me, sc = r.scorecard, fc = r.forecast, ccy = r.currency, qn = fc.price_quantiles;
      const SI = window.SIMPLE, closeDay = SI.longDay(r.price_date), mx = SI.mix(r), loss = (v) => (v > 0 ? pct(v, 0) : L("none", "none"));
      // the amount and the risk choice are kept in this browser, one amount per currency
      const KEEP = "size:" + ccy; let kept = {};
      try { kept = JSON.parse(localStorage.getItem(KEEP) || "{}") || {}; } catch (e) { kept = {}; }
      let pv = isNum(kept.pv) && kept.pv > 0 && kept.pv <= 1e12 ? kept.pv : 100000, from = SI.lastClose(r);
      const prof0 = sc.sizing.profiles[kept.prof] ? kept.prof : "balanced";
      el.innerHTML = `<div class="grid g2">
        <div class="card" id="year-card"><h2>${L("1-year forecast", "The next year")}</h2>
          <div class="grid g4" style="grid-template-columns:repeat(2,1fr)">
            <div class="stat"><div class="label">${T("expected_return", "Expected total return", "Average expected result (with dividends)")} ${TOTAL_BADGE}</div><div class="value ${cls(fc.expected_total_return)}">${pct(fc.expected_total_return, 1, true)}</div><div class="muted small">${L("price", "price change")} ${pct(fc.expected_price_return, 1, true)} + ${T("dividend", "dividend yield", "dividends")} (${window.METRICS.dividends(r).status === "unknown" ? L("not known", "not known") : pct(fc.dividend_yield, 1)})</div></div>
            <div class="stat"><div class="label">${T("median_price", "Median target price", "Middle price in a year")} ${PRICE_BADGE}</div><div class="value">${pxf(r, qn["0.5"])}</div><div class="muted small">${pct(qn["0.5"] / r.price - 1, 1, true)} ${L(`vs the last close (${esc(closeDay)})`, `compared with the last closing price (${esc(closeDay)})`)}</div></div>
            <div class="stat"><div class="label">${L("Probability of a higher price", "Chance the price is higher in a year")} ${PRICE_BADGE}</div><div class="value">${pct(fc.prob_price_up, 0)}</div></div>
            <div class="stat"><div class="label">${L("Probability of outperforming", "Chance of doing better than")} ${T("cash", "cash", "a safe deposit")} (${pct(fc.risk_free, 1)}) ${TOTAL_BADGE}</div><div class="value">${pct(fc.prob_beat_cash, 0)}</div></div>
          </div>
          <table style="margin-top:12px"><thead><tr><th>${T("range", "1-year prediction interval", "Where the price may be in a year")} ${PRICE_BADGE}</th><th class="num">${L("Lower bound", "Low")}</th><th class="num">${L("Upper bound", "High")}</th></tr></thead><tbody>
            <tr><td>${L("50% interval", "50% likely (1 in 2 futures)")}</td><td class="num">${pxf(r, qn["0.25"])}</td><td class="num">${pxf(r, qn["0.75"])}</td></tr>
            <tr><td>${L("80% interval", "80% likely (8 in 10 futures)")}</td><td class="num">${pxf(r, qn["0.1"])}</td><td class="num">${pxf(r, qn["0.9"])}</td></tr>
            <tr><td>${L("95% interval", "95% likely (19 in 20 futures)")}</td><td class="num">${pxf(r, qn["0.025"])}</td><td class="num">${pxf(r, qn["0.975"])}</td></tr>
          </tbody></table>
          ${L.p(`Downside ${TOTAL_BADGE}: ${T("var", "95% VaR (1-in-20 loss)")} ${loss(fc.var_95)}, ${T("es", "99% expected shortfall (1-in-100 average loss)")} ${loss(fc.es_99)}. ${T("volatility", "Volatility")} (total) ${pct(fc.volatility.sigma_1y, 0)} a year.`,
            `Bad year ${TOTAL_BADGE}: ${T("var", "1-in-20 loss")} ${loss(fc.var_95)}, ${T("es", "1-in-100 average loss")} ${loss(fc.es_99)}. ${T("volatility", "Volatility", "Swings")} (total, all price moves) ${pct(fc.volatility.sigma_1y, 0)} a year.`, "small muted")}
          ${L.p(`<b>Price only</b>: capital return excluding dividends. <b>Total return</b>: price change plus dividends${isNum(fc.dividend_yield) && fc.dividend_yield > 0 ? ` (yield about ${pct(fc.dividend_yield, 1)} a year)` : ""}. These are 12-month intervals; the fair value below is a multi-year estimate, so the two can differ widely.`,
            `<b>Price only</b>: the share price alone. <b>Total return</b>: the price change plus the dividends paid on the way${isNum(fc.dividend_yield) && fc.dividend_yield > 0 ? ` (about ${pct(fc.dividend_yield, 1)} a year here)` : ""}. These are 12-month ranges; the fair value below is a many-year estimate, so the two can be far apart.`, "small muted")}
        </div>
        <div class="card" id="size-card"><h2>${L("Position size", "How much to buy?")}</h2>
          <div class="controls">
            <label>${L("Portfolio value", "All the money you invest")} (${esc(ccy)})<input id="pv" type="number" min="1" step="1000" value="${pv}"></label>
            <label>${T("holding_period", "Holding period", "How long you'll keep it")}<select id="hz">${["1", "3", "5", "21", "252"].filter((h) => (r.sizing_by_horizon || { "252": 1 })[h]).map((h) => `<option value="${h}" ${h === "252" ? "selected" : ""}>${window.INVEST.HORIZON_NAME[h]}</option>`).join("")}</select></label>
            <label>${T("risk_profile", "Risk profile")}<select id="prof">${Object.keys(sc.sizing.profiles).map((k) => `<option value="${k}" ${k === prof0 ? "selected" : ""}>${PROFILE_NAMES[k]}</option>`).join("")}</select></label>
          </div>
          <div id="sizeout"></div>
          ${L.p(`Rationale: more capital goes to securities with a higher expected return relative to risk, but one very bad year in this position must not materially damage the ${T("portfolio", "portfolio")}, and the position never exceeds a fixed share of it, so the portfolio stays ${T("diversification", "diversified")}.`,
            `In plain words: it puts more money into stocks with a better expected return for their risk, but never so much that one very bad year in this stock could seriously hurt your whole ${T("portfolio", "portfolio")}, and never more than a set share of it, so you stay ${T("diversification", "diversified", "spread out")}.`, "small")}
          ${L.p(`Method: fractional ${T("kelly", "Kelly")} (Eq 61), capped by the expected-shortfall budget (Eq 62), a concentration cap and liquidity, rounded down to whole ${r.board_lot > 1 ? T("board_lot", "board lots") + " of " + r.board_lot + " shares" : "shares"}. Lower confidence scales the Kelly component down.`,
            `How it works: the ${T("kelly", "Kelly formula")} (Eq 61), limited by the very-bad-year rule (Eq 62), a limit per stock and how much is traded in it, then rounded down to whole ${r.board_lot > 1 ? T("board_lot", "board lots") + " of " + r.board_lot + " shares" : "shares"}. The less sure we are (lower confidence), the smaller the Kelly part.`, "small muted")}
        </div>
      </div>
      <div class="card" id="fan-card"><h2>${L("1-year price distribution: fan chart", "Where the price could go: 1-year fan chart")}</h2><div id="fan"></div>
        ${L.p("Reading guide: the central line is the median path; darker bands contain more probable outcomes, lighter bands less probable but possible ones. A wider fan means greater forecast uncertainty.",
          "How to read it: the line in the middle is the most typical path; darker bands are more likely, lighter bands less likely but possible. The wider the fan, the less certain the future.", "small")}
        <p class="small muted">${fc.fan.length ? L(`Simulated from ${(fc.n_paths || 0).toLocaleString()} paths: GJR-GARCH volatility with fat-tailed shocks, jumps and calm/stressed regimes, centered on the Bayesian expected return. Dividends are deducted from the price path.`,
          `Made from ${(fc.n_paths || 0).toLocaleString()} simulated futures. They allow for bumpy and calm times, sudden jumps and rare very big moves, and start from the expected return on this page. Dividends are taken out of the price, because the share price drops when a dividend is paid.`) : ""}</p></div>
        <div class="card" id="built-card"><h2>${L("Construction of the expected return", "How the expected return was built")}</h2>
          ${L.p("Prior: the return required for this level of risk. It is then updated with each model's view, weighted by the demonstrated reliability of that type of view. The table goes from the required return to the figure at the top.",
            "Start with the return investors normally demand for this much risk, then adjust it by each model's opinion, but only as much as that kind of opinion has proven reliable in the past. The table goes step by step from that return to the number at the top.", "small")}
          <table class="small"><tbody>
            <tr><td>${L(`Required return (CAPM${r.is_etf ? ", with the fund's own beta" : " + country risk premium"}, Eq 16${r.is_etf ? "" : ", 41"})`, `Return investors normally ask for (${r.is_etf ? "from how strongly the fund follows the market" : "from its market risk and its country"}, Eq 16${r.is_etf ? "" : ", 41"})`)}</td><td class="num">${pct(fc.prior_expected_return, 2)}</td></tr>
            ${isNum(mx.prior) ? `<tr><td>${L(`As a median log return: ln(1 + ${pct(mx.required, 2)}) less half the variance (${pct(mx.half, 2)})`, `The same as a middle result: ln(1 + ${pct(mx.required, 2)}), minus half of the swings squared (${pct(mx.half, 2)})`)}</td><td class="num">${pct(mx.prior, 2, true)}</td></tr>` : ""}
            ${mx.parts.map((x) => { const n = { "prior": ["Prior (the row above)", "The normal required return (the row above)"], "ARIMA time series": ["ARIMA time-series view (Eq 19)", "The pattern model of its past returns (Eq 19)"], "cross-sectional model": ["Cross-sectional model view (Eq 53–56)", "The stock-ranking model (Eq 53–56)"] }[x.k] || [x.k, x.k], v = isNum(x.view) ? pct(x.view, 2, true) : "–";
              return `<tr><td class="muted">${L(`${esc(n[0])}: ${v} × weight ${pct(x.w, 1)}`, `${esc(n[1])}: ${v}, counts for ${pct(x.w, 1)}`)}</td><td class="num">${isNum(x.part) ? pct(x.part, 2, true) : "–"}</td></tr>`; }).join("")}
            ${mx.unused ? `<tr><td class="muted">${L(`Cross-sectional model view (Eq 53–56): ${pct(mx.unused, 2, true)}`, `The stock-ranking model (Eq 53–56): ${pct(mx.unused, 2, true)}`)}</td><td class="num muted">${L("no weight", "no weight")}</td></tr>` : ""}
            <tr><td>${L("Posterior median log return (Black-Litterman, Eq 31): the sum of the weighted views", "The mix of all opinions, added up: the middle result (Eq 31)")}</td><td class="num">${pct(mx.post, 2, true)}</td></tr>
            ${isNum(mx.half) ? `<tr><td>${L(`Plus half the variance (½ × ${pct(mx.sigma, 1)}²)`, `Plus half of the swings squared (½ × ${pct(mx.sigma, 1)}²)`)}</td><td class="num">${pct(mx.half, 2, true)}</td></tr>` : ""}
            <tr><td><b>${L("Expected total return (e^sum − 1): the figure at the top", "Average expected result, as an ordinary percentage (e^sum − 1): the number at the top")}</b></td><td class="num ${cls(mx.total)}"><b>${pct(mx.total, 1, true)}</b></td></tr>
          </tbody></table>
          ${L.p("The views are combined as median (log) returns. Adding half the variance turns the median into the mean, which a few very good years pull up. Figures are rounded.", "The opinions are mixed as middle results. A few very good years pull the average above the middle: adding half of the swings squared makes that step. The numbers are rounded.", "small")}
          ${(() => { const m = fc.median_total_return, n = (fc.n_paths || 0).toLocaleString(), above = mx.total >= m, X = pct(m, 1, true);      // the simulation has jumps and nervous times too, so its middle is not the one in the table
            return !isNum(m) || !fc.n_paths ? "" : L.p(`The ${n} simulated paths on this page keep this mean; their median is <b>${X}</b>, not the figure in the table, because they also contain jumps and calm and stressed regimes.${above ? "" : " Here it lies above the mean: rare large losses pull the mean down more than very good years pull it up."}`,
              `The ${n} simulated futures on this page keep this average. Their own middle result is <b>${X}</b>. It differs from the middle in the table, because they also have sudden jumps, and calm and nervous times.${above ? "" : " Here the middle is higher than the average: rare big losses pull the average down more than very good years pull it up."}`, "small"); })()}
          ${isNum(mx.merged) ? L.p(`Funds: the stock-ranking model has no view, so the weight reserved for it (${pct(mx.merged, 1)}) stays on the required return and is included there.`, `For funds, the stock-ranking model has no opinion. The part kept for it (${pct(mx.merged, 1)}) stays with the normal required return and is counted there.`, "small muted") : ""}
          ${L.p("Each view's weight derives from its out-of-sample forecasting performance in this market. No weight means the evidence did not support it.",
            "How much each opinion counts comes from how well that kind of forecast did on data it had never seen, in this market. No weight means the evidence didn't support it.", "small muted")}
        </div>`;
      const fan = () => fanChart(el.querySelector("#fan"), fc.fan, r.price, ccy, (v) => window.METRICS.price(r, v), closeDay);
      fan(); SI.onWidth(el.querySelector("#fan"), fan);
      // how much to buy: site/invest.js (sizeHTML); for up to a week together with the quick-trade score
      const pvBox = el.querySelector("#pv"), prof = el.querySelector("#prof"), hz = el.querySelector("#hz"), out = el.querySelector("#sizeout");
      const upd = () => { out.innerHTML = window.INVEST.sizeHTML(r, { pv, prof: prof.value, hz: hz ? hz.value : "252", quick: window.QTUI ? window.QTUI.now(r) : null, from }); };
      const keep = () => { try { localStorage.setItem(KEEP, JSON.stringify({ pv, prof: prof.value })); } catch (e) { /* private mode */ } };
      const typed = (quiet) => { const q = SI.field(pvBox, { above: 0, max: 1e12, keep: `${ccy} ${pv.toLocaleString()}` }, quiet); if (q.ok) { pv = q.v; keep(); upd(); } };
      pvBox.oninput = () => typed(true); pvBox.onchange = () => typed(false); prof.onchange = () => { keep(); upd(); };
      if (hz) hz.onchange = upd;
      const on = (name, mine) => { const f = (e) => { if (!document.body.contains(out)) { document.removeEventListener(name, f); return; } if (!e.detail || mine(e.detail)) upd(); }; document.addEventListener(name, f); };
      on("fees:change", (d) => d.market === r.market); on("qt:score", (d) => d.id === r.id);
      upd();
      SI.priceNow(r).then((x) => { from = x; if (document.body.contains(out)) upd(); });      // the price in the header, for what a share costs now
    },
    async news(el, me) {
      el.innerHTML = `<div id="news-card"></div><div id="experts-card"></div>`;
      if (window.NEWS) window.NEWS.render(el.querySelector("#news-card"), me.r);
      const ex = el.querySelector("#experts-card");
      await window.EXPERTS.stockCard(ex, me.r);
      if (!ex.innerHTML.trim()) ex.innerHTML = `<div class="card"><h2>${L("YouTube & news views", "What YouTube and the news say")}</h2><p class="muted">${L("No mention of this security lately by the sources of the YouTube & news page.", "The sources on our YouTube & news page have not said anything about it lately.")} <a href="#/experts">${L("All views", "See everything they said")}</a></p></div>`;
    },
    company(el, me) {
      const { r, raw } = me, fc = r.forecast, ccy = r.currency, fv = r.fair_value || {};
      el.innerHTML = `<div id="pro-card"></div>
        <div id="report-card">${window.PLAIN.financialCard(r)}</div>
        ${r.is_etf ? etfCard(r) : `<div class="card" id="value-card"><h2>${T("fair_value", "Fair value")}</h2>
          ${L.p("Estimated intrinsic value per share from the company's cash flows, earnings, dividends and comparable companies. The methods disagree, so they are averaged by weight. It is a multi-year estimate, not a 12-month price target: the market can deviate from fair value for years (the 1-year forecast shows the 12-month price interval).",
            "What one share seems to be worth based on the company's cash, profits, dividends and similar companies. Different methods disagree, so they are averaged. It is a many-year estimate, not a 12-month price target: the market can stay away from \"fair value\" for years (the 1-year forecast shows where the price may be in 12 months).", "small")}
          ${(() => {     // the stars compare with the market's typical gap between price and value, not with this value alone
            const M = window.METRICS, st = window.SIMPLE.stars(r), mk = r.market === "HK" ? "Hong Kong" : "US", D = st && pct(st.D, 0);
            if (!st) return M.notBelieved(r) ? L.p(`No stars. ${M.wildWhy(r)[0]}.`, `No stars. ${M.wildWhy(r)[1]}.`, "small flag") : "";
            const t = st.usual === null ? [`price to fair value (${esc(st.unc)} uncertainty: 5 stars requires a ${D} discount)`, `price compared with value (${esc(st.unc)} uncertainty: 5 stars needs the price to be ${D} below the value)`]
              : [`price to fair value, relative to the typical ${mk} stock (${esc(st.unc)} uncertainty: 5 stars requires a price-to-value ratio ${D} below the typical stock's, not a price ${D} below the value itself)`, `price compared with value, next to the typical ${mk} share (${esc(st.unc)} uncertainty: 5 stars needs it to be ${D} cheaper than the typical share, not ${D} below the value itself)`];
            return `<p class="small"><span class="stars">${st.text}</span> ${L(...t)}</p>`; })()}
          ${(() => { if (!raw.fair_value_growth) return ""; const other = growthOn() ? raw.fair_value : raw.fair_value_growth, d = ((r.fair_value || {}).details || {}).dcf || {}, o = other && other.value ? `${money(other.value, ccy)} (${pct(other.upside, 0, true)} vs price)` : null;
            const g = growthOn() && isNum(d.cash_flow_start) ? [compact(d.cash_flow_start, ccy), pct(d.growth_start, 0), d.years_held, pct(d.growth_terminal, 1), pct(d.discount_rate, 1), pct(d.discount_rate_cautious, 1)] : null;
            return L.p(`<b>Valuation method: ${VM(growthOn())}</b>${o ? ` · under the ${VM(!growthOn())} method: ${o}` : ""}.${g ? ` The DCF starts from free cash flow of ${g[0]} a year, growing ${g[1]} a year for ${g[2]} years before fading to ${g[3]}, discounted at ${g[4]} a year (Cautious method: ${g[5]}).` : ""} Change the method on the <a href="#vm-card">Score tab</a>.`,
              `<b>Value method: ${VM(growthOn())}</b>${o ? ` · with the ${VM(!growthOn())} method: ${o}` : ""}.${g ? ` Its cash-flow value starts from ${g[0]} a year, growing ${g[1]} a year for ${g[2]} years and then slowing to ${g[3]}, turned into today's money at ${g[4]} a year (Cautious method: ${g[5]}).` : ""} Change it on the <a href="#vm-card">Score tab</a>.`, "small"); })()}
          ${fv.value ? `<div class="stat"><div class="label">${L("Weighted fair value", "Average value of the methods (weighted)")}</div><div class="value">${money(fv.value, ccy)}</div><div class="${window.METRICS.notBelieved(r) ? "muted" : cls(fv.upside)}">${pct(fv.upside, 1, true)} ${L("vs price", "compared with the price")}</div>
            ${isNum(fv.upside_vs_market) ? `<div class="muted small">${L(`${pct(fv.upside_vs_market, 1, true)} relative to the typical ${esc(r.market)} stock (median gap ${pct(Math.exp(fv.market_median_gap) - 1, 0, true)})${window.METRICS.notBelieved(r) ? "" : "; the scorecard uses this relative figure"}.`, `${pct(fv.upside_vs_market, 1, true)} compared with the typical ${esc(r.market)} stock, whose value is usually ${pct(Math.exp(fv.market_median_gap) - 1, 0, true)} from its price${window.METRICS.notBelieved(r) ? "" : "; the score uses this comparison"}.`)}</div>` : ""}</div>${window.METRICS.debtAsZero(r) ? L.p(...window.METRICS.DEBT.value, "small flag") : ""}` : window.METRICS.valueUnknown(r) ? `<p class="muted">${window.METRICS.valueWhy(r)}.</p>` : `<p class="muted">${L("Insufficient financial data for a fair value.", "We don't have enough company numbers to work out a value.")}</p>`}
          <table style="margin-top:10px"><thead><tr><th>${L("Model", "Method")}</th><th class="num">${L("Value per share", "Value of one share")}</th><th class="num">${L("Weight", "Its share in the average")}</th></tr></thead><tbody>
          ${Object.entries(fv.models || {}).map(([k, v]) => { const n = { dcf: ["Discounted cash flow (Eq 6)", "Future cash, in today's money (Eq 6)"], residual_income: ["Residual income (Eq 8)", "What it owns plus extra profits (Eq 8)"], ddm: ["Dividend discount (Eq 7)", "Future dividends, in today's money (Eq 7)"], multiples: ["Peer multiples (Eq 10)", "Priced like similar companies (Eq 10)"] }[k] || [k, k];
            return `<tr><td>${L(esc(n[0]), esc(n[1]))}</td>
            <td class="num">${money(v, ccy)}</td><td class="num">${fv.weights && fv.weights[k] !== undefined ? pct(fv.weights[k], 0) : `<span class="muted">${L("excluded", "left out")}</span>`}</td></tr>`; }).join("")}
          </tbody></table>
          ${(() => {     // honest notes: models left out, missing figures, and what the gap means at today's prices
            const notes = [], NAMES = { dcf: ["discounted cash flow", "future cash"], residual_income: ["residual income", "what it owns plus extra profits"], ddm: ["dividend discount", "future dividends"], multiples: ["peer multiples", "similar companies"] };
            const used = Object.keys(fv.weights || {}).length, last = ((r.financials || {}).years || []).slice(-1)[0] || {}, us = r.market === "US" ? "US" : "Hong Kong";
            if ((fv.excluded_as_outlier || []).length) { const nm = (q) => esc(fv.excluded_as_outlier.map((k) => (NAMES[k] || [k, k])[q]).join(", ")); notes.push(L(`Excluded as an outlier (more than 3 times away from the other models): ${nm(0)}.`, `Left out because it was more than 3 times away from the other methods: ${nm(1)}.`)); }
            if (fv.value && used < 2) notes.push(L(`Based on only ${used} valuation model${used === 1 ? "" : "s"}: interpret with extra caution.`, `Based on only ${used} way${used === 1 ? "" : "s"} of valuing it: treat it with extra care.`));
            if (!r.financial && !isNum(last.revenue)) notes.push(L("No revenue on file for the latest year, so some criteria (margins, growth) are missing.", "We don't have its sales for the latest year, so some checks (margins, growth) are missing."));
            if (!r.financial && r.dcf_steps && r.dcf_steps.model === "fcff") notes.push(L("No operating profit on file, so the DCF uses the simpler free-cash-flow form, which is less reliable for fast growers.", "We don't have its operating profit, so the cash-flow value uses a simpler method, which is less reliable for fast-growing companies."));
            if (isNum(fv.market_median_gap) && fv.market_median_gap < -0.15 && !window.METRICS.notBelieved(r)) notes.push(L(`At current interest rates most ${us} stocks appear overvalued by these models (the median one by ${pct(Math.exp(fv.market_median_gap) - 1, 0, true)}), so interpret the gap relative to that; the score does.`, `At today's interest rates most ${us} stocks look expensive by these formulas (the typical one is ${pct(Math.exp(fv.market_median_gap) - 1, 0, true)}), so compare with that rather than reading the gap on its own: the score does.`));
            return notes.length ? `<div class="small" style="margin-top:8px"><b>${L("Notes on this value:", "Good to know about this value:")}</b><ul>${notes.map((n) => `<li>${n}</li>`).join("")}</ul></div>` : "";
          })()}
          ${L.p(`Financial statements: ${esc(r.fundamentals_source || "n/a")}${r.fiscal_year_end ? ", fiscal year ending " + esc(L.days(r.fiscal_year_end)) : ""}${r.reporting_currency && r.reporting_currency !== ccy ? `, reported in ${esc(r.reporting_currency)} (converted at ${num(r.fx_reporting_to_trading, 4)})` : ""}.`,
            `Company accounts from: ${esc(r.fundamentals_source || "n/a")}${r.fiscal_year_end ? ", for the business year ending " + esc(L.days(r.fiscal_year_end)) : ""}${r.reporting_currency && r.reporting_currency !== ccy ? `, written in ${esc(r.reporting_currency)} and converted at ${num(r.fx_reporting_to_trading, 4)}` : ""}.`, "small muted")}
        </div>`}`;
      window.PRO.stockCard(el.querySelector("#pro-card"), r, raw);
      // the years don't all fit on a phone: the newest one is in view first, the older ones are to the left
      setTimeout(() => {
        const t = el.querySelector("#report-card table"), w = t && t.parentElement, h = w && w.previousElementSibling;
        if (!w || !(w.scrollWidth > w.clientWidth + 1)) return;
        w.scrollLeft = w.scrollWidth;
        if (h && h.classList.contains("swipe-hint")) h.innerHTML = "← Swipe the table sideways for earlier years";
      }, 60);
    },
    async score(el, me) {
      const { r, raw } = me, sc = r.scorecard, ccy = r.currency, mm = await loadMarket(r.market);
      el.innerHTML = `
      <div class="card" id="score-card"><h2>${L("Scorecard", "Score, point by point")}: ${num(sc.score, 1)} / 100</h2>
        ${C.limited(sc) ? L.p(...C.limited(sc)) : ""}
        ${window.METRICS.oldScore(r) ? L.p(...window.METRICS.oldScore(r), "small flag") : ""}
        ${sc.sections.map((s) => `<h3>${esc(s.section)} <span class="grade g-${window.SIMPLE.grade(s.score / s.max)}"><b>${window.SIMPLE.grade(s.score / s.max)}</b></span> <span class="muted small">${num(s.score, 1)} / ${s.max}${s.data_available === 0 ? L(" · nothing here could be scored, so it gets half of the points (neutral)", " · nothing here could be scored, so it gets half of the points: neither good nor bad") : s.data_available < 1 ? L(` · data for ${pct(s.data_available, 0)} of points (rescaled)`, ` · we had data for ${pct(s.data_available, 0)} of these points (the rest is scaled up)`) : ""}</span></h3>
          <div class="small muted">${window.PLAIN.both(window.PLAIN.SECTION_PLAIN[s.section])}</div>
          ${isNum(s.before) ? `<div class="flag small">${L(...window.METRICS.softWhy(r, s))}</div>` : ""}
          <div class="bar"><span style="width:${(s.score / s.max * 100).toFixed(1)}%"></span></div>
          <table class="small" style="margin-top:6px"><tbody>${s.criteria.map((c) => {
            const q = window.METRICS.roe(r), empty = window.METRICS.ROE_POINTS.includes(c.criterion) && !q.ok && q.value !== null && isNum(c.points);      // points from a ROE that says nothing
            const wild = window.METRICS.VALUE_POINTS.includes(c.criterion) && window.METRICS.notBelieved(r) ? window.METRICS.wildWhy(r) : null;      // or from a value that isn't believed
            const k = window.PLAIN.CRITERIA[c.criterion], d = window.WORDS ? window.WORDS.crit(c.criterion, c.description) : [c.description, c.description];
            return `<tr><td>${k ? L(esc(k[0]), esc(k[1])) : esc(c.description)}<div class="muted" style="font-size:12px">${L(esc(d[0]), esc(d[1].replace(/\s*\(Eq [^)]*\)/g, "")))}</div>${empty ? `<div class="flag" style="font-size:12px">${L(`Its return on equity is ${q.say[0]}, so don't rely on these points.`, `Its return on shareholders' money is ${q.say[1]}, so don't rely on these points.`)}</div>` : ""}${wild && c.criterion === "fair_value_upside" ? `<div class="flag" style="font-size:12px">${L(...wild)}.</div>` : ""}</td><td class="num" style="white-space:nowrap">${!isNum(c.points) ? `<span class="muted">${wild ? L("not counted", "not counted") : L("no data", "no data")}</span>` : num(c.points, 1) + " / " + c.max}</td></tr>`;
          }).join("")}</tbody></table>`).join("")}
        <p class="small">${Object.entries(window.PLAIN.RATING_PLAIN).map(([k, v]) => `<b>${esc(k)}</b>: ${window.PLAIN.both(v)}`).join("<br>")}</p>
        ${L.p("The label is a function of the score alone, as the whole number shown: Strong Buy 75–100, Buy 60–74, Hold 45–59, Reduce 30–44, Avoid 0–29. What the points cannot show limits the score itself: at most 74 when the probability of outperforming cash is below 55% or a red flag is raised; at most 59 when the expected return does not exceed cash, for leveraged and inverse funds, and when it traded on fewer than 30 of the last 60 days; at most 29 when it traded on fewer than 6 of them, or when both the distress and the manipulation flags are raised.",
          "The label comes only from the score, as the whole number shown: Strong Buy 75–100, Buy 60–74, Hold 45–59, Reduce 30–44, Avoid 0–29. A higher score never gets a worse label. Some things the points can't show put a limit on the score itself. At most 74: the chance of beating a safe deposit is below 55%, or there is a warning. At most 59: a safe deposit is expected to earn as much, or it is a fund with built-in borrowing or one that bets on falls, or it was traded on fewer than 30 of the last 60 days. At most 29: it was traded on fewer than 6 of them, or both the bankruptcy and the dressed-up-profits warnings are on.", "small muted")}
      </div>
        ${r.is_etf ? "" : `<div class="card" id="vm-card"><h2>${L("Valuation method", "Which value method?")}</h2>${valueSwitch(!!raw.scorecard_growth)}</div>`}
      <div class="card" id="methods-card"><h2>${L(`All ${window.EQUATIONS.length} methods: results for ${esc(r.symbol)}`, `All ${window.EQUATIONS.length} methods for ${esc(r.symbol)}, in plain words`)}</h2>
        ${window.SIMPLE.coverageLine(r)}
        <p class="small">📘 <a href="#/math/${encodeURIComponent(r.id)}">${L(`Derivations step by step, using ${esc(r.symbol)}'s own figures`, `Learn how these numbers are calculated, step by step, using ${esc(r.symbol)}'s own figures`)}</a>.</p>
        <details><summary class="expand">${L(`Show every method and its result for ${esc(r.symbol)}`, `Show every method and what it says about ${esc(r.symbol)}`)}</summary>
        ${L.p(`Each row gives the method, its result for this ${r.is_etf ? "fund" : "stock"}, and (behind "show the math") the formula and its source.`,
          `Each line says what the method checks, what it found for this ${r.is_etf ? "fund" : "stock"}, and (behind "show the math") the formula and its source.`, "small")}
        ${equationTable(r, ccy)}</details>
      </div>
      <div class="card" id="model-card"><details><summary class="expand">${L(`Model performance in the ${esc(r.market)} market`, `For the curious: how well the model did in the ${esc(r.market)} market`)}</summary>${trackTable(mm)}</details></div>
      ${r.errors && r.errors.length ? `<div class="card"><details><summary>${L(`Data notes (${r.errors.length})`, `Notes about the data (${r.errors.length})`)}</summary>${r.errors.map((e) => `<div class="small mono">${window.WORDS ? window.WORDS.show(e) : esc(e)}</div>`).join("")}</details></div>` : ""}`;
      bindValueSwitch(el);
    },
  };

  function etfCard(r) {
    const e = r.etf || {}, st = r.short_term || {}, fc = r.forecast, lv = isNum(e.leverage) ? (e.leverage > 0 ? "+" : "") + e.leverage + "x" : "", inv = isNum(e.leverage) && e.leverage < 0;
    return `<div class="card"><h2>${L("ETF profile", "About this fund")}</h2>
      <table class="small"><tbody>
        <tr><td>${L("Exposure", "What it holds")}</td><td>${esc(e.category || "–")}</td></tr>
        <tr><td>${L("Structure", "Type")}</td><td>${e.leveraged_inverse ? `<span class="flag">${lv ? L(lv + " daily ", lv + " a day ") : ""}${inv ? T("inverse_etf", "inverse fund") : T("leveraged_etf", "leveraged fund")}</span>` : L("Unleveraged fund (no daily reset)", "Plain fund (no daily-reset leverage)")}</td></tr>
        ${e.leveraged_inverse && isNum(e.decay_1y) ? `<tr><td>${T("volatility_decay", "Volatility decay")} (Eq 80)</td><td>${L(`about ${pct(e.decay_1y, 0)} a year / ${pct(e.decay_1m, 1)} a month from daily resets if the index ends unchanged`, `about ${pct(e.decay_1y, 0)} a year / ${pct(e.decay_1m, 1)} a month lost from starting again every day, if the index ends where it started`)}</td></tr>` : ""}
        <tr><td>${T("beta", "Beta")} ${L(`to ${r.market === "HK" ? "the Hang Seng Index" : "the S&P 500"}`, `(how strongly it follows ${r.market === "HK" ? "the Hang Seng Index" : "the S&P 500"})`)}</td><td>${num((r.signals || {}).beta, 2)}</td></tr>
        <tr><td>${T("trading_cost", "Round-trip transaction cost", "Cost to buy and later sell")}</td><td>${pct(st.round_trip_cost, 2)}${r.market === "HK" ? L(" (no stamp duty on ETFs)", " (no stamp duty on ETFs)") : ""}</td></tr>
        <tr><td>${T("volatility", "Annualized volatility (1-year forecast)", "Usual yearly swing (1-year forecast)")}</td><td>${pct(fc.volatility.sigma_1y, 0)}</td></tr>
      </tbody></table>
      ${L.p("An ETF has no company accounts, so fair-value and accounting criteria don't apply. Its expected return starts from the return required for its market risk (beta); the cross-sectional stock model is not applied.",
        "A fund has no company accounts, so the value and accounts checks don't apply. Its expected return starts from what investors ask for its market risk (its beta), and the stock-ranking model is not used for it.", "small")}
      ${L.p("Excluded: the management fee (usually 0.03-1% a year, higher for leveraged funds), already reflected in the price day by day, and the tracking difference against the index.",
        "Not included: the fund's yearly fee (usually 0.03-1%, higher for leveraged funds), which its price already includes a little every day, and small differences between the fund and its index.", "small muted")}</div>`;
  }
  // ---------------------------------------------------------------- stock page helpers
  const PRICE_BADGE = `<span class="pill pill-price"${L.attr("title", "Capital return only, excluding dividends", "The share price alone, without dividends")}>${L("Price only", "Price only")}</span>`;
  const TOTAL_BADGE = `<span class="pill pill-total"${L.attr("title", "Capital return plus dividends", "Price change plus dividends paid")}>${L("Total return (incl. dividends)", "With dividends")}</span>`;
  // a price of this stock with the decimals its price step needs (HK$0.005 steps -> 2.205)
  const pxf = (r, x) => (isNum(x) ? esc(r.currency || "") + " " + window.METRICS.price(r, x) : "–");
  // the last official close: what kind of price it is and when it was set
  function scoreRing(s, color) {
    const r = 50, c = 2 * Math.PI * r, f = Math.max(0, Math.min(1, s / 100));
    return `<svg class="score-ring" viewBox="0 0 120 120" role="img" aria-label="Score ${num(s, 0)} of 100">
      <circle cx="60" cy="60" r="${r}" fill="none" stroke="var(--border)" stroke-width="10"/>
      <circle cx="60" cy="60" r="${r}" fill="none" stroke="${color || "var(--bar)"}" stroke-width="10" stroke-linecap="round"
        stroke-dasharray="${(c * f).toFixed(1)} ${c.toFixed(1)}" transform="rotate(-90 60 60)"/>
      <text x="60" y="68" text-anchor="middle" font-size="28" font-weight="700" fill="var(--text-primary)">${num(s, 0)}</text></svg>`;
  }
  const catName = (c) => L(esc(c), esc((window.EQ_CAT_PLAIN || {})[c] || c));
  function equationTable(r, ccy) {
    const cats = [];
    window.EQUATIONS.forEach((e) => { if (!cats.includes(e.c)) cats.push(e.c); });
    const S = window.SIMPLE, res = S.results(r);
    return cats.map((c) => `<h3>${catName(c)}</h3><table class="small eq-table"><thead><tr><th style="width:34px">#</th><th style="width:34%">${L("Method", "Method (what it checks)")}</th><th>${L(`Result for ${esc(r.symbol)}`, `What it says about ${esc(r.symbol)}`)}</th><th class="num">${L("Value", "Number")}</th></tr></thead><tbody>
      ${window.EQUATIONS.filter((e) => e.c === c).map((e) => {
        const v = res[String(e.n)] || { status: "not available" };
        const ub = (window.USED_BY || {})[e.n], ubp = (window.USED_BY_PLAIN || {})[e.n] || ub, st = (S.STATUS_TITLE || {})[v.status] || [v.status, v.status];
        return `<tr><td>${e.n}</td><td><b>${L(esc(e.name), esc(e.np || e.name))}</b>${tierTag(e.n)}<div class="muted">${L(esc(e.pro || e.p || ""), esc(e.p || ""))}</div>${ub ? `<div class="small used-by">🏦 ${L(esc(ub), esc(ubp))}</div>` : ""}${lessonLink(e.n, r.id)}<details><summary class="small muted">${L("show the math", "show the math")}</summary><div class="mono">${esc(e.f)}</div><div class="small muted">Source: ${esc(e.src)}</div>${v.detail ? `<div class="small muted" style="margin-top:4px">${L("Technical detail:", "The numbers behind it:")}</div>${detailList(v.detail)}` : ""}</details></td>
          <td><span${L.attr("title", st[0], st[1])}>${S.STATUS_ICON[v.status] || ""}</span> ${S.explain(e.n, v, r)}</td><td class="num">${eqValue(e.n, v, ccy)}</td></tr>`;
      }).join("")}</tbody></table>`).join("");
  }
  function tierTag(n) {
    const t = (window.EQ_TIER || {})[n], i = (window.TIER_INFO || {})[t];
    return i ? `<span class="tier"${L.attr("title", i.text, i.ptext || i.text)}>${i.icon} ${L(esc(i.label), esc(i.plabel || i.label))}</span>` : "";
  }
  function lessonLink(n, id) {
    const l = window.SCHOOL && window.SCHOOL.lessonFor(n);
    return l ? `<div class="small"><a href="#/math/${encodeURIComponent(id || "")}/${l}">📘 ${L("Derivation step by step", "Learn it step by step")}</a></div>` : "";
  }
  function trackTable(mm) {
    if (!mm) return `<p class="muted">${L("No market model available.", "No model for this market yet.")}</p>`;
    if (mm.status !== "ok") return `<p class="muted">${esc(mm.status || "not available")}. ${L("Until sufficient history exists, forecasts rest on the required return (CAPM) and the time-series models only.", "Until there is enough history, forecasts rely only on the return investors normally require (CAPM) and the models of its own past prices.")}</p>`;
    const ev = mm.evaluation || {}, ic = ev.ic || {}, b = ev.band_80 || {}, ls = ev.long_short || {}, dm = ev.diebold_mariano || {};
    // a strategy is only judged on months in which the model really ranked stocks (at least 24 of them)
    const lsOk = isNum(ls.sharpe_annual) && (ic.n || 0) >= 24 && (ls.months || 0) >= 24;
    const sig = (mm.selected || []).length ? esc(mm.selected.join(", ")) : null;
    const none = L("none; the 1-year forecasts therefore rest mainly on the required return (CAPM)", "none, so the 1-year forecasts rest mainly on the return investors normally require (CAPM)");
    const few = ls.note ? esc(ls.note) : L("too few months with a real ranking to evaluate", "too few months with a real ranking to judge");
    const erpN = window.WORDS ? window.WORDS.tr(mm.erp_note || "") : [mm.erp_note || "", mm.erp_note || ""];
    return `${L.p("The model was replayed on past years it had not seen, as if used at the time. The rows show its ranking skill, whether its 80% intervals contained about 80% of outcomes, and whether a strategy based on it would have been profitable after adjusting for luck.",
        "In plain words: the model was replayed on past years it had not seen, as if it had been used back then. These rows show how good its rankings were, whether its \"80% likely\" ranges really held about 80% of the time, and whether a strategy based on it would have made money after correcting for luck.", "small")}
      <table class="small"><tbody>
      <tr><td>${L("Out-of-sample test years", "Test years the model had not seen")}</td><td class="num">${esc(ev.test_years || "–")} (${(ev.n_predictions || 0).toLocaleString()} ${L("stock-month forecasts", "monthly forecasts of single stocks")})</td></tr>
      <tr><td>${L("Signals used: t &gt; 3 and in the direction established by published research (Eq 53, 54, 60)", "Signals used: only those that passed a strict test (t &gt; 3) and point the way published research expects (Eq 53, 54, 60)")}</td><td class="num">${sig || none}</td></tr>
      <tr><td>${L("Information coefficient (Eq 53)", "How well its order of stocks matched what happened next (information coefficient, 0 = no skill, Eq 53)")}</td><td class="num">${num(ic.mean_ic, 3)} (t = ${num(ic.t_nw, 2)})</td></tr>
      <tr><td>${L("Out-of-sample R² (Eq 33)", "How much better than a simple guess (out-of-sample R², Eq 33)")}</td><td class="num">${pct(ev.r2_oos, 2)}</td></tr>
      <tr><td>${L("Diebold-Mariano test vs no skill (Eq 33)", "Is it really better than no skill? (Diebold-Mariano test, Eq 33)")}</td><td class="num">${num(dm.dm, 2)} (p = ${num(dm.pvalue, 3)})</td></tr>
      <tr><td>${L("80% interval failure rate, target 20% (Kupiec test, Eq 57)", "How often the result fell outside the \"80% likely\" range (should be 20%, Eq 57)")}</td><td class="num">${pct(b.fail_rate, 1)} ${b.pass === undefined ? "" : b.pass ? "✓ pass" : "✗ fail"}</td></tr>
      <tr><td>${L("Top-minus-bottom decile Sharpe ratio (Eq 30)", "Buying its best 10% and betting against its worst 10%: return for the risk (Sharpe, Eq 30)")}</td><td class="num">${lsOk ? `${num(ls.sharpe_annual, 2)} (${ls.months} months)` : few}</td></tr>
      <tr><td>${L("Deflated Sharpe probability (Eq 59)", "Chance that this result was skill, not luck (deflated Sharpe, Eq 59)")}</td><td class="num">${lsOk ? pct((ls.deflated_sharpe || {}).dsr, 0) : "–"}</td></tr>
      <tr><td>${L("Market equity risk premium (Eq 40)", "Extra yearly return this market is expected to pay over a safe deposit (Eq 40)")}</td><td class="num">${pct(mm.erp, 2)}</td></tr>
    </tbody></table>${L.p(`${esc(erpN[0])}. Walk-forward validation: every model was estimated only on data available before each test year.`, `${esc(erpN[1])}. Every model learned only from data that was available before each test year (this is called walk-forward).`, "small muted")}
      ${L.p("<b>Interpret as upward-biased (survivorship bias).</b> The test tracks currently listed companies backwards in time. Companies that shrank, were acquired or went bankrupt are missing because free data does not retain them; the survivors are by construction the companies that did well, so any test on them overstates real performance. The signals most distorted by this, company size and trading volume, are disabled, and every other signal may be used only in the direction established by published research. Institutional investors avoid the problem with licensed point-in-time databases that retain delisted companies (e.g. CRSP).",
        "<b>Read these numbers as too good, not as a promise (survivorship bias).</b> The test follows today's listed companies back in time. Companies that shrank, were taken over or went bust are missing, because free data doesn't keep them. The survivors are, by definition, the companies that did well, so any test on them looks better than real life. The signals this distorts most, company size and trading volume, are switched off, and every other signal may only be used in the direction published research found. Professional funds avoid the problem with paid \"point-in-time\" databases that keep companies that left the market (for example CRSP).", "small flag")}`;
  }
  // the answer in a few words, from the same figures as the tables below it
  function verdict(us, hk) {
    // every word follows the figures of the tables below it: the test against a simple guess, the share inside the range, and the test of the range
    const M = [["the US", us], ["Hong Kong", hk]].filter(([, m]) => m && m.status === "ok" && m.evaluation), R = M.filter(([, m]) => isNum((m.evaluation.band_80 || {}).fail_rate));
    const dm = (m) => m.evaluation.diebold_mariano || {}, T = M.filter(([, m]) => isNum(dm(m).pvalue)), sure = ([, m]) => dm(m).pvalue < 0.05, up = ([, m]) => m.evaluation.r2_oos > 0;
    if (!R.length || !T.length) return "";
    const both = (xs) => xs.map(([n]) => n).join(" and "), good = T.filter((x) => sure(x) && up(x)), worse = T.filter((x) => sure(x) && !up(x)), same = T.filter((x) => !sure(x));
    const say = [[good, "better than", "reliably better than"], [same, "no better than", "no better than"], [worse, "worse than", "worse than"]].filter(([xs]) => xs.length);
    const picks = (i, guess) => say.map((g) => `${g[i]} ${guess} in ${both(g[0])}`).join(" and ");
    const rng = (unit) => R.map(([n, m], i) => `${pct(1 - m.evaluation.band_80.fail_rate, 0)}${i ? "" : unit} in ${n}`).join(" and "), near = R.every(([, m]) => Math.abs(0.2 - m.evaluation.band_80.fail_rate) <= 0.05), no = R.filter(([, m]) => m.evaluation.band_80.pass === false);
    const yes = !good.length ? "No." : good.length === T.length ? "Yes." : "Only in part.";
    const how = T.map(([n, m]) => { const e = m.evaluation, k = `${n.replace("the ", "")}: R² ${pct(e.r2_oos, 2)}, p ${dm(m).pvalue < 0.001 ? "below 0.001" : "= " + num(dm(m).pvalue, 3)}`, none = !(m.selected || []).length;
      return [k + (none ? "; no signal is validated, so the 1-year forecasts there carry no stock-selection view" : ""), k + (none ? "; no clue passed the test, so the site does not claim to know which shares will win there" : "")]; });
    return `<div class="card plain" id="verdict">${L.p(`<b>${yes} The 1-year stock-selection forecasts were ${picks(1, "a no-skill benchmark")}.</b> The 80% intervals were ${near ? "close to nominal" : "off target"}: they contained ${rng(" of past outcomes")}.`,
      `<b>${yes} At picking which shares would do best over a year, the forecasts were ${picks(2, "a simple guess")}.</b> The ranges called "80% likely" were ${near ? "nearly right" : "not right"}: the price ended inside them ${rng(" of the time")}.`)}
      <details class="small"><summary>${L("The tests behind this verdict", "How we know this")}</summary>
        ${L.p(`Out-of-sample R² against a no-skill benchmark and the Diebold-Mariano test (p below 0.05 = a reliable difference). ${how.map((x) => x[0]).join(". ")}.${no.length ? ` The formal test of the 80% intervals still rejects them in ${both(no)}.` : ""} Short-horizon direction is close to random; see the tables of the short-horizon models.`,
          `We replayed the forecasts on past years and compared them with a simple guess. R² is how much of the later price moves they explained, over 0% = better than the guess; p under 0.05 means the difference is too big to be luck. ${how.map((x) => x[1]).join(". ")}.${no.length ? ` A strict test also finds that the ranges in ${both(no)} miss 80% by more than luck would.` : ""} Which way a price goes in the next days is close to a coin flip: see the short-term tables below.`)}</details></div>`;
  }
  // ------------------------------------------------------------------ method & track pages
  // a short list of contents for the long pages
  const toc = (xs) => `<nav class="card toc small" aria-label="On this page"><b>${L("On this page", "On this page")}</b><ul>${xs.map(([id, t]) => `<li><a href="#${id}">${t}</a></li>`).join("")}</ul></nav>`;
  async function methodPage(box) {
    await Promise.all([need("score"), loadIndex()]);
    const cats = [];
    window.EQUATIONS.forEach((e) => { if (!cats.includes(e.c)) cats.push(e.c); });
    const n = Object.values(window.EQ_TIER || {}), cnt = (k) => n.filter((x) => x === k).length;
    const meta = state.meta || {}, counts = { US: 0, HK: 0, ETF: 0 }, rf = meta.risk_free || {};
    (state.index || []).forEach((x) => { counts[x.m] = (counts[x.m] || 0) + 1; if (x.t === "ETF") counts.ETF += 1; });
    const stat = (a, b, v, s) => `<div class="stat"><div class="label">${L(a, b)}</div><div class="value" style="font-size:18px">${v}</div>${s ? `<div class="muted small">${s}</div>` : ""}</div>`;
    box.innerHTML = `<h1>${L("Method & equations", "How it works")}</h1>
      ${toc([["m-now", L("The site today", "The site today")], ["m-steps", L("Methodology", "How the numbers are made, step by step")]].concat(cats.map((c, i) => ["m-c" + i, catName(c)])))}
      <div class="card" id="m-now"><h2>${L("The site today", "The site today")}</h2><div class="grid g4">
        ${stat("Securities covered", "Stocks and ETFs covered", (state.index || []).length.toLocaleString(), L(`US ${counts.US} · HK ${counts.HK} · incl. ${counts.ETF} ETFs`, `US ${counts.US} · HK ${counts.HK} · of which ETFs ${counts.ETF}`))}
        ${stat("Last model run", "Last full update", esc(C.siteTime(meta.generated_utc)), isNaN(Date.parse(meta.generated_utc)) ? "" : C.ago(meta.generated_utc))}
        ${stat("Risk-free rate, 1 year", "Safe interest rate, 1 year", `US ${pct(rf.US, 2)} · HK ${pct(rf.HK, 2)}`)}
        ${stat("Coverage stage", "What is covered so far", meta.phase === "all" ? L("All listed stocks", "All listed stocks") : meta.phase === "phase1" ? L("Largest stocks (phase 1)", "The largest companies (first stage)") : esc(meta.phase || "–"))}</div>
        ${L.p("All figures come from a quantitative model on public data, refreshed after each market close; prices and quick-trade scores every few minutes while the market trades. Forecasts are probability intervals, not guarantees, and this is not investment advice. Short-horizon volatility intervals are validated on the <a href=\"#/track\">Track record</a> page; short-horizon direction is close to random.",
          "Every number on this site is worked out by a computer model from public data and is refreshed after each market close. Prices and quick-trade scores also change every few minutes while the market is open. The forecasts are ranges and odds, not promises, and this is not investment advice. How well the short-term ranges (how much prices swing) hold up is shown honestly on the <a href=\"#/track\">Track record</a> page; which way prices go in the short term is close to a coin flip.", "small")}</div>
      <div class="card" id="m-steps"><h2>${L("Methodology", "How it works, step by step")}</h2>
      <ol>
        ${L.li("<b>Data (after each market close, free, no API keys):</b> prices from Yahoo Finance's public chart service (a Hong Kong day Yahoo drops again is kept from the night before; fund prices of December 18 and 21, 2026 come from HKEX's daily quotations); company announcements from SEC EDGAR and HKEXnews, with Hong Kong ex-dividend dates; US financial statements from SEC EDGAR (exact filing dates); HK statements from Yahoo plus HKEX results announcements (exact release times, report text); director dealings (HKEX), insider transactions (SEC), short selling (FINRA, HKEX, SFC), option-implied volatility (HKEX), interest rates (US Treasury, HKMA), factor returns (Kenneth French) and country risk (Damodaran).",
          "<b>Collect the numbers (after each market close, free):</b> share prices from Yahoo Finance (when it loses a Hong Kong day it already had, the site keeps the one from the night before; the Hong Kong fund prices of December 18 and 21, 2026 come from the exchange's own daily file); official company news from the US regulator and the Hong Kong exchange, with the days Hong Kong dividends leave the price; US company accounts from the US regulator (SEC EDGAR, with the exact dates they came out); Hong Kong accounts from Yahoo and from the exchange's results announcements (exact times and the report text); what directors buy and sell (HKEX, SEC); how many shares are bet against (FINRA, HKEX, SFC); how much movement the options market expects (HKEX); interest rates (US Treasury, HKMA); styles of investing (Kenneth French); and country risk (Damodaran).")}
        ${L.li("<b>Point-in-time panel:</b> for every stock and month, features use only information that was public on that date.",
          "<b>No peeking:</b> for every stock and month, only facts that were public on that day are used. Example: a result published in March can't be used to \"predict\" February.")}
        ${L.li("<b>Cross-sectional models per market:</b> a signal is admitted only if its information coefficient has a Newey-West t-statistic above 3 in the training data <i>and</i> the sign established by published research (an economic prior fixed in advance). Company size and trading volume are never used: with free data (today's constituents followed backwards) they mostly measure survivorship bias. Fama-MacBeth, elastic net, gradient-boosted trees and a neural network are combined by out-of-sample accuracy (Bates-Granger) and validated walk-forward.",
          "<b>Learn which clues matter, in each market:</b> a clue is used only if it passed a strict test on past data (a t-value above 3) <i>and</i> points the way published research found, decided in advance. Company size and trading volume are never used, because with free data (which follows today's companies back in time) they mostly show which companies survived. Four models (Fama-MacBeth, elastic net, boosted trees and a neural network) are mixed: the more accurate each was on data it had not seen, the more it counts. They are tested year by year on years they had not seen (walk-forward).")}
        ${L.li("<b>Per security:</b> valuation (DCF, residual income, dividend discount, multiples), quality scores, volatility models, regimes and jumps.",
          "<b>Look at each share:</b> what it is worth (four methods: future cash, extra profits, dividends, similar companies), how healthy the company is, how bumpy its price is, whether it is in a calm or nervous phase, and its sudden jumps.")}
        ${L.li("<b>Black-Litterman</b> combines the required return with each model's view, weighted by its measured out-of-sample calibration. <b>Monte Carlo</b> simulation converts it into a 1-year price distribution.",
          "<b>Mix the opinions (Black-Litterman)</b>: start from the return investors normally require and add each model's opinion, as much as it earned on data it had not seen. <b>Simulate (Monte Carlo)</b>: turn that into thousands of possible futures for the next year.")}
        ${L.li("<b>Scorecard, rating and position size</b> follow the fixed rules shown on each stock page.",
          "<b>Score, rating and how much to buy</b> follow fixed rules, shown on each share's page.")}
        ${L.li("<b>Short horizon (1 day to 1 month):</b> GJR-GARCH-t, GARCH-t, HAR and EWMA volatility forecasts are each evaluated on the last two years out of sample (QLIKE loss) and combined with the weights they earned; Hong Kong stocks with listed options also use near-month implied volatility. Paths are simulated from each stock's own past standardized daily shocks (filtered historical simulation), retaining their minimum, which gives the margin-call probability for the leverage check. For US stocks and ETFs, a fifth, forward-looking model multiplies the VIX (the options market's 30-day forecast for the market) by the stock's beta and adds its own volatility; it receives weight only if it forecast better out of sample.",
          "<b>The next day to a month:</b> four models of how bumpy prices will be (GJR-GARCH, GARCH, HAR and EWMA) are each tested on two years of days they had not seen, and the better ones count more. Hong Kong shares with options also use how much movement the options market expects soon. Thousands of short price paths are then drawn from each share's own past daily moves, keeping their lowest point, which gives the chance of a margin call in the leverage check. For US shares and funds a fifth model looks ahead: the VIX (the options market's 30-day forecast for the whole market) times how strongly the share follows the market, plus its own swings; it counts only if it forecast better in the honest test.")}
        ${L.li("<b>Data gaps:</b> when an input is missing, fallbacks are applied first: SEC tags selected year by year, revenue from alternative fields or the company's own announcement, shorter estimation windows, EWMA-filtered shocks, annual instead of half-yearly surprises. A method that cannot apply (e.g. a bankruptcy score for a bank) is marked \"not applicable\" with the reason, never imputed.",
          "<b>When something is missing:</b> the site first tries other sources: other lines of the SEC accounts, sales from the company's own announcement, a shorter history, simpler ways to measure swings, yearly instead of half-yearly surprises. If a method really can't be used (for example, a bankruptcy test made for factories, on a bank), it says \"doesn't apply\" and why. It never guesses.")}
        ${L.li("<b>ETFs:</b> without company accounts, they are assessed on prices, risk and costs with their own beta and scorecard; leveraged and inverse funds receive the daily-reset decay (Eq 80) and are never recommended for portfolios.",
          "<b>Funds (ETFs):</b> a fund has no company accounts, so it is judged on its price, risk and costs, with its own scorecard. Funds that use borrowed money or bet on falls (leveraged and inverse funds) also get their slow yearly loss worked out (Eq 80), and the site never suggests them for a portfolio.")}
        ${L.li("<b>When to sell</b> (every stock page, computed in the browser): seven exit plans are evaluated on the same simulated paths (the short-horizon model above for 1 day to 1 month, the 1-year model for longer), on randomly sampled real days, on the stock's worst stretch and on every start date in its real history. Orders fill realistically: a stop or take-profit when the day's high or low touches it, at the open after a gap. The simulated day's gap uses the stock's measured overnight share of variance; its high and low follow the Brownian bridge between open and close. Exits pay the market's selling cost (stamp duty included in Hong Kong). A calibration check recomputes the probabilities for every past day and compares them with outcomes.",
          "<b>When to sell</b> (on every share's page, worked out in your own browser): seven selling plans are tried on the same simulated futures (the short-term model for 1 day to 1 month, the 1-year model for longer), on randomly picked real days, on the share's worst stretch and on every start day in its real history. Orders fill the way they really do: a stop or a target when the day's high or low touches it, or at the opening price if the price jumped overnight. The simulated opening jump uses how much of this share's movement really happens overnight, and the day's high and low are drawn realistically between the opening and closing price. Selling costs (with stamp duty in Hong Kong) are taken off. Finally, the chances are worked out again for every past day and compared with what really happened.")}
      </ol>
      ${L.p("<b>Valuation safeguards:</b> cost of equity ≥ risk-free rate + 3%; discount rate ≥ risk-free rate + 2% (heavily indebted companies with cheap debt would otherwise be discounted below government yields); DCF terminal growth ≥ 3 percentage points below the discount rate; residual income omitted when book value is too small to anchor a value (e.g. after heavy buybacks); dividend model only when dividends are 40–100% of earnings; fair value scored relative to the market's median gap; a fair value more than 3 times the price is not counted as undervalued (no stars, and neutral marks, half of the points, for valuation).",
        "<b>Safety limits when valuing a company:</b> shareholders are assumed to want at least 3% a year more than a safe interest rate; future money is turned into today's money at a rate at least 2% above that safe rate (otherwise a company full of cheap loans would look too valuable); growth in the far future is at least 3 percentage points below that rate; the \"what it owns plus extra profits\" method is skipped when what it owns on paper is very small (for example after buying back lots of its own shares); the dividend method is used only when dividends are 40–100% of profit; the value is scored against the usual gap in its market; and a value of more than 3 times the price isn't counted as cheap (no stars, and half of the points for cheapness: neither good nor bad).", "small")}
      ${L.p("<b>Two valuation methods (user-selectable):</b> both use the value-driver form of the cash-flow model (McKinsey, <i>Valuation</i>; Damodaran): free cash flow = after-tax operating profit × (1 − growth ÷ return on new capital), so reinvestment is limited to what growth requires. <i>Cautious</i> (default) starts midway between the latest and the 3-year median operating profit, fades growth toward the long-run rate each year and lets the current return on capital fade until half of its spread over the discount rate remains (at most 30%). <i>Growth-friendly</i> starts from the latest year, retains the past 3 years' revenue growth (capped at 25%) for 5 years before fading by year 10, retains three quarters of the spread (at most 40%), discounts with a beta that counts half of its excess above 1, and applies peer multiples to next year's earnings. When operating profit is unavailable, both revert to the free-cash-flow form. With three or more valuation models, one more than 3 times away from the others is excluded; Growth-friendly values above 10 times the price are excluded from its average as implausible. Both are scored against the market's typical gap under the same method, and only the fair-value criterion (10 of 100 points) differs, unless one of the values is more than 3 times the price. Select the method with the switch on the Rankings, stock, YouTube &amp; news and Invest my money pages.",
        "<b>Two ways to value a company, you choose:</b> both work out the cash the business can pay out: profit after tax × (1 − growth ÷ return on new money invested), so a company puts back only what its growth needs. <i>Cautious</i> (the default) starts halfway between the latest year's and the middle of the last 3 years' operating profit, slows growth every year toward the long-run rate, and lets today's high returns shrink until half of their advantage is left (at most 30%). <i>Growth-friendly</i> starts from the latest year, keeps the last 3 years' sales growth (at most 25% a year) for 5 years before slowing it down by year 10, keeps three quarters of the advantage (at most 40%), treats risk more gently (counts only half of the beta above 1), and compares with similar companies using next year's profits. If operating profit is missing, both use a simpler cash-flow method. When there are three or more values, one that is more than 3 times away from the others is left out, and Growth-friendly values above 10 times the price are left out as unbelievable. Both are scored against the market's usual gap, and only the value check (10 of the 100 points) differs, unless one of the values is more than 3 times the price. Choose with the switch on the Rankings, share, YouTube &amp; news and Invest my money pages.", "small")}
      <h3>${L("How advanced are these models?", "Are these the most advanced models?")}</h3>
      ${L.p("Banks' proprietary models are confidential and cannot be replicated exactly. This site uses the published versions that banks, regulators and funds developed or adopted: J.P. Morgan's RiskMetrics, the Basel Committee's Expected Shortfall and traffic-light backtest, the Federal Reserve's stress-testing approach, Moody's KMV default model, MSCI Barra-style risk decomposition, Goldman Sachs' Black-Litterman, and peer-reviewed factor and machine-learning research used by quantitative funds such as AQR. Every equation below carries a label:",
        "Banks keep their own models secret, so no website can copy them exactly. This site uses the published versions that banks, regulators and funds built or use: J.P. Morgan's RiskMetrics, the Basel Committee's Expected Shortfall and traffic-light test, the Federal Reserve's stress tests, Moody's KMV default model, MSCI Barra-style risk splits, Goldman Sachs' Black-Litterman, and tested university research used by computer-run funds such as AQR. Every equation below has a label:", "small")}
      <ul class="small">${Object.entries(window.TIER_INFO || {}).map(([k, i]) => `<li>${i.icon} <b>${L(esc(i.label), esc(i.plabel || i.label))}</b> (${cnt(k)}): ${L(esc(i.text), esc(i.ptext || i.text))}</li>`).join("")}</ul>
      ${L.p('Sophistication is not an objective in itself: a model earns weight in the forecasts only by forecasting better out of sample. Every equation links to a step-by-step derivation (<a href="#/math">Learn the math</a>).',
        'Being advanced isn\'t the goal in itself: a model only gets a say in the forecasts if it forecasts better on data it had not seen. Every equation links to a lesson that works it out step by step (<a href="#/math">Learn the math</a>).', "small")}
      ${L.p("<b>Limitations:</b> no model forecasts prices exactly; free data has gaps (delisted stocks are missing, so backtests of the 1-year ranking model are upward-biased: see survivorship bias on the Track record page; some HK reports can't be parsed). Every gap is disclosed on the stock page rather than filled with assumptions.",
        "<b>What it can't do:</b> no model can predict prices exactly. Free data has gaps: companies that left the stock market are missing, so the past tests of the 1-year model look better than real life (see survivorship bias on the Track record page), and some Hong Kong reports can't be read by the computer. Every gap is shown on the share's page instead of being filled with guesses.", "small muted")}</div>
      ${cats.map((c, i) => `<details class="card tool" id="m-c${i}"><summary><span class="tool-t"><h2>${catName(c)}</h2><span class="small muted">${((n) => L(`${n} method${n === 1 ? "" : "s"}`, `${n} method${n === 1 ? "" : "s"}`))(window.EQUATIONS.filter((e) => e.c === c).length)}</span></span><span class="btn" aria-hidden="true"><span class="t-open">Open</span><span class="t-close">Close</span></span></summary><div class="card"><table class="small stack"><thead><tr><th>#</th><th>${L("Method", "What it does")}</th><th>${L("Rationale", "Why it is used")}</th><th>${L("Institutional use", "Who uses it")}</th><th>Source</th></tr></thead><tbody>
        ${window.EQUATIONS.filter((e) => e.c === c).map((e) => `<tr><td>${e.n}</td><td><b>${L(esc(e.name), esc(e.np || e.name))}</b>${tierTag(e.n)}<div>${L(esc(e.pro || e.p || ""), esc(e.p || ""))}</div>${lessonLink(e.n, "")}<details><summary class="small muted">${L("show the math", "show the math")}</summary><div class="mono">${esc(e.f)}</div></details></td><td>${L(esc(e.why), esc(e.wp || e.why))}</td><td>${L(esc((window.USED_BY || {})[e.n] || ""), esc((window.USED_BY_PLAIN || {})[e.n] || (window.USED_BY || {})[e.n] || ""))}</td><td class="muted">${esc(e.src)}</td></tr>`).join("")}
      </tbody></table></div></details>`).join("")}`;
  }
  async function trackPage(box) {
    await Promise.all([loadIndex(), need("year"), need("board")]);
    const [us, hk] = await Promise.all([loadMarket("US"), loadMarket("HK")]);
    const ra = window.INVEST.rangeTrack;
    const lt = state.meta.live_track_record || {};
    const st = window.WORDS ? window.WORDS.tr(lt.status || "") : [lt.status || "", lt.status || ""];
    const H = (us) => [L(`${us ? "United States" : "Hong Kong"}: 1-year model, walk-forward backtest`, `${us ? "United States" : "Hong Kong"}: how the 1-year model did on past years it had not seen`),
      L(`${us ? "United States" : "Hong Kong"}: short-horizon models (1 day to 1 month)`, `${us ? "United States" : "Hong Kong"}: how the short-term models did (1 day to 1 month)`)];
    const D = L("Direction models", "Guessing which way prices will go");
    box.innerHTML = `<h1>${L("Track record", "Were the forecasts right?")}</h1>${verdict(us, hk)}
      ${window.SCOREBOARD.card(state.meta.scoreboard)}
      <div class="card"><h2>${L("Live track record", "How the forecasts turned out, live")}</h2>
      ${lt.status === "ok" ? L.p(`Forecasts issued one year ago: ${pct(lt.inside_80pct_band, 1)} of prices ended inside the 80% interval (target 80%); directional accuracy ${pct(lt.direction_hit_rate, 1)} (n = ${lt.n}).`,
          `Forecasts made one year ago: ${pct(lt.inside_80pct_band, 1)} of prices ended inside the "80% likely" range (it should be about 80%), and the direction was right ${pct(lt.direction_hit_rate, 1)} of the time (${lt.n} forecasts checked).`)
        : `<p class="muted">${L(`${esc(st[0])}${lt.first_archive ? ` (first archived forecast: ${esc(L.days(lt.first_archive))})` : ""}.`, `${esc(st[1])}${lt.first_archive ? ` (the first saved forecasts are from ${esc(L.days(lt.first_archive))})` : ""}.`)}</p>`}</div>
      <div class="card"><h2>${H(true)[0]}</h2>${trackTable(us)}</div>
      <div class="card"><h2>${H(true)[1]}</h2>${ra(us)}<h3>${D}</h3>${window.INVEST.shortTrack(us)}</div>
      <div class="card"><h2>${H(false)[0]}</h2>${trackTable(hk)}</div>
      <div class="card"><h2>${H(false)[1]}</h2>${ra(hk)}<h3>${D}</h3>${window.INVEST.shortTrack(hk)}</div>`;
  }

  // ------------------------------------------------------------------ the frame around every page: menus, colors, where the reader is
  const learnBtn = document.getElementById("learn-btn"), moreBtn = document.getElementById("more-btn");
  const MENUS = [[learnBtn, document.getElementById("learn-menu")], [moreBtn, document.getElementById("more-sheet")]];
  function menu(btn, on) { const m = MENUS.find(([b]) => b === btn)[1]; m.hidden = !on; btn.setAttribute("aria-expanded", on ? "true" : "false"); behind(!document.getElementById("more-sheet").hidden); }
  // while the sheet with more pages is open, the page behind it can be reached neither by a tap nor by the Tab key
  function behind(open) { document.body.classList.toggle("sheet-open", open); document.querySelectorAll(".skip, header.top, main, footer, #to-top").forEach((x) => { x.inert = open; }); }
  const closeMenus = () => MENUS.forEach(([b, m]) => { if (!m.hidden) menu(b, false); });
  MENUS.forEach(([b, m]) => { b.onclick = () => { const on = m.hidden; closeMenus(); menu(b, on); if (on) m.querySelector("a").focus(); }; });
  document.addEventListener("click", (e) => { MENUS.forEach(([b, m]) => { if (!m.hidden && !b.contains(e.target) && (!m.contains(e.target) || e.target === m)) menu(b, false); }); });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") MENUS.forEach(([b, m]) => { if (!m.hidden) { menu(b, false); b.focus(); } }); });
  addEventListener("resize", () => { if (!moreBtn.getClientRects().length) menu(moreBtn, false); });       // a wide window has no bottom bar and no sheet
  // light, dark or automatic (site/lang.js keeps the choice)
  const themeButtons = () => document.querySelectorAll("[data-theme-btn]").forEach((b) => { const on = b.dataset.themeBtn === L.theme(); b.classList.toggle("on", on); b.setAttribute("aria-pressed", on ? "true" : "false"); });
  document.addEventListener("click", (e) => { const b = e.target.closest && e.target.closest("[data-theme-btn]"); if (b) L.setTheme(b.dataset.themeBtn); });
  document.addEventListener("theme:change", themeButtons);
  themeButtons();
  // the page the reader is on is marked in both menus
  function mark(at) {
    const here = "#/" + (at.page === "home" ? "" : at.page);
    document.querySelectorAll(".mainnav a, .tabbar a, .sheet a").forEach((a) => { if (a.getAttribute("href") === here) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current"); });
    MENUS.forEach(([b, m]) => b.classList.toggle("here", !!m.querySelector("[aria-current]")));
  }
  function setTitle(t, whole) { document.title = whole ? t : t + " · Stock Price Prediction"; }
  document.addEventListener("click", (e) => {                 // the page that is already open: back to its top
    const a = e.target.closest && e.target.closest(".top a, .tabbar a, .sheet a");
    if (a && a.getAttribute("href") === (location.hash || "#/")) { closeMenus(); window.scrollTo({ top: 0, behavior: "smooth" }); }
    if (e.target.closest && e.target.closest("[data-search]")) { q.focus(); q.select(); }
  });
  const upBtn = document.getElementById("to-top");
  upBtn.onclick = () => window.scrollTo({ top: 0, behavior: "smooth" });

  // ------------------------------------------------------------------ where the reader was on each page: Back returns to the same place
  if ("scrollRestoration" in history) history.scrollRestoration = "manual";
  let spot = null, moving = true;
  const places = tabStore("places");
  window.addEventListener("scroll", () => { upBtn.hidden = window.scrollY < 2500; if (!moving && spot) places[spot] = Math.round(window.scrollY); }, { passive: true });
  window.addEventListener("pagehide", () => { measure(); keepTab("places", places); });
  // null: a page opened by a link. A number: the reader came back to it, and this is where they were
  function visit() {
    const k = history.state && history.state.k;
    if (k) { spot = k; return places[k] || 0; }
    spot = Date.now().toString(36) + Math.random().toString(36).slice(2, 7);
    try { history.replaceState({ k: spot }, ""); } catch (e) { /* a page saved to disk */ }
    return null;
  }
  // parts of a page arrive one after the other, so the place is kept for a moment, until the reader moves
  let held = null;
  function hold(y) {
    let n = 0;
    held = y;
    const evs = ["wheel", "touchstart", "keydown", "pointerdown"], stop = () => { n = 99; }, me = turn;
    evs.forEach((e) => window.addEventListener(e, stop, { once: true, passive: true }));
    const step = () => { if (n >= 15 || me !== turn) { evs.forEach((e) => window.removeEventListener(e, stop)); if (me === turn) { held = null; moving = false; } return; } n++; if (Math.abs(window.scrollY - held) > 2) window.scrollTo(0, held); setTimeout(step, 100); };
    step();
  }

  // ------------------------------------------------------------------ router
  const NAME = { home: "Stock rankings", quick: "Quick trades", experts: "YouTube & news", watch: "Watchlist", invest: "Invest my money", learn: "Beginner's guide", pro: "Think like a pro", math: "Learn the math", method: "Method & equations", track: "Track record", unknown: "Page not found" };
  // a page's main heading stands before its content has arrived, on a gray place of about its size
  function titled(box, name) { box.innerHTML = `<h1>${name}</h1><div><div class="card skel" style="height:70vh"></div></div>`; return box.lastElementChild; }
  // "On this page": a link to every part with a heading
  function contents(el) {
    const xs = [...el.querySelectorAll(".card > h2")].map((h, i) => { const c = h.parentElement; c.id = c.id || "part-" + i; return [c.id, h.innerHTML]; });
    el.insertAdjacentHTML("afterbegin", toc(xs));
  }
  const draw = {
    home: homePage,
    quick: async (box) => { const el = titled(box, "Quick trades"); await need("quick"); await window.QUICK.page(el); },
    experts: async (box) => { const el = titled(box, "YouTube &amp; news"); await Promise.all([need("news"), loadIndex()]); await window.EXPERTS.page(el); },
    watch: async (box) => { await loadIndex(); box.innerHTML = `<h1>Watchlist</h1><div></div>`; window.WATCH.page(box.lastElementChild, (ids) => ids.map((id) => state.byId().get(id)).filter(Boolean), (el, rows) => { el.innerHTML = `<p class="phone-only">${moreButton()}</p><div></div>`; drawList(el.lastElementChild, rows, {}); }); },
    invest: async (box) => { const el = titled(box, "Invest my money"); await Promise.all([need("year"), loadIndex()]); await window.INVEST.investPage(el); },
    learn: async (box) => { const el = titled(box, "Beginner's guide"); await need("learn"); el.innerHTML = window.PLAIN.guide(window.SIMPLE.proGuide()); contents(el); },
    pro: async (box) => { const el = titled(box, "Think like a pro"); await need("company", "news"); await window.PRO.page(el); contents(el); },
    math: async (box, at) => { const el = titled(box, "Learn the math"); await need("math"); await window.SCHOOL.page(el, at.arg); },
    method: methodPage,
    track: trackPage,
    unknown: noPage,
  };
  let turn = 0, again = null;                                // again(): the open page with another value method, without building it anew
  async function route() {
    const at = C.address(location.hash) || (turn ? null : { page: "unknown" });
    if (!at) return;                                          // "#something" while a page is open: a block of that page (openPart() goes there)
    const no = ++turn, stop = () => no !== turn;
    moving = true;
    const back = visit();
    closeMenus(); closeSuggest(); q.value = ""; mark(at);
    document.body.classList.remove("mini"); document.getElementById("top-mini").hidden = true;
    let box = null;
    const same = at.page === "stock" && cur && cur.id === at.id && cur.mode === vmode() && document.body.contains(cur.box);
    if (same) {
      await openTab(at.tab);
      if (stop()) return;
      const go2 = cur.goTo, top = Math.round(document.getElementById("tabs-top").getBoundingClientRect().top + window.scrollY - barHeight());
      cur.goTo = null;
      if (back !== null) hold(back); else { if (window.scrollY > top || top - window.scrollY > window.innerHeight * 0.45) window.scrollTo(0, top);      // the new tab's first card is in view
        if (go2) openPart(go2); moving = false; }
      return;
    }
    cur = null; again = null; held = null;
    measure();
    box = document.createElement("div"); box.className = "page"; box.dataset.page = at.page;
    box.innerHTML = `<div class="skel" style="height:44px;width:60%"></div><div class="card skel" style="height:260px"></div><div class="card skel" style="height:420px"></div><p class="sr" role="status">Loading</p>`;
    app.replaceChildren(box);
    if (back === null) window.scrollTo(0, 0);
    setTitle(at.page === "stock" ? at.id : NAME[at.page]);
    try { await (at.page === "stock" ? stockPage(box, at.id, at.tab, stop) : draw[at.page](box, at)); }
    catch (e) { if (stop()) return; if (window.console) console.error(e); failed(box, route); }
    if (stop()) return;
    if (back !== null) hold(back); else moving = false;
    if (no > 1) app.focus({ preventScroll: true });
  }
  const barHeight = () => document.querySelector("header.top").offsetHeight;
  // the same page again (another value method): the reader stays where they are
  function redraw() { if (again) return again(); const y = window.scrollY; if (spot) places[spot] = Math.round(y); return route(); }
  window.addEventListener("hashchange", route);
  route();
})();
