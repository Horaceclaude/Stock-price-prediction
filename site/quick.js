/* Quick trades: a ranking for holding a day to a week, built from each security's short-term numbers (the same
   numbers as the Short-term outlook table on its own page). Honest by design: it shows how often the expected gain
   is smaller than the trading cost, and how close to a coin flip short-term direction was in the site's own tests. */
(function () {
  "use strict";
  const L = window.L;        // both wordings of every text (site/lang.js)
  let DATA = null, LIVEQ = {}, quickWatch = null;
  const state = { h: "1", m: "ALL", t: "ALL", li: false, pos: false, ok: false, sort: "grade", n: 50 };
  const HLABEL = { "1": "next day", "3": "3 days", "5": "1 week" };
  const HPRO = { "1": "1 day", "3": "3 days", "5": "1 week" };
  const SORTS = {      // [Pro, Plain], order
    grade: [["Quick-trade score (high to low)", "Quick-trade score (best first)"], (r) => (r.qg == null ? -1 : r.qg + (r.qr || 0) / 1000 + (r.qe == null ? -9 : r.qe) / 1e5)],   // the report's order: score, raw, EV
    exp: [["Expected return after costs (high to low)", "Best average result after costs"], (r, H) => r.h[H][0]],
    ratio: [["Risk-adjusted return (expected return ÷ volatility)", "Best for the risk (average result ÷ typical move)"], (r, H) => r.h[H][0] / r.h[H][2]],
    gain: [["Probability of a positive net return (high to low)", "Highest chance of a gain after costs"], (r, H) => (r.h[H][1] == null ? -1 : r.h[H][1])],
    cost: [["Round-trip cost (low to high)", "Cheapest to buy and sell"], (r) => -(r.rc == null ? 1 : r.rc)],
    calm: [["Volatility (low to high)", "Calmest (smallest typical move)"], (r, H) => -r.h[H][2]],
  };

  async function load() {
    if (DATA) return DATA;
    try { const r = await fetch("data/quick.json", { cache: "no-cache" }); DATA = r.ok ? await r.json() : null; } catch (e) { DATA = null; }
    // the quick-trade score of each security (scripts/quick_grades.js, with site/quickgrade.js)
    if (DATA && Array.isArray(DATA.rows)) {
      try {
        const r = await fetch("data/quick_grades.json", { cache: "no-cache" }), G = r.ok ? await r.json() : null;
        if (G && G.rows) { DATA.grades = G; for (const x of DATA.rows) { const g = G.rows[x.id]; if (g) { x.qg = g.g; x.qr = g.raw; x.qe = (g.ev || {}).evr; x.qv = g.v; x.qm = (g.hard || [])[0] || (g.gates || [])[0] || (g.v === "Buy" ? L.join("all Buy conditions met", "every Buy condition is met") : ""); } } }
      } catch (e) { /* the ranking works without it */ }
    }
    return DATA;
  }

  // ------------------------------------------------------------------ the short-term model (Eq 90): how reliable, in words
  // Two records, kept apart: the backtest (years the models had not seen, many weeks) and the live record (scores
  // archived each night, checked against what happened next). Win rates from fewer than 20 results are not shown.
  const pp = (x, d = 2) => (window.SITE.isNum(x) ? (x > 0 ? "+" : "") + (x * 100).toFixed(d) + "%" : "–");
  function backtestTable(q) {
    const S = window.SITE, M = window.METRICS, used = ["1", "3", "5"].filter((h) => (q.weights || {})[h] > 0);
    const rows = used.map((h) => {
      const t = ((q.tests || {})[h] || {}).top_decile;
      if (!t) return "";
      const ci = Array.isArray(t.net_ci95) ? `${pp(t.net_ci95[0])} to ${pp(t.net_ci95[1])}` : L("available after the next nightly update", "after the next nightly update");
      return `<tr><td>${L(HPRO[h], HLABEL[h])}</td><td class="num">${t.periods}</td><td class="num">${pp(t.gross_mean)}</td><td class="num"><b>${pp(t.net_mean)}</b></td>
        <td class="num">${ci}</td><td class="num">${M.rateHTML(t.net_hit_rate, t.periods)}</td>
        <td class="num">${S.isNum(t.net_max_drawdown) ? pp(t.net_max_drawdown, 1) : "–"}</td><td class="num">${S.isNum(t.net_info_ratio_ann) ? t.net_info_ratio_ann.toFixed(2) : "–"}</td></tr>`;
    }).join("");
    if (!rows) return "";
    const t0 = ((q.tests || {})[used[0]] || {}), td = t0.top_decile || {};
    const span = td.first_date && td.last_date ? `${S.esc(td.first_date)} to ${S.esc(td.last_date)}` : S.esc(t0.test_years || "recent years");
    const uni = S.isNum(td.n_universe) ? Math.round(td.n_universe).toLocaleString() : null;
    return `${L.p(`<b>Backtest, out of sample</b> (years the models had not seen: ${span}${uni ? `; about ${uni} securities ranked per week` : ""}). Long the top decile each week, relative to the cross-sectional average:`,
        `<b>Test on past years the models had not seen</b> (${span}${uni ? `; about ${uni} shares put in order each week` : ""}). Each week, buy the 10% the model likes most, and compare with the average share:`, "small")}
      <div style="overflow:auto"><table class="small qtrack"><thead><tr><th>${L("Horizon", "Holding time")}</th><th class="num">${L("Periods (n)", "Number of tests")}</th><th class="num">${L("Mean excess return, gross", "Average result vs the average share, before costs")}</th><th class="num">${L("Net of costs", "After costs")}</th>
        <th class="num">${L("95% confidence interval, net", "Likely true value, after costs (95% sure)")}</th><th class="num">${L("Hit rate, net", "How often it beat the average, after costs")}</th><th class="num">${L("Maximum drawdown, net", "Biggest fall from a peak, after costs")}</th><th class="num"${L.attr("title", "Annualised information ratio: mean excess return over the average security divided by its volatility, scaled to a year", "Average extra gain compared with the average share, divided by how much it varies, scaled to a year")}>${L("Annualised information ratio, net", "Extra gain for its ups and downs, a year (information ratio), after costs")}</th></tr></thead>
        <tbody>${rows}</tbody></table></div>`;
  }
  function liveTable(q) {
    const S = window.SITE, M = window.METRICS, lv = (q.live || {}).horizons || {};
    const first = (q.live || {}).first_day;
    if (!Object.keys(lv).length) return L.p(`<b>Live record</b> (forward, real time): starts with the first archived day${first ? " (" + S.esc(first) + ")" : ""}; each night's scores are retained and evaluated against subsequent returns.`,
      `<b>Live record</b> (real days as they happen): it starts with the first saved day${first ? " (" + S.esc(first) + ")" : ""}. Every night's scores are kept and later checked against what really happened.`, "small");
    const rows = Object.entries(lv).map(([h, v]) => {
      const n = v.days, few = !(n >= M.MIN_N);
      return `<tr><td>${HLABEL[h] ? L(HPRO[h], HLABEL[h]) : S.esc(h)}</td><td class="num">${n}</td><td class="num">${pp(v.gross_mean)}${few ? "*" : ""}</td><td class="num">${pp(v.net_mean)}${few ? "*" : ""}</td>
        <td class="num">${M.rateHTML(v.net_hit_rate, n)}</td><td class="num">${few || !S.isNum(v.net_max_drawdown) ? "–" : pp(v.net_max_drawdown, 1)}</td><td class="num">${few || !S.isNum(v.net_info_ratio_ann) ? "–" : v.net_info_ratio_ann.toFixed(2)}</td></tr>`;
    }).join("");
    const anyFew = Object.values(lv).some((v) => !(v.days >= M.MIN_N));
    return `${L.p(`<b>Live record</b> (forward, real time, since ${S.esc(first || "–")}): the top decile of each night's scores relative to the average security over the following days.`,
        `<b>Live record</b> (real days as they happened, since ${S.esc(first || "–")}): each night's 10% favourites, compared with the average share over the next days.`, "small")}
      <div style="overflow:auto"><table class="small qtrack"><thead><tr><th>${L("Horizon", "Holding time")}</th><th class="num">${L("Days (n)", "Number of days")}</th><th class="num">${L("Mean excess return, gross", "Average result vs the average share, before costs")}</th><th class="num">${L("Net of costs", "After costs")}</th>
        <th class="num">${L("Hit rate, net", "How often it beat the average, after costs")}</th><th class="num">${L("Maximum drawdown, net", "Biggest fall from a peak, after costs")}</th><th class="num"${L.attr("title", "Annualised information ratio of the excess return over the average security", "Average extra gain compared with the average share, divided by how much it varies, scaled to a year")}>${L("Annualised information ratio, net", "Extra gain for its ups and downs, a year (information ratio), after costs")}</th></tr></thead>
        <tbody>${rows}</tbody></table></div>
      ${anyFew ? L.p(`* Fewer than ${M.MIN_N} observations: insufficient for inference, so hit rates are suppressed and averages are volatile from day to day.`, `* Fewer than ${M.MIN_N} results: too few to judge. So we show no win rates, and the averages can swing a lot from day to day.`, "small muted") : ""}`;
  }
  function reliability(q, name) {
    if (!q) return "";
    if (q.status !== "ok") return `<li><b>${name}:</b> ${L("no short-horizon signal passed its out-of-sample test, so the model provides no rank tonight and the quick-trade score's trend part uses the chart record alone.", "no short-term clue passed its test on years it had not seen, so the model gives no rank tonight, and the trend part of the quick-trade score uses only the chart record.")}</li>`;
    const used = ["1", "3", "5"].filter((h) => (q.weights || {})[h] > 0);
    const ev = window.QUICKGRADE && window.QUICKGRADE.modelEvidence ? window.QUICKGRADE.modelEvidence(q) : null;
    const conf = (p) => (p < 0.005 ? "under 1" : p > 0.995 ? "over 99" : String(Math.round(100 * p)));
    const cf = ev && window.SITE.isNum(ev.confidence) ? conf(ev.confidence) + "%" : null;
    const verdict = cf ? (ev.ok ? L(` <b>Included in the quick-trade score here</b> (${cf} confidence that its top 10% outperformed the average after costs).`, ` <b>It counts in the quick-trade score here</b>: we are ${cf} sure that its top 10% did better than the average share after costs.`)
      : L(` <b>Excluded from the quick-trade score here</b>: out of sample, its top 10% did not clearly outperform the average after costs (${cf} confidence; 80% required).`, ` <b>It does not count in the quick-trade score here</b>: on years it had not seen, its top 10% wasn't clearly better than the average share after costs (we are ${cf} sure; 80% is needed).`)) : "";
    return `<li><b>${name}:</b> ${L(`based on the ${used.map((h) => HPRO[h]).join(", ")} model${used.length > 1 ? "s" : ""}.`, `built from the ${used.map((h) => HLABEL[h]).join(", ")} model${used.length > 1 ? "s" : ""}.`)}${verdict}
      <div class="track-box">${backtestTable(q)}</div><div class="track-box live">${liveTable(q)}</div></li>`;
  }
  // a price with the decimals of the stock's price step (site/metrics.js)
  const qp = (r, v) => (window.METRICS && window.SITE.isNum(v) ? (r.c ? r.c + " " : "") + window.METRICS.listPrice(r, v) : window.SITE.money(v, r.c));
  function livecell(r) {
    const S = window.SITE, lq = LIVEQ[r.m], q = lq && lq.q[r.id], day = ((DATA.quick || {})[r.m] || {}).day;
    // newer than the closes the quick-trade score used: a later day, or the same day's after hours
    if (!q || (day && (q.date < day || (q.date === day && q.session !== "post")))) return '<span class="muted">–</span>';
    const ch = q.session === "post" && q.date === day ? (r.p > 0 ? q.price / r.p - 1 : q.extChange) : q.change;   // after hours: since the official close
    const pre = q.session === "pre", post = q.session === "post", td = post && q.date === day;
    const lab = pre ? ["Pre-market", "Price before today's opening"] : post ? ["After hours", "Price after closing"] : ["Live", "Latest price"];
    return `<span${L.attr("title", `${lab[0]} quote at ${q.at}, delayed; change vs ${td ? "today's official close" : "the last close"}`, `${lab[1]}, from ${q.at} (a little late); the change is since ${td ? "today's closing price" : "the last closing price"}`)}>${qp(r, q.price)} <span class="${S.cls(ch)}">${S.pct(ch, 1, true)}</span>${q.session !== "regular" ? ` <span class="tag">${pre ? L("pre", "early") : L("AH", "late")}</span>` : ""}</span>`;
  }

  function accuracyText(d, H) {
    const S = window.SITE, acc = d.accuracy || {};
    const part = (m, name) => {
      const a = (acc[m] || {})[H];
      if (!a) return "";
      const dir = S.isNum(a.direction) ? L(`directional accuracy (outperform or underperform the average security): <b>${S.pct(a.direction, 1)}</b>`, `it said correctly whether a share would beat or trail the average one <b>${S.pct(a.direction, 1)}</b> of the time`)
        : L("no validated view", "it had no tested view");
      const w = S.isNum(a.weight) && a.weight > 0 ? L(`weight in the forecasts ${S.pct(a.weight, 0)}`, `the forecasts use it for ${S.pct(a.weight, 0)}`) : L("excluded from the forecasts (not validated out of sample), which therefore rest on the normal market return", "the forecasts don't use it (it couldn't prove itself), so they rest on the normal market return");
      return `<li><b>${name}:</b> ${dir}; ${w}.</li>`;
    };
    return part("US", "United States") + part("HK", "Hong Kong");
  }

  function render(app, d) {
    const S = window.SITE, H = state.h, label = d.horizons[H];
    let rows = d.rows.filter((r) => r.h[H] && r.st <= 5 && (state.m === "ALL" || r.m === state.m) &&
      (state.t === "ALL" || (state.t === "ETF") === (r.t === "ETF")) && (state.li || !r.li));
    const total = rows.length, positive = rows.filter((r) => r.h[H][0] > 0).length;
    if (state.pos) rows = rows.filter((r) => r.h[H][0] > 0);
    if (state.ok) rows = rows.filter((r) => r.qv === "Buy");
    // before the first quick-trade scores exist, the list falls back to the expected result after costs
    const noScore = state.sort === "grade" && !rows.some((r) => r.qg != null);
    const key = SORTS[noScore ? "exp" : state.sort][1];
    rows.sort((a, b) => key(b, H) - key(a, H));
    // ranking by the average result favours the bumpiest stocks: say so when it happens
    const med = (xs) => { const v = xs.filter(S.isNum).sort((a, b) => a - b); return v.length ? v[Math.floor(v.length / 2)] : NaN; };
    const topSig = med(rows.slice(0, 20).map((r) => r.h[H][2])), allSig = med(d.rows.filter((r) => r.h[H] && (state.li || !r.li)).map((r) => r.h[H][2]));
    const bm = [S.pct(topSig, 1), (topSig / allSig).toFixed(1), S.pct(allSig, 1)];
    const bumpy = state.sort === "exp" && rows.length >= 20 && topSig > 1.5 * allSig
      ? L.p(`<b>Note:</b> the top of this list is dominated by high-volatility securities. The top 20 have a typical volatility of ±${bm[0]} over this horizon, ${bm[1]}× that of the median security (±${bm[2]}). Higher volatility raises the mean return but also the size of losses and the uncertainty. To weigh both, sort by risk-adjusted return.`,
          `<b>Note:</b> the top of this list is mostly very bumpy shares. The top 20 typically move about ±${bm[0]} over this period, ${bm[1]}× as much as the usual share (±${bm[2]}). Bigger swings lift the average result, but they also make the losses bigger and the result less certain. To weigh both, sort by "Best for the risk".`, "small") : "";
    const tab = (attr, v, txt, on) => `<button data-${attr}="${v}" class="${on ? "on" : ""}">${txt}</button>`;
    const lvTag = (r) => (S.isNum(r.lv) ? (r.lv > 0 ? r.lv + "× daily" : "−" + Math.abs(r.lv) + "× daily") : "leveraged");
    const tag = (r) => (r.t === "ETF" ? ' <span class="tag">ETF</span>' : "") +
      (r.li ? ` <span class="tag warn"${L.attr("title", "Leveraged or inverse fund (daily reset)", "A fund that multiplies or reverses the index's moves and starts again every day")}>${lvTag(r)}</span>` : "") +
      (r.cc ? ` <span class="tag warn"${L.attr("title", "Covered-call fund: sells call options for income, capping most of the upside", "A fund that earns income by giving away most of a big rise")}>covered call</span>` : "");
    const edge = (e, s) => e > 0 ? `1/${Math.max(1, Math.round(s / e)).toLocaleString()}` : "–";
    const th = (cl, pro, plain, tp, tn) => `<th class="${cl}"${tp ? L.attr("title", tp, tn) : ""}>${L(pro, plain)}</th>`;
    app.innerHTML = `
      <div class="card plain"><h2>${L("Quick trades: ranking for holding periods of 1 day to 1 week", "Quick trades: a ranking for buying now and selling within a week")}</h2>
        ${L.p("For every stock and ETF: the distribution of returns from buying now and closing after 1, 3 or 5 trading days, i.e. the <b>expected return net of transaction costs</b>, the <b>probability of a gain</b> and the <b>volatility</b>. The figures are identical to the “Short-term outlook” table on each stock's page.",
          "For every stock and ETF, the site works out what usually happens if you buy now and sell after the next trading day, 3 trading days or a week: the <b>average result after trading costs</b>, the <b>chance of a gain</b> and how much the price <b>typically moves</b>. These are the same numbers as the \"Short-term outlook\" table on each share's page.")}
        <div class="notice small" style="margin:10px 0 0">${L("<b>One quick-trade rating: the quick-trade score.</b> The nightly short-term models (re-estimated every night on last day's, week's and month's returns, abnormal volume, overnight and intraday returns, recent results...) previously displayed their own rank as a separate “Quick score”. It is now one input of the quick-trade score: where buying the model's top 10% outperformed the average stock after costs out of sample (at least 80% confidence), its forecast is converted into an expected edge over the average stock and averaged equally with the chart record in the trend-and-momentum part. Company shares only (ETFs have no model forecast). Test results:",
          "<b>One rating for a quick trade: the quick-trade score.</b> The site's nightly short-term models learn every night from the last day's, week's and month's moves, unusual trading, moves while the market is closed and open, and recent results. They used to show their own rank as a separate \"Quick score\". Now it is one part of the quick-trade score: in a market where buying the model's top 10% did better than the average share after costs, on years it had not seen (we must be at least 80% sure), its forecast is turned into an expected lead over the average share and counts half of the \"which way it is heading\" part; the other half is the chart record. Only for company shares (ETFs have no model forecast). How that test came out:")}
          <ul style="margin:6px 0">${reliability((d.quick || {}).US, "United States")}${reliability((d.quick || {}).HK, "Hong Kong")}</ul></div>
        <div class="notice small" style="margin:10px 0 0">${(() => { const yr = esc2(((d.accuracy.US || {})[H] || {}).years || "recent years"); return L(`<b>Important.</b> Over 1 day to 1 week, returns are close to random. Out-of-sample directional accuracy of the short-term model (${yr}):`, `<b>Read this first.</b> Over a day or a week, prices move mostly at random. In tests on ${yr}, which it had not seen, the site's short-term model:`); })()}
          <ul style="margin:6px 0">${accuracyText(d, H)}</ul>
          ${L("50% would be random. Transaction costs, by contrast, are certain. Treat this list as where the odds are least unfavourable, not as recommendations; never use leverage for it, and review each stock's page (leverage check and 1-in-20 loss) before trading.",
            "50% would be the same as flipping a coin. Trading costs, on the other hand, are certain. So treat this list as \"where the odds are least bad\", not as tips, never borrow money for it, and look at each share's page (its leverage check and its 1-in-20 loss) before you trade.")}</div></div>
      <div class="card">
        <div id="q-updates" class="notice small" style="margin:0 0 12px"><b>${L("Update schedule", "When this page updates")}</b></div>
        <div class="tabs">${tab("h", "1", "Next trading day", H === "1")}${tab("h", "3", "3 trading days", H === "3")}${tab("h", "5", "1 week", H === "5")}</div>
        <div class="tabs">${tab("m", "ALL", "All markets", state.m === "ALL")}${tab("m", "US", "United States", state.m === "US")}${tab("m", "HK", "Hong Kong", state.m === "HK")}</div>
        <div class="tabs">${tab("t", "ALL", "Stocks and ETFs", state.t === "ALL")}${tab("t", "S", "Stocks", state.t === "S")}${tab("t", "ETF", "ETFs", state.t === "ETF")}</div>
        <div class="controls">
          <label>${L("Sort by", "Put in order of")}<select id="qsort">${Object.entries(SORTS).map(([k, v]) => L.opt(k, v[0][0], v[0][1], k === state.sort)).join("")}</select></label>
          <label class="check"><span><input type="checkbox" id="qpos" ${state.pos ? "checked" : ""}> ${L("Positive expected return after costs only", "Only show those with an average gain after costs")}</span></label>
          <label class="check"><span><input type="checkbox" id="qli" ${state.li ? "checked" : ""}> ${L("Include leveraged and inverse ETFs", "Also show funds that borrow or bet on falls (leveraged and inverse ETFs)")}</span></label>
          ${d.grades ? `<label class="check"><span><input type="checkbox" id="qok" ${state.ok ? "checked" : ""}> ${L("“Buy” only (quick-trade score 70 or more)", "Only \"Buy\" (quick-trade score 70 or more)")}</span></label>` : ""}
        </div>
        ${d.grades ? (() => { const c = d.grades.counts || {}, n = `<b>${(c.Buy || 0).toLocaleString()}</b> Buy, ${(c.Watch || 0).toLocaleString()} Watch, ${(c.Avoid || 0).toLocaleString()} Avoid`;
          return L.p(`<b>Quick-trade score</b> (1 day to 1 week, 0–100, higher is better; long positions only). The label is set only by the score: <b>Buy 70–100</b>, Watch 50–69, Avoid 0–49. Today: ${n}.
              ${!c.Buy ? "None reaches 70 today: a score is capped at 69 unless there is at least 80% confidence that both expected values after costs are positive and that the trade outperforms the average stock, the reward-to-risk is at least 1.5 : 1 after costs, no results are due within the week and a person has verified the news. No candidate is forced." : "A Buy is a probabilistic bet, not a guarantee: trades meeting every condition still often hit the stop."}
              Each stock's page shows the five part scores, the trade levels, the historical probabilities and the conditions still missing.`,
            `<b>Quick-trade score</b> (for buying now and selling within a week; out of 100, higher is better; only for buying, not for betting on falls). The label comes only from the score: <b>Buy 70–100</b>, Watch 50–69, Avoid 0–49. Today: ${n}.
              ${!c.Buy ? "None reaches 70 today. A score is held at 69 unless we are at least 80% sure that the trade makes money on average after costs (measured in two ways) and does better than an average share, the possible gain is at least 1.5 times the possible loss, no results come out within the week, and a person has checked the news. We don't force a pick when nothing is good enough." : "A Buy is still a bet, not a promise: even trades that pass every check often end at the stop."}
              Each share's page shows its five part scores, the prices to buy and sell at, how such trades ended in the past, and what would need to change.`, "small"); })() : ""}
        ${L.p(`<b>${positive.toLocaleString()}</b> of ${total.toLocaleString()} securities have a positive expected return after costs over “${esc2(label)}”.${state.li ? ' <span class="neg">Leveraged and inverse ETFs move 2–3× as much and reset daily: designed for single-day trades, with losses compounding quickly.</span>' : ""}`,
          `<b>${positive.toLocaleString()}</b> of ${total.toLocaleString()} are expected to make a gain on average after costs over "${esc2(label)}".${state.li ? ' <span class="neg">Leveraged and inverse ETFs move 2–3× as much and start again every day: they are made for trades of a single day, and losses add up fast.</span>' : ""}`, "small")}
        ${bumpy}
        ${noScore ? L.p("Quick-trade scores not yet available tonight; sorted by expected return after costs.", "No quick-trade scores yet tonight, so this list is in order of the average result after costs.", "small") : ""}
        ${Object.values(LIVEQ).some(Boolean) ? L.p(`<b>Now</b>: latest live quote (refreshed every 5 minutes in regular trading hours and every 10 in US pre-market and after-hours trading, delayed${state.m !== "US" ? "; Hong Kong by at least 15 minutes" : ""}; the page refreshes itself). The quick-trade score uses official closing prices and is recalculated by the full update after each close (16:40 HKT, 16:25 New York time).`,
          `<b>Now</b> is the latest price from the live feed (refreshed every 5 minutes during trading hours, and every 10 before the US market opens and after it closes, a little late${state.m !== "US" ? "; Hong Kong by at least 15 minutes" : ""}; this page updates by itself). The quick-trade score uses closing prices, and is worked out again after each day's close (16:40 HKT, 16:25 New York time).`, "small muted") : ""}
        <div style="overflow:auto"><table class="qtable">
          <thead><tr><th class="num">#</th>${th("", "Security", "Name")}${d.grades ? th("num", "Quick-trade score", "Quick-trade score", "Quick-trade score for a 1-day to 1-week holding period (0-100) and its label, set only by the score: Buy 70-100, Watch 50-69, Avoid 0-49. Point at a score for its main reason.", "How good it looks to buy now and sell within a week (0-100, higher is better). The label comes only from the score: Buy 70-100, Watch 50-69, Avoid 0-49. Point at a score for its main reason.") : ""}<th class="opt">Market</th><th class="num opt">Price</th><th class="num opt">Now</th>${th("opt", "Long-term rating", "Rating for a year or more", "The site's long-horizon rating (months to years), a different question from a short-term trade.", "The site's rating for keeping it months to years. That is a different question from a quick trade.")}
            ${th("num", "Expected net return", "Average result after costs")}${th("num opt", "Per 10,000", "On 10,000")}${th("num", "P(gain), net", "Chance of a gain")}
            ${th("num", "Volatility (±1σ)", "Typical move (±)")}${th("num opt", "Signal-to-noise", "Gain vs random swings")}${th("num", "95% VaR", "Bad case: 1-in-20 loss")}${th("num opt", "Round-trip cost", "Cost to buy and sell")}</tr></thead>
          <tbody>${rows.slice(0, state.n).map((r, i) => {
            const [e, g, s, v, res] = r.h[H], qm = L.split(r.qm || "");
            return `<tr class="click" data-id="${S.esc(r.id)}"><td class="num muted">${i + 1}</td>
              <td><b>${S.esc(r.s)}</b>${tag(r)} <span class="muted">${S.esc(r.n)}</span>${res ? ` <span${L.attr("title", "Results expected within this period: event risk", "Results are expected in this period: extra risk")}>📅</span>` : ""}</td>
              ${d.grades ? `<td class="num qg"${qm[0] ? L.attr("title", qm[0], qm[1]) : ""}>${r.qg == null ? '<span class="muted">–</span>' : `<b>${r.qg}</b> <span class="tag${r.qv === "Avoid" ? " warn" : r.qv === "Buy" ? " good" : ""}">${S.esc((r.qv || "").toLowerCase())}</span>`}</td>` : ""}
              <td class="opt">${S.esc(r.m)}</td><td class="num opt">${qp(r, r.p)}</td><td class="num opt">${livecell(r)}</td><td class="opt">${S.badge(S.growthOn() && r.rt2 ? r.rt2 : r.rt)}</td>
              <td class="num ${S.cls(e)}"><b>${S.pct(e, 2, true)}</b></td><td class="num opt ${S.cls(e)}" title="${S.esc(r.c)}">${e > 0 ? "+" : ""}${S.num(10000 * e, 2)}</td>
              <td class="num">${S.pct(g, 0)}</td><td class="num">±${S.pct(s, 1)}</td><td class="num opt">${edge(e, s)}</td>
              <td class="num neg">${S.pct(v, 1)}</td><td class="num opt">${S.pct(r.rc, 2)}</td></tr>`;
          }).join("") || `<tr><td colspan="14" class="muted">${state.ok ? L("No security scores 70 or more on the quick-trade score today.", "Nothing scores 70 or more on the quick-trade score today.") : L("No security matches these filters.", "Nothing matches these choices.")}</td></tr>`}</tbody>
        </table></div>
        ${rows.length > state.n ? `<p><button id="qmore" class="more">${L(`Show ${Math.min(50, rows.length - state.n)} more (${(rows.length - state.n).toLocaleString()} remaining)`, `Show ${Math.min(50, rows.length - state.n)} more (${(rows.length - state.n).toLocaleString()} left)`)}</button></p>` : ""}
        <p class="small muted phone-only">${L("Some columns are hidden on small screens; rotate the device or use a larger screen.", "On a phone some columns are hidden; turn the phone sideways or use a computer to see them all.")}</p>
        <details class="small"><summary><b>${L("Column definitions", "What the columns mean")}</b></summary><ul>
          ${L.li("<b>Now:</b> the latest delayed live quote, when more recent than the last close.", "<b>Now</b> is the latest price from the live feed (a little late), when there is one newer than the last closing price.")}
          ${L.li("<b>Expected net return:</b> the mean return from buying now and closing at the end of the period, net of spread and fees (and Hong Kong stamp duty on shares). <b>Per 10,000</b> is the same in cash terms, in the security's currency: USD for US, HKD for Hong Kong.", "<b>Average result after costs:</b> what buying now and selling at the end of the period makes on average, after the gap between buying and selling prices and the fees (and Hong Kong stamp duty on shares). <b>On 10,000</b> is the same in money, in the share's own currency: USD for US, HKD for Hong Kong.")}
          ${L.li("<b>P(gain), net:</b> the probability that the position ends with a positive return after costs. It can be below 50% even when the mean return is positive: a small majority of such trades end slightly negative, while a few larger gains raise the mean.", "<b>Chance of a gain:</b> how often that trade ends with more money than it started, after costs. It can be under 50% even when the average result is a gain: slightly more than half of such trades end a little down, and a few bigger gains pull the average up.")}
          ${L.li("<b>Volatility (±1σ):</b> one standard deviation of the return over the period.", "<b>Typical move:</b> how far the price usually swings up or down over the period.")}
          ${L.li("<b>Signal-to-noise:</b> the expected gain divided by one standard deviation. “1/40” means the random swing is about 40 times the expected gain.", "<b>Gain vs random swings:</b> the average gain as a share of the typical move. \"1/40\" means the random swing is about 40 times bigger than the average gain.")}
          ${L.li("<b>95% VaR:</b> the loss exceeded in about 1 trade out of 20 over the period.", "<b>Bad case, 1-in-20 loss:</b> about 1 trade in 20 loses this much or more.")}
          ${L.li("<b>Quick-trade score:</b> 0–100 for buying now and closing within a week (at a stop, at a target, or after 5 trading days), higher is better: liquidity 15%, volatility 15%, trend and momentum 20%, news and events 15%, reward for the risk 35%. Probabilities are empirical, from about 5 years of past weeks in the same state. Labels are set only by the score (Buy 70–100, Watch 50–69, Avoid 0–49), so a higher score never has a worse label. Trend and momentum averages the chart state's record with the nightly short-term model's forecast (both as an edge over the average stock) where that model has been validated after costs; elsewhere the chart record alone. Point at a score for its main reason.",
            "<b>Quick-trade score:</b> out of 100 for buying now and selling within a week (when it hits a stop, a target, or after 5 trading days). Higher is better. It is made of five parts: how easily it trades 15%, how much it moves 15%, which way it is heading 20%, news and events 15%, and the reward for the risk 35%. The chances come from what really happened in about 5 years of past weeks that started the same way. The label comes only from the score (Buy 70–100, Watch 50–69, Avoid 0–49), so a higher score never has a worse label. The \"heading\" part mixes the chart's own record with the nightly short-term model's forecast (both as a lead over an average share) where that model has proven itself after costs; elsewhere it is the chart record alone. Point at a score for its main reason.")}
          ${L.li("<b>Round-trip cost:</b> the estimated bid-ask spread plus fees for one purchase and sale. 📅 = results expected within the period.", "<b>Cost to buy and sell:</b> the estimated gap between buying and selling prices plus fees, for buying and later selling once. 📅 = the company is expected to report results during the period.")}
        </ul></details>
        <p class="muted small">${L("Not investment advice. The ranking changes every night. Historical accuracy by holding period:", "This is not advice on what to buy. The ranking changes every night. How accurate each holding time has been:")} <a href="#/track">Track record</a>.</p>
      </div>`;
    app.querySelectorAll("[data-h]").forEach((b) => b.onclick = () => { state.h = b.dataset.h; state.n = 50; render(app, d); });
    app.querySelectorAll("[data-m]").forEach((b) => b.onclick = () => { state.m = b.dataset.m; state.n = 50; render(app, d); });
    app.querySelectorAll("[data-t]").forEach((b) => b.onclick = () => { state.t = b.dataset.t; state.n = 50; render(app, d); });
    document.getElementById("qsort").onchange = (ev) => { state.sort = ev.target.value; render(app, d); };
    const qok = document.getElementById("qok");
    if (qok) qok.onchange = (ev) => { state.ok = ev.target.checked; state.n = 50; render(app, d); };
    document.getElementById("qpos").onchange = (ev) => { state.pos = ev.target.checked; state.n = 50; render(app, d); };
    document.getElementById("qli").onchange = (ev) => { state.li = ev.target.checked; state.n = 50; render(app, d); };
    const more = document.getElementById("qmore");
    if (more) more.onclick = () => { state.n += 50; render(app, d); };
    app.querySelectorAll("tr[data-id]").forEach((tr) => tr.onclick = () => { location.hash = "#/stock/" + encodeURIComponent(tr.dataset.id); });
    fillUpdates();
  }
  function esc2(s) { return window.SITE.esc(s); }

  // how often each part of the page changes, with the latest and next times (the reader's own time added)
  async function fillUpdates() {
    const el = document.getElementById("q-updates"), LV = window.LIVE;
    if (!el || !LV) return;
    const st = await LV.status(), ms = (st && st.markets) || {}, qd = (DATA && DATA.quick) || {};
    const last = (m) => {
      const u = ms[m] && ms[m].updated;
      if (!u) return "–";
      const t = new Date(u).getTime(), ago = Math.max(0, Math.round((Date.now() - t) / 60000));
      return esc2(LV.clock(t / 1000, m)) + (ago < 90 ? ` (${ago < 1 ? "just now" : ago + " min ago"})` : "");
    };
    const day = (m) => (qd[m] && qd[m].day ? new Date(qd[m].day + "T12:00:00Z").toLocaleDateString("en-GB", { weekday: "short", day: "numeric", month: "short", timeZone: "UTC" }) : "–");
    if (!document.body.contains(el)) return;
    const hk = esc2(LV.whenText("HK", LV.nextUpdate("HK"))), us = esc2(LV.whenText("US", LV.nextUpdate("US")));
    el.innerHTML = `<b>${L("Update schedule", "When this page updates")}</b><ul style="margin:6px 0 0">
      ${L.li(`<b>Live quotes</b> (“Now” and today's bars on stock charts): every <b>5 minutes</b> in regular trading, every <b>10</b> in US pre-market (04:00-09:30 New York time) and after-hours (16:00-20:00) trading; delayed, Hong Kong by at least 15 minutes. The page polls for new quotes about every 90 seconds. Latest: Hong Kong ${last("HK")}; US ${last("US")}.`,
        `<b>Prices in "Now"</b> (and today's bars in the charts on each share's page): every <b>5 minutes</b> while a market trades, every <b>10</b> before the US opening (04:00-09:30 New York time) and after its close (16:00-20:00); a little late, and Hong Kong by at least 15 minutes. This page checks for new prices about every 90 seconds by itself. Latest: Hong Kong ${last("HK")}; US ${last("US")}.`)}
      ${L.li(`<b>Quick-trade score, expected return, probability of a gain and volatility</b>: <b>once per trading day</b> per market, from closing prices, by the full update that starts after the close and completes about an hour later (company data such as new results follow about an hour after that). Next: Hong Kong ${hk}; US ${us}. Current data: closes of ${esc2(day("HK"))} (Hong Kong) and ${esc2(day("US"))} (US).`,
        `<b>Quick-trade score, average result, chance of a gain and typical move</b>: <b>once a trading day</b> for each market, from that day's closing prices, by the full update that starts after the close and is ready about an hour later (company news such as new results follow about an hour after that). Next: Hong Kong ${hk}; US ${us}. Now from the closing prices of ${esc2(day("HK"))} (Hong Kong) and ${esc2(day("US"))} (US).`)}</ul>`;
  }

  async function page(app) {
    const d = await load();
    if (!d || !Array.isArray(d.rows) || !d.rows.length) {
      app.innerHTML = `<div class="card"><h2>Quick trades</h2><p class="muted">${L("The quick-trade ranking becomes available after the next nightly update.", "The quick-trade ranking appears after the next nightly update.")}</p></div>`;
      return;
    }
    render(app, d);
    if (window.LIVE) {   // the latest delayed prices, when the live feed has them, kept up to date while the page is open
      const fill = async (fresh) => {
        const got = await Promise.all(["US", "HK"].map((m) => window.LIVE.quotes(m, fresh)));
        LIVEQ = { US: got[0], HK: got[1] };
        if (got.some(Boolean) && document.querySelector(".qtable")) {
          const y = window.scrollY;
          render(app, d);
          window.scrollTo(0, y);
        }
      };
      if (quickWatch) quickWatch();
      quickWatch = window.LIVE.watch(() => { if (document.querySelector(".qtable")) fill(true); else { quickWatch(); quickWatch = null; } });
      fill(false);
    }
  }

  window.QUICK = { page, backtestTable, liveTable };
})();
