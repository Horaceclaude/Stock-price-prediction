/* Price simulator on every stock page: thousands of possible price paths for the next day, 3 days, week, month or
   year, drawn in the browser with the same models as the site's forecasts (site/simcore.js, tested against the
   engine). Shows the paths and their percentile bands, the spread of end prices, the chance of reaching a target or a
   stop price (at the end, and at any moment along the way), and what it means for an amount invested, after costs.
   Inputs come from the nightly run (short_term.sim in the stock's file); nothing is sent anywhere. */
(function () {
  "use strict";
  const L = window.L;      // both wordings of every text (site/lang.js)
  const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const isNum = (x) => typeof x === "number" && isFinite(x);
  const pct = (x, d = 1, sign = false) => window.METRICS.pct(x, d, sign);      // the site's one rule for percentages (site/metrics.js)
  const num = (x, d = 2) => (isNum(x) ? x.toLocaleString(undefined, { minimumFractionDigits: d, maximumFractionDigits: d }) : "–");
  const HZ = [["1", "1 day", 1], ["3", "3 days", 3], ["5", "1 week", 5], ["21", "1 month", 21], ["year", "1 year", 252]];
  let runCounter = 0;

  function horizonVar(sim, key) { return key === "year" ? (sim.year || {}).var : ((sim.h || {})[key] || {}).var; }

  async function recentCloses(r) {
    try {
      const x = await fetch("data/prices/" + r.id.replace(":", "_") + ".json", { cache: "no-cache" });
      if (!x.ok) return [];
      const p = await x.json();
      return (p.d || {}).c || [];
    } catch (e) { return []; }
  }

  // width: the room on the page, so that the letters keep their size on a phone. start: the name of the starting price
  const room = (width) => Math.round(Math.max(280, Math.min(720, width || 720)));
  function svgPaths(hist, res, band, paths, S0, up, down, ccy, days, pxs, width, start) {
    pxs = pxs || ((x) => num(x));
    const W = room(width), H = W < 560 ? 250 : 300, Lm = 54, Rr = 12, T = 12, B = 30;
    const histN = Math.max(hist.length, 1), total = histN + days;
    const v = band.values.map((arr) => Array.from(arr, (m) => m * S0));     // bands are multiples of the starting price
    if (!hist.length) hist = [S0];
    const allVals = [...hist, ...v[0], ...v[v.length - 1], up || S0, down || S0].filter(isNum);
    let lo = Math.min(...allVals), hi = Math.max(...allVals);
    const padv = (hi - lo) * 0.06 || S0 * 0.02; lo -= padv; hi += padv;
    const x = (i) => Lm + (i / Math.max(total - 1, 1)) * (W - Lm - Rr);
    const y = (v) => T + (1 - (v - lo) / (hi - lo)) * (H - T - B);
    const nowX = x(histN - 1);
    const line = (vals, off) => vals.map((v, i) => `${i ? "L" : "M"}${x(off + i).toFixed(1)},${y(v).toFixed(1)}`).join("");
    const fut = (arr) => [S0, ...arr];
    const area = (a, b) => `${line(fut(a), histN - 1)}L${[...fut(b)].reverse().map((v, i) => `${x(histN - 1 + fut(b).length - 1 - i).toFixed(1)},${y(v).toFixed(1)}`).join("L")}Z`;
    const ticks = 5, tv = Array.from({ length: ticks }, (_, k) => lo + (hi - lo) * (k + 0.5) / ticks);
    const clip = "simclip" + Math.round(S0 * 1000) % 100000;
    // the two names under the chart never print over each other: the left one moves aside when only a few days follow
    const end = `+${days} trading day${days === 1 ? "" : "s"}`, name = start || "last close", free = W - Rr - end.length * 6.2 - 10, aside = nowX + name.length * 3.1 > free;
    return `<svg viewBox="0 0 ${W} ${H}" class="sim-svg" role="img"${L.attr("aria-label", "Simulated price paths with percentile bands", "Many possible price paths, with shaded areas for where most of them went")}>
      <defs><clipPath id="${clip}"><rect x="${Lm}" y="${T}" width="${W - Lm - Rr}" height="${H - T - B}"/></clipPath></defs>
      ${tv.map((t) => `<line x1="${Lm}" x2="${W - Rr}" y1="${y(t)}" y2="${y(t)}" stroke="var(--grid)"/><text x="${Lm - 6}" y="${y(t) + 4}" text-anchor="end" font-size="11" fill="var(--text-secondary)">${pxs(t)}</text>`).join("")}
      <line x1="${nowX}" x2="${nowX}" y1="${T}" y2="${H - B}" stroke="var(--ref-line)" stroke-dasharray="3,3"/>
      <text x="${aside ? free : nowX}" y="${H - 10}" text-anchor="${aside ? "end" : "middle"}" font-size="11" fill="var(--text-secondary)">${name}</text>
      <text x="${x(total - 1)}" y="${H - 10}" text-anchor="end" font-size="11" fill="var(--text-secondary)">${end}</text>
      ${histN > 1 ? `<path d="${line(hist, 0)}" fill="none" stroke="var(--line)" stroke-width="1.6"/>` : ""}
      <g clip-path="url(#${clip})">
      <path d="${area(v[0], v[4])}" fill="var(--band-out)" stroke="none"/>
      <path d="${area(v[1], v[3])}" fill="rgba(14,124,107,0.22)" stroke="none"/>
      ${paths.map((p) => `<path d="${line(fut(Array.from(p).map((m) => m * S0)), histN - 1)}" fill="none" stroke="rgba(47,102,144,0.28)" stroke-width="0.8"/>`).join("")}
      <path d="${line(fut(Array.from(v[2])), histN - 1)}" fill="none" stroke="var(--mid-line)" stroke-width="2"/></g>
      ${up ? `<line x1="${nowX}" x2="${W - Rr}" y1="${y(up)}" y2="${y(up)}" stroke="var(--up)" stroke-dasharray="6,4" stroke-width="1.5"/><text x="${W - Rr - 4}" y="${y(up) - 4}" text-anchor="end" font-size="11" fill="var(--good-text)">target ${pxs(up)}</text>` : ""}
      ${down ? `<line x1="${nowX}" x2="${W - Rr}" y1="${y(down)}" y2="${y(down)}" stroke="var(--down)" stroke-dasharray="6,4" stroke-width="1.5"/><text x="${W - Rr - 4}" y="${y(down) + 13}" text-anchor="end" font-size="11" fill="var(--bad-text)">stop ${pxs(down)}</text>` : ""}
    </svg>`;
  }

  function svgHist(ends, S0, up, down, pxs, width, start) {
    pxs = pxs || ((x) => num(x));
    const W = room(width), H = 186, Lm = W < 560 ? 6 : 54, Rr = 12, T = 28, B = 26, bins = 40;
    const s = Float64Array.from(ends).sort();
    const lo = s[Math.floor(s.length * 0.005)], hi = s[Math.ceil(s.length * 0.995) - 1];
    const w = (hi - lo) / bins || 1, cnt = new Array(bins).fill(0);
    let outside = 0;
    for (const v of ends) { if (v < lo || v > hi) { outside++; continue; } cnt[Math.min(bins - 1, Math.floor((v - lo) / w))]++; }
    const mx = Math.max(...cnt);
    const x = (v) => Lm + ((v - lo) / (hi - lo)) * (W - Lm - Rr);
    const bw = (W - Lm - Rr) / bins;
    const marks = [[S0, start || "last close", "var(--line)"], [up, "target", "var(--good-text)"], [down, "stop", "var(--bad-text)"]].filter(([v]) => isNum(v) && v > lo && v < hi);
    return `<svg viewBox="0 0 ${W} ${H}" class="sim-svg" role="img"${L.attr("aria-label", "Histogram of simulated end prices", "How often each end price came out")}>
      ${cnt.map((c, k) => { const mid = lo + (k + 0.5) * w; const col = up && mid >= up ? "rgba(14,159,110,0.55)" : down && mid <= down ? "rgba(209,53,43,0.55)" : "rgba(47,102,144,0.45)";
        const hgt = (c / mx) * (H - T - B); return `<rect x="${(Lm + k * bw + 0.5).toFixed(1)}" y="${(H - B - hgt).toFixed(1)}" width="${(bw - 1).toFixed(1)}" height="${hgt.toFixed(1)}" fill="${col}"/>`; }).join("")}
      ${marks.map(([v, l, c]) => { const hw = l.length * 3.1; return `<line x1="${x(v)}" x2="${x(v)}" y1="${T}" y2="${H - B}" stroke="${c}" stroke-dasharray="4,3"/><text x="${Math.min(W - hw - 2, Math.max(hw + 2, x(v)))}" y="${v === S0 ? 11 : 24}" text-anchor="middle" font-size="11" fill="${c}">${l}</text>`; }).join("")}
      <text x="${Lm}" y="${H - 8}" font-size="11" fill="var(--text-secondary)">${pxs(lo)}</text><text x="${W - Rr}" y="${H - 8}" text-anchor="end" font-size="11" fill="var(--text-secondary)">${pxs(hi)}</text>
    </svg>${outside ? L.p(`The most extreme ${(100 * outside / ends.length).toFixed(1)}% of paths are outside the axis range.`, `The most extreme ${(100 * outside / ends.length).toFixed(1)}% of the futures don't fit on this picture.`, "small muted") : ""}`;
  }

  // the simulator's starting volatility (total, as a yearly rate): this period's forecast, the 1-year forecast the
  // summaries quote, or the stock's own swings beyond the market (site/metrics.js, one source for every card)
  function defaultVol(r, key, basis) {
    const M = window.METRICS;
    if (basis === "year") return M.volYear(r);
    if (basis === "own") return M.volOwn(r);
    return M.volFor(r, key);
  }

  async function render(el, r) {
    if (!el) return;
    const sim = (r.short_term || {}).sim;
    if (!sim || !window.SIMCORE || !sim.h) { el.innerHTML = ""; return; }
    const ccy = r.currency || "", M = window.METRICS, FE = window.FEES, SI = window.SIMPLE;
    let from = SI.lastClose(r), S0 = from.price;      // the price in the page's header, or the last official close
    // costs from the reader's settings (shared with the Short-term outlook): whole board lots, minimum commission
    const fees = () => (FE ? FE.get(r) : null);
    const tradeVal = () => (FE ? FE.tradeValue(r, fees()) : 10000);
    const costNow = () => (FE ? FE.roundTrip(r, fees(), tradeVal()).pct : ((r.short_term || {}).round_trip_cost || 0));
    const P = (x) => M.price(r, x);
    const avail = HZ.filter(([k]) => (k === "year" ? sim.year && isNum(sim.year.var) : sim.h[k]));
    if (!avail.length) { el.innerHTML = ""; return; }
    const state = { hz: avail.find(([k]) => k === "5") ? "5" : avail[0][0], n: 5000, up: null, down: null, vol: null, basis: "period", typed: {} };      // typed: which boxes hold the reader's own number
    const daysOf = (key) => HZ.find((x) => x[0] === key)[2];
    // total volatility (all price moves) for the period, as a yearly rate: the same figure as the Short-term outlook's
    // typical move for that period, and for a year the same as the summary's (one source: site/metrics.js)
    const modelVol = (key) => defaultVol(r, key, "period") || Math.sqrt((horizonVar(sim, key) || 0) * 252 / daysOf(key));
    const basisVol = (b, key) => (b === "period" ? modelVol(key) : defaultVol(r, key, b));
    // a target one typical move up and a stop one typical move down, on prices the market can trade at
    const defaults = (key) => { const sd = Math.sqrt(horizonVar(sim, key) || 0); return { up: M.roundToStep(r, S0 * Math.exp(sd), +1), down: M.roundToStep(r, S0 * Math.exp(-sd), -1) }; };
    Object.assign(state, defaults(state.hz));
    const sy = esc(r.symbol), reg = sim.year && sim.year.regimes;
    el.innerHTML = `<div class="card sim"><h2>🎲 ${L("Price simulator (Monte Carlo)", "Price simulator")}</h2>
      ${L.p(`Monte Carlo simulation of ${sy}'s price with the models behind this page's forecasts: its conditional volatility, which rises after large moves, and the empirical distribution of its own daily returns${reg ? "; for the 1-year horizon also calm and stressed volatility regimes and price jumps" : ""}. Set the horizon, a target and a stop to see the probability of each event.`,
        `Thousands of possible paths for ${sy}'s price, drawn with the same models as this page's forecasts. They use how much this one moves (more after big moves) and the pattern of its own past daily moves${reg ? "; for 1 year also calm and stressed times and sudden jumps" : ""}. Change the period, a target price and a stop price, then see how often each one happens.`, "small")}
      <div class="sim-bar small">
        <span class="seg">${avail.map(([k, l]) => `<button data-hz="${k}" class="${k === state.hz ? "on" : ""}">${l}</button>`).join("")}</span>
        <label>${L("Paths", "Futures to try")} <select data-n>${[1000, 5000, 20000].map((v) => `<option value="${v}" ${v === state.n ? "selected" : ""}>${v.toLocaleString()}</option>`).join("")}</select></label>
        <label>${L("Target price", "Target (a price you hope for)")} <input data-up type="number" step="${M.step(r)}" value="${state.up}"></label>
        <label>${L("Stop price", "Stop (a price to get out at)")} <input data-down type="number" step="${M.step(r)}" value="${state.down}"></label>
        <label${L.attr("title", "Total volatility: the annualized standard deviation of all returns, market-wide and stock-specific. Change it to simulate a calmer or more volatile market.", "Total volatility: how much the price swings, counting every move (the market's and its own), as a yearly rate. Change it to see what a calmer or wilder market would do.")}>${L("Total volatility", "How much it swings (total volatility)")} <input data-vol type="number" min="1" max="400" step="1" value="${(100 * modelVol(state.hz)).toFixed(0)}">${L("% annualized", "% a year")}</label>
        <label${L.attr("title", "Volatility estimate used as the starting value", "Which volatility number to start from")}>${L("source", "taken from")} <select data-basis>
          ${L.opt("period", "forecast for this horizon", "this period's forecast")}
          ${L.opt("year", "1-year forecast (as in Key conclusions)", "the 1-year forecast (as in the short answer at the top)")}
          ${isNum(M.volOwn(r)) ? L.opt("own", "idiosyncratic volatility only, excluding the market (for comparison)", "only its own swings, without the market's (for comparison)") : ""}</select></label>
        <button data-run class="primary">${L("Re-run", "Run again")}</button>
        <button data-suggest class="linkish" hidden>${L("Use the suggested target and stop", "Use the suggested prices")}</button>
      </div>
      <p class="small muted sim-volnote"></p>
      <details class="small"><summary>${L("Transaction costs (shared with the Short-term outlook)", "Trading costs (the same ones as in the Short-term outlook)")}</summary>${FE ? FE.controls(r) : ""}</details>
      <div class="sim-out"><p class="small muted">${L("Simulating…", "Working it out…")}</p></div></div>`;
    const out = el.querySelector(".sim-out"), volNote = el.querySelector(".sim-volnote"), box = { up: el.querySelector("[data-up]"), down: el.querySelector("[data-down]"), vol: el.querySelector("[data-vol]") };
    const hist = await recentCloses(r);
    // the suggested target and stop follow the price and the period; a number the reader typed is left alone
    function suggest() {
      const d = defaults(state.hz);
      ["up", "down"].forEach((k) => { if (!state.typed[k]) { state[k] = d[k]; box[k].value = d[k]; SI.note(box[k], null); } });
      hints();
    }
    // accepted, but worth a word: a target the price has passed already, a stop above the price
    function hints() {
      const nw = from.live ? ["current price", "price now"] : ["last close", "last closing price"];
      const say = (k) => (k === "up" ? state.up && state.up <= S0 ? [`Not above the ${nw[0]} (${P(S0)}): it counts as reached at once.`, `This is not higher than the ${nw[1]} (${P(S0)}), so it counts as reached at once.`] : null
        : state.down && state.down >= S0 ? [`Not below the ${nw[0]} (${P(S0)}): it counts as reached at once.`, `This is not lower than the ${nw[1]} (${P(S0)}), so it counts as reached at once.`] : null);
      ["up", "down"].forEach((k) => { if (!box[k].hasAttribute("aria-invalid")) SI.note(box[k], say(k)); });
      const own = state.typed.up || state.typed.down, link = el.querySelector("[data-suggest]");
      link.hidden = !own;
    }
    async function latest(fresh) { from = await SI.priceNow(r, fresh); S0 = from.price; }
    await latest(false);
    // what the stock actually did over the last month, as a yearly rate, to put the forecasts in context
    const lastMonth = (() => {
      const c = hist.slice(-22), x = [];
      for (let i = 1; i < c.length; i++) if (c[i] > 0 && c[i - 1] > 0) x.push(Math.log(c[i] / c[i - 1]));
      if (x.length < 15) return null;
      const m = x.reduce((a, b) => a + b, 0) / x.length;
      return Math.sqrt(x.reduce((a, b) => a + (b - m) ** 2, 0) / (x.length - 1) * 252);
    })();
    function showVolNote() {
      const key = state.hz, v = modelVol(key), y = M.volYear(r), own = M.volOwn(r);
      const used = isNum(state.vol) ? state.vol : v;
      const p0 = (x) => (isNum(x) ? (100 * x).toFixed(0) + "%" : "–");
      // a volatility the reader chose (the 1-year figure, the stock's own swings, or typed in) instead of the forecast
      if (isNum(state.vol) && key !== "year") {
        const what = state.basis === "year" ? ["the 1-year forecast (as in Key conclusions)", "the 1-year forecast (the number in the short answer at the top)"]
          : state.basis === "own" ? ["idiosyncratic volatility only (for comparison: market-driven moves are excluded)", "only its own swings beyond the market's (for comparison: it leaves out the moves that come from the market)"] : ["the value you entered", "the number you typed"];
        const T = (k) => `<b>${p0(used)} ${k ? "a year" : "annualized"}</b>`;
        volNote.innerHTML = L(`Using ${T(0)}: ${what[0]}. The total volatility forecast for ${esc(M.volPeriod(key))} is ${p0(v)}${isNum(lastMonth) ? `; realized volatility over the last month was ${p0(lastMonth)}` : ""}.`,
          `Using ${T(1)}: ${what[1]}. The forecast of its total swings for ${esc(M.volPeriod(key))} is ${p0(v)}${isNum(lastMonth) ? `; over the last month it really moved at a rate of ${p0(lastMonth)} a year` : ""}.`);
        return;
      }
      const gapNow = isNum(y) && isNum(v) && Math.abs(y - v) > 0.03;
      volNote.innerHTML = key === "year"
        ? L(`Using <b>${p0(used)} annualized</b>, total volatility (all price moves): the same 1-year forecast as in Key conclusions and the bear/base/bull scenarios.${isNum(own) ? ` Of this, the idiosyncratic component (independent of the market) is about ${p0(own)}.` : ""}`,
            `Using <b>${p0(used)} a year</b>, its total swings (all price moves): the same 1-year forecast as in the short answer at the top and in the bad/middle/good cases.${isNum(own) ? ` Its own swings, apart from the market's, are about ${p0(own)}.` : ""}`)
        : L(`Using <b>${p0(used)} annualized</b>, the total volatility (all price moves) forecast for ${esc(M.volPeriod(key))}${isNum(lastMonth) ? `; realized volatility over the last month was ${p0(lastMonth)}` : ""}. The <b>${p0(y)}</b> in Key conclusions is the 1-year forecast, which assumes mean reversion towards the long-run level${gapNow ? ` (${y > v ? "above the current level: recent weeks have been calmer" : "below the current level: recent weeks have been more volatile"})` : ""}.`,
            `Using <b>${p0(used)} a year</b>, the forecast of its total swings (all price moves) for ${esc(M.volPeriod(key))}${isNum(lastMonth) ? `; over the last month it really moved at a rate of ${p0(lastMonth)} a year` : ""}. The <b>${p0(y)}</b> in the short answer at the top is the 1-year forecast, which expects the swings to drift back to their usual level over time${gapNow ? ` (${y > v ? "higher than now: recent weeks have been calmer" : "lower than now: recent weeks have been wilder"})` : ""}.`);
    }

    function run(newSeed) {
      if (newSeed) runCounter++;
      out.innerHTML = `<p class="small muted">${L(`Simulating ${state.n.toLocaleString()} paths…`, `Trying ${state.n.toLocaleString()} possible futures…`)}</p>`;
      setTimeout(() => {
        const t0 = performance.now();
        const key = state.hz, days = HZ.find((x) => x[0] === key)[2];
        const n = key === "year" ? Math.min(state.n, 10000) : state.n;
        const seed = window.SIMCORE.hashSeed(`${r.id}:${key}:${runCounter}`);
        // a volatility typed by the user replaces the model's spread for this period (the model's average stays)
        const vUse = isNum(state.vol) && state.vol > 0 ? state.vol * state.vol * days / 252 : null;
        const simUse = vUse === null || key === "year" ? sim : { ...sim, h: { ...sim.h, [key]: { ...sim.h[key], var: vUse } } };
        const yearUse = vUse === null || key !== "year" ? sim.year : { ...sim.year, var: vUse };
        let res;
        try { res = key === "year" ? window.SIMCORE.simulateYear(yearUse, n, seed) : window.SIMCORE.simulateShort(simUse, +key, n, seed); }
        catch (e) { out.innerHTML = `<p class="small muted">${L("Not available for this horizon.", "Not available for this period.")}</p>`; return; }
        const upM = isNum(state.up) && state.up > 0 ? state.up / S0 : null, dnM = isNum(state.down) && state.down > 0 ? state.down / S0 : null;
        const cost = costNow(), A = tradeVal();
        const o = window.SIMCORE.outcomes(res, { up: upM, down: dnM, seed, cost });
        showVolNote();
        const band = window.SIMCORE.bands(res);
        const paths = window.SIMCORE.samplePaths(res, 40);
        const ends = window.SIMCORE.tamed(res.levels.subarray((res.h - 1) * res.n)).map((v) => S0 * Math.exp(v));
        const histTail = hist.slice(-(key === "year" ? 250 : out.clientWidth < 560 ? { 1: 8, 3: 15, 5: 20, 21: 60 }[key] : key === "21" ? 120 : 60)), nw = from.live ? ["current price", "price now"] : ["last close", "last closing price"], start = from.live ? "now" : "last close";
        if (from.live) histTail.push(S0);
        // average result: the model's own expected return (as in the short-term table and the 1-year forecast)
        const yv = (sim.year || {}).var;
        const expGross = key === "year" ? Math.exp(res.mu - res.q + 0.5 * res.variance) - 1 : Math.exp(res.mu + 0.5 * (isNum(yv) ? yv * days / 252 : res.variance)) - 1;
        const q = o.quantiles;
        // the "expected move" options platforms show: one standard deviation of the period's return, either side of the starting price
        const sdH = Math.sqrt(res.variance), endRaw = res.levels.subarray((res.h - 1) * res.n);
        let inside = 0;
        for (let i = 0; i < endRaw.length; i++) if (Math.abs(endRaw[i]) <= sdH) inside++;
        const se = (p) => (isNum(p) ? "±" + (Math.sqrt(p * (1 - p) / n) * 196).toFixed(1) : "");
        const row = (label, p, extra = "") => `<tr><td>${label}</td><td class="num"><b>${pct(p, 1)}</b></td><td class="num muted">${se(p)}</td><td class="small muted">${extra}</td></tr>`;
        const mv = `${P(S0 * Math.exp(-sdH))} to ${P(S0 * Math.exp(sdH))} ${esc(ccy)} (${pct(Math.exp(-sdH) - 1, 1, true)} / ${pct(Math.exp(sdH) - 1, 1, true)})`, ins = pct(inside / endRaw.length, 0), per = esc(HZ.find((x) => x[0] === key)[1]);
        const vSet = (100 * state.vol).toFixed(0), vF = (100 * modelVol(key)).toFixed(0), ms = Math.round(performance.now() - t0);
        const deal = A > 0 ? `${esc(ccy)} ${num(A, 0)}` : "", tr = window.WORDS ? window.WORDS.tr(sim.method || "simulation") : [sim.method || "simulation", sim.method || "simulation"];
        out.innerHTML = `
          <div class="sim-chart">${svgPaths(histTail, res, band, paths, S0, state.up, state.down, ccy, days, P, out.clientWidth, start)}</div>
          ${L.p(`Starting price: <b>${P(S0)} ${esc(ccy)}</b> (${esc(from.when[0])}).`, `The futures start from <b>${P(S0)} ${esc(ccy)}</b> (${esc(from.when[1])}).`, "small")}
          ${L.p(`Shaded bands: central 50% (dark) and 90% (light) of paths per day; green line: the median path; thin lines: 40 of the ${n.toLocaleString()} paths.`, `The shaded areas show where the price was in the middle 50% (dark) and 90% (light) of the futures each day; the green line is the one in the middle; the thin lines are 40 of the ${n.toLocaleString()} futures.`, "small muted")}
          ${L.p(`<b>Expected move</b> over ${per} (one standard deviation, as displayed on options platforms): ${mv}; ${ins} of the paths ended inside it${isNum(state.vol) ? `, using your volatility setting (${vSet}% annualized; this horizon's forecast is ${vF}%)` : ""}.`,
            `<b>Typical move</b> over ${per} (also called "one standard deviation", or the "expected move" on options platforms): from ${mv}; ${ins} of the futures ended inside it${isNum(state.vol) ? `, with the swings you chose (${vSet}% a year; the forecast for this period is ${vF}%)` : ""}.`, "small")}
          <div class="grid g2">
            <div><h3>${L("Event probabilities", "Chances")}</h3><div style="overflow:auto"><table class="small"><thead><tr><th>${L("Event", "What happens")}</th><th>${L("Probability", "Chance")}</th><th>${L("95% sampling error", "Margin (19 times in 20)")}</th><th></th></tr></thead><tbody>
              ${row(L(`End price above the ${nw[0]}`, `Ends higher than the ${nw[1]}`), o.p_up)}
              ${row(L("Positive return after costs", "You end with a gain after costs"), o.p_gain_after_costs, L(`round-trip cost ${pct(cost, 2)}${deal ? ` for ${deal}` : ""}`, `costs ${pct(cost, 2)} to buy and sell ${deal}`))}
              ${upM ? row(L(`End price at or above the target (${P(state.up)})`, `Ends at or above the target (${P(state.up)})`), o.p_end_above) : ""}
              ${upM ? row(L("Target touched at any time", "Touches the target at any moment"), o.p_touch_up, L("including intraday", "including during the day")) : ""}
              ${dnM ? row(L(`End price at or below the stop (${P(state.down)})`, `Ends at or below the stop (${P(state.down)})`), o.p_end_below) : ""}
              ${dnM ? row(L("Stop touched at any time", "Touches the stop at any moment"), o.p_touch_down, L("a stop order would trigger", "an order to sell at the stop would sell here")) : ""}
              ${upM && dnM && upM > dnM ? row(L("End price between the stop and the target", "Ends between the stop and the target"), o.p_end_between) : ""}
              ${upM && dnM ? row(L("Target reached before the stop", "Reaches the target before the stop"), o.p_up_first) : ""}
              ${upM && dnM ? row(L("Stop reached before the target", "Reaches the stop before the target"), o.p_down_first) : ""}
            </tbody></table></div>
            ${L.p("Sampling error (percentage points): the range that contains 95% of re-runs; it narrows as the number of paths increases.", "Margin: how far the chance could move (in % points), 19 times out of 20, if you ran it again; trying more futures makes it smaller.", "small muted")}</div>
            <div><h3>${L("End-price distribution", "Prices")} <span class="pill pill-price">${L("Price return only", "Price only")}</span></h3><div style="overflow:auto"><table class="small"><thead><tr><th>${L("Percentile", "Case")}</th><th>${L("End price", "Price")}</th><th>${L(from.live ? "vs current" : "vs last close", from.live ? "vs now" : "vs last close")}</th><th>${L(`P&amp;L on ${num(A, 0)} ${esc(ccy)}, net of costs`, `Gain or loss on ${num(A, 0)} ${esc(ccy)}, after costs`)}</th></tr></thead><tbody>
              ${[["5th", "1 in 20 worst", q[0.05]], ["25th", "1 in 4 worst", q[0.25]], ["50th (median)", "Middle", q[0.5]], ["75th", "1 in 4 best", q[0.75]], ["95th", "1 in 20 best", q[0.95]]].map(([a, b, m]) =>
                `<tr><td>${L(a, b)}</td><td class="num">${P(S0 * m)}</td><td class="num ${m >= 1 ? "pos" : "neg"}">${pct(m - 1, 1, true)}</td><td class="num">${num(A * (m - 1 - cost), 0)}</td></tr>`).join("")}
              <tr><td>${L("Mean (model's expected return)", "Average (the model's)")}</td><td class="num">${P(S0 * (1 + expGross))}</td><td class="num">${pct(expGross, 2, true)}</td><td class="num">${num(A * (expGross - cost), 0)}</td></tr>
            </tbody></table></div>
            ${L.p(`Median maximum decline below the ${nw[0]} along the path: <b>${pct(o.median_worst_drop, 1)}</b> (worst 1 in 20 paths: ${pct(o.worst_drop_1_in_20, 1)}), on a closing basis.`, `Typical deepest fall below the ${nw[1]} on the way: <b>${pct(o.median_worst_drop, 1)}</b> (in a bad case, 1 future in 20: ${pct(o.worst_drop_1_in_20, 1)}), looking at each day's closing price.`, "small")}</div>
          </div>
          <h3>${L("Histogram of end prices", "Where the price ended")}</h3>${svgHist(ends, S0, state.up, state.down, P, out.clientWidth, start)}
          ${L.p(`Computed in your browser in ${ms} ms with the nightly model parameters for ${sy} (${esc(tr[0])}${key === "year" ? "; the 1-year forecast's own method" : ""}). Paths are random draws: “Re-run” shows the sampling variation. A simulation is not a promise: it assumes that future returns resemble the recent past, and it cannot anticipate news.`,
            `Worked out in your browser in ${ms} ms (thousandths of a second) with the nightly model's settings for ${sy} (method: ${esc(tr[1])}${key === "year" ? "; the 1-year forecast's own method" : ""}). The paths are drawn at random: "Run again" shows how much the numbers move by chance. A simulation is not a promise: it assumes the future moves like the recent past, and it cannot see news coming.`, "small muted")}`;
      }, 20);
    }
    el.querySelectorAll("[data-hz]").forEach((b) => b.onclick = () => {
      state.hz = b.dataset.hz; el.querySelectorAll("[data-hz]").forEach((x) => x.classList.toggle("on", x === b));
      suggest();
      if (state.typed.vol) state.vol = Math.abs(state.typed.vol - modelVol(state.hz)) > 0.005 ? state.typed.vol : null; else setBasis(state.basis);
      run(false);
    });
    function setBasis(b) {
      state.basis = b; state.typed.vol = null; SI.note(box.vol, null);
      const v = basisVol(b, state.hz), m = modelVol(state.hz);
      state.vol = b === "period" || !isNum(v) ? null : (Math.abs(v - m) > 0.0005 ? v : null);
      el.querySelector("[data-vol]").value = (100 * (isNum(state.vol) ? state.vol : m)).toFixed(0);
    }
    el.querySelector("[data-basis]").onchange = (e) => { setBasis(e.target.value); run(false); };
    el.querySelector("[data-n]").onchange = (e) => { state.n = +e.target.value; run(false); };
    if (FE) FE.bind(el, r, () => run(false));
    // a price or a volatility outside sensible limits stays in its box with a message, and the picture stays as it was
    ["up", "down"].forEach((k) => { box[k].onchange = () => {
      const q = SI.field(box[k], { above: 0, max: 1e7, empty: null, keep: state[k] ? P(state[k]) : ["none", "none"] });
      if (!q.ok) return;
      state[k] = q.v; state.typed[k] = true; hints(); run(false);
    }; });
    box.vol.onchange = () => {
      const m = modelVol(state.hz), q = SI.field(box.vol, { min: 1, max: 400, empty: null, unit: "%", keep: `${(100 * (isNum(state.vol) ? state.vol : m)).toFixed(0)}%` });
      if (!q.ok) return;
      if (q.v === null) { setBasis(state.basis); run(false); return; }      // an empty box: back to the forecast
      const v = q.v / 100; state.typed.vol = v; state.vol = Math.abs(v - m) > 0.005 ? v : null; run(false);
    };
    el.querySelector("[data-suggest]").onclick = () => { state.typed.up = state.typed.down = false; suggest(); run(false); };
    el.querySelector("[data-run]").onclick = async () => { await latest(true); suggest(); run(true); };
    SI.onWidth(el, () => run(false));
    suggest(); run(false);
  }

  window.SIMUI = { render, defaultVol, svgPaths };
})();
