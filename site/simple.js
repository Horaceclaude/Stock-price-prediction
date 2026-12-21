/* Plain-English layer for complete beginners: the short answer, report-card grades, value stars,
   a plain meaning for every equation, the "invest like a professional" guide and the FAQ. */
(function () {
  "use strict";
  const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const isNum = (x) => typeof x === "number" && isFinite(x);
  const pct = (x, d = 0, sign = false) => isNum(x) ? (sign && x > 0 ? "+" : "") + (x * 100).toFixed(d) + "%" : "–";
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
  const T = (k, l) => window.PLAIN.term(k, l);

  // ------------------------------------------------------------------ grades and stars
  function grade(frac) {
    if (!isNum(frac)) return "–";
    return frac >= 0.8 ? "A" : frac >= 0.65 ? "B" : frac >= 0.5 ? "C" : frac >= 0.35 ? "D" : "F";
  }
  const SECTION_SHORT = {
    "A. Valuation": "Cheapness", "B. Quality & safety": "Financial health", "C. Profitability & growth": "Profits & growth",
    "D. Momentum & market signals": "Trend & signals", "E. Risk": "Low risk", "F. 1-year forecast": "1-year outlook",
    "A. Trend": "Trend", "B. Risk": "Low risk", "C. Cost & structure": "Cost & structure", "D. 1-year forecast": "1-year outlook",
  };
  function reportCard(sc) {
    return `<div class="grades">${sc.sections.map((s) => {
      const g = grade(s.score / s.max);
      return `<span class="grade g-${g}" title="${esc(s.section)}: ${s.score.toFixed(1)} of ${s.max} points"><b>${g}</b> ${esc(SECTION_SHORT[s.section] || s.section)}</span>`;
    }).join("")}</div>
    <div class="muted small">Grades: A = excellent, B = good, C = average, D = weak, F = poor. "Low risk: A" means it is one of the calmer ones. "Cheapness" compares the price with profits, cash and other shares; the stars below compare it with our own estimate of what a share is worth.</div>`;
  }
  // Morningstar-style: the discount needed for top marks grows with how uncertain the value estimate is
  // margin of safety for each uncertainty level: the same table as the engine's score (MARGIN_OF_SAFETY in score.py)
  const MOS = { "Low": 0.2, "Medium": 0.3, "High": 0.4, "Very high": 0.5, "Extreme": 0.75 };
  function stars(r) {
    const fv = r.fair_value || {};
    const up = isNum(fv.upside_vs_market) ? fv.upside_vs_market : fv.upside;
    if (!isNum(up) || !fv.value || up <= -1) return null;
    // the stock's own uncertainty rating (Eq 89), the one shown in its Uncertainty badge; pages made before it
    // existed fall back to the old rule based on price swings alone
    const u = (r.scorecard || {}).uncertainty;
    const vol = ((r.forecast || {}).volatility || {}).sigma_1y;
    const [unc, D] = u && MOS[u.level] != null ? [u.level, MOS[u.level]]
      : !isNum(vol) ? ["Medium", 0.3] : vol < 0.2 ? ["Low", 0.2] : vol < 0.35 ? ["Medium", 0.3] : vol < 0.5 ? ["High", 0.4] : ["Very high", 0.5];
    const p = 1 / (1 + up);   // price as a share of value
    const n = p <= 1 - D ? 5 : p <= 1 - D / 2 ? 4 : p <= 1 + D / 2 ? 3 : p <= 1 + D ? 2 : 1;
    return { n, unc, D, gap: 1 - p, text: "★★★★★".slice(0, n) + "☆☆☆☆☆".slice(0, 5 - n) };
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
    const rows = [];
    // 1. keep for a year
    const RA = {
      "Strong Buy": ["good", "Yes: one of the stronger choices, as part of a spread-out portfolio"],
      "Buy": ["good", "Yes, as part of a spread-out portfolio"],
      "Hold": ["ok", "Only as a small part of a spread-out portfolio"],
      "Reduce": ["warn", "No: the model sees more negatives than positives"],
      "Avoid": ["bad", "No: too many warning signs"],
    }[sc.rating] || ["info", sc.rating];
    rows.push([RA[0], "Should I buy it to keep for about a year?", RA[1],
      `On ${money(amt, c, 0)}, the average expectation is ${money(amt * fc.expected_total_return, c, 0)} after a year (a ${pct(fc.prob_beat_cash)} chance of beating a bank deposit). In a bad year (1 in 20) it could lose about ${money(amt * fc.var_95, c, 0)}.`]);
    // 2. quick trade
    const w = H["5"];
    if (w) {
      // the answer comes from the Quick-trade check card (site/quicktrade.js), which grades it once the price data is in
      const ratio = w.expected_gross > 0 ? Math.round(w.sigma / w.expected_gross) : null;
      rows.push(["warn", "Is it good for a quick trade (a day to a week)?", "Checking…",
        `Scored out of 100 (higher is better) on five points in the <a href="#qt-card">Quick-trade check</a> below; the label comes only from the score: Buy 70–100, Watch 50–69, Avoid 0–49. Over a week the price typically moves about ±${pct(w.sigma, 1)}, while the model's expected gain after costs is ${pct(w.expected_net, 2, true)}${ratio ? `, about 1/${ratio} of the typical move` : ""}.`, "qt-row"]);
    }
    // 3. borrowing
    const m21 = H["21"];
    if (e.leveraged_inverse) {
      rows.push(["bad", "Should I borrow money to buy it?", "No: this fund already uses borrowed money or derivatives inside", "Borrowing to buy it would stack leverage on leverage."]);
    } else if (m21 && m21.sizing && m21.sizing.sigma2 > 0) {
      const rate = r.market === "HK" ? 0.06 : 0.08;
      const kelly = (m21.expected_gross - st.round_trip_cost - rate * 21 / 252) / m21.sizing.sigma2;
      const m = st.maintenance_default || 0.25;
      const pCall = m21.lev ? cdfAt(st.lev_grid, m21.lev.low, 1 / (2 * (1 - m)) - 1) : null;
      rows.push([kelly < 1 ? "bad" : "warn", "Should I borrow money (leverage) to buy it?",
        kelly < 1 ? "No: on the model's numbers, borrowing doesn't pay" : "Only with great care: the edge is small and losses multiply",
        `The extra expected gain is smaller than the interest (about ${pct(rate)} a year) and the extra risk justify.${isNum(pCall) ? ` With 2× borrowed money, the chance of a ${T("margin_call", "margin call")} within a month is ${pCall < 0.001 ? "under 0.1%" : "about " + pct(pCall, 1)}, and losses would be doubled.` : ""}`]);
    }
    // 4. bumpiness
    const vol = (fc.volatility || {}).sigma_1y;
    if (isNum(vol)) {
      const [lv, word] = vol < 0.15 ? ["good", "Low"] : vol < 0.3 ? ["ok", "Medium"] : vol < 0.5 ? ["warn", "High"] : ["bad", "Very high"];
      const d1 = H["1"];
      rows.push([lv, "How bumpy is the ride?", `${word}: swings about ±${pct(vol)} in a typical year (total volatility, 1-year forecast)`,
        `${m21 ? `A typical month moves about ±${money(amt * m21.sigma, c, 0)} on ${money(amt, c, 0)}. ` : ""}${d1 ? `A bad day (1 in 20) costs about ${money(amt * d1.var_95, c, 0)}.` : ""}`]);
    }
    if (e.leveraged_inverse) {
      rows.push(["bad", "Can I hold it for months?", "No: it is built for trades of about a day",
        isNum(e.decay_1y) ? `Resetting every day costs about ${pct(e.decay_1y)} a year even if the index ends where it started.` : "Resetting every day makes it lose value in choppy markets."]);
    }
    const s = stars(r);
    return `<div class="card verdict"><h2>The short answer</h2>
      <table class="small verdict-table"><tbody>${rows.map(([l, q, a, why, id]) => `<tr${id ? ` id="${id}"` : ""}><td class="light">${LIGHT[l]}</td><td><b>${esc(q)}</b><div class="answer">${esc(a)}</div><div class="muted">${why}</div></td></tr>`).join("")}</tbody></table>
      <h3 style="margin-top:14px">Report card</h3>${reportCard(sc)}
      ${s ? `<p class="small" style="margin-top:8px"><b>Price vs our value estimate:</b> <span class="stars">${s.text}</span> ${s.gap >= 0 ? `about ${pct(s.gap)} below` : `about ${pct(-s.gap)} above`} our estimate of what a share is worth (compared with the typical gap in this market). Because its ${T("uncertainty", "uncertainty")} is <b>${esc(s.unc)}</b>, 5 stars needs a ${pct(s.D)} discount: a ${T("margin_of_safety", "margin of safety")} in case the estimate is wrong.${s.unc === "Extreme" && s.gap > 0.5 ? ` <b>Careful:</b> a price this far below our estimate often means the market expects problems the accounts don't show yet (such as bad loans or debts), so treat these stars with great caution.` : ""}</p>` : ""}
      <p class="small muted">Based only on the models and public data described on this page. It doesn't know your situation, so it isn't personal advice.</p></div>`;
  }

  // ------------------------------------------------------------------ a plain meaning for every equation
  function explain(n, e, r) {
    const v = e.value, d = e.detail || {}, c = r.currency, P = (x, k = 0, s = false) => pct(x, k, s);
    if (e.status === "not applicable" || e.status === "not available") return esc(e.note || "No data for this stock.");
    if (e.status === "market level") return "Measured for the whole market, not for one stock: see the Track record page.";
    if (e.status === "portfolio level") return "Used when building a portfolio of several holdings: see Invest my money.";
    const fvCmp = (x) => isNum(x) && r.price ? ` (${x > r.price ? P(x / r.price - 1, 0, true) + " above" : P(1 - x / r.price) + " below"} today's price)` : "";
    switch (n) {
      case 1: return `Over the last year the price changed about ${P(Math.expm1(v), 0, true)}; it swings about ${P(d.vol_annual)} in a typical year.`;
      case 2: return v > 0.05 ? "The price wanders without returning to a fixed level, like almost all shares, so the models forecast changes, not levels." : "The price has tended to drift back toward a level, which is unusual for a share.";
      case 3: return v > 1.1 ? "Moves have tended to continue for a while (a trending price)." : v < 0.9 ? "Moves have tended to partly reverse later." : "Month-to-month moves look mostly random.";
      case 4: return isNum(v) ? (v > 0 ? `The business has produced about ${big(v, c)} a year of free cash: money left after running and investing in the business.` : `The business has used more cash than it produced (${big(v, c)} a year).`) : "–";
      case 5: return `Lenders and shareholders together expect about ${P(v, 1)} a year from this company, so its future cash is valued at that rate.`;
      case 6: return `Valuing all its future free cash gives about ${money(v, c)} per share${fvCmp(v)}.`;
      case 7: return `Valuing its future dividends gives about ${money(v, c)} per share${fvCmp(v)}.`;
      case 8: return `Valuing what it owns plus its future extra profits gives about ${money(v, c)} per share${fvCmp(v)}.`;
      case 9: return `Using only its own profits it could grow about ${P(v, 1)} a year (its return on shareholders' money × the share of profit it keeps).`;
      case 10: return `Priced like similar companies (on profit, cash profit or book value), a share would be worth about ${money(v, c)}${fvCmp(v)}.`;
      case 11: return `Passed ${v} of ${Object.keys(d).length || 9} financial-health checks: ${v >= 7 ? "strong" : v >= 4 ? "average" : "weak"}.`;
      case 12: return `Bankruptcy-risk score ${Number(v).toFixed(2)}: ${d.zone === "safe" ? "safe zone (low risk)" : d.zone === "grey" ? "grey zone (watch it)" : "distress zone (higher risk)"}.`;
      case 13: return d.flagged ? `Accounting patterns sometimes seen with dressed-up profits (score ${Number(v).toFixed(2)} is above −1.78): read the reports carefully.` : `No sign of dressed-up profits (score ${Number(v).toFixed(2)}, below the −1.78 warning line).`;
      case 14: return v > 1 ? `The latest results were clearly better than usual (${Number(v).toFixed(1)} standard deviations above).` : v < -1 ? `The latest results were clearly worse than usual (${Number(v).toFixed(1)} standard deviations).` : "The latest results were about as usual.";
      case 15: return `When the whole market moves 10%, this ${r.is_etf ? "fund" : "stock"} has tended to move about ${(10 * v).toFixed(1)}% the same way.`;
      case 16: return `For its level of market risk, investors would normally expect about ${P(v, 1)} a year.`;
      case 17: return `A six-factor model (size, value, profitability, investment style, momentum) puts its normal yearly return at about ${P(v, 1)}.`;
      case 18: return `Over the past year (leaving out the last month) the price ${v >= 0 ? "rose" : "fell"} ${P(Math.abs(v))}. Strong past years have tended to be followed by slightly better ones.`;
      case 19: return `A pattern model of its past monthly returns expects about ${P(Math.expm1(v), 1, true)} over 12 months. Such patterns are weak, so it gets only a small say.`;
      case 20: return `A volatility model forecasts swings of about ±${P(v)} over the next year.`;
      case 21: return `The same model, giving falls more weight than rises (bad news makes markets more nervous): about ±${P(v)} over the next year.`;
      case 22: return `Recent swings, counting the latest days most: about ±${P(v)} a year.`;
      case 23: return `Its sensitivity to the market today is about ${Number(v).toFixed(2)}${isNum(d.beta_1y_ago) ? ` (a year ago ${Number(d.beta_1y_ago).toFixed(2)})` : ""}.`;
      case 24: return `In this market, about ${P(v)} of a gap between price and value has tended to close within a year.`;
      case 25: return `A simple textbook random-walk model puts the middle price in a year at about ${money(v, c)} (for comparison only).`;
      case 26: return `Sudden jumps: about ${Number(v).toFixed(1)} a year on average${isNum(d.jump_sd) ? `, typically ±${P(d.jump_sd)} each` : ""}.`;
      case 27: return `The options market's own forecast of its swings: about ±${P(v)} a year.`;
      case 28: return `Across thousands of simulated years, the average result is ${P(v, 1, true)}; the chance the price ends higher is ${P(d.prob_price_up)}.`;
      case 29: return `In the worst 1 in 100 simulated years, the average loss is about ${P(v)}.`;
      case 30: return `Over the last 3 years it earned ${Number(v).toFixed(2)} units of return for each unit of risk (above 1 is excellent, about 0.5 typical, below 0 poor).`;
      case 31: return `Combining the normal required return with every tested opinion gives an expected return of about ${P(Math.expm1(v), 1, true)} for the year.`;
      case 34: return "How much the price moves per million traded: lower means easier to buy and sell without moving the price.";
      case 35: return `Last month it moved ${P(-v, 1, true)}. Very short-term moves have tended to partly reverse.`;
      case 36: return `The part of its swings that the market and style factors don't explain: about ±${P(v)} a year.`;
      case 37: return `Return on shareholders' money is ${P(d.roe_now, 1)} now and is expected to drift toward ${P(v, 1)} (typical for similar companies).`;
      case 38: return `A model trained on thousands of companies expects next year's profit of about ${big(v, c)}.`;
      case 39: return `At today's price, its expected profits imply a return of about ${P(v, 1)} a year${isNum(d.spread_vs_cost_of_equity) ? `, ${d.spread_vs_cost_of_equity >= 0 ? P(d.spread_vs_cost_of_equity, 1) + " more" : P(-d.spread_vs_cost_of_equity, 1) + " less"} than investors normally require` : ""}.`;
      case 40: return `Shares in this market are expected to beat a bank deposit by about ${P(v, 1)} a year (the market risk premium).`;
      case 41: return v > 0 ? `Extra yearly return demanded for country risk: ${P(v, 1)}.` : "No extra country risk compared with the home market.";
      case 42: return `Profit not backed by cash, compared with its assets: ${P(v, 1)}${v > 0.05 ? " (high: a warning sign)" : " (fine)"}.`;
      case 43: return `Each year its gross profit equals ${P(v)} of everything it owns${v > 0.3 ? " (very profitable)" : v > 0.15 ? " (solid)" : " (thin)"}.`;
      case 44: return `Its daily moves have fat tails: ${Number(v).toFixed(1)} on this scale (lower means more extreme days than a bell curve would predict).`;
      case 45: return `On a very bad day (1 in 100), the expected loss is about ${P(v, 1)}.`;
      case 46: return `Chance it is in a nervous, high-volatility phase right now: ${P(v)}.`;
      case 47: return `Swings measured from each day's high and low: about ±${P(v)} a year${isNum(d.last_3_months) ? ` (last 3 months ±${P(d.last_3_months)})` : ""}.`;
      case 48: return `Volatility forecast from daily trading ranges: about ±${P(v)} over the next year.`;
      case 49: return `The latest report's wording is ${v > 0.1 ? "positive" : v < -0.1 ? "negative" : "neutral"} (score ${Number(v).toFixed(2)}).`;
      case 50: return `The latest report is ${P(v)} similar to the previous one. Big unexplained changes have tended to come before weaker returns.`;
      case 51: return v > 0.2 ? `Directors and other insiders bought more shares than they sold (ratio ${Number(v).toFixed(2)}): a good sign.` : v < -0.2 ? `Insiders sold more than they bought (ratio ${Number(v).toFixed(2)}). They sell for many reasons, so this is a weak signal.` : (d.trades === 0 ? "No insider trades reported recently (neutral)." : "Insider buying and selling roughly balance.");
      case 52: return r.market === "US" ? `${P(v)} of recent trading was short selling (bets that the price will fall).` : `It would take about ${Number(v).toFixed(1)} days of normal trading to buy back all the shares sold short.`;
      case 55: return Math.abs(v) < 1e-9 ? "No signal passed the honest tests in this market, so the stock-ranking model has no view (the forecast rests on the required return)." : `The stock-ranking model's view: ${P(v, 1, true)} versus a typical stock over a year (only partly trusted, as tested).`;
      case 63: return `Buying and later selling once costs about ${P(v, 2)} of the amount (price gap between buyers and sellers, plus fees${r.market === "HK" && !r.is_etf ? " and stamp duty" : ""}).`;
      case 64: return `Its biggest one-day jump last month: ${P(v, 1, true)}. Stocks with lottery-like jumps have tended to do worse later.`;
      case 65: return `The price is ${P(v)} of its highest level in the past year${v > 0.95 ? " (near the top, which has tended to be a good sign)" : ""}.`;
      case 72: return `Last month: ${P(Math.expm1(v), 1, true)} came while the market was closed, ${P(Math.expm1(d.daytime), 1, true)} during trading hours.`;
      case 74: return `In this calendar month it has averaged ${P(v, 1, true)} over past years.`;
      case 75: return v > 0.01 ? `It has ${P(Math.expm1(v), 1)} more shares than a year ago: new shares dilute existing owners.` : v < -0.01 ? `It has ${P(-Math.expm1(v), 1)} fewer shares than a year ago (buybacks), which helps existing owners.` : "The number of shares hardly changed in a year.";
      case 76: return `Sales ${v >= 0 ? "grew" : "fell"} ${P(Math.abs(v), 1)} versus a year earlier${isNum(d.earnings_growth) ? `; profit ${d.earnings_growth >= 0 ? "rose" : "fell"} ${P(Math.abs(d.earnings_growth))}` : ""}.`;
      case 77: return esc(e.note || "Results calendar.");
      case 78: return `In an honest test on days it had not seen, the most accurate volatility model for this ${r.is_etf ? "fund" : "stock"} was ${esc({ gjr_t: "GJR-GARCH", garch_t: "GARCH", har: "HAR", ewma: "EWMA", vix_beta: "the market volatility index × beta" }[v] || v)}; the forecast leans on it most.`;
      case 79: return `With 2× borrowed money, chance of a margin call within a month: ${v < 0.001 ? "under 0.1%" : P(v, 1)}.`;
      case 80: return `Daily resetting costs about ${P(v)} a year if the index ends where it started.`;
      case 81: return `Over the last 12 months it ${v >= 0 ? "beat" : "trailed"} a bank deposit by ${P(Math.abs(v))}: ${v >= 0 ? "an upward" : "a downward"} trend.`;
      case 83: return `Distance to default ${Number(v).toFixed(1)}: its assets would have to fall ${Number(v).toFixed(1)} standard deviations below the debt level within a year. Chance of default within a year: ${d.default_probability_1y < 0.0001 ? "under 0.01%" : P(d.default_probability_1y, 2)}${v > 4 ? " (very safe)" : v > 2 ? " (reasonably safe)" : " (worth watching)"}.`;
      case 84: return `In the worst past crisis it ${v < 0 ? "lost" : "gained"} ${P(Math.abs(v))}. ${esc(e.note || "")}`;
      case 85: return `On the worst 2.5% of two-week periods, the average loss would be about ${P(v, 1)}. Banks must hold capital against this measure.`;
      case 86: return `${P(v)} of its ups and downs come from the whole market and broad styles (you can't diversify that away); ${P(d.specific)} is specific to it and mostly cancels out in a spread-out portfolio.`;
      case 82: return `Short-term ranges are built from ${Number(v).toLocaleString()} of its own past daily surprises, so their shape is its real one.`;
      default: return esc(e.note || "");
    }
  }
  const STATUS_ICON = { "used": "✅", "not applicable": "➖", "not available": "⚠️", "market level": "🌐", "portfolio level": "🧺" };
  function coverageLine(r) {
    const vals = Object.values(r.equations || {});
    const cnt = (s) => vals.filter((e) => e.status === s).length;
    return `<p class="small"><b>${cnt("used")}</b> methods were calculated for this ${r.is_etf ? "fund" : "stock"} ✅, <b>${cnt("not applicable")}</b> don't apply to it ➖ (the reason is shown), <b>${cnt("not available")}</b> lacked data ⚠️, and <b>${cnt("market level") + cnt("portfolio level")}</b> work on the whole market or a portfolio 🌐🧺.</p>`;
  }

  // ------------------------------------------------------------------ learn page: like a professional
  function proGuide() {
    const step = (n, title, why, how, ex) => `<div class="step"><div class="step-n">${n}</div><div><h3>${title}</h3>
      <p class="small"><b>Why professionals do it:</b> ${why}</p><p class="small"><b>How to do it here:</b> ${how}</p>${ex ? `<p class="small muted">Example: ${ex}</p>` : ""}</div></div>`;
    return `
      <div class="card"><h2>Invest like a professional, step by step</h2>
        <p>Professional investors don't win by guessing tomorrow's price. They follow a written process that controls risk and costs and lets probabilities work over many decisions and many years. Here is that process in 8 steps, with the tool on this site for each one.</p>
        ${step(1, "Know your goal and your time", "The right investment depends on when you need the money. Shares can fall 30–50% in a bad year, so money needed within about 3 years should not be in shares.", "Pick your holding period on <a href=\"#/invest\">Invest my money</a>. The site shows what could happen over that exact period.", "Saving for something in 6 months? Keep it in a bank deposit. Investing for 10 years? Shares and ETFs make sense.")}
        ${step(2, "Build a safety cushion first", "Professionals never let a short-term need force them to sell at a bad time.", "Before investing, keep 3–6 months of expenses in cash and pay off expensive debt (credit cards charge far more than shares usually earn).", "")}
        ${step(3, "Start with a cheap, spread-out core", "Most professional funds fail to beat a simple index fund over 15 years once fees are counted (S&P's SPIVA reports). A broad index ETF gives you hundreds of companies at once for very low cost.", "On <a href=\"#/invest\">Invest my money</a>, choose \"ETFs only\". Broad funds such as SPY/VOO (US) or 2800 Tracker Fund (Hong Kong) are the usual core.", "Many professionals put most of their own savings in index funds and pick individual stocks only with a smaller part.")}
        ${step(4, "Pick stocks with a checklist, not a feeling", "Warren Buffett's long record is largely explained by buying safe, high-quality, sensibly priced companies and holding them (Frazzini, Kabiller & Pedersen, 2018). A checklist stops you buying on excitement.", "On each stock page read <b>The short answer</b>. Look for: Financial health A or B, Price vs value ★★★ or more, no red flags, and a rating of Buy or better.", "A company with health A, value ★★★★ and a Buy rating passes; one with health D and a red flag fails, however exciting its story.")}
        ${step(5, "Decide how much before you buy", "No professional bets everything on one idea, because even good ideas often fail. They size each position so one mistake cannot hurt them badly. The Kelly formula they use says: bet more when the edge is bigger and the risk smaller, and in practice bet only part of what it says.", "Use <b>How much to buy?</b> on each stock page, or let Invest my money size everything. It keeps each stock to 5–15% of your money depending on your risk profile.", "With USD 10,000 and the balanced profile, no single stock gets more than about USD 1,000.")}
        ${step(6, "Spread across different kinds of business", "Shares in the same industry tend to fall together. Spreading across banks, technology, utilities, health care and both markets means one bad industry can't sink you.", "Invest my money limits each sector (20–35%) and shows the spread. On stock pages, look at the sector before adding another stock like one you already own.", "")}
        ${step(7, "Keep costs low and trade rarely", "Every trade costs money (price gap, fees, Hong Kong stamp duty), and over a day or a week those costs are bigger than the expected gain. Renaissance Technologies, the most successful trading firm, spends huge effort keeping its costs tiny; most people can't, so they should trade less.", "Every page shows the cost of buying and selling. The short-term table shows when costs eat the expected gain.", "In Hong Kong, buying and selling once costs about 0.3% for shares but about 0.1–0.2% for ETFs, which pay no stamp duty.")}
        ${step(8, "Review on a schedule and write your sell rules in advance", "Professionals decide in advance what would make them sell and check on a fixed timetable, so fear and excitement don't make the decision for them.", "Check once a month. Consider selling if a holding's rating falls to Reduce or Avoid, a red flag appears, or it grows far above its size limit. Rebalance once a year with Invest my money. Don't use borrowed money until you have years of experience. The leverage check on each page shows why.", "")}
      </div>
      <div class="card"><h2>What the paid "AI prediction" websites do, and what we learned from them</h2>
        <table class="small"><thead><tr><th>Service</th><th>How it scores stocks</th><th>What its track record really shows</th></tr></thead><tbody>
          <tr><td><b>Danelfin</b> (AI Score 1–10)</td><td>Hundreds of daily technical, fundamental and sentiment signals turned into a chance of beating the market over about 3 months.</td><td>Published results are its own backtests; no independent live audit was found.</td></tr>
          <tr><td><b>Zacks Rank</b> (#1–#5)</td><td>Mainly changes in analysts' earnings forecasts, aimed at 1–3 months.</td><td>Its own backtests look strong, but an independent review found its managed account roughly matched the S&P 500 (1995–2009).</td></tr>
          <tr><td><b>Seeking Alpha Quant</b> (A–F grades)</td><td>Over 100 metrics graded against the same sector: value, growth, profitability, momentum and earnings-forecast changes.</td><td>A university study promoted by the company reports it predicted returns; we found no independent peer-reviewed test of results after costs.</td></tr>
          <tr><td><b>TipRanks Smart Score</b> (1–10)</td><td>8 factors: analysts, insiders, bloggers, hedge funds, news, crowd, technicals and fundamentals. Only the top few % get a 10.</td><td>Reported outperformance is its own figure, without a published method or audit.</td></tr>
          <tr><td><b>Morningstar</b> (1–5 stars)</td><td>Analysts estimate a fair value. Stars depend on the price's discount to it, and need a bigger discount when the estimate is more uncertain (a margin of safety).</td><td>A valuation view for the long term, not a short-term prediction.</td></tr>
        </tbody></table>
        <p class="small"><b>What we copied:</b> report-card grades (A–F) for each part of the analysis, value stars with a margin of safety that grows with uncertainty, a one-glance short answer, and a reason for each score. <b>What we did not copy:</b> claims of high accuracy. Any honest service, us included, can only give probabilities. Our ranges and models are tested on days and years they had not seen, and the results, good and bad, are on the <a href="#/track">Track record</a> page.</p>
        <p class="small muted">Some of their inputs (analysts' forecasts, news feeds, crowd data) are paid data that a free site cannot use. Our insider, short-selling, report-text and accounting signals cover similar ground from free public sources.</p></div>
      <div class="card"><h2>Why top investors earn so much, and what you can copy</h2>
        <ul class="small">
          <li><b>Warren Buffett</b> earned about 20% a year for decades by buying safe, profitable, reasonably priced companies and holding them for a very long time. A study (Frazzini, Kabiller & Pedersen, 2018) found that he also used about 1.7× leverage from his insurance companies' cash, which cost him less than government bills. <i>You can copy</i> the quality-plus-sensible-price checklist and the patience. <i>You can't copy</i> the cheap leverage, which is why the site never recommends borrowing.</li>
          <li><b>Jim Simons' Medallion fund</b> (Renaissance Technologies) earned roughly 40% a year after very high fees by making huge numbers of small, short-term bets that each had only a tiny edge. One of its leaders said they were right only about 50.75% of the time. It wins through massive data, very low trading costs, strict risk control and refusing to grow too big. <i>You can copy</i> thinking in probabilities, spreading many small bets and keeping costs low. <i>You can't copy</i> their speed, data or costs, so short-term trading is a losing game for most people.</li>
          <li><b>Most fund managers</b> earn a lot because they charge fees on very large sums. A classic hedge-fund deal is 2% of the money every year plus 20% of the profits. They are paid even when they don't beat the market, and most actively managed funds trail their index over 15 years (S&P SPIVA). <i>You can copy</i> what this teaches: fees compound, so a cheap index fund beats most professionals.</li>
          <li><b>What they all share:</b> a written process, risk control before return, spreading money across many bets, patience, low costs, and records of every decision so they learn from mistakes.</li>
        </ul></div>
      <div class="card"><h2>Questions beginners ask</h2>
        ${[
          ["How much money do I need to start?", "In the US you can buy single shares (and many brokers sell fractions), so even USD 100 works. In Hong Kong shares trade in board lots, and one lot often costs HKD 2,000–50,000. With little money, a Hong Kong ETF such as 2800 (lots of 500 units) or a US index ETF is the easiest way to spread it."],
          ["How do I actually buy a stock?", "1) Open an account with a licensed broker (a bank or an online broker) and put money in. 2) Search the code shown on this site (e.g. AAPL, 0700). 3) Choose how many shares (Hong Kong: whole board lots). 4) Use a <b>limit order</b>, which sets the most you will pay, instead of a market order. 5) Confirm, and keep a note of why you bought it."],
          ["What does a \"Buy\" rating mean here?", "That the scorecard and the 1-year forecast are positive overall. It is a probability, not a promise: a Buy can still fall, and roughly a third to half of individual stocks fall in any given year."],
          ["Can I lose all my money?", "With one company, yes. Companies can fail. With a spread-out portfolio or a broad ETF, losing everything would need a disaster, but falls of 30–50% in a bad year have happened several times. With borrowed money you can lose more than you put in."],
          ["Why does the site say short-term trading is mostly luck?", "Over a day or a week a typical share moves 1–3% at random, while the expected gain is 0.01–0.2% and costs are 0.05–0.3%. Our own direction models are right only about 50–54% of the time over short periods. Professionals with far better tools win short-term only through huge scale and tiny costs."],
          ["How often should I check?", "Once a month is plenty. Daily checking makes people sell in panics and buy in bubbles, the two most expensive mistakes."],
          ["Is this financial advice?", "No. It is an educational model built from public data. It doesn't know your income, debts, taxes or goals. When in doubt, ask a licensed adviser."],
        ].map(([q, a]) => `<details class="faq"><summary><b>${q}</b></summary><p class="small">${a}</p></details>`).join("")}
      </div>`;
  }

  // ------------------------------------------------------------------ invest page helpers
  function howToBuy(market, cur) {
    return `<div class="card plain"><h2>How to actually buy this, step by step</h2><ol class="small">
      <li>Open an account with a licensed ${market === "HK" ? "Hong Kong" : "US"} broker (your bank or an online broker) and deposit the money in ${cur}.</li>
      <li>For each line in "What to buy", search the code (for example ${market === "HK" ? "2800 or 0700" : "VOO or AAPL"}) and enter the number of ${market === "HK" ? "shares (whole board lots)" : "shares"} shown.</li>
      <li>Use a <b>limit order</b> at about today's price. You won't pay more than you choose, and if it doesn't fill, try again the next day.</li>
      <li>Leave the cash part in your account or a deposit. It is part of the plan.</li>
      <li>Write down the date, price and reason for each purchase. Check once a month, rebalance once a year, and sell a holding if its rating falls to Reduce or Avoid.</li></ol>
      <p class="small muted">Prices move every second, so the amounts will differ slightly from this plan. That's normal.</p></div>`;
  }
  function holdingReason(x, days) {
    const ann = x.sigma == null ? null : x.sigma / Math.sqrt(Math.max(days || 252, 1) / 252);   // swings per year
    const risk = ann == null ? "" : ann < 0.15 ? "calm" : ann < 0.3 ? "average swings" : "bumpy";
    const kind = x.is_etf ? "a fund holding many companies" : "a single company";
    return `${x.rating} rating, ${risk}, ${kind}`;
  }

  window.SIMPLE = { verdictCard, reportCard, stars, grade, explain, coverageLine, STATUS_ICON, proGuide, howToBuy, holdingReason };
})();
