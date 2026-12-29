/* Short-term outlook card (stock pages) and the "Invest my money" page. */
(function () {
  "use strict";
  const L = window.L;      // both wordings of every text (site/lang.js)
  const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const isNum = (x) => typeof x === "number" && isFinite(x);
  const pct = (x, d = 1, sign = false) => window.METRICS.pct(x, d, sign);      // the site's one rule for percentages (site/metrics.js)
  const money = (x, c, d) => {
    if (!isNum(x)) return "–";
    const dd = d === undefined ? (Math.abs(x) < 1000 ? 2 : 0) : d;
    if (Math.abs(x) < 0.5 * Math.pow(10, -dd)) x = 0;   // no "-HKD 0"
    return (x < 0 ? "-" : "") + c + " " + Math.abs(x).toLocaleString(undefined, { minimumFractionDigits: dd, maximumFractionDigits: dd });
  };
  const cls = (x) => isNum(x) ? (x > 0 ? "pos" : x < 0 ? "neg" : "") : "";
  const T = (k, pro, plain) => window.PLAIN.term(k, pro, plain);
  const TH = (pro, plain, num = true) => `<th${num ? ' class="num"' : ""}>${L(pro, plain)}</th>`;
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
      return `<div class="card"><h2>Short-term outlook</h2><p class="muted">${L("The 1-day, 3-day, 1-week and 1-month analysis becomes available after the next nightly update.", "The 1-day, 3-day, 1-week and 1-month analysis appears after the next nightly update.")}</p></div>`;
    }
    const VW = { gjr_t: "GJR-GARCH-t", garch_t: "GARCH-t", har: "HAR", ewma: "EWMA", vix_beta: "VIX × beta" };
    const vw = Object.entries(st.vol_weights || {}).filter(([, v]) => v > 0.005).sort((a, b) => b[1] - a[1]);
    const mix = vw.map(([k, v]) => `${VW[k] || k} ${pct(v, 0)}`).join(", "), hk = r.market === "HK";
    const jump = isNum(st.results_day_variance_ratio) ? Math.sqrt(st.results_day_variance_ratio).toFixed(1) + "×" : null, iv = st.implied_vol_near ? pct(st.implied_vol_near.iv, 0) : null;
    return `<div class="card" id="st-card"><h2>${L("Short-term outlook: 1 day to 1 month", "Short-term outlook: next day to 1 month")} <span class="muted small">${L("net of", "after")} ${T("trading_cost", "transaction costs", "trading costs")}</span></h2>
      <p class="small st-plain"></p>
      <details class="small"><summary>${L("<b>Transaction-cost assumptions</b> (set them to match your broker; shared with the Price simulator)", "<b>Your trading costs</b> (change them to match your broker; the Price simulator uses the same ones)")}</summary>${FE() ? FE().controls(r) : ""}</details>
      <div class="st-table"></div>
      ${st.next_results_date ? L.p(`📅 Next results expected around <b>${esc(window.METRICS.day(st.next_results_date))}</b>${jump ? `; historically, results days have moved this stock about <b>${jump}</b> as much as a normal 2-day window` : ""}. Holding periods that include this date carry the additional event risk.`,
        `📅 The company's next results are expected around <b>${esc(window.METRICS.day(st.next_results_date))}</b>${jump ? `; when it reported results in the past, the price moved about <b>${jump}</b> as much as in a normal 2-day stretch` : ""}. If you hold it over that date, you carry that extra risk.`, "small") : ""}
      <details><summary>${L("Outcomes for a full position in this stock", "If you spend your position size on this stock")}</summary><div id="st-budget-out"></div></details>
      <details><summary>${L("Reliability and method", "Can I trust these numbers? How they are made")}</summary>${rangeCheck(st)}
      ${L.p(`Volatility: total (all price moves), per period and annualized; the Price simulator starts from the same figures.
          Short-term volatility forecast: ${vw.length ? mix + " (weights from the out-of-sample test, Eq 78)" : "average of GJR-GARCH, GARCH, HAR and EWMA (Eq 20-22, 48)"}${iv ? `, blended 50/50 with option-implied volatility (${iv} annualized) for the 1-week and 1-month horizons` : ""}.
          The short-term expected return blends the required return with the weekly model, weighted by its validated accuracy (Eq 31). The Quick-trade check uses another estimate, the measured average after similar falls and at this time of the year, so the two can differ, even in sign. Default costs: estimated spread ${pct(st.spread, 2)} plus fees ${pct(2 * st.fees_per_side, 3)} per round trip${hk ? (st.stamp_duty !== false ? ", including 0.1% stamp duty per side" : ", no stamp duty") : ""}.`,
        `The typical move counts every price move. It is shown for each period and also as a yearly rate; the Price simulator starts from the same numbers.
          How the short-term move is forecast: ${vw.length ? `a mix of volatility models, ${mix}, where the ones that did better on days they had not seen count more (Eq 78)` : "the average of four volatility models, GJR-GARCH, GARCH, HAR and EWMA (Eq 20-22, 48)"}${iv ? `; for 1 week and 1 month it is mixed 50/50 with what the options market expects (${iv} a year)` : ""}.
          The short-term average gain mixes the return investors should ask for this risk with the weekly model, which counts only as much as its test results deserve (Eq 31). The Quick-trade check works out its average in another way, from what happened after similar falls and at this time of the year, so the two can differ: one can even show a gain and the other a loss. The usual costs: an estimated ${pct(st.spread, 2)} for the gap between buying and selling prices, plus fees of ${pct(2 * st.fees_per_side, 3)} for buying and selling once${hk ? (st.stamp_duty !== false ? ", including the 0.1% stamp duty you pay each way" : "; no stamp duty") : ""}.`, "small muted")}</details>
    </div>`;
  }
  // the parts of the card that follow the reader's costs
  function fillShortTerm(r) {
    const box = document.getElementById("st-card");
    if (!box) return;
    const st = r.short_term, fc = r.forecast, c = r.currency, rows = rowsAfterCosts(r);
    const s = FE() ? FE().get(r) : null, rt = FE() ? FE().roundTrip(r, s, FE().tradeValue(r, s)) : { pct: st.round_trip_cost };
    const d1 = st.horizons["1"], ratio = d1 && d1.expected_gross > 0 ? Math.round(d1.sigma / d1.expected_gross) : null;
    const s1 = `<b>±${pct(d1.sigma, 1)}</b>`, e1 = `<b>${pct(d1.expected_gross, 3, true)}</b>`, k1 = `<b>${pct(rt.pct, 2)}</b>`;
    box.querySelector(".st-plain").innerHTML = L(`<b>Signal and noise:</b> the 1-day standard deviation is about ${s1}; the model's expected 1-day return is ${e1}${ratio ? `, about <b>1/${ratio}</b> of one standard deviation` : ""}; one round trip costs about ${k1} at your cost settings. One-day returns are therefore dominated by noise. The longer the holding period, the more the expected return outweighs volatility and transaction costs.`,
      `<b>In plain words:</b> over the next trading day the price typically moves about ${s1}. The model's expected gain for that day is ${e1}${ratio ? `, about <b>1/${ratio}</b> of the typical move` : ""}, while buying and selling once costs about ${k1} with your costs. So one-day moves are mostly luck. The longer you hold, the more the expected gain outweighs the random moves and the trading cost.`);
    const A = FE() ? FE().tradeValue(r, s) : (r.market === "HK" ? 10000 : 1000);
    const be = FE() ? FE().breakeven(r, s) : null, yr = (v) => L(`${v} p.a.`, `${v} a year`);
    box.querySelector(".st-table").innerHTML = `<div style="overflow:auto"><table class="small">
        <thead><tr>${TH("Holding period", "If you hold it for", false)}${TH("Volatility (±1σ)", "Typical move (±)")}${TH("Expected net return", "Average result after costs")}${TH(`P&amp;L on ${money(A, c, 0)}`, `On ${money(A, c, 0)}`)}
          ${TH("P(gain), net", "Chance of a gain after costs")}${TH("80% prediction interval (price)", "80% likely price range")}${TH("95% VaR", "Bad case: 1-in-20 loss")}</tr></thead>
        <tbody>${rows.map((x) => `<tr><td>${esc(x.label)}</td><td class="num">${x.h === "252" ? `<span>${yr(pct(x.sigma, 0))}</span>` : `${pct(x.sigma, 1)} <span class="muted">(${yr(pct(x.vol, 0))})</span>`}</td><td class="num ${cls(x.net)}">${pct(x.net, 2, true)}</td>
          <td class="num ${cls(x.net)}">${money(A * x.net, c)}</td><td class="num">${pct(x.pg, 0)}</td>
          <td class="num">${pxs(r, x.lo)} – ${pxs(r, x.hi)}</td><td class="num">${x.loss > 0 ? pct(x.loss, 1) : L("no loss", "no loss")}</td></tr>`).join("")}</tbody>
      </table></div>
      ${L.p("<b>Not the same as the Quick-trade check:</b> this table assumes you simply hold, with an average result from the required return and the weekly model. The Quick-trade check averages past trades since 2015 after similar moments, sold at a target, at a stop or after 5 trading days. The two can therefore differ, even in sign.",
        "<b>Why the quick-trade check shows another average:</b> this table asks what you earn if you simply hold. It starts from the return investors normally ask for and adds the weekly model. The quick-trade check looks at past trades since 2015 after similar moments, sold at a target price, at a stop price or after 5 trading days. So one can show a gain and the other a loss.", "small")}
      ${be ? `<p class="small">${FE().summary(r, window.SIMPLE ? window.SIMPLE.lastClose(r) : null)}</p>` : ""}`;
    const sum = box.querySelector(".fee-sum");
    if (sum) sum.innerHTML = FE() && !FE().isDefault(r, s) ? `<span class="pill pill-warn">${L("Custom costs", "Your costs")}</span> ${L("The figures below use your settings instead of the site's defaults.", "The numbers below use your settings, not the site's usual ones.")}` : "";
    drawBudget(r);
  }

  function rangeCheck(st) {
    const rc = st.range_check || {}, d = rc["1"], w = rc["5"];
    if (!d || !d.ok) return "";
    if (!d.method) {  // older, simpler check
      const line = (x, lab) => x && x.ok ? [`${lab[0]}: ${pct(x.inside_rate, 0)} coverage of the 80% interval (${x.n} tests; ${x.pass ? "consistent with 80%" : "not consistent with 80%"})`, `${lab[1]}: the price ended inside the "80% likely" range <b>${pct(x.inside_rate, 0)}</b> of the time (${x.n} tests; ${x.pass ? "that fits 80%" : "that does not fit 80%"})`] : null;
      const ls = [line(d, ["1-day intervals", "Next-day ranges"]), line(w, ["1-week intervals", "1-week ranges"])].filter(Boolean);
      return L.p(`Interval calibration over the last 2 years. ${ls.map((x) => x[0]).join("; ")}.`, `Accuracy check over the last 2 years. ${ls.map((x) => x[1]).join("; ")}.`, "small");
    }
    const aim = (p) => ` <span class="muted">(${L("target", "aim")} ${p})</span>`;
    const row = (x, lab) => x && x.ok ? `<tr><td>${lab}</td><td class="num">${x.n}</td><td class="num"><b>${pct(x.inside_rate, 0)}</b>${aim("80%")}</td>
      <td class="num">${pct(x.breach_05_rate, 1)}${aim("5%")}</td><td class="num">${pct(x.breach_01_rate, 1)}${aim("1%")}</td></tr>` : "";
    return `<h3>${T("range_test", "Out-of-sample calibration test", "Honest accuracy test")}</h3>
      ${L.p("The volatility models were estimated on earlier prices and then produced prediction intervals for the last year of unseen days, by the same method as on this page.", "The models that forecast price moves learned from older prices. Then they drew ranges for the last year of days they had never seen, exactly the way this page draws them.", "small")}
      <div style="overflow:auto"><table class="small"><thead><tr>${TH("Interval for", "Range for", false)}${TH("Test periods", "Number of tests")}${TH("Coverage of the 80% interval", "Real move inside the 80% range")}${TH("Breaches of the 95% VaR", "Fell past the 1-in-20 loss")}${TH("Breaches of the 99% VaR", "Fell past the 1-in-100 loss")}</tr></thead>
      <tbody>${row(d, L("1 day", "Next day"))}${row(w, "1 week")}</tbody></table></div>
      ${L.p("One year of one stock is a small sample (the 1-week test has only about 50 periods), so deviations of a few points are normal. The pooled market-wide result is on the Track record page.", "One stock's year is a small sample (a 1-week test has only about 50 periods), so a few points higher or lower is normal. The result for the whole market together is on the Track record page.", "small muted")}`;
  }

  // ------------------------------------------------------------------ stock page: position size (mirrors engine/equations/sizing.py)
  function size(si, sc, profileName, portfolio) {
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
    return { full, w, binding, lim, shares, lots, rf, amount: shares * si.price, actual: portfolio > 0 ? shares * si.price / portfolio : 0 };
  }
  // the smallest portfolio (rounded up to 3 figures) in which one share or one board lot fits; total null: no amount is enough
  function needed(si, sc, profileName) {
    const one = si.price * Math.max(si.lot_size || 1, 1), z = size(Object.assign({}, si, { adv_value: 0 }), sc, profileName, 1e6);      // the limits that don't depend on the amount
    if (!(z.w > 0)) return { one, total: null, why: z.binding };
    if (si.adv_value > 0 && sc.sizing.liquidity_share_of_adv * si.adv_value < one) return { one, total: null, why: "liquidity_cap" };
    const mag = Math.pow(10, Math.floor(Math.log10(one / z.w)) - 2);
    let total = Math.ceil(one / z.w / mag - 1e-9) * mag;
    if (size(si, sc, profileName, total).lots < 1) total += mag;
    return { one, total, why: null };
  }
  const SIZE_LIMIT = {      // [Pro, Plain]
    kelly: ["the Kelly fraction (expected excess return relative to risk, Eq 61)", "the Kelly formula (expected gain compared with risk, Eq 61)"],
    concentration_cap: ["the concentration cap of this risk profile", "the most this risk profile allows in one stock"],
    expected_shortfall_cap: ["the expected-shortfall budget (Eq 62): a 1-in-100 bad year must not cost more than the profile's risk budget", "the very-bad-year limit (Eq 62): a 1-in-100 bad year must not cost more than this risk profile allows"],
    liquidity_cap: ["liquidity: at most 2% of the stock's average daily turnover", "trading size: at most 2% of what is traded in it on an average day, so your order doesn't move the price"],
    rating_not_buy: ["a rating of Reduce or Avoid", "the rating is Reduce or Avoid"],
    expected_return_below_cash: ["an expected return that does not exceed cash after transaction costs", "the expected return does not beat cash after trading costs"],
  };
  // the text of the card "How much to buy?". o: { pv, prof, hz, quick: QTUI.now() or null, from: SIMPLE.priceNow() or lastClose() }
  function sizeHTML(r, o) {
    const sc = r.scorecard, fc = r.forecast, ccy = r.currency || "", { pv, prof, hz, quick, from } = o, inputs = (h) => Object.assign({}, r.sizing_inputs, (r.sizing_by_horizon || {})[h] || {}, from ? { price: from.price } : {});
    const si = inputs(hz), s = size(si, sc, prof, pv), stH = hz === "252" ? null : ((r.short_term || {}).horizons || {})[hz];
    // after the reader's trading costs, on this position's size (site/fees.js; defaults = the nightly run's)
    const fx = FE() ? FE().afterCosts(r, hz, Object.assign({}, FE().get(r), { position: Math.max(1, s.amount) })) : null;
    const expRet = fx && isNum(fx.net) ? fx.net : stH ? stH.expected_net : fc.expected_total_return - (fc.round_trip_cost || 0), badLoss = stH ? stH.es_99 : fc.es_99;
    const BT = SIZE_LIMIT[s.binding] || ["the target is zero", "the target is zero"], hzn = hz === "1" ? "the next trading day" : esc(HORIZON_NAME[hz].toLowerCase()), lot = r.board_lot > 1, unit = lot ? "board lot" : "share";
    // up to a week it is the quick-trade score that says whether now is a good moment
    const brief = +hz <= 5, anyway = brief && !(quick && quick.label === "Buy"), told = quick && window.LIVESCORE ? window.LIVESCORE.warnText(quick.label, r.market) : "", sco = quick ? `<b>${esc(quick.label)}</b> (${num0(quick.score)} of 100${told ? `; ${esc(told)}` : ""})` : "";
    const check = !brief ? "" : !quick ? L.p("No quick-trade score is available for this security at the moment.", "There is no quick-trade score for it right now, so nothing here says that now is a good moment to buy.", "small flag")
      : anyway ? L.p(`Quick-trade check for up to 5 trading days: ${sco}.${s.shares > 0 ? " The size below applies only <b>if you buy anyway</b>." : ""}`, `For a trade of up to 5 trading days, the quick-trade check now says ${sco}.${s.shares > 0 ? " Below is the size <b>if you buy anyway</b>." : ""}`, "small flag")
      : L.p(`Quick-trade check for up to 5 trading days: ${sco}.`, `For a trade of up to 5 trading days, the quick-trade check now says ${sco}.`, "small");
    const at = from ? L.p(`Priced at ${pxs(r, from.price)} (${esc(from.when[0])}).`, `Counted with a price of ${pxs(r, from.price)} (${esc(from.when[1])}).`, "small muted") : "";
    if (s.shares > 0) {
      // a Hold halves the Kelly part only: say so where it decides, and name the limit that decides where it doesn't
      const rate = esc(sc.rating), half = !(s.rf < 1) ? ["", ""] : s.binding === "kelly" ? [` Rated ${rate}: the Kelly weight is halved, and that sets this size.`, ` It is rated ${rate}, so the Kelly amount is halved, and that decides the size here.`]
        : [` Rated ${rate}: the Kelly weight is halved, but the limit named here is lower still and sets the size.`, ` It is rated ${rate}, which halves the Kelly amount, but the limit named here is even smaller and decides the size.`];
      const loss = badLoss > 0 ? [`average of the worst 1 in 100 cases: a loss of about ${money(s.amount * badLoss, ccy, 0)}`, `In the worst 1 in 100 cases it would lose about ${money(s.amount * badLoss, ccy, 0)} on average.`] : ["no loss is expected even in the worst 1 in 100 cases", "Even in the worst 1 in 100 cases no loss is expected."];
      return `${check}<div class="grid g4" style="grid-template-columns:repeat(3,1fr)">
          <div class="stat"><div class="label">${anyway ? L("Quantity, if you buy anyway", "If you buy anyway") : L("Quantity", "Buy")}</div><div class="value">${s.shares.toLocaleString()} share${s.shares === 1 ? "" : "s"}</div>${lot ? `<div class="muted small">${s.lots.toLocaleString()} ${L(s.lots === 1 ? "board lot" : "board lots", s.lots === 1 ? "lot" : "lots")} × ${r.board_lot}</div>` : ""}</div>
          <div class="stat"><div class="label">${L("Notional", "Amount")}</div><div class="value">${money(s.amount, ccy, 0)}</div></div>
          <div class="stat"><div class="label">${L("Portfolio weight", "Share of your money")}</div><div class="value">${pct(s.actual, 1)}</div></div></div>
        ${L.p(`Binding constraint: ${BT[0]}. Full Kelly weight: ${pct(s.full, 0)}; target weight after caps: ${pct(s.w, 1)}.${half[0]}${sc.rating === "Hold" ? " Hold it only within a diversified portfolio." : ""}`,
          `Limited by ${BT[1]}. The full Kelly formula would say ${pct(s.full, 0)}; after the limits, the target is ${pct(s.w, 1)}.${half[1]}${sc.rating === "Hold" ? " Buy it only as part of a spread-out portfolio." : ""}`, "small")}
        ${L.p(`Expected P&L on this position over ${hzn}, net of transaction costs: <b class="${cls(expRet)}">${money(s.amount * expRet, ccy, 0)}</b>; ${loss[0]}.`,
          `Average expected ${expRet < 0 ? "loss" : "gain"} on this position over ${hzn}, after trading costs: <b class="${cls(expRet)}">${money(s.amount * expRet, ccy, 0)}</b>. ${loss[1]}`, "small")}${at}`;
    }
    const nd = needed(si, sc, prof), one = money(nd.one, ccy, 0), amt = money(s.w * pv, ccy, 0), w = pct(s.w, 1), neg = !sc.sizing.allowed && (sc.rating === "Reduce" || sc.rating === "Avoid");
    const others = HORIZON_ORDER.filter((h) => h !== hz && (r.sizing_by_horizon || {})[h] && size(inputs(h), sc, prof, pv).w > 0).map((h) => esc(HORIZON_NAME[h].toLowerCase())).join(", ");
    const text = s.w > 0
      ? [`The target allocation of ${amt} (${w} of the portfolio, constrained by ${BT[0]}) is below one ${unit} (${one}), so no purchase. ${nd.total ? `At this weight one ${unit} requires a portfolio of about <b>${money(nd.total, ccy, 0)}</b>.` : `One ${unit} exceeds ${pct(sc.sizing.liquidity_share_of_adv, 0)} of its average daily turnover, so no portfolio size is enough.`}`,
          `The suggested amount, ${amt} (${w} of your money, limited by ${BT[1]}), is less than one ${unit} (${one}), so buy nothing. ${nd.total ? `At this share of your money, one ${unit} fits from about <b>${money(nd.total, ccy, 0)}</b> in total.` : `One ${unit} is more than ${pct(sc.sizing.liquidity_share_of_adv, 0)} of what is traded in it on an average day, so no amount of money is enough.`}`]
      : [`No purchase indicated: ${BT[0]}. ${neg ? "For an existing holding, the model's view is negative. This does not depend on the portfolio value; it changes only with the rating." : `This does not depend on the portfolio value.${others ? ` A position is indicated for: ${others}.` : ""}`}`,
          `No purchase suggested: ${BT[1]}. ${neg ? "If you already own it, the model's view is negative. More money does not change this, only a better rating does." : `More money does not change this.${others ? ` For another holding time it does suggest a size: ${others}.` : ""}`}`];
    return `${check}<div class="stat"><div class="value">0 shares</div></div>${L.p(text[0], text[1], "small")}${at}`;
  }
  const num0 = (x) => (isNum(x) ? x.toFixed(0) : "–");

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
  const callLevel = (x, m) => x <= 1 ? -Infinity : (x - 1) / (x * (1 - m)) - 1;     // price return that triggers the call at x times
  const smallP = (p) => p < 0.001 ? "under 0.1%" : pct(p, p < 0.1 ? 1 : 0);

  function leverageCard(r) {
    const st = r.short_term;
    if (!st || !st.horizons || !st.lev_grid || !(st.horizons["1"] || {}).lev) return "";
    const c = r.currency, own = r.market === "HK" ? 100000 : 10000, e = r.etf || {};
    const it = r.is_etf ? "fund" : "stock", us = r.market === "US", dip = pct(st.intraday_dip, 2), lx = isNum(e.leverage) ? Math.abs(e.leverage) + "x" : null;
    return `<div class="card" id="lev-card"><h2>${L("Leverage check (buying on margin)", "Thinking of using leverage (borrowed money)?")}</h2>
      ${L.p(`With ${T("leverage", "leverage")}, the broker lends part of the purchase price. Gains AND losses are magnified, ${T("margin_interest", "margin interest")} accrues daily, and a sufficient decline triggers a ${T("margin_call", "margin call")}: add equity or the broker liquidates, often near the low. The table uses this ${it}'s own simulated paths, including the <b>lowest price along the path</b>, not only the end price.`,
        `<b>In plain words:</b> with ${T("leverage", "leverage")} your broker lends you money, so you can buy more than your own money allows. Gains AND losses are multiplied, you pay ${T("margin_interest", "interest")} every day, and if the price falls far enough the broker makes a ${T("margin_call", "margin call")}: you must add money, or it sells for you at the low. <span class="eg">Example: with 100 of your own and 100 borrowed, a 10% fall costs you 20, which is 20% of your money.</span> The table uses this ${it}'s own simulated futures, including the <b>lowest point along the way</b>, not just where the price ends.`, "small")}
      ${e.leveraged_inverse ? L.p(`This fund already targets ${lx || "a multiple of"} the index's daily move. Buying it on margin adds a second layer of leverage.`, `This fund already moves ${lx || "several times"} as much as the index each day. Borrowing to buy it puts a second layer of leverage on top.`, "small flag") : ""}
      <div class="controls">
        <label>${L(`Equity (own capital, ${esc(c)})`, `Your own money (${esc(c)})`)}<input id="lv-own" type="number" min="1" step="${us ? 1000 : 10000}" value="${own}"></label>
        <label>${T("leverage", "Leverage ratio", "Leverage (how many times your money)")}<select id="lv-L">${LEVELS.map((k) => L.opt(k, k === 1 ? "1x (unleveraged)" : k + "x", k === 1 ? "1x (no borrowing)" : k + "x", k === 2)).join("")}</select></label>
        <label>${L("Margin loan rate (% p.a.)", "Loan interest (% a year)")}<input id="lv-b" type="number" min="0" max="30" step="0.5" value="${us ? 8 : 6}"></label>
        <label>${T("maintenance_margin", "Maintenance margin", "Least own money the broker wants (maintenance margin)")} (%)<input id="lv-m" type="number" min="5" max="90" step="5" value="${Math.round((st.maintenance_default || 0.25) * 100)}"></label>
      </div>
      <div id="lv-out"></div>
      ${L.p(`Path lows come from the same simulations as the short-term outlook (GJR-GARCH driven by this ${it}'s own historical shocks, Eq 82), shifted down by its typical intraday dip (${dip}) because brokers monitor intraday prices (Eq 79). A margin call occurs when equity falls below the maintenance share of the position: price ≤ (L−1) / (L × (1 − m)). Interest and the round-trip transaction cost (on the whole position) are included. Verify your broker's actual rates and rules: ${us ? "Regulation T in the US limits initial borrowing to half of the purchase price (2x); higher leverage requires a special account." : "Hong Kong brokers set a margin ratio per stock (often 0-70%); many smaller stocks are not marginable."}`,
        `The lowest points come from the same simulations as the short-term outlook (they replay this ${it}'s own past daily moves, Eq 82). They are lowered by its typical dip during the day (${dip}), because brokers watch live prices (Eq 79). You get a margin call when your own part becomes smaller than the share of the position the broker asks for: price ≤ (L−1) / (L × (1 − m)), where L is the leverage and m the maintenance margin. Interest and the cost of buying and selling (on the whole position) are included. Check your broker's real rates and rules: ${us ? "US rules (Regulation T) let you borrow at most half of the purchase price (2x); more needs a special account." : "Hong Kong brokers lend a different share for each stock (often 0-70%); many smaller stocks can't be bought with borrowed money at all."}`, "small muted")}
    </div>`;
  }

  function wireLeverage(r) {
    const out = document.getElementById("lv-out");
    if (!out) return;
    const st = r.short_term, G = st.lev_grid, c = r.currency, cost = st.round_trip_cost;
    const H = ["1", "3", "5", "21"].filter((h) => st.horizons[h] && st.horizons[h].lev);
    // the last value of each box that makes sense; one that doesn't stays in its box with a message
    const box = (id) => document.getElementById(id), ok = { "lv-own": parseFloat(box("lv-own").value), "lv-b": parseFloat(box("lv-b").value), "lv-m": parseFloat(box("lv-m").value) };
    const LIM = { "lv-own": { above: 0, max: 1e12 }, "lv-b": { min: 0, max: 30, unit: "%" }, "lv-m": { min: 5, max: 90, unit: "%" } };
    const typed = (id, quiet) => { const q = window.SIMPLE.field(box(id), Object.assign({ keep: id === "lv-own" ? money(ok[id], c, 0) : ok[id] + "%" }, LIM[id]), quiet); if (q.ok) { ok[id] = q.v; draw(); } };
    const draw = () => {
      const own = ok["lv-own"];
      const lx = parseFloat(document.getElementById("lv-L").value) || 1;      // the leverage, e.g. 2 = 2x
      const b = ok["lv-b"] / 100, m = ok["lv-m"] / 100;
      const xc = callLevel(lx, m), xw = -1 / lx;
      if (lx > 1 && 1 / lx <= m + 1e-9) {
        out.innerHTML = L.p(`At ${lx}x, equity is only ${pct(1 / lx, 0)} of the position, already at or below the ${pct(m, 0)} maintenance margin: an immediate margin call, so a broker would not open the position. Select lower leverage.`,
          `At ${lx}x your own money is only ${pct(1 / lx, 0)} of the position. That is already at or below the ${pct(m, 0)} the broker asks for, so you would get a margin call straight away, and a broker would not let you open it. Choose lower leverage.`, "small flag");
        return;
      }
      const eq = (R, h) => lx * (R - cost) - (lx - 1) * b * h / 252;   // return on your own money
      const rows = H.map((h) => {
        const x = st.horizons[h], lv = x.lev, d = parseInt(h, 10);
        const pCall = lx > 1 ? cdfAt(G, lv.low, xc) : 0, pWipe = cdfAt(G, lv.low, xw);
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
      const lossAtCall = lx > 1 ? 1 - (lx - 1) * m / (1 - m) : null;
      const gp = st.gaps || {}, ky = isNum(kelly) ? `<b>${kelly <= 0 ? "none" : kelly.toFixed(2) + "x"}</b>` : "";
      const gy = gp.ok ? Math.round(gp.n_days / 252) : 0, gw = gp.ok ? pct(Math.expm1(gp.worst), 1) : "", gl = gp.ok ? pct(-lx * Math.expm1(gp.worst), 0) : "";
      out.innerHTML = `
        <div style="overflow:auto"><table class="small"><thead><tr>${TH("Holding period", "Hold for", false)}${TH("Expected P&amp;L", "Average result")}${TH("80% interval", "8 in 10 chance between")}${TH("95% VaR", "Bad case (1 in 20)")}
          ${TH("P(margin call)", "Chance of a margin call")}${TH("P(equity wiped out)", "Chance the price falls enough to wipe out your money")}</tr></thead>
        <tbody>${rows.map((y) => `<tr><td>${esc(y.label)}</td><td class="num ${cls(y.exp)}"><b>${money(y.exp, c, 0)}</b></td><td class="num">${money(y.lo, c, 0)} to ${money(y.hi, c, 0)}</td>
          <td class="num neg">${money(y.bad, c, 0)}</td><td class="num">${lx > 1 ? smallP(y.pCall) : L("none (no loan)", "none (no loan)")}</td><td class="num">${smallP(y.pWipe)}</td></tr>`).join("")}</tbody></table></div>
        <ul class="small">
          ${lx > 1 ? L.li(`At ${lx}x, a position of ${money(own * lx, c, 0)} is held with ${money(own, c, 0)} of equity. A price decline of <b>${pct(-xc, 1)}</b> triggers a margin call, by which point about <b>${pct(lossAtCall, 0)}</b> of the equity is lost. A decline of <b>${pct(-xw, 0)}</b> eliminates it entirely, and a sufficiently large overnight gap can leave a debt to the broker.`,
              `At ${lx}x you control ${money(own * lx, c, 0)} with ${money(own, c, 0)} of your own money. If the price falls by <b>${pct(-xc, 1)}</b>, you get a margin call; by then you have already lost about <b>${pct(lossAtCall, 0)}</b> of your own money. A fall of <b>${pct(-xw, 0)}</b> wipes it out completely, and after a big enough jump overnight you can owe the broker more than you put in.`)
            : L.li("Without margin there is no margin call; the maximum loss is the capital invested.", "Without borrowing there is no margin call; the most you can lose is what you put in.")}
          ${L.li(`Maximum leverage with a margin-call probability of at most 1 in 100: ${safe.join(", ")}. This assumes returns resemble the past; in a crash, moves exceed the historical norm.`, `The highest leverage that keeps the chance of a margin call at or below 1 in 100: ${safe.join(", ")}. This assumes the price moves like it has in the past; in a crash, moves are bigger than usual.`)}
          ${isNum(kelly) ? L.li(`${T("kelly", "Kelly")} exposure over 1 month (growth-optimal under the model's own estimates): ${ky}. ${kelly < 1 ? "On these estimates leverage is not justified: the expected return does not compensate for the variance and the financing cost." : "Even so, exposure near the full Kelly level is extremely volatile; professionals use a fraction of it."}`,
              `${T("kelly", "Kelly", "Kelly check")} over 1 month (how much exposure would grow money fastest, if the model's own numbers were right): ${ky}. ${kelly < 1 ? "On these numbers, borrowing does not pay: the expected gain is too small for the risk and the interest." : "Even so, leverage near this level is extremely bumpy in real life; professionals use only a part of it."}`) : ""}
          ${gp.ok ? L.li(`${T("overnight_gap", "Overnight gaps")}: over the last ${gy} years the open was 5% or more below the previous close on <b>${gp.down_5pct}</b> day${gp.down_5pct === 1 ? "" : "s"} (10% or more on ${gp.down_10pct}); the largest was <b>${gw}</b> on ${L.date(gp.worst_date, { year: 1 })}. At ${lx}x, that single gap would have cost <b>${gl}</b> of equity before any reaction was possible.`,
              `${T("overnight_gap", "Overnight gaps", "Jumps overnight")}: in the last ${gy} years the price opened 5% or more below the last closing price on <b>${gp.down_5pct}</b> day${gp.down_5pct === 1 ? "" : "s"} (10% or more on ${gp.down_10pct}); the worst was <b>${gw}</b> on ${L.date(gp.worst_date, { year: 1 })}. At ${lx}x, that single jump would have cost <b>${gl}</b> of your money before anyone could react.`) : ""}
        </ul>`;
    };
    box("lv-L").onchange = draw;
    Object.keys(LIM).forEach((id) => { box(id).oninput = () => typed(id, true); box(id).onchange = () => typed(id, false); });
    draw();
  }

  function drawBudget(r) {
    const out = document.getElementById("st-budget-out");
    if (!out) return;
    const c = r.currency, b = FE() ? FE().get(r).position : (r.market === "HK" ? 100000 : 10000), x = budgetRows(r, b);
    const bl = r.board_lot > 1, sh = `<b>${x.shares.toLocaleString()} share${x.shares === 1 ? "" : "s"}</b>${bl ? ` (${x.lots} board lot${x.lots === 1 ? "" : "s"})` : ""}`, lft = b - x.invested > 0.5 ? money(b - x.invested, c, 0) : null;
    out.innerHTML = x.shares === 0 ? L.p(`${money(b, c, 0)} is below the cost of one ${bl ? "board lot (" + r.board_lot + " shares)" : "share"}, ${money(x.lotValue, c, 0)} at the offer.`, `${money(b, c, 0)} is not enough for one ${bl ? "board lot (" + r.board_lot + " shares)" : "share"}, which costs ${money(x.lotValue, c, 0)} at the price sellers ask.`, "small flag") : `
      ${L.p(`A position size of ${money(b, c, 0)} buys ${sh} for <b>${money(x.invested, c, 0)}</b> at the offer${lft ? `; ${lft} remains in cash (earning the cash rate)` : ""}${isNum(x.cost) ? `; round-trip cost ${pct(x.cost, 2)}` : ""}.`,
        `With ${money(b, c, 0)} you would buy ${sh} for <b>${money(x.invested, c, 0)}</b> at the price sellers ask${lft ? `; ${lft} is left over (earning interest as cash)` : ""}${isNum(x.cost) ? `; buying and later selling once costs ${pct(x.cost, 2)}` : ""}.`, "small")}
      <div style="overflow:auto"><table class="small"><thead><tr>${TH("Exit after", "If you sell after", false)}${TH("Expected P&amp;L", "Average gain or loss")}${TH("80% interval", "8 in 10 chance between")}${TH("P(gain)", "Chance of a gain")}${TH("95% VaR", "Bad case (1 in 20)")}</tr></thead>
      <tbody>${x.rows.map((y) => `<tr><td>${esc(y.label)}${y.results ? " 📅" : ""}</td><td class="num ${cls(y.exp)}"><b>${money(y.exp, c, 0)}</b></td>
        <td class="num">${money(y.lo, c, 0)} to ${money(y.hi, c, 0)}</td><td class="num">${pct(y.pg, 0)}</td><td class="num ${cls(-y.bad)}">${money(-y.bad, c, 0)}</td></tr>`).join("")}</tbody></table></div>
      ${L.p("All amounts are net of your transaction costs (buy now, sell at the end of the period). 📅 = results expected within the period.", "All amounts are after your trading costs (buying now and selling at the end). 📅 = the company is expected to report results within that period.", "small muted")}`;
  }
  function wireBudget(r) {
    const box = document.getElementById("st-card");
    if (!box) return;
    if (FE()) FE().bind(box, r, () => fillShortTerm(r));
    fillShortTerm(r);
  }

  // ------------------------------------------------------------------ invest page
  const state = { market: "US", amount: { US: 10000, HK: 100000 }, horizon: "252", profile: "balanced", mustBuy: false, universe: "both", data: {} };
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

  let unwatch = null;
  async function investPage(app) {
    const d = await load(state.market);
    const hasEtfs = !!(d && d.universes);
    if (!hasEtfs) state.universe = "stocks";   // data from before ETFs were added
    const cur = state.market === "US" ? "USD" : "HKD";
    const opts = (o, v) => Object.entries(o).map(([k, l]) => `<option value="${k}" ${k === v ? "selected" : ""}>${esc(l)}</option>`).join("");
    app.innerHTML = `
      <div class="card plain"><h2>${L("Portfolio construction", "Get a plan for your amount")}</h2>
        ${L.p(`Enter the capital to invest. The tool proposes securities (stocks, ${T("etf", "ETFs")} or both) and weights, diversified across sectors, with the distribution of potential gains and losses.
          US securities are traded in US dollars, Hong Kong securities in Hong Kong dollars. Leveraged, inverse and covered-call ETFs are excluded.`,
          `Tell the site how much you want to invest. It suggests what to buy (stocks, ${T("etf", "ETFs")} or both) and how much of each, spread across different kinds of business, and shows what you might gain or lose.
          US stocks and ETFs are bought in US dollars, Hong Kong ones in Hong Kong dollars. Leveraged, inverse and covered-call ETFs (funds that multiply or reverse the market's moves, or give away big gains for income) are never suggested.`)}
        <div class="controls">
          <label>Market<select id="iv-m">${opts({ US: "United States (USD)", HK: "Hong Kong (HKD)" }, state.market)}</select></label>
          <label>${L(`Capital to invest (${cur})`, `How much you want to invest (${cur})`)}<input id="iv-a" type="number" min="1" step="1000" value="${state.amount[state.market]}"></label>
          <label>${L("Investment universe", "Choose from")}<select id="iv-u" ${hasEtfs ? "" : "disabled"}>${opts(hasEtfs ? UNIVERSE_NAME : { stocks: "Stocks only" }, state.universe)}</select></label>
          <label>${L("Investment horizon", "How long will you keep it?")}<select id="iv-h">${opts(HORIZON_NAME, state.horizon)}</select></label>
          <label>${T("risk_profile", "Risk profile", "How much risk will you take? (risk profile)")}<select id="iv-p">${opts({ conservative: "Conservative", balanced: "Balanced", aggressive: "Aggressive" }, state.profile)}</select></label>
          <label style="flex-direction:row;align-items:center;gap:8px"><input id="iv-must" type="checkbox" ${state.mustBuy ? "checked" : ""}> ${L("Fully invested (no discretionary cash)", "I must invest the whole amount")}</label>
        </div>
        ${L.p("Not selected: only securities whose expected return after costs exceeds the cash return are bought, within the concentration limits; the rest stays in cash. Selected: (almost) the whole amount is deployed, even below the cash return and, where board lots or share prices require it, above the limits.",
          "Without the tick, the site buys only what it expects to do better than cash, stays inside its safety limits and leaves the rest in cash. With the tick, it spends (almost) all of it, even if it expects less than from cash, and it may put more into one place than the limits allow.", "small muted")}${window.SITE ? window.SITE.valueSwitch(state.hasGrowth) : ""}</div>
      <div id="iv-out"></div>`;
    if (window.SITE) window.SITE.bindValueSwitch(app);
    const rerender = () => render(view(d), cur);
    // new prices or scores came in: only the live lines are written again, the plan stays as it is
    if (unwatch) unwatch();
    unwatch = window.LIVE.watch(() => { const o = document.getElementById("iv-out"); if (!document.body.contains(app) || !o) { unwatch(); unwatch = null; return; } if (o._plan) fillNow(o, o._plan).catch(() => {}); });
    app.querySelector("#iv-m").onchange = (e) => { state.market = e.target.value; investPage(app); };
    // an amount that can't be right stays in its box with a message, and the plan stays the one for the amount before it
    const typed = (e, quiet) => { const now = state.amount[state.market], q = window.SIMPLE.field(e.target, { above: 0, max: 1e12, keep: money(now, cur, 0) }, quiet); if (q.ok && q.v !== now) { state.amount[state.market] = q.v; rerender(); } };
    app.querySelector("#iv-a").oninput = (e) => typed(e, true); app.querySelector("#iv-a").onchange = (e) => typed(e, false);
    app.querySelector("#iv-h").onchange = (e) => { state.horizon = e.target.value; rerender(); };
    app.querySelector("#iv-u").onchange = (e) => { state.universe = e.target.value; rerender(); };
    app.querySelector("#iv-p").onchange = (e) => { state.profile = e.target.value; rerender(); };
    app.querySelector("#iv-must").onchange = (e) => { state.mustBuy = e.target.checked; rerender(); };
    rerender();
  }

  // ---- math for the portfolio you can actually buy (after rounding to whole shares / board lots)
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
        pnl += hold[i].amount * Math.max(-1, hold[i].expected_gross + hold[i].sigma * e * scale - hold[i].cost);      // nobody loses more than was paid for it
      }
      out[s] = pnl / A;
    }
    const srt = Array.from(out).sort((a, b) => a - b), q = (p) => srt[Math.min(n - 1, Math.floor(p * n))];
    const mean = (cash * cashRet + hold.reduce((t, x) => t + x.amount * (x.expected_gross - x.cost), 0)) / A;      // exact: the sum of the table's own averages, without the luck of the draws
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
  // What buying costs: brokerage (at least the reader's minimum per order) plus exchange fees and Hong Kong stamp duty, one way (site/fees.js).
  // This money has to be there on the day of the purchase, so no plan may spend it on shares. x.stamp: false for funds and REITs
  const feeOf = (x) => ({ market: x.id.slice(0, 2), is_etf: x.is_etf, short_term: { stamp_duty: x.stamp !== false } });
  function buyFee(x, amount, s) {
    if (!(amount > 0) || !FE()) return 0;
    const f = s || FE().get(feeOf(x));
    return Math.max(f.minComm, f.brokerage * amount) + f.exchange * amount;
  }
  // costs of the reader's own instead of the nightly run's, when they were changed
  function ownCost(x) {
    if (!(x.amount > 0) || !FE() || FE().isDefault(feeOf(x))) return x.cost;
    const r = feeOf(x);
    return x.cost + FE().roundTrip(r, null, x.amount).pct - FE().roundTrip(r, FE().defaults(r), x.amount).pct;
  }
  function executable(P, A, fill) {
    let budget = A;
    const fees = P.positions.map((x) => (FE() ? FE().get(feeOf(x)) : null)), fee = (i, amount) => buyFee(P.positions[i], amount, fees[i]);
    const secAmt = {};
    const rows = P.positions.map((x, i) => {
      const lot = x.lot || 1, lotValue = x.price * lot, cap = x.cap || P.max_weight;
      let lots = Math.round((x.weight * A) / lotValue);
      const secCap = (x.group_cap || P.sector_cap || 1) * A, sec = x.group || (x.sector === "Mixed / unclear" ? "u:" + x.id : x.sector);
      while (lots > 0 && (lots * lotValue > cap * A * 1.0001 || lots * lotValue + fee(i, lots * lotValue) > budget || (secAmt[sec] || 0) + lots * lotValue > secCap * 1.0001)) lots--;
      const amount = lots * lotValue;
      budget -= amount + fee(i, amount);
      secAmt[sec] = (secAmt[sec] || 0) + amount;
      return Object.assign({}, x, { i, cap, lots, shares: lots * lot, amount, lotValue, needFull: lotValue / Math.min(x.weight, cap) });
    });
    if (fill) {
      // must buy: spend what is left one lot at a time, each time on the lot that is best for the SAME
      // objective the optimizer uses (Eq 68): expected return after costs minus (1 / 2f) x portfolio variance.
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
        const left = A - rows.reduce((t, x, i) => t + x.amount + fee(i, x.amount), 0);
        const gAmt = {};
        rows.forEach((x) => { gAmt[gkey(x)] = (gAmt[gkey(x)] || 0) + x.amount; });
        let best = -1;
        // tiers: stay within each holding's and each group's normal limit if any lot fits, then 2x, then 3x, then anything
        for (const tier of [1, 2, 3, Infinity]) {
          let bestGain = -Infinity;
          for (let c = 0; c < k; c++) {
            if (rows[c].lotValue + fee(c, rows[c].amount + rows[c].lotValue) - fee(c, rows[c].amount) > left || (rows[c].amount + rows[c].lotValue) / A > tier * rows[c].cap + 1e-9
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
    rows.forEach((x, i) => { x.fee = fee(i, x.amount); x.cost = ownCost(x); });
    return rows;
  }
  // the smallest amount from A upwards with which every suggested holding can be bought (tried with the same rounding and limits as
  // the page; steps of 5%, shown with 2 figures); null when 100 times as much isn't enough either
  function amountForAll(P, A, fill) {
    for (let k = 1; k < 96; k++) {
      const x = A * Math.pow(1.05, k), mag = Math.pow(10, Math.floor(Math.log10(x)) - 1), a = Math.ceil(x / mag - 1e-9) * mag;
      if (executable(P, a, fill).every((y) => y.shares > 0)) return a;
    }
    return null;
  }
  // the bad cases of a mix in words, [Pro, Plain]. s: simulate(). Two different things that are easily mixed up: where the worst
  // 1 in 100 futures begin (the table), and how bad they are on average. No loss there: that is said, never "a loss of -264"
  function badCases(s, A, cur) {
    const m = (x) => `<b>${money(Math.abs(x), cur, 0)}</b>`, v = A * s.var_95, e = A * s.es_99, q = A * s.quantiles["0.01"], res = (x, k) => (x < 0 ? (k ? "a loss of about " : "a loss of ") : (k ? "a gain of about " : "a gain of ")) + m(x);
    return [`${v > 0 ? `95% VaR (1 in 20): a loss of ${m(v)} or more` : `95% VaR (1 in 20): no loss expected, the 5th percentile is ${res(-v)}`}. 99% level (1 in 100): the 1st percentile is ${res(q)}; the average of the outcomes below it (99% expected shortfall) is ${res(-e)}.`,
      `${v > 0 ? `In a bad case (1 in 20) you could lose about ${m(v)} or more.` : `Even in a bad case (1 in 20) no loss is expected: it ends with ${res(-v, 1)} or less.`} The worst 1 in 100 futures start at ${res(q, 1)}; their average is ${res(-e, 1)}.`];
  }
  // ---- when to buy and sell, from which day the prices are, and what Quick trades says about the names right now
  // the day of the purchase (today while the market can still trade, else the next trading day) and the day to sell, days trading days later
  function planDates(market, days, now) {
    const C = window.CALENDAR, s = window.LIVE.session(market, new Date(now || Date.now())), step = (d) => { do d = new Date(Date.parse(d) + 864e5).toISOString().slice(0, 10); while (C.closed(d, market)); return d; };
    const buy = !C.closed(s.date, market) && ["before", "pre", "regular", "lunch"].includes(s.name) ? s.date : step(s.date);
    let sell = buy;
    for (let i = 0; i < days; i++) sell = step(sell);
    return { buy, sell };
  }
  // the day(s) of the plan's prices. Plans from before the engine wrote the day: the list has it, for the same price
  function priceDays(hold) {
    const day = (x) => { const y = x.price_date ? null : window.SITE && window.SITE.row(x.id); return x.price_date || (y && Math.abs(y.p / x.price - 1) < 1e-9 ? y.pd : null); };
    const ds = [...new Set(hold.map(day))].filter(Boolean).sort();
    return ds.length ? [ds[0], ds[ds.length - 1]] : null;
  }
  // the same shares at the newest prices. quotes: LIVE.quotes(market); null when nothing newer has come in
  function costNow(hold, A, quotes, ses) {
    const C = window.PAGECORE;
    let sum = 0, newer = 0, at = null;
    for (const x of hold) {
      const y = window.SITE.row(x.id), q = quotes && quotes.q[x.id], z = y && q && !q.stale ? C.rowPrice(y, q, null, ses) : null, live = z && z.kind !== "close" && z.price > 0;
      if (live) { newer++; if (!at || q.time > at.time) at = q; }
      const amount = x.shares * (live ? z.price : x.price);
      x.now = { price: live ? z.price : x.price, lotValue: (live ? z.price : x.price) * (x.lot || 1) };
      sum += amount + buyFee(x, amount);
    }
    if (!newer) return null;
    const over = sum - A, drop = over > 0 ? hold.filter((x) => x.now.lotValue >= over).sort((a, b) => a.now.lotValue - b.now.lotValue)[0] || null : null;
    return { sum, over, newer, at: at.at, drop };
  }
  // the parts that need the live files: filled in after the plan is on the page, and again whenever new prices or scores come in
  async function fillNow(out, plan) {
    const { hold, A, cur, short } = plan, m = state.market, here = () => document.body.contains(out) && out._plan === plan;
    const now = out.querySelector("#iv-now"), qk = out.querySelector("#iv-quick");
    if (now) {
      const c = costNow(hold, A, await window.LIVE.quotes(m), window.LIVE.session(m));
      if (!here()) return;
      const lot = m === "HK" ? "board lot" : "share", v = (x) => money(x, cur, 0);
      now.innerHTML = !c ? "" : c.over > 0
        ? L.p(`At the latest prices (${esc(c.at)}) the same quantities cost <b>${v(c.sum)}</b> including purchase costs, ${v(c.over)} above the budget${c.drop ? `. One ${lot} less of ${esc(c.drop.symbol)} brings it back within the budget` : ""}.`, `At the newest prices (${esc(c.at)}) the same shares cost <b>${v(c.sum)}</b> with the buying fees. That's ${v(c.over)} more than you have${c.drop ? `, so buy one ${lot} less of ${esc(c.drop.symbol)}` : ", so buy a little less"}.`, "small flag")
        : L.p(`At the latest prices (${esc(c.at)}) the same quantities cost ${v(c.sum)} including purchase costs: within the budget.`, `At the newest prices (${esc(c.at)}) the same shares cost ${v(c.sum)} with the buying fees. Your money is still enough.`, "small");
    }
    if (!short || !qk) return;
    let LS = null;
    try { await window.SITE.need("lists"); LS = window.LIVESCORE; await LS.load([m]); } catch (e) { LS = null; }
    if (!here()) return;
    const g = new Map(hold.map((x) => [x.id, LS && LS.row(x.id)])), n = { Buy: 0, Watch: 0, Avoid: 0 };
    g.forEach((y) => { if (y && y.v in n) n[y.v]++; });
    out.querySelectorAll("[data-qt]").forEach((el) => { const y = g.get(el.dataset.qt) || (LS && LS.row(el.dataset.qt)); el.innerHTML = y && isNum(y.g) ? `<b>${y.g}</b> ${LS.pill(y.v, m)}` : '<span class="muted">–</span>'; });
    const all = n.Buy + n.Watch + n.Avoid, count = `${n.Buy} Buy, ${n.Watch} Watch, ${n.Avoid} Avoid`;
    qk.innerHTML = !all ? L.p("Quick-trade labels are unavailable at the moment, so this plan is not checked against them.", "The quick-trade labels can't be loaded right now, so this plan isn't checked against them.", "small flag")
      : n.Avoid ? L.p(`<b>Quick trades labels ${n.Avoid} of these ${all} ${noun(all)} Avoid now</b> (${count}). The plan picks the best mix for the holding period; the label judges the entry at this moment. Where they disagree, holding cash is the more cautious choice.`,
          `<b>Quick trades says Avoid for ${n.Avoid} of these ${all} ${noun(all)} right now</b> (${count}). This plan looks for the best mix for your holding time. The label says whether this is a good moment to buy. When they disagree, keeping cash is the more careful choice.`, "small flag")
      : L.p(`Quick-trade labels now: ${count}.`, `What Quick trades says about them now: ${count}.`, "small");
  }
  function horizonTable(d, A, cur, now) {      // now: the simulation of the plan on the page, so its row shows the same numbers
    // gain / loss in money for every holding period, each with its own fully invested portfolio
    const minus = [], plus = [];
    const rows = ["1", "3", "5", "21", "252"].map((h) => {
      const P = d.horizons[h] && d.horizons[h].profiles[state.profile] && d.horizons[h].profiles[state.profile].forced;
      if (!P || !P.positions || !P.positions.length) return `<tr><td>${HORIZON_NAME[h]}</td><td colspan="4" class="muted">${L("not available", "not available")}</td></tr>`;
      const ex = executable(P, A, true), hold = ex.filter((x) => x.shares > 0);
      const s = h === state.horizon && now ? now : simulate(hold, P.corr || [], d.horizons[h].cash_return, A);
      (s.expected < 0 ? minus : plus).push(HORIZON_NAME[h].toLowerCase());
      return `<tr class="${h === state.horizon ? "plain" : ""}"><td>${HORIZON_NAME[h]}</td><td class="num ${cls(s.expected)}"><b>${money(A * s.expected, cur, 0)}</b></td>
        <td class="num">${money(A * s.quantiles["0.1"], cur, 0)} to ${money(A * s.quantiles["0.9"], cur, 0)}</td><td class="num">${pct(s.prob_gain, 0)}</td><td class="num ${cls(-s.var_95)}">${money(-A * s.var_95, cur, 0)}</td></tr>`;
    }).join("");
    // which periods lose on average is read from the rows, not assumed
    const say = minus.length ? [`Negative expected P&amp;L at: ${minus.join(", ")}. There, transaction costs exceed the expected gain.`, `The average is a loss for: ${minus.join(", ")}. There, the trading costs are bigger than the expected gain.`]
      : plus.length ? ["The expected P&amp;L is positive at every horizon shown; at short horizons it is small relative to the range of outcomes.", "The average is a gain for every holding time shown here. For short times it is small compared with how far the result can swing."] : ["", ""];
    return `<div class="card"><h2>${L(`Fully invested ${money(A, cur, 0)}: P&amp;L by holding period`, `If you must invest ${money(A, cur, 0)}: gain or loss by holding period`)}</h2>
      <div style="overflow:auto"><table class="small"><thead><tr>${TH("Holding period", "Hold for", false)}${TH("Expected P&amp;L", "Average gain or loss")}${TH("80% interval", "8 in 10 chance between")}${TH("P(gain)", "Chance of a gain")}${TH("95% VaR", "Bad case (1 in 20)")}</tr></thead><tbody>${rows}</tbody></table></div>
      ${L.p(`Net of transaction costs (buy now, sell at the end), for the optimal fully invested portfolio at each horizon (${esc(state.profile)} profile). ${say[0]}`, `After trading costs (buy now, sell at the end), for the best mix that invests everything for each holding time (${esc(state.profile)} profile). ${say[1]}`, "small muted")}</div>`;
  }

  function render(d, cur) {
    const out = document.getElementById("iv-out");
    if (!d) { out.innerHTML = `<div class="card">${window.PAGECORE.gone("Portfolio proposals", "Portfolio suggestions")}</div>`; return; }
    const H = d.horizons[state.horizon], P0 = H && H.profiles[state.profile];
    const P = P0 && state.mustBuy && P0.forced && P0.forced.positions && P0.forced.positions.length ? P0.forced : P0;
    const A = state.amount[state.market];
    if (!P) { out.innerHTML = `<div class="card"><p class="muted">${L("No proposal available for this selection.", "No suggestion available for this choice.")}</p></div>`; return; }
    const short = state.horizon !== "252", brief = +state.horizon <= 5;      // brief: as long as a quick trade
    if (!P.positions.length) {
      const hz = esc(HORIZON_NAME[state.horizon].toLowerCase());
      out.innerHTML = `<div class="card plain"><h2>${L("Proposal: hold cash", "Suggestion: keep it in cash")}</h2><p>${window.WORDS ? window.WORDS.show(P.note || "") : esc(P.note || "")}</p>
        ${short ? L.p(`This is expected at short horizons: net of transaction costs, the typical stock's expected return over ${hz} is below its round-trip cost. Consider a longer holding period.`, `This is normal over short periods: the typical stock's expected gain over ${hz} is smaller than what it costs to buy and sell it. Try a longer holding time.`, "small") : ""}
        ${!state.mustBuy ? L.p("To see the best fully invested allocation anyway, select “Fully invested” above; its expected return is below the cash return.", 'Want to see the best mix anyway? Tick "I must invest the whole amount" above. The site expects it to do worse than cash.', "small") : ""}</div>` + footer();
      return;
    }
    const rows = executable(P, A, state.mustBuy), hold = rows.filter((x) => x.shares > 0), skipped = rows.filter((x) => x.shares === 0);
    const gTot = {};
    hold.forEach((x) => { const g = x.group || x.sector; gTot[g] = (gTot[g] || 0) + x.amount; });
    const overCap = hold.filter((x) => x.amount / A > x.cap * 1.0001 || gTot[x.group || x.sector] / A > (x.group_cap || P.sector_cap || 1) * 1.0001);
    // the same limits in both wordings
    const capText = state.universe === "stocks" ? `${pct(P.max_weight, 0)} per stock` : state.universe === "etfs" ? `${pct(P.etf_max_weight, 0)} per ETF` : `${pct(P.max_weight, 0)} per stock, ${pct(P.etf_max_weight, 0)} per ETF`;
    const invested = hold.reduce((t, x) => t + x.amount, 0), cash = A - invested, fees = hold.reduce((t, x) => t + x.fee, 0);
    const feeWord = state.market === "HK" ? ["brokerage, exchange fees, stamp duty", "broker, exchange and stamp duty"] : ["brokerage and exchange fees", "broker and exchange"];
    const all = skipped.length ? amountForAll(P, A, state.mustBuy) : null;
    const s = simulate(hold, P.corr || [], H.cash_return, A), bads = badCases(s, A, cur);
    const rs = riskShares(hold, P.corr || []);
    const pd = priceDays(hold), days = pd && (pd[0] === pd[1] ? L.date(pd[1], { year: 1 }) : `${L.date(pd[0], { year: 1 })} to ${L.date(pd[1], { year: 1 })}`), dayText = !pd ? ["", ""] : [` Prices: official closes of <b>${days}</b>.`, ` The plan counts with the closing prices of <b>${days}</b>.`];
    const secs = {};
    hold.forEach((x, j) => { secs[x.sector] = (secs[x.sector] || 0) + x.amount; x.risk = rs.shares[j]; });
    const sectors = Object.entries(secs).sort((a, b) => b[1] - a[1]);
    const nSectors = new Set(hold.map((x) => x.group || (x.sector === "Mixed / unclear" ? "u:" + x.id : x.sector))).size;
    const m = (x) => money(x, cur, 0), hkm = state.market === "HK", unit = hkm ? "board lot" : "share", unitT = hkm ? T("board_lot", "board lot", "board lot") : "share", hz = esc(HORIZON_NAME[state.horizon].toLowerCase());
    const many = nSectors > 1, secT = T("sector", many ? "sectors" : "sector", many ? "kinds of business (sectors)" : "kind of business (sector)");
    const secWord = state.universe === "stocks" ? [secT, secT] : many ? ["sectors or fund types", "different kinds of investment"] : ["sector or fund type", "kind of investment"];
    const res = `<b class="${cls(s.expected)}">${m(A * s.expected)}</b>`, q10 = `<b>${m(A * s.quantiles["0.1"])}</b>`, q90 = `<b>${m(A * s.quantiles["0.9"])}</b>`;
    out.innerHTML = `
      <div class="card plain"><h2>${L("Portfolio summary", "In plain words")}</h2>
        ${hold.length === 0 ? L.p(`<b>${m(A)} is insufficient for one ${unitT} of any proposed ${noun(1)} within the concentration limits</b> (${capText}). ${all ? `All ${rows.length} proposed ${noun(2)} fit from about <b>${m(all)}</b>.` : ""}${state.universe === "stocks" ? " For smaller amounts, a low-cost index ETF is a simpler way to diversify: select “ETFs only” above." : ""}`,
            `<b>${m(A)} is not enough to buy even one ${unitT} of the suggested ${noun(2)} within the safety limits</b> (${capText}). ${all ? `All ${rows.length} suggested ${noun(2)} fit from about <b>${m(all)}</b>.` : ""}${state.universe === "stocks" ? ' With a smaller amount, a low-cost index ETF is a simpler way to spread your money: choose "ETFs only" above.' : ""}`) + (!state.mustBuy ? L.p("Selecting “Fully invested” above deploys the amount anyway, above the limits.", 'You can also tick "I must invest the whole amount" above. The site then goes above the safety limits: more money in fewer places, so more risk.', "small") : "") : `
        ${brief ? `<div id="iv-quick" aria-live="polite">${L.p("Checking the quick-trade labels …", "Checking what Quick trades says …", "small muted")}</div>` : ""}
        ${L.p(`Buy <b>${hold.length} ${noun(hold.length)}</b> for about <b>${m(invested)}</b> across <b>${nSectors} ${secWord[0]}</b>, with <b>${m(cash)}</b> in cash${fees >= 0.5 ? `, of which about ${m(fees)} covers the purchase costs (${feeWord[0]})` : ""}.
            Over ${hz}, the expected P&amp;L on the full ${m(A)} is ${res} (${pct(s.expected, 2, true)}, net of transaction costs).
            80% of simulated outcomes lie between ${q10} and ${q90}; the probability of a gain is <b>${pct(s.prob_gain, 0)}</b>.
            ${bads[0]}`,
          `Buy <b>${hold.length} ${noun(hold.length)}</b> for about <b>${m(invested)}</b> across <b>${nSectors} ${secWord[1]}</b>, and keep <b>${m(cash)}</b> in cash${fees >= 0.5 ? `. About ${m(fees)} of it pays the buying fees (${feeWord[1]})` : ""}.
            Over ${hz}, the average expected result for your whole ${m(A)} is ${res} (${pct(s.expected, 2, true)}, after trading costs).
            In 8 out of 10 simulated futures it ends between ${q10} and ${q90}; the chance of a gain is <b>${pct(s.prob_gain, 0)}</b>.
            ${bads[1]}`)}
        ${L.p(`Figures refer to the executable portfolio after rounding to whole ${unit}s. Effective number of independent bets: about <b>${rs.enb.toFixed(1)}</b>.${dayText[0]}`, `These numbers are for what you can actually buy after rounding to whole ${unit}s. The holdings behave like about <b>${rs.enb.toFixed(1)}</b> separate bets.${dayText[1]}`, "small")}
        <div id="iv-now" aria-live="polite"></div>
        ${state.mustBuy && s.expected < H.cash_return ? L.p(`Under the fully-invested constraint this is the best available allocation, but over ${hz} its expected return is below the cash return (${pct(H.cash_return, 2, true)}).`, `Because you must invest, the site picked the best mix it could find. But over ${hz} its average result is lower than simply keeping cash (${pct(H.cash_return, 2, true)}).`, "small flag") : ""}
        ${overCap.length ? (([n, holds, one]) => L.p(`To deploy the full budget, ${n} holding${holds} ${one ? "exceeds" : "exceed"} the normal limit per holding or per sector (${capText}; ${hkm ? "board lots are large" : "single shares are expensive"} relative to the budget), so the portfolio is more concentrated and riskier.`, `To spend the whole budget, ${n} holding${holds} ${one ? "goes" : "go"} above the usual limit per holding or per sector (${capText}; ${hkm ? "board lots are large" : "single shares are expensive"} compared with your budget). So this mix puts more money in fewer places and is riskier.`, "small flag"))([overCap.length, overCap.length === 1 ? "" : "s", overCap.length === 1]) : ""}
        ${(P.relaxed || []).length ? (() => { const w = P.relaxed.map((t) => (window.WORDS ? window.WORDS.tr(t) : [t, t])); return L.p(`Limits relaxed: ${esc(w.map((x) => x[0]).join("; "))}.`, `Safety limits loosened: ${esc(w.map((x) => x[1]).join("; "))}.`, "small flag"); })() : ""}`}
        ${skipped.length && hold.length ? L.p(`${skipped.length} of the ${rows.length} proposed ${noun(2)} ${skipped.length === 1 ? "is" : "are"} left out at ${m(A)}: one ${unit} costs more than its part of this plan, or a limit (${capText}) leaves no room. ${all ? `All ${rows.length} fit from about ${m(all)}.` : ""}`, `${skipped.length} of the ${rows.length} suggested ${noun(2)} ${skipped.length === 1 ? "is" : "are"} left out with ${m(A)}: one ${unit} costs more than its part of this plan, or a limit (${capText}) leaves no room for it. ${all ? `All ${rows.length} fit from about ${m(all)}.` : ""} The numbers above are for what you can buy now.`, "small flag") : ""}
        ${L.p("Hold-rated securities can still belong in a diversified portfolio: their expected return is about the normal market return. Securities rated Reduce or Avoid, and all leveraged, inverse or covered-call ETFs, are never proposed. An ETF may carry a larger weight than a single stock because it is already diversified. Not personal advice.", "Holdings rated Hold can still belong in a spread-out portfolio: they're expected to earn about a normal market return. Anything rated Reduce or Avoid, and every leveraged, inverse or covered-call ETF, is never suggested. One ETF may take a bigger share than one stock because it already holds many companies. This is not personal advice.", "small muted")}</div>
      <div class="card"><h2>${L("Proposed allocation", "What to buy")}</h2><div style="overflow:auto"><table class="small stack alloc">
        <thead><tr><th>${state.universe === "etfs" ? "ETF" : state.universe === "both" ? "Stock / ETF" : "Stock"}</th><th>${state.universe === "stocks" ? L("Sector", "Kind of business") : L("Sector / fund type", "Kind of business or fund")}</th><th>${brief ? L("1-year rating", "Rating for a year") : "Rating"}</th>${brief ? `<th>${L("Quick trade now", "Quick trade now")}</th>` : ""}${TH("Quantity", "Buy")}${TH("Amount", "Amount")}${TH("Weight", "Of your money")}${TH("Expected net return", "Expected over the period")}${TH("Risk contribution", "Share of the risk")}</tr></thead>
        <tbody>${rows.map((x) => `<tr class="click" data-id="${esc(x.id)}"><td><a href="#/stock/${encodeURIComponent(x.id)}"><b>${esc(x.symbol)}</b></a>${x.is_etf ? ' <span class="tag">ETF</span>' : ""} <span class="muted">${esc(x.name)}</span></td>
          <td>${esc(x.sector)}${x.sector_source && x.sector_source.startsWith("estimated") ? ` <span class="muted"${L.attr("title", "Sector estimated from company reports", "Our estimate, from the company's reports")}>(est.)</span>` : ""}<div class="muted" style="font-size:12px">${window.SIMPLE ? window.SIMPLE.holdingReason(x, H.days) : ""}</div></td><td>${esc(x.rating)}</td>${brief ? `<td data-qt="${esc(x.id)}"><span class="muted">…</span></td>` : ""}
          <td class="num">${x.shares > 0 ? x.shares.toLocaleString() + (x.shares === 1 ? " share" : " shares") + (x.lot > 1 ? ` (${x.lots} lot${x.lots > 1 ? "s" : ""})` : "") : `<span class="muted">${L("not executable", "skip")}: 1 ${x.lot > 1 ? "lot" : "share"} = ${m(x.lotValue)}</span>`}</td>
          <td class="num">${m(x.amount)}</td><td class="num">${pct(A > 0 ? x.amount / A : 0, 1)}</td>
          <td class="num ${cls(x.expected_gross - x.cost)}">${pct(x.expected_gross - x.cost, 2, true)}</td><td class="num">${x.shares > 0 ? pct(x.risk, 0) : ""}</td></tr>`).join("")}
          <tr><td><b>Cash</b></td><td></td><td></td>${brief ? "<td></td>" : ""}<td></td><td class="num">${m(cash)}</td><td class="num">${pct(A > 0 ? cash / A : 0, 1)}</td><td class="num">${pct(H.cash_return, 2, true)}</td><td></td></tr></tbody>
      </table></div>${L.p("Expected net return: over the holding period, after transaction costs. Risk contribution: the holding's share of portfolio variance (Eq 69).", '"Expected over the period" is after trading costs. "Share of the risk" is how much of the ups and downs come from that holding (Eq 69).', "small muted")}</div>
      ${hold.length ? `<div class="grid g2">
        <div class="card"><h2>${L("Sector allocation", "Spread across kinds of business")}</h2>${sectors.map(([k, v]) => `<div class="small" style="display:flex;justify-content:space-between"><span>${esc(k)}</span><span>${pct(v / A, 1)} ${L("of capital", "of your money")}</span></div>
          <div class="bar" style="margin-bottom:6px"><span style="width:${Math.min(100, v / Math.max(invested, 1e-9) * 100).toFixed(1)}%"></span></div>`).join("")}
          ${(() => { const lim = `${state.universe !== "etfs" ? `${pct(P.sector_cap, 0)} per sector, ` : ""}${state.universe !== "stocks" ? `${pct(P.etf_group_cap, 0)} per fund type, ` : ""}${capText}`;
            return L.p(`Concentration limits: ${lim}. US sectors follow the SEC's industry codes, corrected for well-known companies whose old code misleads; Hong Kong sectors are estimated from company reports.`, `The most allowed in one place: ${lim}. US sectors use the official industry codes, corrected for well-known companies whose old code is misleading; Hong Kong sectors are our estimate from company reports.`, "small muted"); })()}</div>
        <div class="card"><h2>${L(`Outcome distribution for ${m(A)}`, `Range of outcomes for ${m(A)}`)}</h2><table class="small"><tbody>
          ${[["0.01", "1st percentile (1 in 100 ends lower)", "Very bad: 1 in 100 ends lower than this"], ["0.05", "5th percentile (1 in 20 ends lower)", "Bad: 1 in 20 ends lower"], ["0.1", "10th percentile (1 in 10 ends lower)", "Poor: 1 in 10 ends lower"], ["0.5", "Median", "Middle"], ["0.9", "90th percentile (1 in 10 ends higher)", "Good: 1 in 10 ends higher"], ["0.95", "95th percentile (1 in 20 ends higher)", "Very good: 1 in 20 ends higher"]]
            .map(([q, a, b]) => `<tr><td>${L(a, b)}</td><td class="num ${cls(s.quantiles[q])}">${m(A * s.quantiles[q])}</td><td class="num muted">${pct(s.quantiles[q], 1, true)}</td></tr>`).join("")}
          </tbody></table>${L.p("Correlated Student-t (fat-tailed) simulation of the holdings (Eq 70), net of transaction costs; cash earns the risk-free rate.", "A simulation of all the holdings together. It knows which ones tend to move together, and that extreme days happen more often than you'd think (Eq 70). After trading costs; cash earns the safe interest rate.", "small muted")}</div>
      </div>` : ""}` + (hold.length && window.SIMPLE ? window.SIMPLE.howToBuy(state.market, cur, H.days, short ? planDates(state.market, H.days) : null) : "") + (state.mustBuy ? horizonTable(d, A, cur, s) : "") + footer();
    out._plan = null;
    if (hold.length) { const plan = out._plan = { hold, A, cur, short: brief }; fillNow(out, plan).catch(() => { /* the plan stands without them */ }); }
  }
  function footer() {
    return `<div class="card small">${L(`<b>Holding period and signal-to-noise:</b> over a day or a week, returns are close to random and transaction costs are large relative to the expected gain, so short-horizon proposals are often small or entirely cash. Over a year, the expected return can outweigh the noise. See the <a href="#/track">Track record</a> page for the historical accuracy by horizon.`,
      `<b>Why the holding time matters:</b> over a day or a week, prices move mostly at random, and trading costs are large compared with the expected gain. So short-term suggestions are often small or all cash. Over a year, the expected gain has time to outweigh the random moves. See the <a href="#/track">Track record</a> page for how accurate each holding time has been.`)}</div>`;
  }

  // ------------------------------------------------------------------ track record: short horizons
  function shortTrack(mm) {
    const sh = mm && mm.short;
    if (!sh || !sh.horizons || !Object.keys(sh.horizons).length) return `<p class="muted">${L("Short-horizon results become available after the next nightly update.", "The short-term results appear after the next nightly update.")}</p>`;
    const rows = ["1", "3", "5", "21"].filter((h) => sh.horizons[h]).map((h) => {
      const x = sh.horizons[h], ic = x.ic || {}, ls = x.long_short || {};
      return `<tr><td>${esc(HORIZON_NAME[h])}</td><td>${(x.selected || []).length ? x.selected.map((k) => window.WORDS.signal(k)).join("; ") : L("none", "none")}</td>
        <td class="num">${isNum(ic.mean_ic) ? ic.mean_ic.toFixed(3) : "–"} ${isNum(ic.t_nw) ? "(t = " + ic.t_nw.toFixed(1) + ")" : ""}</td>
        <td class="num">${isNum(x.direction_hit_rate) ? pct(x.direction_hit_rate, 1) : L("no view", "no opinion")}</td><td class="num">${pct(x.r2_oos, 2)}</td><td class="num">${pct(x.calibration_slope, 0)}</td>
        <td class="num">${isNum(ls.gross_mean) ? pct(ls.gross_mean, 2, true) + " → " + pct(ls.net_mean, 2, true) : "–"}</td></tr>`;
    }).join("");
    return `${L.p("Walk-forward results: for each horizon, the model was applied to years not used in its estimation. Directional accuracy: share of correct calls on whether a stock outperforms or underperforms the average stock (50% = random). Model weight: the shrinkage applied to the forecast; 0% when the model has no validated skill.",
        "In plain words: for each holding time, the model was replayed on the last few years, which it had not seen. \"Right direction\" is how often it correctly said whether a stock would beat or trail the average stock (50% = a coin flip). \"How much we use it\" is how much the forecast relies on the model; it is 0% when the model could not prove itself.", "small")}
      <div style="overflow:auto"><table class="small stack"><thead><tr><th>${L("Horizon", "Holding time")}</th><th>${L("Signals with t &gt; 3", "Clues that passed the strict test (t &gt; 3)")}</th>${TH("Information coefficient (IC)", "Match between forecast and result (IC)")}${TH("Directional accuracy", "Right direction")}${TH("Out-of-sample R²", "Share of the moves it explained (R²)")}${TH("Model weight", "How much we use it")}${TH("Top-minus-bottom decile per period: gross → net", "Best 10% minus worst 10%, per period: before → after costs")}</tr></thead>
      <tbody>${rows}</tbody></table></div>`;
  }

  // ------------------------------------------------------------------ track record: pooled accuracy of the short-term ranges
  function rangeTrack(mm) {
    const ra = mm && mm.range_accuracy;
    if (!ra || !Object.keys(ra).length) return "";
    const rows = [];
    [["stocks", "Stocks"], ["etfs", "ETFs"]].forEach(([k, lab]) => ["1", "5"].forEach((h) => {
      const x = (ra[k] || {})[h];
      if (x) rows.push(`<tr><td>${lab}, ${h === "1" ? L("1 day", "next day") : "1 week"}</td><td class="num">${x.n.toLocaleString()} <span class="muted">(${x.n_securities})</span></td>
        <td class="num"><b>${pct(x.inside_rate, 1)}</b></td><td class="num">${pct(x.breach_05_rate, 1)}</td><td class="num">${pct(x.breach_01_rate, 2)}</td></tr>`);
    }));
    return `<h3>${L("Calibration of the short-horizon prediction intervals", "How accurate are the short-term ranges?")}</h3>
      ${L.p("For every stock and ETF, the volatility models were estimated on earlier prices and then produced 1-day and 1-week prediction intervals for the last year of unseen days. Pooled over the whole market: a well-calibrated 80% interval contains the realized move about 80% of the time, and the 95% and 99% VaR (the 1-in-20 and 1-in-100 loss levels) are breached about 5% and 1% of the time. Rates above 5% / 1% would mean risk is understated, which matters most for leveraged positions.",
        "For every stock and ETF, the models that forecast price moves learned from older prices, and then drew next-day and 1-week ranges for the last year of days they had never seen. All results together: a good \"80% likely\" range contains the real move about 80% of the time, and the 1-in-20 and 1-in-100 loss levels are passed about 5% and 1% of the time. Higher than 5% / 1% would mean the risk is bigger than we say, which matters most if you borrow to invest.", "small")}
      <div style="overflow:auto"><table class="small"><thead><tr>${TH("Interval", "Range", false)}${TH("Test periods (securities)", "Number of tests (stocks or funds)")}${TH("Coverage of the 80% interval", "Inside the 80% range")}${TH("Breaches of the 95% VaR (target 5%)", "Past the 1-in-20 loss (aim 5%)")}${TH("Breaches of the 99% VaR (target 1%)", "Past the 1-in-100 loss (aim 1%)")}</tr></thead>
      <tbody>${rows.join("")}</tbody></table></div>
      ${L.p("Securities are correlated on large market days, so the pooled periods are not fully independent; the percentages remain unbiased averages.", "Many shares move together on big market days, so these tests are not all separate; the percentages are still the honest average.", "small muted")}`;
  }

  window.INVEST = { size, needed, sizeHTML, badCases, amountForAll, executable, buyFee, planDates, costNow, priceDays, simulate, shortTermCard, investPage, shortTrack, rangeTrack, leverageCard, wireLeverage, HORIZON_NAME, wireBudget, rowsAfterCosts, budgetRows };
})();
