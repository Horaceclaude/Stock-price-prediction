/* Price simulator on every stock page: thousands of possible price paths for the next day, 3 days, week, month or
   year, drawn in the browser with the same models as the site's forecasts (site/simcore.js, tested against the
   engine). Shows the paths and their percentile bands, the spread of end prices, the chance of reaching a target or a
   stop price (at the end, and at any moment along the way), and what it means for an amount invested, after costs.
   Inputs come from the nightly run (short_term.sim in the stock's file); nothing is sent anywhere. */
(function () {
  "use strict";
  const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const isNum = (x) => typeof x === "number" && isFinite(x);
  const pct = (x, d = 1, sign = false) => (isNum(x) ? (sign && x > 0 ? "+" : "") + (x * 100).toFixed(d) + "%" : "–");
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

  function svgPaths(hist, res, band, paths, S0, up, down, ccy, days) {
    const W = 720, H = 300, L = 54, Rr = 12, T = 12, B = 30;
    const histN = Math.max(hist.length, 1), total = histN + days;
    const v = band.values.map((arr) => Array.from(arr, (m) => m * S0));     // bands are multiples of today's price
    if (!hist.length) hist = [S0];
    const allVals = [...hist, ...v[0], ...v[v.length - 1], up || S0, down || S0].filter(isNum);
    let lo = Math.min(...allVals), hi = Math.max(...allVals);
    const padv = (hi - lo) * 0.06 || S0 * 0.02; lo -= padv; hi += padv;
    const x = (i) => L + (i / Math.max(total - 1, 1)) * (W - L - Rr);
    const y = (v) => T + (1 - (v - lo) / (hi - lo)) * (H - T - B);
    const nowX = x(histN - 1);
    const line = (vals, off) => vals.map((v, i) => `${i ? "L" : "M"}${x(off + i).toFixed(1)},${y(v).toFixed(1)}`).join("");
    const fut = (arr) => [S0, ...arr];
    const area = (a, b) => `${line(fut(a), histN - 1)}L${[...fut(b)].reverse().map((v, i) => `${x(histN - 1 + fut(b).length - 1 - i).toFixed(1)},${y(v).toFixed(1)}`).join("L")}Z`;
    const ticks = 5, tv = Array.from({ length: ticks }, (_, k) => lo + (hi - lo) * (k + 0.5) / ticks);
    const clip = "simclip" + Math.round(S0 * 1000) % 100000;
    return `<svg viewBox="0 0 ${W} ${H}" class="sim-svg" role="img" aria-label="Simulated price paths with percentile bands">
      <defs><clipPath id="${clip}"><rect x="${L}" y="${T}" width="${W - L - Rr}" height="${H - T - B}"/></clipPath></defs>
      ${tv.map((t) => `<line x1="${L}" x2="${W - Rr}" y1="${y(t)}" y2="${y(t)}" stroke="#EEF1F5"/><text x="${L - 6}" y="${y(t) + 4}" text-anchor="end" font-size="11" fill="#5C6B68">${num(t, t >= 100 ? 0 : 2)}</text>`).join("")}
      <line x1="${nowX}" x2="${nowX}" y1="${T}" y2="${H - B}" stroke="#B0B8B6" stroke-dasharray="3,3"/>
      <text x="${nowX}" y="${H - 10}" text-anchor="middle" font-size="11" fill="#5C6B68">today</text>
      <text x="${x(total - 1)}" y="${H - 10}" text-anchor="end" font-size="11" fill="#5C6B68">+${esc(days)} trading day${days === 1 ? "" : "s"}</text>
      ${histN > 1 ? `<path d="${line(hist, 0)}" fill="none" stroke="#1B2A2F" stroke-width="1.6"/>` : ""}
      <g clip-path="url(#${clip})">
      <path d="${area(v[0], v[4])}" fill="rgba(14,124,107,0.12)" stroke="none"/>
      <path d="${area(v[1], v[3])}" fill="rgba(14,124,107,0.22)" stroke="none"/>
      ${paths.map((p) => `<path d="${line(fut(Array.from(p).map((m) => m * S0)), histN - 1)}" fill="none" stroke="rgba(47,102,144,0.28)" stroke-width="0.8"/>`).join("")}
      <path d="${line(fut(Array.from(v[2])), histN - 1)}" fill="none" stroke="#0E7C6B" stroke-width="2"/></g>
      ${up ? `<line x1="${nowX}" x2="${W - Rr}" y1="${y(up)}" y2="${y(up)}" stroke="#0E9F6E" stroke-dasharray="6,4" stroke-width="1.5"/><text x="${W - Rr - 4}" y="${y(up) - 4}" text-anchor="end" font-size="11" fill="#0B7A55">target ${num(up)}</text>` : ""}
      ${down ? `<line x1="${nowX}" x2="${W - Rr}" y1="${y(down)}" y2="${y(down)}" stroke="#D1352B" stroke-dasharray="6,4" stroke-width="1.5"/><text x="${W - Rr - 4}" y="${y(down) + 13}" text-anchor="end" font-size="11" fill="#A8291F">stop ${num(down)}</text>` : ""}
    </svg>`;
  }

  function svgHist(ends, S0, up, down) {
    const W = 720, H = 170, L = 54, Rr = 12, T = 10, B = 26, bins = 40;
    const s = Float64Array.from(ends).sort();
    const lo = s[Math.floor(s.length * 0.005)], hi = s[Math.ceil(s.length * 0.995) - 1];
    const w = (hi - lo) / bins || 1, cnt = new Array(bins).fill(0);
    let outside = 0;
    for (const v of ends) { if (v < lo || v > hi) { outside++; continue; } cnt[Math.min(bins - 1, Math.floor((v - lo) / w))]++; }
    const mx = Math.max(...cnt);
    const x = (v) => L + ((v - lo) / (hi - lo)) * (W - L - Rr);
    const bw = (W - L - Rr) / bins;
    const marks = [[S0, "today", "#1B2A2F"], [up, "target", "#0E9F6E"], [down, "stop", "#D1352B"]].filter(([v]) => isNum(v) && v > lo && v < hi);
    return `<svg viewBox="0 0 ${W} ${H}" class="sim-svg" role="img" aria-label="How often each end price came out">
      ${cnt.map((c, k) => { const mid = lo + (k + 0.5) * w; const col = up && mid >= up ? "rgba(14,159,110,0.55)" : down && mid <= down ? "rgba(209,53,43,0.55)" : "rgba(47,102,144,0.45)";
        const hgt = (c / mx) * (H - T - B); return `<rect x="${(L + k * bw + 0.5).toFixed(1)}" y="${(H - B - hgt).toFixed(1)}" width="${(bw - 1).toFixed(1)}" height="${hgt.toFixed(1)}" fill="${col}"/>`; }).join("")}
      ${marks.map(([v, l, c]) => `<line x1="${x(v)}" x2="${x(v)}" y1="${T}" y2="${H - B}" stroke="${c}" stroke-dasharray="4,3"/><text x="${x(v)}" y="${T + 10}" text-anchor="middle" font-size="11" fill="${c}">${l}</text>`).join("")}
      <text x="${L}" y="${H - 8}" font-size="11" fill="#5C6B68">${num(lo)}</text><text x="${W - Rr}" y="${H - 8}" text-anchor="end" font-size="11" fill="#5C6B68">${num(hi)}</text>
      <text x="${(L + W - Rr) / 2}" y="${H - 8}" text-anchor="middle" font-size="11" fill="#5C6B68">${outside ? `the most extreme ${(100 * outside / ends.length).toFixed(1)}% of paths are off the scale` : ""}</text>
    </svg>`;
  }

  async function render(el, r) {
    if (!el) return;
    const sim = (r.short_term || {}).sim;
    if (!sim || !window.SIMCORE || !sim.h) { el.innerHTML = ""; return; }
    const S0 = r.price, ccy = r.currency || "", cost = (r.short_term || {}).round_trip_cost || 0;
    const avail = HZ.filter(([k]) => (k === "year" ? sim.year && isNum(sim.year.var) : sim.h[k]));
    if (!avail.length) { el.innerHTML = ""; return; }
    const state = { hz: avail.find(([k]) => k === "5") ? "5" : avail[0][0], n: 5000, amount: 10000, up: null, down: null, vol: null };
    const daysOf = (key) => HZ.find((x) => x[0] === key)[2];
    const modelVol = (key) => Math.sqrt((horizonVar(sim, key) || 0) * 252 / daysOf(key));   // a year, as a share
    const defaults = (key) => { const sd = Math.sqrt(horizonVar(sim, key) || 0); return { up: +(S0 * Math.exp(sd)).toPrecision(4), down: +(S0 * Math.exp(-sd)).toPrecision(4) }; };
    Object.assign(state, defaults(state.hz));
    el.innerHTML = `<div class="card sim"><h2>🎲 Price simulator</h2>
      <p class="small">Thousands of possible paths for ${esc(r.symbol)}'s price, drawn with the same models as this page's forecasts: its own volatility, which rises after big moves, and the shape of its own past daily moves${sim.year && sim.year.regimes ? "; for a year also calm and stressed periods and sudden jumps" : ""}. Change the period, a target and a stop, then see how often each happens.</p>
      <div class="sim-bar small">
        <span class="seg">${avail.map(([k, l]) => `<button data-hz="${k}" class="${k === state.hz ? "on" : ""}">${l}</button>`).join("")}</span>
        <label>Paths <select data-n>${[1000, 5000, 20000].map((v) => `<option value="${v}" ${v === state.n ? "selected" : ""}>${v.toLocaleString()}</option>`).join("")}</select></label>
        <label>Invest <input data-amt type="number" min="0" step="100" value="${state.amount}"> ${esc(ccy)}</label>
        <label>Target <input data-up type="number" step="any" value="${state.up}"></label>
        <label>Stop <input data-down type="number" step="any" value="${state.down}"></label>
        <label title="The model's volatility for this period, as a yearly figure. Change it to see what a calmer or wilder market would do.">Volatility <input data-vol type="number" min="1" max="400" step="1" value="${(100 * modelVol(state.hz)).toFixed(0)}">% a year</label>
        <button data-run class="primary">Run again</button>
      </div>
      <div class="sim-out"><p class="small muted">Simulating…</p></div></div>`;
    const out = el.querySelector(".sim-out");
    const hist = await recentCloses(r);

    function run(newSeed) {
      if (newSeed) runCounter++;
      out.innerHTML = `<p class="small muted">Simulating ${state.n.toLocaleString()} paths…</p>`;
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
        catch (e) { out.innerHTML = `<p class="small muted">Not available for this period.</p>`; return; }
        const upM = isNum(state.up) && state.up > 0 ? state.up / S0 : null, dnM = isNum(state.down) && state.down > 0 ? state.down / S0 : null;
        const o = window.SIMCORE.outcomes(res, { up: upM, down: dnM, seed, cost });
        const band = window.SIMCORE.bands(res);
        const paths = window.SIMCORE.samplePaths(res, 40);
        const ends = window.SIMCORE.tamed(res.levels.subarray((res.h - 1) * res.n)).map((v) => S0 * Math.exp(v));
        const histTail = hist.slice(-(key === "year" ? 250 : key === "21" ? 120 : 60));
        // average result: the model's own expected return (as in the short-term table and the 1-year forecast)
        const yv = (sim.year || {}).var;
        const expGross = key === "year" ? Math.exp(res.mu - res.q + 0.5 * res.variance) - 1 : Math.exp(res.mu + 0.5 * (isNum(yv) ? yv * days / 252 : res.variance)) - 1;
        const q = o.quantiles, A = state.amount;
        // the "expected move" options platforms show: one standard deviation of the period's return, either side of today
        const sdH = Math.sqrt(res.variance), endRaw = res.levels.subarray((res.h - 1) * res.n);
        let inside = 0;
        for (let i = 0; i < endRaw.length; i++) if (Math.abs(endRaw[i]) <= sdH) inside++;
        const se = (p) => (isNum(p) ? "±" + (Math.sqrt(p * (1 - p) / n) * 196).toFixed(1) : "");
        const row = (label, p, extra = "") => `<tr><td>${label}</td><td class="num"><b>${pct(p, 1)}</b></td><td class="num muted">${se(p)}</td><td class="small muted">${extra}</td></tr>`;
        out.innerHTML = `
          <div class="sim-chart">${svgPaths(histTail, res, band, paths, S0, state.up, state.down, ccy, days)}</div>
          <p class="small muted">Shaded: where the price was in the middle 50% (dark) and 90% (light) of the paths each day; green line: the middle path; thin lines: 40 of the ${n.toLocaleString()} paths.</p>
          <p class="small"><b>Typical move</b> over ${esc(HZ.find((x) => x[0] === key)[1])} (one standard deviation, what options platforms call the “expected move”): ${num(S0 * Math.exp(-sdH))} to ${num(S0 * Math.exp(sdH))} ${esc(ccy)} (${pct(Math.exp(-sdH) - 1, 1, true)} / ${pct(Math.exp(sdH) - 1, 1, true)}); ${pct(inside / endRaw.length, 0)} of the paths ended inside it${isNum(state.vol) ? `, with the volatility you set (${(100 * state.vol).toFixed(0)}% a year; the model's is ${(100 * modelVol(key)).toFixed(0)}%)` : ""}.</p>
          <div class="grid g2">
            <div><h3>Chances</h3><div style="overflow:auto"><table class="small"><thead><tr><th>What happens</th><th>Chance</th><th>Margin</th><th></th></tr></thead><tbody>
              ${row("Price ends higher than today", o.p_up)}
              ${row(`You end with a gain after costs`, o.p_gain_after_costs, `costs ${pct(cost, 2)} to buy and sell`)}
              ${upM ? row(`Ends at or above the target (${num(state.up)})`, o.p_end_above) : ""}
              ${upM ? row(`Touches the target at any moment`, o.p_touch_up, "including during the day") : ""}
              ${dnM ? row(`Ends at or below the stop (${num(state.down)})`, o.p_end_below) : ""}
              ${dnM ? row(`Touches the stop at any moment`, o.p_touch_down, "a stop order would sell here") : ""}
              ${upM && dnM && upM > dnM ? row("Ends between the stop and the target", o.p_end_between) : ""}
              ${upM && dnM ? row("Reaches the target before the stop", o.p_up_first) : ""}
              ${upM && dnM ? row("Reaches the stop before the target", o.p_down_first) : ""}
            </tbody></table></div>
            <p class="small muted">Margin (percentage points): how far the chance would move, 19 times out of 20, if you ran it again; more paths give a smaller margin.</p></div>
            <div><h3>Prices</h3><div style="overflow:auto"><table class="small"><thead><tr><th>Case</th><th>Price</th><th>vs today</th><th>On ${num(A, 0)} ${esc(ccy)}, after costs</th></tr></thead><tbody>
              ${[["1 in 20 worst", q[0.05]], ["1 in 4 worst", q[0.25]], ["Middle", q[0.5]], ["1 in 4 best", q[0.75]], ["1 in 20 best", q[0.95]]].map(([l, m]) =>
                `<tr><td>${l}</td><td class="num">${num(S0 * m)}</td><td class="num ${m >= 1 ? "pos" : "neg"}">${pct(m - 1, 1, true)}</td><td class="num">${num(A * (m - 1 - cost), 0)}</td></tr>`).join("")}
              <tr><td>Average (the model's)</td><td class="num">${num(S0 * (1 + expGross))}</td><td class="num">${pct(expGross, 2, true)}</td><td class="num">${num(A * (expGross - cost), 0)}</td></tr>
            </tbody></table></div>
            <p class="small">Typical worst drop along the way: <b>${pct(o.median_worst_drop, 1)}</b> (1 in 20 paths: ${pct(o.worst_drop_1_in_20, 1)}), measured at each day's close.</p></div>
          </div>
          <h3>Where the price ended</h3>${svgHist(ends, S0, state.up, state.down)}
          <p class="small muted">Computed in your browser in ${Math.round(performance.now() - t0)} ms with the nightly model's settings for ${esc(r.symbol)} (${esc(sim.method || "simulation")}${key === "year" ? "; the 1-year forecast's own method" : ""}). The paths are random draws: “Run again” shows how much the numbers move by chance. A simulation is not a promise: it assumes the future moves like the recent past, and it cannot see news.</p>`;
      }, 20);
    }
    el.querySelectorAll("[data-hz]").forEach((b) => b.onclick = () => {
      state.hz = b.dataset.hz; el.querySelectorAll("[data-hz]").forEach((x) => x.classList.toggle("on", x === b));
      Object.assign(state, defaults(state.hz)); el.querySelector("[data-up]").value = state.up; el.querySelector("[data-down]").value = state.down;
      state.vol = null; el.querySelector("[data-vol]").value = (100 * modelVol(state.hz)).toFixed(0); run(false);
    });
    el.querySelector("[data-n]").onchange = (e) => { state.n = +e.target.value; run(false); };
    el.querySelector("[data-amt]").onchange = (e) => { state.amount = Math.max(0, +e.target.value || 0); run(false); };
    el.querySelector("[data-up]").onchange = (e) => { state.up = +e.target.value || null; run(false); };
    el.querySelector("[data-down]").onchange = (e) => { state.down = +e.target.value || null; run(false); };
    el.querySelector("[data-vol]").onchange = (e) => {
      const v = +e.target.value / 100, m = modelVol(state.hz);
      state.vol = isNum(v) && v > 0 && Math.abs(v - m) > 0.005 ? v : null; run(false);
    };
    el.querySelector("[data-run]").onclick = () => run(true);
    run(false);
  }

  window.SIMUI = { render };
})();
