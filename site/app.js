/* Stock Price Prediction - static front end. Reads the JSON written nightly by engine/run.py.
   Every text has two wordings (site/lang.js): L(Pro, Plain). */
(function () {
  "use strict";
  const L = window.L;
  function uncTitle(u, etf) {   // Eq 89: what the uncertainty rating is made of; [Pro, Plain]
    const p = u.parts || {}, pc = (x) => (x == null ? "n/a" : "±" + Math.round(Math.expm1(x) * 100) + "%");
    const pv = p.price == null ? "n/a" : Math.round(p.price * 100) + "%", mk = p.market == null ? "n/a" : Math.round(Math.expm1(2 * p.market) * 100) + "%";
    if (etf) return ["Uncertainty of this fund's outcome (Eq 89). An ETF has no value estimate, so this is its annualised price volatility (" + pv + "). Higher uncertainty lowers the confidence and the suggested position size.",
      "How uncertain this fund's outcome is (Eq 89). An ETF has no value estimate, so this is its typical yearly price swing (volatility " + pv + "). Higher uncertainty lowers the confidence and the suggested position size."];
    return ["Width of the range of plausible values (Eq 89). Dispersion between valuation models: " + pc(p.models) + "; gap between price and fair value: " + mk + (p.market == null ? "" : " (larger over smaller)") + "; price volatility adds " + pc(p.price) + ". Higher uncertainty lowers the confidence and the suggested position size.",
      "How wide the range of sensible values is (Eq 89). Value models disagree by " + pc(p.models) + "; the price and the fair value differ by " + mk + (p.market == null ? "" : " (the larger above the smaller)") + "; yearly price swings add " + pc(p.price) + ". Higher uncertainty lowers the confidence and the suggested position size."];
  }
  const app = document.getElementById("app");
  const state = { index: null, meta: null, stocks: {}, markets: {}, market: "ALL", rating: "ALL", kind: "ALL", sort: "sc" };
  const RATING_COLOR = { "Strong Buy": "var(--good)", "Buy": "var(--good)", "Hold": "var(--warning)",
    "Reduce": "var(--serious)", "Avoid": "var(--critical)" };
  const RATING_ICON = { "Strong Buy": "▲▲", "Buy": "▲", "Hold": "■", "Reduce": "▼", "Avoid": "▼▼" };
  const PROFILE_NAMES = { conservative: "Conservative", balanced: "Balanced", aggressive: "Aggressive" };

  // ---------------------------------------------------------------- helpers
  const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const isNum = (x) => typeof x === "number" && isFinite(x);
  const pct = (x, d = 1, sign = false) => isNum(x) ? (sign && x > 0 ? "+" : "") + (x * 100).toFixed(d) + "%" : "–";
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
    if (!r || !growthOn() || !r.scorecard_growth) return r;
    return Object.assign({}, r, { scorecard: r.scorecard_growth, fair_value: r.fair_value_growth || r.fair_value,
      scorecard_cautious: r.scorecard, fair_value_cautious: r.fair_value, value_method: "growth" });
  }
  const viewRow = (x) => growthOn() && x.rt2 ? Object.assign({}, x, { sc: x.sc2, rt: x.rt2, up: x.up2 }) : x;
  function valueSwitch(available) {
    const m = available ? vmode() : "cautious";
    return `<div class="vmode small"><b>${L("Valuation method:", "Value method:")}</b> <span class="seg">
        <button data-vm="cautious" class="${m === "cautious" ? "on" : ""}">Cautious</button><button data-vm="growth" class="${m === "growth" ? "on" : ""}" ${available ? "" : "disabled"}>Growth-friendly</button></span>
        ${available ? "" : `<span class="muted">${L("Growth-friendly becomes available after the next nightly update.", "Growth-friendly appears after the next nightly update.")}</span>`}
        <details class="vm-help"><summary>${L("How the two methods differ", "What's the difference?")}</summary>
          ${L.p("<b>Cautious</b> (default): values a company on its after-tax operating profit (NOPAT; a peak year counts only half), with growth fading every year towards about 3%, reinvestment tied to growth, and half of the excess return over the cost of capital retained in the long run. Suitable for most companies, but tends to undervalue exceptional fast growers.",
            "<b>Cautious</b> (the default): values a company on its operating profit after tax (a peak year counts only half), with growth slowing every year towards about 3%, reinvesting what that growth needs, and keeping half of its edge over the cost of capital (what its money costs a year) in the long run. It suits most companies but tends to undervalue exceptional fast growers.")}
          ${L.p("<b>Growth-friendly</b>: starts from the latest year's after-tax operating profit, extrapolates recent revenue growth (capped at 25% a year) for 5 years before it fades, retains three quarters of the excess return, uses a lower discount rate (crash years overstate risk) and next year's earnings. Closer to analysts' estimates for fast growers, but too generous when a boom ends, for example semiconductor or commodity companies at a cycle peak.",
            "<b>Growth-friendly</b>: starts from the latest year's operating profit after tax, keeps the recent sales growth (up to 25% a year) for 5 years before it slows, lets the company keep three quarters of its edge, uses a calmer discount rate (crash years make shares look riskier) and next year's profits. Closer to analysts' values for fast growers, but too generous when a boom ends, for example chip or commodity companies at a peak.")}
          ${L.p("Only the valuation part of the score changes (up to 10 of the 100 points); risk, trend and the forecast are unaffected. Values are compared with the market's typical gap under the same method, so some ratings rise and some fall. The choice applies site-wide and is stored in this browser.",
            "Only the value part of the score changes (up to 10 of the 100 points); risk, trend and the forecast stay the same. Values are compared with the market's typical gap under the same method, so some ratings go up and some go down. Your choice applies to every page and is remembered in this browser.")}
        </details></div>`;
  }
  function bindValueSwitch(root) {
    (root || document).querySelectorAll("[data-vm]").forEach((b) => b.onclick = () => {
      try { localStorage.setItem(VM_KEY, b.dataset.vm); } catch (e) { /* private browsing: this page only */ }
      const y = window.scrollY; route().then(() => window.scrollTo(0, y));
    });
  }
  window.SITE = { esc, isNum, pct, num, money, cls, badge, vmode, growthOn, viewStock, valueSwitch, bindValueSwitch,
                  meta: () => state.meta || {} };   // shared with the other page scripts
  const T = (k, pro, plain) => window.PLAIN.term(k, pro, plain);

  async function getJSON(path) {
    const r = await fetch("data/" + path, { cache: "no-cache" });
    if (!r.ok) throw new Error(path + " " + r.status);
    return r.json();
  }
  async function loadIndex() {
    if (!state.indexRaw) {
      [state.indexRaw, state.meta] = await Promise.all([getJSON("index.json"), getJSON("meta.json")]);
    }
    if (state.indexMode !== vmode()) { state.index = state.indexRaw.map(viewRow); state.indexMode = vmode(); }
  }
  async function loadMarket(m) {
    if (!state.markets[m]) { try { state.markets[m] = await getJSON("markets/" + m + ".json"); } catch (e) { state.markets[m] = null; } }
    return state.markets[m];
  }

  // ---------------------------------------------------------------- search
  const q = document.getElementById("q"), sug = document.getElementById("suggest");
  let active = -1, matches = [];
  function normalise(s) {
    s = s.trim().toUpperCase().replace(/\.HK$/, "").replace(/^HK:|^US:/, "");
    if (/^\d{1,5}$/.test(s)) s = String(parseInt(s, 10)).padStart(4, "0");
    return s;
  }
  function search(text) {
    if (!state.index || !text.trim()) return [];
    const t = normalise(text), low = text.trim().toLowerCase();
    const exact = state.index.filter((x) => x.s.toUpperCase() === t);
    const pre = state.index.filter((x) => x.s.toUpperCase().startsWith(t) && !exact.includes(x));
    const name = state.index.filter((x) => (x.n || "").toLowerCase().includes(low) && !exact.includes(x) && !pre.includes(x));
    return exact.concat(pre, name).slice(0, 12);
  }
  function renderSuggest() {
    sug.innerHTML = matches.map((x, i) => `<div class="${i === active ? "active" : ""}" data-id="${esc(x.id)}">
      <span><b>${esc(x.s)}</b>${x.t === "ETF" ? ' <span class="tag">ETF</span>' : ""} <span class="muted">${esc(x.n)}</span></span><span class="muted small">${esc(x.m)} · ${esc(x.rt)}</span></div>`).join("");
    sug.style.display = matches.length ? "block" : "none";
  }
  q.addEventListener("input", async () => { await loadIndex(); matches = search(q.value); active = -1; renderSuggest(); });
  q.addEventListener("keydown", (e) => {
    if (e.key === "ArrowDown") { active = Math.min(active + 1, matches.length - 1); renderSuggest(); e.preventDefault(); }
    else if (e.key === "ArrowUp") { active = Math.max(active - 1, 0); renderSuggest(); e.preventDefault(); }
    else if (e.key === "Enter") {
      const pick = matches[active >= 0 ? active : 0];
      if (pick) go(pick.id);
      else if (q.value.trim()) app.innerHTML = `<div class="card"><h2>${L("Not covered", "Not on this site yet")}</h2>${L.p(`“${esc(q.value)}” is not in the coverage universe. The nightly job adds securities over time; check the ticker (US: e.g. AAPL or SPY; HK: code, e.g. 0700 or 2800).`, `We don't cover “${esc(q.value)}” yet. The site adds more shares over time. Check the spelling: a US code looks like AAPL or SPY, a Hong Kong code like 0700 or 2800.`)}</div>`;
    } else if (e.key === "Escape") { sug.style.display = "none"; }
  });
  sug.addEventListener("click", (e) => { const d = e.target.closest("[data-id]"); if (d) go(d.dataset.id); });
  document.addEventListener("click", (e) => { if (!e.target.closest(".search")) sug.style.display = "none"; });
  function go(id) { sug.style.display = "none"; q.value = ""; location.hash = "#/stock/" + encodeURIComponent(id); }

  // ---------------------------------------------------------------- home: rankings
  const SORTS = {      // [Pro, Plain], order
    sc: [["Score (high to low)", "Score (best first)"], (x) => -(x.sc || 0)],
    w1: [["1-week expected return after costs", "1-week average result after costs (best first)"], (x) => -(isNum(x.w1) ? x.w1 : -9)],
    calm: [["Lowest 1-day volatility", "Calmest next day (smallest typical move)"], (x) => isNum(x.s1) ? x.s1 : 9],
    wild: [["Highest 1-day volatility", "Biggest next-day moves"], (x) => -(isNum(x.s1) ? x.s1 : 0)],
    er: [["1-year expected return", "1-year average result (best first)"], (x) => -(isNum(x.er) ? x.er : -9)],
  };
  async function home() {
    await loadIndex();
    const meta = state.meta;
    const counts = { US: 0, HK: 0, ETF: 0 };
    state.index.forEach((x) => { counts[x.m] = (counts[x.m] || 0) + 1; if (x.t === "ETF") counts.ETF += 1; });
    let rows = state.index.filter((x) => (state.market === "ALL" || x.m === state.market) && (state.rating === "ALL" || x.rt === state.rating)
      && (state.kind === "ALL" || (state.kind === "ETF") === (x.t === "ETF")));
    const key = (SORTS[state.sort] || SORTS.sc)[1];   // (the label is SORTS[...][0])
    rows = rows.slice().sort((a, b) => key(a) - key(b));
    const tab = (k, label) => `<button class="${state.market === k ? "on" : ""}" data-m="${k}">${label}</button>`;
    const ktab = (k, label) => `<button class="${state.kind === k ? "on" : ""}" data-k="${k}">${label}</button>`;
    const rtab = (k) => `<button class="${state.rating === k ? "on" : ""}" data-r="${k}">${k === "ALL" ? "All ratings" : k}</button>`;
    const lead = (d) => `<div class="muted small">${d}</div>`;
    const tag = (x) => x.t === "ETF" ? ` <span class="tag">ETF</span>${x.li ? ` <span class="tag warn">${isNum(x.lv) ? x.lv + "x" : "L/I"}</span>` : ""}` : "";
    app.innerHTML = `
      <div class="card plain"><h2>${L("Getting started", "New here? Start in 3 steps")}</h2><ol>
        ${L.li("<b>Introduction:</b> the <a href=\"#/learn\">Beginner's guide</a> covers core concepts and a professional investment process (about 10 minutes).", "<b>Read the <a href=\"#/learn\">Beginner's guide</a></b> (about 10 minutes). It explains the basics and how professionals invest, step by step.")}
        ${L.li("<b>Research a security:</b> search a ticker (e.g. AAPL, 0700, SPY or 2800) and start with the <b>Key conclusions</b> at the top of its page: four questions with a rating light each, plus section grades.", "<b>Look up a company or fund</b> in the search box (for example AAPL, 0700, SPY or 2800) and read <b>The short answer</b> at the top: four plain questions with a traffic light each, plus a report card.")}
        ${L.li("<b>Construct a portfolio:</b> <a href=\"#/invest\">Invest my money</a> builds a diversified allocation for a given amount (US in USD, Hong Kong in HKD) with exact share quantities and the distribution of outcomes.", "<b>Have an amount to invest?</b> <a href=\"#/invest\">Invest my money</a> builds a spread-out plan (US in USD, Hong Kong in HKD) and tells you exactly how many shares to buy, with what you might gain or lose.")}</ol></div>
      <div class="notice small">${L("All figures come from a quantitative model on public data, refreshed after each market close; prices and quick-trade scores every few minutes while the market trades. Forecasts are probability intervals, not guarantees, and this is not investment advice. Short-horizon volatility intervals are validated on the Track record page; short-horizon direction is close to random.",
        "Every number here is worked out by a computer model from public data and is refreshed after each market close. Prices and quick-trade scores also change every few minutes while the market is open. The forecasts are ranges and odds, not promises, and this is not investment advice. How well the short-term ranges (how much prices swing) hold up is shown honestly on the Track record page; which way prices go in the short term is close to a coin flip.")}</div>
      <div class="card"><div class="grid g4">
        <div class="stat"><div class="label">${L("Securities covered", "Stocks and ETFs covered")}</div><div class="value">${state.index.length.toLocaleString()}</div>${lead(L(`US ${counts.US || 0} · HK ${counts.HK || 0} · incl. ${counts.ETF} ETFs`, `US ${counts.US || 0} · HK ${counts.HK || 0} · of which ETFs ${counts.ETF}`))}</div>
        <div class="stat"><div class="label">${L("Last model run (UTC)", "Last update (UTC time)")}</div><div class="value" style="font-size:18px">${esc((meta.generated_utc || "").replace("T", " "))}</div></div>
        <div class="stat"><div class="label">${L("Risk-free rate, 1 year", "Safe interest rate, 1 year")}</div><div class="value" style="font-size:18px">US ${pct(meta.risk_free.US, 2)} · HK ${pct(meta.risk_free.HK, 2)}</div></div>
        <div class="stat"><div class="label">${L("Coverage stage", "What is covered so far")}</div><div class="value" style="font-size:18px">${meta.phase === "all" ? L("All listed stocks", "All listed stocks") : meta.phase === "phase1" ? L("Largest stocks (phase 1)", "The largest companies (first stage)") : esc(meta.phase)}</div></div>
      </div></div>
      <div id="experts-home"></div>
      <div class="card">
        <h2>${L("Rankings", "Rankings: every share and fund, in order")}</h2>
        <div id="live-strip" class="small muted"></div>
        ${L.p("Ranked on the 1-year model. For holding periods of up to 5 trading days, see <a href=\"#/quick\"><b>Quick trades</b></a>: every security ranked by one score, with its set-up, target range, probability and stop-loss.", "These rank by the next year. Trading for up to a week (5 trading days) instead? See <a href=\"#/quick\"><b>Quick trades</b></a>: every stock and fund, best moment first, with how far it could rise, how likely that is, and when to sell to limit a loss.", "small")}
        ${valueSwitch(!!(state.indexRaw[0] || {}).rt2)}
        <div class="tabs">${tab("ALL", "All markets")}${tab("US", "United States")}${tab("HK", "Hong Kong")}</div>
        <div class="tabs">${ktab("ALL", "Stocks and ETFs")}${ktab("S", "Stocks")}${ktab("ETF", "ETFs")}</div>
        <div class="tabs">${["ALL", "Strong Buy", "Buy", "Hold", "Reduce", "Avoid"].map(rtab).join("")}</div>
        <div class="controls"><label>${L("Sort by", "Put in order of")}<select id="sort">${Object.entries(SORTS).map(([k, v]) => L.opt(k, v[0][0], v[0][1], k === state.sort)).join("")}</select></label></div>
        <div style="overflow:auto"><table>
          <thead><tr><th>${L("Security", "Name")}</th><th>Market</th><th class="num">Price</th><th class="num">${L("Score (0–100)", "Score (out of 100)")}</th><th>Rating</th><th class="num">${L("1-day volatility (1σ)", "Typical 1-day move")}</th><th class="num">${L("Expected 1-week return, net of costs", "1-week average result (after costs)")}</th><th class="num">${L("Expected 1-year return", "1-year average result")}</th><th class="num">${L("P(price up, 1 year)", "Chance the price is higher in 1 year")}</th></tr></thead>
          <tbody>${rows.slice(0, 300).map((x) => `<tr class="click" data-id="${esc(x.id)}">
            <td><b>${esc(x.s)}</b>${tag(x)} <span class="muted">${esc(x.n)}</span></td><td>${esc(x.m)}</td>
            <td class="num livep" data-lp="${esc(x.id)}">${lp(x)}</td><td class="num"><b>${num(x.sc, 0)}</b></td><td>${badge(x.rt)}</td>
            <td class="num">${isNum(x.s1) ? "±" + pct(x.s1, 1) : "–"}</td><td class="num ${cls(x.w1)}">${pct(x.w1, 2, true)}</td>
            <td class="num ${cls(x.er)}">${pct(x.er, 1, true)}</td><td class="num">${pct(x.pu, 0)}</td></tr>`).join("")}</tbody>
        </table></div>
        <p class="muted small">${rows.length > 300 ? L(`Showing the first 300 of ${rows.length}. `, `Showing the first 300 of ${rows.length}. `) : ""}${L("Price: latest live quote (with today's change) when the market has traded since the last full update, otherwise the last close. Click a row for the full analysis. 1-day volatility is one standard deviation: about two days in three move less than this. The orange tag marks leveraged or inverse ETFs.",
          "Price: the latest price from the live feed when the market has traded since the last full update (with today's change), otherwise the last close. Click a row or search for anything covered. A typical 1-day move is what about 2 days in 3 stay within. The orange tag marks funds that use borrowed money or bet on falls (leveraged or inverse ETFs).")}</p>
      </div>`;
    app.querySelectorAll("[data-m]").forEach((b) => b.onclick = () => { state.market = b.dataset.m; home(); });
    app.querySelectorAll("[data-k]").forEach((b) => b.onclick = () => { state.kind = b.dataset.k; home(); });
    app.querySelectorAll("[data-r]").forEach((b) => b.onclick = () => { state.rating = b.dataset.r; home(); });
    document.getElementById("sort").onchange = (e) => { state.sort = e.target.value; home(); };
    app.querySelectorAll("tr[data-id]").forEach((tr) => tr.onclick = () => go(tr.dataset.id));
    bindValueSwitch(app);
    if (window.EXPERTS) window.EXPERTS.homeCard(document.getElementById("experts-home"));
    homeLive(rows.slice(0, 300), false);
  }
  // the rankings' prices and the markets' state from the live feed, kept up to date while the page is open
  let homeWatch = null;
  async function homeLive(rows, fresh) {
    const LV = window.LIVE, strip = document.getElementById("live-strip");
    if (!LV || !strip) return;
    if (!homeWatch) homeWatch = LV.watch(() => { if (document.getElementById("live-strip")) homeLive(null, true); else { homeWatch(); homeWatch = null; } });
    const [qs, st] = await Promise.all([Promise.all(["US", "HK"].map((m) => LV.quotes(m, fresh))), LV.status(fresh)]);
    const by = { US: qs[0], HK: qs[1] }, mst = (st && st.markets) || {};
    strip.innerHTML = ["HK", "US"].map((m) => {
      const u = mst[m] && mst[m].updated ? Math.max(0, Math.round((Date.now() - new Date(mst[m].updated).getTime()) / 60000)) : null;
      return `<span><span class="live-dot ${LV.session(m).name === "regular" ? "on" : ""}"></span>${LV.marketLineHTML(m, mst[m])}${u != null ? L(` Quotes refreshed ${u < 1 ? "just now" : u + " min ago"}.`, ` Prices checked ${u < 1 ? "just now" : u + " min ago"}.`) : ""}</span>`;
    }).join("");
    const idx = new Map((state.index || []).map((x) => [x.id, x]));
    document.querySelectorAll("[data-lp]").forEach((td) => {
      const x = idx.get(td.dataset.lp), lq = x && by[x.m], q = lq && lq.q[x.id];
      const pd = x && x.pd ? String(x.pd) : (state.meta.price_dates || {})[x && x.m] || "";
      const newer = q && (q.date > pd || (q.date === pd && q.session === "post")) && pd;
      // after hours of the day the full update has: the change since that day's official close
      const ch = newer && q.session === "post" && q.date === pd && x.p > 0 ? q.price / x.p - 1 : q && q.change;
      td.innerHTML = newer ? `<span${L.attr("title", (q.session === "pre" ? "Pre-market" : q.session === "post" ? "After hours" : "Live") + " quote at " + q.at + " (delayed); last close " + lp(x), (q.session === "pre" ? "Price before today's trading starts" : q.session === "post" ? "Price after today's trading ended" : "Latest price") + ", from " + q.at + " (a little delayed); the last closing price was " + lp(x))}>${lp(x, q.price)} <span class="small ${cls(ch)}">${pct(ch, 1, true)}</span>${q.session !== "regular" ? ` <span class="tag">${q.session === "pre" ? L("pre", "before opening") : L("AH", "after hours")}</span>` : ""}</span>` : lp(x);
    });
  }

  // ---------------------------------------------------------------- live price line (stock page)
  function liveLine(q, r, ccy) {
    if (!q) return { big: "", line: "" };
    const LV = window.LIVE, sess = LV.session(r.market).name, late = r.market === "HK";
    // "today" only while it is still that day on the exchange's clock; otherwise the date (e.g. late at night)
    const isToday = q.date === LV.session(r.market).date;
    const dayName = isToday ? "today" : "on " + new Date(q.date + "T12:00:00Z").toLocaleDateString("en-GB", { weekday: "short", day: "numeric", month: "short", timeZone: "UTC" });
    let label, ch, base, extra = "";      // label and base: [Pro, Plain]
    const LAST = ["vs the last close", "since the last closing price"], PREV = ["vs the previous close", "since the previous closing price"];
    if (q.session === "pre") { label = ["Pre-market", "Before today's opening"]; ch = q.change; base = LAST; }
    else if (q.session === "post" && q.sameDay) { label = ["After hours", "After today's closing"]; ch = r.price > 0 ? q.price / r.price - 1 : q.extChange; base = [`vs the close ${dayName}`, `since the closing price ${dayName}`]; }   // the official close
    else if (q.session === "post") {
      label = ["After hours", "After closing"]; ch = q.change; base = LAST;
      extra = L(` Close ${dayName} (provisional): ${money(q.reg, ccy)} <span class="${cls(q.regChange)}">${pct(q.regChange, 2, true)}</span>.`, ` Closing price ${dayName} (not final yet): ${money(q.reg, ccy)} <span class="${cls(q.regChange)}">${pct(q.regChange, 2, true)}</span>.`);
    } else if (["after", "weekend", "post", "before"].includes(sess) || !isToday) { label = [`Close ${dayName} (provisional)`, `Closing price ${dayName} (not final yet)`]; ch = q.change; base = PREV; }
    else { label = ["Live", "Right now"]; ch = q.change; base = LAST; }
    if (q.stale) label = ["Last good price", "Last good price"];                     // no source has given a new one for too long while the market trades
    const warn = q.stale ? `<span class="ls-bad">⚠ ${L(`Last good price, from ${esc(q.at)}: no price source has answered for this security since ${esc(q.readAt)}. The price now can be different.`, `This is the last good price, from ${esc(q.at)}. We could not get a newer one since ${esc(q.readAt)}, so the price now can be different.`)}</span><br>` : "";
    const src = q.source ? L(` Source: ${esc(q.source)}.`, ` The price comes from ${esc(q.source)}.`) : "";
    const P = (x) => pxf(r, window.METRICS.snap(x, window.METRICS.step(r)));
    const big = `<b>${P(q.price)}</b> <span class="${cls(ch)}" style="font-size:16px"><b>${pct(ch, 2, true)}</b></span> <span class="tag"${L.attr("title", "Delayed quote from the live feed, not the exchange's official closing price", "A price from the live feed that is a little late, not the exchange's official closing price")}>${q.stale ? L(`${esc(label[0])} · not current`, `${esc(label[1])} · not the price now`) : L(`${esc(label[0])} · delayed quote`, `${esc(label[1])} · slightly delayed`)}</span>`
      + ` <span class="muted small">${L(`Official close ${esc(r.price_date)}: ${P(r.price)}`, `Official closing price of ${esc(r.price_date)}: ${P(r.price)}`)}</span>`;
    const line = `${warn}<span class="muted">${L(`${esc(label[0])}${q.stale ? "" : " quote"} at ${esc(q.at)}${q.stale ? "" : `, delayed${late ? " by at least 15 minutes" : ""}`}; change ${esc(base[0])}.${extra} The quick-trade score is recalculated with every price update in trading hours; the other ratings use official closing prices, recalculated by the full update after each close (16:40 HKT, 16:25 New York time).`,
      `${esc(label[1])}: ${q.stale ? "" : "price "}from ${esc(q.at)}${q.stale ? "" : `, a little late${late ? " (at least 15 minutes)" : ""}`}; the change is ${esc(base[1])}.${extra} The quick-trade score is worked out again with every price update in trading hours; the other ratings use official closing prices, and the full update after each day's close (16:40 HKT, 16:25 New York time) works them out again.`)}${src}</span>`;
    const lc = (t) => t.charAt(0).toLowerCase() + t.slice(1);
    return { big, line, price: q.price, what: [`${lc(label[0])} quote at ${q.at}`, `price from ${q.at} (${lc(label[1])})`] };
  }

  // ---------------------------------------------------------------- fan chart
  function fanChart(el, fan, price, ccy, fmtP) {
    fmtP = fmtP || ((v) => num(v, 2));     // a price with the stock's own decimals
    const W = 720, H = 320, ml = 70, mr = 18, mt = 14, mb = 38;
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
      ${months.map((m) => `<text x="${x(m * 21)}" y="${H - 12}" text-anchor="${m === months[months.length - 1] ? "end" : "middle"}" font-size="12" fill="var(--text-secondary)">${m === 0 ? "Today" : L.svg("+" + m + "m", m + " months")}</text>`).join("")}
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
      <span><i style="background:none;border-top:2px dashed var(--ref-line);height:0"></i>${L("Current price", "Today's price")} ${money(price, ccy)}</span></div>`;
    const svg = el.querySelector("svg"), tip = el.querySelector(".tooltip"), xh = el.querySelector(".xh");
    svg.addEventListener("mousemove", (ev) => {
      const r = svg.getBoundingClientRect(), sx = (ev.clientX - r.left) / r.width * W;
      let best = pts[0];
      pts.forEach((p) => { if (Math.abs(x(p.day) - sx) < Math.abs(x(best.day) - sx)) best = p; });
      xh.setAttribute("x1", x(best.day)); xh.setAttribute("x2", x(best.day)); xh.style.display = "";
      const mo = Math.round(best.day / 21);
      tip.innerHTML = `<b>${best.day === 0 ? "Today" : L("Month " + mo, "In " + mo + " month" + (mo === 1 ? "" : "s"))}</b><br>${L("Median", "Middle")} ${money(best.q500, ccy)}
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

  // ---------------------------------------------------------------- sizing (mirrors engine/equations/sizing.py)
  function positionSize(si, sc, profileName, portfolio) {
    const p = sc.sizing.profiles[profileName];
    const den = si.sigma2 + Math.max(si.param_var, 0);
    const full = den > 0 ? si.mu_excess / den : 0;
    const rf = sc.sizing.rating_factor !== undefined ? sc.sizing.rating_factor : (sc.sizing.allowed ? 1 : 0);
    const lim = { kelly: full * p.kelly_fraction * Math.min(Math.max(sc.confidence_multiplier, 0), 1) * rf, concentration_cap: p.max_weight };
    if (si.es99 > 0) lim.expected_shortfall_cap = p.es_budget / si.es99;
    if (si.adv_value > 0 && portfolio > 0) lim.liquidity_cap = sc.sizing.liquidity_share_of_adv * si.adv_value / portfolio;
    let binding = Object.keys(lim).reduce((a, b) => lim[a] <= lim[b] ? a : b);
    let w = Math.max(0, lim[binding]);
    if (!sc.sizing.allowed) { w = 0; binding = "rating_not_buy"; } else if (full <= 0) binding = "expected_return_below_cash";
    const lot = Math.max(si.lot_size || 1, 1), lots = Math.floor(w * portfolio / (si.price * lot));
    const shares = lots * lot;
    return { full, w, binding, lim, shares, lots, amount: shares * si.price, actual: portfolio > 0 ? shares * si.price / portfolio : 0 };
  }
  const BINDING_TEXT = {      // [Pro, Plain]
    kelly: ["the Kelly fraction (expected excess return relative to risk, Eq 61)", "the Kelly formula (expected gain compared with risk, Eq 61)"],
    concentration_cap: ["the concentration cap of this risk profile", "the most this risk profile allows in one stock"],
    expected_shortfall_cap: ["the expected-shortfall budget (Eq 62): a 1-in-100 bad year must not cost more than the profile's risk budget", "the very-bad-year limit (Eq 62): a 1-in-100 bad year must not cost more than this risk profile allows"],
    liquidity_cap: ["liquidity: at most 2% of the stock's average daily turnover", "trading size: at most 2% of what is traded in it on an average day, so your order doesn't move the price"],
    rating_not_buy: ["a rating of Reduce or Avoid", "the rating is Reduce or Avoid"],
    expected_return_below_cash: ["an expected return that does not exceed cash after transaction costs", "the expected return does not beat cash after trading costs"],
  };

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

  // ---------------------------------------------------------------- stock page
  async function stockPage(id) {
    app.innerHTML = `<p class="muted">${L(`Loading ${esc(id)}…`, `Loading ${esc(id)}…`)}</p>`;
    let r;
    try { r = state.stocks[id] || (state.stocks[id] = await getJSON("stocks/" + fileId(id) + ".json")); }
    catch (e) { app.innerHTML = `<div class="card"><h2>${L("Not covered", "Not found")}</h2><p>${L(`${esc(id)} is not in the coverage universe yet.`, `We don't cover ${esc(id)} yet.`)}</p></div>`; return; }
    const raw = r;
    r = viewStock(r);
    const mm = await loadMarket(r.market);
    const sc = r.scorecard, fc = r.forecast, ccy = r.currency, fv = r.fair_value || {};
    const qn = fc.price_quantiles;
    const VM = (g) => (g ? "Growth-friendly" : "Cautious");
    app.innerHTML = `
      <div class="card"><div class="hero">
        <div style="flex:1;min-width:260px">
          <div class="muted small">${esc(r.market === "HK" ? "Hong Kong · " + r.symbol + ".HK" : "United States · " + r.symbol)} · ${r.is_etf ? "ETF · " + esc((r.etf || {}).category || "") : L(esc(r.peer_group || ""), r.peer_group ? `peer group ${esc(r.peer_group)} (the similar companies it is compared with)` : "")}</div>
          <h1>${esc(r.name)} <span class="muted">(${esc(r.symbol)})</span></h1>
          <div id="hero-price" style="font-size:22px;margin-top:4px">${closeHero(r)}</div>
          <div id="live-price" class="small"></div>
          <div id="price-check" class="small"></div>
          <div id="liq-badge" class="small"></div>
          <div style="margin-top:10px;display:flex;gap:8px;flex-wrap:wrap">${badge(sc.rating)}<span class="badge"><span>${T("confidence", "Confidence")}: ${esc(sc.confidence)}</span></span>${sc.uncertainty ? `<span class="badge"${(() => { const u = uncTitle(sc.uncertainty, r.is_etf); return L.attr("title", u[0], u[1]); })()}><span>Uncertainty: ${esc(sc.uncertainty.level)}</span></span>` : ""}<span class="badge"><span>${T("coverage", "Data coverage")} ${pct(sc.coverage, 0)}</span></span></div>
          ${sc.red_flags.length ? `<div style="margin-top:8px">${sc.red_flags.map((f) => `<div class="flag">⚠ ${window.WORDS ? window.WORDS.show(f) : esc(f)}</div>`).join("")}</div>` : ""}
        </div>
        <div style="text-align:center">${scoreRing(sc.score)}<div class="muted small">${T("score", "Score")} ${L("(0–100)", "out of 100")}</div></div>
        <div id="qt-ring" class="quick-ring"></div>
      </div>
      ${r.is_etf ? "" : `${valueSwitch(!!raw.scorecard_growth)}${raw.scorecard_growth ? (() => { const o = growthOn() ? raw.scorecard : raw.scorecard_growth;
        return `<div class="small muted">${L(`Under the ${VM(!growthOn())} valuation method: <b>${esc(o.rating)}</b> (${num(o.score, 0)}/100)${o.rating === sc.rating ? ", the same rating" : ""}.`, `With the ${VM(!growthOn())} value method it would get: <b>${esc(o.rating)}</b> (${num(o.score, 0)}/100)${o.rating === sc.rating ? ", the same rating" : ""}.`)}</div>`; })() : ""}`}
      </div>

      <div id="price-chart"></div>

      <div id="signals-card"></div>

      ${window.SIMPLE.verdictCard(r)}

      <div class="card plain"><h2>${L("Summary", "In plain words")}</h2>${window.PLAIN.summary(r)}</div>
      <div id="news-card"></div>
      <div id="pro-card"></div>
      <div id="experts-card"></div>

      <div id="qt-card"></div>

      ${window.INVEST.shortTermCard(r)}

      <div id="sim-card"></div>

      <div id="sell-card"></div>

      ${window.INVEST.leverageCard(r)}

      <div class="grid g2">
        <div class="card"><h2>${L("1-year forecast", "The next year")}</h2>
          <div class="grid g4" style="grid-template-columns:repeat(2,1fr)">
            <div class="stat"><div class="label">${T("expected_return", "Expected total return", "Average expected result (with dividends)")} ${TOTAL_BADGE}</div><div class="value ${cls(fc.expected_total_return)}">${pct(fc.expected_total_return, 1, true)}</div><div class="muted small">${L("price", "price change")} ${pct(fc.expected_price_return, 1, true)} + ${T("dividend", "dividend yield", "dividends")} (${pct(fc.dividend_yield, 1)})</div></div>
            <div class="stat"><div class="label">${T("median_price", "Median target price", "Middle price in a year")} ${PRICE_BADGE}</div><div class="value">${pxf(r, qn["0.5"])}</div><div class="muted small">${pct(qn["0.5"] / r.price - 1, 1, true)} ${L("vs current price", "compared with today")}</div></div>
            <div class="stat"><div class="label">${L("Probability of a higher price", "Chance the price is higher in a year")} ${PRICE_BADGE}</div><div class="value">${pct(fc.prob_price_up, 0)}</div></div>
            <div class="stat"><div class="label">${L("Probability of outperforming", "Chance of doing better than")} ${T("cash", "cash", "a safe deposit")} (${pct(fc.risk_free, 1)}) ${TOTAL_BADGE}</div><div class="value">${pct(fc.prob_beat_cash, 0)}</div></div>
          </div>
          <table style="margin-top:12px"><thead><tr><th>${T("range", "1-year prediction interval", "Where the price may be in a year")} ${PRICE_BADGE}</th><th class="num">${L("Lower bound", "Low")}</th><th class="num">${L("Upper bound", "High")}</th></tr></thead><tbody>
            <tr><td>${L("50% interval", "50% likely (1 in 2 futures)")}</td><td class="num">${pxf(r, qn["0.25"])}</td><td class="num">${pxf(r, qn["0.75"])}</td></tr>
            <tr><td>${L("80% interval", "80% likely (8 in 10 futures)")}</td><td class="num">${pxf(r, qn["0.1"])}</td><td class="num">${pxf(r, qn["0.9"])}</td></tr>
            <tr><td>${L("95% interval", "95% likely (19 in 20 futures)")}</td><td class="num">${pxf(r, qn["0.025"])}</td><td class="num">${pxf(r, qn["0.975"])}</td></tr>
          </tbody></table>
          ${L.p(`Downside ${TOTAL_BADGE}: ${T("var", "95% VaR (1-in-20 loss)")} ${pct(fc.var_95, 0)}, ${T("es", "99% expected shortfall (1-in-100 average loss)")} ${pct(fc.es_99, 0)}. ${T("volatility", "Volatility")} (total) ${pct(fc.volatility.sigma_1y, 0)} a year.`,
            `Bad year ${TOTAL_BADGE}: ${T("var", "1-in-20 loss")} ${pct(fc.var_95, 0)}, ${T("es", "1-in-100 average loss")} ${pct(fc.es_99, 0)}. ${T("volatility", "Volatility", "Swings")} (total, all price moves) ${pct(fc.volatility.sigma_1y, 0)} a year.`, "small muted")}
          ${L.p(`<b>Price only</b>: capital return excluding dividends. <b>Total return</b>: price change plus dividends${isNum(fc.dividend_yield) && fc.dividend_yield > 0 ? ` (yield about ${pct(fc.dividend_yield, 1)} a year)` : ""}. These are 12-month intervals; the fair value below is a multi-year estimate, so the two can differ widely.`,
            `<b>Price only</b>: the share price alone. <b>Total return</b>: the price change plus the dividends paid on the way${isNum(fc.dividend_yield) && fc.dividend_yield > 0 ? ` (about ${pct(fc.dividend_yield, 1)} a year here)` : ""}. These are 12-month ranges; the fair value below is a many-year estimate, so the two can be far apart.`, "small muted")}
        </div>
        <div class="card"><h2>${L("Position size", "How much to buy?")}</h2>
          <div class="controls">
            <label>${L("Portfolio value", "All the money you invest")} (${esc(ccy)})<input id="pv" type="number" min="0" step="1000" value="100000"></label>
            <label>${T("holding_period", "Holding period", "How long you'll keep it")}<select id="hz">${["1", "3", "5", "21", "252"].filter((h) => (r.sizing_by_horizon || { "252": 1 })[h]).map((h) => `<option value="${h}" ${h === "252" ? "selected" : ""}>${window.INVEST.HORIZON_NAME[h]}</option>`).join("")}</select></label>
            <label>${T("risk_profile", "Risk profile")}<select id="prof">${Object.keys(sc.sizing.profiles).map((k) => `<option value="${k}" ${k === "balanced" ? "selected" : ""}>${PROFILE_NAMES[k]}</option>`).join("")}</select></label>
          </div>
          <div id="sizeout"></div>
          ${L.p(`Rationale: more capital goes to securities with a higher expected return relative to risk, but one very bad year in this position must not materially damage the ${T("portfolio", "portfolio")}, and the position never exceeds a fixed share of it, so the portfolio stays ${T("diversification", "diversified")}.`,
            `In plain words: it puts more money into stocks with a better expected return for their risk, but never so much that one very bad year in this stock could seriously hurt your whole ${T("portfolio", "portfolio")}, and never more than a set share of it, so you stay ${T("diversification", "diversified", "spread out")}.`, "small")}
          ${L.p(`Method: fractional ${T("kelly", "Kelly")} (Eq 61), capped by the expected-shortfall budget (Eq 62), a concentration cap and liquidity, rounded down to whole ${r.board_lot > 1 ? T("board_lot", "board lots") + " of " + r.board_lot + " shares" : "shares"}. Lower confidence scales the Kelly component down.`,
            `How it works: the ${T("kelly", "Kelly formula")} (Eq 61), limited by the very-bad-year rule (Eq 62), a limit per stock and how much is traded in it, then rounded down to whole ${r.board_lot > 1 ? T("board_lot", "board lots") + " of " + r.board_lot + " shares" : "shares"}. The less sure we are (lower confidence), the smaller the Kelly part.`, "small muted")}
        </div>
      </div>

      <div class="card"><h2>${L("1-year price distribution: fan chart", "Where the price could go: 1-year fan chart")}</h2><div id="fan"></div>
        ${L.p("Reading guide: the central line is the median path; darker bands contain more probable outcomes, lighter bands less probable but possible ones. A wider fan means greater forecast uncertainty.",
          "How to read it: the line in the middle is the most typical path; darker bands are more likely, lighter bands less likely but possible. The wider the fan, the less certain the future.", "small")}
        <p class="small muted">${fc.fan.length ? L(`Simulated from ${(fc.n_paths || 0).toLocaleString()} paths: GJR-GARCH volatility with fat-tailed shocks, jumps and calm/stressed regimes, centred on the Bayesian expected return. Dividends are deducted from the price path.`,
          `Made from ${(fc.n_paths || 0).toLocaleString()} simulated futures. They allow for bumpy and calm times, sudden jumps and rare very big moves, and start from the expected return on this page. Dividends are taken out of the price, because the share price drops when a dividend is paid.`) : ""}</p></div>

      <div class="card"><h2>${L("Scorecard", "Score, point by point")}: ${num(sc.score, 1)} / 100</h2>
        ${sc.sections.map((s) => `<h3>${esc(s.section)} <span class="grade g-${window.SIMPLE.grade(s.score / s.max)}"><b>${window.SIMPLE.grade(s.score / s.max)}</b></span> <span class="muted small">${num(s.score, 1)} / ${s.max}${s.data_available < 1 ? L(` · data for ${pct(s.data_available, 0)} of points (rescaled)`, ` · we had data for ${pct(s.data_available, 0)} of these points (the rest is scaled up)`) : ""}</span></h3>
          <div class="small muted">${window.PLAIN.both(window.PLAIN.SECTION_PLAIN[s.section])}</div>
          <div class="bar"><span style="width:${(s.score / s.max * 100).toFixed(1)}%"></span></div>
          <table class="small" style="margin-top:6px"><tbody>${s.criteria.map((c) => {
            const k = window.PLAIN.CRITERIA[c.criterion], d = window.WORDS ? window.WORDS.crit(c.criterion, c.description) : [c.description, c.description];
            return `<tr><td>${k ? L(esc(k[0]), esc(k[1])) : esc(c.description)}<div class="muted" style="font-size:12px">${L(esc(d[0]), esc(d[1]))}</div></td><td class="num" style="white-space:nowrap">${c.points === null ? `<span class="muted">${L("no data", "no data")}</span>` : num(c.points, 1) + " / " + c.max}</td></tr>`;
          }).join("")}</tbody></table>`).join("")}
        <p class="small">${Object.entries(window.PLAIN.RATING_PLAIN).map(([k, v]) => `<b>${esc(k)}</b>: ${window.PLAIN.both(v)}`).join("<br>")}</p>
        ${L.p("Rating rules: Strong Buy ≥ 75 with positive expected excess return, ≥ 55% probability of outperforming cash and no red flags; Buy ≥ 60 with positive expected excess return; Hold 45–60; Reduce 30–45; Avoid below 30 (or both distress and manipulation flags).",
          "How the rating is set: Strong Buy needs a score of 75 or more, an expected result better than a safe deposit, a 55% or better chance of beating it, and no red flags. Buy needs 60 or more and an expected result better than a safe deposit. Hold is 45–60, Reduce 30–45, and Avoid is below 30 (or when both the bankruptcy and the dressed-up-profits warnings are on).", "small muted")}
      </div>

      ${window.PLAIN.financialCard(r)}

      <div class="grid g2">
        ${r.is_etf ? etfCard(r) : `<div class="card"><h2>${T("fair_value", "Fair value")}</h2>
          ${L.p("Estimated intrinsic value per share from the company's cash flows, earnings, dividends and comparable companies. The methods disagree, so they are averaged by weight. It is a multi-year estimate, not a 12-month price target: the market can deviate from fair value for years (the 1-year forecast shows the 12-month price interval).",
            "What one share seems to be worth based on the company's cash, profits, dividends and similar companies. Different methods disagree, so they are averaged. It is a many-year estimate, not a 12-month price target: the market can stay away from \"fair value\" for years (the 1-year forecast shows where the price may be in 12 months).", "small")}
          ${(() => { const st = window.SIMPLE.stars(r); return st ? `<p class="small"><span class="stars">${st.text}</span> ${L(`price to fair value (${esc(st.unc)} uncertainty: 5 stars requires a ${pct(st.D, 0)} discount)`, `price compared with value (${esc(st.unc)} uncertainty: 5 stars needs the price to be ${pct(st.D, 0)} below the value)`)}</p>` : ""; })()}
          ${(() => { if (!raw.fair_value_growth) return ""; const other = growthOn() ? raw.fair_value : raw.fair_value_growth, d = ((r.fair_value || {}).details || {}).dcf || {}, o = other && other.value ? `${money(other.value, ccy)} (${pct(other.upside, 0, true)} vs price)` : null;
            const g = growthOn() && isNum(d.cash_flow_start) ? [compact(d.cash_flow_start, ccy), pct(d.growth_start, 0), d.years_held, pct(d.growth_terminal, 1), pct(d.discount_rate, 1), pct(d.discount_rate_cautious, 1)] : null;
            return L.p(`<b>Valuation method: ${VM(growthOn())}</b>${o ? ` · under the ${VM(!growthOn())} method: ${o}` : ""}.${g ? ` The DCF starts from free cash flow of ${g[0]} a year, growing ${g[1]} a year for ${g[2]} years before fading to ${g[3]}, discounted at ${g[4]} a year (Cautious method: ${g[5]}).` : ""} Change the method at the top of the page.`,
              `<b>Value method: ${VM(growthOn())}</b>${o ? ` · with the ${VM(!growthOn())} method: ${o}` : ""}.${g ? ` Its cash-flow value starts from ${g[0]} a year, growing ${g[1]} a year for ${g[2]} years and then slowing to ${g[3]}, turned into today's money at ${g[4]} a year (Cautious method: ${g[5]}).` : ""} Change it at the top of the page.`, "small"); })()}
          ${fv.value ? `<div class="stat"><div class="label">${L("Weighted fair value", "Average value of the methods (weighted)")}</div><div class="value">${money(fv.value, ccy)}</div><div class="${cls(fv.upside)}">${pct(fv.upside, 1, true)} ${L("vs price", "compared with the price")}</div>
            ${isNum(fv.upside_vs_market) ? `<div class="muted small">${L(`${pct(fv.upside_vs_market, 1, true)} relative to the typical ${esc(r.market)} stock (median gap ${pct(Math.exp(fv.market_median_gap) - 1, 0, true)}); the scorecard uses this relative figure.`, `${pct(fv.upside_vs_market, 1, true)} compared with the typical ${esc(r.market)} stock, whose value is usually ${pct(Math.exp(fv.market_median_gap) - 1, 0, true)} from its price; the score uses this comparison.`)}</div>` : ""}</div>` : `<p class="muted">${L("Insufficient financial data for a fair value.", "We don't have enough company numbers to work out a value.")}</p>`}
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
            if (isNum(fv.market_median_gap) && fv.market_median_gap < -0.15) notes.push(L(`At current interest rates most ${us} stocks appear overvalued by these models (the median one by ${pct(Math.exp(fv.market_median_gap) - 1, 0, true)}), so interpret the gap relative to that; the score does.`, `At today's interest rates most ${us} stocks look expensive by these formulas (the typical one is ${pct(Math.exp(fv.market_median_gap) - 1, 0, true)}), so compare with that rather than reading the gap on its own: the score does.`));
            return notes.length ? `<div class="small" style="margin-top:8px"><b>${L("Notes on this value:", "Good to know about this value:")}</b><ul>${notes.map((n) => `<li>${n}</li>`).join("")}</ul></div>` : "";
          })()}
          ${L.p(`Financial statements: ${esc(r.fundamentals_source || "n/a")}${r.fiscal_year_end ? ", fiscal year ending " + esc(r.fiscal_year_end) : ""}${r.reporting_currency && r.reporting_currency !== ccy ? `, reported in ${esc(r.reporting_currency)} (converted at ${num(r.fx_reporting_to_trading, 4)})` : ""}.`,
            `Company accounts from: ${esc(r.fundamentals_source || "n/a")}${r.fiscal_year_end ? ", for the business year ending " + esc(r.fiscal_year_end) : ""}${r.reporting_currency && r.reporting_currency !== ccy ? `, written in ${esc(r.reporting_currency)} and converted at ${num(r.fx_reporting_to_trading, 4)}` : ""}.`, "small muted")}
        </div>`}
        <div class="card"><h2>${L("Construction of the expected return", "How the expected return was built")}</h2>
          ${L.p("Prior: the return required for this level of risk. It is then updated with each model's view, weighted by the demonstrated reliability of that type of view.",
            "Start with the return investors normally demand for this much risk, then adjust it by each model's opinion, but only as much as that kind of opinion has proven reliable in the past.", "small")}
          <table class="small"><tbody>
            <tr><td>${L(`Required return (CAPM${r.is_etf ? ", with the fund's own beta" : " + country risk premium"}, Eq 16${r.is_etf ? "" : ", 41"})`, `Return investors normally ask for (${r.is_etf ? "from how strongly the fund follows the market" : "from its market risk and its country"}, Eq 16${r.is_etf ? "" : ", 41"})`)}</td><td class="num">${pct(fc.prior_expected_return, 2)}</td></tr>
            ${r.is_etf ? `<tr><td>${L("Cross-sectional model alpha", "The stock-ranking model's opinion")}</td><td class="num muted">${L("not used for ETFs", "not used for funds")}</td></tr>` : `<tr><td>${L("Cross-sectional model alpha (Eq 53–56)", "The stock-ranking model's opinion (Eq 53–56)")}</td><td class="num ${cls(fc.alpha_cross_sectional)}">${pct(fc.alpha_cross_sectional, 2, true)}</td></tr>`}
            <tr><td>${L("Posterior expected log return (Black-Litterman, Eq 31)", "The final mix of all opinions (Eq 31)")}</td><td class="num">${pct(fc.posterior_log_mean, 2, true)}</td></tr>
            ${Object.entries(fc.view_weights || {}).map(([k, v]) => { const n = { "prior": ["prior (required return)", "the normal required return"], "ARIMA time series": ["ARIMA time series", "the pattern model of its past returns"], "cross-sectional model": ["cross-sectional model", "the stock-ranking model"] }[k] || [k, k];
              return `<tr><td class="muted">${L(`Weight: ${esc(n[0])}`, `How much it counts: ${esc(n[1])}`)}</td><td class="num">${pct(v, 1)}</td></tr>`; }).join("")}
          </tbody></table>
          ${L.p("Each view's weight derives from its out-of-sample forecasting performance in this market. A weight near zero means the evidence did not support it.",
            "How much each opinion counts comes from how well that kind of forecast did on data it had never seen, in this market. Close to zero means the evidence didn't support it.", "small muted")}
        </div>
      </div>

      <div class="card"><h2>${L(`All ${window.EQUATIONS.length} methods: results for ${esc(r.symbol)}`, `All ${window.EQUATIONS.length} methods for ${esc(r.symbol)}, in plain words`)}</h2>
        ${window.SIMPLE.coverageLine(r)}
        <p class="small">📘 <a href="#/maths/${encodeURIComponent(r.id)}">${L(`Derivations step by step, using ${esc(r.symbol)}'s own figures`, `Learn how these numbers are calculated, step by step, using ${esc(r.symbol)}'s own figures`)}</a>.</p>
        <details><summary class="expand">${L(`Show every method and its result for ${esc(r.symbol)}`, `Show every method and what it says about ${esc(r.symbol)}`)}</summary>
        ${L.p(`Each row gives the method, its result for this ${r.is_etf ? "fund" : "stock"}, and (behind "show the maths") the formula and its source.`,
          `Each line says what the method checks, what it found for this ${r.is_etf ? "fund" : "stock"}, and (behind "show the maths") the formula and its source.`, "small")}
        ${equationTable(r, ccy)}</details>
      </div>

      <div class="card"><details><summary class="expand">${L(`Model performance in the ${esc(r.market)} market`, `For the curious: how well the model did in the ${esc(r.market)} market`)}</summary>${trackTable(mm)}</details></div>
      ${r.errors && r.errors.length ? `<div class="card"><details><summary>${L(`Data notes (${r.errors.length})`, `Notes about the data (${r.errors.length})`)}</summary>${r.errors.map((e) => `<div class="small mono">${window.WORDS ? window.WORDS.show(e) : esc(e)}</div>`).join("")}</details></div>` : ""}`;
    fanChart(document.getElementById("fan"), fc.fan, r.price, ccy, (v) => window.METRICS.price(r, v));
    bindValueSwitch(app);
    if (window.EXPERTS) window.EXPERTS.stockCard(document.getElementById("experts-card"), r);
    if (window.NEWS) window.NEWS.render(document.getElementById("news-card"), r);
    if (window.PRO) window.PRO.stockCard(document.getElementById("pro-card"), r, raw);
    if (window.BRIEF) window.BRIEF.render(document.getElementById("signals-card"), r);      // before the chart, which announces the prices it has read
    if (window.PCHART) window.PCHART.render(document.getElementById("price-chart"), r);
    // the header's price against the chart's latest bar: more than one price step apart is pointed out, with why
    const CLOSE = ["official close " + r.price_date, "official closing price of " + r.price_date];
    const pxCheck = { hero: { price: r.price, what: CLOSE }, chart: null };
    function checkPrices() {
      const el = document.getElementById("price-check"), c = pxCheck.chart, h = pxCheck.hero;
      if (!el) return;
      if (!c || !window.METRICS.apart(r, h.price, c.close)) { el.innerHTML = ""; return; }
      const cw = Array.isArray(c.what) ? c.what : [c.what, c.what], step = window.METRICS.price(r, window.METRICS.step(r));
      el.innerHTML = `<span class="flag">⚠ ${L(`The chart's last bar (${esc(cw[0])}) closed at ${pxf(r, c.close)}, more than one price step (${step}) from the ${esc(h.what[0])} shown above: different timestamps or feeds (the official close is set by the closing auction; the 5-minute bars end with the last trade).`,
        `The chart's latest bar (${esc(cw[1])}) ended at ${pxf(r, c.close)}, more than one price step (${step}) away from the ${esc(h.what[1])} shown above. They come from different moments or sources (the official closing price is set in the closing auction; the chart's 5-minute bars end with the last trade).`)}</span>`;
    }
    const onChartLast = (e) => {
      if (!document.body.contains(app) || !document.getElementById("price-check")) { document.removeEventListener("pchart:last", onChartLast); return; }
      if (!e.detail || e.detail.id !== r.id) return;
      pxCheck.chart = e.detail; checkPrices();
    };
    document.addEventListener("pchart:last", onChartLast);
    if (window.LIVE) {   // the latest delayed price, kept up to date while the page is open
      const liveEl = document.getElementById("live-price");
      const heroEl = document.getElementById("hero-price"), closeHTML = heroEl ? heroEl.innerHTML : "";
      const showLive = async (fresh) => {
        if (!document.body.contains(liveEl)) { stopLive(); return; }
        const q = await window.LIVE.quote(r, fresh), h = liveLine(q, r, ccy);
        liveEl.innerHTML = h.line;
        if (heroEl) heroEl.innerHTML = h.big || closeHTML;
        pxCheck.hero = h.big ? { price: h.price, what: h.what } : { price: r.price, what: CLOSE };
        checkPrices();
      };
      const stopLive = window.LIVE.watch((ch) => { if (ch[r.market]) showLive(true); });
      showLive(false);
    }
    // thin trading: daily value traded, 5-minute slots without a trade, estimated spread
    const onChartData = (e) => {
      if (!e.detail || e.detail.id !== r.id) return;
      document.removeEventListener("pchart:data", onChartData);
      const el = document.getElementById("liq-badge"), Q = window.METRICS.liquidity(r, (e.detail.P || {}).d, e.detail.I);
      if (!el || !Q.low) return;
      const parts = [];
      if (Q.why.includes("turnover")) parts.push([`typical daily turnover only ${compact(Q.turnover, ccy)}`, `on a typical day only ${compact(Q.turnover, ccy)} of it is traded`]);
      if (Q.why.includes("empty")) parts.push([`no trades in ${pct(Q.empty, 0)} of the last session's 5-minute intervals`, `in ${pct(Q.empty, 0)} of the last session's 5-minute slots nobody traded it`]);
      if (Q.why.includes("spread")) parts.push([`estimated bid-ask spread ${pct(Q.spread, 2)}`, `the estimated gap between buying and selling prices is ${pct(Q.spread, 2)}`]);
      const j = (q) => esc(parts.map((x) => x[q]).join("; "));
      el.innerHTML = `<span class="pill pill-warn">${L("Low liquidity", "Hardly traded")}</span> ${L(`${j(0)}. Orders may execute at worse prices than displayed (slippage), and larger orders can move the price.`, `${j(1)}. Your order may be filled at a worse price than shown (slippage), and a bigger order can move the price.`)}`;
    };
    document.addEventListener("pchart:data", onChartData);
    if (window.SIMUI) window.SIMUI.render(document.getElementById("sim-card"), r);
    if (window.SELLUI) window.SELLUI.render(document.getElementById("sell-card"), r);
    if (window.QTUI) window.QTUI.render(document.getElementById("qt-card"), r);
    window.INVEST.wireBudget(r);
    window.INVEST.wireLeverage(r);
    const upd = () => {
      const pv = parseFloat(document.getElementById("pv").value) || 0, prof = document.getElementById("prof").value;
      const hz = (document.getElementById("hz") || {}).value || "252";
      const si = Object.assign({}, r.sizing_inputs, (r.sizing_by_horizon || {})[hz] || {});
      const s = positionSize(si, sc, prof, pv);
      const stH = hz === "252" ? null : ((r.short_term || {}).horizons || {})[hz];
      // after the reader's trading costs, on this position's size (site/fees.js; defaults = the nightly run's)
      const fx = window.FEES ? window.FEES.afterCosts(r, hz, Object.assign({}, window.FEES.get(r), { position: Math.max(1, s.amount) })) : null;
      const expRet = fx && isNum(fx.net) ? fx.net : stH ? stH.expected_net : fc.expected_total_return - (fc.round_trip_cost || 0);
      const badLoss = stH ? stH.es_99 : fc.es_99;
      const BT = BINDING_TEXT[s.binding] || ["the target is zero", "the target is zero"], hzn = esc(window.INVEST.HORIZON_NAME[hz].toLowerCase()), lot = r.board_lot > 1;
      document.getElementById("sizeout").innerHTML = s.shares > 0 ? `
        <div class="grid g4" style="grid-template-columns:repeat(3,1fr)">
          <div class="stat"><div class="label">${L("Quantity", "Buy")}</div><div class="value">${s.shares.toLocaleString()} shares</div>${lot ? `<div class="muted small">${s.lots} ${L("board lots", "lots")} × ${r.board_lot}</div>` : ""}</div>
          <div class="stat"><div class="label">${L("Notional", "Amount")}</div><div class="value">${money(s.amount, ccy, 0)}</div></div>
          <div class="stat"><div class="label">${L("Portfolio weight", "Share of your money")}</div><div class="value">${pct(s.actual, 1)}</div></div></div>
        ${L.p(`Binding constraint: ${BT[0]}. Full Kelly weight: ${pct(s.full, 0)}; target weight after caps: ${pct(s.w, 1)}.${sc.rating === "Hold" ? " Rated Hold: the size is halved, and it should be held only within a diversified portfolio." : ""}`,
          `Limited by ${BT[1]}. The full Kelly formula would say ${pct(s.full, 0)}; after the limits, the target is ${pct(s.w, 1)}.${sc.rating === "Hold" ? " Rated Hold, so the size is halved: buy it only as part of a spread-out portfolio." : ""}`, "small")}
        ${L.p(`Expected P&L on this position over ${hzn}, net of transaction costs: <b class="${cls(expRet)}">${money(s.amount * expRet, ccy, 0)}</b>; in a 1-in-100 adverse scenario the loss could be about ${money(s.amount * badLoss, ccy, 0)}.`,
          `Average expected gain on this position over ${hzn}, after trading costs: <b class="${cls(expRet)}">${money(s.amount * expRet, ccy, 0)}</b>. In a very bad case (1 in 100) it could lose about ${money(s.amount * badLoss, ccy, 0)}.`, "small")}`
        : `<div class="stat"><div class="value">0 shares</div></div>${(() => {
            const small = s.w > 0, unit = lot ? "board lot" : "share", one = money(si.price * Math.max(r.board_lot, 1), ccy, 0), amt = money(s.w * pv, ccy, 0), w = pct(s.w, 1), neg = !sc.sizing.allowed && (sc.rating === "Reduce" || sc.rating === "Avoid");
            return L.p((small ? `The target allocation of ${amt} (${w} of the portfolio, constrained by ${BT[0]}) is below one ${unit} (${one}), so no purchase.` : `No purchase indicated: ${BT[0]}.`) + (neg ? " For an existing holding, the model's view is negative." : ""),
              (small ? `The suggested amount, ${amt} (${w} of your money, limited by ${BT[1]}), is less than one ${unit} (${one}), so buy nothing.` : `No purchase suggested: ${BT[1]}.`) + (neg ? " If you already own it, the model's view is negative." : ""), "small");
          })()}`;
    };
    document.getElementById("pv").oninput = upd; document.getElementById("prof").onchange = upd;
    if (document.getElementById("hz")) document.getElementById("hz").onchange = upd;
    const updFees = (e) => { if (!document.getElementById("sizeout")) { document.removeEventListener("fees:change", updFees); return; } if (!e.detail || e.detail.market === r.market) upd(); };
    document.addEventListener("fees:change", updFees);
    upd();
  }
  function etfCard(r) {
    const e = r.etf || {}, st = r.short_term || {}, fc = r.forecast, lv = isNum(e.leverage) ? (e.leverage > 0 ? "+" : "") + e.leverage + "x" : "", inv = isNum(e.leverage) && e.leverage < 0;
    return `<div class="card"><h2>${L("ETF profile", "About this fund")}</h2>
      <table class="small"><tbody>
        <tr><td>${L("Exposure", "What it holds")}</td><td>${esc(e.category || "–")}</td></tr>
        <tr><td>${L("Structure", "Type")}</td><td>${e.leveraged_inverse ? `<span class="flag">${lv ? L(lv + " daily ", lv + " a day ") : ""}${inv ? T("inverse_etf", "inverse fund") : T("leveraged_etf", "leveraged fund")}</span>` : L("Unleveraged fund (no daily reset)", "Plain fund (no daily-reset leverage)")}</td></tr>
        ${e.leveraged_inverse && isNum(e.decay_1y) ? `<tr><td>${T("volatility_decay", "Volatility decay")} (Eq 80)</td><td>${L(`about ${pct(e.decay_1y, 0)} a year / ${pct(e.decay_1m, 1)} a month from daily resets if the index ends unchanged`, `about ${pct(e.decay_1y, 0)} a year / ${pct(e.decay_1m, 1)} a month lost from starting again every day, if the index ends where it started`)}</td></tr>` : ""}
        <tr><td>${T("beta", "Beta")} ${L(`to ${r.market === "HK" ? "the Hang Seng Index" : "the S&P 500"}`, `(how strongly it follows ${r.market === "HK" ? "the Hang Seng Index" : "the S&P 500"})`)}</td><td>${num((r.signals || {}).beta, 2)}</td></tr>
        <tr><td>${T("trading_cost", "Round-trip transaction cost", "Cost to buy and later sell")}</td><td>${pct(st.round_trip_cost, 2)}${r.market === "HK" ? L(" (no stamp duty on ETFs)", " (no stamp duty on ETFs)") : ""}</td></tr>
        <tr><td>${T("volatility", "Annualised volatility (1-year forecast)", "Usual yearly swing (1-year forecast)")}</td><td>${pct(fc.volatility.sigma_1y, 0)}</td></tr>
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
  function closeHero(r) {
    const d = r.price_date ? new Date(r.price_date + "T12:00:00Z").toLocaleDateString("en-GB", { weekday: "short", day: "numeric", month: "short", year: "numeric", timeZone: "UTC" }) : "";
    const when = r.market === "HK" ? ["closing auction, ends 16:08–16:10 HKT", "set in the closing auction, which ends 16:08–16:10 Hong Kong time"] : ["closing auction, 16:00 New York time", "set in the closing auction at 16:00 New York time"];
    return `<b>${pxf(r, window.METRICS.snap(r.price, window.METRICS.step(r)))}</b> <span class="tag"${L.attr("title", "Official closing price of the exchange", "The exchange's official closing price for the day")}>${L("Official close", "Closing price")}</span>`
      + ` <span class="muted small">${esc(d)} (${L(when[0], when[1])})${r.stale_days > 1 ? ` · <span class="flag">${L(`price ${r.stale_days} days old`, `this price is ${r.stale_days} days old`)}</span>` : ""}</span>`;
  }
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
    const S = window.SIMPLE;
    return cats.map((c) => `<h3>${catName(c)}</h3><table class="small eq-table"><thead><tr><th style="width:34px">#</th><th style="width:34%">${L("Method", "Method (what it checks)")}</th><th>${L(`Result for ${esc(r.symbol)}`, `What it says about ${esc(r.symbol)}`)}</th><th class="num">${L("Value", "Number")}</th></tr></thead><tbody>
      ${window.EQUATIONS.filter((e) => e.c === c).map((e) => {
        const v = r.equations[String(e.n)] || { status: "not available" };
        const ub = (window.USED_BY || {})[e.n], ubp = (window.USED_BY_PLAIN || {})[e.n] || ub, st = (S.STATUS_TITLE || {})[v.status] || [v.status, v.status];
        return `<tr><td>${e.n}</td><td><b>${L(esc(e.name), esc(e.np || e.name))}</b>${tierTag(e.n)}<div class="muted">${L(esc(e.pro || e.p || ""), esc(e.p || ""))}</div>${ub ? `<div class="small used-by">🏦 ${L(esc(ub), esc(ubp))}</div>` : ""}${lessonLink(e.n, r.id)}<details><summary class="small muted">${L("show the maths", "show the maths")}</summary><div class="mono">${esc(e.f)}</div><div class="small muted">Source: ${esc(e.src)}</div>${v.detail ? `<div class="small muted" style="margin-top:4px">${L("Technical detail:", "The numbers behind it:")}</div>${detailList(v.detail)}` : ""}</details></td>
          <td><span${L.attr("title", st[0], st[1])}>${S.STATUS_ICON[v.status] || ""}</span> ${S.explain(e.n, v, r)}</td><td class="num">${eqValue(e.n, v, ccy)}</td></tr>`;
      }).join("")}</tbody></table>`).join("");
  }
  function tierTag(n) {
    const t = (window.EQ_TIER || {})[n], i = (window.TIER_INFO || {})[t];
    return i ? `<span class="tier"${L.attr("title", i.text, i.ptext || i.text)}>${i.icon} ${L(esc(i.label), esc(i.plabel || i.label))}</span>` : "";
  }
  function lessonLink(n, id) {
    const l = window.SCHOOL && window.SCHOOL.lessonFor(n);
    return l ? `<div class="small"><a href="#/maths/${encodeURIComponent(id || "")}/${l}">📘 ${L("Derivation step by step", "Learn it step by step")}</a></div>` : "";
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

  // ---------------------------------------------------------------- method & track pages
  function methodPage() {
    const cats = [];
    window.EQUATIONS.forEach((e) => { if (!cats.includes(e.c)) cats.push(e.c); });
    const n = Object.values(window.EQ_TIER || {}), cnt = (k) => n.filter((x) => x === k).length;
    app.innerHTML = `<div class="card"><h2>${L("Methodology", "How it works")}</h2>
      <ol>
        ${L.li("<b>Data (after each market close, free, no API keys):</b> prices from Yahoo Finance's public chart service (a Hong Kong day Yahoo drops again is kept from the night before; fund prices of 18 and 21 December 2026 come from HKEX's daily quotations); company announcements from SEC EDGAR and HKEXnews, with Hong Kong ex-dividend dates; US financial statements from SEC EDGAR (exact filing dates); HK statements from Yahoo plus HKEX results announcements (exact release times, report text); director dealings (HKEX), insider transactions (SEC), short selling (FINRA, HKEX, SFC), option-implied volatility (HKEX), interest rates (US Treasury, HKMA), factor returns (Kenneth French) and country risk (Damodaran).",
          "<b>Collect the numbers (after each market close, free):</b> share prices from Yahoo Finance (when it loses a Hong Kong day it already had, the site keeps the one from the night before; the Hong Kong fund prices of 18 and 21 December 2026 come from the exchange's own daily file); official company news from the US regulator and the Hong Kong exchange, with the days Hong Kong dividends leave the price; US company accounts from the US regulator (SEC EDGAR, with the exact dates they came out); Hong Kong accounts from Yahoo and from the exchange's results announcements (exact times and the report text); what directors buy and sell (HKEX, SEC); how many shares are bet against (FINRA, HKEX, SFC); how much movement the options market expects (HKEX); interest rates (US Treasury, HKMA); styles of investing (Kenneth French); and country risk (Damodaran).")}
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
        ${L.li("<b>Short horizon (1 day to 1 month):</b> GJR-GARCH-t, GARCH-t, HAR and EWMA volatility forecasts are each evaluated on the last two years out of sample (QLIKE loss) and combined with the weights they earned; Hong Kong stocks with listed options also use near-month implied volatility. Paths are simulated from each stock's own past standardised daily shocks (filtered historical simulation), retaining their minimum, which gives the margin-call probability for the leverage check. For US stocks and ETFs, a fifth, forward-looking model multiplies the VIX (the options market's 30-day forecast for the market) by the stock's beta and adds its own volatility; it receives weight only if it forecast better out of sample.",
          "<b>The next day to a month:</b> four models of how bumpy prices will be (GJR-GARCH, GARCH, HAR and EWMA) are each tested on two years of days they had not seen, and the better ones count more. Hong Kong shares with options also use how much movement the options market expects soon. Thousands of short price paths are then drawn from each share's own past daily moves, keeping their lowest point, which gives the chance of a margin call in the leverage check. For US shares and funds a fifth model looks ahead: the VIX (the options market's 30-day forecast for the whole market) times how strongly the share follows the market, plus its own swings; it counts only if it forecast better in the honest test.")}
        ${L.li("<b>Data gaps:</b> when an input is missing, fallbacks are applied first: SEC tags selected year by year, revenue from alternative fields or the company's own announcement, shorter estimation windows, EWMA-filtered shocks, annual instead of half-yearly surprises. A method that cannot apply (e.g. a bankruptcy score for a bank) is marked \"not applicable\" with the reason, never imputed.",
          "<b>When something is missing:</b> the site first tries other sources: other lines of the SEC accounts, sales from the company's own announcement, a shorter history, simpler ways to measure swings, yearly instead of half-yearly surprises. If a method really can't be used (for example, a bankruptcy test made for factories, on a bank), it says \"doesn't apply\" and why. It never guesses.")}
        ${L.li("<b>ETFs:</b> without company accounts, they are assessed on prices, risk and costs with their own beta and scorecard; leveraged and inverse funds receive the daily-reset decay (Eq 80) and are never recommended for portfolios.",
          "<b>Funds (ETFs):</b> a fund has no company accounts, so it is judged on its price, risk and costs, with its own scorecard. Funds that use borrowed money or bet on falls (leveraged and inverse funds) also get their slow yearly loss worked out (Eq 80), and the site never suggests them for a portfolio.")}
        ${L.li("<b>When to sell</b> (every stock page, computed in the browser): seven exit plans are evaluated on the same simulated paths (the short-horizon model above for 1 day to 1 month, the 1-year model for longer), on randomly sampled real days, on the stock's worst stretch and on every start date in its real history. Orders fill realistically: a stop or take-profit when the day's high or low touches it, at the open after a gap. The simulated day's gap uses the stock's measured overnight share of variance; its high and low follow the Brownian bridge between open and close. Exits pay the market's selling cost (stamp duty included in Hong Kong). A calibration check recomputes the probabilities for every past day and compares them with outcomes.",
          "<b>When to sell</b> (on every share's page, worked out in your own browser): seven selling plans are tried on the same simulated futures (the short-term model for 1 day to 1 month, the 1-year model for longer), on randomly picked real days, on the share's worst stretch and on every start day in its real history. Orders fill the way they really do: a stop or a target when the day's high or low touches it, or at the opening price if the price jumped overnight. The simulated opening jump uses how much of this share's movement really happens overnight, and the day's high and low are drawn realistically between the opening and closing price. Selling costs (with stamp duty in Hong Kong) are taken off. Finally, the chances are worked out again for every past day and compared with what really happened.")}
      </ol>
      ${L.p("<b>Valuation safeguards:</b> cost of equity ≥ risk-free rate + 3%; discount rate ≥ risk-free rate + 2% (heavily indebted companies with cheap debt would otherwise be discounted below government yields); DCF terminal growth ≥ 3 percentage points below the discount rate; residual income omitted when book value is too small to anchor a value (e.g. after heavy buybacks); dividend model only when dividends are 40–100% of earnings; fair value scored relative to the market's median gap.",
        "<b>Safety limits when valuing a company:</b> shareholders are assumed to want at least 3% a year more than a safe interest rate; future money is turned into today's money at a rate at least 2% above that safe rate (otherwise a company full of cheap loans would look too valuable); growth in the far future is at least 3 percentage points below that rate; the \"what it owns plus extra profits\" method is skipped when what it owns on paper is very small (for example after buying back lots of its own shares); the dividend method is used only when dividends are 40–100% of profit; and the value is scored against the usual gap in its market.", "small")}
      ${L.p("<b>Two valuation methods (user-selectable):</b> both use the value-driver form of the cash-flow model (McKinsey, <i>Valuation</i>; Damodaran): free cash flow = after-tax operating profit × (1 − growth ÷ return on new capital), so reinvestment is limited to what growth requires. <i>Cautious</i> (default) starts midway between the latest and the 3-year median operating profit, fades growth towards the long-run rate each year and lets the current return on capital fade until half of its spread over the discount rate remains (at most 30%). <i>Growth-friendly</i> starts from the latest year, retains the past 3 years' revenue growth (capped at 25%) for 5 years before fading by year 10, retains three quarters of the spread (at most 40%), discounts with a beta that counts half of its excess above 1, and applies peer multiples to next year's earnings. When operating profit is unavailable, both revert to the free-cash-flow form. With three or more valuation models, one more than 3 times away from the others is excluded; Growth-friendly values above 10 times the price are excluded from its average as implausible. Both are scored against the market's typical gap under the same method, and only the fair-value criterion (10 of 100 points) differs. Select the method with the switch on the Rankings, stock, YouTube &amp; news and Invest my money pages.",
        "<b>Two ways to value a company, you choose:</b> both work out the cash the business can pay out: profit after tax × (1 − growth ÷ return on new money invested), so a company puts back only what its growth needs. <i>Cautious</i> (the default) starts halfway between the latest year's and the middle of the last 3 years' operating profit, slows growth every year towards the long-run rate, and lets today's high returns shrink until half of their advantage is left (at most 30%). <i>Growth-friendly</i> starts from the latest year, keeps the last 3 years' sales growth (at most 25% a year) for 5 years before slowing it down by year 10, keeps three quarters of the advantage (at most 40%), treats risk more gently (counts only half of the beta above 1), and compares with similar companies using next year's profits. If operating profit is missing, both use a simpler cash-flow method. When there are three or more values, one that is more than 3 times away from the others is left out, and Growth-friendly values above 10 times the price are left out as unbelievable. Both are scored against the market's usual gap, and only the value check (10 of the 100 points) differs. Choose with the switch on the Rankings, share, YouTube &amp; news and Invest my money pages.", "small")}
      <h3>${L("How advanced are these models?", "Are these the most advanced models?")}</h3>
      ${L.p("Banks' proprietary models are confidential and cannot be replicated exactly. This site uses the published versions that banks, regulators and funds developed or adopted: J.P. Morgan's RiskMetrics, the Basel Committee's Expected Shortfall and traffic-light backtest, the Federal Reserve's stress-testing approach, Moody's KMV default model, MSCI Barra-style risk decomposition, Goldman Sachs' Black-Litterman, and peer-reviewed factor and machine-learning research used by quantitative funds such as AQR. Every equation below carries a label:",
        "Banks keep their own models secret, so no website can copy them exactly. This site uses the published versions that banks, regulators and funds built or use: J.P. Morgan's RiskMetrics, the Basel Committee's Expected Shortfall and traffic-light test, the Federal Reserve's stress tests, Moody's KMV default model, MSCI Barra-style risk splits, Goldman Sachs' Black-Litterman, and tested university research used by computer-run funds such as AQR. Every equation below has a label:", "small")}
      <ul class="small">${Object.entries(window.TIER_INFO || {}).map(([k, i]) => `<li>${i.icon} <b>${L(esc(i.label), esc(i.plabel || i.label))}</b> (${cnt(k)}): ${L(esc(i.text), esc(i.ptext || i.text))}</li>`).join("")}</ul>
      ${L.p('Sophistication is not an objective in itself: a model earns weight in the forecasts only by forecasting better out of sample. Every equation links to a step-by-step derivation (<a href="#/maths">Learn the maths</a>).',
        'Being advanced isn\'t the goal in itself: a model only gets a say in the forecasts if it forecasts better on data it had not seen. Every equation links to a lesson that works it out step by step (<a href="#/maths">Learn the maths</a>).', "small")}
      ${L.p("<b>Limitations:</b> no model forecasts prices exactly; free data has gaps (delisted stocks are missing, so backtests of the 1-year ranking model are upward-biased: see survivorship bias on the Track record page; some HK reports can't be parsed). Every gap is disclosed on the stock page rather than filled with assumptions.",
        "<b>What it can't do:</b> no model can predict prices exactly. Free data has gaps: companies that left the stock market are missing, so the past tests of the 1-year model look better than real life (see survivorship bias on the Track record page), and some Hong Kong reports can't be read by the computer. Every gap is shown on the share's page instead of being filled with guesses.", "small muted")}</div>
      ${cats.map((c) => `<div class="card"><h2>${catName(c)}</h2><div style="overflow:auto"><table class="small"><thead><tr><th>#</th><th>${L("Method", "What it does")}</th><th>${L("Rationale", "Why it is used")}</th><th>${L("Institutional use", "Who uses it")}</th><th>Source</th></tr></thead><tbody>
        ${window.EQUATIONS.filter((e) => e.c === c).map((e) => `<tr><td>${e.n}</td><td><b>${L(esc(e.name), esc(e.np || e.name))}</b>${tierTag(e.n)}<div>${L(esc(e.pro || e.p || ""), esc(e.p || ""))}</div>${lessonLink(e.n, "")}<details><summary class="small muted">${L("show the maths", "show the maths")}</summary><div class="mono">${esc(e.f)}</div></details></td><td>${L(esc(e.why), esc(e.wp || e.why))}</td><td>${L(esc((window.USED_BY || {})[e.n] || ""), esc((window.USED_BY_PLAIN || {})[e.n] || (window.USED_BY || {})[e.n] || ""))}</td><td class="muted">${esc(e.src)}</td></tr>`).join("")}
      </tbody></table></div></div>`).join("")}`;
  }
  async function trackPage() {
    await loadIndex();
    const [us, hk] = await Promise.all([loadMarket("US"), loadMarket("HK")]);
    const ra = window.INVEST.rangeTrack;
    const lt = state.meta.live_track_record || {};
    const st = window.WORDS ? window.WORDS.tr(lt.status || "") : [lt.status || "", lt.status || ""];
    const H = (us) => [L(`${us ? "United States" : "Hong Kong"}: 1-year model, walk-forward backtest`, `${us ? "United States" : "Hong Kong"}: how the 1-year model did on past years it had not seen`),
      L(`${us ? "United States" : "Hong Kong"}: short-horizon models (1 day to 1 month)`, `${us ? "United States" : "Hong Kong"}: how the short-term models did (1 day to 1 month)`)];
    const D = L("Direction models", "Guessing which way prices will go");
    app.innerHTML = `<div class="card"><h2>${L("Live track record", "How the forecasts turned out, live")}</h2>
      ${lt.status === "ok" ? L.p(`Forecasts issued one year ago: ${pct(lt.inside_80pct_band, 1)} of prices ended inside the 80% interval (target 80%); directional accuracy ${pct(lt.direction_hit_rate, 1)} (n = ${lt.n}).`,
          `Forecasts made one year ago: ${pct(lt.inside_80pct_band, 1)} of prices ended inside the "80% likely" range (it should be about 80%), and the direction was right ${pct(lt.direction_hit_rate, 1)} of the time (${lt.n} forecasts checked).`)
        : `<p class="muted">${L(`${esc(st[0])}${lt.first_archive ? ` (first archived forecast: ${esc(lt.first_archive)})` : ""}.`, `${esc(st[1])}${lt.first_archive ? ` (the first saved forecasts are from ${esc(lt.first_archive)})` : ""}.`)}</p>`}</div>
      <div class="card"><h2>${H(true)[0]}</h2>${trackTable(us)}</div>
      <div class="card"><h2>${H(true)[1]}</h2>${ra(us)}<h3>${D}</h3>${window.INVEST.shortTrack(us)}</div>
      <div class="card"><h2>${H(false)[0]}</h2>${trackTable(hk)}</div>
      <div class="card"><h2>${H(false)[1]}</h2>${ra(hk)}<h3>${D}</h3>${window.INVEST.shortTrack(hk)}</div>`;
  }

  // ---------------------------------------------------------------- router
  async function route() {
    const h = decodeURIComponent(location.hash || "#/");
    window.scrollTo(0, 0);
    try {
      if (h.startsWith("#/stock/")) await stockPage(h.slice(8));
      else if (h === "#/method") methodPage();
      else if (h === "#/learn") app.innerHTML = window.PLAIN.guide(window.SIMPLE.proGuide());
      else if (h === "#/invest") await window.INVEST.investPage(app);
      else if (h.startsWith("#/maths")) await window.SCHOOL.page(app, h.length > 8 ? h.slice(8) : null);
      else if (h === "#/track") await trackPage();
      else if (h === "#/experts") await window.EXPERTS.page(app);
      else if (h === "#/quick") await window.QUICK.page(app);
      else if (h === "#/pro") await window.PRO.page(app);
      else await home();
    } catch (e) {
      app.innerHTML = `<div class="card"><h2>${L("Data not available", "Data not available yet")}</h2><p class="muted">${esc(e.message)}. ${L("The nightly job may not have run yet.", "The nightly update may not have run yet. Please try again later.")}</p></div>`;
    }
  }
  window.addEventListener("hashchange", route);
  route();
})();
