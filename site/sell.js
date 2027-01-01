/* "When to sell" on every stock page. You say how many shares you hold and what you paid; it compares sell plans
   (sell now, keep until the end of a period, stop-loss, take-profit, both, trailing stop, half at the take-profit
   then trailing) on the same thousands of possible futures, on the stock's worst stretch of the last 5 years and on
   the real past, counting fills the way orders really fill (touches during the day, gaps at the open, selling costs).
   Made first for quick trades (next day to 1 month), with 3 months to a year as an option. It shows chances, never
   "the best day to sell": nobody can know that. Everything runs in the browser (site/sellcore.js, tested in
   tests/test_site_js.py); what you type stays in this browser. */
(function () {
  "use strict";
  const L = window.L;      // both wordings of every text (site/lang.js)
  const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const isNum = (x) => typeof x === "number" && isFinite(x);
  const pct = (x, d = 1, sign = false) => window.METRICS.pct(x, d, sign);      // the site's one rule for percentages (site/metrics.js)
  const num = (x, d = 2) => (isNum(x) ? x.toLocaleString(undefined, { minimumFractionDigits: d, maximumFractionDigits: d }) : "–");
  const money = (x) => (isNum(x) ? num(x, Math.abs(x) >= 1000 ? 0 : 2) : "–");
  let curR = null;   // the stock on show: its prices are written with its own price step's decimals (site/metrics.js)
  const pxn = (x) => (window.METRICS && curR && isNum(x) ? window.METRICS.price(curR, x) : num(x));
  const dayText = (t) => L.date(new Date(t * 86400000).toISOString().slice(0, 10), { year: 1 });
  const isoDay = (s) => { const t = Date.parse(String(s) + "T00:00:00Z"); return isFinite(t) ? Math.floor(t / 86400000) : null; };
  const QUICK = [["1", "Next day", 1], ["3", "3 days", 3], ["5", "1 week", 5], ["10", "2 weeks", 10], ["21", "1 month", 21]];
  const LONG = [["63", "3 months", 63], ["126", "6 months", 126], ["252", "1 year", 252]];
  const ALL = QUICK.concat(LONG);
  // [Pro, Plain]
  const PLAN_NAME = { now: ["Sell now", "Sell now"], keep: ["Hold to the end of the period", "Keep until the end"], stop: ["Stop-loss", "Sell if it drops (stop-loss)"], take: ["Take-profit", "Sell at a set gain (take-profit)"],
                      bracket: ["Bracket: stop-loss + take-profit", "Both: at a drop or at a gain (stop-loss + take-profit)"], trail: ["Trailing stop", "Sell if it falls from its high (trailing stop)"],
                      half: ["Half at take-profit, remainder on a trailing stop", "Half at the set gain, the rest if it falls from its high"] };
  const PN = (p) => L(PLAN_NAME[p][0], PLAN_NAME[p][1]);
  const PERIOD = { 1: "the next day", 3: "3 days", 5: "1 week", 10: "2 weeks", 21: "1 month", 63: "3 months", 126: "6 months", 252: "1 year" };
  const METHOD = { model: ["Model simulation", "This site's model"], real: ["Bootstrap of real days", "Real days"], bad: ["Stress test (worst stretch)", "Bad-stretch test"] };
  const VERDICT = { narrow: ["80% interval too narrow", "its 80% range was too narrow"], wide: ["80% interval too wide", "its 80% range was too wide"], often: ["5th percentile breached too often", "the bad case came too often"], rarely: ["5th percentile breached too rarely", "the bad case came less often than it said"] };
  let runCounter = 0;
  // The same check on every covered stock with stored forecasts (1,058; each with its own default levels; test days
  // June to December 2026, after the correction was fitted on the earlier half): average chance said, how often it
  // happened, and the Brier skill against each stock's own rate from the earlier half (docs/WHEN_TO_SELL.md).
  const SITEWIDE = { 1: { stop: [3.3, 3.4], take: [1.0, 0.9], up: [50.0, 47.9], skill: [-2.6, -16.6, -0.7] },
                     5: { stop: [25.4, 27.4], take: [12.6, 12.9], up: [50.7, 48.4], skill: [2.1, 2.6, 2.4] },
                     21: { stop: [54.2, 60.9], take: [41.1, 41.1], up: [51.3, 46.1], skill: [5.1, 8.7, 7.6] } };

  async function loadPrices(r) {
    try {
      const x = await fetch("data/prices/" + r.id.replace(":", "_") + ".json", { cache: "no-cache" });
      return x.ok ? await x.json() : null;
    } catch (e) { return null; }
  }
  const KEY = (r) => "sell:" + r.id;
  function loadSaved(r) { try { return JSON.parse(localStorage.getItem(KEY(r)) || "null"); } catch (e) { return null; } }
  function save(r, s) {
    try { localStorage.setItem(KEY(r), JSON.stringify({ shares: s.shares, paid: s.paid, date: s.date, stop: s.stop, take: s.take, trail: s.trail,
                                                         limit: s.limit, from: s.from, mode: s.mode, hz: s.hz, auto: s.auto })); } catch (e) { /* private mode */ }
  }
  const round05 = (x) => Math.max(0.5, Math.round(x * 2) / 2);

  // ------------------------------------------------------------------ chart: paths' bands, real history and the levels
  // width: the room on the page, so that the letters keep their size on a phone
  function svgFan(hist, B, H, S0, lines, ccy, width, live) {
    const W = Math.round(Math.max(280, Math.min(720, width || 720))), narrow = W < 560, Ht = narrow ? 250 : 280, Lm = narrow ? 42 : 58, Rr = narrow ? 88 : 150, T = 12, Bm = 28, n = B.n;
    const qs = [0.05, 0.25, 0.5, 0.75, 0.95], band = qs.map(() => new Float64Array(H));
    for (let t = 0; t < H; t++) {
      const s = Float64Array.from(B.c.subarray(t * n, (t + 1) * n)).sort();
      qs.forEach((q, k) => { band[k][t] = S0 * Math.exp(window.SIMCORE.quantileSorted(s, q)); });
    }
    const histN = Math.max(hist.length, 1), total = histN + H;
    const plotW = W - Lm - Rr, nowAt = Lm + plotW * (histN > 1 ? 0.62 : 0.05);
    const vals = [...hist, ...band[0], ...band[4], S0, ...lines.map((x) => x.y)].filter(isNum);
    let lo = Math.min(...vals), hi = Math.max(...vals);
    const pad = (hi - lo) * 0.06 || S0 * 0.02; lo -= pad; hi += pad;
    // history from the left edge to "now", the next H days from "now" to the right edge
    const x = (i) => (i <= histN - 1 ? Lm + (histN > 1 ? i / (histN - 1) : 0) * (nowAt - Lm) : nowAt + ((i - histN + 1) / H) * (Lm + plotW - nowAt));
    const y = (v) => T + (1 - (v - lo) / (hi - lo)) * (Ht - T - Bm);
    const nowX = x(histN - 1);
    const path = (arr, off) => arr.map((v, i) => `${i ? "L" : "M"}${x(off + i).toFixed(1)},${y(v).toFixed(1)}`).join("");
    const fut = (a) => [S0, ...a];
    const area = (a, b) => `${path(fut(Array.from(a)), histN - 1)}L${fut(Array.from(b)).reverse().map((v, i) => `${x(histN - 1 + H - i).toFixed(1)},${y(v).toFixed(1)}`).join("L")}Z`;
    const ticks = 5, tv = Array.from({ length: ticks }, (_, k) => lo + (hi - lo) * (k + 0.5) / ticks);
    // labels on the right, nudged apart so they never overlap
    const lab = lines.filter((l) => isNum(l.y) && l.y > lo && l.y < hi).map((l) => ({ ...l, ty: y(l.y) })).sort((a, b) => a.ty - b.ty);
    for (let k = 1; k < lab.length; k++) if (lab[k].ty - lab[k - 1].ty < 13) lab[k].ty = lab[k - 1].ty + 13;
    return `<svg viewBox="0 0 ${W} ${Ht}" class="sim-svg" role="img"${L.attr("aria-label", "Simulated price distribution with your exit levels", "Where the price went in the simulated futures, with your sell levels")}>
      ${tv.map((t) => `<line x1="${Lm}" x2="${W - Rr}" y1="${y(t)}" y2="${y(t)}" stroke="var(--grid)"/><text x="${Lm - 6}" y="${y(t) + 4}" text-anchor="end" font-size="11" fill="var(--text-secondary)">${num(t, t >= 100 ? 0 : 2)}</text>`).join("")}
      <line x1="${nowX}" x2="${nowX}" y1="${T}" y2="${Ht - Bm}" stroke="var(--ref-line)" stroke-dasharray="3,3"/>
      <text x="${nowX - 4}" y="${Ht - 9}" text-anchor="end" font-size="11" fill="var(--text-secondary)">${histN > 1 ? `last ${histN - (live ? 1 : 0)} days · ` : ""}${live ? "now" : "last close"}</text>
      <text x="${narrow ? W - 2 : x(total - 1)}" y="${Ht - 9}" text-anchor="end" font-size="11" fill="var(--text-secondary)">+${H} trading day${H === 1 ? "" : "s"}</text>
      ${histN > 1 ? `<path d="${path(hist, 0)}" fill="none" stroke="var(--line)" stroke-width="1.6"/>` : ""}
      <path d="${area(band[0], band[4])}" fill="var(--band-out)"/>
      <path d="${area(band[1], band[3])}" fill="var(--band-in)"/>
      <path d="${path(fut(Array.from(band[2])), histN - 1)}" fill="none" stroke="var(--mid-line)" stroke-width="2"/>
      ${lines.filter((l) => isNum(l.y) && l.y > lo && l.y < hi).map((l) => `<line x1="${Lm}" x2="${W - Rr}" y1="${y(l.y)}" y2="${y(l.y)}" stroke="${l.color}" stroke-dasharray="${l.dash || "6,4"}" stroke-width="1.4"/>`).join("")}
      ${lab.map((l) => `<text x="${W - Rr + 6}" y="${l.ty + 4}" font-size="11" fill="${l.color}">${L.svg(...(narrow && l.short ? l.short : l.label).map(esc))} ${pxn(l.y)}</text>`).join("")}
    </svg>`;
  }

  async function render(el, r) {
    if (!el) return;
    const st = r.short_term || {}, sim = st.sim, toRes = window.QUICKGRADE ? window.QUICKGRADE.toResults(r) : null;
    const SC = window.SELLCORE, SIM = window.SIMCORE;
    if (!sim || !sim.h || !SC || !SIM) { el.innerHTML = ""; return; }
    const ccy = r.currency || "", lot = r.board_lot > 1 ? r.board_lot : 1;
    const SI = window.SIMPLE, QT = window.QTUI;
    let from = SI.lastClose(r), S0 = from.price;      // the price in the page's header, or the last official close
    const NOW = () => (from.live ? ["current price", "price now"] : ["last close", "last closing price"]);
    const share = st.gaps && isNum(st.gaps.share_of_variance) ? st.gaps.share_of_variance : 0.35;
    // selling costs from the reader's settings (site/fees.js, shared with the Short-term outlook and the simulator):
    // half the spread, exchange fees and duty, and brokerage of at least the minimum per order, on this sale's size
    const FE = window.FEES, M = window.METRICS;
    const costFor = (value) => {
      if (!FE) return SC.sellCost(st);
      const x = FE.get(r), v = isNum(value) && value > 0 ? value : x.position;
      return SC.sellCost({ spread: st.spread, fees_per_side: x.exchange + Math.max(x.minComm, x.brokerage * v) / v });
    };
    let cost = costFor(null);
    const q = (sim.year && isNum(sim.year.q)) ? sim.year.q : ((r.forecast || {}).dividend_yield || 0);
    curR = r;
    const quickKeys = QUICK.filter(([k]) => sim.h[k]);
    if (!quickKeys.length) { el.innerHTML = ""; return; }
    const hasYear = !!(sim.year && isNum(sim.year.var));
    const sd = (days) => (days <= 21 && sim.h[String(days)] ? Math.sqrt(sim.h[String(days)].var) : hasYear ? Math.sqrt(sim.year.var * days / 252) : null);
    const autoLevels = (mode) => { const v = sd(mode === "long" ? 63 : 5) || 0.03; return { stop: round05(100 * v), take: round05(150 * v), trail: round05(100 * v) }; };
    const saved = loadSaved(r) || {};
    const defShares = lot > 1 ? lot * Math.max(1, Math.floor(10000 / (S0 * lot))) : Math.max(1, Math.floor(10000 / S0));
    const s = Object.assign({ shares: defShares, paid: null, date: "", from: "paid", limit: 10, mode: "quick", hz: "5", method: "model", n: 10000, auto: true },
                            autoLevels("quick"), saved);
    if (s.mode === "long" && !hasYear) s.mode = "quick";
    if (!ALL.some(([k]) => k === s.hz) || (s.mode === "quick" ? !sim.h[s.hz] : !LONG.some(([k]) => k === s.hz))) s.hz = s.mode === "long" ? "252" : (sim.h["5"] ? "5" : quickKeys[0][0]);
    if (s.auto) Object.assign(s, autoLevels(s.mode));

    const sy = esc(r.symbol), cc = esc(ccy);
    el.innerHTML = `<div class="card sell" id="when-to-sell"><h2>🚪 ${L("When to sell: exit-strategy simulation", "When to sell")}</h2>
      ${L.p(`Enter your ${sy} position and entry price. The tool simulates thousands of price paths over the coming days or weeks and applies every exit strategy to the same paths, with realistic order execution (a stop fills when touched intraday, or at the open after an overnight gap through the level), net of this market's selling costs. For each strategy it reports the distribution of outcomes, the downside and the frequency of premature exits. <b>It never identifies a single best exit time: that cannot be known.</b> Choose the strategy whose downside you can tolerate.`,
        `Tell it how many ${sy} shares you hold and what you paid. It plays out thousands of possible next days and weeks, and tries each way of selling on the same futures. Sales are counted the way real orders work: a stop sells when the price touches it during the day, or at the opening price if the price jumps past it overnight. This market's selling costs are taken off. It shows how each plan tends to end, how bad the bad case is and how often it sells too early. <b>It never names one best moment to sell: nobody can know that.</b> Pick the plan whose bad case you can live with.`, "small")}
      <div class="controls sell-in">
        <label>${L("Position (shares)", "Shares you hold")}<input data-k="shares" type="number" min="0" step="any" value="${esc(s.shares)}"></label>
        <label>${L(`or position value (${cc})`, `or what they are worth (${cc})`)}<input data-k="amount" type="number" min="0" step="any"></label>
        <label>${L(`Entry price (${cc})`, `Price you paid (${cc})`)}<input data-k="paid" type="number" min="0" step="any" placeholder="${esc(pxn(S0))}" value="${s.paid == null ? "" : esc(s.paid)}"></label>
        <label>${L("Entry date (optional)", "Date you bought (optional)")}<input data-k="date" type="date" value="${esc(s.date || "")}"></label>
      </div>
      <div class="controls sell-in sell-lv">
        <label>${L("Stop-loss (% below reference)", "Sell if it falls by (stop-loss, %)")}<input data-k="stop" type="number" min="0" max="95" step="0.5" value="${esc(s.stop)}"></label>
        <label>${L("Take-profit (% above reference)", "Sell if it rises by (take-profit, %)")}<input data-k="take" type="number" min="0" step="0.5" value="${esc(s.take)}"></label>
        <label>${L("Trailing stop (% below the peak)", "Sell if it falls from its highest price by (trailing stop, %)")}<input data-k="trail" type="number" min="0" max="95" step="0.5" value="${esc(s.trail)}"></label>
        <label>${L("Reference price for the %", "Count the % from")}<select data-k="from">${L.opt("paid", "entry price", "the price you paid", s.from === "paid")}${L.opt("today", "current price", "the latest price", s.from === "today")}</select></label>
        <label>${L("Maximum acceptable loss (%)", "The most you'd accept losing (%)")}<input data-k="limit" type="number" min="0" max="100" step="1" value="${esc(s.limit)}"></label>
      </div>
      <div class="sell-rule"></div>
      <div class="sell-answer" aria-live="polite"><p class="small muted">${L("Computing…", "Working it out…")}</p></div>
      <div class="sim-bar small">
        <span class="muted">${L("Short horizon:", "Quick trade:")}</span><span class="seg">${quickKeys.map(([k, l]) => `<button data-hz="${k}">${l}</button>`).join("")}</span>
        ${hasYear ? `<span class="muted">${L("Long horizon:", "Longer:")}</span><span class="seg">${LONG.map(([k, l]) => `<button data-hz="${k}">${l}</button>`).join("")}</span>` : ""}
      </div>
      <div class="sim-bar small">
        <span class="seg">${Object.entries(METHOD).map(([k, l]) => `<button data-m="${k}">${L(l[0], l[1])}</button>`).join("")}</span>
        <label>${L("Paths", "Futures to try")} <select data-k="n">${[2000, 10000, 20000].map((v) => `<option value="${v}" ${v === s.n ? "selected" : ""}>${v.toLocaleString()}</option>`).join("")}</select></label>
        <button data-run class="primary">${L("Re-run", "Run again")}</button>
        <button data-reset class="linkish">${L("Reset inputs", "Reset my numbers")}</button>
      </div>
      <div class="sell-out"><p class="small muted">${L("Computing…", "Working it out…")}</p></div></div>`;
    const out = el.querySelector(".sell-out"), ans = el.querySelector(".sell-answer");
    const P = await loadPrices(r);
    const rel = SC.realBars(P && P.d), abs = SC.absBars(P || {});
    const yrs = rel.t.length > 1 ? Math.max(1, Math.round((rel.t[rel.t.length - 1] - rel.t[0]) / 365.25)) : 0;
    const ys = `last ${yrs} year${yrs === 1 ? "" : "s"}`, realName = [`Bootstrap of real days (${ys})`, `Real days (${ys})`];
    const mBtn = el.querySelector('[data-m="real"]');
    if (mBtn) mBtn.innerHTML = L(realName[0], realName[1]);
    async function latestPrice(fresh) { from = await SI.priceNow(r, fresh); S0 = from.price; }
    await latestPrice(false);
    const cache = new Map();
    // the volatility correction for 1 day to 1 month (site/sellcore.js, BETA): the site's forecast pulled part of the
    // way toward this stock's usual level, which made past chances match what happened more closely
    const usual = SC.usualVar(rel, rel.c.length - 1), rho = SC.persistence(sim.garch);
    const v1Site = sim.h["1"] ? sim.h["1"].var : null;
    const fix = (H) => (usual && v1Site && sim.h[String(H)] ? SC.corrected(sim.h[String(H)].var, v1Site, usual, H, rho) : null);
    function simFor(H) {
      const c = fix(H);
      if (!c) return sim;
      return Object.assign({}, sim, { garch: sim.garch ? Object.assign({}, sim.garch, { var0: c.v1 }) : sim.garch,
                                      h: Object.assign({}, sim.h, { [String(H)]: Object.assign({}, sim.h[String(H)], { var: c.vH }) }) });
    }

    const longN = () => (s.n >= 20000 ? 10000 : Math.min(s.n, 5000));
    function bars(method, H) {
      const long = H > 21, key = `${method}:${long ? "Y" : H}:${s.n}:${runCounter}`;
      if (cache.has(key)) return cache.get(key);
      const seed = SIM.hashSeed(`${r.id}:sell:${key}`), T = long ? 252 : H;
      let B = null;
      if (method === "model") B = SC.barsFromModel(long ? SIM.simulateYear(sim.year, longN(), seed) : SIM.simulateShort(simFor(H), H, s.n, seed), share, seed);
      else if (method === "real" && rel.c.length >= 120) B = SC.barsFromReal(rel, long ? longN() : s.n, T, seed);
      else if (method === "bad") {
        const w = SC.worstStretch(rel, long ? Math.min(252, Math.floor(rel.c.length / 2)) : 21);
        if (w && rel.c.length >= 120) { B = SC.barsFromReal(rel, long ? longN() : s.n, T, seed, w.from, w.to); B.stretch = w; }
      }
      cache.set(key, B);
      return B;
    }
    function historyBars(H) {
      const key = `hist:${H}`;
      if (!cache.has(key)) cache.set(key, rel.c.length > H + 60 ? SC.barsFromHistory(rel, H) : null);
      return cache.get(key);
    }

    function compute() {
      const paid = s.paid > 0 ? s.paid : S0, shares = s.shares > 0 ? s.shares : 0;
      cost = costFor(shares > 0 ? shares * S0 : null);
      const keys = s.mode === "long" ? LONG : quickKeys, cur = keys.find(([k]) => k === s.hz) || keys[0], H = cur[2];
      const buyDay = s.date ? isoDay(s.date) : null;
      const rp = buyDay !== null && abs.length ? SC.replay(abs, buyDay, { paid, ref: paid, stop: s.stop / 100, take: s.take / 100, trail: s.trail / 100, limit: s.limit / 100 }) : null;
      const fromToday = s.from === "today";
      const peak0 = fromToday ? S0 : Math.max(paid, S0, rp ? rp.peak : 0);
      const opt = { S0, shares, ref: fromToday ? S0 : paid, stop: s.stop / 100, take: s.take / 100, trail: s.trail / 100, peak0, cost,
                    divDaily: q / 252, paid, limit: s.limit / 100 };
      // the short-term model's paths already earn the expected total return (dividends included): no dividends on top;
      // the 1-year model's paths and real bars are prices, so dividends are collected while holding
      const optFor = (method, h) => (method === "model" && h <= 21 ? Object.assign({}, opt, { divDaily: 0 }) : opt);
      const res = {};
      for (const [k, , h] of keys) { const B = bars(s.method, h); res[k] = B ? SC.runPlans(B, h, optFor(s.method, h)) : null; }
      const Bm = bars(s.method, H);
      const bad = s.method === "bad" ? null : (() => { const B = bars("bad", H); return B ? { r: SC.runPlans(B, H, opt), w: B.stretch } : null; })();
      const Bh = historyBars(H);
      // the real past: every start day, with the plan's levels measured from that day's price (what a fresh trade did)
      const past = Bh ? SC.runPlans(Bh, H, Object.assign({}, opt, { ref: S0, peak0: S0, paid: S0 })) : null;
      return { paid, shares, H, cur, keys, res, Bm, bad, past, rp, opt, buyDay };
    }

    // the answer under the boxes, from numbers this card already has; the ratings are the ones in the page's header
    let last = null;
    // a rights issue, a split or the like: from that day none of these prices can be compared with the ones here, so there is nothing to work out
    function scaled() {
      const C = ((window.LIVESCORE && window.LIVESCORE.row(r.id)) || {}).change, on = C ? L.date(C.q.x, { weekday: 1 }) : "";
      if (!C) return false;
      last = null; out.innerHTML = "";
      ans.innerHTML = C.ahead ? L.p(`<b>New price scale from ${on}</b> (rights issue, split or similar). A stop, a take-profit or a probability worked out today would be wrong from that day on, so none is shown until our prices are on the new scale.`, `<b>Careful: from ${on} one share is worth something else</b> (new shares, a split or similar). A stop, a take-profit price or a chance worked out today would be wrong from that day on. So we show none until our prices fit the new share.`, "notice")
        : L.p(`<b>New price scale since ${on}</b> (rights issue, split or similar). The older prices are not corrected for it yet, so no stop, take-profit or probability is shown.`, `<b>Careful: since ${on} one share is worth something else</b> (new shares, a split or similar). The older prices are not corrected for it yet, so we show no stop, no take-profit price and no chance.`, "notice");
      return true;
    }
    // a US stock bought as a quick-trade Buy: the selling rule that was tested, followed from the day of the purchase (site/quickgrade.js, follow)
    function ruleHTML() {
      const QG = window.QUICKGRADE, day = s.date ? isoDay(s.date) : null, now = QT && QT.now ? QT.now(r) : null;
      if (r.market !== "US" || r.is_etf || !QG) return "";
      const intro = (a, b) => `<div class="notice"><h3>${L("If you bought it as a quick-trade Buy", "Did you buy it as a quick-trade \"Buy\"?")}</h3>${L.p(a, b, "small")}</div>`;
      if (day === null) return now && now.label === "Buy" ? intro("Enter your entry date above: this box then follows the selling rule of the Buy day by day.", "Type the day you bought in the box above. Then this box follows the selling steps of the Buy for you, day by day.") : "";
      const f = QG.follow(P, day, r.market);
      if (!f || f.n > 15) return "";
      const rule = [`the first close above the 5-day average, at the latest the close of ${dayText(f.last)} (5th trading day), or the emergency stop at ${pxn(f.stop)}`, `at the end of the first day that closes above its 5-day average price, at the latest at the end of ${dayText(f.last)} (the 5th trading day), or at the emergency stop, ${pxn(f.stop)}`];
      if (f.out) { const why = { stop: ["the emergency stop was hit", "the price fell to the emergency stop"], line: ["the close was above the 5-day average", "the day closed above its 5-day average price"], time: ["the 5th trading day was reached", "it was the 5th trading day"] }[f.out.why];
        return intro(`<b>The rule has already sold: ${dayText(f.out.t)} at ${pxn(f.out.p)}</b> (${why[0]}). Holding on is a new decision, no longer the tested trade.`, `<b>By the steps of the Buy it is already sold: on ${dayText(f.out.t)} at ${pxn(f.out.p)}</b>, because ${why[1]}. If you still have it, keeping it is a new decision: our test says nothing about it.`); }
      const above = S0 > f.line, state = S0 <= f.stop ? ["at or below the emergency stop: exit", "at or below the emergency stop: sell"] : above ? ["above it for now: exit just before the close if it stays there", "above it at the moment: if it stays there until just before the market closes, sell"] : ["not above it for now: keep", "not above it at the moment: keep it"];
      return intro(`Exit at ${rule[0]}. <b>Selling line for the next close: ${pxn(f.line)}.</b> The ${esc(from.when[0])} (${pxn(S0)}) is ${state[0]}. If the page showed another emergency stop when you bought, keep that one.`,
        `Sell ${rule[1]}. <b>For the next closing price the line is ${pxn(f.line)}:</b> above it, sell. The ${esc(from.when[1])} (${pxn(S0)}) is ${state[1]}. If the page showed another emergency stop when you bought, keep that one.`);
    }
    function answer() {
      const box = el.querySelector(".sell-rule");
      if (box) box.innerHTML = scaled() ? "" : ruleHTML();
      if (scaled() || !last) return;
      const { c, R } = last, nw = NOW(), lv = R.levels, pl = R.plans, sc = r.scorecard || {}, q1 = QT && QT.now ? QT.now(r) : null, has = s.paid > 0, gain = c.shares * (S0 - c.paid), up = S0 >= c.paid, per = esc(PERIOD[c.H]);
      const far = (p) => (p < 0.01 ? "under 1%" : p > 0.99 ? "over 99%" : pct(p, 0)), col = (t) => `<b class="${up ? "pos" : "neg"}">${t}</b>`, ref = s.from === "today" || !has ? nw : ["entry price", "price you paid"];
      const amt = c.shares > 0 ? `${cc} ${money(Math.abs(gain))} (${pct(S0 / c.paid - 1, 1, true)})` : pct(S0 / c.paid - 1, 1, true);
      const head = has ? L(`<b>${up ? "Gain" : "Loss"} so far:</b> ${col(amt)} before selling costs, at ${pxn(S0)} (${nw[0]}).`, `<b>So far you are ${up ? "up" : "down"}</b> ${col(amt)}, before selling costs. The ${nw[1]} is ${pxn(S0)}.`)
        : L("<b>Enter your entry price</b> to see the gain or loss so far.", "<b>Type the price you paid</b> to see your gain or loss so far.");
      const long = sc.rating ? `<b>${esc(sc.rating)}</b> (${num(sc.score, 0)}/100)` : "–", quick = q1 ? `<b>${esc(q1.label)}</b> (${num(q1.score, 0)}/100)` : "–";
      const rate = L(`Site ratings now: quick trade ${quick}, 1 year ${long}.`, `This site's ratings now: ${quick} for a quick trade, ${long} for 1 year.`), my = s.auto ? ["Suggested stop", "Suggested stop price"] : ["Your stop", "Your stop price"];
      const stop = !lv.stop ? "" : S0 <= lv.stop ? L(`${my[0]} ${pxn(lv.stop)} (${esc(s.stop)}% below the ${ref[0]}): <b>already passed</b>, the price is lower.`, `${my[1]}: ${pxn(lv.stop)} (${esc(s.stop)}% below the ${ref[1]}). It is <b>already passed</b>: the price is lower.`)
        : L(`${my[0]}: <b>${pxn(lv.stop)}</b> (${esc(s.stop)}% below the ${ref[0]}); probability of a hit within ${per}: <b>${far(pl.stop.sold)}</b>.`, `${my[1]}: <b>${pxn(lv.stop)}</b> (${esc(s.stop)}% below the ${ref[1]}). Chance that it is hit within ${per}: <b>${far(pl.stop.sold)}</b>.`) + (s.auto && q1 && q1.label === "Buy" ? L(" This is a general stop for any holding. For a quick-trade Buy, the emergency stop of the Quick-trade check applies instead.", " This is a general stop for any holding. If you bought it as a quick-trade Buy, use the emergency stop of the Quick-trade check instead.") : "");
      // the trailing stop is worth a line when it is the nearer one (a position in profit)
      const trail = lv.trail && S0 > lv.trail && (!lv.stop || lv.trail > lv.stop * 1.001) ? L(` Trailing stop now at <b>${pxn(lv.trail)}</b> (${esc(s.trail)}% below the peak): <b>${far(pl.trail.sold)}</b>.`, ` A stop that moves up with the price would now be at <b>${pxn(lv.trail)}</b>. Its chance: <b>${far(pl.trail.sold)}</b>.`) : "";
      const take = !lv.take ? "" : S0 >= lv.take ? L(`The +${esc(s.take)}% take-profit (${pxn(lv.take)}) has <b>already been passed</b>: ${nw[0]} ${pxn(S0)}. Set a higher one to use it.`, `The take-profit price of +${esc(s.take)}% (${pxn(lv.take)}) is <b>already passed</b>: the price is ${pxn(S0)}. To use one, type a higher %.`)
        : L(`First take-profit: <b>${pxn(lv.take)}</b> (+${esc(s.take)}%); probability of a hit within ${per}: <b>${far(pl.take.sold)}</b>.`, `First take-profit price: <b>${pxn(lv.take)}</b> (+${esc(s.take)}%). Chance that it is reached within ${per}: <b>${far(pl.take.sold)}</b>.`);
      const how = s.method === "model" ? "" : L(` Probabilities from: ${METHOD[s.method][0]}.`, ` These chances come from: ${METHOD[s.method][1]}.`);
      // the quick-trade check has chances for almost the same prices, measured in another way
      const other = q1 && c.H <= 5 && (stop || take) ? L.p("<b>Not the same as the probabilities of the Quick-trade check:</b> that check counts how often past trades after similar moments reached the target before the stop. Here each level is taken by itself, touched at any time, on this card's own paths for this stock.",
        "<b>Why the quick-trade check shows other chances:</b> it counts how often past trades after similar moments got to the target price before the stop price. Here each price is looked at on its own, in the possible futures that this card plays out for this stock.", "small muted") : "";
      ans.innerHTML = `<p>${head} ${rate}</p>${stop || take ? `<p>${stop}${trail} ${take}</p>` : ""}${other}<p class="small muted">${L("Not an instruction to sell: the decision is yours.", "This is not an order to sell: you decide.")}${how}</p>`;
    }

    function draw() {
      if (scaled()) return;
      out.innerHTML = `<p class="small muted">${L(`Simulating ${s.n.toLocaleString()} paths…`, `Trying ${s.n.toLocaleString()} possible futures…`)}</p>`;
      setTimeout(() => {
        const t0 = performance.now();
        let c;
        last = null;
        try { c = compute(); } catch (e) { ans.innerHTML = ""; out.innerHTML = `<p class="small muted">${L("Calculation failed", "This could not be worked out")} (${esc(e.message)}).</p>`; return; }
        const R = c.res[c.cur[0]];
        if (!R) { ans.innerHTML = ""; out.innerHTML = `<p class="small muted">${L(`${METHOD[s.method][0]} is unavailable for ${sy} (insufficient price history). Select another method.`, `“${METHOD[s.method][1]}” doesn't work for ${sy} (not enough past prices). Pick another method.`)}</p>`; return; }
        last = { c, R }; answer(); if (!last) return;
        const nw = NOW(), valueNow = c.shares * S0, costNow = c.shares * c.paid, lv = R.levels, plans = R.plans;
        const notes = [];
        const note = (pro, plain) => notes.push(L.li(pro, plain));
        if (c.shares <= 0) note("Enter the number of shares held (or the position value) to see results in money.", "Type how many shares you hold (or what they are worth) to see results in money.");
        if (lv.stop && S0 <= lv.stop) note(`The ${nw[0]} is at or below your stop-loss level (${pxn(lv.stop)}): strategies with a stop exit immediately.`, `The price is already at or below your stop-loss price (${pxn(lv.stop)}): the plans with a stop-loss sell now.`);
        if (lv.take && S0 >= lv.take) note(`The ${nw[0]} is at or above your take-profit level (${pxn(lv.take)}): strategies with a take-profit exit immediately.`, `The price is already at or above your take-profit price (${pxn(lv.take)}): the plans with a take-profit sell now.`);
        if (lv.trail && S0 <= lv.trail) note(`The ${nw[0]} is ${pct(1 - S0 / c.opt.peak0, 1)} below the peak since entry (${pxn(c.opt.peak0)}), beyond your trailing stop: that strategy exits immediately.`, `The price is already ${pct(1 - S0 / c.opt.peak0, 1)} below the highest price since you bought (${pxn(c.opt.peak0)}). That is more than your trailing stop allows, so that plan sells now.`);
        if (toRes > 0 && toRes <= c.H) note(`Results are due on ${esc(window.METRICS.day(st.next_results_date))}, within this horizon: event risk of a price gap (the model already uses a higher variance for that day).`, `The company reports its results on ${esc(window.METRICS.day(st.next_results_date))}, inside this period. The price often jumps that day (the model already allows for a bigger move).`);
        if (r.stale_days > 1) note(`The last full update is ${r.stale_days} days old: results may lag the market.`, `The last full update is ${r.stale_days} days old, so these results may be behind the market.`);
        const lines = [{ y: c.paid, label: ["entry price", "you paid"], short: ["entry", "paid"], color: "var(--text-secondary)" }, { y: lv.stop, label: ["stop-loss", "stop"], short: ["stop", "stop"], color: "var(--bad-text)" },
                       { y: lv.take, label: ["take-profit", "take-profit"], short: ["take", "take"], color: "var(--good-text)" }, { y: lv.trail, label: ["trailing stop now", "trailing stop now"], short: ["trailing", "trailing"], color: "var(--warn-text)", dash: "2,3" }];
        const hist = (P && P.d && P.d.c ? P.d.c.filter((v) => v > 0) : []).slice(-(c.H > 21 ? 250 : el.clientWidth < 560 ? 20 : 40));
        if (from.live) hist.push(S0);
        const fan = c.Bm ? svgFan(hist, c.Bm, c.H, S0, lines, ccy, out.clientWidth, from.live) : "";

        // the plans, side by side
        const order = ["now", "keep", "stop", "take", "bracket", "trail", "half"];
        const best = (f, pick) => order.filter((p) => p !== "now").reduce((a, b) => (pick(f(plans[b]), f(plans[a])) ? b : a), "keep");
        const hiAvg = best((x) => x.mean, (a, b) => a > b), hiBad = best((x) => x.p5, (a, b) => a > b);
        const means = order.filter((p) => p !== "now").map((p) => plans[p].mean), spread = (Math.max(...means) - Math.min(...means)) / Math.max(plans.now.mean, 1e-9);
        const se = (p) => (Math.sqrt(Math.max(p * (1 - p), 0) / R.n) * 196).toFixed(1);
        const badCol = c.bad && c.bad.r, pastCol = c.past;
        const rows = order.map((p) => {
          const x = plans[p];
          const sold = p === "now" ? L("immediately", "now") : p === "keep" ? L("at the end of the period", "at the end") : `${pct(x.sold, 0)}${x.now > 0.999 ? L(" (immediately)", " (now)") : ""}`;
          const early = p === "keep" ? "–" : `${pct(x.early, 0)}`;
          return `<tr${p === "now" ? ' class="muted"' : ""}><td>${PN(p)}</td><td class="num">${sold}</td><td class="num"><b>${money(x.mean)}</b></td><td class="num">${money(x.median)}</td><td class="num">${money(x.p5)}</td><td class="num"${L.attr("title", `95% sampling error: ± ${se(x.early)} percentage points`, `the simulation's own error: ± ${se(x.early)} points (95% sure)`)}>${early}</td>
            ${badCol ? `<td class="num">${money(badCol.plans[p].p5)}</td>` : ""}${pastCol ? `<td class="num">${money(pastCol.plans[p].mean)}</td>` : ""}</tr>`;
        }).join("");
        const stretch = c.bad && c.bad.w ? `${dayText(c.bad.w.t0)} to ${dayText(c.bad.w.t1)}, ${pct(c.bad.w.ret, 0, true)}` : "";
        const mStretch = s.method === "bad" && c.Bm && c.Bm.stretch ? L(` (daily returns of ${dayText(c.Bm.stretch.t0)} to ${dayText(c.Bm.stretch.t1)}: ${pct(c.Bm.stretch.ret, 0, true)})`, ` (real days from ${dayText(c.Bm.stretch.t0)} to ${dayText(c.Bm.stretch.t1)}: ${pct(c.Bm.stretch.ret, 0, true)})`) : "";

        // keep holding, every period of this mode
        const holdRows = c.keys.map(([k, l]) => {
          const x = c.res[k];
          if (!x) return "";
          const kp = x.plans.keep;
          return `<tr${k === c.cur[0] ? ' class="on"' : ""}><td>${esc(l)}</td><td class="num">${money(kp.median)}</td><td class="num">${money(kp.p5)}</td><td class="num">${money(kp.p95)}</td><td class="num">${pct(x.p_up, 0)}</td><td class="num">${pct(x.p_end_below_paid, 0)}</td><td class="num">${pct(kp.over_limit, 1)}</td><td class="num">${pct(x.dip_median, 1)}</td><td class="num">${pct(x.dip_1_in_20, 1)}</td></tr>`;
        }).join("");

        // what already happened since the buy date
        let replayHTML = "";
        if (c.rp) {
          const nt = L("not triggered", "not triggered yet");
          const f = (x) => (x ? L(`exited on ${dayText(x.t)} at ${pxn(x.price)}`, `sold on ${dayText(x.t)} at ${pxn(x.price)}`) : nt);
          const hf = c.rp.half;
          const h = hf ? (hf.t2 ? L(`half on ${dayText(hf.t)} at ${pxn(hf.price)}, the remainder on ${dayText(hf.t2)} at ${pxn(hf.price2)}`, `half on ${dayText(hf.t)} at ${pxn(hf.price)}, the rest on ${dayText(hf.t2)} at ${pxn(hf.price2)}`)
            : L(`half on ${dayText(hf.t)} at ${pxn(hf.price)}; the remainder still open`, `half on ${dayText(hf.t)} at ${pxn(hf.price)}; the rest is still held`)) : nt;
          const wk = c.rp.weekly ? ["; before the daily history starts, weekly bars are used, so dates are week-ending dates", "; before the daily prices start, weekly prices are used, so a date is the last day of its week"] : ["", ""];
          replayHTML = `<h3>${L("Strategy replay since entry", "What each plan would already have done since you bought")}</h3>
            <div style="overflow:auto"><table class="small"><tbody>
              <tr><td>${PN("stop")} (${pxn(c.paid * (1 - s.stop / 100))})</td><td>${f(c.rp.stop)}</td></tr>
              <tr><td>${PN("take")} (${pxn(c.paid * (1 + s.take / 100))})</td><td>${f(c.rp.take)}</td></tr>
              <tr><td>${PN("bracket")}</td><td>${c.rp.bracket ? `${c.rp.bracket.which === "stop" ? L("stop", "the drop limit (stop)") : L("take-profit", "the set gain (take-profit)")}: ` + f(c.rp.bracket) : nt}</td></tr>
              <tr><td>${L(`Trailing stop (${s.trail}% below the peak)`, `Sell if it falls ${s.trail}% from its high (trailing stop)`)}</td><td>${f(c.rp.trail)}</td></tr>
              <tr><td>${PN("half")}</td><td>${h}</td></tr>
              <tr><td>${L(`Maximum acceptable loss of ${s.limit}% (${pxn(c.paid * (1 - s.limit / 100))})`, `The most you'd accept losing: ${s.limit}% (${pxn(c.paid * (1 - s.limit / 100))})`)}</td><td>${c.rp.limit ? L(`breached: close of ${pxn(c.rp.limit.close)} on ${dayText(c.rp.limit.t)}`, `broken: it closed at ${pxn(c.rp.limit.close)} on ${dayText(c.rp.limit.t)}`) : L("never breached on a closing basis", "never broken at a day's close")}</td></tr>
              <tr><td>${L("Peak since entry", "Highest price since you bought")}</td><td>${pxn(c.rp.peak)}${c.rp.peak_day ? " on " + dayText(c.rp.peak_day) : ""} · ${L("trough", "lowest")} ${pxn(c.rp.low)}${c.rp.low_day ? " on " + dayText(c.rp.low_day) : ""} (${pct(c.rp.low / c.paid - 1, 1, true)} ${L("vs entry price", "compared with what you paid")})</td></tr>
            </tbody></table></div>
            ${L.p(`Actual prices from the day after ${esc(s.date)}${wk[0]}. A strategy that has already exited is shown for information: the results table assumes the position is still held.`, `Real prices from the day after ${esc(s.date)}${wk[1]}. A plan that would already have sold is shown so you can learn from it: the table above assumes you still hold the shares.`, "small muted")}`;
        }

        // the tax note (US) and the plain reading
        let tax = "";
        if (r.market === "US" && c.buyDay !== null) {
          const b = new Date(c.buyDay * 86400000), lt = Date.UTC(b.getUTCFullYear() + 1, b.getUTCMonth(), b.getUTCDate() + 1);
          const ld = dayText(Math.floor(lt / 86400000));
          tax = L.p(`<b>US tax, if applicable:</b> shares sold on or after ${ld} qualify for long-term capital-gains treatment (held for more than one year, lower rates); gains realized earlier are short-term and taxed as ordinary income. Tax is not deducted above; verify your own situation.`,
            `<b>US tax, if you pay it:</b> shares sold on or after ${ld} count as held for more than a year, and those gains are taxed at lower rates. If you sell before that, the gains are taxed like normal income. Tax is not taken off above; check your own situation.`, "small");
        }
        const k = plans.keep, n0 = plans.now;
        const coin = Math.abs(R.p_up - 0.5) < 0.06, sp = pct(spread, 2), same = spread < 0.002;
        const read = L(`Immediate sale: about <b>${money(n0.mean)} ${cc}</b> net of costs. Holding ${c.H === 1 ? "to tomorrow's close" : "for " + esc(PERIOD[c.H])}: median <b>${money(k.median)}</b>, 5th percentile <b>${money(k.p5)}</b>; the price ends higher in <b>${pct(R.p_up, 0)}</b> of paths${coin ? " (close to random: direction is not predictable over so short a horizon)" : ""}. ${same ? `Mean outcomes are nearly identical (within ${sp} of each other): over so short a horizon the strategies differ in downside and exit frequency, not in expected value.` : `Highest mean: <b>${esc(PLAN_NAME[hiAvg][0])}</b>.`} Best 5th percentile: <b>${esc(PLAN_NAME[hiBad][0])}</b>. Early-exit strategies reduce the downside and give up some upside; none of them alters the price distribution.`,
          `Selling now gives about <b>${money(n0.mean)} ${cc}</b> after costs. Keeping ${c.H === 1 ? "until tomorrow's close" : "for " + esc(PERIOD[c.H])}: <b>${money(k.median)}</b> in the middle case, and <b>${money(k.p5)}</b> in a bad case (1 in 20). The price ends higher in <b>${pct(R.p_up, 0)}</b> of the futures${coin ? " (close to a coin flip: no one can call the direction over such a short time)" : ""}. ${same ? `On average the plans end almost the same (within ${sp} of each other): over such a short time they differ in the bad case and in how often they sell, not in what you should expect.` : `Highest average here: <b>${esc(PLAN_NAME[hiAvg][1])}</b>.`} Best bad case: <b>${esc(PLAN_NAME[hiBad][1])}</b>. Plans that sell early make the bad case smaller and give up some of the gain; none of them changes where the price goes.`);

        // accuracy: the model's tested record for this stock
        const rc = st.range_check || {};
        const verdict = (v) => {
          if (!v) return "–";
          if (v.off.length) return L(`⚠️ miscalibrated: ${v.off.map((k) => VERDICT[k][0]).join("; ")}`, `⚠️ off: ${v.off.map((k) => VERDICT[k][1]).join("; ")}`);
          if (!v.few) return L("✅ calibrated", "✅ as promised");
          const cnt = isNum(v.seen) ? [` (${v.seen} breaches, about ${num(v.due, v.due < 10 ? 1 : 0)} expected)`, ` (it came ${v.seen === 1 ? "once" : v.seen + " times"}; about ${num(v.due, v.due < 10 ? 1 : 0)} is right)`] : ["", ""];
          return v.fewRange ? L("⏳ too few tests to tell", "⏳ too few tests to tell") : L(`✅ 80% interval; ⏳ lower tail: too few tests to tell${cnt[0]}`, `✅ 80% range as promised; ⏳ bad case: too few tests to tell${cnt[1]}`);
        };
        const recRows = ["1", "3", "5", "10", "21"].filter((h) => rc[h] && rc[h].ok).map((h) => {
          const x = rc[h], lab = (QUICK.find((z) => z[0] === h) || [h, h + " days"])[1];
          return `<tr><td>${esc(lab)}</td><td class="num">${x.n}</td><td class="num">${pct(x.inside_rate, 0)}</td><td class="num">${pct(x.breach_05_rate, 1)}</td><td>${verdict(SC.promises(x))}</td></tr>`;
        }).join("");

        const shs = num(c.shares, c.shares % 1 ? 2 : 0), chg = `<span class="${valueNow >= costNow ? "pos" : "neg"}">${pct(S0 / c.paid - 1, 1, true)}</span>`, hk = r.market === "HK", span = c.H > 21 ? "year" : "month";
        const sdv = (v) => pct(Math.sqrt(v), 1), fx = fix(5), refer = s.from === "today" ? ["the " + nw[0], "the " + nw[1]] : ["the entry price", "the price you paid"];
        const T = (pro, plain) => `<th>${L(pro, plain)}</th>`;
        out.innerHTML = `
          <p class="small">${L(`<b>Position of ${shs} shares:</b> market value <b>${money(valueNow)} ${cc}</b> (${esc(from.when[0])}: ${pxn(S0)})${s.paid > 0 ? `; cost basis ${money(costNow)}: ${chg}` : "; no entry price given, so an entry at the current price is assumed"}. Estimated selling costs ${pct(cost, 3)} of proceeds${hk ? " (spread, fees and stamp duty)" : " (spread and fees)"}.`,
            `<b>Your ${shs} shares:</b> worth <b>${money(valueNow)} ${cc}</b> (${esc(from.when[1])}: ${pxn(S0)})${s.paid > 0 ? `; you paid ${money(costNow)}: ${chg}` : "; you typed no price paid, so it assumes you buy now"}. Selling costs about ${pct(cost, 3)} of the sale${hk ? " (the gap between buying and selling prices, fees and stamp duty)" : " (the gap between buying and selling prices, and fees)"}.`)}</p>
          ${notes.length ? `<ul class="small sell-notes">${notes.join("")}</ul>` : ""}
          <div class="sim-chart">${fan}</div>
          <p class="small muted">${s.method === "real" ? L(realName[0], realName[1]) : L(METHOD[s.method][0], METHOD[s.method][1])}${mStretch}: ${L(`shaded bands, the central 50% (dark) and 90% (light) of ${R.n.toLocaleString()} paths per day; solid line, the median. Dashed lines: your levels.`, `the shaded areas show where the price was in the middle 50% (dark) and 90% (light) of ${R.n.toLocaleString()} futures each day; the line is the one in the middle. Dashed lines: your prices to sell at.`)}</p>
          <h3>${L(`Exit strategies compared over ${esc(PERIOD[c.H])}`, `Ways to sell compared over ${esc(PERIOD[c.H])}`)}</h3>
          <div style="overflow:auto"><table class="small sell-table stack"><thead><tr>${T("Strategy", "Plan")}${T("Exit probability", "How often it sells")}${T("Mean outcome", "Average you end with")}${T("Median", "Middle")}${T("5th percentile", "Bad case (1 in 20)")}${T("Premature exit", "Sold too early")}
            ${badCol ? `<th title="${esc(stretch)}">${L("Stress test: 5th percentile", "Bad stretch: bad case (1 in 20)")}</th>` : ""}${pastCol ? T("Historical mean", "Real past: average") : ""}</tr></thead><tbody>${rows}</tbody></table></div>
          <p class="small">${read}</p>
          ${L.p(`Outcomes are cash after the sale (or the position's value at the end of the period if there was no exit), net of selling costs, plus dividends received while holding, in ${cc}. Exit probability: share of paths in which the strategy exits within the period. Premature exit: the strategy exited and the price at the end was above its exit price (for “Sell now”: the share of paths ending above the current price).${badCol ? ` Stress test: the same strategies on daily returns bootstrapped from ${sy}'s worst ${span} of the last ${yrs} years (${esc(stretch)}).` : ""}${pastCol ? ` Historical mean: the strategy started on every trading day of the actual history (${dayText(rel.t[0])} to ${dayText(rel.t[rel.t.length - 1])}), with % levels set from that day's price, scaled to the current position value.` : ""}`,
            `The money is what you would have after selling (or what the shares are worth at the end of the period if the plan has not sold), after selling costs, plus dividends while you hold, in ${cc}. "How often it sells": how often the plan sells within the period. "Sold too early": the plan sold, and the price at the end was higher than the price it sold at (for "Sell now": how often the price ends higher than now).${badCol ? ` "Bad stretch": the same plans on real days from ${sy}'s worst ${span} of the last ${yrs} years (${esc(stretch)}), drawn in random order.` : ""}${pastCol ? ` "Real past": the plan started on every trading day of the real history (${dayText(rel.t[0])} to ${dayText(rel.t[rel.t.length - 1])}), with its % counted from that day's price, and the results shown in today's money.` : ""}`, "small muted")}
          <h3>${L("Hold: outcome distribution by horizon", "If you keep holding")}</h3>
          <div style="overflow:auto"><table class="small"><thead><tr>${T("Horizon", "Period")}${T("Median", "Middle")}${T("5th percentile", "Bad case (1 in 20)")}${T("95th percentile", "Good case (1 in 20)")}${T("P(price ends higher)", "Price ends higher")}${T("P(ends below entry price)", "Ends below what you paid")}${T(`P(loss above ${esc(s.limit)}%)`, `Loss bigger than your ${esc(s.limit)}%`)}${T("Median maximum adverse excursion", "Typical deepest dip")}${T("95% maximum adverse excursion", "Bad-case deepest dip (1 in 20)")}</tr></thead><tbody>${holdRows}</tbody></table></div>
          ${L.p(`Maximum adverse excursion: the lowest intraday price along the path, relative to the ${nw[0]}.`, `Deepest dip: the lowest price on the way (during the day), compared with the ${nw[1]}.`, "small muted")}
          ${replayHTML}
          <h3>${L("Forecast accuracy", "How accurate is this?")}</h3>
          ${L.p(`Future prices are not knowable, so no tool can be 100% accurate about them. What can be verified is the calibration of the probabilities: events given a 30% probability should occur about 30% of the time. Two checks for ${sy}:`,
            `No one can know the next price, so no tool can be 100% accurate about it. What can be accurate is the chances: when it says 30%, it should happen about 3 times in 10. Two checks for ${sy}:`, "small")}
          ${recRows ? `${L.p("<b>1. The model's out-of-sample record</b>, updated nightly: how often the price ended inside the model's 80% prediction interval (target 80%) and below its 5th percentile (target 5%).", "<b>1. The model's own record</b>, tested every night on days it had not seen: how often the price really ended inside the model's 80% range (it should be about 80%) and below its bad-case price (it should be about 1 day in 20, 5%).", "small")}
            <div style="overflow:auto"><table class="small"><thead><tr>${T("Horizon", "Period")}${T("Separate tests", "Separate tests")}${T("Coverage of the 80% interval", "Ended inside the 80% range")}${T("Breaches of the 5th percentile", "Ended below the bad-case price (1 in 20)")}<th></th></tr></thead><tbody>${recRows}</tbody></table></div>` : ""}
          ${c.H <= 21 ? `<p class="small"><b>${recRows ? "2" : "1"}. ${L(`Your levels back-tested on ${sy}:`, `Your prices on ${sy}'s real past:`)}</b> ${L(`for each of about the last 250 trading days, the probability of touching the stop (−${esc(s.stop)}%) and the take-profit (+${esc(s.take)}%) within ${esc(PERIOD[c.H])} is rebuilt using only information available on that day, and compared with the realized outcome.`, `for each of about the last 250 trading days, we work out again the chance that the stop (−${esc(s.stop)}%) and the take-profit (+${esc(s.take)}%) would be touched within ${esc(PERIOD[c.H])}, using only what the site's models knew that day. Then we look at what really happened.`)} <button data-acc class="primary">${L("Run check", "Check now")}</button></p><div class="sell-acc"></div>` : L.p("The back-test of your levels covers short horizons only (up to 1 month).", "The check of your prices on the real past is for quick trades (up to 1 month).", "small muted")}
          <details class="small"><summary class="expand">${L("Strategy definitions and methodology", "What each plan means, and how it is worked out")}</summary>
            <ul>
              ${L.li("<b>Sell now</b>: benchmark; the current net proceeds.", "<b>Sell now</b>: for comparison, what you get today after costs.")}
              ${L.li("<b>Hold to the end of the period</b>: exit at the last close of the period.", "<b>Keep until the end</b>: hold, then sell at the last closing price of the period.")}
              ${L.li(`<b>Stop-loss</b>: a stop order ${esc(s.stop)}% below ${refer[0]}. It fills at that level when touched intraday, or at the open if the price gaps below it overnight (a worse fill than the level).`, `<b>Sell if it drops (stop-loss)</b>: an order to sell if the price falls to ${esc(s.stop)}% below ${refer[1]}. It sells at that price when it is touched during the day. If the price jumps below it overnight, it sells at the opening price, which is worse.`)}
              ${L.li(`<b>Take-profit</b>: a limit order ${esc(s.take)}% above ${refer[0]}. If the price opens above the limit, it fills at the higher open.`, `<b>Sell at a set gain (take-profit)</b>: an order to sell at ${esc(s.take)}% above ${refer[1]}. If the price opens even higher, it sells at that higher opening price.`)}
              ${L.li("<b>Bracket: stop-loss + take-profit</b>: both orders active; the first one triggered exits the position (if both are inside the same day's range, the one nearer the open is assumed to be hit first).", "<b>Both (stop-loss + take-profit)</b>: both orders at once; the first one reached sells the shares (when both are inside one day's prices, the one nearer the opening price is counted first).")}
              ${L.li(`<b>Trailing stop</b>: the stop level rises with the highest price since entry and exits when the price falls ${esc(s.trail)}% below that peak.`, `<b>Sell if it falls from its high (trailing stop)</b>: the stop moves up with the highest price since you bought, and sells if the price falls ${esc(s.trail)}% below that high.`)}
              ${L.li("<b>Half at take-profit, remainder on a trailing stop</b>: exit half at the take-profit level, then hold the other half with the trailing stop.", "<b>Half at the set gain, the rest if it falls from its high</b>: sell half at the take-profit price, then keep the other half with the trailing stop.")}
            </ul>
            ${L.p(`<b>Path generation.</b> ${METHOD.model[0]}: the short-term model behind this page's forecasts (current conditional volatility, which rises after large moves; the empirical distribution of ${sy}'s own daily returns; centered on its forecast; the 1-year model for horizons of 3 months to a year). Each day has an overnight gap with ${pct(share, 0)} of the daily variance, as measured for ${sy}, and a high and a low sampled from the path between the open and the close. ${realName[0]}: whole actual trading days of ${sy} (gap, high, low and close) resampled at random. ${METHOD.bad[0]}: only the days of its worst ${span} in the available history.`,
              `<b>The futures.</b> ${METHOD.model[1]}: the same short-term model as this page's forecasts. It uses how much the price moves now (more after big moves), the pattern of ${sy}'s own past daily moves, and its forecast as the middle; for 3 months to a year it uses the 1-year model. Each day gets a jump overnight with ${pct(share, 0)} of the day's movement (its variance), as measured for ${sy}, and a highest and lowest price on the way between the open and the close. ${realName[1]}: whole real trading days of ${sy} (overnight jump, high, low and close), drawn at random. ${METHOD.bad[1]}: only the days of its worst ${span} in the history we have.`)}
            ${fx ? L.p(`<b>Volatility correction (1 day to 1 month).</b> The site's volatility forecast over-reacts to recent moves: over 250 past days of 1,058 stocks, realized moves were smaller than forecast after volatile days and larger in calm periods. The tool therefore shrinks the forecast toward ${sy}'s long-run level (fitted on the first half of those days, which improved calibration on the second half). Here: a 1-week standard deviation of ±${sdv(fx.vH)} instead of ±${sdv(sim.h["5"].var)} in the short-term table above; ${sy}'s long-run daily standard deviation over the past year is ±${sdv(usual)}.`,
              `<b>A correction to how much it moves (1 day to 1 month).</b> The site's forecast of price movement reacts too strongly to recent moves: tested on 250 past days of 1,058 stocks, real moves were smaller than forecast after wild days, and bigger in calm times. So this tool pulls the forecast part of the way toward ${sy}'s usual level (worked out on the first half of those days; it made the chances closer to what really happened on the second half). Here: a typical move over 1 week of ±${sdv(fx.vH)} instead of the ±${sdv(sim.h["5"].var)} in the short-term table above; ${sy}'s usual daily move over the past year is ±${sdv(usual)}.`) : ""}
            ${L.p(`<b>Assumptions:</b> selling costs of ${pct(cost, 3)} per sale; a dividend yield of ${pct(q, 1)} a year while holding (for 1 day to 1 month the model's expected return already includes dividends); sale proceeds earn no return; no re-entry. A simulation assumes that future returns resemble the past and cannot anticipate news.`,
              `<b>What it assumes:</b> selling costs of ${pct(cost, 3)} per sale; dividends of ${pct(q, 1)} a year while you hold (for 1 day to 1 month the model already counts them in its expected result); money from a sale earns nothing afterward; you do not buy back. A simulation assumes the future moves like the past, and cannot see news coming.`)}
            ${tax}
          </details>
          ${L.p(`Computed in your browser in ${Math.round(performance.now() - t0)} ms. Your inputs are stored only in this browser. For education, not advice: you decide and place any order yourself.`, `Worked out in your browser in ${Math.round(performance.now() - t0)} ms (thousandths of a second). Your numbers are saved only in this browser. This is for learning, not advice: you decide and place any order yourself.`, "small muted")}`;
        const acc = out.querySelector("[data-acc]");
        if (acc) acc.onclick = () => runAccuracy(out.querySelector(".sell-acc"), c);
      }, 20);
    }

    function runAccuracy(box, c) {
      box.innerHTML = `<p class="small muted">${L("Back-testing each past day…", "Checking every past day…")}</p>`;
      setTimeout(() => {
        if (!sim.oos) { box.innerHTML = L.p(`This check requires the site's archived volatility forecasts for past days, stored by the nightly update from December 21, 2026 for securities with at least 3 years of price history. It becomes available for ${sy} once its data includes them.`, `This check needs the site's own past forecasts of how much the price moves. The nightly update saves them from December 21, 2026, for shares with at least 3 years of prices. It appears for ${sy} once its data has them.`, "small muted"); return; }
        const a = SC.accuracy(rel, { H: c.H, stop: s.stop / 100, take: s.take / 100, oos: sim.oos, sim, share,
                                     mu: sim.h[String(c.H)] ? sim.h[String(c.H)].mu : 0, m: 200, seed: SIM.hashSeed(r.id + ":acc") });
        if (!a) { box.innerHTML = `<p class="small muted">${L("Insufficient test days for this check.", "Not enough tested days for this check yet.")}</p>`; return; }
        const row = (lab, e) => (e ? `<tr><td>${lab}</td><td class="num">${pct(e.said, 1)}</td><td class="num"><b>${pct(e.happened, 1)}</b></td><td class="num">${(e.brier_base > 0 ? (1 - e.brier / e.brier_base) * 100 : 0).toFixed(0)}</td></tr>` : "");
        const bins = (e, k) => (e ? e.bins.filter((b) => b.n >= 20).map((b) => `${pct(b.lo, 0)}–${pct(b.hi, 0)}: ${k ? "it said" : "forecast"} ${pct(b.said, 0)}, ${k ? "it happened" : "realized"} ${pct(b.happened, 0)} (${b.n} days)`).join("; ") : "");
        const pd = esc(PERIOD[c.H]), w = SITEWIDE[c.H], sk = (x) => (x > 0 ? "+" : "") + x + "%", all3 = w && w.skill.every((x) => x > 0), per = c.H === 5 ? "weeks" : c.H === 21 ? "months" : "periods of " + pd;
        box.innerHTML = `<div style="overflow:auto"><table class="small"><thead><tr><th>${L(`Event within ${pd}`, `Within ${pd}…`)}</th><th>${L("Mean forecast probability", "It said (average)")}</th><th>${L("Realized frequency", "Really happened")}</th><th${L.attr("title", "Brier skill score, %, against a constant forecast at the realized rate (0 = no better; higher is better)", "How much better than always saying the overall rate, in % (0 = no better; higher is better)")}>${L("Brier skill (%)", "Skill")}</th></tr></thead><tbody>
            ${row(L(`stop touched (−${esc(s.stop)}%)`, `the stop (−${esc(s.stop)}%) was touched`), a.stop)}${row(L(`take-profit touched (+${esc(s.take)}%)`, `the take-profit (+${esc(s.take)}%) was touched`), a.take)}${row(L("price ended higher", "the price ended higher"), a.up)}</tbody></table></div>
          ${w ? L.p(`<b>For comparison, all 1,058 stocks</b> (each at its own default levels, June to December 2026): within ${pd}, realized vs forecast frequencies were: stop ${w.stop[1]}% (forecast ${w.stop[0]}%), take-profit ${w.take[1]}% (forecast ${w.take[0]}%), price higher ${w.up[1]}% (forecast ${w.up[0]}%). Brier skill against each stock's own earlier rate: ${w.skill.map(sk).join(", ")} respectively: ${all3 ? "a small but genuine timing edge" : "no reliable timing edge at this horizon, so rely on the average level, not on the day-to-day change"}.${c.H > 1 ? ` One stock's year contains only about ${Math.round(250 / c.H)} independent ${per}, so a single trend can shift its own statistics substantially.` : ""}`,
            `<b>For comparison, all 1,058 stocks</b> (each with its own usual levels, June to December 2026): within ${pd} the stop was touched ${w.stop[1]}% of the time when the tool said ${w.stop[0]}% on average, the take-profit ${w.take[1]}% (it said ${w.take[0]}%), and the price ended higher ${w.up[1]}% (it said ${w.up[0]}%). How much better was this than always repeating each stock's own earlier rate? ${w.skill.map(sk).join(", ")} for these three (called "Brier skill"; 0% = no better): ${all3 ? "a small but real help in timing" : "no reliable help in timing at this period, so look at the average, not at the day-to-day change"}.${c.H > 1 ? ` One stock's year holds only about ${Math.round(250 / c.H)} separate ${per}, so a single trend can move its own numbers a lot.` : ""}`, "small") : ""}
          ${L.p(`${a.days.toLocaleString()} past days, ${dayText(a.from)} to ${dayText(a.to)}, entry at each day's close. Each day's probabilities are produced with the tool's current method from the volatility forecast made on that day, before the outcome was known (models fitted on earlier data only), and ${sy}'s own daily shocks and overnight gaps. Multi-day forecasts are not archived, so they are rebuilt from the next-day forecast, mean-reverting to the stock's long-run level at its own speed, and corrected in the same way as today's numbers (see “Strategy definitions and methodology”); the small calibration factor also applied by the tool is omitted because it was estimated on these same days. The windows overlap, so the observations are not independent. Reliability by bin: stop — ${esc(bins(a.stop, 0))}. Take-profit — ${esc(bins(a.take, 0))}. Skill: improvement over a constant forecast at the overall rate (0 = none); for direction it is close to 0, as for any forecaster.`,
            `${a.days.toLocaleString()} past days, ${dayText(a.from)} to ${dayText(a.to)}, buying at each day's closing price. For each day the chances are made the way this tool makes them now: from the forecast of price movement that the site's models made that day, before anyone knew the outcome (models that had only seen earlier days), and with ${sy}'s own daily moves and overnight jumps. The site doesn't save its past forecasts for a whole period. So they are rebuilt from the next-day forecast, which drifts back to the stock's usual level at its own pace, and corrected the same way as today's numbers (see "What each plan means, and how it is worked out"). A small adjustment that the tool also uses is left out, because it was learned from these same days. The periods overlap, so the days are not separate tests. In detail: stop — ${esc(bins(a.stop, 1))}. Take-profit — ${esc(bins(a.take, 1))}. Skill: how much better the chances did than always saying the overall rate (0 = no better); for up-or-down it is near 0, as it is for everyone.`, "small muted")}`;
      }, 20);
    }

    // ------------------------------------------------------------------ inputs
    const set = (key, v) => { s[key] = v; save(r, s); };
    const amountEl = el.querySelector('[data-k="amount"]'), sharesEl = el.querySelector('[data-k="shares"]');
    const showAmount = () => { amountEl.value = s.shares > 0 ? +(s.shares * S0).toFixed(2) : ""; };
    showAmount();
    const LIMITS = (k) => (k === "shares" ? { min: 0, max: 1e9, empty: 0, keep: num(s.shares, s.shares % 1 ? 2 : 0) } : k === "amount" ? { min: 0, max: 1e12, empty: 0, keep: s.shares > 0 ? `${ccy} ${money(s.shares * S0)}` : "0" }
      : k === "paid" ? { above: 0, max: 1e7, empty: null, keep: s.paid > 0 ? pxn(s.paid) : ["no entry price", "no price"] } : k === "stop" || k === "trail" ? { min: 0, max: 95, empty: 0, unit: "%", keep: s[k] + "%" }
      : k === "take" ? { min: 0, max: 1000, empty: 0, unit: "%", keep: s.take + "%" } : k === "limit" ? { min: 0, max: 100, empty: 0, unit: "%", keep: s.limit + "%" } : null);
    const onTab = () => {
      el.querySelectorAll("[data-hz]").forEach((b) => b.classList.toggle("on", b.dataset.hz === s.hz));
      el.querySelectorAll("[data-m]").forEach((b) => b.classList.toggle("on", b.dataset.m === s.method));
    };
    el.querySelectorAll("input[data-k], select[data-k]").forEach((inp) => {
      inp.onchange = () => {
        const k = inp.dataset.k, v = inp.value;
        const o = LIMITS(k), q1 = o ? SI.field(inp, o) : null;      // outside the limits: a message beside the box, and nothing changes
        if (q1 && !q1.ok) return;
        if (k === "amount") { set("shares", q1.v > 0 ? +(q1.v / S0).toFixed(4) : 0); sharesEl.value = s.shares; SI.note(sharesEl, null); }
        else if (k === "shares") { set("shares", q1.v); showAmount(); SI.note(amountEl, null); }
        else if (k === "paid") set("paid", q1.v);
        else if (k === "date") {
          const late = v && Date.parse(v) > Date.now() + 14 * 36e5;
          SI.note(inp, late ? ["This date is in the future: enter the day of purchase. It is not used.", "This day is still to come. Please pick the day you bought. It is not used yet."] : null, late);
          if (late) return;
          set("date", v || "");
        }
        else if (k === "from") set("from", v === "today" ? "today" : "paid");
        else if (k === "n") { set("n", +v || 10000); cache.clear(); }
        else if (["stop", "take", "trail", "limit"].includes(k)) { set(k, q1.v); if (k !== "limit") set("auto", false); }
        draw();
      };
    });
    el.querySelectorAll("[data-hz]").forEach((b) => b.onclick = () => {
      const long = +b.dataset.hz > 21, mode = long ? "long" : "quick";
      if (mode !== s.mode && s.auto) { Object.assign(s, autoLevels(mode)); ["stop", "take", "trail"].forEach((k) => { const i = el.querySelector(`[data-k="${k}"]`); i.value = s[k]; SI.note(i, null); }); }
      s.mode = mode; set("hz", b.dataset.hz); onTab(); draw();
    });
    el.querySelectorAll("[data-m]").forEach((b) => b.onclick = () => { s.method = b.dataset.m; onTab(); draw(); });
    el.querySelector("[data-run]").onclick = async () => { await latestPrice(true); showAmount(); runCounter++; cache.clear(); draw(); };
    el.querySelector("[data-reset]").onclick = () => { try { localStorage.removeItem(KEY(r)); } catch (e) { /* ignore */ } render(el, r); };
    // the reader's trading costs (Short-term outlook / simulator): results follow them
    const onFees = (e) => { if (!document.body.contains(el)) { document.removeEventListener("fees:change", onFees); return; } if (!e.detail || e.detail.market === r.market) { cache.clear(); draw(); } };
    if (el._onFees) document.removeEventListener("fees:change", el._onFees);   // a re-render replaces the old listener
    el._onFees = onFees; document.addEventListener("fees:change", onFees);
    // the quick-trade score above arrives or changes: only the answer is written again
    const onScore = (e) => { if (!document.body.contains(el)) { document.removeEventListener("qt:score", onScore); return; } if (e.detail && e.detail.id === r.id) answer(); };
    if (el._onScore) document.removeEventListener("qt:score", el._onScore);
    el._onScore = onScore; document.addEventListener("qt:score", onScore);
    SI.onWidth(el, draw);
    onTab();
    draw();
  }

  window.SELLUI = { render };
})();
