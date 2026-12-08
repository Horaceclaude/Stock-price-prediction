/* Short-term outlook card (stock pages) and the "Invest my money" page. */
(function () {
  "use strict";
  const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const isNum = (x) => typeof x === "number" && isFinite(x);
  const pct = (x, d = 1, sign = false) => isNum(x) ? (sign && x > 0 ? "+" : "") + (x * 100).toFixed(d) + "%" : "–";
  const money = (x, c, d) => {
    if (!isNum(x)) return "–";
    const dd = d === undefined ? (Math.abs(x) < 1000 ? 2 : 0) : d;
    return (x < 0 ? "-" : "") + c + " " + Math.abs(x).toLocaleString(undefined, { minimumFractionDigits: dd, maximumFractionDigits: dd });
  };
  const cls = (x) => isNum(x) ? (x > 0 ? "pos" : x < 0 ? "neg" : "") : "";
  const T = (k, l) => window.PLAIN.term(k, l);
  const HORIZON_ORDER = ["1", "3", "5", "21", "252"];
  const HORIZON_NAME = { "1": "Next trading day", "3": "3 trading days", "5": "1 week", "21": "1 month", "252": "1 year" };

  // ------------------------------------------------------------------ stock page: short-term card
  // money results for a budget fully spent on this one stock (whole shares / board lots), per horizon
  function budgetRows(r, budget) {
    const st = r.short_term, fc = r.forecast, lot = Math.max(r.board_lot || 1, 1), lotValue = r.price * lot;
    const lots = Math.floor(budget / lotValue), inv = lots * lotValue, left = budget - inv;
    return { lots, shares: lots * lot, invested: inv, lotValue, rows: HORIZON_ORDER.map((h) => {
      let net, lo, hi, pg, bad, cash;
      if (h === "252") {
        const cost = fc.round_trip_cost || st.round_trip_cost, q = fc.price_quantiles, dy = fc.dividend_yield || 0;
        net = fc.expected_total_return - cost; lo = q["0.1"] / r.price - 1 + dy - cost; hi = q["0.9"] / r.price - 1 + dy - cost;
        pg = fc.prob_net_gain; bad = fc.var_95 + cost; cash = fc.risk_free;
      } else {
        const x = st.horizons[h];
        net = x.expected_net; lo = x.net_return_quantiles["0.1"]; hi = x.net_return_quantiles["0.9"]; pg = x.prob_net_gain; bad = x.var_95; cash = x.cash_return;
      }
      return { h, label: HORIZON_NAME[h], exp: inv * net + left * cash, lo: inv * lo + left * cash, hi: inv * hi + left * cash, pg: inv > 0 ? pg : null, bad: inv * bad,
               results: h !== "252" && st.horizons[h] && st.horizons[h].includes_results };
    }) };
  }

  function shortTermCard(r) {
    const st = r.short_term;
    if (!st || !st.horizons) {
      return `<div class="card"><h2>Short-term outlook</h2><p class="muted">The 1-day, 3-day, 1-week and 1-month analysis appears after the next nightly update.</p></div>`;
    }
    const c = r.currency, fc = r.forecast, amt = r.market === "HK" ? 10000 : 1000;
    const rows = HORIZON_ORDER.map((h) => {
      if (h === "252") {
        const q = fc.price_quantiles, cost = fc.round_trip_cost || st.round_trip_cost;
        return { h, label: "1 year", net: fc.expected_total_return - cost, pg: isNum(fc.prob_net_gain) ? fc.prob_net_gain : null,
                 lo: q["0.1"], hi: q["0.9"], loss: fc.var_95 + cost, weight: null };
      }
      const x = st.horizons[h];
      return { h, label: x.label, net: x.expected_net, pg: x.prob_net_gain, lo: x.price_quantiles["0.1"], hi: x.price_quantiles["0.9"], loss: x.var_95, weight: x.model_weight, sigma: x.sigma, gross: x.expected_gross };
    });
    const d1 = st.horizons["1"];
    const ratio = d1 && d1.expected_gross > 0 ? Math.round(d1.sigma / d1.expected_gross) : null;
    return `<div class="card"><h2>Short-term outlook <span class="muted small">after ${T("trading_cost", "trading costs")}</span></h2>
      <p class="small"><b>In plain words:</b> over the next trading day the price typically moves about <b>±${pct(d1.sigma, 1)}</b>.
        The model's expected gain for that day is <b>${pct(d1.expected_gross, 3, true)}</b>${ratio ? `, about <b>1/${ratio}</b> of the typical move` : ""},
        while buying and selling once costs about <b>${pct(st.round_trip_cost, 2)}</b>. So one-day moves are mostly luck. The longer you hold, the more the
        expected return outweighs the random noise and the trading cost.</p>
      <div style="overflow:auto"><table class="small">
        <thead><tr><th>Holding period</th><th class="num">Expected return after costs</th><th class="num">On ${money(amt, c, 0)}</th>
          <th class="num">Chance of a gain after costs</th><th class="num">80% likely price range</th><th class="num">1-in-20 loss</th></tr></thead>
        <tbody>${rows.map((x) => `<tr><td>${esc(x.label)}</td><td class="num ${cls(x.net)}">${pct(x.net, 2, true)}</td>
          <td class="num ${cls(x.net)}">${money(amt * x.net, c)}</td><td class="num">${pct(x.pg, 0)}</td>
          <td class="num">${money(x.lo, c)} – ${money(x.hi, c)}</td><td class="num">${pct(x.loss, 1)}</td></tr>`).join("")}</tbody>
      </table></div>
      ${st.next_results_date ? `<p class="small">📅 Next results expected around <b>${esc(st.next_results_date)}</b>${isNum(st.results_day_variance_ratio) ? `; on past results days this stock moved about <b>${Math.sqrt(st.results_day_variance_ratio).toFixed(1)}×</b> as much as on a normal 2-day stretch` : ""}. Holding periods that include it carry that extra risk.</p>` : ""}
      ${rangeCheck(st)}
      <h3>If you spend your budget on this stock</h3>
      <div class="controls"><label>Your budget (${esc(c)})<input id="st-budget" type="number" min="0" step="${r.market === "HK" ? 10000 : 1000}" value="${r.market === "HK" ? 100000 : 10000}"></label></div>
      <div id="st-budget-out"></div>
      <p class="small muted">Trading cost assumed: ${pct(st.round_trip_cost, 2)} per round trip (estimated spread ${pct(st.spread, 2)} + fees ${pct(2 * st.fees_per_side, 3)}${r.market === "HK" ? ", including 0.1% stamp duty each way" : ""}).
        Short-term volatility comes from GJR-GARCH, GARCH and HAR forecasts (Eq 20, 21, 48); the short-term expected return blends the required return with the weekly model, weighted by its tested accuracy (Eq 31).</p>
    </div>`;
  }

  function rangeCheck(st) {
    const rc = st.range_check || {}, d = rc["1"], w = rc["5"];
    if (!d || !d.ok) return "";
    const line = (x, lab) => x && x.ok ? `${lab}: the price ended inside the "80% likely" range <b>${pct(x.inside_rate, 0)}</b> of the time (${x.n} tests; ${x.pass ? "consistent with 80%" : "not consistent with 80%"})` : "";
    return `<p class="small">Accuracy check over the last 2 years. ${[line(d, "Next-day ranges"), line(w, "1-week ranges")].filter(Boolean).join("; ")}.</p>`;
  }

  function wireBudget(r) {
    const inp = document.getElementById("st-budget"), out = document.getElementById("st-budget-out");
    if (!inp || !out) return;
    const c = r.currency;
    const draw = () => {
      const b = parseFloat(inp.value) || 0, x = budgetRows(r, b);
      out.innerHTML = x.shares === 0 ? `<p class="small flag">${money(b, c, 0)} is not enough for one ${r.board_lot > 1 ? "board lot (" + r.board_lot + " shares)" : "share"}, which costs ${money(x.lotValue, c, 0)}.</p>` : `
        <p class="small">You would buy <b>${x.shares.toLocaleString()} shares</b>${r.board_lot > 1 ? ` (${x.lots} board lots)` : ""} for <b>${money(x.invested, c, 0)}</b>${b - x.invested > 0.5 ? `; ${money(b - x.invested, c, 0)} is left over (earning cash interest)` : ""}.</p>
        <div style="overflow:auto"><table class="small"><thead><tr><th>If you sell after</th><th class="num">Expected gain / loss</th><th class="num">8 in 10 chance between</th><th class="num">Chance of a gain</th><th class="num">Bad case (1 in 20)</th></tr></thead>
        <tbody>${x.rows.map((y) => `<tr><td>${esc(y.label)}${y.results ? " 📅" : ""}</td><td class="num ${cls(y.exp)}"><b>${money(y.exp, c, 0)}</b></td>
          <td class="num">${money(y.lo, c, 0)} to ${money(y.hi, c, 0)}</td><td class="num">${pct(y.pg, 0)}</td><td class="num neg">-${money(y.bad, c, 0).replace("-", "")}</td></tr>`).join("")}</tbody></table></div>
        <p class="small muted">All amounts after trading costs (buying now and selling at the end). 📅 = a results announcement is expected within that period.</p>`;
    };
    inp.oninput = draw;
    draw();
  }

  // ------------------------------------------------------------------ invest page
  const state = { market: "US", amount: { US: 10000, HK: 100000 }, horizon: "252", profile: "balanced", mustBuy: true, data: {} };

  async function load(m) {
    if (state.data[m] === undefined) {
      try { const r = await fetch("data/portfolios/" + m + ".json", { cache: "no-cache" }); state.data[m] = r.ok ? await r.json() : null; }
      catch (e) { state.data[m] = null; }
    }
    return state.data[m];
  }

  async function investPage(app) {
    const d = await load(state.market);
    const cur = state.market === "US" ? "USD" : "HKD";
    const opts = (o, v) => Object.entries(o).map(([k, l]) => `<option value="${k}" ${k === v ? "selected" : ""}>${esc(l)}</option>`).join("");
    app.innerHTML = `
      <div class="card plain"><h2>Invest my money</h2>
        <p>Tell the site how much you want to invest. It suggests which stocks to buy and how much of each, spread across different kinds of business, and shows what you might gain or lose.
        US stocks are bought in US dollars and Hong Kong stocks in Hong Kong dollars.</p>
        <div class="controls">
          <label>Market<select id="iv-m">${opts({ US: "United States (USD)", HK: "Hong Kong (HKD)" }, state.market)}</select></label>
          <label>Amount to invest (${cur})<input id="iv-a" type="number" min="0" step="1000" value="${state.amount[state.market]}"></label>
          <label>How long will you hold?<select id="iv-h">${opts(HORIZON_NAME, state.horizon)}</select></label>
          <label>${T("risk_profile", "Risk profile")}<select id="iv-p">${opts({ conservative: "Conservative", balanced: "Balanced", aggressive: "Aggressive" }, state.profile)}</select></label>
          <label style="flex-direction:row;align-items:center;gap:8px"><input id="iv-must" type="checkbox" ${state.mustBuy ? "checked" : ""}> I must invest the whole budget</label>
        </div></div>
      <div id="iv-out"></div>`;
    const rerender = () => render(d, cur);
    app.querySelector("#iv-m").onchange = (e) => { state.market = e.target.value; investPage(app); };
    app.querySelector("#iv-a").oninput = (e) => { state.amount[state.market] = parseFloat(e.target.value) || 0; rerender(); };
    app.querySelector("#iv-h").onchange = (e) => { state.horizon = e.target.value; rerender(); };
    app.querySelector("#iv-p").onchange = (e) => { state.profile = e.target.value; rerender(); };
    app.querySelector("#iv-must").onchange = (e) => { state.mustBuy = e.target.checked; rerender(); };
    rerender();
  }

  // ---- maths for the portfolio you can actually buy (after rounding to whole shares / board lots)
  function mulberry32(a) { return function () { a |= 0; a = a + 0x6D2B79F5 | 0; let t = Math.imul(a ^ a >>> 15, 1 | a); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; }; }
  function cholesky(M) {
    const n = M.length, L = M.map(() => new Array(n).fill(0));
    for (let i = 0; i < n; i++) for (let j = 0; j <= i; j++) {
      let sum = M[i][j];
      for (let k = 0; k < j; k++) sum -= L[i][k] * L[j][k];
      L[i][j] = i === j ? Math.sqrt(Math.max(sum, 1e-12)) : sum / L[j][j];
    }
    return L;
  }
  // Eq 70 in the browser: correlated Student-t (5 d.o.f.) simulation of the held positions + cash
  function simulate(hold, corr, cashRet, A, n = 6000) {
    const k = hold.length, rnd = mulberry32(12345);
    const gauss = () => { let u = 0; while (u === 0) u = rnd(); return Math.sqrt(-2 * Math.log(u)) * Math.cos(2 * Math.PI * rnd()); };
    const L = k ? cholesky(hold.map((a) => hold.map((b) => (corr[a.i] || [])[b.i] ?? (a.i === b.i ? 1 : 0)))) : [];
    const cash = A - hold.reduce((t, x) => t + x.amount, 0);
    const out = new Float64Array(n);
    for (let s = 0; s < n; s++) {
      const z = Array.from({ length: k }, gauss);
      let chi = 0; for (let j = 0; j < 5; j++) { const g = gauss(); chi += g * g; }
      const scale = Math.sqrt(3 / chi);   // unit-variance t with 5 degrees of freedom
      let pnl = cash * cashRet;
      for (let i = 0; i < k; i++) {
        let e = 0; for (let j = 0; j <= i; j++) e += L[i][j] * z[j];
        pnl += hold[i].amount * (hold[i].expected_gross + hold[i].sigma * e * scale - hold[i].cost);
      }
      out[s] = pnl / A;
    }
    const srt = Array.from(out).sort((a, b) => a - b), q = (p) => srt[Math.min(n - 1, Math.floor(p * n))];
    const mean = srt.reduce((t, v) => t + v, 0) / n;
    const tail = (p) => -srt.slice(0, Math.max(1, Math.floor(p * n))).reduce((t, v) => t + v, 0) / Math.max(1, Math.floor(p * n));
    return { expected: mean, prob_gain: srt.filter((v) => v > 0).length / n, var_95: -q(0.05), es_99: tail(0.01),
      quantiles: { "0.01": q(0.01), "0.05": q(0.05), "0.1": q(0.1), "0.5": q(0.5), "0.9": q(0.9), "0.95": q(0.95) } };
  }
  function riskShares(hold, corr) {
    const k = hold.length, v = hold.map((x) => x.amount * x.sigma);
    const Sv = v.map((_, i) => v.reduce((t, vj, j) => t + ((corr[hold[i].i] || [])[hold[j].i] ?? (i === j ? 1 : 0)) * vj, 0));
    const tot = v.reduce((t, vi, i) => t + vi * Sv[i], 0);
    const sh = v.map((vi, i) => tot > 0 ? vi * Sv[i] / tot : 0);
    const pos = sh.filter((x) => x > 0);
    return { shares: sh, enb: pos.length ? 1 / pos.reduce((t, x) => t + x * x, 0) : 0 };
  }
  // round each suggested amount to the NEAREST whole lot, but never above the per-stock or sector limit
  function executable(P, A, fill) {
    let budget = A;
    const secAmt = {};
    const rows = P.positions.map((x, i) => {
      const lot = x.lot || 1, lotValue = x.price * lot;
      let lots = Math.round((x.weight * A) / lotValue);
      const secCap = (P.sector_cap || 1) * A, sec = x.sector === "Mixed / unclear" ? "u:" + x.id : x.sector;
      while (lots > 0 && (lots * lotValue > P.max_weight * A * 1.0001 || lots * lotValue > budget || (secAmt[sec] || 0) + lots * lotValue > secCap * 1.0001)) lots--;
      const amount = lots * lotValue;
      budget -= amount;
      secAmt[sec] = (secAmt[sec] || 0) + amount;
      return Object.assign({}, x, { i, lots, shares: lots * lot, amount, lotValue, needFull: lotValue / Math.min(x.weight, P.max_weight) });
    });
    if (fill) {
      // must buy: spend what is left one lot at a time, each time on the lot that is best for the SAME
      // objective the optimiser uses (Eq 68): expected return after costs minus (1 / 2f) x portfolio variance.
      // Adding to a position that is already large or moves with the others costs more variance, so the
      // money spreads out instead of piling into one stock.
      const lam = 1 / ({ conservative: 0.25, balanced: 0.5, aggressive: 0.75 }[state.profile] || 0.5);
      const k = rows.length, R = P.corr || [];
      const corr = (i, j) => ((R[rows[i].i] || [])[rows[j].i] ?? (i === j ? 1 : 0));
      const a = rows.map((x) => x.amount / A);
      const Sa = rows.map((_, i) => rows.reduce((t, y, j) => t + corr(i, j) * rows[i].sigma * y.sigma * a[j], 0));
      for (let guard = 0; guard < 5000; guard++) {
        const left = A - rows.reduce((t, x) => t + x.amount, 0);
        let best = -1;
        // tiers: stay within the normal per-stock limit if any lot fits, then 2x, then 3x, then anything
        for (const tier of [P.max_weight, 2 * P.max_weight, 3 * P.max_weight, Infinity]) {
          let bestGain = -Infinity;
          for (let c = 0; c < k; c++) {
            if (rows[c].lotValue > left || (rows[c].amount + rows[c].lotValue) / A > tier + 1e-9) continue;
            const d = rows[c].lotValue / A;
            const gain = d * (rows[c].expected_gross - rows[c].cost) - 0.5 * lam * (2 * d * Sa[c] + d * d * rows[c].sigma * rows[c].sigma);
            if (gain > bestGain) { bestGain = gain; best = c; }
          }
          if (best >= 0) break;
        }
        if (best < 0) break;
        const d = rows[best].lotValue / A, x = rows[best];
        x.lots += 1; x.shares = x.lots * (x.lot || 1); x.amount = x.lots * x.lotValue; a[best] += d;
        for (let i = 0; i < k; i++) Sa[i] += corr(i, best) * rows[i].sigma * rows[best].sigma * d;
      }
    }
    return rows;
  }
  function horizonTable(d, A, cur) {
    // gain / loss in money for every holding period, each with its own fully invested portfolio
    const rows = ["1", "3", "5", "21", "252"].map((h) => {
      const P = d.horizons[h] && d.horizons[h].profiles[state.profile] && d.horizons[h].profiles[state.profile].forced;
      if (!P || !P.positions || !P.positions.length) return `<tr><td>${HORIZON_NAME[h]}</td><td colspan="4" class="muted">not available</td></tr>`;
      const ex = executable(P, A, true), hold = ex.filter((x) => x.shares > 0);
      const s = simulate(hold, P.corr || [], d.horizons[h].cash_return, A, 3000);
      return `<tr class="${h === state.horizon ? "plain" : ""}"><td>${HORIZON_NAME[h]}</td><td class="num ${cls(s.expected)}"><b>${money(A * s.expected, cur, 0)}</b></td>
        <td class="num">${money(A * s.quantiles["0.1"], cur, 0)} to ${money(A * s.quantiles["0.9"], cur, 0)}</td><td class="num">${pct(s.prob_gain, 0)}</td><td class="num neg">${money(-A * s.var_95, cur, 0)}</td></tr>`;
    }).join("");
    return `<div class="card"><h2>If you must invest ${money(A, cur, 0)}: gain or loss by holding period</h2>
      <div style="overflow:auto"><table class="small"><thead><tr><th>Hold for</th><th class="num">Expected gain / loss</th><th class="num">8 in 10 chance between</th><th class="num">Chance of a gain</th><th class="num">Bad case (1 in 20)</th></tr></thead><tbody>${rows}</tbody></table></div>
      <p class="small muted">After trading costs (buy now, sell at the end), for the best fully invested mix at each holding period (${esc(state.profile)} profile). Short holding periods usually show an expected loss: the trading cost is larger than the expected gain.</p></div>`;
  }

  function render(d, cur) {
    const out = document.getElementById("iv-out");
    if (!d) { out.innerHTML = `<div class="card"><p class="muted">Portfolio suggestions appear after the next nightly update.</p></div>`; return; }
    const H = d.horizons[state.horizon], P0 = H && H.profiles[state.profile];
    const P = P0 && state.mustBuy && P0.forced && P0.forced.positions && P0.forced.positions.length ? P0.forced : P0;
    const A = state.amount[state.market];
    if (!P) { out.innerHTML = `<div class="card"><p class="muted">No suggestion available for this choice.</p></div>`; return; }
    const short = state.horizon !== "252";
    if (!P.positions.length) {
      out.innerHTML = `<div class="card plain"><h2>Suggestion: keep it in cash</h2><p>${esc(P.note || "")}</p>
        ${short ? `<p class="small">This is expected over short periods: after trading costs, the typical stock's expected gain over ${esc(HORIZON_NAME[state.horizon].toLowerCase())} is smaller than the cost of buying and selling. Try a longer holding period.</p>` : ""}</div>` + footer();
      return;
    }
    const rows = executable(P, A, state.mustBuy), hold = rows.filter((x) => x.shares > 0), skipped = rows.filter((x) => x.shares === 0);
    const overCap = hold.filter((x) => x.amount / A > P.max_weight * 1.0001);
    const invested = hold.reduce((t, x) => t + x.amount, 0), cash = A - invested;
    const core = rows.filter((x) => x.weight >= 0.03);
    const fullNeed = Math.max(...(core.length ? core : rows).map((x) => x.needFull));  // to buy every main suggestion (>= 3%)
    const s = simulate(hold, P.corr || [], H.cash_return, A);
    const rs = riskShares(hold, P.corr || []);
    const secs = {};
    hold.forEach((x, j) => { secs[x.sector] = (secs[x.sector] || 0) + x.amount; x.risk = rs.shares[j]; });
    const sectors = Object.entries(secs).sort((a, b) => b[1] - a[1]);
    const nSectors = new Set(hold.map((x) => x.sector === "Mixed / unclear" ? "u:" + x.id : x.sector)).size;
    out.innerHTML = `
      <div class="card plain"><h2>In plain words</h2>
        ${hold.length === 0 ? `<p><b>${money(A, cur, 0)} is not enough to buy even one ${state.market === "HK" ? T("board_lot", "board lot") : "share"} of the suggested stocks within the safety limits</b> (no more than ${pct(P.max_weight, 0)} of your money in one stock).
          Buying the main suggestions needs about <b>${money(fullNeed, cur, 0)}</b>. With a smaller amount, a low-cost index fund or ETF is a simpler way to spread your money.</p>` : `
        <p>Buy <b>${hold.length} stock${hold.length > 1 ? "s" : ""}</b> for about <b>${money(invested, cur, 0)}</b> across <b>${nSectors} ${T("sector", nSectors > 1 ? "sectors" : "sector")}</b>, and keep <b>${money(cash, cur, 0)}</b> in cash.
        Over ${esc(HORIZON_NAME[state.horizon].toLowerCase())}, the average expected result for your whole ${money(A, cur, 0)} is <b class="${cls(s.expected)}">${money(A * s.expected, cur, 0)}</b> (${pct(s.expected, 2, true)}, after trading costs).
        In 8 out of 10 simulated futures it ends between <b>${money(A * s.quantiles["0.1"], cur, 0)}</b> and <b>${money(A * s.quantiles["0.9"], cur, 0)}</b>; the chance of a gain is <b>${pct(s.prob_gain, 0)}</b>.
        In a bad case (1 in 20) you could lose about <b>${money(A * s.var_95, cur, 0)}</b>; in a very bad case (1 in 100) about <b>${money(A * s.es_99, cur, 0)}</b>.</p>
        <p class="small">These numbers are for what you can actually buy after rounding to whole ${state.market === "HK" ? "board lots" : "shares"}. The holdings behave like about <b>${rs.enb.toFixed(1)}</b> independent bets.</p>
        ${state.mustBuy && s.expected < H.cash_return ? `<p class="small flag">Because you must invest, the site picked the best available mix, but over ${esc(HORIZON_NAME[state.horizon].toLowerCase())} its expected result is below simply keeping cash (${pct(H.cash_return, 2, true)}).</p>` : ""}
        ${overCap.length ? `<p class="small flag">To spend the whole budget, ${overCap.length} stock(s) go above the usual ${pct(P.max_weight, 0)} limit (board lots are large compared with your budget), so this mix is more concentrated and riskier.</p>` : ""}
        ${(P.relaxed || []).length ? `<p class="small flag">Limits relaxed: ${esc(P.relaxed.join("; "))}.</p>` : ""}`}
        ${skipped.length && hold.length ? `<p class="small flag">${skipped.length} of the ${rows.length} suggested stocks can't be bought with this amount without breaking the ${pct(P.max_weight, 0)}-per-stock limit (one ${state.market === "HK" ? "board lot" : "share"} costs too much). To buy all the main suggestions you'd need about ${money(fullNeed, cur, 0)}.</p>` : ""}
        <p class="small muted">Stocks rated Hold can still belong in a spread-out portfolio: they're expected to earn about a normal market return. Stocks rated Reduce or Avoid are never suggested. Not personal advice.</p></div>
      <div class="card"><h2>What to buy</h2><div style="overflow:auto"><table class="small">
        <thead><tr><th>Stock</th><th>Sector</th><th>Rating</th><th class="num">Buy</th><th class="num">Amount</th><th class="num">Of your money</th><th class="num">Expected over period</th><th class="num">Share of risk</th></tr></thead>
        <tbody>${rows.map((x) => `<tr class="click" data-id="${esc(x.id)}"><td><b>${esc(x.symbol)}</b> <span class="muted">${esc(x.name)}</span></td>
          <td>${esc(x.sector)}${x.sector_source && x.sector_source.startsWith("estimated") ? ' <span class="muted">(est.)</span>' : ""}</td><td>${esc(x.rating)}</td>
          <td class="num">${x.shares > 0 ? x.shares.toLocaleString() + (x.shares === 1 ? " share" : " shares") + (x.lot > 1 ? ` (${x.lots} lot${x.lots > 1 ? "s" : ""})` : "") : `<span class="muted">skip: 1 ${x.lot > 1 ? "lot" : "share"} = ${money(x.lotValue, cur, 0)}</span>`}</td>
          <td class="num">${money(x.amount, cur, 0)}</td><td class="num">${pct(A > 0 ? x.amount / A : 0, 1)}</td>
          <td class="num ${cls(x.expected_gross - x.cost)}">${pct(x.expected_gross - x.cost, 2, true)}</td><td class="num">${x.shares > 0 ? pct(x.risk, 0) : ""}</td></tr>`).join("")}
          <tr><td><b>Cash</b></td><td></td><td></td><td></td><td class="num">${money(cash, cur, 0)}</td><td class="num">${pct(A > 0 ? cash / A : 0, 1)}</td><td class="num">${pct(H.cash_return, 2, true)}</td><td></td></tr></tbody>
      </table></div><p class="small muted">"Expected over period" is after trading costs. "Share of risk" is how much of the ups and downs come from that stock (Eq 69).</p></div>
      ${hold.length ? `<div class="grid g2">
        <div class="card"><h2>Spread across sectors</h2>${sectors.map(([k, v]) => `<div class="small" style="display:flex;justify-content:space-between"><span>${esc(k)}</span><span>${pct(v / A, 1)} of your money</span></div>
          <div class="bar" style="margin-bottom:6px"><span style="width:${Math.min(100, v / Math.max(invested, 1e-9) * 100).toFixed(1)}%"></span></div>`).join("")}
          <p class="small muted">Limits: ${pct(P.sector_cap, 0)} per sector, ${pct(P.max_weight, 0)} per stock. US sectors use official industry codes; Hong Kong sectors are estimated from company reports.</p></div>
        <div class="card"><h2>Range of outcomes for ${money(A, cur, 0)}</h2><table class="small"><tbody>
          ${[["0.01", "Very bad (1 in 100)"], ["0.05", "Bad (1 in 20)"], ["0.1", "Poor (1 in 10)"], ["0.5", "Middle"], ["0.9", "Good (1 in 10)"], ["0.95", "Very good (1 in 20)"]]
            .map(([q, l]) => `<tr><td>${l}</td><td class="num ${cls(s.quantiles[q])}">${money(A * s.quantiles[q], cur, 0)}</td><td class="num muted">${pct(s.quantiles[q], 1, true)}</td></tr>`).join("")}
          </tbody></table><p class="small muted">Correlated simulation of the holdings with fat tails (Eq 70), after trading costs; cash earns the risk-free rate.</p></div>
      </div>` : ""}` + (state.mustBuy ? horizonTable(d, A, cur) : "") + footer();
    out.querySelectorAll("tr[data-id]").forEach((tr) => tr.onclick = () => { location.hash = "#/stock/" + encodeURIComponent(tr.dataset.id); });
  }
  function footer() {
    return `<div class="card small"><b>Why the holding period matters:</b> over a day or a week, prices move mostly at random and trading costs are large compared with the expected gain, so short-term suggestions are often small or all cash. Over a year, the expected return has time to outweigh the noise. Check the <a href="#/track">Track record</a> page for how accurate each horizon has been.</div>`;
  }

  // ------------------------------------------------------------------ track record: short horizons
  function shortTrack(mm) {
    const sh = mm && mm.short;
    if (!sh || !sh.horizons || !Object.keys(sh.horizons).length) return '<p class="muted">Short-horizon results appear after the next nightly update.</p>';
    const rows = ["1", "3", "5", "21"].filter((h) => sh.horizons[h]).map((h) => {
      const x = sh.horizons[h], ic = x.ic || {}, ls = x.long_short || {};
      return `<tr><td>${esc(HORIZON_NAME[h])}</td><td>${(x.selected || []).length ? esc(x.selected.join(", ")) : "none"}</td>
        <td class="num">${isNum(ic.mean_ic) ? ic.mean_ic.toFixed(3) : "–"} ${isNum(ic.t_nw) ? "(t = " + ic.t_nw.toFixed(1) + ")" : ""}</td>
        <td class="num">${isNum(x.direction_hit_rate) ? pct(x.direction_hit_rate, 1) : "no view"}</td><td class="num">${pct(x.r2_oos, 2)}</td><td class="num">${pct(x.calibration_slope, 0)}</td>
        <td class="num">${isNum(ls.gross_mean) ? pct(ls.gross_mean, 2, true) + " → " + pct(ls.net_mean, 2, true) : "–"}</td></tr>`;
    }).join("");
    return `<p class="small">In plain words: for each holding period the model was replayed on the last few years it had not seen. "Right direction" is how often it correctly said whether a stock would beat or lag the average stock (50% = coin flip). "Weight used" is how much the forecast relies on the model; it is 0% when the model could not prove itself.</p>
      <div style="overflow:auto"><table class="small"><thead><tr><th>Horizon</th><th>Signals passing t &gt; 3</th><th class="num">IC</th><th class="num">Right direction</th><th class="num">R² out of sample</th><th class="num">Weight used</th><th class="num">Top-minus-bottom 10%, per period: before → after costs</th></tr></thead>
      <tbody>${rows}</tbody></table></div>`;
  }

  window.INVEST = { shortTermCard, investPage, shortTrack, HORIZON_NAME, wireBudget };
})();
