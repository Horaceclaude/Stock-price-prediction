/* Price chart on every stock page, in the style of professional charting platforms (see
   docs/CHARTS_AND_SIMULATION_RESEARCH.md): ranges from 1 day (5-minute bars) to the whole history, candles / bars /
   line / area, volume, moving averages, Bollinger bands, VWAP, RSI and MACD panels, comparison with the market index,
   log scale, dividend and results markers, and a crosshair read-out. Data: data/prices/<id>.json and
   data/intraday/<id>.json, written by the full update after each close, plus today's live bars (site/live.js),
   which redraw the chart by themselves while the page is open. Drawing: TradingView Lightweight Charts
   (Apache-2.0). Indicator math: site/indicators.js (tested). */
(function () {
  "use strict";
  const L = window.L;      // both wordings of every text (site/lang.js)
  const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const isNum = (x) => typeof x === "number" && isFinite(x);
  const DAY = 86400;
  const RANGES = [["1D", "1 day"], ["3D", "3 days"], ["5D", "5 days"], ["1M", "1 month"], ["3M", "3 months"], ["6M", "6 months"], ["YTD", "Year to date"],
                  ["1Y", "1 year"], ["3Y", "3 years"], ["5Y", "5 years"], ["MAX", "All history"]];
  // [key, name, [Pro, Plain] explanation shown when pointing at the button]
  const TYPES = [["candles", "Candles", ["Candlestick chart: open, high, low and close of each bar", "Each candle is one period: the thick part goes from the first price to the last one, the thin lines reach the highest and the lowest price"]],
    ["bars", "Bars", ["OHLC bar chart: open (left tick), close (right tick), high and low", "Each bar goes from the lowest to the highest price; the small mark on the left is the first price, the one on the right the last price"]],
    ["line", "Line", ["Line chart of closing prices", "A simple line through the closing prices"]],
    ["area", "Area", ["Area chart of closing prices", "The same line through the closing prices, with the space below it filled in"]],
    ["baseline", "Baseline", ["Baseline chart: performance relative to the range's starting price", "Green while the price is above where this period started, red while it is below"]],
    ["ha", "Heikin Ashi", ["Averaged candles that filter noise to highlight the trend (not the actual open and close)", "Smoothed candles that make the direction easier to see (they don't show the real first and last price)"]]];
  const OVERLAYS = [["sma5", "SMA 5", "Average price of the last 5 bars (SMA 5)"], ["sma10", "SMA 10", "Average price of the last 10 bars (SMA 10)"], ["sma20", "SMA 20", "Average price of the last 20 bars (SMA 20)"],
    ["sma50", "SMA 50", "Average price of the last 50 bars (SMA 50)"], ["sma60", "SMA 60", "Average price of the last 60 bars (SMA 60)"], ["sma200", "SMA 200", "Average price of the last 200 bars (SMA 200)"],
    ["ema20", "EMA 20", "Average price of 20 bars, where the newest count most (EMA 20)"], ["boll", "Bollinger 20, 2", "Bollinger bands: the usual range around the 20-bar average (2 standard deviations)"], ["vwap", "VWAP", "Average price paid in the day, where bigger trades count more (VWAP)"]];
  // a moving average counts bars of whatever is shown: 5-minute, daily or weekly. The label says which, so an
  // intraday "SMA 50" isn't read as the 50-day average.
  const BAR = { "5-minute": "5m", daily: "1D", weekly: "1W" };
  const SMAS = [5, 10, 20, 50, 60, 200], COUNTS = SMAS.map((n) => "sma" + n).concat("ema20", "boll");
  const BARS = { "5-minute": "5-minute bar", daily: "day", weekly: "week" };
  // [Pro, Plain], e.g. "SMA 50 (1D)" and "50-day average"
  const overlayLabel = (k, unit) => {
    const l = (OVERLAYS.find((x) => x[0] === k) || [k, k])[1], n = (l.match(/\d+/) || [""])[0], cnt = COUNTS.includes(k) && BAR[unit];
    return [cnt ? `${l} (${BAR[unit]})` : l, k === "vwap" ? "average price paid that day (VWAP)" : k === "boll" ? "usual range (Bollinger)" : unit === "5-minute" ? `average of ${n} 5-minute bars` : `${n}-${BARS[unit] || "bar"} average${k === "ema20" ? ", newest count most" : ""}`];
  };
  const PANE_NAME = { vol: ["Volume", "Volume (shares traded)"], rsi: ["RSI 14", "RSI 14"], rsi12: ["RSI 12", "RSI 12"], macd: ["MACD", "MACD"], stoch: ["Stochastic", "Stochastic"], atr: ["ATR 14", "Typical move (ATR 14)"], obv: ["OBV", "Running volume (OBV)"], cmf: ["CMF 20", "Money flow (CMF 20)"] };      // written into the panel
  const PANES = [["vol", "Volume", "Volume: how many shares were traded"], ["rsi", "RSI 14", "RSI 14: was it bought or sold hard lately?"], ["rsi12", "RSI 12", "RSI 12: the same gauge over 12 bars (used in the Trading Signals Brief)"], ["macd", "MACD 12, 26, 9", "MACD 12, 26, 9: is the trend speeding up or slowing down?"],
    ["stoch", "Stochastic 14, 3, 3", "Stochastic 14, 3, 3: where the price sits in its recent range"], ["atr", "ATR 14 (average true range per bar)", "ATR 14: how much the price moves in a typical bar"], ["obv", "On-balance volume", "On-balance volume: shares traded on rising bars minus falling bars, added up"],
    ["cmf", "Chaikin Money Flow 20", "Chaikin Money Flow 20: do prices end near the day's high (buyers, above 0) or near the low (sellers, below 0)?"]];
  // the site's colors (style.css), read again whenever the page turns light or dark: a canvas can't use CSS variables itself
  const VARS = { sma5: "--s-pink", sma10: "--s-sky", sma60: "--s-brown", sma20: "--s-blue", sma50: "--s-amber", sma200: "--s-violet", ema20: "--s-green", boll: "--s-gray", vwap: "--s-brick", cmp: "--s-orange",
                 blue: "--s-blue", amber: "--s-amber", violet: "--s-violet", brick: "--s-brick", green: "--s-green", orange: "--s-orange", gray: "--s-gray", ref: "--ref-line",
                 bg: "--surface-1", grid: "--grid", text: "--text-secondary", border: "--axis", line: "--line", up: "--up", down: "--down" };
  const COL = {};
  function palette() {
    const cs = getComputedStyle(document.documentElement);
    for (const [k, v] of Object.entries(VARS)) COL[k] = cs.getPropertyValue(v).trim() || "#808080";
  }
  const veil = (hex, a) => { const n = parseInt(hex.slice(1), 16); return `rgba(${n >> 16},${(n >> 8) & 255},${n & 255},${a})`; };      // the same color, see-through
  const KEY = "chartPrefs";
  const cache = {}, asked = {};

  function prefs() {
    let p = {};
    try { p = JSON.parse(localStorage.getItem(KEY) || "{}"); } catch (e) { p = {}; }
    return Object.assign({ range: "6M", type: "candles", overlays: ["sma50", "sma200"], panes: ["vol"], log: false, compare: false, events: true, totalReturn: false }, p);
  }
  function save(p) { try { localStorage.setItem(KEY, JSON.stringify(p)); } catch (e) { /* private mode: this page only */ } }
  // null: there is no such file (yet). undefined: it could not be read just now, so the next call tries again
  function load(path) {
    if (path in cache) return Promise.resolve(cache[path]);
    return asked[path] || (asked[path] = (async () => {
      try {
        const r = await fetch("data/" + path, { cache: "no-cache" });
        if (r.ok) cache[path] = await r.json(); else if (r.status === 404) cache[path] = null;
      } catch (e) { /* no connection */ }
      delete asked[path];
      return cache[path];
    })());
  }
  // one security's daily file and its file of 5-minute bars (also read by the header of its page, site/app.js)
  const files = (r) => Promise.all(["prices/", "intraday/"].map((d) => load(d + r.id.replace(":", "_") + ".json")));

  // ------------------------------------------------------------------ data shaping
  const unpack = (b) => b && b.t ? b.t.map((t, i) => ({ t, o: b.o[i], h: b.h[i], l: b.l[i], c: b.c[i], v: isNum(b.v[i]) ? b.v[i] : null, x: b.x ? b.x[i] || 0 : 0 })) : [];
  function weeklyFrom(daily) {                       // daily bars (t = day number) -> weekly bars dated by their last day
    const out = [];
    let cur = null, key = null;
    for (const b of daily) {
      const k = Math.floor((b.t + 3) / 7);           // weeks Monday-Sunday (day 0 = Thursday Jan 1, 1970)
      if (k !== key) { if (cur) out.push(cur); cur = { t: b.t, o: b.o, h: b.h, l: b.l, c: b.c, v: b.v }; key = k; }
      else { cur.t = b.t; cur.h = Math.max(cur.h, b.h); cur.l = Math.min(cur.l, b.l); cur.c = b.c; if (b.v !== null) cur.v = (cur.v || 0) + b.v; }      // the volume of the days that have one
    }
    if (cur) out.push(cur);
    return out;
  }
  function monthsBack(date, k) {                    // the same calendar day k months earlier (Mar 31 - 1 month = 28/29 Feb)
    const y = date.getUTCFullYear(), m = date.getUTCMonth() - k;
    const dim = new Date(Date.UTC(y, m + 1, 0)).getUTCDate();
    return Date.UTC(y, m, Math.min(date.getUTCDate(), dim)) / 1000 / DAY;
  }
  // total return: every price before an ex-dividend day is multiplied by (1 - dividend / close before that day), the
  // standard adjusted-close method (CRSP, Yahoo "Adj Close"); daily and weekly bars, volumes unchanged
  function withDividends(P) {
    if (!P || !(P.div || []).length || !P.d) return P;
    if (P._tr) return P._tr;
    const daily = unpack(P.d), weekly = unpack(P.w);
    const all = weekly.concat(daily);                     // ascending: older weekly bars, then the daily part
    const facts = [];                                     // [day, factor]
    for (const [day, amt] of P.div) {
      let prev = null;
      for (const b of all) { if (b.t < day) prev = b.c; else break; }
      if (isNum(prev) && prev > 0 && isNum(amt) && amt > 0 && amt < prev) facts.push([day, 1 - amt / prev]);
    }
    const adj = (bars) => {
      const out = { t: [], o: [], h: [], l: [], c: [], v: [] };
      for (const b of bars) {
        let f = 1;
        for (const [day, k] of facts) if (b.t < day) f *= k;
        out.t.push(b.t); out.o.push(b.o * f); out.h.push(b.h * f); out.l.push(b.l * f); out.c.push(b.c * f); out.v.push(b.v);
      }
      return out;
    };
    P._tr = Object.assign({}, P, { d: adj(daily), w: weekly.length ? adj(weekly) : P.w });
    return P._tr;
  }
  function series(range, P, I) {
    // returns { bars (time in seconds), unit, intraday, session[] }
    if (range === "1D" || range === "3D" || range === "5D") {
      const bars = unpack(I).map((b) => ({ ...b, time: b.t }));
      if (!bars.length) return null;
      const sess = bars.map((b) => Math.floor(b.t / DAY));
      const days = [...new Set(sess)];
      const keep = days.slice(-{ "1D": 1, "3D": 3, "5D": 5 }[range]);
      const idx = bars.map((_, i) => keep.includes(sess[i]));
      return { bars: bars.filter((_, i) => idx[i]), all: bars, allSess: sess, session: sess.filter((_, i) => idx[i]), unit: "5-minute", intraday: true };
    }
    const daily = unpack(P.d);
    if (!daily.length) return null;
    const last = daily[daily.length - 1].t, lastDate = new Date(last * DAY * 1000);
    if (range === "5Y" || range === "MAX") {
      const wk = unpack(P.w).concat(weeklyFrom(daily));
      const from = range === "MAX" ? -Infinity : monthsBack(lastDate, 60);
      return { all: wk.map((b) => ({ ...b, time: b.t * DAY })), from: from * DAY, unit: "weekly", intraday: false };
    }
    const months = { "1M": 1, "3M": 3, "6M": 6, "1Y": 12, "3Y": 36 }[range];
    const fromDay = range === "YTD" ? Date.UTC(lastDate.getUTCFullYear(), 0, 1) / 1000 / DAY : monthsBack(lastDate, months);
    return { all: daily.map((b) => ({ ...b, time: b.t * DAY })), from: fromDay * DAY, unit: "daily", intraday: false };
  }

  // the name of each panel below the price, in its top left corner
  function paneNames(chart, box, panes) {
    const put = () => {
      box.querySelectorAll(".pc-pane").forEach((x) => x.remove());
      let ps = []; try { ps = chart.panes(); } catch (e) { return; }                  // the chart is gone
      let y = ps.length ? ps[0].getHeight() + 1 : 0;
      panes.forEach((k, i) => {
        if (!ps[i + 1]) return;
        const t = document.createElement("div"); t.className = "pc-pane"; t.style.top = `${y + 2}px`; t.innerHTML = L(...PANE_NAME[k]);
        box.appendChild(t); y += ps[i + 1].getHeight() + 1;
      });
    };
    requestAnimationFrame(put);
    if (window.ResizeObserver) { const o = new ResizeObserver(() => { if (!document.body.contains(box)) { o.disconnect(); return; } put(); }); o.observe(box); if (box._names) box._names.disconnect(); box._names = o; }
  }
  function closeBefore(daily, day) {                // close of the last daily bar before a given day (or null)
    let c = null;
    for (const b of daily) { if (b.t < day) c = b.c; else break; }
    return c;
  }
  function refClose(s, P, all, shown, firstI, I) {
    if (s.intraday) {
      const d0 = Math.floor(shown[0].t / DAY);
      const c = closeBefore(unpack(P.d), d0);       // official close of the session before the first day shown
      if (isNum(c)) return c;
      if (firstI > 0) return all[firstI - 1].c;     // else the last 5-minute close before it
      if (isNum(I && I.range_prev_close)) return I.range_prev_close;
      return shown[0].o;
    }
    return firstI > 0 ? all[firstI - 1].c : shown[0].o;
  }

  // each day's VWAP over its regular session. US trades before the opening and after the close come without a volume: with the day's own key they
  // ended its VWAP at the first of them, so they have none. Bars after `known` have no volume yet
  const vwapOf = (bars, known) => window.IND.vwap(bars.map((b) => b.h), bars.map((b) => b.l), bars.map((b) => b.c), bars.map((b) => (b.t > known ? null : b.v)), bars.map((b) => (b.x ? null : Math.floor(b.t / DAY))));

  /* What the line under the chart says about the bars shown: { c, hi, lo, x }. c: the last price; hi, lo: the highest and the lowest. On 5-minute
     bars they count the regular session only, with the official closes, highs and lows of the daily bars, so that they are the header's and the key
     numbers' own; quote pages do the same. US trades before the opening or after the close are few and thin: the newest one stands apart (x). Before
     the opening of the first day shown there is nothing else: c is null, and hi and lo are those of the early trades */
  function measured(s, P, shown) {
    const top = (bars, c, x) => ({ c, hi: Math.max(...bars.map((b) => b.h)), lo: Math.min(...bars.map((b) => b.l)), x }), last = shown[shown.length - 1];
    if (!s.intraday) return top(shown, last.c, null);
    const reg = shown.filter((b) => !b.x), day = (b) => Math.floor(b.t / DAY), x = last.x ? last : null;
    if (!reg.length) return top(shown, null, x);
    const D = new Map(unpack(P.d).map((b) => [b.t, b])), end = D.get(day(last.x ? reg[reg.length - 1] : last));
    // a day of which the daily file only knows the close has its highest and lowest from the 5-minute bars
    const bars = [...new Set(reg.map(day))].flatMap((t) => { const b = D.get(t); return b && b.h > b.l ? [b] : reg.filter((q) => day(q) === t); });
    return top(bars, end ? end.c : reg[reg.length - 1].c, x);
  }

  // ------------------------------------------------------------------ the card
  async function render(el, r) {
    if (!el) return;
    if (!window.LightweightCharts || !window.IND) { el.innerHTML = ""; return; }
    el.innerHTML = `<div class="card pchart"><h2>Price chart</h2><div class="skel pc-skel"></div></div>`;
    const [P0, I0] = await files(r);
    let P = P0, I = I0;
    // live feed (every 5 minutes in trading hours, 10 in the US pre-market and after hours, delayed): today's bars
    // extend the latest session; the chart redraws itself when new ones arrive
    let live = null;
    if (P && P.d && window.LIVE) {
      const bf = await window.LIVE.bars(r);
      live = window.LIVE.merge(P0, I0, bf, r.market, await window.LIVE.quote(r));
      if (live) { P = live.P; I = live.I; }
    }
    if (!P || !P.d) {
      const failed = P0 === undefined;
      el.innerHTML = `<div class="card pchart"><h2>Price chart</h2>${failed ? `<p>⚠ ${L("The price history could not be loaded. Check the connection and try again.", "We couldn't load the prices for this chart. Check your internet connection and try again.")} ${window.PAGECORE ? window.PAGECORE.lastUpdate() : ""}</p><button type="button" class="btn" data-again>Try again</button>`
        : `<p class="small muted">${L("The chart becomes available after the next nightly update.", "The chart appears after the next nightly update.")}</p>`}</div>`;
      document.dispatchEvent(new CustomEvent("pchart:none", { detail: { id: r.id, failed } }));                                      // the signals card says so too
      if (failed) el.querySelector("[data-again]").onclick = () => render(el, r);
      return;
    }
    if (typeof document !== "undefined") document.dispatchEvent(new CustomEvent("pchart:data", { detail: { id: r.id, P: P0, I: I0 } }));
    const st = prefs();
    const idxName = r.market === "HK" ? "Hang Seng Index" : "S&P 500", idxFile = r.market === "HK" ? "_HSI" : "_GSPC";
    if (st.redUp !== undefined) { if (st.redUp && !L.redUp()) L.setRedUp(true); delete st.redUp; save(st); }      // an older setting of the chart alone
    const RNAME = { YTD: "This year", MAX: "All" };
    el.innerHTML = `<div class="card pchart">
      <div class="pc-head"><h2>Price chart</h2>
        <button type="button" class="btn pc-set" data-set aria-expanded="false">⚙ ${L("Chart type and indicators", "Settings")}</button></div>
      <div class="pc-ranges seg scroll-x" role="group" aria-label="Time shown">${RANGES.map(([k, l]) => `<button type="button" data-rg="${k}" title="${esc(l)}">${L(k, RNAME[k] || k)}</button>`).join("")}</div>
      <div class="pc-menu small" hidden>
        <b>${L("Chart type", "How the price is drawn")}</b><div class="seg wrap" role="group" aria-label="Chart type">${TYPES.map(([k, l, t]) => `<button type="button" data-ty="${k}"${L.attr("title", t[0], t[1])}>${l}</button>`).join("")}</div>
        <div><button type="button" class="btn pc-measure-btn" data-measure${L.attr("title", "Click two points on the chart to measure the change between them", "Click two points on the chart to see how much the price changed between them")}>📏 ${L("Measure", "Measure between two points")}</button></div>
        <div class="pc-cols"><div><b>${L("Overlays", "On the price")}</b> <span class="muted">${L("(periods count bars: 5-minute, daily or weekly, as displayed)", "(the averages count bars: 5-minute, daily or weekly, whichever is shown)")}</span>${OVERLAYS.map(([k, l, n]) => `<label><input type="checkbox" data-ov="${k}"> <span class="sw" style="background:var(${VARS[k]})"></span>${L(l, n)}</label>`).join("")}</div>
        <div><b>${L("Lower panes", "Below the price")}</b>${PANES.map(([k, l, n]) => `<label><input type="checkbox" data-pn="${k}"> ${L(l, n)}</label>`).join("")}</div>
        <div><b>${L("Display", "How it looks")}</b><label><input type="checkbox" data-op="compare"> ${L(`Compare with the benchmark (${idxName})`, `Compare with the whole market (${idxName})`)}</label>
          <label><input type="checkbox" data-op="log"> ${L("Logarithmic scale", "Log scale (equal % moves look equally tall)")}</label>
          <label${L.attr("title", "Prices before each ex-dividend date are scaled down by the dividend yield on that date, so the series shows total return with dividends reinvested (equivalent to an adjusted close)", "Prices before each dividend are lowered by that dividend's share of the price, so the line shows what someone earned who used every dividend to buy more shares (like an adjusted close)")}><input type="checkbox" data-op="totalReturn"> ${L("Total return (dividends reinvested)", "Include dividends (total return)")}</label>
          <label><input type="checkbox" data-op="events"> ${L("Dividend (D) and results (R) markers", "Mark dividends (D) and company results (R)")}</label>
          <label><input type="checkbox" data-redup> ${L("Red for up, green for down (on every page)", "Red for up, green for down (on every page)")}</label></div></div>
      </div>
      <div class="pc-legend small" aria-live="polite"></div>
      <div class="pc-wrap"><div class="pc-chart"></div></div>
      <p class="small muted pc-told" hidden></p>
      <p class="small pc-measure" hidden></p>
      <div class="pc-stats small"></div>
      <div class="pc-status small"></div>
      <details class="small pc-about"><summary>${L("About this chart", "About this chart")}</summary><p>${L("Tap or point at a bar for its figures.", "Tap a bar, or point at it with the mouse, to see its numbers.")}</p><p class="pc-note"></p>
      <p><span class="pc-adj">${L("Prices are split-adjusted but not dividend-adjusted, as on most charting platforms.", "Old prices are corrected for share splits (when one share becomes several), but not for dividends, as on most charting sites.")}</span> Charts by <a href="https://www.tradingview.com/" target="_blank" rel="noopener noreferrer">TradingView Lightweight Charts™</a>, © 2026 TradingView, Inc. (Apache License 2.0).</p></details></div>`;
    const box = el.querySelector(".pc-chart"), legend = el.querySelector(".pc-legend"), stats = el.querySelector(".pc-stats"), note = el.querySelector(".pc-note");
    const statusEl = el.querySelector(".pc-status"), told = el.querySelector(".pc-told");
    const measureOut = el.querySelector(".pc-measure"), measureBtn = el.querySelector("[data-measure]");
    let measuring = false;
    let focus = null, drawnLines = [];                    // what the Trading Signals Brief asked to see (site/brief.js), and its price lines
    const LINE = { Support: "up", Resistance: "down", Target: "blue", "Stop-loss": "orange", "Most calls": "blue", "Most puts": "violet" };      // names in VARS
    let chart = null, prevLine = null, drawGen = 0, userMoved = false, quietUntil = 0;
    // on a phone nothing hovers: a tap shows the numbers of the bar under the finger, and they stay until the next tap (picked: that bar's time;
    // pick(time or null): set by draw)
    let finger = false, picked = null, pick = () => {};
    box.addEventListener("pointerdown", (e) => { finger = e.pointerType !== "mouse"; }, true);
    const onTap = (e) => {
      if (!document.body.contains(box)) { document.removeEventListener("click", onTap); return; }
      if (picked !== null && !box.contains(e.target)) pick(null);
    };
    document.addEventListener("click", onTap);
    const PREV = ["previous close", "last close before today"];
    // texts drawn on the chart itself (a canvas) follow the Pro | Plain switch
    const onWording = () => {
      if (!document.body.contains(el)) { document.removeEventListener("wording:change", onWording); return; }
      if (chart && prevLine) prevLine.applyOptions({ title: L.pick(PREV[0], PREV[1]) });
      if (chart) drawnLines.forEach(([line, t]) => line.applyOptions({ title: L.pick(t[0], t[1]) }));
    };
    document.addEventListener("wording:change", onWording);
    // light / dark and the colors for rising and falling prices: the picture is drawn again
    const onTheme = () => {
      if (!document.body.contains(el)) { document.removeEventListener("theme:change", onTheme); return; }
      controls(); if (chart) draw();
    };
    document.addEventListener("theme:change", onTheme);

    async function draw() {
      const gen = ++drawGen;   // a newer drawing (e.g. a quick second click) makes this one stop at its next wait
      if (chart) { chart.remove(); chart = null; }
      pick = (t) => { picked = t; };                           // a tap while the new picture is on its way
      prevLine = null;
      const s = series(st.range, st.totalReturn ? withDividends(P) : P, I);
      if (!s) {
        box.style.height = "60px";
        box.innerHTML = `<p class="small muted">${["1D", "3D", "5D"].includes(st.range) ? L("5-minute bars become available after the next nightly update.", "The 5-minute prices appear after the next nightly update.") : L("No price data for this range.", "We have no prices for this period.")}</p>`;
        stats.innerHTML = ""; return;
      }
      box.innerHTML = "";
      const LC = window.LightweightCharts, I2 = window.IND;
      palette();
      const up = L.redUp() ? COL.down : COL.up, dn = L.redUp() ? COL.up : COL.down;
      // the volume pane only when the bars shown have volumes (today's live bars have none until the full update)
      const volOK = (s.intraday ? s.bars : s.all.filter((b) => b.time >= s.from)).some((b) => b.v > 0);
      const known = live && I0 && I0.t && I0.t.length ? I0.t[I0.t.length - 1] : Infinity;      // the live 5-minute bars after this one have no volume
      const panes = PANES.map((x) => x[0]).filter((p) => st.panes.includes(p) && (!["vol", "cmf", "obv"].includes(p) || volOK));
      const ph = { vol: 70, rsi: 90, rsi12: 90, cmf: 80, macd: 100, stoch: 90, atr: 80, obv: 80 };
      const mainH = window.innerWidth < 640 ? 260 : 320;
      const height = mainH + panes.reduce((a, p) => a + (ph[p] || 0), 0);
      box.style.height = height + "px";
      // times on the chart are the exchange's clock: the crosshair's time label and the corner name the zone
      const LV = window.LIVE;
      const zoneAt = (t) => (LV ? LV.zone(r.market, new Date(LV.barUTC(r.market, t) * 1000)) : null);
      const zNow = s.intraday && s.all.length ? zoneAt(s.all[s.all.length - 1].time) : null;
      const axisTime = (t) => {
        const d = new Date(t * 1000);
        if (!s.intraday) return L.date(d.toISOString().slice(0, 10), { weekday: 1, year: 1 });
        const z = zoneAt(t);
        return L.date(d.toISOString().slice(0, 10), { weekday: 1 }) + " " + d.toISOString().slice(11, 16) + (z ? " " + z.abbr : "");
      };
      chart = LC.createChart(box, {
        autoSize: true,
        localization: { timeFormatter: axisTime },
        layout: { background: { type: "solid", color: COL.bg }, textColor: COL.text, fontFamily: "inherit", attributionLogo: true,
                  panes: { separatorColor: COL.border, enableResize: true } },
        grid: { vertLines: { color: COL.grid }, horzLines: { color: COL.grid } },
        rightPriceScale: { borderColor: COL.border },
        timeScale: { borderColor: COL.border, timeVisible: s.intraday, secondsVisible: false, rightOffset: 2 },
        crosshair: { mode: 0 },
        handleScroll: { vertTouchDrag: false },                // a finger moved up or down scrolls the page, one moved sideways the chart
      });
      // price format of the price pane (the volume pane keeps its own K / M format)
      // the stock's own price step (HK$0.005 between HK$0.50 and 10, one cent in the US...): the scale, the read-out
      // and the summary above all show the same decimals
      const M = window.METRICS, pstep = M ? M.step(r) : 0.01, prec = M ? M.decimals(pstep) : 2;
      const pf = st.compare ? { priceFormat: { type: "custom", minMove: 0.01, formatter: (x) => window.METRICS.pct(x / 100, 2, true) } }
        : { priceFormat: { type: "price", precision: prec, minMove: pstep } };
      // the bars to show; indicators are computed on the whole series so the first values are already warmed up
      const all = s.all, from = s.from, inSet = s.intraday ? new Set(s.bars) : null;
      const inRange = s.intraday ? (b) => inSet.has(b) : (b) => b.time >= from;
      const shown = all.filter(inRange);
      if (!shown.length) { box.style.height = "60px"; box.innerHTML = `<p class="small muted">${L("No price data for this range.", "We have no prices for this period.")}</p>`; stats.innerHTML = ""; chart.remove(); chart = null; return; }
      const closes = all.map((b) => b.c);
      // the price the range is measured from: the close before the first bar shown (for 1 day: the previous
      // session's official close from the daily bars), as quote pages measure a day's change
      const firstI = all.indexOf(shown[0]);
      const ref = refClose(s, P, all, shown, firstI, I);
      // comparison mode: every line on the price pane is drawn as % change from that same reference, so moving
      // averages stay where they belong relative to the price (a % scale would re-base each line on itself)
      const tf = st.compare ? (v) => (isNum(v) ? (v / ref - 1) * 100 : v) : (v) => v;
      const asRaw = (vals) => all.map((b, i) => ({ time: b.time, value: vals[i] })).filter((p, i) => isNum(p.value) && inRange(all[i]));
      const asLine = (vals) => asRaw(vals.map(tf));     // lines on the price pane (in % when comparing)
      let main;
      // US pre-market and after-hours bars (thin trading) are drawn faded, as on quote platforms
      const fade = (b, o, c) => (b.x ? veil(c >= o ? up : dn, 0.35) : null);
      const withFade = (b, item) => { const f = fade(b, item.open, item.close); return f ? Object.assign(item, { color: f, wickColor: f, borderColor: f }) : item; };
      const ohlc = shown.map((b) => withFade(b, { time: b.time, open: tf(b.o), high: tf(b.h), low: tf(b.l), close: tf(b.c) }));
      if (st.type === "candles" || st.type === "ha") main = chart.addSeries(LC.CandlestickSeries, { upColor: up, downColor: dn, wickUpColor: up, wickDownColor: dn, borderVisible: false, ...pf });
      else if (st.type === "bars") main = chart.addSeries(LC.BarSeries, { upColor: up, downColor: dn, thinBars: false, ...pf });
      else if (st.type === "line") main = chart.addSeries(LC.LineSeries, { color: COL.line, lineWidth: 2, ...pf });
      else if (st.type === "baseline" && LC.BaselineSeries) main = chart.addSeries(LC.BaselineSeries, { baseValue: { type: "price", price: tf(ref) }, lineWidth: 2,
        topLineColor: up, topFillColor1: veil(up, 0.28), topFillColor2: veil(up, 0.04), bottomLineColor: dn, bottomFillColor1: veil(dn, 0.04), bottomFillColor2: veil(dn, 0.28), ...pf });
      else main = chart.addSeries(LC.AreaSeries, { lineColor: COL.green, topColor: veil(COL.green, 0.25), bottomColor: veil(COL.green, 0.02), lineWidth: 2, ...pf });
      if (st.type === "ha") {
        // Heikin Ashi is computed over the whole series, so the first candle shown is already settled
        const ha = I2.heikinAshi(all.map((b) => b.o), all.map((b) => b.h), all.map((b) => b.l), closes);
        main.setData(all.map((b, i) => withFade(b, { time: b.time, open: tf(ha.o[i]), high: tf(ha.h[i]), low: tf(ha.l[i]), close: tf(ha.c[i]) })).filter((x, i) => inRange(all[i])));
        // the scale shows the real last price, not the averaged Heikin Ashi close
        main.applyOptions({ lastValueVisible: false, priceLineVisible: false });
        const lc = shown[shown.length - 1].c;
        main.createPriceLine({ price: tf(lc), color: lc >= (shown.length > 1 ? shown[shown.length - 2].c : lc) ? up : dn, lineWidth: 1, lineStyle: 3, axisLabelVisible: true, title: "" });
      } else main.setData(st.type === "line" ? shown.map((b) => (b.x ? { time: b.time, value: tf(b.c), color: veil(COL.line, 0.35) } : { time: b.time, value: tf(b.c) }))
        : ["area", "baseline"].includes(st.type) ? shown.map((b) => ({ time: b.time, value: tf(b.c) })) : ohlc);

      const overlaySeries = {};
      const addLine = (key, vals, opts = {}) => {
        const sr = chart.addSeries(LC.LineSeries, Object.assign({ color: COL[key] || COL.boll, lineWidth: 1.5, priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false }, pf, opts));
        sr.setData(asLine(vals)); overlaySeries[key] = { sr, vals }; return sr;
      };
      for (const n of SMAS) if (st.overlays.includes("sma" + n)) addLine("sma" + n, I2.sma(closes, n));
      if (st.overlays.includes("ema20")) addLine("ema20", I2.ema(closes, 20));
      if (st.overlays.includes("boll")) {
        const bb = I2.bollinger(closes, 20, 2);
        addLine("boll", bb.up, { lineStyle: 2 }); overlaySeries.bollLo = { sr: addLine("bollLo", bb.lo, { color: COL.boll, lineStyle: 2 }), vals: bb.lo };
        overlaySeries.boll.vals = bb.up;
      }
      if (st.overlays.includes("vwap") && s.intraday) {
        addLine("vwap", vwapOf(all, known), { lineWidth: 2 });
      }
      // comparison with the index: both drawn as % change from the first bar shown
      let cmpAt = null;
      if (st.compare) {
        let IXd = await load("prices/" + idxFile + ".json"), IXi = s.intraday ? await load("intraday/" + idxFile + ".json") : null;
        if (live && window.LIVE) {   // the index's own live bars, so both lines reach the same time
          const lx = window.LIVE.merge(IXd, IXi, await window.LIVE.bars({ market: r.market, id: idxFile }), r.market);
          if (lx) { IXd = lx.P; IXi = lx.I; }
        }
        if (gen !== drawGen) return;   // replaced while the index data loaded: its chart is gone
        let ib = [];
        if (s.intraday) ib = unpack(IXi).map((b) => ({ ...b, time: b.t }));
        else if (IXd) ib = (s.unit === "weekly" ? unpack(IXd.w).concat(weeklyFrom(unpack(IXd.d))) : unpack(IXd.d)).map((b) => ({ ...b, time: b.t * DAY }));
        const t0 = shown[0].time, t1 = shown[shown.length - 1].time;
        const inWin = ib.filter((b) => b.time >= t0 && b.time <= t1);
        // the index's reference: its close before the same first bar (official daily close for intraday ranges)
        let iref = null;
        if (s.intraday && IXd) iref = closeBefore(unpack(IXd.d), Math.floor(t0 / DAY));
        if (!isNum(iref)) { const before = ib.filter((b) => b.time < t0); iref = before.length ? before[before.length - 1].c : inWin.length ? inWin[0].o : null; }
        if (inWin.length && isNum(iref)) {
          const cmp = inWin.map((b) => ({ time: b.time, value: (b.c / iref - 1) * 100 }));
          chart.addSeries(LC.LineSeries, { color: COL.cmp, lineWidth: 2, title: idxName, priceLineVisible: false, ...pf }).setData(cmp);
          cmpAt = new Map(cmp.map((p) => [p.time, p.value]));
        }
      }
      // dividends and results on the chart
      if (st.events && !s.intraday) {
        const t0 = shown.length ? shown[0].time : 0;
        const snap = (day) => { const tt = day * DAY; const b = shown.find((x) => x.time >= tt); return b ? b.time : null; };
        const mk = [];
        const inside = (day) => day * DAY >= t0;
        (P.div || []).forEach(([d, amt]) => { const tt = inside(d) && snap(d); if (tt) mk.push({ time: tt, position: "belowBar", color: COL.blue, shape: "circle", text: "D", id: "d" + d, size: 0.6 }); });
        (P.results || []).forEach((d) => { const tt = inside(d) && snap(d); if (tt) mk.push({ time: tt, position: "aboveBar", color: COL.amber, shape: "square", text: "R", id: "r" + d, size: 0.6 }); });
        mk.sort((a, b) => a.time - b.time);
        if (mk.length && LC.createSeriesMarkers) LC.createSeriesMarkers(main, mk);
      }
      drawnLines = [];
      if (focus && focus.lines.length) {
        focus.lines.forEach((q) => drawnLines.push([main.createPriceLine({ price: tf(q.price), color: COL[LINE[q.title[0]] || "gray"], lineWidth: 2, lineStyle: 2, axisLabelVisible: true, title: L.pick(q.title[0], q.title[1]) }), q.title]));
        const ps = focus.lines.map((q) => tf(q.price)), lo = Math.min(...ps), hi = Math.max(...ps);          // the scale reaches all of them
        main.applyOptions({ autoscaleInfoProvider: (own) => { const a = own(); if (!a || !a.priceRange) return a; a.priceRange.minValue = Math.min(a.priceRange.minValue, lo); a.priceRange.maxValue = Math.max(a.priceRange.maxValue, hi); return a; } });
      }
      if (s.intraday && st.range === "1D" && isNum(ref)) prevLine = main.createPriceLine({ price: tf(ref), color: COL.gray, lineWidth: 1, lineStyle: 2, axisLabelVisible: true, title: L.pick(PREV[0], PREV[1]) });
      // panes below the price
      let pane = 0;
      const paneSeries = {};
      if (panes.includes("vol")) {
        pane++;
        const vs = chart.addSeries(LC.HistogramSeries, { priceFormat: { type: "volume" }, priceLineVisible: false, lastValueVisible: false }, pane);
        vs.setData(shown.map((b, i) => b.v === null ? { time: b.time } : ({ time: b.time, value: b.v, color: veil((i > 0 ? b.c >= shown[i - 1].c : b.c >= b.o) ? up : dn, 0.45) })));
        paneSeries.vol = vs;
      }
      for (const [key, n] of [["rsi", 14], ["rsi12", 12]]) if (panes.includes(key)) {
        pane++;
        const rs = chart.addSeries(LC.LineSeries, { color: COL.violet, lineWidth: 1.5, priceLineVisible: false }, pane), vals = I2.rsi(closes, n);
        rs.setData(asRaw(vals));
        [70, 30].forEach((lvl) => rs.createPriceLine({ price: lvl, color: COL.ref, lineWidth: 1, lineStyle: 2, axisLabelVisible: false }));
        paneSeries[key] = { sr: rs, vals };
      }
      if (panes.includes("macd")) {
        pane++;
        const m = I2.macd(closes, 12, 26, 9);
        const hs = chart.addSeries(LC.HistogramSeries, { priceLineVisible: false, lastValueVisible: false }, pane);
        hs.setData(all.map((b, i) => ({ time: b.time, value: m.hist[i], color: veil(m.hist[i] >= 0 ? up : dn, 0.5) })).filter((p, i) => isNum(p.value) && inRange(all[i])));
        chart.addSeries(LC.LineSeries, { color: COL.blue, lineWidth: 1.5, priceLineVisible: false, lastValueVisible: false }, pane).setData(asRaw(m.line));
        chart.addSeries(LC.LineSeries, { color: COL.amber, lineWidth: 1.5, priceLineVisible: false, lastValueVisible: false }, pane).setData(asRaw(m.signal));
        paneSeries.macd = m;
      }
      if (panes.includes("stoch")) {
        pane++;
        const so = I2.stochastic(all.map((b) => b.h), all.map((b) => b.l), closes, 14, 3, 3);
        const ks = chart.addSeries(LC.LineSeries, { color: COL.blue, lineWidth: 1.5, priceLineVisible: false }, pane);
        ks.setData(asRaw(so.k));
        chart.addSeries(LC.LineSeries, { color: COL.amber, lineWidth: 1.5, priceLineVisible: false, lastValueVisible: false }, pane).setData(asRaw(so.d));
        [80, 20].forEach((lvl) => ks.createPriceLine({ price: lvl, color: COL.ref, lineWidth: 1, lineStyle: 2, axisLabelVisible: false }));
        paneSeries.stoch = so;
      }
      if (panes.includes("atr")) {
        pane++;
        const a = I2.atr(all.map((b) => b.h), all.map((b) => b.l), closes, 14);
        chart.addSeries(LC.LineSeries, { color: COL.brick, lineWidth: 1.5, priceLineVisible: false, priceFormat: { type: "price", precision: prec, minMove: Math.pow(10, -prec) } }, pane).setData(asRaw(a));
        paneSeries.atr = a;
      }
      if (panes.includes("obv")) {
        pane++;
        const ob = I2.obv(closes, all.map((b) => b.v));
        // shown from the start of the range, as charting platforms do (its level has no meaning, only its direction)
        const base = isNum(ob[firstI]) ? ob[firstI] : 0;
        chart.addSeries(LC.LineSeries, { color: COL.green, lineWidth: 1.5, priceLineVisible: false, priceFormat: { type: "volume" } }, pane)
          .setData(asRaw(ob.map((x) => (isNum(x) ? x - base : x))));
        paneSeries.obv = { vals: ob, base };
      }
      if (panes.includes("cmf")) {
        pane++;
        const cm = I2.cmf(all.map((b) => b.h), all.map((b) => b.l), closes, all.map((b) => b.v), 20);
        // the live bars have no volume yet: no money flow is worked out for them
        if (!s.intraday && live && live.daily && !(all[all.length - 1].v > 0)) cm[cm.length - 1] = null;
        if (s.intraday) all.forEach((b, i) => { if (b.t > known) cm[i] = null; });
        const cs = chart.addSeries(LC.HistogramSeries, { priceLineVisible: false, lastValueVisible: false, priceFormat: { type: "price", precision: 2, minMove: 0.01 } }, pane);
        cs.setData(all.map((b, i) => ({ time: b.time, value: cm[i], color: veil(cm[i] >= 0 ? up : dn, 0.5) })).filter((q, i) => isNum(q.value) && inRange(all[i])));
        paneSeries.cmf = cm;
      }
      // log or % scale for the price pane only: every pane below keeps a normal scale of its own
      if (chart.priceScale) {
        chart.priceScale("right", 0).applyOptions({ mode: !st.compare && st.log ? 1 : 0 });
        for (let kk = 1; kk <= pane; kk++) chart.priceScale("right", kk).applyOptions({ mode: 0 });
      }
      // pane heights as relative weights, so the panels keep their proportions whatever the card width
      const ps = chart.panes ? chart.panes() : [];
      if (ps.length > 1 && ps[0].setStretchFactor) {
        ps[0].setStretchFactor(mainH);
        let k = 1;
        for (const p of panes) { if (ps[k]) ps[k].setStretchFactor(ph[p]); k++; }
      }
      if (drawnLines.length) {       // the names of the levels stand to the right of the newest bar, not on top of it: room for them, in bars
        const wide = 8 * Math.max(...drawnLines.map(([, t]) => L.pick(t[0], t[1]).length)) + 14, room = Math.max(120, box.clientWidth - 70);
        chart.timeScale().applyOptions({ rightOffset: Math.max(4, Math.ceil(Math.min(wide, room / 2) * shown.length / (room - Math.min(wide, room / 2)))) });
      }
      chart.timeScale().fitContent();
      paneNames(chart, box, panes);
      if (zNow) {   // TradingView-style: the time zone in the corner under the price scale
        const tz = document.createElement("div");
        tz.className = "pc-tz";
        tz.textContent = zNow.abbr;
        const tt = [`Chart times are ${zNow.label}, ${zNow.utc} (exchange local time)`, `The times on this chart are ${zNow.label}, ${zNow.utc}: the clock at the stock exchange`];
        tz.setAttribute("data-lp-title", tt[0]); tz.setAttribute("data-ln-title", tt[1]); tz.title = L.pick(tt[0], tt[1]);
        box.appendChild(tz);
        requestAnimationFrame(() => { try { tz.style.width = chart.priceScale("right").width() + "px"; tz.style.height = chart.timeScale().height() + "px"; } catch (e) { /* chart gone */ } });
      }
      quietUntil = Date.now() + 600;
      chart.timeScale().subscribeVisibleLogicalRangeChange(() => { if (Date.now() > quietUntil) userMoved = true; });

      // read-out: the bar under the crosshair (or the last bar)
      const byTime = new Map(all.map((b, i) => [b.time, i]));
      const ccy = r.currency || "";
      const fmtT = (t) => { const d = new Date(t * 1000); const ds = L.date(d.toISOString().slice(0, 10), { year: 1 }); const z = s.intraday ? zoneAt(t) : null;
        return s.intraday ? ds + " " + d.toISOString().slice(11, 16) + (z ? " " + z.abbr : "") : ds; };
      const sessTag = (b, first) => (window.LIVE && window.LIVE.sessionOfBar(r.market, b.t) === "pre" ? L("Pre-market", first ? "Before the opening" : "before the opening") : L("After hours", first ? "After the close" : "after the close"));
      // a day of which the source sent only the close (past half days in Hong Kong): no opening price, high or low is made up for it. Files
      // from before December 2026 have the close in their place and a volume of 0
      const bare = new Set((P0 && P0.close_only) || []), iso = (b) => new Date(b.time * 1000).toISOString().slice(0, 10);
      const noted = (b) => {
        if (s.unit === "weekly" || s.intraday) return { v: b.v, only: false, text: "" };
        const h = (window.LIVE || window.CALENDAR).halfText(iso(b), r.market), flat = b.h === b.l, v = h && flat && !b.v ? null : b.v, only = bare.has(b.t) || (v === null && flat && b.o === b.c && !(live && live.daily && b === all[all.length - 1]));
        return { v, only, text: (h ? ` · <span class="tag">${L(h[0], h[1])}</span>` : "") + (only ? ` <span class="muted">${L("(open, high and low not reported)", "(first, highest and lowest price not known)")}</span>` : "") };
      };
      const volText = (b, v) => (v !== null ? v.toLocaleString() : s.intraday ? "–" : b === all[all.length - 1] ? L("not reported yet", "not known yet") : L("not reported", "not known"));
      const num = (x, d = prec) => (isNum(x) ? x.toLocaleString(undefined, { minimumFractionDigits: d, maximumFractionDigits: d }) : "–");
      const dot = (k) => `<i class="sw" style="background:var(${VARS[k] || VARS.boll})"></i>`;
      const show = (i) => {
        const b = all[i];
        if (!b) return;
        const prev = i > 0 ? all[i - 1].c : null, ch = isNum(prev) ? b.c / prev - 1 : null;
        // after the close the day's VWAP stands: the one of its last regular bar
        let vi = i; while (vi > 0 && all[vi].x && Math.floor(all[vi - 1].t / DAY) === Math.floor(b.t / DAY)) vi--;
        const ov = Object.entries(overlaySeries).filter(([kk]) => kk !== "bollLo").map(([kk, o]) => kk === "vwap" && isNum(o.vals[vi]) ? `<span class="pc-ov">${dot(kk)}${L(...overlayLabel(kk, s.unit))} ${num(o.vals[vi])}</span>` : !isNum(o.vals[i]) ? ""
          : kk === "boll" ? `<span class="pc-ov">${dot("boll")}${L(...overlayLabel("boll", s.unit))} ${num(overlaySeries.bollLo.vals[i])} – ${num(o.vals[i])}</span>`
          : `<span class="pc-ov">${dot(kk)}${L(...overlayLabel(kk, s.unit))} ${num(o.vals[i])}</span>`).join(" ");
        const rsiV = [["rsi", 14], ["rsi12", 12]].map(([key, n]) => (paneSeries[key] && isNum(paneSeries[key].vals[i]) ? ` · RSI ${n}: ${num(paneSeries[key].vals[i], 1)}` : "")).join("");
        let ci = i; while (paneSeries.cmf && ci >= 0 && ci > i - 3 && !isNum(paneSeries.cmf[ci])) ci--;                  // today has no volume yet: the last day that has one, named
        const cmfV = paneSeries.cmf && isNum(paneSeries.cmf[ci]) ? ` · ${L("CMF 20", "money flow (CMF 20)")}: ${num(paneSeries.cmf[ci], 2)}${ci < i ? ` (${esc(fmtT(all[ci].time))})` : ""}` : "";
        const macdV = paneSeries.macd && isNum(paneSeries.macd.line[i]) ? ` · MACD ${num(paneSeries.macd.line[i], 3)} / ${L("signal", "its average")} ${num(paneSeries.macd.signal[i], 3)}` : "";
        const stoV = paneSeries.stoch && isNum(paneSeries.stoch.k[i]) ? ` · ${L("Stochastic %K", "Stochastic")} ${num(paneSeries.stoch.k[i], 1)} / ${L("%D", "its average")} ${num(paneSeries.stoch.d[i], 1)}` : "";
        const atrV = paneSeries.atr && isNum(paneSeries.atr[i]) ? ` · ${L("ATR", "typical move per bar")} ${num(paneSeries.atr[i], prec)} (${num(100 * paneSeries.atr[i] / b.c, 1)}%)` : "";
        const obvV = paneSeries.obv && isNum(paneSeries.obv.vals[i]) ? ` · ${L("OBV", "running volume")} ${Math.round(paneSeries.obv.vals[i] - paneSeries.obv.base).toLocaleString()}` : "";
        const pc = (x) => `<span class="${x >= 0 ? "up" : "dn"}">${window.METRICS.pct(x / 100, 2, true)}</span>`;
        const cmpV = st.compare ? ` · ${L("since start of range", "since the start of the chart")} ${pc((b.c / ref - 1) * 100)}${cmpAt && cmpAt.has(b.time) ? `, ${esc(idxName)} ${pc(cmpAt.get(b.time))}` : ""}` : "";
        const tag = b.x ? ` <span class="tag">${sessTag(b)}</span>` : "";
        const q = noted(b), x3 = (x) => (q.only ? "–" : num(x));
        legend.innerHTML = `<b>${esc(fmtT(b.time))}</b>${tag} ${L("O", "First price")} ${x3(b.o)} ${L("H", "highest")} ${x3(b.h)} ${L("L", "lowest")} ${x3(b.l)} ${L("C", "last")} <b>${num(b.c)}</b> ${isNum(ch) ? pc(ch * 100) : ""} · ${L("Vol", "shares traded")} ${volText(b, q.v)}${q.text}${cmpV} ${ov}${rsiV}${macdV}${stoV}${atrV}${obvV}${cmfV}`;
      };
      const newest = all.indexOf(shown[shown.length - 1]), rest = () => show(picked !== null ? byTime.get(picked) : newest);
      pick = (t) => {
        picked = t !== null && byTime.has(t) && inRange(all[byTime.get(t)]) ? t : null;
        if (picked === null) chart.clearCrosshairPosition(); else chart.setCrosshairPosition(tf(all[byTime.get(t)].c), t, main);
        rest();
      };
      pick(picked);                                            // also after a redraw with new prices
      {
        const lb = shown[shown.length - 1];
        const what = s.intraday ? [`5-minute bar to ${fmtT(lb.time + 300)}`, `the 5 minutes up to ${fmtT(lb.time + 300)}`] : s.unit === "weekly" ? [`weekly bar to ${fmtT(lb.time)}`, `the week up to ${fmtT(lb.time)}`]
          : [`daily bar ${fmtT(lb.time)}${live && live.daily ? ", provisional" : ""}`, `the day ${fmtT(lb.time)}${live && live.daily ? ", not finished yet" : ""}`];
        if (typeof document !== "undefined") document.dispatchEvent(new CustomEvent("pchart:last", { detail: { id: r.id, close: lb.c, time: lb.time, unit: s.unit, what } }));
      }
      chart.subscribeCrosshairMove((param) => { if (param && param.time != null && byTime.has(param.time)) show(byTime.get(param.time)); else rest(); });

      // measure: two clicks give the change between two bars (closes), the time between them and the range in between
      let mA = null, mMarks = null;
      const mText = (a, b) => {
        if (a > b) [a, b] = [b, a];
        const A = all[a], B = all[b], seg = all.slice(a, b + 1);
        const ch = B.c / A.c - 1, bars = b - a;
        const hiM = Math.max(...seg.map((x) => x.h)), loM = Math.min(...seg.map((x) => x.l));
        const cal = Math.round((B.time - A.time) / DAY);
        const uw = s.unit === "weekly" ? ["weekly bar", "week"] : s.intraday ? ["5-minute bar", "5-minute bar"] : ["trading day", "trading day"], es = bars === 1 ? "" : "s";
        const cd = !s.intraday ? `, ${cal} calendar day${cal === 1 ? "" : "s"}` : "", chg2 = `<span class="${ch >= 0 ? "up" : "dn"}"><b>${window.METRICS.pct(ch, 2, true)}</b></span> (${num(B.c - A.c)} ${esc(ccy)})`;
        return L(`<b>Measured:</b> close ${esc(fmtT(A.time))} ${num(A.c)} → close ${esc(fmtT(B.time))} ${num(B.c)}: ${chg2} over ${bars} ${uw[0]}${es}${cd}; high ${num(hiM)}, low ${num(loM)} in between.`,
          `<b>Measured:</b> from the closing price on ${esc(fmtT(A.time))}, ${num(A.c)}, to the one on ${esc(fmtT(B.time))}, ${num(B.c)}: ${chg2} in ${bars} ${uw[1]}${es}${cd}. In between, the highest price was ${num(hiM)} and the lowest ${num(loM)}.`) + ` <button class="linklike" data-mclear>Clear</button>`;
      };
      const setMarks = (pts) => {
        if (!LC.createSeriesMarkers) return;
        if (mMarks && mMarks.setMarkers) mMarks.setMarkers([]);
        const mk = pts.map((i, k) => ({ time: all[i].time, position: "aboveBar", color: COL.blue, shape: "arrowDown", text: k ? "B" : "A", id: "m" + k }));
        mMarks = mMarks && mMarks.setMarkers ? (mMarks.setMarkers(mk), mMarks) : LC.createSeriesMarkers(main, mk);
      };
      chart.subscribeClick((param) => {
        if (!measuring && finger) pick(param && param.time != null ? param.time : null);
        if (!measuring || !param || param.time == null || !byTime.has(param.time)) return;
        const i = byTime.get(param.time);
        if (mA === null) { mA = i; setMarks([i]); measureOut.hidden = false; measureOut.innerHTML = L("Click the second point.", "Now click a second point."); return; }
        setMarks([mA, i]); measureOut.innerHTML = mText(mA, i); mA = null;
        const c = measureOut.querySelector("[data-mclear]");
        if (c) c.onclick = () => { setMarks([]); measureOut.hidden = true; measureOut.innerHTML = ""; };
      });
      measureBtn.onclick = () => {
        measuring = !measuring; if (measuring) openMenu(false); mA = null; measureBtn.classList.toggle("on", measuring);
        measureOut.hidden = !measuring && !measureOut.querySelector("[data-mclear]");
        if (measuring) { measureOut.hidden = false; measureOut.innerHTML = L("Click the first point on the chart.", "Click a first point on the chart."); }
      };
      measureOut.hidden = true; measureOut.innerHTML = ""; measureBtn.classList.toggle("on", measuring);
      if (measuring) { measureOut.hidden = false; measureOut.innerHTML = L("Click the first point on the chart.", "Click a first point on the chart."); }

      // range statistics
      const lastB = shown[shown.length - 1], { c: end, hi, lo, x: late } = measured(s, P, shown);
      const pcs = (q) => `<span class="${q >= 0 ? "up" : "dn"}">${window.METRICS.pct(q, 2, true)}</span>`, name = esc((RANGES.find((x) => x[0] === st.range) || [0, ""])[1]);
      const yearAgo = s.intraday ? null : all.filter((b) => b.time > lastB.time - 365 * DAY);
      stats.innerHTML = `${end === null ? "" : `<span><b>${name}:</b> ${pcs(end / ref - 1)}</span>`}${late ? `<span><b>${sessTag(late, true)}:</b> ${num(late.c)} ${pcs(late.c / (end === null ? ref : end) - 1)}</span>` : ""}
        <span><b>${L("High", "Highest")}</b> ${num(hi)} · <b>${L("Low", "Lowest")}</b> ${num(lo)} ${esc(ccy)}</span>
        ${yearAgo && yearAgo.length && s.unit === "daily" ? `<span><b>${L("52-week range", "Lowest and highest in 52 weeks")}</b> ${num(Math.min(...yearAgo.map((b) => b.l)))} – ${num(Math.max(...yearAgo.map((b) => b.h)))}</span>` : ""}
        <span><b>${L("Bar interval:", "Each bar is:")}</b> ${s.unit === "weekly" ? L("weekly", "a week") : s.intraday ? L("5-minute", "5 minutes") : L("daily", "a day")}</span>`;
      const zl = zNow || (LV ? LV.zone(r.market) : null), us = r.market === "US", hk = r.market === "HK";
      // [Pro, Plain] pieces, joined below
      const N = [[], []], add = (pro, plain) => { N[0].push(pro); N[1].push(plain); };
      const tz2 = zl ? esc(zl.label + ", " + zl.utc) : "exchange local time";
      if (s.intraday) {
        add(`5-minute bars of the most recent sessions; moving averages are computed on 5-minute bars (SMA 50 (5m) covers about the last 4 hours of trading, not 50 days). Times: ${tz2} (exchange clock).${live ? "" : " As of the full update after the last close."}`,
            `Each bar is 5 minutes of the last trading days. The averages here also count 5-minute bars: "average of 50 5-minute bars" (SMA 50) is about the last 4 hours of trading, not 50 days. Times are ${tz2}: the clock at the stock exchange.${live ? "" : " The prices are from the full update after the last close."}`);
      } else if (s.unit === "weekly") add("Weekly bars: indicators are computed on weeks, so SMA 50 (1W) means 50 weeks.", "Each bar is one week. The averages count weeks too, so the 50-week average (SMA 50) really means 50 weeks.");
      else if (live && live.daily) add("Daily bars; today's bar is provisional until the close.", "Each bar is one day; today's bar can still change until the market closes.");
      else add("Daily bars as of the last close.", "Each bar is one day, up to the last close.");
      if (live) {
        const upTo = `${esc(new Date(live.upTo * 1000).toISOString().slice(11, 16))} ${esc(zl ? zl.label : "exchange time")}`;
        add(`Includes live quotes up to ${upTo} (refreshed every 5 minutes in regular trading hours${us ? ", every 10 in pre-market and after-hours trading" : ""}, delayed${hk ? " by at least 15 minutes" : ""}; these bars are built from 1-minute prices and carry no volume until the full update after the close).`,
            `Today's newest prices are included up to ${upTo} (refreshed every 5 minutes while the market is open${us ? ", every 10 before the opening and after the close" : ""}, a little late${hk ? ", at least 15 minutes" : ""}; these bars are built from 1-minute prices, and the number of shares traded is added by the full update after the close).`);
        if (live.extended && s.intraday) add("Faded bars: pre-market (04:00-09:30) and after-hours (16:00-20:00) trading, which is thin; the daily bar and the figures under the chart (change, high, low) use the regular session only.", "The pale bars are trades before the opening (04:00-09:30) or after the close (16:00-20:00), when few people trade; the daily bar and the numbers under the chart (change, highest, lowest) use only normal trading hours.");
      }
      const vw = overlaySeries.vwap;
      told.innerHTML = [
        st.overlays.includes("vwap") && !s.intraday ? L("VWAP is an intraday line: it shows on 1D, 3D and 5D.", "The average price of the day (VWAP) only shows on the short charts: 1D, 3D and 5D.") : "",
        vw && !shown.some((b) => !b.x) ? L("VWAP starts with the regular session.", "The average price of the day (VWAP) starts when the stock market opens.")
          : vw && !isNum(vw.vals[all.map((b) => !b.x).lastIndexOf(true)]) ? L("No VWAP for today yet: the live bars carry no volume; it comes with the full update after the close.", "The average price of today (VWAP) can't be shown yet: today's trading volume comes with the full update after the close.") : "",
        !volOK && ["vol", "cmf", "obv"].some((p) => st.panes.includes(p)) ? L("The volume panels are left out: today's live bars carry no volume until the full update after the close.", "The panels about shares traded are left out: today's numbers come with the full update after the close.") : "",
        focus && st.totalReturn ? L("Shown with dividends taken off earlier prices, like the figures in the Trading Signals Brief; older highs and lows are therefore a little lower than usual.", "While this is shown, dividends are taken off older prices, as in the Trading Signals Brief. So old highs and lows are a little lower than usual.") : "",
      ].filter(Boolean).join(" ");
      told.hidden = !told.innerHTML;
      if (st.type === "ha") add("Heikin Ashi candles are averages that smooth the trend: they do not show the actual open and close (the read-out above does).", "Heikin Ashi candles are averages that make the direction easier to see: they don't show the real first and last prices (the line above the chart does).");
      if (st.type === "baseline") add("Baseline: green above, red below the range's starting price.", "Baseline: green when the price is above where this period started, red when it is below.");
      if (st.totalReturn && !s.intraday) add("Total return: prices before each ex-dividend date are scaled down by the dividend yield, so changes include reinvested dividends (the benchmark line, if shown, does not).", "Dividends included: prices before each dividend are lowered by that dividend's share of the price, so the changes include dividends used to buy more shares (the market's line, if shown, does not).");
      note.innerHTML = L(N[0].join(" "), N[1].join(" "));
      const adj = el.querySelector(".pc-adj");
      if (adj) adj.hidden = st.totalReturn && !s.intraday;        // the note above says that dividends are included
    }

    async function showStatus() {
      if (!window.LIVE || !statusEl) return;
      const stAll = await window.LIVE.status();
      const mst = stAll && stAll.markets ? stAll.markets[r.market] : null;
      const upd = mst && mst.updated ? new Date(mst.updated) : null;
      statusEl.innerHTML = `<span class="live-dot ${window.LIVE.session(r.market).name === "regular" ? "on" : ""}"></span>${window.LIVE.marketLineHTML(r.market, mst)}`
        + (upd ? (() => { const a = window.SITE.ago(upd), u = live ? `, up to ${esc(new Date(live.upTo * 1000).toISOString().slice(11, 16))} ${esc(window.LIVE.zone(r.market).label)}` : "";
            return ` <span class="muted">${L(`Live quotes checked ${a}${u}; the chart refreshes automatically.`, `The newest prices were checked ${a}${u}; the chart updates by itself.`)}</span>`; })() : "");
    }
    async function refreshLive(changed) {
      if (!document.body.contains(el)) { stopWatch(); return; }
      if (changed && !changed[r.market]) { showStatus(); return; }
      const bf = await window.LIVE.bars(r, true), lv = window.LIVE.merge(P0, I0, bf, r.market, await window.LIVE.quote(r));
      const same = (lv && live && lv.upTo === live.upTo && lv.bars === live.bars) || (!lv && !live);
      showStatus();
      if (same) return;
      live = lv; P = lv ? lv.P : P0; I = lv ? lv.I : I0;
      const keep = userMoved && chart ? chart.timeScale().getVisibleLogicalRange() : null;
      await draw();
      if (keep && chart) chart.timeScale().setVisibleLogicalRange(keep);
    }
    const stopWatch = window.LIVE ? window.LIVE.watch(refreshLive) : () => {};
    showStatus();

    // the buttons and boxes follow the settings in st
    const menu = el.querySelector(".pc-menu"), setBtn = el.querySelector("[data-set]");
    function openMenu(on) { menu.hidden = !on; setBtn.setAttribute("aria-expanded", on ? "true" : "false"); setBtn.classList.toggle("on", on); }
    setBtn.onclick = () => openMenu(menu.hidden);
    el.querySelector("[data-redup]").onchange = (e) => L.setRedUp(e.target.checked);
    function controls() {
      el.querySelectorAll("[data-rg], [data-ty]").forEach((x) => x.setAttribute("aria-pressed", (x.dataset.rg || x.dataset.ty) === (x.dataset.rg ? st.range : st.type) ? "true" : "false"));
      el.querySelector("[data-redup]").checked = L.redUp();
      el.querySelectorAll("[data-rg]").forEach((x) => x.classList.toggle("on", x.dataset.rg === st.range)); el.querySelectorAll("[data-ty]").forEach((x) => x.classList.toggle("on", x.dataset.ty === st.type));
      el.querySelectorAll("[data-ov]").forEach((x) => { x.checked = st.overlays.includes(x.dataset.ov); }); el.querySelectorAll("[data-pn]").forEach((x) => { x.checked = st.panes.includes(x.dataset.pn); });
      el.querySelectorAll("[data-op]").forEach((x) => { x.checked = !!st[x.dataset.op]; });
    }
    // the chosen time range is in view, also when the row of ranges is wider than the screen
    const showRange = () => { const on = el.querySelector(".pc-ranges .on"), bar = el.querySelector(".pc-ranges"); if (on && bar.scrollWidth > bar.clientWidth) bar.scrollLeft = on.offsetLeft - bar.clientWidth / 2 + on.offsetWidth / 2; };
    // a row of the Trading Signals Brief shows its own lines and panels on daily bars. The reader's own set-up is kept aside,
    // is what gets saved, and comes back with a second click, or when they change the chart themselves
    const DAILY = ["1M", "3M", "6M", "YTD", "1Y", "3Y"];
    const onFocus = (e) => {
      if (!document.body.contains(el)) { document.removeEventListener("pchart:focus", onFocus); return; }
      if (!e.detail || e.detail.id !== r.id) return;
      const v = e.detail.view;
      if (!v) { if (focus) { Object.assign(st, focus.mine); focus = null; } }
      else {
        const mine = focus ? focus.mine : JSON.parse(JSON.stringify(st));
        focus = { mine, lines: v.lines || [] };
        Object.assign(st, { range: DAILY.includes(mine.range) ? mine.range : "6M", overlays: v.overlays.slice(), panes: v.panes.slice(), compare: false, totalReturn: !!v.totalReturn });
      }
      userMoved = false; controls(); draw();
    };
    document.addEventListener("pchart:focus", onFocus);
    const unfocus = (back) => {                             // back: also return to the reader's own lines and panels
      if (!focus) return;
      if (back) { const { range, type } = st; Object.assign(st, focus.mine, { range, type }); }
      focus = null; controls();
      document.dispatchEvent(new CustomEvent("pchart:unfocus", { detail: { id: r.id } }));
    };
    const keep = () => save(focus ? Object.assign({}, focus.mine, { range: st.range, type: st.type }) : st);
    el.querySelectorAll("[data-rg]").forEach((b) => b.onclick = () => { st.range = b.dataset.rg; if (!DAILY.includes(st.range)) unfocus(true); if (focus) focus.mine.range = st.range; keep(); userMoved = false; controls(); draw(); });
    el.querySelectorAll("[data-ty]").forEach((b) => b.onclick = () => { st.type = b.dataset.ty; if (focus) focus.mine.type = st.type; keep(); controls(); draw(); });
    el.querySelectorAll("[data-ov]").forEach((c) => c.onchange = () => { st.overlays = [...el.querySelectorAll("[data-ov]:checked")].map((x) => x.dataset.ov); unfocus(false); save(st); draw(); });
    el.querySelectorAll("[data-pn]").forEach((c) => c.onchange = () => { st.panes = [...el.querySelectorAll("[data-pn]:checked")].map((x) => x.dataset.pn); unfocus(false); save(st); draw(); });
    el.querySelectorAll("[data-op]").forEach((c) => c.onchange = () => { st[c.dataset.op] = c.checked; unfocus(false); save(st); draw(); });
    controls(); showRange();
    await draw();
  }

  window.PCHART = { render, files, weeklyFrom, series, refClose, measured, vwapOf, closeBefore, monthsBack, withDividends };
})();
