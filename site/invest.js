/* Short-term outlook card (stock pages) and the "Invest my money" page. */
(function () {
  "use strict";
  const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const isNum = (x) => typeof x === "number" && isFinite(x);
  const pct = (x, d = 1, sign = false) => isNum(x) ? (sign && x > 0 ? "+" : "") + (x * 100).toFixed(d) + "%" : "–";
  const money = (x, c, d) => {
    if (!isNum(x)) return "–";
    const dd = d === undefined ? (Math.abs(x) < 1000 ? 2 : 0) : d;
    if (Math.abs(x) < 0.5 * Math.pow(10, -dd)) x = 0;   // no "-HKD 0"
    return (x < 0 ? "-" : "") + c + " " + Math.abs(x).toLocaleString(undefined, { minimumFractionDigits: dd, maximumFractionDigits: dd });
  };
  const cls = (x) => isNum(x) ? (x > 0 ? "pos" : x < 0 ? "neg" : "") : "";
  const T = (k, l) => window.PLAIN.term(k, l);
  const HORIZON_ORDER = ["1", "3", "5", "21", "252"];
  const HORIZON_NAME = { "1": "Next trading day", "3": "3 trading days", "5": "1 week", "21": "1 month", "252": "1 year" };

  // ------------------------------------------------------------------ stock page: short-term card
  // Every "after costs" figure here uses the reader's trading costs (site/fees.js; the defaults are the nightly
  // run's, so with them the numbers are the engine's own). Prices use the stock's own price step (site/metrics.js).
  const FE = () => window.FEES, MX = () => window.METRICS;
  const pxs = (r, x) => (isNum(x) ? esc(r.currency || "") + " " + MX().price(r, x) : "–");
  function rowsAfterCosts(r) {
    const st = r.short_term, fc = r.forecast, s = FE() ? FE().get(r) : null;
    return HORIZON_ORDER.map((h) => {
      const a = FE() ? FE().afterCosts(r, h, s) : null;
      if (h === "252") {
        const q = fc.price_quantiles, c0 = fc.round_trip_cost || st.round_trip_cost, c = a ? a.cost : c0;
        return { h, label: "1 year", net: a ? a.net : fc.expected_total_return - c0, pg: a ? a.pGain : fc.prob_net_gain,
                 lo: q["0.1"], hi: q["0.9"], loss: fc.var_95 + c, vol: MX().volYear(r), sigma: fc.volatility.sigma_1y };
      }
      const x = st.horizons[h];
      return { h, label: x.label, net: a ? a.net : x.expected_net, pg: a ? a.pGain : x.prob_net_gain, lo: x.price_quantiles["0.1"], hi: x.price_quantiles["0.9"],
               loss: x.var_95, sigma: x.sigma, vol: MX().volFor(r, h), gross: x.expected_gross };
    });
  }
  // money results for the position fully spent on this one stock (whole shares / board lots), per horizon
  function budgetRows(r, budget) {
    const st = r.short_term, fc = r.forecast, lot = Math.max(r.board_lot || 1, 1);
    const s = FE() ? Object.assign({}, FE().get(r), { position: budget }) : null;
    // the same purchase as the cost line above: whole lots, bought at the offer (site/fees.js)
    const be = FE() ? FE().breakeven(r, s) : null, lotValue = be ? (be.shares ? be.ask * lot : be.lotValue) : r.price * lot;
    const lots = be ? be.shares / lot : Math.floor(budget / lotValue), inv = be ? (be.buy || 0) : lots * lotValue, left = budget - inv;
    const c = (FE() ? FE().roundTrip(r, s, inv > 0 ? inv : lotValue).pct : null);
    return { lots, shares: lots * lot, invested: inv, lotValue, cost: c, rows: HORIZON_ORDER.map((h) => {
      let net, lo, hi, pg, bad, cash;
      const a = FE() ? FE().afterCosts(r, h, s) : null;
      if (h === "252") {
        const c0 = fc.round_trip_cost || st.round_trip_cost, cc = isNum(c) ? c : c0, q = fc.price_quantiles, dy = fc.dividend_yield || 0;
        net = fc.expected_total_return - cc; lo = q["0.1"] / r.price - 1 + dy - cc; hi = q["0.9"] / r.price - 1 + dy - cc;
        pg = a ? a.pGain : fc.prob_net_gain; bad = fc.var_95 + cc; cash = fc.risk_free;
      } else {
        const x = st.horizons[h], c0 = st.round_trip_cost, d = isNum(c) ? c0 - c : 0;   // the engine's ranges are after its own costs
        net = x.expected_gross - (isNum(c) ? c : c0); lo = x.net_return_quantiles["0.1"] + d; hi = x.net_return_quantiles["0.9"] + d;
        pg = a ? a.pGain : x.prob_net_gain; bad = x.var_95; cash = x.cash_return;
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
    const VW = { gjr_t: "GJR-GARCH-t", garch_t: "GARCH-t", har: "HAR", ewma: "EWMA" };
    const vw = Object.entries(st.vol_weights || {}).filter(([, v]) => v > 0.005).sort((a, b) => b[1] - a[1]);
    return `<div class="card" id="st-card"><h2>Short-term outlook: next day to 1 month <span class="muted small">after ${T("trading_cost", "trading costs")}</span></h2>
      <p class="small st-plain"></p>
      <details class="small" open><summary><b>Your trading costs</b> (change them to match your broker; shared with the Price simulator)</summary>${FE() ? FE().controls(r) : ""}</details>
      <div class="st-table"></div>
      ${st.next_results_date ? `<p class="small">📅 Next results expected around <b>${esc(st.next_results_date)}</b>${isNum(st.results_day_variance_ratio) ? `; on past results days this stock moved about <b>${Math.sqrt(st.results_day_variance_ratio).toFixed(1)}×</b> as much as on a normal 2-day stretch` : ""}. Holding periods that include it carry that extra risk.</p>` : ""}
      ${rangeCheck(st)}
      <h3>If you spend your position size on this stock</h3>
      <div id="st-budget-out"></div>
      <p class="small muted">Typical move: total volatility (every price move counted) for each period, also shown as a yearly rate: the Price simulator starts from the same figures.
        Short-term volatility: ${vw.length ? vw.map(([k, v]) => `${VW[k] || k} ${pct(v, 0)}`).join(", ") + " (weights earned in the out-of-sample test, Eq 78)" : "average of GJR-GARCH, GARCH, HAR and EWMA (Eq 20-22, 48)"}${st.implied_vol_near ? `, blended 50/50 with the options market's implied volatility (${pct(st.implied_vol_near.iv, 0)} a year) for 1 week and 1 month` : ""}.
        The short-term expected return blends the required return with the weekly model, weighted by its tested accuracy (Eq 31). Default costs: estimated spread ${pct(st.spread, 2)} plus fees ${pct(2 * st.fees_per_side, 3)} a round trip${r.market === "HK" ? (st.stamp_duty !== false ? ", including 0.1% stamp duty each way" : ", no stamp duty") : ""}.</p>
    </div>`;
  }
  // the parts of the card that follow the reader's costs
  function fillShortTerm(r) {
    const box = document.getElementById("st-card");
    if (!box) return;
    const st = r.short_term, fc = r.forecast, c = r.currency, rows = rowsAfterCosts(r);
    const s = FE() ? FE().get(r) : null, rt = FE() ? FE().roundTrip(r, s, FE().tradeValue(r, s)) : { pct: st.round_trip_cost };
    const d1 = st.horizons["1"], ratio = d1 && d1.expected_gross > 0 ? Math.round(d1.sigma / d1.expected_gross) : null;
    box.querySelector(".st-plain").innerHTML = `<b>In plain words:</b> over the next trading day the price typically moves about <b>±${pct(d1.sigma, 1)}</b>.
        The model's expected gain for that day is <b>${pct(d1.expected_gross, 3, true)}</b>${ratio ? `, about <b>1/${ratio}</b> of the typical move` : ""},
        while buying and selling once costs about <b>${pct(rt.pct, 2)}</b> with your costs. So one-day moves are mostly luck. The longer you hold, the more the
        expected return outweighs the random noise and the trading cost.`;
    const A = FE() ? FE().tradeValue(r, s) : (r.market === "HK" ? 10000 : 1000);
    const be = FE() ? FE().breakeven(r, s) : null;
    box.querySelector(".st-table").innerHTML = `<div style="overflow:auto"><table class="small">
        <thead><tr><th>Holding period</th><th class="num">Typical move (±)</th><th class="num">Expected return after costs</th><th class="num">On ${money(A, c, 0)}</th>
          <th class="num">Chance of a gain after costs</th><th class="num">80% likely price range</th><th class="num">1-in-20 loss</th></tr></thead>
        <tbody>${rows.map((x) => `<tr><td>${esc(x.label)}</td><td class="num">${x.h === "252" ? pct(x.sigma, 0) + ' <span class="muted">a year</span>' : `${pct(x.sigma, 1)} <span class="muted">(${pct(x.vol, 0)}/yr)</span>`}</td><td class="num ${cls(x.net)}">${pct(x.net, 2, true)}</td>
          <td class="num ${cls(x.net)}">${money(A * x.net, c)}</td><td class="num">${pct(x.pg, 0)}</td>
          <td class="num">${pxs(r, x.lo)} – ${pxs(r, x.hi)}</td><td class="num">${pct(x.loss, 1)}</td></tr>`).join("")}</tbody>
      </table></div>
      ${be ? `<p class="small">${FE().summary(r)}</p>` : ""}`;
    const sum = box.querySelector(".fee-sum");
    if (sum) sum.innerHTML = FE() && !FE().isDefault(r, s) ? `<span class="pill pill-warn">Your costs</span> The figures below use your settings, not the site's defaults.` : "";
    drawBudget(r);
  }

  function rangeCheck(st) {
    const rc = st.range_check || {}, d = rc["1"], w = rc["5"];
    if (!d || !d.ok) return "";
    if (!d.method) {  // older, simpler check
      const line = (x, lab) => x && x.ok ? `${lab}: the price ended inside the "80% likely" range <b>${pct(x.inside_rate, 0)}</b> of the time (${x.n} tests; ${x.pass ? "consistent with 80%" : "not consistent with 80%"})` : "";
      return `<p class="small">Accuracy check over the last 2 years. ${[line(d, "Next-day ranges"), line(w, "1-week ranges")].filter(Boolean).join("; ")}.</p>`;
    }
    const row = (x, lab) => x && x.ok ? `<tr><td>${lab}</td><td class="num">${x.n}</td><td class="num"><b>${pct(x.inside_rate, 0)}</b> <span class="muted">(aim 80%)</span></td>
      <td class="num">${pct(x.breach_05_rate, 1)} <span class="muted">(aim 5%)</span></td><td class="num">${pct(x.breach_01_rate, 1)} <span class="muted">(aim 1%)</span></td></tr>` : "";
    return `<h3>${T("range_test", "Honest accuracy test")}</h3>
      <p class="small">The volatility models were fitted on older prices, then asked to draw ranges for the last year of days they had never seen, exactly as this page draws them.</p>
      <div style="overflow:auto"><table class="small"><thead><tr><th>Range for</th><th class="num">Test periods</th><th class="num">Real move inside the 80% range</th><th class="num">Fell past the 1-in-20 loss</th><th class="num">Fell past the 1-in-100 loss</th></tr></thead>
      <tbody>${row(d, "Next day")}${row(w, "1 week")}</tbody></table></div>
      <p class="small muted">One stock's year is a small sample (a 1-week test has only about 50 periods), so a few points either way is normal. The pooled result for the whole market is on the Track record page.</p>`;
  }

  // ------------------------------------------------------------------ stock page: leverage check
  const LEVELS = [1, 1.5, 2, 2.5, 3, 4, 5];
  // value of a monotone quantile function at probability p (linear between the exported points)
  function qAt(G, V, p) {
    if (p <= G[0]) return V[0];
    for (let i = 1; i < G.length; i++) if (p <= G[i]) return V[i - 1] + (V[i] - V[i - 1]) * (p - G[i - 1]) / (G[i] - G[i - 1]);
    return V[V.length - 1];
  }
  // probability that the variable is at or below x (inverse of the above); clipped to the exported range
  function cdfAt(G, V, x) {
    if (x < V[0]) return G[0] / 2;
    if (x >= V[V.length - 1]) return G[G.length - 1];
    for (let i = 1; i < V.length; i++) if (x < V[i]) return G[i - 1] + (G[i] - G[i - 1]) * (V[i] - V[i - 1] > 0 ? (x - V[i - 1]) / (V[i] - V[i - 1]) : 0);
    return G[G.length - 1];
  }
  const callLevel = (L, m) => L <= 1 ? -Infinity : (L - 1) / (L * (1 - m)) - 1;     // price return that triggers the call
  const smallP = (p) => p < 0.001 ? "under 0.1%" : pct(p, p < 0.1 ? 1 : 0);

  function leverageCard(r) {
    const st = r.short_term;
    if (!st || !st.horizons || !st.lev_grid || !(st.horizons["1"] || {}).lev) return "";
    const c = r.currency, own = r.market === "HK" ? 100000 : 10000, e = r.etf || {};
    return `<div class="card"><h2>Thinking of using leverage (borrowed money)?</h2>
      <p class="small"><b>In plain words:</b> with ${T("leverage", "leverage")} your broker lends you money so you can buy more than your own money allows. Gains AND losses are multiplied, you pay ${T("margin_interest", "interest")} every day, and if the price falls far enough the broker makes a ${T("margin_call", "margin call")}: add money or it sells for you at the low.
        The table uses this ${r.is_etf ? "fund" : "stock"}'s own simulated paths, including the <b>lowest point along the way</b>, not just where the price ends.</p>
      ${e.leveraged_inverse ? `<p class="small flag">This fund already moves ${isNum(e.leverage) ? Math.abs(e.leverage) + "x" : "several times"} the index each day. Borrowing to buy it stacks a second layer of leverage on top.</p>` : ""}
      <div class="controls">
        <label>Your own money (${esc(c)})<input id="lv-own" type="number" min="0" step="${r.market === "HK" ? 10000 : 1000}" value="${own}"></label>
        <label>${T("leverage", "Leverage")}<select id="lv-L">${LEVELS.map((L) => `<option value="${L}" ${L === 2 ? "selected" : ""}>${L === 1 ? "1x (no borrowing)" : L + "x"}</option>`).join("")}</select></label>
        <label>Loan interest (% a year)<input id="lv-b" type="number" min="0" max="30" step="0.5" value="${r.market === "HK" ? 6 : 8}"></label>
        <label>${T("maintenance_margin", "Maintenance margin")} (%)<input id="lv-m" type="number" min="5" max="90" step="5" value="${Math.round((st.maintenance_default || 0.25) * 100)}"></label>
      </div>
      <div id="lv-out"></div>
      <p class="small muted">Lowest points come from the same simulations as the short-term outlook (GJR-GARCH driven by this ${r.is_etf ? "fund" : "stock"}'s own past daily shocks, Eq 82), shifted down by this ${r.is_etf ? "fund" : "stock"}'s typical intraday dip (${pct(st.intraday_dip, 2)}) because brokers watch live prices (Eq 79).
        Margin call when your equity falls below the maintenance share of the position: price ≤ (L−1) / (L × (1 − m)). Interest and the round-trip trading cost (on the whole position) are included. Check your broker's real rates and rules:
        ${r.market === "US" ? "US rules (Reg T) let you borrow at most half the purchase price (2x); more needs a special account." : "Hong Kong brokers lend a different share for each stock (often 0-70%); many smaller stocks can't be bought on margin at all."}</p>
    </div>`;
  }

  function wireLeverage(r) {
    const out = document.getElementById("lv-out");
    if (!out) return;
    const st = r.short_term, G = st.lev_grid, c = r.currency, cost = st.round_trip_cost;
    const H = ["1", "3", "5", "21"].filter((h) => st.horizons[h] && st.horizons[h].lev);
    const draw = () => {
      const own = parseFloat(document.getElementById("lv-own").value) || 0;
      const L = parseFloat(document.getElementById("lv-L").value) || 1;
      const b = (parseFloat(document.getElementById("lv-b").value) || 0) / 100;
      const m = Math.min(Math.max((parseFloat(document.getElementById("lv-m").value) || 25) / 100, 0.01), 0.95);
      const xc = callLevel(L, m), xw = -1 / L;
      if (L > 1 && 1 / L <= m + 1e-9) {
        out.innerHTML = `<p class="small flag">At ${L}x your own money is only ${pct(1 / L, 0)} of the position, which is already at or below the ${pct(m, 0)} maintenance margin: you would get a margin call straight away, so a broker would not let you open it. Choose lower leverage.</p>`;
        return;
      }
      const eq = (R, h) => L * (R - cost) - (L - 1) * b * h / 252;   // return on your own money
      const rows = H.map((h) => {
        const x = st.horizons[h], lv = x.lev, d = parseInt(h, 10);
        const pCall = L > 1 ? cdfAt(G, lv.low, xc) : 0, pWipe = cdfAt(G, lv.low, xw);
        return { h, label: x.label, exp: own * eq(x.expected_gross, d), lo: own * eq(qAt(G, lv.end, 0.1), d), hi: own * eq(qAt(G, lv.end, 0.9), d),
                 bad: own * eq(qAt(G, lv.end, 0.05), d), pCall, pWipe };
      });
      // highest leverage with at most a 1-in-100 chance of a margin call before the period ends
      const safe = H.map((h) => {
        let best = 1;
        for (let k = 11; k <= 50; k++) { const Lk = k / 10; if (cdfAt(G, st.horizons[h].lev.low, callLevel(Lk, m)) <= 0.01) best = Lk; else break; }
        return `${esc(st.horizons[h].label.toLowerCase())}: <b>${best >= 5 ? "5x or more" : best.toFixed(1) + "x"}</b>`;
      });
      const m21 = st.horizons["21"];
      const kelly = m21 && m21.sizing && m21.sizing.sigma2 > 0 ? (m21.expected_gross - cost - b * 21 / 252) / m21.sizing.sigma2 : null;
      const lossAtCall = L > 1 ? 1 - (L - 1) * m / (1 - m) : null;
      const gp = st.gaps || {};
      out.innerHTML = `
        <div style="overflow:auto"><table class="small"><thead><tr><th>Hold for</th><th class="num">Expected result</th><th class="num">8 in 10 chance between</th><th class="num">Bad case (1 in 20)</th>
          <th class="num">Chance of a margin call</th><th class="num">Chance the price falls enough to wipe out your money</th></tr></thead>
        <tbody>${rows.map((y) => `<tr><td>${esc(y.label)}</td><td class="num ${cls(y.exp)}"><b>${money(y.exp, c, 0)}</b></td><td class="num">${money(y.lo, c, 0)} to ${money(y.hi, c, 0)}</td>
          <td class="num neg">${money(y.bad, c, 0)}</td><td class="num">${L > 1 ? smallP(y.pCall) : "none (no loan)"}</td><td class="num">${smallP(y.pWipe)}</td></tr>`).join("")}</tbody></table></div>
        <ul class="small">
          ${L > 1 ? `<li>At ${L}x you control ${money(own * L, c, 0)} with ${money(own, c, 0)} of your own money. A price fall of <b>${pct(-xc, 1)}</b> triggers a margin call; by then you have already lost about <b>${pct(lossAtCall, 0)}</b> of your own money. A fall of <b>${pct(-xw, 0)}</b> wipes it out completely, and a big enough overnight gap can make you owe the broker more than you put in.</li>` : `<li>Without borrowing there is no margin call; the most you can lose is what you put in.</li>`}
          <li>Highest leverage that keeps the chance of a margin call at or below 1 in 100: ${safe.join(", ")}. These assume the price moves like it has in the past; in a crash, moves are bigger than usual.</li>
          ${isNum(kelly) ? `<li>${T("kelly", "Kelly")} check over 1 month (the exposure that would grow money fastest on the model's own numbers): <b>${kelly <= 0 ? "none" : kelly.toFixed(2) + "x"}</b>. ${kelly < 1 ? "On these numbers, borrowing does not pay: the expected gain is smaller than the risk and the interest justify." : "Even so, real-world leverage near the Kelly level is extremely bumpy; professionals use a fraction of it."}</li>` : ""}
          ${gp.ok ? `<li>${T("overnight_gap", "Overnight gaps")}: in the last ${Math.round(gp.n_days / 252)} years the price opened 5% or more below the previous close on <b>${gp.down_5pct}</b> day(s) (10% or more on ${gp.down_10pct}); the worst was <b>${pct(Math.expm1(gp.worst), 1)}</b> on ${esc(gp.worst_date)}. At ${L}x, that single gap would have cost <b>${pct(-L * Math.expm1(gp.worst), 0)}</b> of your money before anyone could react.</li>` : ""}
        </ul>`;
    };
    ["lv-own", "lv-L", "lv-b", "lv-m"].forEach((id) => { const el = document.getElementById(id); el.oninput = draw; el.onchange = draw; });
    draw();
  }

  function drawBudget(r) {
    const out = document.getElementById("st-budget-out");
    if (!out) return;
    const c = r.currency, b = FE() ? FE().get(r).position : (r.market === "HK" ? 100000 : 10000), x = budgetRows(r, b);
    out.innerHTML = x.shares === 0 ? `<p class="small flag">${money(b, c, 0)} is not enough for one ${r.board_lot > 1 ? "board lot (" + r.board_lot + " shares)" : "share"}, which costs ${money(x.lotValue, c, 0)}.</p>` : `
      <p class="small">With a position size of ${money(b, c, 0)} you would buy <b>${x.shares.toLocaleString()} shares</b>${r.board_lot > 1 ? ` (${x.lots} board lots)` : ""} for <b>${money(x.invested, c, 0)}</b>${b - x.invested > 0.5 ? `; ${money(b - x.invested, c, 0)} is left over (earning cash interest)` : ""}${isNum(x.cost) ? `; one round trip costs ${pct(x.cost, 2)}` : ""}.</p>
      <div style="overflow:auto"><table class="small"><thead><tr><th>If you sell after</th><th class="num">Expected gain / loss</th><th class="num">8 in 10 chance between</th><th class="num">Chance of a gain</th><th class="num">Bad case (1 in 20)</th></tr></thead>
      <tbody>${x.rows.map((y) => `<tr><td>${esc(y.label)}${y.results ? " 📅" : ""}</td><td class="num ${cls(y.exp)}"><b>${money(y.exp, c, 0)}</b></td>
        <td class="num">${money(y.lo, c, 0)} to ${money(y.hi, c, 0)}</td><td class="num">${pct(y.pg, 0)}</td><td class="num neg">-${money(y.bad, c, 0).replace("-", "")}</td></tr>`).join("")}</tbody></table></div>
      <p class="small muted">All amounts after your trading costs (buying now and selling at the end). 📅 = a results announcement is expected within that period.</p>`;
  }
  function wireBudget(r) {
    const box = document.getElementById("st-card");
    if (!box) return;
    if (FE()) FE().bind(box, r, () => fillShortTerm(r));
    fillShortTerm(r);
  }

  // ------------------------------------------------------------------ invest page
  const state = { market: "US", amount: { US: 10000, HK: 100000 }, horizon: "252", profile: "balanced", mustBuy: true, universe: "both", data: {} };
  const UNIVERSE_NAME = { stocks: "Stocks only", etfs: "ETFs only", both: "Stocks and ETFs" };
  const noun = (n) => (state.universe === "stocks" ? "stock" : state.universe === "etfs" ? "ETF" : "holding") + (n === 1 ? "" : "s");
  const view = (d) => d && d.universes ? d.universes[state.universe] || d.universes.stocks : d;

  async function fetchPlan(name) {
    if (state.data[name] === undefined) {
      try { const r = await fetch("data/portfolios/" + name + ".json", { cache: "no-cache" }); state.data[name] = r.ok ? await r.json() : null; }
      catch (e) { state.data[name] = null; }
    }
    return state.data[name];
  }
  // the plans exist for both value methods (the growth-friendly ones after the first nightly run that makes them)
  async function load(m) {
    const g = await fetchPlan(m + "_growth");
    state.hasGrowth = !!g;
    return window.SITE && window.SITE.growthOn() && g ? g : fetchPlan(m);
  }

  async function investPage(app) {
    const d = await load(state.market);
    const hasEtfs = !!(d && d.universes);
    if (!hasEtfs) state.universe = "stocks";   // data from before ETFs were added
    const cur = state.market === "US" ? "USD" : "HKD";
    const opts = (o, v) => Object.entries(o).map(([k, l]) => `<option value="${k}" ${k === v ? "selected" : ""}>${esc(l)}</option>`).join("");
    app.innerHTML = `
      <div class="card plain"><h2>Invest my money</h2>
        <p>Tell the site how much you want to invest. It suggests what to buy (stocks, ${T("etf", "ETFs")} or both) and how much of each, spread across different kinds of business, and shows what you might gain or lose.
        US stocks and ETFs are bought in US dollars, Hong Kong ones in Hong Kong dollars. Leveraged, inverse and covered-call ETFs are never suggested.</p>
        <div class="controls">
          <label>Market<select id="iv-m">${opts({ US: "United States (USD)", HK: "Hong Kong (HKD)" }, state.market)}</select></label>
          <label>Amount to invest (${cur})<input id="iv-a" type="number" min="0" step="1000" value="${state.amount[state.market]}"></label>
          <label>Choose from<select id="iv-u" ${hasEtfs ? "" : "disabled"}>${opts(hasEtfs ? UNIVERSE_NAME : { stocks: "Stocks only" }, state.universe)}</select></label>
          <label>How long will you hold?<select id="iv-h">${opts(HORIZON_NAME, state.horizon)}</select></label>
          <label>${T("risk_profile", "Risk profile")}<select id="iv-p">${opts({ conservative: "Conservative", balanced: "Balanced", aggressive: "Aggressive" }, state.profile)}</select></label>
          <label style="flex-direction:row;align-items:center;gap:8px"><input id="iv-must" type="checkbox" ${state.mustBuy ? "checked" : ""}> I must invest the whole budget</label>
        </div>${window.SITE ? window.SITE.valueSwitch(state.hasGrowth) : ""}</div>
      <div id="iv-out"></div>`;
    if (window.SITE) window.SITE.bindValueSwitch(app);
    const rerender = () => render(view(d), cur);
    app.querySelector("#iv-m").onchange = (e) => { state.market = e.target.value; investPage(app); };
    app.querySelector("#iv-a").oninput = (e) => { state.amount[state.market] = parseFloat(e.target.value) || 0; rerender(); };
    app.querySelector("#iv-h").onchange = (e) => { state.horizon = e.target.value; rerender(); };
    app.querySelector("#iv-u").onchange = (e) => { state.universe = e.target.value; rerender(); };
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
      const lot = x.lot || 1, lotValue = x.price * lot, cap = x.cap || P.max_weight;
      let lots = Math.round((x.weight * A) / lotValue);
      const secCap = (x.group_cap || P.sector_cap || 1) * A, sec = x.group || (x.sector === "Mixed / unclear" ? "u:" + x.id : x.sector);
      while (lots > 0 && (lots * lotValue > cap * A * 1.0001 || lots * lotValue > budget || (secAmt[sec] || 0) + lots * lotValue > secCap * 1.0001)) lots--;
      const amount = lots * lotValue;
      budget -= amount;
      secAmt[sec] = (secAmt[sec] || 0) + amount;
      return Object.assign({}, x, { i, cap, lots, shares: lots * lot, amount, lotValue, needFull: lotValue / Math.min(x.weight, cap) });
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
      const gkey = (x) => x.group || (x.sector === "Mixed / unclear" ? "u:" + x.id : x.sector);
      const gcap = (x) => x.group_cap || P.sector_cap || 1;
      for (let guard = 0; guard < 5000; guard++) {
        const left = A - rows.reduce((t, x) => t + x.amount, 0);
        const gAmt = {};
        rows.forEach((x) => { gAmt[gkey(x)] = (gAmt[gkey(x)] || 0) + x.amount; });
        let best = -1;
        // tiers: stay within each holding's and each group's normal limit if any lot fits, then 2x, then 3x, then anything
        for (const tier of [1, 2, 3, Infinity]) {
          let bestGain = -Infinity;
          for (let c = 0; c < k; c++) {
            if (rows[c].lotValue > left || (rows[c].amount + rows[c].lotValue) / A > tier * rows[c].cap + 1e-9
                || (gAmt[gkey(rows[c])] + rows[c].lotValue) / A > Math.min(1, tier * gcap(rows[c])) + 1e-9) continue;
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
    const gTot = {};
    hold.forEach((x) => { const g = x.group || x.sector; gTot[g] = (gTot[g] || 0) + x.amount; });
    const overCap = hold.filter((x) => x.amount / A > x.cap * 1.0001 || gTot[x.group || x.sector] / A > (x.group_cap || P.sector_cap || 1) * 1.0001);
    const capText = state.universe === "stocks" ? `${pct(P.max_weight, 0)} per stock` : state.universe === "etfs" ? `${pct(P.etf_max_weight, 0)} per ETF` : `${pct(P.max_weight, 0)} per stock, ${pct(P.etf_max_weight, 0)} per ETF`;
    const invested = hold.reduce((t, x) => t + x.amount, 0), cash = A - invested;
    const core = rows.filter((x) => x.weight >= 0.03);
    const fullNeed = Math.max(...(core.length ? core : rows).map((x) => x.needFull));  // to buy every main suggestion (>= 3%)
    const s = simulate(hold, P.corr || [], H.cash_return, A);
    const rs = riskShares(hold, P.corr || []);
    const secs = {};
    hold.forEach((x, j) => { secs[x.sector] = (secs[x.sector] || 0) + x.amount; x.risk = rs.shares[j]; });
    const sectors = Object.entries(secs).sort((a, b) => b[1] - a[1]);
    const nSectors = new Set(hold.map((x) => x.group || (x.sector === "Mixed / unclear" ? "u:" + x.id : x.sector))).size;
    out.innerHTML = `
      <div class="card plain"><h2>In plain words</h2>
        ${hold.length === 0 ? `<p><b>${money(A, cur, 0)} is not enough to buy even one ${state.market === "HK" ? T("board_lot", "board lot") : "share"} of the suggested ${noun(2)} within the safety limits</b> (${capText}).
          Buying the main suggestions needs about <b>${money(fullNeed, cur, 0)}</b>.${state.universe === "stocks" ? " With a smaller amount, a low-cost index ETF is a simpler way to spread your money: choose \"ETFs only\" above." : ""}</p>` : `
        <p>Buy <b>${hold.length} ${noun(hold.length)}</b> for about <b>${money(invested, cur, 0)}</b> across <b>${nSectors} ${state.universe === "stocks" ? T("sector", nSectors > 1 ? "sectors" : "sector") : (nSectors > 1 ? "different kinds of investment" : "kind of investment")}</b>, and keep <b>${money(cash, cur, 0)}</b> in cash.
        Over ${esc(HORIZON_NAME[state.horizon].toLowerCase())}, the average expected result for your whole ${money(A, cur, 0)} is <b class="${cls(s.expected)}">${money(A * s.expected, cur, 0)}</b> (${pct(s.expected, 2, true)}, after trading costs).
        In 8 out of 10 simulated futures it ends between <b>${money(A * s.quantiles["0.1"], cur, 0)}</b> and <b>${money(A * s.quantiles["0.9"], cur, 0)}</b>; the chance of a gain is <b>${pct(s.prob_gain, 0)}</b>.
        In a bad case (1 in 20) you could lose about <b>${money(A * s.var_95, cur, 0)}</b>; in a very bad case (1 in 100) about <b>${money(A * s.es_99, cur, 0)}</b>.</p>
        <p class="small">These numbers are for what you can actually buy after rounding to whole ${state.market === "HK" ? "board lots" : "shares"}. The holdings behave like about <b>${rs.enb.toFixed(1)}</b> independent bets.</p>
        ${state.mustBuy && s.expected < H.cash_return ? `<p class="small flag">Because you must invest, the site picked the best available mix, but over ${esc(HORIZON_NAME[state.horizon].toLowerCase())} its expected result is below simply keeping cash (${pct(H.cash_return, 2, true)}).</p>` : ""}
        ${overCap.length ? `<p class="small flag">To spend the whole budget, ${overCap.length} holding(s) go above the usual limit per holding or per sector (${capText}; board lots are large compared with your budget), so this mix is more concentrated and riskier.</p>` : ""}
        ${(P.relaxed || []).length ? `<p class="small flag">Limits relaxed: ${esc(P.relaxed.join("; "))}.</p>` : ""}`}
        ${skipped.length && hold.length ? `<p class="small flag">${skipped.length} of the ${rows.length} suggested ${noun(2)} can't be bought with this amount without breaking the limit (${capText}; one ${state.market === "HK" ? "board lot" : "share"} costs too much). To buy all the main suggestions you'd need about ${money(fullNeed, cur, 0)}.</p>` : ""}
        <p class="small muted">Holdings rated Hold can still belong in a spread-out portfolio: they're expected to earn about a normal market return. Anything rated Reduce or Avoid, and every leveraged, inverse or covered-call ETF, is never suggested. One ETF may take a bigger share than one stock because it already holds many companies. Not personal advice.</p></div>
      <div class="card"><h2>What to buy</h2><div style="overflow:auto"><table class="small">
        <thead><tr><th>${state.universe === "etfs" ? "ETF" : state.universe === "both" ? "Stock / ETF" : "Stock"}</th><th>${state.universe === "stocks" ? "Sector" : "Sector / fund type"}</th><th>Rating</th><th class="num">Buy</th><th class="num">Amount</th><th class="num">Of your money</th><th class="num">Expected over period</th><th class="num">Share of risk</th></tr></thead>
        <tbody>${rows.map((x) => `<tr class="click" data-id="${esc(x.id)}"><td><b>${esc(x.symbol)}</b>${x.is_etf ? ' <span class="tag">ETF</span>' : ""} <span class="muted">${esc(x.name)}</span></td>
          <td>${esc(x.sector)}${x.sector_source && x.sector_source.startsWith("estimated") ? ' <span class="muted">(est.)</span>' : ""}<div class="muted" style="font-size:12px">${esc(window.SIMPLE ? window.SIMPLE.holdingReason(x, H.days) : "")}</div></td><td>${esc(x.rating)}</td>
          <td class="num">${x.shares > 0 ? x.shares.toLocaleString() + (x.shares === 1 ? " share" : " shares") + (x.lot > 1 ? ` (${x.lots} lot${x.lots > 1 ? "s" : ""})` : "") : `<span class="muted">skip: 1 ${x.lot > 1 ? "lot" : "share"} = ${money(x.lotValue, cur, 0)}</span>`}</td>
          <td class="num">${money(x.amount, cur, 0)}</td><td class="num">${pct(A > 0 ? x.amount / A : 0, 1)}</td>
          <td class="num ${cls(x.expected_gross - x.cost)}">${pct(x.expected_gross - x.cost, 2, true)}</td><td class="num">${x.shares > 0 ? pct(x.risk, 0) : ""}</td></tr>`).join("")}
          <tr><td><b>Cash</b></td><td></td><td></td><td></td><td class="num">${money(cash, cur, 0)}</td><td class="num">${pct(A > 0 ? cash / A : 0, 1)}</td><td class="num">${pct(H.cash_return, 2, true)}</td><td></td></tr></tbody>
      </table></div><p class="small muted">"Expected over period" is after trading costs. "Share of risk" is how much of the ups and downs come from that holding (Eq 69).</p></div>
      ${hold.length ? `<div class="grid g2">
        <div class="card"><h2>Spread across sectors</h2>${sectors.map(([k, v]) => `<div class="small" style="display:flex;justify-content:space-between"><span>${esc(k)}</span><span>${pct(v / A, 1)} of your money</span></div>
          <div class="bar" style="margin-bottom:6px"><span style="width:${Math.min(100, v / Math.max(invested, 1e-9) * 100).toFixed(1)}%"></span></div>`).join("")}
          <p class="small muted">Limits: ${state.universe !== "etfs" ? `${pct(P.sector_cap, 0)} per sector, ` : ""}${state.universe !== "stocks" ? `${pct(P.etf_group_cap, 0)} per fund type, ` : ""}${capText}. US sectors use official industry codes; Hong Kong sectors are estimated from company reports.</p></div>
        <div class="card"><h2>Range of outcomes for ${money(A, cur, 0)}</h2><table class="small"><tbody>
          ${[["0.01", "Very bad (1 in 100)"], ["0.05", "Bad (1 in 20)"], ["0.1", "Poor (1 in 10)"], ["0.5", "Middle"], ["0.9", "Good (1 in 10)"], ["0.95", "Very good (1 in 20)"]]
            .map(([q, l]) => `<tr><td>${l}</td><td class="num ${cls(s.quantiles[q])}">${money(A * s.quantiles[q], cur, 0)}</td><td class="num muted">${pct(s.quantiles[q], 1, true)}</td></tr>`).join("")}
          </tbody></table><p class="small muted">Correlated simulation of the holdings with fat tails (Eq 70), after trading costs; cash earns the risk-free rate.</p></div>
      </div>` : ""}` + (hold.length && window.SIMPLE ? window.SIMPLE.howToBuy(state.market, cur) : "") + (state.mustBuy ? horizonTable(d, A, cur) : "") + footer();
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

  // ------------------------------------------------------------------ track record: pooled accuracy of the short-term ranges
  function rangeTrack(mm) {
    const ra = mm && mm.range_accuracy;
    if (!ra || !Object.keys(ra).length) return "";
    const rows = [];
    [["stocks", "Stocks"], ["etfs", "ETFs"]].forEach(([k, lab]) => ["1", "5"].forEach((h) => {
      const x = (ra[k] || {})[h];
      if (x) rows.push(`<tr><td>${lab}, ${h === "1" ? "next day" : "1 week"}</td><td class="num">${x.n.toLocaleString()} <span class="muted">(${x.n_securities})</span></td>
        <td class="num"><b>${pct(x.inside_rate, 1)}</b></td><td class="num">${pct(x.breach_05_rate, 1)}</td><td class="num">${pct(x.breach_01_rate, 2)}</td></tr>`);
    }));
    return `<h3>How accurate are the short-term ranges?</h3>
      <p class="small">For every stock and ETF, the volatility models were fitted on older prices and then drew next-day and 1-week ranges for the last year of days they had never seen. Pooled over the whole market: a well-calibrated "80% likely" range contains the real move about 80% of the time, and the 1-in-20 and 1-in-100 loss levels are passed about 5% and 1% of the time. Higher than 5% / 1% would mean the risk is understated, which matters most if you borrow to invest.</p>
      <div style="overflow:auto"><table class="small"><thead><tr><th>Range</th><th class="num">Test periods (securities)</th><th class="num">Inside 80% range</th><th class="num">Past 1-in-20 loss (aim 5%)</th><th class="num">Past 1-in-100 loss (aim 1%)</th></tr></thead>
      <tbody>${rows.join("")}</tbody></table></div>
      <p class="small muted">Securities move together on big market days, so these pooled periods are not all independent; the percentages are still the honest average.</p>`;
  }

  window.INVEST = { shortTermCard, investPage, shortTrack, rangeTrack, leverageCard, wireLeverage, HORIZON_NAME, wireBudget, rowsAfterCosts, budgetRows };
})();
