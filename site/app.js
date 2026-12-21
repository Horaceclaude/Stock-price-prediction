/* Stock Price Prediction - static front end. Reads the JSON written nightly by engine/run.py. */
(function () {
  "use strict";
  function uncTitle(u, etf) {   // Eq 89: what the uncertainty rating is made of
    const p = u.parts || {}, pc = (x) => (x == null ? "n/a" : "±" + Math.round(Math.expm1(x) * 100) + "%");
    if (etf) return "How uncertain this fund's outcome is (Eq 89). An ETF has no value estimate, so this is its typical yearly price swing (volatility " + (p.price == null ? "n/a" : Math.round(p.price * 100) + "%") + "). Higher uncertainty lowers the confidence and the suggested position size.";
    return "How wide the range of sensible values is (Eq 89). Value models disagree by " + pc(p.models) + "; the price and the fair value differ by " + (p.market == null ? "n/a" : Math.round(Math.expm1(2 * p.market) * 100) + "% (the larger above the smaller)") + "; yearly price swings add " + pc(p.price) + ". Higher uncertainty lowers the confidence and the suggested position size.";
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
    return `<div class="vmode small"><b>Value method:</b> <span class="seg">
        <button data-vm="cautious" class="${m === "cautious" ? "on" : ""}">Cautious</button><button data-vm="growth" class="${m === "growth" ? "on" : ""}" ${available ? "" : "disabled"}>Growth-friendly</button></span>
        ${available ? "" : `<span class="muted">Growth-friendly appears after the next nightly update.</span>`}
        <details class="vm-help"><summary>What's the difference?</summary>
          <p><b>Cautious</b> (the default): values a company on its operating profit after tax (a peak year counts only half), with growth slowing every year towards about 3%, reinvesting what that growth needs, and keeping half of its edge over the cost of capital in the long run. It suits most companies but tends to undervalue exceptional fast growers.</p>
          <p><b>Growth-friendly</b>: starts from the latest year's operating profit after tax, keeps the recent sales growth (up to 25% a year) for 5 years before it slows, lets the company keep three quarters of its edge, uses a calmer discount rate (crash years make shares look riskier) and next year's profits. Closer to analysts' values for fast growers, but too generous when a boom ends, for example chip or commodity companies at a peak.</p>
          <p>Only the value part of the score changes (up to 10 of the 100 points); risk, trend and the forecast stay the same. Values are compared with the market's typical gap under the same method, so some ratings go up and some go down. Your choice applies to every page and is remembered in this browser.</p>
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
  const T = (k, label) => window.PLAIN.term(k, label);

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
      else if (q.value.trim()) app.innerHTML = `<div class="card"><h2>Not covered</h2><p>“${esc(q.value)}” is not in the covered universe yet. The nightly job adds stocks over time; check the spelling (US: ticker like AAPL or SPY, HK: code like 0700 or 2800).</p></div>`;
    } else if (e.key === "Escape") { sug.style.display = "none"; }
  });
  sug.addEventListener("click", (e) => { const d = e.target.closest("[data-id]"); if (d) go(d.dataset.id); });
  document.addEventListener("click", (e) => { if (!e.target.closest(".search")) sug.style.display = "none"; });
  function go(id) { sug.style.display = "none"; q.value = ""; location.hash = "#/stock/" + encodeURIComponent(id); }

  // ---------------------------------------------------------------- home: rankings
  const SORTS = {
    sc: ["Score (high to low)", (x) => -(x.sc || 0)],
    w1: ["1-week expected return after costs", (x) => -(isNum(x.w1) ? x.w1 : -9)],
    calm: ["Calmest next day (smallest typical move)", (x) => isNum(x.s1) ? x.s1 : 9],
    wild: ["Biggest next-day moves", (x) => -(isNum(x.s1) ? x.s1 : 0)],
    er: ["1-year expected return", (x) => -(isNum(x.er) ? x.er : -9)],
  };
  async function home() {
    await loadIndex();
    const meta = state.meta;
    const counts = { US: 0, HK: 0, ETF: 0 };
    state.index.forEach((x) => { counts[x.m] = (counts[x.m] || 0) + 1; if (x.t === "ETF") counts.ETF += 1; });
    let rows = state.index.filter((x) => (state.market === "ALL" || x.m === state.market) && (state.rating === "ALL" || x.rt === state.rating)
      && (state.kind === "ALL" || (state.kind === "ETF") === (x.t === "ETF")));
    const key = (SORTS[state.sort] || SORTS.sc)[1];
    rows = rows.slice().sort((a, b) => key(a) - key(b));
    const tab = (k, label) => `<button class="${state.market === k ? "on" : ""}" data-m="${k}">${label}</button>`;
    const ktab = (k, label) => `<button class="${state.kind === k ? "on" : ""}" data-k="${k}">${label}</button>`;
    const rtab = (k) => `<button class="${state.rating === k ? "on" : ""}" data-r="${k}">${k === "ALL" ? "All ratings" : k}</button>`;
    const tag = (x) => x.t === "ETF" ? ` <span class="tag">ETF</span>${x.li ? ` <span class="tag warn">${isNum(x.lv) ? x.lv + "x" : "L/I"}</span>` : ""}` : "";
    app.innerHTML = `
      <div class="card plain"><h2>New here? Start in 3 steps</h2><ol>
        <li><b>Read the <a href="#/learn">Beginner's guide</a></b> (about 10 minutes). It explains the basics and how professionals invest, step by step.</li>
        <li><b>Look up a company or fund</b> in the search box (for example AAPL, 0700, SPY or 2800) and read <b>The short answer</b> at the top: four plain questions with a traffic light each, plus a report card.</li>
        <li><b>Have an amount to invest?</b> <a href="#/invest">Invest my money</a> builds a spread-out plan (US in USD, Hong Kong in HKD) and tells you exactly how many shares to buy, with what you might gain or lose.</li></ol></div>
      <div class="notice small">Every number here is produced by a quantitative model from public data and is refreshed nightly.
        Forecasts are probability ranges, not promises, and this is not investment advice. Short-term ranges (how much prices swing) are measured honestly on the Track record page; short-term direction is close to a coin flip.</div>
      <div class="card"><div class="grid g4">
        <div class="stat"><div class="label">Stocks and ETFs covered</div><div class="value">${state.index.length.toLocaleString()}</div><div class="muted small">US ${counts.US || 0} · HK ${counts.HK || 0} · of which ETFs ${counts.ETF}</div></div>
        <div class="stat"><div class="label">Last update (UTC)</div><div class="value" style="font-size:18px">${esc((meta.generated_utc || "").replace("T", " "))}</div></div>
        <div class="stat"><div class="label">Risk-free, 1 year</div><div class="value" style="font-size:18px">US ${pct(meta.risk_free.US, 2)} · HK ${pct(meta.risk_free.HK, 2)}</div></div>
        <div class="stat"><div class="label">Coverage stage</div><div class="value" style="font-size:18px">${meta.phase === "all" ? "All listed stocks" : meta.phase === "phase1" ? "Largest stocks (phase 1)" : esc(meta.phase)}</div></div>
      </div></div>
      <div id="experts-home"></div>
      <div class="card">
        <h2>Rankings</h2>
        <div id="live-strip" class="small muted"></div>
        <p class="small">These rank by the next year. Trading for a day to a week instead? See <a href="#/quick"><b>Quick trades</b></a>, which ranks by the next day, 3 days and week after trading costs.</p>
        ${valueSwitch(!!(state.indexRaw[0] || {}).rt2)}
        <div class="tabs">${tab("ALL", "All markets")}${tab("US", "United States")}${tab("HK", "Hong Kong")}</div>
        <div class="tabs">${ktab("ALL", "Stocks and ETFs")}${ktab("S", "Stocks")}${ktab("ETF", "ETFs")}</div>
        <div class="tabs">${["ALL", "Strong Buy", "Buy", "Hold", "Reduce", "Avoid"].map(rtab).join("")}</div>
        <div class="controls"><label>Sort by<select id="sort">${Object.entries(SORTS).map(([k, v]) => `<option value="${k}" ${k === state.sort ? "selected" : ""}>${v[0]}</option>`).join("")}</select></label></div>
        <div style="overflow:auto"><table>
          <thead><tr><th>Name</th><th>Market</th><th class="num">Price</th><th class="num">Score</th><th>Rating</th><th class="num">Typical 1-day move</th><th class="num">1-week expected (after costs)</th><th class="num">Expected 1-y return</th><th class="num">P(price up, 1 y)</th></tr></thead>
          <tbody>${rows.slice(0, 300).map((x) => `<tr class="click" data-id="${esc(x.id)}">
            <td><b>${esc(x.s)}</b>${tag(x)} <span class="muted">${esc(x.n)}</span></td><td>${esc(x.m)}</td>
            <td class="num livep" data-lp="${esc(x.id)}">${lp(x)}</td><td class="num"><b>${num(x.sc, 0)}</b></td><td>${badge(x.rt)}</td>
            <td class="num">${isNum(x.s1) ? "±" + pct(x.s1, 1) : "–"}</td><td class="num ${cls(x.w1)}">${pct(x.w1, 2, true)}</td>
            <td class="num ${cls(x.er)}">${pct(x.er, 1, true)}</td><td class="num">${pct(x.pu, 0)}</td></tr>`).join("")}</tbody>
        </table></div>
        <p class="muted small">${rows.length > 300 ? "Showing the first 300 of " + rows.length + ". " : ""}Price: the latest price from the live feed when the market has traded since the last full update (with today's change), otherwise the last close. Click a row or search for anything covered. "Typical 1-day move" is one standard deviation: about 2 days in 3 move less than this. The orange tag marks leveraged or inverse ETFs.</p>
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
    const L = window.LIVE, strip = document.getElementById("live-strip");
    if (!L || !strip) return;
    if (!homeWatch) homeWatch = L.watch(() => { if (document.getElementById("live-strip")) homeLive(null, true); else { homeWatch(); homeWatch = null; } });
    const [qs, st] = await Promise.all([Promise.all(["US", "HK"].map((m) => L.quotes(m, fresh))), L.status(fresh)]);
    const by = { US: qs[0], HK: qs[1] }, mst = (st && st.markets) || {};
    strip.innerHTML = ["HK", "US"].map((m) => {
      const u = mst[m] && mst[m].updated ? Math.max(0, Math.round((Date.now() - new Date(mst[m].updated).getTime()) / 60000)) : null;
      return `<span><span class="live-dot ${L.session(m).name === "regular" ? "on" : ""}"></span>${esc(L.marketLine(m, mst[m]))}${u != null ? ` Prices checked ${u < 1 ? "just now" : u + " min ago"}.` : ""}</span>`;
    }).join("");
    const idx = new Map((state.index || []).map((x) => [x.id, x]));
    document.querySelectorAll("[data-lp]").forEach((td) => {
      const x = idx.get(td.dataset.lp), lq = x && by[x.m], q = lq && lq.q[x.id];
      const pd = x && x.pd ? String(x.pd) : (state.meta.price_dates || {})[x && x.m] || "";
      const newer = q && (q.date > pd || (q.date === pd && q.session === "post")) && pd;
      // after hours of the day the full update has: the change since that day's official close
      const ch = newer && q.session === "post" && q.date === pd && x.p > 0 ? q.price / x.p - 1 : q && q.change;
      td.innerHTML = newer ? `<span title="${esc((q.session === "pre" ? "Pre-market" : q.session === "post" ? "After hours" : "Live") + " at " + q.at + ", delayed; last close " + lp(x))}">${lp(x, q.price)} <span class="small ${cls(ch)}">${pct(ch, 1, true)}</span>${q.session !== "regular" ? ` <span class="tag">${q.session === "pre" ? "pre" : "AH"}</span>` : ""}</span>` : lp(x);
    });
  }

  // ---------------------------------------------------------------- live price line (stock page)
  function liveLine(q, r, ccy) {
    if (!q) return { big: "", line: "" };
    const L = window.LIVE, sess = L.session(r.market).name, delayed = `delayed${r.market === "HK" ? " at least 15 minutes" : ""}`;
    // "today" only while it is still that day on the exchange's clock; otherwise the date (e.g. late at night)
    const isToday = q.date === L.session(r.market).date;
    const dayName = isToday ? "today" : "on " + new Date(q.date + "T12:00:00Z").toLocaleDateString("en-GB", { weekday: "short", day: "numeric", month: "short", timeZone: "UTC" });
    let label, ch, base, extra = "";
    if (q.session === "pre") { label = "Pre-market"; ch = q.change; base = "since the last close"; }
    else if (q.session === "post" && q.sameDay) { label = "After hours"; ch = r.price > 0 ? q.price / r.price - 1 : q.extChange; base = `since the close ${dayName}`; }   // the official close
    else if (q.session === "post") {
      label = "After hours"; ch = q.change; base = "since the last close";
      extra = ` Close ${dayName} (provisional): ${money(q.reg, ccy)} <span class="${cls(q.regChange)}">${pct(q.regChange, 2, true)}</span>.`;
    } else if (["after", "weekend", "post", "before"].includes(sess) || !isToday) { label = `Close ${dayName} (provisional)`; ch = q.change; base = "since the previous close"; }
    else { label = "Live"; ch = q.change; base = "since the last close"; }
    const P = (x) => pxf(r, window.METRICS.snap(x, window.METRICS.step(r)));
    const big = `<b>${P(q.price)}</b> <span class="${cls(ch)}" style="font-size:16px"><b>${pct(ch, 2, true)}</b></span> <span class="tag" title="A delayed quote from the live feed, not the exchange's official close">${esc(label)} · delayed quote</span>`
      + ` <span class="muted small">official close ${esc(r.price_date)}: ${P(r.price)}</span>`;
    const line = `<span class="muted">${esc(label)} price at ${esc(q.at)}, ${delayed}; the change is ${esc(base)}.${extra} Scores use official closing prices: the full update after each close (16:40 HKT, 16:25 New York time) recalculates them.</span>`;
    return { big, line, price: q.price, what: `${label.toLowerCase()} quote at ${q.at}` };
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
    el.innerHTML = `<div class="chart-wrap"><svg viewBox="0 0 ${W} ${H}" role="img" aria-label="1-year price forecast fan chart">
      ${ticks.map((v) => `<line x1="${ml}" x2="${W - mr}" y1="${y(v)}" y2="${y(v)}" stroke="var(--border)" stroke-width="1"/>
        <text x="${ml - 8}" y="${y(v) + 4}" text-anchor="end" font-size="12" fill="var(--text-secondary)">${num(v, v < 10 ? 2 : 0)}</text>`).join("")}
      ${months.map((m) => `<text x="${x(m * 21)}" y="${H - 12}" text-anchor="middle" font-size="12" fill="var(--text-secondary)">${m === 0 ? "Today" : "+" + m + "m"}</text>`).join("")}
      <polygon points="${area("q25", "q975")}" fill="var(--band-95)" stroke="var(--surface-1)" stroke-width="1"/>
      <polygon points="${area("q100", "q900")}" fill="var(--band-80)" stroke="var(--surface-1)" stroke-width="1"/>
      <polygon points="${area("q250", "q750")}" fill="var(--band-50)" stroke="var(--surface-1)" stroke-width="1"/>
      <line x1="${ml}" x2="${W - mr}" y1="${y(price)}" y2="${y(price)}" stroke="var(--ref-line)" stroke-width="1.5" stroke-dasharray="5 4"/>
      <polyline points="${pts.map((p) => `${x(p.day)},${y(p.q500)}`).join(" ")}" fill="none" stroke="var(--median)" stroke-width="2" stroke-linejoin="round"/>
      <text x="${W - mr}" y="${y(pts[pts.length - 1].q500) - 8}" text-anchor="end" font-size="12" fill="var(--text-primary)">Median ${fmtP(pts[pts.length - 1].q500)}</text>
      <line class="xh" x1="0" x2="0" y1="${mt}" y2="${H - mb}" stroke="var(--text-secondary)" stroke-width="1" style="display:none"/>
      <rect x="${ml}" y="${mt}" width="${W - ml - mr}" height="${H - mt - mb}" fill="transparent" class="hit"/>
    </svg><div class="tooltip"></div></div>
    <div class="legend"><span><i style="background:var(--median);height:3px"></i>Median path</span><span><i style="background:var(--band-50)"></i>50% range</span>
      <span><i style="background:var(--band-80)"></i>80% range</span><span><i style="background:var(--band-95)"></i>95% range</span>
      <span><i style="background:none;border-top:2px dashed var(--ref-line);height:0"></i>Today's price ${money(price, ccy)}</span></div>`;
    const svg = el.querySelector("svg"), tip = el.querySelector(".tooltip"), xh = el.querySelector(".xh");
    svg.addEventListener("mousemove", (ev) => {
      const r = svg.getBoundingClientRect(), sx = (ev.clientX - r.left) / r.width * W;
      let best = pts[0];
      pts.forEach((p) => { if (Math.abs(x(p.day) - sx) < Math.abs(x(best.day) - sx)) best = p; });
      xh.setAttribute("x1", x(best.day)); xh.setAttribute("x2", x(best.day)); xh.style.display = "";
      tip.innerHTML = `<b>${best.day === 0 ? "Today" : "Month " + Math.round(best.day / 21)}</b><br>Median ${money(best.q500, ccy)}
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
  const BINDING_TEXT = {
    kelly: "the Kelly fraction (expected return vs risk, Eq 61)", concentration_cap: "the concentration cap for this risk profile",
    expected_shortfall_cap: "the expected-shortfall budget (Eq 62): a 1-in-100 bad year must not cost more than the profile's budget",
    liquidity_cap: "liquidity: at most 2% of the stock's average daily traded value", rating_not_buy: "the rating is Reduce or Avoid",
    expected_return_below_cash: "the expected return does not beat cash after trading costs",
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
  function detailList(d) {
    if (!d) return "";
    return Object.entries(d).filter(([, v]) => v !== null && v !== undefined).map(([k, v]) => {
      const val = typeof v === "number" ? (Math.abs(v) >= 1000 ? compact(v) : num(v, 4)) :
        typeof v === "object" ? Object.entries(v).map(([a, b]) => `${esc(a)}: ${typeof b === "number" ? num(b, 3) : esc(b)}`).join(", ") : esc(v);
      return `<div class="small"><span class="muted">${esc(k.replace(/_/g, " "))}:</span> ${val}</div>`;
    }).join("");
  }

  // ---------------------------------------------------------------- stock page
  async function stockPage(id) {
    app.innerHTML = `<p class="muted">Loading ${esc(id)}…</p>`;
    let r;
    try { r = state.stocks[id] || (state.stocks[id] = await getJSON("stocks/" + fileId(id) + ".json")); }
    catch (e) { app.innerHTML = `<div class="card"><h2>Not found</h2><p>${esc(id)} is not in the covered universe yet.</p></div>`; return; }
    const raw = r;
    r = viewStock(r);
    const mm = await loadMarket(r.market);
    const sc = r.scorecard, fc = r.forecast, ccy = r.currency, fv = r.fair_value || {};
    const qn = fc.price_quantiles;
    app.innerHTML = `
      <div class="card"><div class="hero">
        <div style="flex:1;min-width:260px">
          <div class="muted small">${esc(r.market === "HK" ? "Hong Kong · " + r.symbol + ".HK" : "United States · " + r.symbol)} · ${r.is_etf ? "ETF · " + esc((r.etf || {}).category || "") : esc(r.peer_group || "")}</div>
          <h1>${esc(r.name)} <span class="muted">(${esc(r.symbol)})</span></h1>
          <div id="hero-price" style="font-size:22px;margin-top:4px">${closeHero(r)}</div>
          <div id="live-price" class="small"></div>
          <div id="price-check" class="small"></div>
          <div id="liq-badge" class="small"></div>
          <div style="margin-top:10px;display:flex;gap:8px;flex-wrap:wrap">${badge(sc.rating)}<span class="badge"><span>${T("confidence", "Confidence")}: ${esc(sc.confidence)}</span></span>${sc.uncertainty ? `<span class="badge" title="${esc(uncTitle(sc.uncertainty, r.is_etf))}"><span>Uncertainty: ${esc(sc.uncertainty.level)}</span></span>` : ""}<span class="badge"><span>${T("coverage", "Data coverage")} ${pct(sc.coverage, 0)}</span></span></div>
          ${sc.red_flags.length ? `<div style="margin-top:8px">${sc.red_flags.map((f) => `<div class="flag">⚠ ${esc(f)}</div>`).join("")}</div>` : ""}
        </div>
        <div style="text-align:center">${scoreRing(sc.score)}<div class="muted small">${T("score", "Score")} out of 100</div></div>
        <div id="quick-ring" class="quick-ring">${quickRing(r)}</div>
      </div>
      ${r.is_etf ? "" : `${valueSwitch(!!raw.scorecard_growth)}${raw.scorecard_growth ? (() => { const o = growthOn() ? raw.scorecard : raw.scorecard_growth;
        return `<div class="small muted">With the ${growthOn() ? "Cautious" : "Growth-friendly"} value method: <b>${esc(o.rating)}</b> (${num(o.score, 0)}/100)${o.rating === sc.rating ? ", the same rating" : ""}.</div>`; })() : ""}`}
      </div>

      <div id="price-chart"></div>

      ${window.SIMPLE.verdictCard(r)}

      <div class="card plain"><h2>In plain words</h2>${window.PLAIN.summary(r)}</div>
      <div id="pro-card"></div>
      <div id="experts-card"></div>

      <div id="quick-card"></div>

      <div id="qt-card"></div>

      ${window.INVEST.shortTermCard(r)}

      <div id="sim-card"></div>

      <div id="sell-card"></div>

      ${window.INVEST.leverageCard(r)}

      <div class="grid g2">
        <div class="card"><h2>1-year forecast</h2>
          <div class="grid g4" style="grid-template-columns:repeat(2,1fr)">
            <div class="stat"><div class="label">${T("expected_return", "Expected total return")} ${TOTAL_BADGE}</div><div class="value ${cls(fc.expected_total_return)}">${pct(fc.expected_total_return, 1, true)}</div><div class="muted small">price ${pct(fc.expected_price_return, 1, true)} + ${T("dividend", "dividends")} (${pct(fc.dividend_yield, 1)})</div></div>
            <div class="stat"><div class="label">${T("median_price", "Median target price")} ${PRICE_BADGE}</div><div class="value">${pxf(r, qn["0.5"])}</div><div class="muted small">${pct(qn["0.5"] / r.price - 1, 1, true)} vs today</div></div>
            <div class="stat"><div class="label">Probability price is higher ${PRICE_BADGE}</div><div class="value">${pct(fc.prob_price_up, 0)}</div></div>
            <div class="stat"><div class="label">Probability of beating ${T("cash", "cash")} (${pct(fc.risk_free, 1)}) ${TOTAL_BADGE}</div><div class="value">${pct(fc.prob_beat_cash, 0)}</div></div>
          </div>
          <table style="margin-top:12px"><thead><tr><th>${T("range", "Likely range in 1 year")} ${PRICE_BADGE}</th><th class="num">Low</th><th class="num">High</th></tr></thead><tbody>
            <tr><td>50% likely</td><td class="num">${pxf(r, qn["0.25"])}</td><td class="num">${pxf(r, qn["0.75"])}</td></tr>
            <tr><td>80% likely</td><td class="num">${pxf(r, qn["0.1"])}</td><td class="num">${pxf(r, qn["0.9"])}</td></tr>
            <tr><td>95% likely</td><td class="num">${pxf(r, qn["0.025"])}</td><td class="num">${pxf(r, qn["0.975"])}</td></tr>
          </tbody></table>
          <p class="small muted">Bad year ${TOTAL_BADGE}: ${T("var", "1-in-20 loss")} ${pct(fc.var_95, 0)}, ${T("es", "1-in-100 average loss")} ${pct(fc.es_99, 0)}. ${T("volatility", "Volatility")} (total, all price moves) ${pct(fc.volatility.sigma_1y, 0)} a year.</p>
          <p class="small muted"><b>Price only</b>: the share price alone. <b>Total return</b>: the price change plus the dividends paid on the way${isNum(fc.dividend_yield) && fc.dividend_yield > 0 ? ` (about ${pct(fc.dividend_yield, 1)} a year here)` : ""}. These are 12-month ranges; the fair value below is a many-year estimate, so the two can be far apart.</p>
        </div>
        <div class="card"><h2>How much to buy?</h2>
          <div class="controls">
            <label>Portfolio value (${esc(ccy)})<input id="pv" type="number" min="0" step="1000" value="100000"></label>
            <label>Holding period<select id="hz">${["1", "3", "5", "21", "252"].filter((h) => (r.sizing_by_horizon || { "252": 1 })[h]).map((h) => `<option value="${h}" ${h === "252" ? "selected" : ""}>${window.INVEST.HORIZON_NAME[h]}</option>`).join("")}</select></label>
            <label>${T("risk_profile", "Risk profile")}<select id="prof">${Object.keys(sc.sizing.profiles).map((k) => `<option value="${k}" ${k === "balanced" ? "selected" : ""}>${PROFILE_NAMES[k]}</option>`).join("")}</select></label>
          </div>
          <div id="sizeout"></div>
          <p class="small">In plain words: it puts more money into stocks with a better expected return for their risk, but never so much that one very bad year in this stock could seriously hurt your whole ${T("portfolio", "portfolio")}, and never more than a set share of it, so you stay ${T("diversification", "diversified")}.</p>
          <p class="small muted">Method: fractional ${T("kelly", "Kelly")} (Eq 61), capped by the expected-shortfall budget (Eq 62), a concentration cap and liquidity, then rounded down to whole ${r.board_lot > 1 ? T("board_lot", "board lots") + " of " + r.board_lot + " shares" : "shares"}. Lower confidence scales the Kelly part down.</p>
        </div>
      </div>

      <div class="card"><h2>Price forecast: 1-year fan chart</h2><div id="fan"></div>
        <p class="small">How to read it: the line in the middle is the most typical path; darker bands are more likely, lighter bands less likely but possible. The wider the fan, the less certain the future.</p>
        <p class="small muted">${fc.fan.length ? "Simulated from " + (fc.n_paths || 0).toLocaleString() + " paths: GJR-GARCH volatility with fat tails, jumps and calm/stressed regimes, centred on the Bayesian expected return. Dividends are taken out of the price path." : ""}</p></div>

      <div class="card"><h2>Scorecard: ${num(sc.score, 1)} / 100</h2>
        ${sc.sections.map((s) => `<h3>${esc(s.section)} <span class="grade g-${window.SIMPLE.grade(s.score / s.max)}"><b>${window.SIMPLE.grade(s.score / s.max)}</b></span> <span class="muted small">${num(s.score, 1)} / ${s.max}${s.data_available < 1 ? " · data for " + pct(s.data_available, 0) + " of points (rescaled)" : ""}</span></h3>
          <div class="small muted">${esc(window.PLAIN.SECTION_PLAIN[s.section] || "")}</div>
          <div class="bar"><span style="width:${(s.score / s.max * 100).toFixed(1)}%"></span></div>
          <table class="small" style="margin-top:6px"><tbody>${s.criteria.map((c) => `<tr><td>${esc((window.PLAIN.CRITERIA[c.criterion] || [c.description])[0])}<div class="muted" style="font-size:12px">${esc(c.description)}</div></td><td class="num" style="white-space:nowrap">${c.points === null ? '<span class="muted">no data</span>' : num(c.points, 1) + " / " + c.max}</td></tr>`).join("")}</tbody></table>`).join("")}
        <p class="small">${Object.entries(window.PLAIN.RATING_PLAIN).map(([k, v]) => `<b>${esc(k)}</b>: ${esc(v)}`).join("<br>")}</p>
        <p class="small muted">Rating rules: Strong Buy ≥ 75 with positive expected excess return, ≥ 55% chance of beating cash and no red flags; Buy ≥ 60 with positive expected excess return; Hold 45–60; Reduce 30–45; Avoid below 30 (or both distress and manipulation flags).</p>
      </div>

      ${window.PLAIN.financialCard(r)}

      <div class="grid g2">
        ${r.is_etf ? etfCard(r) : `<div class="card"><h2>${T("fair_value", "Fair value")}</h2>
          <p class="small">What one share seems to be worth based on the company's cash, profits, dividends and similar companies. Different methods disagree, so they are averaged. It is a many-year estimate, not a 12-month price target: the market can stay away from "fair value" for years (the 1-year forecast shows where the price may be in 12 months).</p>
          ${(() => { const st = window.SIMPLE.stars(r); return st ? `<p class="small"><span class="stars">${st.text}</span> price vs value (${esc(st.unc)} uncertainty: 5 stars needs a ${pct(st.D, 0)} discount)</p>` : ""; })()}
          ${(() => { if (!raw.fair_value_growth) return ""; const other = growthOn() ? raw.fair_value : raw.fair_value_growth, d = ((r.fair_value || {}).details || {}).dcf || {};
            return `<p class="small"><b>Value method: ${growthOn() ? "Growth-friendly" : "Cautious"}</b>${other && other.value ? ` · with the ${growthOn() ? "Cautious" : "Growth-friendly"} method: ${money(other.value, ccy)} (${pct(other.upside, 0, true)} vs price)` : ""}.${growthOn() && isNum(d.cash_flow_start) ? ` Its cash-flow value starts from ${compact(d.cash_flow_start, ccy)} a year, growing ${pct(d.growth_start, 0)} a year for ${d.years_held} years and then slowing to ${pct(d.growth_terminal, 1)}, discounted at ${pct(d.discount_rate, 1)} a year (Cautious method: ${pct(d.discount_rate_cautious, 1)}).` : ""} Change it at the top of the page.</p>`; })()}
          ${fv.value ? `<div class="stat"><div class="label">Weighted fair value</div><div class="value">${money(fv.value, ccy)}</div><div class="${cls(fv.upside)}">${pct(fv.upside, 1, true)} vs price</div>
            ${isNum(fv.upside_vs_market) ? `<div class="muted small">${pct(fv.upside_vs_market, 1, true)} relative to the typical ${esc(r.market)} stock (median gap ${pct(Math.exp(fv.market_median_gap) - 1, 0, true)}); the scorecard uses this relative figure.</div>` : ""}</div>` : '<p class="muted">Not enough financial data for a fair value.</p>'}
          <table style="margin-top:10px"><thead><tr><th>Model</th><th class="num">Value / share</th><th class="num">Weight</th></tr></thead><tbody>
          ${Object.entries(fv.models || {}).map(([k, v]) => `<tr><td>${esc({ dcf: "Discounted cash flow (Eq 6)", residual_income: "Residual income (Eq 8)", ddm: "Dividend discount (Eq 7)", multiples: "Peer multiples (Eq 10)" }[k] || k)}</td>
            <td class="num">${money(v, ccy)}</td><td class="num">${fv.weights && fv.weights[k] !== undefined ? pct(fv.weights[k], 0) : '<span class="muted">excluded</span>'}</td></tr>`).join("")}
          </tbody></table>
          ${(() => {     // honest notes: models left out, missing figures, and what the gap means at today's prices
            const notes = [], NAMES = { dcf: "discounted cash flow", residual_income: "residual income", ddm: "dividend discount", multiples: "peer multiples" };
            const used = Object.keys(fv.weights || {}).length, last = ((r.financials || {}).years || []).slice(-1)[0] || {};
            if ((fv.excluded_as_outlier || []).length) notes.push(`Left out because it was more than 3 times away from the other models: ${esc(fv.excluded_as_outlier.map((k) => NAMES[k] || k).join(", "))}.`);
            if (fv.value && used < 2) notes.push(`Based on only ${used} value formula${used === 1 ? "" : "s"}: treat it with extra care.`);
            if (!r.financial && !isNum(last.revenue)) notes.push("No sales figures on file for the latest year, so some checks (margins, growth) are missing.");
            if (!r.financial && r.dcf_steps && r.dcf_steps.model === "fcff") notes.push("No operating profit on file, so the cash-flow value uses the simpler free-cash-flow form, which is less reliable for fast growers.");
            if (isNum(fv.market_median_gap) && fv.market_median_gap < -0.15) notes.push(`At today's interest rates most ${r.market === "US" ? "US" : "Hong Kong"} stocks look expensive by these formulas (the typical one is ${pct(Math.exp(fv.market_median_gap) - 1, 0, true)}), so compare with that rather than reading the gap on its own: the score does.`);
            return notes.length ? `<div class="small" style="margin-top:8px"><b>Notes on this value:</b><ul>${notes.map((n) => `<li>${n}</li>`).join("")}</ul></div>` : "";
          })()}
          <p class="small muted">Statements: ${esc(r.fundamentals_source || "n/a")}${r.fiscal_year_end ? ", fiscal year ending " + esc(r.fiscal_year_end) : ""}${r.reporting_currency && r.reporting_currency !== ccy ? `, reported in ${esc(r.reporting_currency)} (converted at ${num(r.fx_reporting_to_trading, 4)})` : ""}.</p>
        </div>`}
        <div class="card"><h2>How the expected return was built</h2>
          <p class="small">Start with the return investors normally demand for this much risk, then adjust it by each model's opinion, but only as much as that kind of opinion has proven reliable in the past.</p>
          <table class="small"><tbody>
            <tr><td>Required return (CAPM${r.is_etf ? ", with the fund's own beta" : " + country premium"}, Eq 16${r.is_etf ? "" : ", 41"})</td><td class="num">${pct(fc.prior_expected_return, 2)}</td></tr>
            ${r.is_etf ? `<tr><td>Cross-sectional model alpha</td><td class="num muted">not used for ETFs</td></tr>` : `<tr><td>Cross-sectional model alpha (Eq 53–56)</td><td class="num ${cls(fc.alpha_cross_sectional)}">${pct(fc.alpha_cross_sectional, 2, true)}</td></tr>`}
            <tr><td>Posterior expected log return (Black-Litterman, Eq 31)</td><td class="num">${pct(fc.posterior_log_mean, 2, true)}</td></tr>
            ${Object.entries(fc.view_weights || {}).map(([k, v]) => `<tr><td class="muted">Weight: ${esc(k)}</td><td class="num">${pct(v, 1)}</td></tr>`).join("")}
          </tbody></table>
          <p class="small muted">Each view's weight comes from how well that kind of forecast predicted returns out of sample in this market. A weight near zero means the evidence did not support it.</p>
        </div>
      </div>

      <div class="card"><h2>All ${window.EQUATIONS.length} methods for ${esc(r.symbol)}, in plain words</h2>
        ${window.SIMPLE.coverageLine(r)}
        <p class="small">📘 <a href="#/maths/${encodeURIComponent(r.id)}">Learn how these numbers are calculated, step by step, using ${esc(r.symbol)}'s own figures</a>.</p>
        <details><summary class="expand">Show every method and what it says about ${esc(r.symbol)}</summary>
        <p class="small">Each line says what the method checks, what it found for this ${r.is_etf ? "fund" : "stock"}, and (behind "show the maths") the formula and its source.</p>
        ${equationTable(r, ccy)}</details>
      </div>

      <div class="card"><details><summary class="expand">For experts: the model's track record in the ${esc(r.market)} market</summary>${trackTable(mm)}</details></div>
      ${r.errors && r.errors.length ? `<div class="card"><details><summary>Technical notes (${r.errors.length})</summary>${r.errors.map((e) => `<div class="small mono">${esc(e)}</div>`).join("")}</details></div>` : ""}`;
    fanChart(document.getElementById("fan"), fc.fan, r.price, ccy, (v) => window.METRICS.price(r, v));
    bindValueSwitch(app);
    if (window.EXPERTS) window.EXPERTS.stockCard(document.getElementById("experts-card"), r);
    if (window.PRO) window.PRO.stockCard(document.getElementById("pro-card"), r, raw);
    if (window.PCHART) window.PCHART.render(document.getElementById("price-chart"), r);
    if (window.QUICK && window.QUICK.stockCard) window.QUICK.stockCard(document.getElementById("quick-card"), r, mm);
    // the header's price against the chart's latest bar: more than one price step apart is pointed out, with why
    const pxCheck = { hero: { price: r.price, what: "official close " + r.price_date }, chart: null };
    function checkPrices() {
      const el = document.getElementById("price-check"), c = pxCheck.chart, h = pxCheck.hero;
      if (!el) return;
      if (!c || !window.METRICS.apart(r, h.price, c.close)) { el.innerHTML = ""; return; }
      el.innerHTML = `<span class="flag">⚠ The chart's latest bar (${esc(c.what)}) closed at ${pxf(r, c.close)}, more than one price step (${window.METRICS.price(r, window.METRICS.step(r))}) away from the ${esc(h.what)} shown above: they come from different moments or feeds (the official close is set by the closing auction; the 5-minute bars end with the last trade).</span>`;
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
        pxCheck.hero = h.big ? { price: h.price, what: h.what } : { price: r.price, what: "official close " + r.price_date };
        checkPrices();
      };
      const stopLive = window.LIVE.watch((ch) => { if (ch[r.market]) showLive(true); });
      showLive(false);
    }
    // thin trading: daily value traded, 5-minute slots without a trade, estimated spread
    const onChartData = (e) => {
      if (!e.detail || e.detail.id !== r.id) return;
      document.removeEventListener("pchart:data", onChartData);
      const el = document.getElementById("liq-badge"), L = window.METRICS.liquidity(r, (e.detail.P || {}).d, e.detail.I);
      if (!el || !L.low) return;
      const parts = [];
      if (L.why.includes("turnover")) parts.push(`typical day's trading only ${compact(L.turnover, ccy)}`);
      if (L.why.includes("empty")) parts.push(`no trades in ${pct(L.empty, 0)} of the last session's 5-minute slots`);
      if (L.why.includes("spread")) parts.push(`estimated gap between buy and sell prices ${pct(L.spread, 2)}`);
      el.innerHTML = `<span class="pill pill-warn">Low liquidity</span> ${esc(parts.join("; "))}. Orders may fill at worse prices than shown (slippage), and bigger orders can move the price.`;
    };
    document.addEventListener("pchart:data", onChartData);
    const onFees = (e) => {
      const el = document.getElementById("quick-ring");
      if (!el) { document.removeEventListener("fees:change", onFees); return; }
      if (e.detail && e.detail.market === r.market) el.innerHTML = quickRing(r);
    };
    document.addEventListener("fees:change", onFees);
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
      document.getElementById("sizeout").innerHTML = s.shares > 0 ? `
        <div class="grid g4" style="grid-template-columns:repeat(3,1fr)">
          <div class="stat"><div class="label">Buy</div><div class="value">${s.shares.toLocaleString()} shares</div>${r.board_lot > 1 ? `<div class="muted small">${s.lots} lots × ${r.board_lot}</div>` : ""}</div>
          <div class="stat"><div class="label">Amount</div><div class="value">${money(s.amount, ccy, 0)}</div></div>
          <div class="stat"><div class="label">Of portfolio</div><div class="value">${pct(s.actual, 1)}</div></div></div>
        <p class="small">Limited by ${BINDING_TEXT[s.binding]}. Full Kelly would be ${pct(s.full, 0)}; target after caps ${pct(s.w, 1)}.${sc.rating === "Hold" ? " Rated Hold, so the size is halved: buy it only as part of a spread-out portfolio." : ""}</p>
        <p class="small">Expected gain on this position over ${esc(window.INVEST.HORIZON_NAME[hz].toLowerCase())}, after trading costs: <b class="${cls(expRet)}">${money(s.amount * expRet, ccy, 0)}</b>; in a 1-in-100 bad case it could lose about ${money(s.amount * badLoss, ccy, 0)}.</p>`
        : `<div class="stat"><div class="value">0 shares</div></div><p class="small">${s.w > 0
            ? `The suggested amount, ${money(s.w * pv, ccy, 0)} (${pct(s.w, 1)} of your portfolio, limited by ${BINDING_TEXT[s.binding]}), is less than one ${r.board_lot > 1 ? "board lot" : "share"} (${money(si.price * Math.max(r.board_lot, 1), ccy, 0)}), so no purchase.`
            : `No purchase suggested: ${BINDING_TEXT[s.binding] || "the target is zero"}.`}${!sc.sizing.allowed && (sc.rating === "Reduce" || sc.rating === "Avoid") ? " If you already own it, the model's view is negative." : ""}</p>`;
    };
    document.getElementById("pv").oninput = upd; document.getElementById("prof").onchange = upd;
    if (document.getElementById("hz")) document.getElementById("hz").onchange = upd;
    const updFees = (e) => { if (!document.getElementById("sizeout")) { document.removeEventListener("fees:change", updFees); return; } if (!e.detail || e.detail.market === r.market) upd(); };
    document.addEventListener("fees:change", updFees);
    upd();
  }
  function etfCard(r) {
    const e = r.etf || {}, st = r.short_term || {}, fc = r.forecast;
    return `<div class="card"><h2>About this ${T("etf", "ETF")}</h2>
      <table class="small"><tbody>
        <tr><td>What it holds</td><td>${esc(e.category || "–")}</td></tr>
        <tr><td>Type</td><td>${e.leveraged_inverse ? `<span class="flag">${isNum(e.leverage) ? (e.leverage > 0 ? "+" : "") + e.leverage + "x daily " : ""}${isNum(e.leverage) && e.leverage < 0 ? T("inverse_etf", "inverse fund") : T("leveraged_etf", "leveraged fund")}</span>` : "Plain fund (no daily-reset leverage)"}</td></tr>
        ${e.leveraged_inverse && isNum(e.decay_1y) ? `<tr><td>${T("volatility_decay", "Volatility decay")} (Eq 80)</td><td>about ${pct(e.decay_1y, 0)} a year / ${pct(e.decay_1m, 1)} a month lost from daily resetting if the index ends flat</td></tr>` : ""}
        <tr><td>Beta to ${r.market === "HK" ? "the Hang Seng Index" : "the S&P 500"}</td><td>${num((r.signals || {}).beta, 2)}</td></tr>
        <tr><td>Round-trip trading cost</td><td>${pct(st.round_trip_cost, 2)}${r.market === "HK" ? " (no stamp duty on ETFs)" : ""}</td></tr>
        <tr><td>Volatility (1 year forecast)</td><td>${pct(fc.volatility.sigma_1y, 0)}</td></tr>
      </tbody></table>
      <p class="small">An ETF has no company accounts, so fair-value and report checks don't apply. Its expected return starts from what investors require for its market risk (its beta), and the stock-ranking model is not applied to it.</p>
      <p class="small muted">Not included: the fund's yearly management fee (usually 0.03-1%, higher for leveraged funds), which the price already reflects day by day, and tracking differences against its index.</p></div>`;
  }
  // ---------------------------------------------------------------- stock page helpers
  const PRICE_BADGE = '<span class="pill pill-price" title="The share price alone, without dividends">Price only</span>';
  const TOTAL_BADGE = '<span class="pill pill-total" title="Price change plus dividends paid">Total return (incl. dividends)</span>';
  // a price of this stock with the decimals its price step needs (HK$0.005 steps -> 2.205)
  const pxf = (r, x) => (isNum(x) ? esc(r.currency || "") + " " + window.METRICS.price(r, x) : "–");
  // the last official close: what kind of price it is and when it was set
  function closeHero(r) {
    const d = r.price_date ? new Date(r.price_date + "T12:00:00Z").toLocaleDateString("en-GB", { weekday: "short", day: "numeric", month: "short", year: "numeric", timeZone: "UTC" }) : "";
    const when = r.market === "HK" ? "closing auction, ends 16:08–16:10 HKT" : "closing auction, 16:00 New York time";
    return `<b>${pxf(r, window.METRICS.snap(r.price, window.METRICS.step(r)))}</b> <span class="tag" title="The exchange's official closing price for the day">Official close</span>`
      + ` <span class="muted small">${esc(d)} (${when})${r.stale_days > 1 ? ` · <span class="flag">price ${r.stale_days} days old</span>` : ""}</span>`;
  }
  // the Quick score as what it is: a rank against the other securities today. Muted, with a warning, when no
  // holding period of 1 to 5 days has a positive expected return after the reader's costs, or confidence is low.
  function quickRing(r) {
    const q = (r.short_term || {}).quick_score, M = window.METRICS, F = window.FEES;
    if (!q || !isNum(q.score)) return "";
    const net = {};
    for (const h of ["1", "3", "5"]) if ((r.short_term.horizons || {})[h]) net[h] = F ? F.afterCosts(r, h).net : r.short_term.horizons[h].expected_net;
    const g = M.quickGate(r, net), sn = M.signalToNoise(r);
    const col = !g.muted ? "var(--bar)" : g.reason === "negative" ? "#9AA5A3" : "#E3A72F";
    const ch = isNum(q.change) && q.change !== 0 ? ` <span class="${q.change > 0 ? "pos" : "neg"}">${q.change > 0 ? "▲" : "▼"}${Math.abs(q.change)}</span>` : "";
    return `<a href="#quick-card" title="Short-term rank: how today's short-term signals rank this security against the rest of its market (50 = average). Not a buy rating. Recalculated every night.">${scoreRing(q.score, col)}</a>
      <div class="muted small">Short-term rank today${ch}</div>
      <div class="small"><b>${esc(M.rankText(q.score))}</b> — not a buy rating</div>
      ${g.reasons.map((k, i) => `<div class="pill ${k === "negative" ? "pill-na" : "pill-warn"} quick-gate">${esc(g.texts[i])}</div>`).join("")}
      ${sn ? `<div class="small muted">${esc(sn.text)}</div>` : ""}`;
  }
  function scoreRing(s, color) {
    const r = 50, c = 2 * Math.PI * r, f = Math.max(0, Math.min(1, s / 100));
    return `<svg class="score-ring" viewBox="0 0 120 120" role="img" aria-label="Score ${num(s, 0)} of 100">
      <circle cx="60" cy="60" r="${r}" fill="none" stroke="var(--border)" stroke-width="10"/>
      <circle cx="60" cy="60" r="${r}" fill="none" stroke="${color || "var(--bar)"}" stroke-width="10" stroke-linecap="round"
        stroke-dasharray="${(c * f).toFixed(1)} ${c.toFixed(1)}" transform="rotate(-90 60 60)"/>
      <text x="60" y="68" text-anchor="middle" font-size="28" font-weight="700" fill="var(--text-primary)">${num(s, 0)}</text></svg>`;
  }
  function equationTable(r, ccy) {
    const cats = [];
    window.EQUATIONS.forEach((e) => { if (!cats.includes(e.c)) cats.push(e.c); });
    const S = window.SIMPLE;
    return cats.map((c) => `<h3>${esc(c)}</h3><table class="small eq-table"><thead><tr><th style="width:34px">#</th><th style="width:34%">Method (what it checks)</th><th>What it says about ${esc(r.symbol)}</th><th class="num">Value</th></tr></thead><tbody>
      ${window.EQUATIONS.filter((e) => e.c === c).map((e) => {
        const v = r.equations[String(e.n)] || { status: "not available" };
        const ub = (window.USED_BY || {})[e.n];
        return `<tr><td>${e.n}</td><td><b>${esc(e.name)}</b>${tierTag(e.n)}<div class="muted">${esc(e.p || "")}</div>${ub ? `<div class="small used-by">🏦 ${esc(ub)}</div>` : ""}${lessonLink(e.n, r.id)}<details><summary class="small muted">show the maths</summary><div class="mono">${esc(e.f)}</div><div class="small muted">Source: ${esc(e.src)}</div>${v.detail ? `<div class="small muted" style="margin-top:4px">Technical detail:</div>${detailList(v.detail)}` : ""}</details></td>
          <td><span title="${esc(v.status)}">${S.STATUS_ICON[v.status] || ""}</span> ${S.explain(e.n, v, r)}</td><td class="num">${eqValue(e.n, v, ccy)}</td></tr>`;
      }).join("")}</tbody></table>`).join("");
  }
  function tierTag(n) {
    const t = (window.EQ_TIER || {})[n], i = (window.TIER_INFO || {})[t];
    return i ? `<span class="tier" title="${esc(i.text)}">${i.icon} ${esc(i.label)}</span>` : "";
  }
  function lessonLink(n, id) {
    const l = window.SCHOOL && window.SCHOOL.lessonFor(n);
    return l ? `<div class="small"><a href="#/maths/${encodeURIComponent(id || "")}/${l}">📘 Learn it step by step</a></div>` : "";
  }
  function trackTable(mm) {
    if (!mm) return '<p class="muted">No market model available.</p>';
    if (mm.status !== "ok") return `<p class="muted">${esc(mm.status || "not available")}. Until there is enough history, forecasts rely on the required return (CAPM) and the time-series models only.</p>`;
    const ev = mm.evaluation || {}, ic = ev.ic || {}, b = ev.band_80 || {}, ls = ev.long_short || {}, dm = ev.diebold_mariano || {};
    // a strategy is only judged on months in which the model really ranked stocks (at least 24 of them)
    const lsOk = isNum(ls.sharpe_annual) && (ic.n || 0) >= 24 && (ls.months || 0) >= 24;
    return `<p class="small">In plain words: the model was replayed on past years it had not seen, as if it had been used back then. These rows show how good its rankings were, whether its "80% likely" ranges really held about 80% of the time, and whether a strategy based on it would have made money after correcting for luck.</p>
      <table class="small"><tbody>
      <tr><td>Out-of-sample test years</td><td class="num">${esc(ev.test_years || "–")} (${(ev.n_predictions || 0).toLocaleString()} stock-month forecasts)</td></tr>
      <tr><td>Signals used: t &gt; 3 and pointing the way published research expects (Eq 53, 54, 60)</td><td class="num">${(mm.selected || []).length ? esc(mm.selected.join(", ")) : "none, so the 1-year forecasts rest mainly on the required return (CAPM)"}</td></tr>
      <tr><td>Information coefficient (Eq 53)</td><td class="num">${num(ic.mean_ic, 3)} (t = ${num(ic.t_nw, 2)})</td></tr>
      <tr><td>Out-of-sample R² (Eq 33)</td><td class="num">${pct(ev.r2_oos, 2)}</td></tr>
      <tr><td>Diebold-Mariano vs no-skill (Eq 33)</td><td class="num">${num(dm.dm, 2)} (p = ${num(dm.pvalue, 3)})</td></tr>
      <tr><td>80% ranges: share of outcomes outside (target 20%) - Kupiec (Eq 57)</td><td class="num">${pct(b.fail_rate, 1)} ${b.pass === undefined ? "" : b.pass ? "✓ pass" : "✗ fail"}</td></tr>
      <tr><td>Top-minus-bottom decile, Sharpe (Eq 30)</td><td class="num">${lsOk ? `${num(ls.sharpe_annual, 2)} (${ls.months} months)` : esc(ls.note || "too few months with a real ranking to judge")}</td></tr>
      <tr><td>Deflated Sharpe probability (Eq 59)</td><td class="num">${lsOk ? pct((ls.deflated_sharpe || {}).dsr, 0) : "–"}</td></tr>
      <tr><td>Market equity risk premium (Eq 40)</td><td class="num">${pct(mm.erp, 2)}</td></tr>
    </tbody></table><p class="small muted">${esc(mm.erp_note || "")}. Every model was trained only on data available before each test year (walk-forward).</p>
      <p class="small flag"><b>Read these numbers as too good, not as a promise (survivorship bias).</b> The test follows today's listed companies back in time. Companies that shrank, were taken over or went bust are missing, because free data doesn't keep them. The survivors are, by construction, the companies that did well, so any test on them looks better than real life. The signals this distorts most, company size and trading volume, are switched off, and every other signal may only be used in the direction published research found. Professional funds avoid the problem with paid "point-in-time" databases that keep delisted companies (for example CRSP).</p>`;
  }

  // ---------------------------------------------------------------- method & track pages
  function methodPage() {
    const cats = [];
    window.EQUATIONS.forEach((e) => { if (!cats.includes(e.c)) cats.push(e.c); });
    app.innerHTML = `<div class="card"><h2>How it works</h2>
      <ol>
        <li><b>Data (nightly, free, no keys):</b> prices from Yahoo Finance's public chart service; US statements from SEC EDGAR (exact filing dates); HK statements from Yahoo plus HKEX results announcements (exact release times, report text); director dealings (HKEX), insider trades (SEC), short selling (FINRA, HKEX, SFC), option volatility (HKEX), rates (US Treasury, HKMA), factors (Kenneth French), country risk (Damodaran).</li>
        <li><b>Point-in-time panel:</b> for every stock and month, features use only information that was public at that date.</li>
        <li><b>Cross-sectional models per market:</b> a signal is used only if its information coefficient has a Newey-West t-statistic above 3 in the training data <i>and</i> points in the direction published research found (an economic prior fixed in advance). Company size and trading volume are never used, because with free data (today's companies followed back in time) they mostly measure survivorship bias. Fama-MacBeth, elastic net, boosted trees and a neural network are blended by out-of-sample accuracy (Bates-Granger), and tested walk-forward.</li>
        <li><b>Per stock:</b> valuation (DCF, residual income, dividend discount, multiples), quality scores, volatility models, regimes and jumps.</li>
        <li><b>Black-Litterman</b> combines the required return with each view, weighted by its measured out-of-sample calibration. <b>Monte Carlo</b> turns it into a 1-year price distribution.</li>
        <li><b>Scorecard, rating and position size</b> follow the fixed rules shown on each stock page.</li>
        <li><b>Short term (1 day to 1 month):</b> GJR-GARCH-t, GARCH-t, HAR and EWMA volatility forecasts are each tested on the last two years of days they had not seen (QLIKE loss) and combined with the weights they earned; Hong Kong stocks with listed options also use the near-month implied volatility. Paths are simulated from each stock's own past daily shocks (filtered historical simulation) and keep their lowest point, which gives the chance of a margin call for the leverage check. For US stocks and ETFs a fifth, forward-looking model uses the VIX (the options market's 30-day forecast for the market) times the stock's beta plus its own volatility; it earns weight only if it forecast better in the honest test.</li>
        <li><b>Gaps:</b> when data for a method is missing, backups are tried first: SEC tags chosen year by year, revenue from alternative fields or the company's own announcement, shorter fitting windows, EWMA-filtered shocks, annual instead of half-yearly surprises. A method that can't apply (for example a bankruptcy score for a bank) is marked "not applicable" with the reason, never guessed.</li>
        <li><b>ETFs:</b> no company accounts, so they are analysed from prices, risk and costs with their own beta and scorecard; leveraged and inverse funds get the daily-reset decay (Eq 80) and are never suggested for portfolios.</li>
        <li><b>When to sell</b> (every stock page, in your browser): seven sell plans tried on the same simulated futures (the short-term model above for 1 day to 1 month, the 1-year model for longer), on randomly drawn real days, on the stock's worst stretch and on every start day of its real history. Orders fill the way they really do: a stop or a take-profit when the day's high or low touches it, at the opening price after a gap. The simulated day's gap uses the stock's measured overnight share of variance, and its high and low come from the Brownian bridge between the open and the close. Sales pay the market's selling cost (with stamp duty in Hong Kong). An accuracy check rebuilds the chances for every past day and compares them with what happened.</li>
      </ol>
      <p class="small"><b>Valuation safeguards:</b> cost of equity ≥ risk-free + 3%; discount rate ≥ risk-free + 2% (heavily indebted companies with cheap loans otherwise get a rate below government bonds); DCF terminal growth ≥ 3 points below the discount rate; residual income skipped when book value is too small to anchor a value (e.g. heavy buybacks); dividend model only when dividends are 40–100% of earnings; fair value scored relative to the market's median gap.</p>
      <p class="small"><b>Two value methods, your choice:</b> Both use the value-driver form of the cash-flow model (McKinsey, <i>Valuation</i>; Damodaran): free cash flow = operating profit after tax × (1 − growth ÷ return on new capital), so a company reinvests only what its growth needs. <i>Cautious</i> (the default) starts halfway between the latest year's and the 3-year middle operating profit, fades growth every year towards the long-run rate, and lets today's return on capital fade until half of its edge over the discount rate is left (at most 30%). <i>Growth-friendly</i> starts from the latest year, keeps the last 3 years' sales growth (capped at 25%) for 5 years before fading by year 10, keeps three quarters of the edge (at most 40%), discounts with a beta that counts half of its excess above 1, and values peers' multiples on next year's profits. When operating profit is missing, both fall back to the free-cash-flow form. With three or more value models, one more than 3 times away from the others is left out. Growth-friendly values above 10 times the price are left out of its average as implausible. Both are scored against the market's typical gap under the same method, and only the fair-value criterion (10 of 100 points) differs. Pick one with the switch on the Rankings, stock, YouTube &amp; news and Invest my money pages.</p>
      <h3>Are these the most advanced models?</h3>
      <p class="small">Banks' own models are private, so no website can copy them exactly. This site uses the published versions that banks, regulators and funds built or adopted: J.P. Morgan's RiskMetrics, the Basel Committee's Expected Shortfall and traffic-light test, the Federal Reserve's stress-test approach, Moody's KMV default model, MSCI Barra-style risk splits, Goldman Sachs' Black-Litterman, and peer-reviewed factor and machine-learning research used by quantitative funds such as AQR. Every equation below carries a label:</p>
      <ul class="small">${Object.entries(window.TIER_INFO || {}).map(([k, i]) => `<li>${i.icon} <b>${esc(i.label)}</b> (${Object.values(window.EQ_TIER || {}).filter((x) => x === k).length}): ${esc(i.text)}</li>`).join("")}</ul>
      <p class="small">Being advanced isn't the goal in itself: a model only earns weight in the forecasts by forecasting better on data it had not seen. Every equation links to a lesson that works it through step by step (<a href="#/maths">Learn the maths</a>).</p>
      <p class="small muted">Limits, stated plainly: no model predicts prices exactly; free data has gaps (delisted stocks are missing, so backtests of the 1-year ranking model are optimistic: see survivorship bias on the Track record page; some HK reports cannot be parsed). Every gap is shown on the stock page instead of being filled with guesses.</p></div>
      ${cats.map((c) => `<div class="card"><h2>${esc(c)}</h2><div style="overflow:auto"><table class="small"><thead><tr><th>#</th><th>What it does</th><th>Why it is used</th><th>Who uses it</th><th>Source</th></tr></thead><tbody>
        ${window.EQUATIONS.filter((e) => e.c === c).map((e) => `<tr><td>${e.n}</td><td><b>${esc(e.name)}</b>${tierTag(e.n)}<div>${esc(e.p || "")}</div>${lessonLink(e.n, "")}<details><summary class="small muted">show the maths</summary><div class="mono">${esc(e.f)}</div></details></td><td>${esc(e.why)}</td><td>${esc((window.USED_BY || {})[e.n] || "")}</td><td class="muted">${esc(e.src)}</td></tr>`).join("")}
      </tbody></table></div></div>`).join("")}`;
  }
  async function trackPage() {
    await loadIndex();
    const [us, hk] = await Promise.all([loadMarket("US"), loadMarket("HK")]);
    const ra = window.INVEST.rangeTrack;
    const lt = state.meta.live_track_record || {};
    app.innerHTML = `<div class="card"><h2>Live track record</h2>
      ${lt.status === "ok" ? `<p>Forecasts made one year ago: ${pct(lt.inside_80pct_band, 1)} of prices ended inside the 80% range (target 80%); direction right ${pct(lt.direction_hit_rate, 1)} of the time (n = ${lt.n}).</p>`
        : `<p class="muted">${esc(lt.status || "")}${lt.first_archive ? " (first archived forecast: " + esc(lt.first_archive) + ")" : ""}.</p>`}</div>
      <div class="card"><h2>United States: 1-year model, walk-forward backtest</h2>${trackTable(us)}</div>
      <div class="card"><h2>United States: short-term models (1 day to 1 month)</h2>${ra(us)}<h3>Direction models</h3>${window.INVEST.shortTrack(us)}</div>
      <div class="card"><h2>Hong Kong: 1-year model, walk-forward backtest</h2>${trackTable(hk)}</div>
      <div class="card"><h2>Hong Kong: short-term models (1 day to 1 month)</h2>${ra(hk)}<h3>Direction models</h3>${window.INVEST.shortTrack(hk)}</div>`;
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
      app.innerHTML = `<div class="card"><h2>Data not available yet</h2><p class="muted">${esc(e.message)}. The nightly job may not have run yet.</p></div>`;
    }
  }
  window.addEventListener("hashchange", route);
  route();
})();
