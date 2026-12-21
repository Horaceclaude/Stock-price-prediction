/* "When to sell" on every stock page. You say how many shares you hold and what you paid; it compares sell plans
   (sell now, keep until the end of a period, stop-loss, take-profit, both, trailing stop, half at the take-profit
   then trailing) on the same thousands of possible futures, on the stock's worst stretch of the last 5 years and on
   the real past, counting fills the way orders really fill (touches during the day, gaps at the open, selling costs).
   Made first for quick trades (next day to 1 month), with 3 months to a year as an option. It shows chances, never
   "the best day to sell": nobody can know that. Everything runs in the browser (site/sellcore.js, tested in
   tests/test_site_js.py); what you type stays in this browser. */
(function () {
  "use strict";
  const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const isNum = (x) => typeof x === "number" && isFinite(x);
  const pct = (x, d = 1, sign = false) => (isNum(x) ? (sign && x > 0 ? "+" : "") + (x * 100).toFixed(d) + "%" : "–");
  const num = (x, d = 2) => (isNum(x) ? x.toLocaleString(undefined, { minimumFractionDigits: d, maximumFractionDigits: d }) : "–");
  const money = (x) => (isNum(x) ? num(x, Math.abs(x) >= 1000 ? 0 : 2) : "–");
  let curR = null;   // the stock on show: its prices are written with its own price step's decimals (site/metrics.js)
  const pxn = (x) => (window.METRICS && curR && isNum(x) ? window.METRICS.price(curR, x) : num(x));
  const dayISO = (t) => new Date(t * 86400000).toISOString().slice(0, 10);
  const isoDay = (s) => { const t = Date.parse(String(s) + "T00:00:00Z"); return isFinite(t) ? Math.floor(t / 86400000) : null; };
  const QUICK = [["1", "Next day", 1], ["3", "3 days", 3], ["5", "1 week", 5], ["10", "2 weeks", 10], ["21", "1 month", 21]];
  const LONG = [["63", "3 months", 63], ["126", "6 months", 126], ["252", "1 year", 252]];
  const ALL = QUICK.concat(LONG);
  const PLAN_NAME = { now: "Sell now", keep: "Keep until the end", stop: "Stop-loss", take: "Take-profit", bracket: "Stop-loss + take-profit",
                      trail: "Trailing stop", half: "Half at take-profit, rest trailing" };
  const PERIOD = { 1: "the next day", 3: "3 days", 5: "1 week", 10: "2 weeks", 21: "1 month", 63: "3 months", 126: "6 months", 252: "1 year" };
  const METHOD = { model: "This site's model", real: "Real days", bad: "Bad-stretch test" };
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
  function svgFan(hist, B, H, S0, lines, ccy, narrow) {
    const W = narrow ? 430 : 720, Ht = narrow ? 300 : 280, L = narrow ? 40 : 58, Rr = narrow ? 118 : 150, T = 12, Bm = 28, n = B.n;
    const qs = [0.05, 0.25, 0.5, 0.75, 0.95], band = qs.map(() => new Float64Array(H));
    for (let t = 0; t < H; t++) {
      const s = Float64Array.from(B.c.subarray(t * n, (t + 1) * n)).sort();
      qs.forEach((q, k) => { band[k][t] = S0 * Math.exp(window.SIMCORE.quantileSorted(s, q)); });
    }
    const histN = Math.max(hist.length, 1), total = histN + H;
    const plotW = W - L - Rr, nowAt = L + plotW * (histN > 1 ? 0.62 : 0.05);
    const vals = [...hist, ...band[0], ...band[4], S0, ...lines.map((x) => x.y)].filter(isNum);
    let lo = Math.min(...vals), hi = Math.max(...vals);
    const pad = (hi - lo) * 0.06 || S0 * 0.02; lo -= pad; hi += pad;
    // history from the left edge to "now", the next H days from "now" to the right edge
    const x = (i) => (i <= histN - 1 ? L + (histN > 1 ? i / (histN - 1) : 0) * (nowAt - L) : nowAt + ((i - histN + 1) / H) * (L + plotW - nowAt));
    const y = (v) => T + (1 - (v - lo) / (hi - lo)) * (Ht - T - Bm);
    const nowX = x(histN - 1);
    const path = (arr, off) => arr.map((v, i) => `${i ? "L" : "M"}${x(off + i).toFixed(1)},${y(v).toFixed(1)}`).join("");
    const fut = (a) => [S0, ...a];
    const area = (a, b) => `${path(fut(Array.from(a)), histN - 1)}L${fut(Array.from(b)).reverse().map((v, i) => `${x(histN - 1 + H - i).toFixed(1)},${y(v).toFixed(1)}`).join("L")}Z`;
    const ticks = 5, tv = Array.from({ length: ticks }, (_, k) => lo + (hi - lo) * (k + 0.5) / ticks);
    // labels on the right, nudged apart so they never overlap
    const lab = lines.filter((l) => isNum(l.y) && l.y > lo && l.y < hi).map((l) => ({ ...l, ty: y(l.y) })).sort((a, b) => a.ty - b.ty);
    for (let k = 1; k < lab.length; k++) if (lab[k].ty - lab[k - 1].ty < 13) lab[k].ty = lab[k - 1].ty + 13;
    return `<svg viewBox="0 0 ${W} ${Ht}" class="sim-svg" role="img" aria-label="Where the price went in the simulated futures, with your sell levels">
      ${tv.map((t) => `<line x1="${L}" x2="${W - Rr}" y1="${y(t)}" y2="${y(t)}" stroke="#EEF1F5"/><text x="${L - 6}" y="${y(t) + 4}" text-anchor="end" font-size="11" fill="#5C6B68">${num(t, t >= 100 ? 0 : 2)}</text>`).join("")}
      <line x1="${nowX}" x2="${nowX}" y1="${T}" y2="${Ht - Bm}" stroke="#B0B8B6" stroke-dasharray="3,3"/>
      <text x="${nowX - 4}" y="${Ht - 9}" text-anchor="end" font-size="11" fill="#5C6B68">${histN > 1 ? `last ${histN} days · ` : ""}now</text>
      <text x="${x(total - 1)}" y="${Ht - 9}" text-anchor="end" font-size="11" fill="#5C6B68">+${H} trading day${H === 1 ? "" : "s"}</text>
      ${histN > 1 ? `<path d="${path(hist, 0)}" fill="none" stroke="#1B2A2F" stroke-width="1.6"/>` : ""}
      <path d="${area(band[0], band[4])}" fill="rgba(14,124,107,0.12)"/>
      <path d="${area(band[1], band[3])}" fill="rgba(14,124,107,0.24)"/>
      <path d="${path(fut(Array.from(band[2])), histN - 1)}" fill="none" stroke="#0E7C6B" stroke-width="2"/>
      ${lines.filter((l) => isNum(l.y) && l.y > lo && l.y < hi).map((l) => `<line x1="${L}" x2="${W - Rr}" y1="${y(l.y)}" y2="${y(l.y)}" stroke="${l.color}" stroke-dasharray="${l.dash || "6,4"}" stroke-width="1.4"/>`).join("")}
      ${lab.map((l) => `<text x="${W - Rr + 6}" y="${l.ty + 4}" font-size="11" fill="${l.color}">${esc(narrow && l.short ? l.short : l.label)} ${pxn(l.y)}</text>`).join("")}
    </svg>`;
  }

  async function render(el, r) {
    if (!el) return;
    const st = r.short_term || {}, sim = st.sim;
    const SC = window.SELLCORE, SIM = window.SIMCORE;
    if (!sim || !sim.h || !SC || !SIM) { el.innerHTML = ""; return; }
    const ccy = r.currency || "", lot = r.board_lot > 1 ? r.board_lot : 1;
    let S0 = r.price, S0note = `close of ${esc(r.price_date)}`;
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

    el.innerHTML = `<div class="card sell" id="when-to-sell"><h2>🚪 When to sell</h2>
      <p class="small">Tell it how many ${esc(r.symbol)} shares you hold and what you paid. It plays out thousands of possible next days and weeks and tries each sell plan on the same futures, counting sales the way real orders fill (a stop fills when the price touches it during the day, or at the open if the price jumps past it overnight), after this market's selling costs. It shows how each plan tends to end, how bad the bad case is and how often it sells too early. <b>It never names one best moment to sell: nobody can know that.</b> Pick the plan whose bad case you can live with.</p>
      <div class="controls sell-in">
        <label>Shares you hold<input data-k="shares" type="number" min="0" step="any" value="${esc(s.shares)}"></label>
        <label>or the amount (${esc(ccy)})<input data-k="amount" type="number" min="0" step="any"></label>
        <label>Price you paid (${esc(ccy)})<input data-k="paid" type="number" min="0" step="any" placeholder="${esc(pxn(S0))}" value="${s.paid == null ? "" : esc(s.paid)}"></label>
        <label>Date you bought (optional)<input data-k="date" type="date" value="${esc(s.date || "")}"></label>
      </div>
      <div class="controls sell-in">
        <label>Stop-loss: % below<input data-k="stop" type="number" min="0" max="95" step="0.5" value="${esc(s.stop)}"></label>
        <label>Take-profit: % above<input data-k="take" type="number" min="0" step="0.5" value="${esc(s.take)}"></label>
        <label>Trailing stop: % below the high<input data-k="trail" type="number" min="0" max="95" step="0.5" value="${esc(s.trail)}"></label>
        <label>Measure the % from<select data-k="from"><option value="paid" ${s.from === "paid" ? "selected" : ""}>the price you paid</option><option value="today" ${s.from === "today" ? "selected" : ""}>today's price</option></select></label>
        <label>Most you'd accept losing (%)<input data-k="limit" type="number" min="0" max="100" step="1" value="${esc(s.limit)}"></label>
      </div>
      <div class="sim-bar small">
        <span class="muted">Quick trade:</span><span class="seg">${quickKeys.map(([k, l]) => `<button data-hz="${k}">${l}</button>`).join("")}</span>
        ${hasYear ? `<span class="muted">Longer:</span><span class="seg">${LONG.map(([k, l]) => `<button data-hz="${k}">${l}</button>`).join("")}</span>` : ""}
      </div>
      <div class="sim-bar small">
        <span class="seg">${Object.entries(METHOD).map(([k, l]) => `<button data-m="${k}">${l}</button>`).join("")}</span>
        <label>Paths <select data-k="n">${[2000, 10000, 20000].map((v) => `<option value="${v}" ${v === s.n ? "selected" : ""}>${v.toLocaleString()}</option>`).join("")}</select></label>
        <button data-run class="primary">Run again</button>
        <button data-reset class="linkish">Reset my numbers</button>
      </div>
      <div class="sell-out"><p class="small muted">Calculating…</p></div></div>`;
    const out = el.querySelector(".sell-out");
    const P = await loadPrices(r);
    const rel = SC.realBars(P && P.d), abs = SC.absBars(P || {});
    const yrs = rel.t.length > 1 ? Math.max(1, Math.round((rel.t[rel.t.length - 1] - rel.t[0]) / 365.25)) : 0;
    const realName = `Real days (last ${yrs} year${yrs === 1 ? "" : "s"})`;
    const mBtn = el.querySelector('[data-m="real"]');
    if (mBtn) mBtn.textContent = realName;
    // the latest delayed price, when it is newer than the close and the market is trading
    async function latestPrice(fresh) {
      try {
        if (window.LIVE) { const lq = await window.LIVE.quote(r, fresh); if (lq && lq.session === "regular" && lq.price > 0) { S0 = lq.price; S0note = `latest delayed price, ${esc(lq.at)}`; } }
      } catch (e) { /* keep the price we have */ }
    }
    await latestPrice(false);
    const cache = new Map();
    // the volatility correction for 1 day to 1 month (site/sellcore.js, BETA): the site's forecast pulled part of the
    // way towards this stock's usual level, which made past chances match what happened more closely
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

    function draw() {
      out.innerHTML = `<p class="small muted">Calculating ${s.n.toLocaleString()} paths…</p>`;
      setTimeout(() => {
        const t0 = performance.now();
        let c;
        try { c = compute(); } catch (e) { out.innerHTML = `<p class="small muted">Could not calculate this (${esc(e.message)}).</p>`; return; }
        const R = c.res[c.cur[0]];
        if (!R) { out.innerHTML = `<p class="small muted">${esc(METHOD[s.method])} is not available for ${esc(r.symbol)} (not enough price history). Pick another method.</p>`; return; }
        const valueNow = c.shares * S0, costNow = c.shares * c.paid, lv = R.levels, plans = R.plans;
        const notes = [];
        if (c.shares <= 0) notes.push("Type how many shares you hold (or the amount) to see results in money.");
        if (lv.stop && S0 <= lv.stop) notes.push(`Today's price is already at or below your stop-loss level (${pxn(lv.stop)}): the stop-loss plans sell now.`);
        if (lv.take && S0 >= lv.take) notes.push(`Today's price is already at or above your take-profit level (${pxn(lv.take)}): the take-profit plans sell now.`);
        if (lv.trail && S0 <= lv.trail) notes.push(`Today's price is already ${pct(1 - S0 / c.opt.peak0, 1)} below the highest price since you bought (${pxn(c.opt.peak0)}), past your trailing stop: that plan sells now.`);
        if (isNum(st.results_in_trading_days) && st.results_in_trading_days > 0 && st.results_in_trading_days <= c.H) notes.push(`Results are due on ${esc(st.next_results_date)}, inside this period: the price often jumps that day (the model already allows for a bigger move).`);
        if (r.stale_days > 1) notes.push(`The last full update is ${r.stale_days} days old: results may lag the market.`);
        const lines = [{ y: c.paid, label: "you paid", short: "paid", color: "#5C6B68" }, { y: lv.stop, label: "stop", color: "#D1352B" },
                       { y: lv.take, label: "take-profit", short: "take", color: "#0B7A55" }, { y: lv.trail, label: "trailing stop now", short: "trailing", color: "#B26A00", dash: "2,3" }];
        const hist = (P && P.d && P.d.c ? P.d.c.filter((v) => v > 0) : []).slice(-(c.H > 21 ? 250 : el.clientWidth < 560 ? 20 : 40));
        const fan = c.Bm ? svgFan(hist, c.Bm, c.H, S0, lines, ccy, el.clientWidth > 0 && el.clientWidth < 560) : "";

        // the plans, side by side
        const order = ["now", "keep", "stop", "take", "bracket", "trail", "half"];
        const best = (f, pick) => order.filter((p) => p !== "now").reduce((a, b) => (pick(f(plans[b]), f(plans[a])) ? b : a), "keep");
        const hiAvg = best((x) => x.mean, (a, b) => a > b), hiBad = best((x) => x.p5, (a, b) => a > b);
        const means = order.filter((p) => p !== "now").map((p) => plans[p].mean), spread = (Math.max(...means) - Math.min(...means)) / Math.max(plans.now.mean, 1e-9);
        const se = (p) => (Math.sqrt(Math.max(p * (1 - p), 0) / R.n) * 196).toFixed(1);
        const badCol = c.bad && c.bad.r, pastCol = c.past;
        const rows = order.map((p) => {
          const x = plans[p];
          const sold = p === "now" ? "now" : p === "keep" ? "at the end" : `${pct(x.sold, 0)}${x.now > 0.999 ? " (now)" : ""}`;
          const early = p === "keep" ? "–" : `${pct(x.early, 0)}`;
          return `<tr${p === "now" ? ' class="muted"' : ""}><td>${esc(PLAN_NAME[p])}</td><td class="num">${sold}</td><td class="num"><b>${money(x.mean)}</b></td><td class="num">${money(x.median)}</td><td class="num">${money(x.p5)}</td><td class="num" title="± ${se(x.early)} points">${early}</td>
            ${badCol ? `<td class="num">${money(badCol.plans[p].p5)}</td>` : ""}${pastCol ? `<td class="num">${money(pastCol.plans[p].mean)}</td>` : ""}</tr>`;
        }).join("");
        const stretch = c.bad && c.bad.w ? `${dayISO(c.bad.w.t0)} to ${dayISO(c.bad.w.t1)}, ${pct(c.bad.w.ret, 0, true)}` : "";
        const mStretch = s.method === "bad" && c.Bm && c.Bm.stretch ? ` (real days from ${dayISO(c.Bm.stretch.t0)} to ${dayISO(c.Bm.stretch.t1)}: ${pct(c.Bm.stretch.ret, 0, true)})` : "";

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
          const f = (x) => (x ? `sold on ${dayISO(x.t)} at ${pxn(x.price)}` : "not triggered yet");
          const h = c.rp.half ? (c.rp.half.t2 ? `half on ${dayISO(c.rp.half.t)} at ${pxn(c.rp.half.price)}, the rest on ${dayISO(c.rp.half.t2)} at ${pxn(c.rp.half.price2)}` : `half on ${dayISO(c.rp.half.t)} at ${pxn(c.rp.half.price)}; the rest still held`) : "not triggered yet";
          replayHTML = `<h3>What each plan would already have done since you bought</h3>
            <div style="overflow:auto"><table class="small"><tbody>
              <tr><td>Stop-loss (${pxn(c.paid * (1 - s.stop / 100))})</td><td>${f(c.rp.stop)}</td></tr>
              <tr><td>Take-profit (${pxn(c.paid * (1 + s.take / 100))})</td><td>${f(c.rp.take)}</td></tr>
              <tr><td>Stop-loss + take-profit</td><td>${c.rp.bracket ? `${c.rp.bracket.which === "stop" ? "stop" : "take-profit"}: ` + f(c.rp.bracket) : "not triggered yet"}</td></tr>
              <tr><td>Trailing stop (${s.trail}% below the high)</td><td>${f(c.rp.trail)}</td></tr>
              <tr><td>Half at take-profit, rest trailing</td><td>${h}</td></tr>
              <tr><td>Your ${s.limit}% loss limit (${pxn(c.paid * (1 - s.limit / 100))})</td><td>${c.rp.limit ? `broken: closed at ${pxn(c.rp.limit.close)} on ${dayISO(c.rp.limit.t)}` : "never broken at a close"}</td></tr>
              <tr><td>Highest since you bought</td><td>${pxn(c.rp.peak)}${c.rp.peak_day ? " on " + dayISO(c.rp.peak_day) : ""} · lowest ${pxn(c.rp.low)}${c.rp.low_day ? " on " + dayISO(c.rp.low_day) : ""} (${pct(c.rp.low / c.paid - 1, 1, true)} vs what you paid)</td></tr>
            </tbody></table></div>
            <p class="small muted">Real prices from the day after ${esc(s.date)}${c.rp.weekly ? "; before the daily history starts, weekly bars are used, so dates are the week's last day" : ""}. A plan that already sold is shown for learning: today's table assumes you still hold the shares.</p>`;
        }

        // the tax note (US) and the plain reading
        let tax = "";
        if (r.market === "US" && c.buyDay !== null) {
          const b = new Date(c.buyDay * 86400000), lt = Date.UTC(b.getUTCFullYear() + 1, b.getUTCMonth(), b.getUTCDate() + 1);
          tax = `<p class="small"><b>US tax, if you pay it:</b> shares sold on or after ${dayISO(Math.floor(lt / 86400000))} count as held for more than a year (long-term gains, lower rates); sold before that, gains are short-term and taxed like income. Tax is not deducted above; check your own situation.</p>`;
        }
        const k = plans.keep, n0 = plans.now;
        const read = `Selling now gives about <b>${money(n0.mean)} ${esc(ccy)}</b> after costs. Keeping ${c.H === 1 ? "until tomorrow's close" : "for " + esc(PERIOD[c.H])}: <b>${money(k.median)}</b> in the middle case, <b>${money(k.p5)}</b> in a 1-in-20 bad case, and the price ends higher in <b>${pct(R.p_up, 0)}</b> of the futures${Math.abs(R.p_up - 0.5) < 0.06 ? " (close to a coin flip: no one can call the direction over such a short time)" : ""}. ${spread < 0.002 ? `On average the plans end almost the same (within ${pct(spread, 2)} of each other): over such a short time they differ in the bad case and in how often they sell, not in what you should expect.` : `Highest average here: <b>${esc(PLAN_NAME[hiAvg])}</b>.`} Best bad case: <b>${esc(PLAN_NAME[hiBad])}</b>. Plans that sell early cut the bad case and give up some upside; none of them changes where the price goes.`;

        // accuracy: the model's tested record for this stock
        const rc = st.range_check || {};
        const recRows = ["1", "3", "5", "10", "21"].filter((h) => rc[h] && rc[h].ok).map((h) => {
          const x = rc[h], lab = (QUICK.find((z) => z[0] === h) || [h, h + " days"])[1];
          return `<tr><td>${esc(lab)}</td><td class="num">${x.n}</td><td class="num">${pct(x.inside_rate, 0)}</td><td class="num">${pct(x.breach_05_rate, 1)}</td><td>${x.pass ? "✅ as promised" : "⚠️ off"}</td></tr>`;
        }).join("");

        out.innerHTML = `
          <p class="small"><b>Your ${num(c.shares, c.shares % 1 ? 2 : 0)} shares:</b> worth <b>${money(valueNow)} ${esc(ccy)}</b> now (${esc(S0note)}: ${pxn(S0)})${s.paid > 0 ? `; you paid ${money(costNow)}: <span class="${valueNow >= costNow ? "pos" : "neg"}">${pct(S0 / c.paid - 1, 1, true)}</span>` : "; no price paid entered, so it assumes you buy now"}. Selling costs about ${pct(cost, 3)} of the sale${r.market === "HK" ? " (spread, fees and stamp duty)" : " (spread and fees)"}.</p>
          ${notes.length ? `<ul class="small sell-notes">${notes.map((x) => `<li>${x}</li>`).join("")}</ul>` : ""}
          <div class="sim-chart">${fan}</div>
          <p class="small muted">${esc(s.method === "real" ? realName : METHOD[s.method])}${mStretch}: shaded, where the price was in the middle 50% (dark) and 90% (light) of ${R.n.toLocaleString()} futures each day; the line, the middle one. Dashed: your levels.</p>
          <h3>Sell plans compared over ${esc(PERIOD[c.H])}</h3>
          <div style="overflow:auto"><table class="small sell-table"><thead><tr><th>Plan</th><th>Sells</th><th>Average you end with</th><th>Middle</th><th>Bad case (1 in 20)</th><th>Sold too early</th>
            ${badCol ? `<th title="${esc(stretch)}">Bad stretch: bad case</th>` : ""}${pastCol ? `<th>Real past: average</th>` : ""}</tr></thead><tbody>${rows}</tbody></table></div>
          <p class="small">${read}</p>
          <p class="small muted">Money is what you would have after selling (or the value at the end of the period if the plan has not sold), after selling costs, plus dividends while you hold, in ${esc(ccy)}. “Sells”: how often the plan sells within the period. “Sold too early”: the plan sold and the price at the end was higher than its sale price (for “sell now”: how often the price ends higher than now).${badCol ? ` “Bad stretch”: the same plans on real days from ${esc(r.symbol)}'s worst ${c.H > 21 ? "year" : "month"} of the last ${yrs} years (${esc(stretch)}), drawn in random order.` : ""}${pastCol ? ` “Real past”: the plan started on every trading day of the real history (${dayISO(rel.t[0])} to ${dayISO(rel.t[rel.t.length - 1])}), its % levels measured from that day's price, results in today's money.` : ""}</p>
          <h3>If you keep holding</h3>
          <div style="overflow:auto"><table class="small"><thead><tr><th>Period</th><th>Middle</th><th>Bad case (1 in 20)</th><th>Good case (1 in 20)</th><th>Price ends higher</th><th>Ends below what you paid</th><th>Loss bigger than your ${esc(s.limit)}%</th><th>Typical deepest dip</th><th>1-in-20 deepest dip</th></tr></thead><tbody>${holdRows}</tbody></table></div>
          <p class="small muted">Deepest dip: the lowest price on the way (during the day), below today's price.</p>
          ${replayHTML}
          <h3>How accurate is this?</h3>
          <p class="small">No one can know the next price, so no tool can be 100% accurate about it. What can be accurate is the chances: when it says 30%, it should happen about 3 times in 10. Two checks for ${esc(r.symbol)}:</p>
          ${recRows ? `<p class="small"><b>1. The model's own record</b>, tested every night on days it had not seen: how often the price really ended inside the model's 80% range (it should be about 80%) and below its 1-in-20 low (about 5%).</p>
            <div style="overflow:auto"><table class="small"><thead><tr><th>Period</th><th>Test days</th><th>Inside the 80% range</th><th>Below the 1-in-20 low</th><th></th></tr></thead><tbody>${recRows}</tbody></table></div>` : ""}
          ${c.H <= 21 ? `<p class="small"><b>${recRows ? "2" : "1"}. Your levels on ${esc(r.symbol)}'s real past:</b> for each of about the last 250 trading days, rebuild the chance that the stop (−${esc(s.stop)}%) and the take-profit (+${esc(s.take)}%) would be touched within ${esc(PERIOD[c.H])}, using only what the site's models knew that day, then see what really happened. <button data-acc class="primary">Check now</button></p><div class="sell-acc"></div>` : `<p class="small muted">The check of your levels on the real past is for quick trades (up to 1 month).</p>`}
          <details class="small"><summary class="expand">What each plan means, and how it is worked out</summary>
            <ul>
              <li><b>Sell now</b>: for comparison, what you get today after costs.</li>
              <li><b>Keep until the end</b>: hold, then sell at the last close of the period.</li>
              <li><b>Stop-loss</b>: an order to sell if the price falls to ${esc(s.stop)}% below ${s.from === "today" ? "today's price" : "the price you paid"}. It fills at that level when touched during the day, or at the opening price if the price jumps below it overnight (worse than the level).</li>
              <li><b>Take-profit</b>: an order to sell at ${esc(s.take)}% above ${s.from === "today" ? "today's price" : "the price you paid"} (a limit order). If the price opens above it, it fills at the higher opening price.</li>
              <li><b>Stop-loss + take-profit</b>: both orders at once; the first one reached sells (when both are inside one day, the one nearer the opening price is counted first).</li>
              <li><b>Trailing stop</b>: the stop rises with the highest price since you bought and sells if the price falls ${esc(s.trail)}% below that high.</li>
              <li><b>Half at take-profit, rest trailing</b>: sell half at the take-profit level, then keep the other half with the trailing stop.</li>
            </ul>
            <p><b>The futures.</b> ${esc(METHOD.model)}: the same short-term model as this page's forecasts (today's volatility, which rises after big moves, the shape of ${esc(r.symbol)}'s own past daily moves, centred on its forecast; for 3 months to a year the 1-year model). Each day gets an overnight gap with ${pct(share, 0)} of the day's variance, as measured for ${esc(r.symbol)}, and a high and a low drawn from the path between the open and the close. ${esc(realName)}: whole real trading days (gap, high, low and close) of ${esc(r.symbol)}, drawn at random. ${esc(METHOD.bad)}: only the days of its worst ${c.H > 21 ? "year" : "month"} in the history on file.</p>
            ${(() => { const c = fix(5); if (!c) return "";
              const sd = (v) => pct(Math.sqrt(v), 1);
              return `<p><b>Volatility correction (1 day to 1 month).</b> The site's volatility forecast reacts too strongly to recent moves: tested on 250 past days of 1,058 stocks, real moves were smaller than forecast after volatile days and bigger in calm spells. So this tool pulls the forecast part of the way towards ${esc(r.symbol)}'s usual level (fitted on the first half of those days, which made the chances closer to what happened on the second half). Here: a typical move over 1 week of ±${sd(c.vH)} instead of ±${sd(sim.h["5"].var)} in the short-term table above; ${esc(r.symbol)}'s usual daily move over the past year is ±${sd(usual)}.</p>`; })()}
            <p><b>Assumed:</b> selling costs of ${pct(cost, 3)} per sale; dividends of ${pct(q, 1)} a year while you hold (for 1 day to 1 month the site's model already includes them in its expected return); money from a sale earns nothing afterwards; you do not buy back. A simulation assumes the future moves like the past and cannot see news.</p>
            ${tax}
          </details>
          <p class="small muted">Calculated in your browser in ${Math.round(performance.now() - t0)} ms. Your numbers are saved only in this browser. Education, not advice: you decide and place any order yourself.</p>`;
        const acc = out.querySelector("[data-acc]");
        if (acc) acc.onclick = () => runAccuracy(out.querySelector(".sell-acc"), c);
      }, 20);
    }

    function runAccuracy(box, c) {
      box.innerHTML = `<p class="small muted">Checking every past day…</p>`;
      setTimeout(() => {
        if (!sim.oos) { box.innerHTML = `<p class="small muted">This check uses the site's own volatility forecasts for past days, which the nightly update stores from 21 December 2026 for stocks with at least 3 years of prices. It appears for ${esc(r.symbol)} once its data has them.</p>`; return; }
        const a = SC.accuracy(rel, { H: c.H, stop: s.stop / 100, take: s.take / 100, oos: sim.oos, sim, share,
                                     mu: sim.h[String(c.H)] ? sim.h[String(c.H)].mu : 0, m: 200, seed: SIM.hashSeed(r.id + ":acc") });
        if (!a) { box.innerHTML = `<p class="small muted">Not enough tested days for this check yet.</p>`; return; }
        const row = (lab, e) => (e ? `<tr><td>${lab}</td><td class="num">${pct(e.said, 1)}</td><td class="num"><b>${pct(e.happened, 1)}</b></td><td class="num">${(e.brier_base > 0 ? (1 - e.brier / e.brier_base) * 100 : 0).toFixed(0)}</td></tr>` : "");
        const bins = (e) => (e ? e.bins.filter((b) => b.n >= 20).map((b) => `${pct(b.lo, 0)}–${pct(b.hi, 0)}: said ${pct(b.said, 0)}, happened ${pct(b.happened, 0)} (${b.n} days)`).join("; ") : "");
        box.innerHTML = `<div style="overflow:auto"><table class="small"><thead><tr><th>Within ${esc(PERIOD[c.H])}…</th><th>It said (average)</th><th>Really happened</th><th title="How much better than always saying the overall rate (0 = no better; higher is better)">Skill</th></tr></thead><tbody>
            ${row(`the stop (−${esc(s.stop)}%) was touched`, a.stop)}${row(`the take-profit (+${esc(s.take)}%) was touched`, a.take)}${row("the price ended higher", a.up)}</tbody></table></div>
          ${(() => { const w = SITEWIDE[c.H]; if (!w) return "";
            return `<p class="small"><b>For comparison, all 1,058 stocks</b> (each with its own usual levels, June to December 2026): within ${esc(PERIOD[c.H])} the stop was touched ${w.stop[1]}% of the time when the tool said ${w.stop[0]}% on average, the take-profit ${w.take[1]}% (said ${w.take[0]}%), and the price ended higher ${w.up[1]}% (said ${w.up[0]}%). Against each stock's own earlier rate, the Brier skill was ${w.skill.map((x) => (x > 0 ? "+" : "") + x + "%").join(", ")} for these three: ${w.skill.every((x) => x > 0) ? "a small but real edge in timing" : "no reliable edge in timing at this period, so read the average, not the day-to-day change"}. ${c.H > 1 ? ` One stock's year holds only about ${Math.round(250 / c.H)} separate ${c.H === 5 ? "weeks" : c.H === 21 ? "months" : "periods of " + esc(PERIOD[c.H])}, so a single trend can move its own numbers a lot.` : ""}</p>`; })()}
          <p class="small muted">${a.days.toLocaleString()} past days, ${dayISO(a.from)} to ${dayISO(a.to)}, buying at each day's close. For each day the chances are made the way this tool makes them now, from the volatility forecast the site's models made that day before the outcome was known (models fitted only on earlier days), and with ${esc(r.symbol)}'s own daily shocks and overnight gaps. The site's forecast for a whole period is not stored for past days, so it is rebuilt from the next-day forecast, returning to the stock's usual level at its own pace, and corrected the same way as today's numbers (see "how it is worked out"); the small calibration factor the tool also applies is left out, because it was learned from these same days. The periods overlap, so the days are not independent tests. In detail: stop — ${esc(bins(a.stop))}. Take-profit — ${esc(bins(a.take))}. Skill: how much better the chances did than always saying the overall rate (0 = no better); for direction it is near 0, as it is for everyone.</p>`;
      }, 20);
    }

    // ------------------------------------------------------------------ inputs
    const set = (key, v) => { s[key] = v; save(r, s); };
    const amountEl = el.querySelector('[data-k="amount"]'), sharesEl = el.querySelector('[data-k="shares"]');
    const showAmount = () => { amountEl.value = s.shares > 0 ? +(s.shares * S0).toFixed(2) : ""; };
    showAmount();
    const onTab = () => {
      el.querySelectorAll("[data-hz]").forEach((b) => b.classList.toggle("on", b.dataset.hz === s.hz));
      el.querySelectorAll("[data-m]").forEach((b) => b.classList.toggle("on", b.dataset.m === s.method));
    };
    el.querySelectorAll("input[data-k], select[data-k]").forEach((inp) => {
      inp.onchange = () => {
        const k = inp.dataset.k, v = inp.value;
        if (k === "amount") { const a = +v; set("shares", a > 0 ? +(a / S0).toFixed(4) : 0); sharesEl.value = s.shares; }
        else if (k === "shares") { set("shares", Math.max(0, +v || 0)); showAmount(); }
        else if (k === "paid") set("paid", +v > 0 ? +v : null);
        else if (k === "date") set("date", v || "");
        else if (k === "from") set("from", v === "today" ? "today" : "paid");
        else if (k === "n") { set("n", +v || 10000); cache.clear(); }
        else if (["stop", "take", "trail", "limit"].includes(k)) { const x = Math.max(0, +v || 0); set(k, k === "take" || k === "limit" ? x : Math.min(x, 95)); if (k !== "limit") set("auto", false); }
        draw();
      };
    });
    el.querySelectorAll("[data-hz]").forEach((b) => b.onclick = () => {
      const long = +b.dataset.hz > 21, mode = long ? "long" : "quick";
      if (mode !== s.mode && s.auto) { Object.assign(s, autoLevels(mode)); ["stop", "take", "trail"].forEach((k) => { el.querySelector(`[data-k="${k}"]`).value = s[k]; }); }
      s.mode = mode; set("hz", b.dataset.hz); onTab(); draw();
    });
    el.querySelectorAll("[data-m]").forEach((b) => b.onclick = () => { s.method = b.dataset.m; onTab(); draw(); });
    el.querySelector("[data-run]").onclick = async () => { await latestPrice(true); showAmount(); runCounter++; cache.clear(); draw(); };
    el.querySelector("[data-reset]").onclick = () => { try { localStorage.removeItem(KEY(r)); } catch (e) { /* ignore */ } render(el, r); };
    // the reader's trading costs (Short-term outlook / simulator): results follow them
    const onFees = (e) => { if (!document.body.contains(el)) { document.removeEventListener("fees:change", onFees); return; } if (!e.detail || e.detail.market === r.market) { cache.clear(); draw(); } };
    if (el._onFees) document.removeEventListener("fees:change", el._onFees);   // a re-render replaces the old listener
    el._onFees = onFees; document.addEventListener("fees:change", onFees);
    onTab();
    draw();
  }

  window.SELLUI = { render };
})();
