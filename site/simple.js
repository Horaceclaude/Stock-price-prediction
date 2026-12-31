/* The short answer, report-card grades, value stars, a meaning for every equation's result, the "invest like a
   professional" guide and the FAQ. Every text in two wordings (site/lang.js): Pro and Plain. */
(function () {
  "use strict";
  const L = window.L;
  const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const isNum = (x) => typeof x === "number" && isFinite(x);
  const pct = (x, d = 0, sign = false) => window.METRICS.pct(x, d, sign);      // the site's one rule for percentages (site/metrics.js)
  const money = (x, c, d) => {
    if (!isNum(x)) return "–";
    const dd = d === undefined ? (Math.abs(x) < 100 ? 2 : 0) : d;
    if (Math.abs(x) < 0.5 * Math.pow(10, -dd)) x = 0;
    return (x < 0 ? "-" : "") + c + " " + Math.abs(x).toLocaleString(undefined, { minimumFractionDigits: dd, maximumFractionDigits: dd });
  };
  const big = (x, c) => {
    if (!isNum(x)) return "–";
    const a = Math.abs(x), u = a >= 1e12 ? [1e12, " trillion"] : a >= 1e9 ? [1e9, " billion"] : a >= 1e6 ? [1e6, " million"] : [1, ""];
    return (x < 0 ? "-" : "") + (c ? c + " " : "") + (a / u[0]).toFixed(u[1] ? 1 : 0) + u[1];
  };
  const T = (k, a, b) => window.PLAIN.term(k, a, b);

  // ------------------------------------------------------------------ what a reader types
  // never changed without a word: a value outside sensible limits stays in its box, a short message under the box says what is
  // allowed, and the page goes on with the value it had. o: { min, max, above (more than this), empty (what an empty box means; without
  // it a number is needed), unit, keep (the value still used, as text or [Pro, Plain]) }
  function check(text, o, bad) {
    const t = String(text == null ? "" : text).trim(), f = (x) => x.toLocaleString("en-US", { maximumFractionDigits: 6 }) + (o.unit || "");
    if (!t && !bad && "empty" in o) return { ok: true, v: o.empty };
    const v = t === "" ? NaN : Number(t), low = isNum(o.above) ? v > o.above : !isNum(o.min) || v >= o.min;
    if (isNum(v) && low && (!isNum(o.max) || v <= o.max)) return { ok: true, v };
    const lim = isNum(o.above) ? `above ${f(o.above)}${isNum(o.max) ? ` and up to ${f(o.max)}` : ""}` : isNum(o.max) ? `from ${f(isNum(o.min) ? o.min : 0)} to ${f(o.max)}` : `of ${f(o.min)} or more`;
    const k = Array.isArray(o.keep) ? o.keep : o.keep ? [o.keep, o.keep] : null;
    return { ok: false, v: null, say: [`Enter a number ${lim}.${k ? ` The calculation still uses ${k[0]}.` : ""}`, `Please type a number ${lim}.${k ? ` Until then, ${k[1]} is used.` : ""}`] };
  }
  // a short message under a box (null takes it away). bad: the value is not used
  function note(inp, say, bad) {
    const at = inp.closest("label") || inp.parentElement;
    let el = at.querySelector(".field-note");
    if (!say) { if (el) el.remove(); inp.removeAttribute("aria-invalid"); return; }
    if (!el) { el = document.createElement("span"); el.className = "field-note"; el.setAttribute("role", "status"); at.append(el); }
    el.innerHTML = L(say[0], say[1]); el.classList.toggle("bad", !!bad);
    if (bad) inp.setAttribute("aria-invalid", "true"); else inp.removeAttribute("aria-invalid");
  }
  // reads a box: { ok, v }. quiet: while someone is still typing no message appears, but an old one goes away when it is right again
  function field(inp, o, quiet) {
    const c = check(inp.value, o, !!(inp.validity && inp.validity.badInput));
    if (c.ok) note(inp, null); else if (!quiet) note(inp, c.say, true);
    return c;
  }

  // ------------------------------------------------------------------ the price a calculation starts from: the one in the page's header
  // { price, live, day, when: [Pro, Plain] }; live: false = the last official close (the only one the nightly forecasts know)
  const longDay = (iso) => { const t = Date.parse(iso + "T12:00:00Z"); return isFinite(t) ? L.date(iso, { year: 1 }) : String(iso || ""); };
  const lastClose = (r) => { const d = longDay(r.price_date); return { price: r.price, live: false, day: r.price_date, when: [`official close of ${d}`, `last closing price, ${d}`] }; };
  function fromHeader(r, p) {
    if (!p || !(p.price > 0) || p.kind === "close" || (p.kind === "last" && !p.at)) return lastClose(r);
    const at = p.at, w = { live: [`latest delayed quote, ${at}`, `latest price, a little late, ${at}`], lunch: [`last trade before the lunch break, ${at}`, `last price before the lunch break, ${at}`], prov: [`provisional close, ${at}`, `closing price, not final yet, ${at}`],
      last: [`last good price, ${at}`, `last good price, ${at}`], pre: [`pre-market price, ${at}`, `price before the opening, ${at}`], post: [`after-hours price, ${at}`, `price after the closing, ${at}`] }[p.kind] || [`price of ${at}`, `price of ${at}`];
    return { price: p.price, live: true, day: p.date, when: w };
  }
  async function priceNow(r, fresh) {
    const LV = window.LIVE, C = window.PAGECORE;
    if (!LV || !C) return lastClose(r);
    try { const q = await LV.quote(r, fresh); return q ? fromHeader(r, C.shown(r, q, null, null, LV.session(r.market))) : lastClose(r); } catch (e) { return lastClose(r); }
  }

  // draws a chart again when its place gets much wider or narrower (a phone that is turned), so that its letters keep their size
  function onWidth(el, fn) {
    if (el._width) removeEventListener("resize", el._width);
    let w = el.clientWidth;
    el._width = () => { if (!document.body.contains(el)) { removeEventListener("resize", el._width); return; } if (el.clientWidth && Math.abs(el.clientWidth - w) > 40) { w = el.clientWidth; fn(); } };
    addEventListener("resize", el._width);
  }

  // ------------------------------------------------------------------ grades and stars
  function grade(frac) {
    if (!isNum(frac)) return "–";
    return frac >= 0.8 ? "A" : frac >= 0.65 ? "B" : frac >= 0.5 ? "C" : frac >= 0.35 ? "D" : "F";
  }
  const SECTION_SHORT = {
    "A. Valuation": ["Valuation", "Cheapness"], "B. Quality & safety": ["Financial quality", "Financial health"], "C. Profitability & growth": ["Profitability & growth", "Profits & growth"],
    "D. Momentum & market signals": ["Momentum & signals", "Trend & signals"], "E. Risk": ["Low risk", "Low risk"], "F. 1-year forecast": ["1-year forecast", "1-year outlook"],
    "A. Trend": ["Trend", "Trend"], "B. Risk": ["Low risk", "Low risk"], "C. Cost & structure": ["Cost & structure", "Cost & structure"], "D. 1-year forecast": ["1-year forecast", "1-year outlook"],
  };
  function reportCard(sc) {
    return `<div class="grades">${sc.sections.map((s) => {
      const g = grade(s.score / s.max), n = SECTION_SHORT[s.section] || [s.section, s.section];
      return `<span class="grade g-${g}" title="${esc(s.section)}: ${s.score.toFixed(1)} of ${s.max} points"><b>${g}</b> ${L(esc(n[0]), esc(n[1]))}</span>`;
    }).join("")}</div>
    <div class="muted small">${L(`Grades: A excellent, B good, C average, D weak, F poor. “Low risk: A” indicates a comparatively low-volatility security. “Valuation” compares the price with earnings, cash flow and peers; the stars below compare it with our own fair-value estimate.`,
      `Grades: A = excellent, B = good, C = average, D = weak, F = poor. "Low risk: A" means it is one of the calmer ones. "Cheapness" compares the price with profits, cash and other shares; the stars below compare it with our own estimate of what a share is worth.`)}</div>`;
  }
  // Morningstar-style: the discount needed for top marks grows with how uncertain the value estimate is
  // margin of safety for each uncertainty level: the same table as the engine's score (MARGIN_OF_SAFETY in score.py)
  const MOS = { "Low": 0.2, "Medium": 0.3, "High": 0.4, "Very high": 0.5, "Extreme": 0.75 };
  function stars(r) {
    const fv = r.fair_value || {};
    const up = isNum(fv.upside_vs_market) ? fv.upside_vs_market : fv.upside;
    if (!isNum(up) || !fv.value || up <= -1 || window.METRICS.notBelieved(r)) return null;
    // the stock's own uncertainty rating (Eq 89), the one shown in its Uncertainty badge; pages made before it
    // existed fall back to the old rule based on price swings alone
    const u = (r.scorecard || {}).uncertainty;
    const vol = ((r.forecast || {}).volatility || {}).sigma_1y;
    const [unc, D] = u && MOS[u.level] != null ? [u.level, MOS[u.level]]
      : !isNum(vol) ? ["Medium", 0.3] : vol < 0.2 ? ["Low", 0.2] : vol < 0.35 ? ["Medium", 0.3] : vol < 0.5 ? ["High", 0.4] : ["Very high", 0.5];
    const p = 1 / (1 + up);   // price as a share of value
    const n = p <= 1 - D ? 5 : p <= 1 - D / 2 ? 4 : p <= 1 + D / 2 ? 3 : p <= 1 + D ? 2 : 1;
    return { n, unc, D, gap: 1 - p, over: r.price > 0 ? r.price / fv.value - 1 : null, usual: isNum(fv.upside_vs_market) && isNum(fv.market_median_gap) ? Math.exp(-fv.market_median_gap) - 1 : null, text: "★★★★★".slice(0, n) + "☆☆☆☆☆".slice(0, 5 - n) };
  }

  // ------------------------------------------------------------------ the short answer
  function cdfAt(G, V, x) {
    if (!G || !V) return null;
    if (x < V[0]) return G[0] / 2;
    if (x >= V[V.length - 1]) return G[G.length - 1];
    for (let i = 1; i < V.length; i++) if (x < V[i]) return G[i - 1] + (G[i] - G[i - 1]) * (V[i] - V[i - 1] > 0 ? (x - V[i - 1]) / (V[i] - V[i - 1]) : 0);
    return G[G.length - 1];
  }
  const LIGHT = { good: "🟢", ok: "🟡", warn: "🟠", bad: "🔴", info: "🔵" };
  function verdictCard(r) {
    const sc = r.scorecard, fc = r.forecast, st = r.short_term || {}, H = st.horizons || {}, c = r.currency;
    const amt = r.market === "HK" ? 10000 : 1000, e = r.etf || {};
    const rows = [];      // [light, question, answer, why, row id]: question, answer and why each as [Pro, Plain]
    // 1. keep for a year
    const RA = {
      "Strong Buy": ["good", ["Yes: among the strongest candidates, within a diversified portfolio", "Yes: one of the stronger choices, as part of a spread-out portfolio"]],
      "Buy": ["good", ["Yes, within a diversified portfolio", "Yes, as part of a spread-out portfolio"]],
      "Hold": ["ok", ["Only as a small position within a diversified portfolio", "Only as a small part of a spread-out portfolio"]],
      "Reduce": ["warn", ["No: the model finds more negatives than positives", "No: the model sees more negatives than positives"]],
      "Avoid": ["bad", ["No: multiple warning signals", "No: too many warning signs"]],
    }[sc.rating] || ["info", [sc.rating, sc.rating]];
    const er = money(amt * fc.expected_total_return, c, 0), pb = pct(fc.prob_beat_cash), v95 = money(amt * fc.var_95, c, 0), am = money(amt, c, 0);
    const lim = window.PAGECORE.limited(sc) || ["", ""], dead = (sc.limits || []).some((x) => x.at_most === sc.score && x.at_most < 30) && r.traded_60 < 6;
    if (dead) RA[1] = ["No: it hardly trades, so its price and this score say little", "No: almost nobody trades it, so its price says little and you could hardly sell it again"];
    rows.push([RA[0], ["Suitable to buy and hold for about one year?", "Should I buy it to keep for about a year?"], RA[1],
      [`${lim[0] ? lim[0] + " " : ""}On ${am}: mean total return ${er} after one year; probability of outperforming cash ${pb}. 1-year 95% VaR (loss in a 1-in-20 bad year): about ${v95}.`,
       `${lim[1] ? lim[1] + " " : ""}On ${am}, the average expectation is ${er} after a year (a ${pb} chance of beating a bank deposit). In a bad year (1 in 20) it could lose about ${v95}.`]]);
    // 2. quick trade
    const w = H["5"];
    if (w) {
      // the answer and its numbers come from the Quick-trade check card (site/quicktrade.js) once the price data is in
      rows.push(["warn", ["Suitable for a quick trade (up to 5 trading days)?", "Is it good for a quick trade: is now a good moment to buy it for up to a week?"], ["Calculating…", "Checking…"],
        ["Scored 0–100 (higher is better) in the <a href=\"#qt-card\">Quick-trade check</a> below on entry timing, relative strength, odds after costs, news and downside protection. The label is set only by the score: Buy 65–100, Watch 60–64, Avoid 0–59. Buy must be earned in our test, and so far only US stocks have (not funds, not Hong Kong), at most 6 a day. Where past trades with 60 to 64 points made no money after costs, a warning stands beside Watch.",
         "Scored 0–100 (higher is better) in the <a href=\"#qt-card\">Quick-trade check</a> below: is now a good moment, is it one of the strong ones, how likely and big a gain is, the news, and how safe it is if things go wrong. The label comes only from the score: Buy 65–100, Watch 60–64, Avoid 0–59. Buy must be earned in our test, and so far only US shares have (not funds, not Hong Kong), at most 6 a day. Where past trades with 60 to 64 points made no money after costs, a warning stands beside Watch."], "qt-row"]);
    }
    // 3. borrowing
    const m21 = H["21"];
    if (e.leveraged_inverse) {
      rows.push(["bad", ["Is leverage (borrowed capital) appropriate here?", "Should I borrow money to buy it?"], ["No: the fund is already leveraged internally (borrowing or derivatives)", "No: this fund already multiplies its moves inside, with borrowed money or special contracts (derivatives)"], ["Financing it with debt would stack leverage on leverage.", "Borrowing to buy it would stack leverage on leverage."]]);
    } else if (m21 && m21.sizing && m21.sizing.sigma2 > 0) {
      const rate = r.market === "HK" ? 0.06 : 0.08;
      const kelly = (m21.expected_gross - st.round_trip_cost - rate * 21 / 252) / m21.sizing.sigma2;
      const m = st.maintenance_default || 0.25;
      const pCall = m21.lev ? cdfAt(st.lev_grid, m21.lev.low, 1 / (2 * (1 - m)) - 1) : null;
      const call = isNum(pCall) ? (pCall < 0.001 ? "under 0.1%" : "about " + pct(pCall, 1)) : "";
      rows.push([kelly < 1 ? "bad" : "warn", ["Is leverage (borrowed capital) justified?", "Should I borrow money (leverage) to buy it?"],
        kelly < 1 ? ["No: the model's expected return does not cover the financing cost and added risk", "No: on the model's numbers, borrowing doesn't pay"] : ["Only with great caution: the edge is small and losses are amplified", "Only with great care: the edge is small and losses multiply"],
        [`The excess expected return is ${kelly < 1 ? "below" : "only slightly above"} the financing cost (about ${pct(rate)} a year) plus the added risk.${call ? ` At 2× leverage, the 1-month probability of a ${T("margin_call", "margin call")} is ${call}, and losses are doubled.` : ""}`,
         `The extra gain you can expect ${kelly < 1 ? "is too small to pay" : "is just enough to pay"} for the interest (about ${pct(rate)} a year) and the extra risk.${call ? ` With 2× borrowed money, the chance of a ${T("margin_call", "margin call")} within a month is ${call}, and losses would be doubled.` : ""}`]]);
    }
    // 4. bumpiness
    const vol = (fc.volatility || {}).sigma_1y;
    if (isNum(vol)) {
      const [lv, word] = vol < 0.15 ? ["good", "Low"] : vol < 0.3 ? ["ok", "Medium"] : vol < 0.5 ? ["warn", "High"] : ["bad", "Very high"];
      const d1 = H["1"], m1 = m21 ? money(amt * m21.sigma, c, 0) : "", v1 = d1 ? money(amt * d1.var_95, c, 0) : "";
      rows.push([lv, ["How volatile is it?", "How bumpy is the ride?"], [`${word}: annualized volatility about ±${pct(vol)} (total volatility, 1-year forecast)`, `${word}: swings about ±${pct(vol)} in a typical year (total volatility, 1-year forecast)`],
        [`${m21 ? `1-month standard deviation: about ±${m1} on ${am}. ` : ""}${d1 ? `1-day 95% VaR (1 in 20 days): about ${v1}.` : ""}`,
         `${m21 ? `A typical month moves about ±${m1} on ${am}. ` : ""}${d1 ? `A bad day (1 in 20) costs about ${v1}.` : ""}`]]);
    }
    if (e.leveraged_inverse) {
      const dec = isNum(e.decay_1y) ? pct(e.decay_1y) : null;
      rows.push(["bad", ["Suitable for holding periods of months?", "Can I hold it for months?"], ["No: designed for holding periods of about one day", "No: it is built for trades of about a day"],
        dec ? [`Daily resets cost about ${dec} a year even if the index ends unchanged.`, `Resetting every day costs about ${dec} a year even if the index ends where it started.`] : ["Daily resets erode its value in volatile markets.", "Resetting every day makes it lose value in choppy markets."]]);
    }
    const two = (x, f = (y) => y) => L(f(x[0]), f(x[1]));
    // the answers can be read at a glance; the reasons open with a tap
    return `<div class="card verdict"><h2>${L("Key conclusions", "The short answer")}</h2>
      <div class="va-all">${rows.map(([l, q, a, why, id]) => `<details class="va"${id ? ` id="${id}"` : ""}><summary><span class="light" aria-hidden="true">${LIGHT[l]}</span><span class="va-t"><span class="va-q">${two(q, esc)}</span> <span class="answer">${two(a, esc)}</span></span></summary><div class="muted small">${two(why)}</div></details>`).join("")}</div>
      <p class="small muted va-tip">${L("Select a row for its reasons.", "Tap an answer to see why.")}</p></div>`;
  }
  // the grades of the 1-year score's parts and the price against the value estimate
  function gradesCard(r) {
    const sc = r.scorecard, M = window.METRICS, s = stars(r), old = M.oldScore(r), side = (x) => (Math.abs(x) < 0.005 ? "about equal to" : `about ${pct(Math.abs(x))} ${x > 0 ? "above" : "below"}`);
    // first the price against our own estimate (the number on the Company tab), then against the market's typical gap, which the stars use
    const val = !s || !isNum(s.over) ? ["", ""] : [`The price is ${side(s.over)} the fair-value estimate.${isNum(s.usual) ? ` The typical ${esc(r.market)} stock trades ${side(s.usual)} its own; relative to that, this one looks ${Math.abs(s.gap) < 0.005 ? "typically priced" : `about ${pct(Math.abs(s.gap))} ${s.gap > 0 ? "cheaper" : "more expensive"}`}. The stars use this relative figure.` : ""}`,
      `The price is ${side(s.over)} our estimate of what a share is worth.${isNum(s.usual) ? ` The typical ${r.market === "HK" ? "Hong Kong" : "US"} share trades ${side(s.usual)} its own estimate. Compared with that, this one looks ${Math.abs(s.gap) < 0.005 ? "neither cheap nor expensive" : `about ${pct(Math.abs(s.gap))} ${s.gap > 0 ? "cheaper" : "more expensive"}`}, and that is what the stars count.` : ""}`];
    return `<div class="card"><h2>${L("Section grades", "Report card")}</h2>${reportCard(sc)}
      ${s ? L.p(`<b>Price to fair value:</b> <span class="stars">${s.text}</span> ${val[0]} Its ${T("uncertainty", "uncertainty")} is <b>${esc(s.unc)}</b>, so 5 stars requires a discount of ${pct(s.D)}: the ${T("margin_of_safety", "margin of safety")} against estimation error.${s.unc === "Extreme" && s.gap > 0.5 ? ` <b>Caution:</b> a price this far below the estimate often means the market anticipates problems not yet visible in the accounts (such as bad loans or debts), so treat these stars with great caution.` : ""}`,
        `<b>Price vs our value estimate:</b> <span class="stars">${s.text}</span> ${val[1]} Because its ${T("uncertainty", "uncertainty")} is <b>${esc(s.unc)}</b>, 5 stars needs a ${pct(s.D)} discount: a ${T("margin_of_safety", "margin of safety")} in case the estimate is wrong.${s.unc === "Extreme" && s.gap > 0.5 ? ` <b>Careful:</b> a price this far below our estimate often means the market expects problems the accounts don't show yet (such as bad loans or debts), so treat these stars with great caution.` : ""}`, "small") : M.notBelieved(r) ? L.p(`<b>Price to fair value:</b> no stars. ${M.wildWhy(r)[0]}.`, `<b>Price vs our value estimate:</b> no stars. ${M.wildWhy(r)[1]}.`, "small") : ""}
      ${s && M.debtAsZero(r) ? L.p(...M.DEBT.value, "small flag") : ""}${old ? L.p(...old, "small flag") : ""}
      ${L.p("Derived only from the models and public data described on this page, without knowledge of the reader's circumstances; not personal advice.", "Based only on the models and public data described on this page. It doesn't know your situation, so it isn't personal advice.", "small muted")}</div>`;
  }

  // ------------------------------------------------------------------ a meaning for every equation's result
  // every method's result: the nightly file's, and the two this site works out itself on the "1 year" tab (Eq 61 and 62, position size)
  function results(r) {
    const out = Object.assign({}, r.equations), si = r.sizing_inputs || {}, p = (((r.scorecard || {}).sizing || {}).profiles || {}).balanced || {}, den = si.sigma2 + Math.max(si.param_var || 0, 0);
    if (out["31"] && out["31"].detail && r.is_etf) {
      const x = mix(r), d = Object.assign({}, out["31"].detail);
      if (isNum(x.merged)) { delete d["w_cross-sectional model"]; d.w_prior = x.weights.find(([k]) => k === "prior")[1]; out["31"] = Object.assign({}, out["31"], { detail: d }); }
    }
    if (!out["61"]) out["61"] = den > 0 && isNum(si.mu_excess) ? { status: "used", value: si.mu_excess / den } : { status: "not available" };
    if (!out["62"]) out["62"] = si.es99 > 0 && p.es_budget > 0 ? { status: "used", value: p.es_budget / si.es99, detail: { es_budget: p.es_budget, es_99: si.es99 } } : { status: "not available" };
    // a method counts as calculated only when it has a result: the engine also writes "used" with an empty value (56 and 77 say it in words)
    const M = window.METRICS, q = M.roe(r);
    for (const n in out) if (out[n].status === "used" && n !== "56" && n !== "77" && (out[n].value == null || Number.isNaN(out[n].value))) out[n] = Object.assign({}, out[n], { status: "not available", note: null });
    // the growth it can pay for itself is worked out from the ROE, which says nothing without shareholders' money
    if (out["9"] && out["9"].status === "used" && !q.ok && q.value !== null) out["9"] = { status: "not applicable", value: null, note: null, why: [`Return on equity is ${q.say[0]}. So there is no sustainable growth rate`, `Its return on shareholders' money is ${q.say[1]}. So we can't say how fast it could grow on its own`] };
    return out;
  }
  // the steps from the opinions to the expected return on the 1-year tab: the models mix middle results (log returns); the average is
  // higher by half of the swings squared. For funds the ranking model has no opinion: the nightly run gives its weight to the required
  // return itself, so the two are one here. { prior, half, post, total, weights: [[key, weight]], merged, parts, unused }
  // parts: every opinion that counts, { k, w: weight, view, part: weight x view }; the parts add up to post. unused: what the ranking model says
  // where it has no weight (null where it says nothing)
  function mix(r) {
    const f = r.forecast || {}, s = (f.volatility || {}).sigma_1y, w = Object.assign({}, f.view_weights), X = "cross-sectional model";
    let merged = null;
    if (r.is_etf && isNum(w[X]) && !f.alpha_cross_sectional) { merged = w[X]; w.prior = (w.prior || 0) + w[X]; delete w[X]; }
    const half = isNum(s) ? s * s / 2 : null, prior = isNum(half) && isNum(f.prior_expected_return) ? Math.log(1 + f.prior_expected_return) - half : null, al = f.alpha_cross_sectional;
    const view = { prior, [X]: isNum(prior) && isNum(al) ? prior + al : null, "ARIMA time series": (((r.equations || {})["19"]) || {}).value };
    const parts = (Object.keys(w).length ? Object.entries(w) : [["prior", 1]]).filter(([, x]) => x > 0).map(([k, x]) => ({ k, w: x, view: view[k], part: isNum(view[k]) ? x * view[k] : null }));
    return { required: f.prior_expected_return, prior, half, sigma: s, post: f.posterior_log_mean, total: f.expected_total_return, weights: Object.entries(w), merged, parts, unused: !r.is_etf && al && !(w[X] > 0) ? view[X] : null };
  }
  // behind a growth rate that nobody can keep up; the limits are those of the valuation (engine/pipeline/analyze.py): [Pro, Plain]
  const tooFast = (g) => (isNum(g) && g > 0.25 ? [" No company sustains this. The valuation uses 15% at most with the Cautious method and 25% with the Growth-friendly method.",
    " No company keeps this up. The valuation uses 15% at most with the Cautious method and 25% with the Growth-friendly method."] : ["", ""]);
  function explain(n, e, r) {
    const off = r.scorecard && r.scorecard.sizing && r.scorecard.sizing.allowed === false ? esc(r.scorecard.rating) : "";      // a rating that allows no purchase
    const W = window.WORDS, v = e.value, d = e.detail || {}, c = r.currency, P = (x, k = 0, s = false) => pct(x, k, s);
    const M = window.METRICS;
    if (e.why) return M.say(e.why) + ".";
    if (n === 76 && !isNum(v) && e.status !== "not applicable") { const g = M.profitChange(r);
      return `${L("Revenue growth not known: no figure to compare with a year earlier", "Sales growth not known: we have no figure to compare with a year earlier")}${g ? `; ${M.say(g.say)}` : ""}.`; }
    if (e.status === "used" && n !== 56 && n !== 77 && (v == null || Number.isNaN(v))) return L("No data for this security.", "No data for this stock.");
    if (e.status === "not applicable" || e.status === "not available") return e.note ? W.show(e.note) : L("No data for this security.", "No data for this stock.");
    if (e.status === "market level") return L("Measured at the market level, not per security: see the Track record page.", "Measured for the whole market, not for one stock: see the Track record page.");
    if (e.status === "portfolio level") return L("Applied when constructing a multi-asset portfolio: see Invest my money.", "Used when building a portfolio of several holdings: see Invest my money.");
    const it = r.is_etf ? "fund" : "stock";
    const vsP = (x) => (isNum(x) && r.price ? (x > r.price ? P(x / r.price - 1, 0, true) + " above" : P(1 - x / r.price) + " below") : null);
    const fvCmp = (x, plain) => { const t = vsP(x); return t ? (plain ? ` (${t} the last closing price)` : ` (${t} the last close)`) : ""; };
    const N = (x, k = 1) => (isNum(x) ? x.toFixed(k) : "–");
    switch (n) {
      case 1: return L(`Annualized mean return over the past year ${P(Math.expm1(v), 0, true)}; annualized volatility ${P(d.vol_annual)}.`,
        `Over the last year the price changed about ${P(Math.expm1(v), 0, true)}; it swings about ${P(d.vol_annual)} in a typical year.`);
      case 2: return v > 0.05 ? L("Consistent with a random walk, like almost all stocks, so the models forecast returns, not price levels.", "The price wanders without returning to a fixed level, like almost all shares, so the models forecast changes, not levels.")
        : L("The random walk is rejected: the price has tended to revert toward a level, which is unusual for a stock.", "The price has tended to drift back toward a level, which is unusual for a share.");
      case 3: if (isNum(d.p21) && d.p21 > 0.05) return L("Month-to-month returns can't be told apart from a random walk (the variance ratio is not statistically significant).", "Its month-to-month moves can't be told apart from chance.");       // the size alone says nothing: a ratio of 0.8 is often luck
        return v > 1.1 ? L("Positive autocorrelation: returns have tended to continue for a while (trending).", "Moves have tended to continue for a while (a trending price).")
        : v < 0.9 ? L("Negative autocorrelation: returns have tended to partly reverse later.", "Moves have tended to partly reverse later.") : L("Month-to-month returns look essentially random.", "Month-to-month moves look mostly random.");
      case 4: return isNum(v) ? (v > 0 ? L(`Free cash flow to the firm of about ${big(v, c)} a year: cash left after running and investing in the business.`, `The business has produced about ${big(v, c)} a year of free cash: money left after running and investing in the business.`)
        : L(`Negative free cash flow to the firm: ${big(v, c)} a year.`, `The business has used more cash than it produced (${big(v, c)} a year).`)) : "–";
      case 5: return L(`The company's cost of capital (required by lenders and shareholders together) is about ${P(v, 1)} a year; its future cash flows are discounted at that rate.`, `Lenders and shareholders together expect about ${P(v, 1)} a year from this company, so its future cash is valued at that rate.`);
      case 6: return L(`Discounted cash flow value: about ${money(v, c)} per share${fvCmp(v)}.`, `Valuing all its future free cash gives about ${money(v, c)} per share${fvCmp(v, true)}.`);
      case 7: return L(`Dividend discount value: about ${money(v, c)} per share${fvCmp(v)}.`, `Valuing its future dividends gives about ${money(v, c)} per share${fvCmp(v, true)}.`);
      case 8: return L(`Residual income value (book value plus future abnormal earnings): about ${money(v, c)} per share${fvCmp(v)}.`, `Valuing what it owns plus its future extra profits gives about ${money(v, c)} per share${fvCmp(v, true)}.`);
      case 9: return L(`Sustainable growth of about ${P(v, 1)} a year from retained earnings alone (ROE × retention ratio).${tooFast(v)[0]}`, `Using only its own profits it could grow about ${P(v, 1)} a year (its return on shareholders' money × the share of profit it keeps).${tooFast(v)[1]}`);
      case 10: return L(`At peer multiples (P/E, EV/EBITDA or P/B), the implied value is about ${money(v, c)} per share${fvCmp(v)}.`, `Priced like similar companies (on profit, cash profit or book value), a share would be worth about ${money(v, c)}${fvCmp(v, true)}.`);
      case 11: { const h = M.healthTests(r), w = h.share === null ? ["too few tests for a verdict", "too few for a verdict"] : h.share >= 7 / 9 ? ["strong", "strong"] : h.share >= 4 / 9 ? ["average", "average"] : ["weak", "weak"];
        return L(`Piotroski F-score: passes ${h.say[0]}: ${w[0]}.`, `Financial health: it passes ${h.say[1]}: ${w[1]}.`); }
      case 12: { const z = d.zone === "safe" ? ["safe zone (low risk)", "safe zone (low risk)"] : d.zone === "gray" ? ["gray zone (inconclusive; monitor)", "gray zone (watch it)"] : d.zone === "distress" ? ["distress zone (elevated risk)", "distress zone (higher risk)"] : ["zone not known", "zone not known"];
        return L(`Altman Z-score ${N(v, 2)}: ${z[0]}.`, `Bankruptcy-risk score ${N(v, 2)}: ${z[1]}.`); }
      case 13: return d.flagged ? L(`Beneish M-score ${N(v, 2)}, above the −1.78 threshold: accounting patterns associated with earnings manipulation; examine the accounts closely.`, `Accounting patterns sometimes seen with dressed-up profits (score ${N(v, 2)} is above −1.78): read the reports carefully.`)
        : d.flagged == null ? L(`Beneish M-score ${N(v, 2)}: no verdict on file.`, `Test for dressed-up profits: score ${N(v, 2)}, but we have no verdict for it.`)
        : L(`Beneish M-score ${N(v, 2)}, below the −1.78 threshold: no manipulation signal.`, `No sign of dressed-up profits (score ${N(v, 2)}, below the −1.78 warning line).`);
      case 14: return v > 1 ? L(`Positive earnings surprise: ${N(v)} standard deviations above the usual change.`, `The latest results were clearly better than usual: the surprise was ${N(v)} times the usual variation.`)
        : v < -1 ? L(`Negative earnings surprise (${N(v)} standard deviations).`, `The latest results were clearly worse than usual: the surprise was ${N(v)} times the usual variation (minus = worse).`) : L("Latest results in line with the usual change.", "The latest results were about as usual.");
      case 15: return v >= 0 ? L(`Beta ${N(v, 2)}: a 10% market move has corresponded to about ${N(10 * v)}% in the same direction on average.`, `When the whole market moves 10%, this ${it} has tended to move about ${N(10 * v)}% the same way.`)
        : L(`Beta ${N(v, 2)}: a 10% market move has corresponded to about ${N(-10 * v)}% in the opposite direction on average.`, `When the whole market moves 10%, this ${it} has tended to move about ${N(-10 * v)}% the opposite way.`);
      case 16: return L(`CAPM required return for its market risk: about ${P(v, 1)} a year.`, `For its level of market risk, investors would normally expect about ${P(v, 1)} a year.`);
      case 17: return L(`Expected return from the six-factor model (market, size, value, profitability, investment, momentum): about ${P(v, 1)} a year.`, `A six-factor model (the market, size, value, profitability, investment style, momentum) puts its normal yearly return at about ${P(v, 1)}.`);
      case 18: return L(`12-1 month momentum: ${v >= 0 ? "+" : "−"}${P(Math.abs(v))}. Strong momentum has tended to be followed by slightly higher returns.`, `Over the past year (leaving out the last month) the price ${v >= 0 ? "rose" : "fell"} ${P(Math.abs(v))}. Strong past years have tended to be followed by slightly better ones.`);
      case 19: return L(`ARIMA forecast: about ${P(Math.expm1(v), 1, true)} over 12 months. Such time-series patterns are weak, so its weight is small.`, `A pattern model of its past monthly returns expects about ${P(Math.expm1(v), 1, true)} over 12 months. Such patterns are weak, so it gets only a small say.`);
      case 20: return L(`GARCH forecast of annualized volatility over the next year: about ±${P(v)}.`, `A formula that forecasts swings (a "volatility model") expects about ±${P(v)} over the next year.`);
      case 21: return L(`GJR-GARCH forecast (asymmetric: declines raise volatility more than rises): about ±${P(v)} annualized over the next year.`, `The same model, giving falls more weight than rises (bad news makes markets more nervous): about ±${P(v)} over the next year.`);
      case 22: return L(`Current EWMA volatility (recent days weighted most): about ±${P(v)} annualized.`, `Recent swings, counting the latest days most: about ±${P(v)} a year.`);
      case 23: return L(`Current time-varying beta: about ${N(v, 2)}${isNum(d.beta_1y_ago) ? ` (one year ago ${N(d.beta_1y_ago, 2)})` : ""}.`, `Its sensitivity to the market today is about ${N(v, 2)}${isNum(d.beta_1y_ago) ? ` (a year ago ${N(d.beta_1y_ago, 2)})` : ""}.`);
      case 24: return L(`In this market, about ${P(v)} of a price-to-fair-value gap has tended to close within one year.`, `In this market, about ${P(v)} of a gap between price and value has tended to close within a year.`);
      case 25: return L(`Median 1-year price under geometric Brownian motion: about ${money(v, c)} (comparison only).`, `A simple textbook random-walk model puts the middle price in a year at about ${money(v, c)} (for comparison only).`);
      case 26: return L(`Jump intensity: about ${N(v)} jumps a year on average${isNum(d.jump_sd) ? `, standard deviation ±${P(d.jump_sd)} each` : ""}.`, `Sudden jumps: about ${N(v)} a year on average${isNum(d.jump_sd) ? `, typically ±${P(d.jump_sd)} each` : ""}.`);
      case 27: if (window.METRICS.optionVol(r).kind === "vix") return L(`VIX-based proxy for its volatility: about ±${P(v)} a year. We have no option prices for this ${it}, so this is not the options market's own figure for it.`, `An estimate from the VIX, the fear index of the whole market: swings of about ±${P(v)} a year. We have no option prices for this ${it}, so it is not the market's own option price.`);
        return L(`Option-implied volatility (the market's own forecast): about ±${P(v)} a year.`, `The options market's own forecast of its swings: about ±${P(v)} a year.`);
      case 28: return L(`Simulated 1-year distribution: mean ${P(v, 1, true)}; probability of a higher price ${P(d.prob_price_up)}.`, `Across thousands of simulated years, the average result is ${P(v, 1, true)}; the chance the price ends higher is ${P(d.prob_price_up)}.`);
      case 29: return L(`1-year 99% expected shortfall (mean of the worst 1 in 100 simulated years): about ${P(v)}.`, `In the worst 1 in 100 simulated years, the average loss is about ${P(v)}.`);
      case 30: return L(`3-year Sharpe ratio: ${N(v, 2)} (above 1 excellent, about 0.5 typical, below 0 poor).`, `Over the last 3 years it earned ${N(v, 2)} units of return for each unit of risk (above 1 is excellent, about 0.5 typical, below 0 poor).`);
      case 31: { const m = P(Math.expm1(v), 1, true), a = P((r.forecast || {}).expected_total_return, 1, true);
        return L(`Black-Litterman combination of the required return with every tested view: median return of about ${m} for the year; adding half the variance gives the expected (mean) return of ${a} shown on the 1-year tab.`, `Mixing the normal required return with every tested opinion gives about ${m} in the middle case for the year. The average is higher, ${a}, because a few very good years pull it up: that is the number on the 1-year tab.`); }
      case 34: return L("Price impact per million traded: lower means more liquid.", "How much the price moves per million traded: lower means easier to buy and sell without moving the price.");
      case 35: return L(`Last month's return: ${P(-v, 1, true)}. Very short-horizon moves have tended to partly reverse.`, `Last month it moved ${P(-v, 1, true)}. Very short-term moves have tended to partly reverse.`);
      case 36: return L(`Idiosyncratic volatility (not explained by the market or style factors): about ±${P(v)} annualized.`, `The part of its swings that the market and style factors don't explain: about ±${P(v)} a year.`);
      case 37: { const q = M.roe(r), known = isNum(d.roe_now);
        if (!known || (!q.ok && q.value !== null)) return L(`Long-run ROE assumed for companies like it: ${P(v, 1)}. Its current ROE is ${known ? q.say[0] : "not known"}.`, `Similar companies earn about ${P(v, 1)} on shareholders' money. Its own number is ${known ? q.say[1] : "not known"}.`);
        return L(`Current ROE ${P(d.roe_now, 1)}, expected to revert toward ${P(v, 1)} (peer norm).`, `Return on shareholders' money is ${P(d.roe_now, 1)} now and is expected to drift toward ${P(v, 1)} (typical for similar companies).`); }
      case 38: return L(`Cross-sectional forecast of next year's earnings: about ${big(v, c)}.`, `A model trained on thousands of companies expects next year's profit of about ${big(v, c)}.`);
      case 39: { const s = d.spread_vs_cost_of_equity, gap = isNum(s) ? (s >= 0 ? P(s, 1) + " above" : P(-s, 1) + " below") : null, gapP = isNum(s) ? (s >= 0 ? P(s, 1) + " more" : P(-s, 1) + " less") : null;
        return L(`Implied cost of capital at the last close: about ${P(v, 1)} a year${gap ? `, ${gap} the cost of equity` : ""}.`, `At the last closing price, its expected profits imply a return of about ${P(v, 1)} a year${gapP ? `, ${gapP} than investors normally require` : ""}.`); }
      case 40: return L(`Equity risk premium of this market over the risk-free rate: about ${P(v, 1)} a year.`, `Shares in this market are expected to beat a bank deposit by about ${P(v, 1)} a year (the market risk premium).`);
      case 41: return v > 0 ? L(`Country risk premium: ${P(v, 1)} a year.`, `Extra yearly return demanded for country risk: ${P(v, 1)}.`) : L("No additional country risk premium relative to the home market.", "No extra country risk compared with the home market.");
      case 42: return L(`Accruals (earnings not backed by cash flow) relative to assets: ${P(v, 1)}${v > 0.05 ? " (high: a warning signal)" : " (unproblematic)"}.`, `Profit not backed by cash, compared with its assets: ${P(v, 1)}${v > 0.05 ? " (high: a warning sign)" : " (fine)"}.`);
      case 43: return L(`Gross profitability (gross profit ÷ total assets): ${P(v)}${v > 0.3 ? " (very high)" : v > 0.15 ? " (solid)" : " (thin)"}.`, `Each year its gross profit equals ${P(v)} of everything it owns${v > 0.3 ? " (very profitable)" : v > 0.15 ? " (solid)" : " (thin)"}.`);
      case 44: return L(`Student-t degrees of freedom: ${N(v)} (lower means fatter tails than the normal distribution).`, `Its daily moves have fat tails: ${N(v)} on this scale (lower means more extreme days than a bell curve would predict).`);
      case 45: return L(`1-day 99% expected shortfall: about ${P(v, 1)}.`, `On a very bad day (1 in 100), the expected loss is about ${P(v, 1)}.`);
      case 46: return L(`Current probability of the stressed (high-volatility) regime: ${P(v)}.`, `Chance it is in a nervous, high-volatility phase right now: ${P(v)}.`);
      case 47: return L(`Range-based volatility (Yang-Zhang): about ±${P(v)} annualized${isNum(d.last_3_months) ? ` (last 3 months ±${P(d.last_3_months)})` : ""}.`, `Swings measured from each day's high and low: about ±${P(v)} a year${isNum(d.last_3_months) ? ` (last 3 months ±${P(d.last_3_months)})` : ""}.`);
      case 48: return L(`HAR forecast from daily range-based variance: about ±${P(v)} annualized over the next year.`, `A second way to forecast the swings, from how far the price moves within each day: about ±${P(v)} over the next year.`);
      case 49: { const w = v > 0.1 ? "positive" : v < -0.1 ? "negative" : "neutral"; return L(`Text sentiment of the latest report: ${w} (score ${N(v, 2)}).`, `The latest report's wording is ${w} (score ${N(v, 2)}).`); }
      case 50: return L(`Cosine similarity with the previous report: ${P(v)}. Large unexplained changes have tended to precede weaker returns.`, `The latest report is ${P(v)} similar to the previous one. Big unexplained changes have tended to come before weaker returns.`);
      case 51: return v > 0.2 ? L(`Insiders were net buyers (ratio ${N(v, 2)}): a positive signal.`, `Directors and other insiders bought more shares than they sold (ratio ${N(v, 2)}): a good sign.`)
        : v < -0.2 ? L(`Insiders were net sellers (ratio ${N(v, 2)}). Insiders sell for many reasons, so this is a weak signal.`, `Insiders sold more than they bought (ratio ${N(v, 2)}). They sell for many reasons, so this is a weak signal.`)
        : d.trades === 0 ? L("No insider transactions reported recently (neutral).", "No insider trades reported recently (neutral).") : L("Insider purchases and sales roughly balance.", "Insider buying and selling roughly balance.");
      case 52: return r.market === "US" ? L(`Short-sale volume: ${P(v)} of recent trading.`, `${P(v)} of recent trading was short selling (bets that the price will fall).`)
        : L(`Days to cover: about ${N(v)} days of average volume to buy back all short positions.`, `It would take about ${N(v)} days of normal trading to buy back all the shares sold short.`);
      case 55: return Math.abs(v) < 1e-9 ? L("No signal passed the out-of-sample tests in this market, so the cross-sectional model has no view (the forecast rests on the required return).", "No signal passed the honest tests in this market, so the stock-ranking model has no view (the forecast rests on the required return).")
        : L(`Cross-sectional model alpha: ${P(v, 1, true)} relative to a typical stock over a year (partial weight, in line with its tested accuracy).`, `The stock-ranking model's view: ${P(v, 1, true)} versus a typical stock over a year (only partly trusted, as tested).`);
      case 61: return v > 0 ? L(`Full Kelly weight: ${P(v)} of the portfolio (expected return above cash ÷ variance). ${off ? `Not used while the rating is ${off}: the size is then zero.` : "The 1-year tab uses only a fraction of it."}`, `The Kelly formula would put ${P(v)} of your money into it (expected gain above a deposit, divided by the risk). ${off ? `It is not used while the rating is ${off}: then the suggested size is zero.` : "The 1-year tab uses only a part of that."}`)
        : L("Full Kelly weight: zero, because the expected return does not exceed cash after transaction costs.", "The Kelly formula says to put nothing into it, because the expected gain does not beat a safe deposit after trading costs.");
      case 62: return L(`Expected-shortfall budget: at most ${P(v)} of the portfolio in the balanced profile, so that a 1-in-100 year in this security costs the portfolio at most ${P((e.detail || {}).es_budget)}.`, `The very-bad-year limit: at most ${P(v)} of your money for the balanced profile, so that a 1-in-100 bad year in this ${it} costs you at most ${P((e.detail || {}).es_budget)} of all your money.`);
      case 63: return L(`Round-trip transaction cost: about ${P(v, 2)} of the position (spread plus fees${r.market === "HK" && !r.is_etf ? " and stamp duty" : ""}).`, `Buying and later selling once costs about ${P(v, 2)} of the amount (price gap between buyers and sellers, plus fees${r.market === "HK" && !r.is_etf ? " and stamp duty" : ""}).`);
      case 64: return L(`Largest 1-day return of the last month: ${P(v, 1, true)}. Lottery-like stocks have tended to underperform afterward.`, `Its biggest one-day jump last month: ${P(v, 1, true)}. Stocks with lottery-like jumps have tended to do worse later.`);
      case 65: return L(`Price at ${P(v)} of its 52-week high${v > 0.95 ? " (near the high, historically a positive signal)" : ""}.`, `The price is ${P(v)} of its highest level in the past year${v > 0.95 ? " (near the top, which has tended to be a good sign)" : ""}.`);
      case 72: { const day = isNum(d.daytime) ? P(Math.expm1(d.daytime), 1, true) : "–";
        return L(`Last month's return: ${P(Math.expm1(v), 1, true)} overnight (close-to-open), ${day} intraday (open-to-close).`, `Last month: ${P(Math.expm1(v), 1, true)} came while the market was closed, ${day} during trading hours.`); }
      case 74: return L(`Average return in this calendar month over past years: ${P(v, 1, true)}.`, `In this calendar month it has averaged ${P(v, 1, true)} over past years.`);
      case 75: return v > 0.01 ? L(`Shares outstanding up ${P(Math.expm1(v), 1)} year over year: dilution of existing holders.`, `It has ${P(Math.expm1(v), 1)} more shares than a year ago: new shares dilute existing owners.`)
        : v < -0.01 ? L(`Shares outstanding down ${P(-Math.expm1(v), 1)} year over year (buybacks): accretive to existing holders.`, `It has ${P(-Math.expm1(v), 1)} fewer shares than a year ago (buybacks), which helps existing owners.`) : L("Shares outstanding essentially unchanged year over year.", "The number of shares hardly changed in a year.");
      case 76: { const g = M.profitChange(r), also = g ? `; ${M.say(g.say)}` : L("; earnings growth not known", "; the change of its profit is not known");
        return L(`Revenue ${v >= 0 ? "+" : "−"}${P(Math.abs(v), 1)} year over year`, `Sales ${v >= 0 ? "grew" : "fell"} ${P(Math.abs(v), 1)} versus a year earlier`) + also + "."; }
      case 77: return e.note ? W.show(e.note) : L("Earnings calendar.", "Results calendar.");
      case 78: { const m = { gjr_t: ["GJR-GARCH", "GJR-GARCH"], garch_t: ["GARCH", "GARCH"], har: ["HAR", "HAR"], ewma: ["EWMA", "EWMA"], vix_beta: ["VIX × beta", "the market's fear index × beta"] }[v] || [v, v];
        return L(`Best volatility model for this security out of sample: ${esc(m[0])}; it receives the largest weight.`, `In an honest test on days it had not seen, the most accurate volatility model for this ${it} was ${esc(m[1])}; the forecast leans on it most.`); }
      case 79: return L(`1-month probability of a margin call at 2× leverage: ${v < 0.001 ? "under 0.1%" : P(v, 1)}.`, `With 2× borrowed money, chance of a margin call within a month: ${v < 0.001 ? "under 0.1%" : P(v, 1)}.`);
      case 80: return L(`Volatility decay from daily resets: about ${P(v)} a year if the index ends unchanged.`, `Daily resetting costs about ${P(v)} a year if the index ends where it started.`);
      case 81: return L(`12-month excess return over cash: ${v >= 0 ? "+" : "−"}${P(Math.abs(v))} (${v >= 0 ? "uptrend" : "downtrend"}).`, `Over the last 12 months it ${v >= 0 ? "beat" : "trailed"} a bank deposit by ${P(Math.abs(v))}: ${v >= 0 ? "an upward" : "a downward"} trend.`);
      case 83: { const pd = !isNum(d.default_probability_1y) ? "–" : d.default_probability_1y < 0.0001 ? "under 0.01%" : P(d.default_probability_1y, 2), s = v > 4 ? ["very safe", "very safe"] : v > 2 ? ["adequately safe", "reasonably safe"] : ["warrants monitoring", "worth watching"];
        return L(`Distance to default: ${N(v)} standard deviations; 1-year probability of default ${pd} (${s[0]}).`, `Distance to default ${N(v)}: what the company owns would have to fall by ${N(v)} times its usual yearly swing before it is worth less than its debts. Chance of default within a year: ${pd} (${s[1]}).`); }
      case 84: { const nt = e.note ? W.tr(e.note) : ["", ""]; return L(`Worst historical stress scenario: ${v < 0 ? "−" : "+"}${P(Math.abs(v))}. ${esc(nt[0])}`, `In the worst past crisis it ${v < 0 ? "lost" : "gained"} ${P(Math.abs(v))}. ${esc(nt[1])}`); }
      case 85: return L(`97.5% expected shortfall over 10 trading days: about ${P(v, 1)}. Banks must hold capital against this measure.`, `On the worst 2.5% of two-week periods, the average loss would be about ${P(v, 1)}. The rules make banks keep money aside for exactly this kind of loss.`);
      case 86: return L(`Systematic risk (the market and broad styles): ${P(v)} of variance, not diversifiable; idiosyncratic risk: ${P(d.specific)}, largely diversifiable.`, `${P(v)} of its ups and downs come from the whole market and broad styles (you can't diversify that away); ${P(d.specific)} is specific to it and mostly cancels out in a spread-out portfolio.`);
      case 82: return L(`Short-horizon intervals are simulated from ${Number(v).toLocaleString()} of its own past standardized daily shocks, preserving its empirical distribution.`, `Short-term ranges are built from ${Number(v).toLocaleString()} of its own past daily surprises, so their shape is its real one.`);
      default: return e.note ? W.show(e.note) : "";
    }
  }
  const STATUS_ICON = { "used": "✅", "not applicable": "➖", "not available": "⚠️", "market level": "🌐", "portfolio level": "🧺" };
  const STATUS_TITLE = { "used": ["Used", "Used"], "not applicable": ["Not applicable", "Doesn't apply"], "not available": ["Not available", "No data"], "market level": ["Market level", "For the whole market"], "portfolio level": ["Portfolio level", "For a whole portfolio"] };
  function coverageLine(r) {
    const vals = Object.values(results(r));
    const cnt = (s) => vals.filter((e) => e.status === s).length;
    const u = cnt("used"), na = cnt("not applicable"), nv = cnt("not available"), mp = cnt("market level") + cnt("portfolio level");
    return L.p(`<b>${u}</b> methods computed for this ${r.is_etf ? "fund" : "stock"} ✅, <b>${na}</b> not applicable ➖ (reason shown), <b>${nv}</b> without sufficient data ⚠️, and <b>${mp}</b> applied at market or portfolio level 🌐🧺.`,
      `<b>${u}</b> methods were calculated for this ${r.is_etf ? "fund" : "stock"} ✅, <b>${na}</b> don't apply to it ➖ (the reason is shown), <b>${nv}</b> lacked data ⚠️, and <b>${mp}</b> work on the whole market or a portfolio 🌐🧺.`, "small");
  }

  // ------------------------------------------------------------------ learn page: like a professional
  function proGuide() {
    const step = (n, title, why, how, ex) => `<div class="step"><div class="step-n">${n}</div><div><h3>${L(title[0], title[1])}</h3>
      ${L.p(`<b>Rationale:</b> ${why[0]}`, `<b>Why professionals do it:</b> ${why[1]}`, "small")}${L.p(`<b>Implementation here:</b> ${how[0]}`, `<b>How to do it here:</b> ${how[1]}`, "small")}${ex ? L.p(`Example: ${ex[0]}`, `Example: ${ex[1]}`, "small muted") : ""}</div></div>`;
    const inv = '<a href="#/invest">Invest my money</a>';
    return `
      <div class="card"><h2>${L("A professional investment process in 8 steps", "Invest like a professional, step by step")}</h2>
        ${L.p("Professional investors don't outperform by predicting tomorrow's price. They follow a documented process that controls risk and costs and lets favorable odds work over many decisions and many years. This is that process in 8 steps, with the corresponding tool on this site.",
          "Professional investors don't win by guessing tomorrow's price. They follow a written process that controls risk and costs and lets probabilities work over many decisions and many years. Here is that process in 8 steps, with the tool on this site for each one.")}
        ${step(1, ["Define the objective and horizon", "Know your goal and your time"],
          ["The appropriate allocation depends on when the capital is needed. Equities can fall 30–50% in a bad year, so capital needed within about 3 years should not be held in equities.", "The right investment depends on when you need the money. Shares can fall 30–50% in a bad year, so money needed within about 3 years should not be in shares."],
          [`Set the holding period on ${inv}; the site shows the distribution of outcomes over that exact period.`, `Pick your holding period on ${inv}. The site shows what could happen over that exact period.`],
          ["a goal 6 months away belongs in a deposit; a 10-year horizon supports shares and ETFs.", "saving for something in 6 months? Keep it in a bank deposit. Investing for 10 years? Shares and ETFs make sense."])}
        ${step(2, ["Hold a liquidity reserve first", "Build a safety cushion first"],
          ["It prevents short-term needs from forcing sales at unfavorable prices.", "Professionals never let a short-term need force them to sell at a bad time."],
          ["Before investing, hold 3–6 months of expenses in cash and repay high-cost debt (credit cards cost far more than equities usually return).", "Before investing, keep 3–6 months of expenses in cash and pay off expensive debt (credit cards charge far more than shares usually earn)."])}
        ${step(3, ["Build a low-cost, diversified core", "Start with a cheap, spread-out core"],
          ["Most professional funds underperform a simple index fund over 15 years after fees (S&P's SPIVA reports). A broad index ETF provides exposure to hundreds of companies at very low cost.", "Most professional funds fail to beat a simple index fund over 15 years once fees are counted (S&P's SPIVA reports). A broad index ETF gives you hundreds of companies at once for very low cost."],
          [`On ${inv}, select "ETFs only". Broad funds such as SPY/VOO (US) or 2800 Tracker Fund (Hong Kong) are the usual core.`, `On ${inv}, choose "ETFs only". Broad funds such as SPY/VOO (US) or 2800 Tracker Fund (Hong Kong) are the usual core.`],
          ["many professionals hold most of their own savings in index funds and select individual stocks only with a smaller allocation.", "many professionals put most of their own savings in index funds and pick individual stocks only with a smaller part."])}
        ${step(4, ["Select stocks with a checklist, not sentiment", "Pick stocks with a checklist, not a feeling"],
          ["Warren Buffett's long record is largely explained by buying safe, high-quality, reasonably priced companies and holding them (Frazzini, Kabiller & Pedersen, 2018). A checklist prevents buying on excitement.", "Warren Buffett's long record is largely explained by buying safe, high-quality, sensibly priced companies and holding them (Frazzini, Kabiller & Pedersen, 2018). A checklist stops you buying on excitement."],
          ["On each stock page, read <b>Report card</b> on the Overview tab. Look for: financial quality A or B, price to fair value ★★★ or higher, no warnings under the scores at the top, and a 1-year rating of Buy or better.", "On each stock page, read the <b>Report card</b> on the Overview tab. Look for: Financial health A or B, Price vs our value estimate ★★★ or more, no warnings under the scores at the top, and a rating of Buy or better for keeping it a year."],
          ["quality A, value ★★★★ and a Buy rating passes; quality D with a red flag fails, however compelling the narrative.", "a company with health A, value ★★★★ and a Buy rating passes; one with health D and a red flag fails, however exciting its story."])}
        ${step(5, ["Size the position before entry", "Decide how much before you buy"],
          ["No professional concentrates in one idea, because even good ideas often fail. Positions are sized so that no single error is severe. Kelly sizing implies larger positions for a larger edge and lower risk; in practice only a fraction of it is used.", "No professional bets everything on one idea, because even good ideas often fail. They size each position so one mistake cannot hurt them badly. The Kelly formula they use says: bet more when the edge is bigger and the risk smaller, and in practice bet only part of what it says."],
          [`Use <b>Position size</b> on the 1 year tab of each stock page, or let ${inv} size the portfolio. Single stocks are kept to 5–15% of capital depending on the risk profile.`, `Use <b>How much to buy?</b> on the 1 year tab of each stock page, or let ${inv} size everything. It keeps each stock to 5–15% of your money depending on your risk profile.`],
          ["with USD 10,000 and the balanced profile, no single stock exceeds about USD 1,000.", "with USD 10,000 and the balanced profile, no single stock gets more than about USD 1,000."])}
        ${step(6, ["Diversify across sectors", "Spread across different kinds of business"],
          ["Stocks in the same industry are highly correlated. Diversifying across banks, technology, utilities, health care and both markets limits the impact of a single industry's decline.", "Shares in the same industry tend to fall together. Spreading across banks, technology, utilities, health care and both markets means one bad industry can't sink you."],
          [`${inv} caps each sector (20–35%) and reports diversification. On stock pages, check the sector before adding a holding similar to an existing one.`, `${inv} limits each sector (20–35%) and shows the spread. On stock pages, look at the sector before adding another stock like one you already own.`])}
        ${step(7, ["Minimize costs and turnover", "Keep costs low and trade rarely"],
          ["Every trade incurs costs (spread, fees, Hong Kong stamp duty) that exceed the expected gain over a day or a week. Renaissance Technologies, the most successful trading firm, invests heavily to keep its costs minimal; most investors can't, so they should trade less.", "Every trade costs money (price gap, fees, Hong Kong stamp duty), and over a day or a week those costs are bigger than the expected gain. Renaissance Technologies, the most successful trading firm, spends huge effort keeping its costs tiny; most people can't, so they should trade less."],
          ["The Trade tab of each stock page shows the round-trip cost, and its short-term table shows when costs exceed the expected gain.", "The Trade tab of each stock page shows the cost of buying and selling. Its short-term table shows when costs eat the expected gain."],
          ["a Hong Kong round trip costs about 0.3% for shares but about 0.1–0.2% for ETFs, which are exempt from stamp duty.", "in Hong Kong, buying and selling once costs about 0.3% for shares but about 0.1–0.2% for ETFs, which pay no stamp duty."])}
        ${step(8, ["Review on a schedule with predefined exit rules", "Review on a schedule and write your sell rules in advance"],
          ["Professionals define exit criteria in advance and review on a fixed schedule, so that emotion doesn't drive decisions.", "Professionals decide in advance what would make them sell and check on a fixed timetable, so fear and excitement don't make the decision for them."],
          [`Review monthly. Consider selling if a holding's rating falls to Reduce or Avoid, a red flag appears, or it far exceeds its size limit. Rebalance yearly with ${inv}. Avoid borrowed money without years of experience; the leverage check on the Trade tab shows why.`, `Check once a month. Consider selling if a holding's rating falls to Reduce or Avoid, a red flag appears, or it grows far above its size limit. Rebalance once a year with ${inv}. Don't use borrowed money until you have years of experience. The leverage check on the Trade tab shows why.`])}
      </div>
      <div class="card"><h2>${L("Commercial AI-prediction services and what this site adopted from them", "What the paid \"AI prediction\" websites do, and what we learned from them")}</h2>
        <table class="small"><thead><tr><th>${L("Service", "Service")}</th><th>${L("Scoring methodology", "How it scores stocks")}</th><th>${L("Evidence of performance", "What its track record really shows")}</th></tr></thead><tbody>
          <tr><td><b>Danelfin</b> (AI Score 1–10)</td><td>${L("Hundreds of daily technical, fundamental and sentiment features, combined into a probability of outperforming the market over about 3 months.", "Hundreds of daily signals (price patterns, company numbers and mood) turned into a chance of beating the market over about 3 months.")}</td><td>${L("Published results are the provider's own backtests; no independent live audit was found.", "Published results are its own tests on past data; no independent live check was found.")}</td></tr>
          <tr><td><b>Zacks Rank</b> (#1–#5)</td><td>${L("Primarily revisions to analysts' earnings estimates, for a 1–3 month horizon.", "Mainly changes in analysts' profit forecasts, aimed at 1–3 months.")}</td><td>${L("Its own backtests look strong, but an independent review found that its managed account roughly matched the S&P 500 (1995–2009).", "Its own tests on past data look strong, but an independent review found that its managed account did roughly the same as the S&P 500 (1995–2009).")}</td></tr>
          <tr><td><b>Seeking Alpha Quant</b> (A–F grades)</td><td>${L("Over 100 metrics graded relative to the same sector: value, growth, profitability, momentum and earnings revisions.", "Over 100 measures graded against the same sector: cheapness, growth, profit, trend and changes in profit forecasts.")}</td><td>${L("A university study promoted by the company reports predictive power for returns; no independent peer-reviewed test of net-of-cost performance was found.", "A university study promoted by the company says it predicted returns; we found no independent, checked test of results after costs.")}</td></tr>
          <tr><td><b>TipRanks Smart Score</b> (1–10)</td><td>${L("Eight factors: analysts, insiders, bloggers, hedge funds, news, crowd, technicals and fundamentals. Only the top few percent receive a 10.", "8 parts: analysts, insiders, bloggers, hedge funds, news, the crowd, price patterns and company numbers. Only the top few % get a 10.")}</td><td>${L("Reported outperformance is the provider's own figure, without a published methodology or audit.", "It reports beating the market, but that is its own figure, without a published method or an outside check.")}</td></tr>
          <tr><td><b>Morningstar</b> (1–5 stars)</td><td>${L("Analysts estimate fair value; stars depend on the price's discount to it, with a larger discount required at higher uncertainty (margin of safety).", "Analysts estimate a fair value. The stars depend on how far the price is below it, and the less sure they are, the bigger the discount needed (a margin of safety).")}</td><td>${L("A long-horizon valuation view, not a short-horizon forecast.", "A view on value for the long term, not a short-term prediction.")}</td></tr>
        </tbody></table>
        ${L.p(`<b>Adopted here:</b> letter grades (A–F) per analysis section, value stars with an uncertainty-dependent margin of safety, a summary conclusion and a stated reason for each score. <b>Not adopted:</b> claims of high accuracy. Any honest service, this one included, can only provide probabilities. The models and intervals are tested on days and years they had not seen, and the results, favorable and unfavorable, are on the <a href="#/track">Track record</a> page.`,
          `<b>What we copied:</b> report-card grades (A–F) for each part of the analysis, value stars with a margin of safety that grows with uncertainty, a one-glance short answer, and a reason for each score. <b>What we did not copy:</b> claims of high accuracy. Any honest service, us included, can only give probabilities. Our ranges and models are tested on days and years they had not seen, and the results, good and bad, are on the <a href="#/track">Track record</a> page.`, "small")}
        ${L.p("Some of their inputs (analysts' estimates, news feeds, crowd data) are licensed data unavailable to a free site. The insider, short-selling, report-text and accounting signals here cover similar ground from free public sources.",
          "Some of their inputs (analysts' forecasts, news feeds, crowd data) are paid data that a free site cannot use. Our insider, short-selling, report-text and accounting signals cover similar ground from free public sources.", "small muted")}</div>
      <div class="card"><h2>${L("How the most successful investors earn their returns, and what is replicable", "Why top investors earn so much, and what you can copy")}</h2>
        <ul class="small">
          ${L.li("<b>Warren Buffett</b> earned about 20% a year for decades by buying safe, profitable, reasonably priced companies and holding them for very long periods. A study (Frazzini, Kabiller & Pedersen, 2018) found he also used about 1.7× leverage from his insurers' float, financed below the cost of government bills. <i>Replicable:</i> the quality-at-a-reasonable-price checklist and the patience. <i>Not replicable:</i> the cheap leverage, which is why the site never recommends borrowing.",
            "<b>Warren Buffett</b> earned about 20% a year for decades by buying safe, profitable, reasonably priced companies and holding them for a very long time. A study (Frazzini, Kabiller & Pedersen, 2018) found that he also used about 1.7× leverage (borrowed money) from his insurance companies' cash, which cost him less than government bills. <i>You can copy</i> the quality-plus-sensible-price checklist and the patience. <i>You can't copy</i> the cheap borrowing, which is why the site never recommends borrowing.")}
          ${L.li("<b>Jim Simons' Medallion fund</b> (Renaissance Technologies) earned roughly 40% a year after very high fees through a huge number of small, short-horizon bets with a tiny edge each; one of its leaders said they were right only about 50.75% of the time. Its advantages are massive data, very low transaction costs, strict risk control and a deliberate cap on size. <i>Replicable:</i> thinking in probabilities, many small bets and low costs. <i>Not replicable:</i> its speed, data and costs, so short-term trading is a losing game for most investors.",
            "<b>Jim Simons' Medallion fund</b> (Renaissance Technologies) earned roughly 40% a year after very high fees by making huge numbers of small, short-term bets that each had only a tiny edge. One of its leaders said they were right only about 50.75% of the time. It wins through massive data, very low trading costs, strict risk control and refusing to grow too big. <i>You can copy</i> thinking in probabilities, spreading many small bets and keeping costs low. <i>You can't copy</i> their speed, data or costs, so short-term trading is a losing game for most people.")}
          ${L.li("<b>Most fund managers</b> are highly paid because they charge fees on very large assets. A typical hedge-fund fee is 2% of assets a year plus 20% of profits, payable even without outperformance, and most active funds trail their index over 15 years (S&P SPIVA). <i>Replicable lesson:</i> fees compound, so a low-cost index fund outperforms most professionals.",
            "<b>Most fund managers</b> earn a lot because they charge fees on very large sums. A classic hedge-fund deal is 2% of the money every year plus 20% of the profits. They are paid even when they don't beat the market, and most actively managed funds trail their index over 15 years (S&P SPIVA). <i>You can copy</i> what this teaches: fees add up year after year, so a cheap index fund beats most professionals.")}
          ${L.li("<b>Common to all of them:</b> a documented process, risk control before return, diversification across many bets, patience, low costs, and a record of every decision to learn from errors.",
            "<b>What they all share:</b> a written process, risk control before return, spreading money across many bets, patience, low costs, and records of every decision so they learn from mistakes.")}
        </ul></div>
      <div class="card"><h2>${L("Frequently asked questions", "Questions beginners ask")}</h2>
        ${[
          [["What is the minimum capital to start?", "How much money do I need to start?"],
            ["In the US, single shares (and at many brokers fractional shares) can be bought, so USD 100 is enough. In Hong Kong, orders are in board lots, and one lot often costs HKD 2,000–50,000. With limited capital, a Hong Kong ETF such as 2800 (board lot 500 units) or a US index ETF is the most practical way to diversify.", "In the US you can buy single shares (and many brokers sell fractions), so even USD 100 works. In Hong Kong shares trade in board lots, and one lot often costs HKD 2,000–50,000. With little money, a Hong Kong ETF such as 2800 (lots of 500 units) or a US index ETF is the easiest way to spread it."]],
          [["How is an order placed?", "How do I actually buy a stock?"],
            ["1) Open an account with a licensed broker (a bank or online broker) and fund it. 2) Search the ticker shown on this site (e.g. AAPL, 0700). 3) Enter the number of shares (Hong Kong: whole board lots). 4) Use a <b>limit order</b>, which caps the purchase price, instead of a market order. 5) Confirm, and record the rationale for the trade.", "1) Open an account with a licensed broker (a bank or an online broker) and put money in. 2) Search the code shown on this site (e.g. AAPL, 0700). 3) Choose how many shares (Hong Kong: whole board lots). 4) Use a <b>limit order</b>, which sets the most you will pay, instead of a market order. 5) Confirm, and keep a note of why you bought it."]],
          [["What does a \"Buy\" rating mean here?", "What does a \"Buy\" rating mean here?"],
            ["The scorecard and the 1-year forecast are favorable overall. It is a probabilistic statement, not a guarantee: a stock rated Buy can still fall, and roughly a third to half of individual stocks fall in any given year.", "That the scorecard and the 1-year forecast are positive overall. It is a probability, not a promise: a Buy can still fall, and roughly a third to half of individual stocks fall in any given year."]],
          [["Can the entire investment be lost?", "Can I lose all my money?"],
            ["In a single company, yes: companies can fail. A diversified portfolio or broad ETF would need a catastrophe to lose everything, but declines of 30–50% in a bad year have occurred several times. With leverage, losses can exceed the capital invested.", "With one company, yes. Companies can fail. With a spread-out portfolio or a broad ETF, losing everything would need a disaster, but falls of 30–50% in a bad year have happened several times. With borrowed money you can lose more than you put in."]],
          [["Why is short-term trading described as mostly noise?", "Why does the site say short-term trading is mostly luck?"],
            ["Over a day or a week a typical stock moves 1–3% at random, against an expected gain of 0.01–0.2% and costs of 0.05–0.3%. The site's direction models are right only about half of the time at short horizons (see Track record). Professionals with far better tools succeed short-term only through enormous scale and minimal costs.", "Over a day or a week a typical share moves 1–3% at random, while the expected gain is 0.01–0.2% and costs are 0.05–0.3%. Our own direction models are right only about half of the time over short periods (see Track record). Professionals with far better tools win short-term only through huge scale and tiny costs."]],
          [["How often should positions be reviewed?", "How often should I check?"],
            ["Monthly is sufficient. Daily monitoring tends to lead to panic selling and buying in bubbles, the two costliest errors.", "Once a month is plenty. Daily checking makes people sell in panics and buy in bubbles, the two most expensive mistakes."]],
          [["Is this financial advice?", "Is this financial advice?"],
            ["No. It is an educational model based on public data, without knowledge of your income, liabilities, taxes or objectives. If in doubt, consult a licensed adviser.", "No. It is an educational model built from public data. It doesn't know your income, debts, taxes or goals. When in doubt, ask a licensed adviser."]],
        ].map(([q, a]) => `<details class="faq"><summary><b>${L(q[0], q[1])}</b></summary>${L.p(a[0], a[1], "small")}</details>`).join("")}
      </div>`;
  }

  // ------------------------------------------------------------------ invest page helpers
  // days, when: for a plan of up to a month, its trading days and { buy, sell }: such a plan is sold on its day, not kept for years
  function howToBuy(market, cur, days, when) {
    const last = when ? [`<b>Sell all of it on ${L.date(when.sell, { weekday: 1, year: 1 })}</b>, ${days} trading ${days === 1 ? "day" : "days"} after a purchase on ${L.date(when.buy, { weekday: 1 })}, also at a loss: the plan's figures apply to this holding period only. Until then review it every trading day; the card “When to sell” on each security's page gives a stop-loss.`,
        `<b>Sell all of it on ${L.date(when.sell, { weekday: 1, year: 1 })}</b>, also if it is at a loss. That is ${days} trading ${days === 1 ? "day" : "days"} after buying on ${L.date(when.buy, { weekday: 1 })}, and the plan's numbers count only for this time. Until then, look at it every trading day. The card "When to sell" on each share's page gives you a price to get out.`]
      : ["Record the date, price and rationale of each purchase. Review monthly, rebalance yearly, and sell a holding if its rating falls to Reduce or Avoid.", "Write down the date, price and reason for each purchase. Check once a month, rebalance once a year, and sell a holding if its rating falls to Reduce or Avoid."];
    const hk = market === "HK", mk = hk ? "Hong Kong" : "US", code = hk ? "2800 or 0700" : "VOO or AAPL", sh = hk ? "shares (whole board lots)" : "shares";
    return `<div class="card plain"><h2>${L("Order execution, step by step", "How to actually buy this, step by step")}</h2><ol class="small">
      ${L.li(`Open and fund an account in ${cur} with a licensed ${mk} broker (bank or online broker).`, `Open an account with a licensed ${mk} broker (your bank or an online broker) and deposit the money in ${cur}.`)}
      ${L.li(`For each line of the allocation, search the ticker (for example ${code}) and enter the number of ${sh} shown.`, `For each line in "What to buy", search the code (for example ${code}) and enter the number of ${sh} shown.`)}
      ${L.li("Submit <b>limit orders</b> near the current price: the fill price is capped, and an unfilled order can be re-submitted the next day.", "Use a <b>limit order</b> at about today's price. You won't pay more than you choose, and if it doesn't fill, try again the next day.")}
      ${L.li("Hold the cash allocation in the account or on deposit; it is part of the plan.", "Leave the cash part in your account or a deposit. It is part of the plan.")}
      ${L.li(last[0], last[1])}</ol>
      ${L.p("Prices move continuously, so executed amounts will differ slightly from this plan. That is normal.", "Prices move every second, so the amounts will differ slightly from this plan. That's normal.", "small muted")}</div>`;
  }
  function holdingReason(x, days) {
    const ann = x.sigma == null ? null : x.sigma / Math.sqrt(Math.max(days || 252, 1) / 252);   // swings per year
    const risk = ann == null ? null : ann < 0.15 ? ["low volatility", "calm"] : ann < 0.3 ? ["average volatility", "average swings"] : ["high volatility", "bumpy"];
    const kind = x.is_etf ? ["a diversified fund", "a fund holding many companies"] : ["a single company", "a single company"];
    return L(esc(`${x.rating} rating, ${risk ? risk[0] : ""}, ${kind[0]}`), esc(`${x.rating} rating, ${risk ? risk[1] : ""}, ${kind[1]}`));
  }

  window.SIMPLE = { mix, tooFast, check, note, field, onWidth, priceNow, fromHeader, lastClose, longDay, results, verdictCard, gradesCard, reportCard, stars, grade, explain, coverageLine, STATUS_ICON, STATUS_TITLE, proGuide, howToBuy, holdingReason };
})();
