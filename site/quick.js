/* Quick trades, in two views:
   - the ranking: every stock and ETF by its quick-trade score (site/quickgrade.js): price, what is happening now and how low it
     is, target range, chance of reaching it before the stop, stop-loss, reward-to-risk, average result, score and label. While a
     market trades the scores are worked out again every 5 minutes; site/livescore.js picks the current one and shows its age;
   - "1-day to 1-week outlook": a ranking from each security's short-term numbers (the same numbers as the Short-term
     outlook table on its own page). Honest by design: it shows how often the expected gain is smaller than the trading
     cost, and how close to a coin flip short-term direction was in the site's own tests. */
(function () {
  "use strict";
  const L = window.L;        // both wordings of every text (site/lang.js)
  const LS = window.LIVESCORE;   // which score is the current one, its age, today's history
  let DATA = null, LIVEQ = {}, quickWatch = null, standTimer = null;
  const state = { view: "score", h: "1", m: "ALL", t: "ALL", li: false, pos: false, ok: false, sort: "grade", n: 50, lab: "ALL", day: "ALL", ssort: "score", lev: true, sn: 50, filters: false, both: false, risky: false, rec: {}, who: {}, open: new Set() };
  const HLABEL = { "1": "next day", "3": "3 days", "5": "1 week" };
  const HPRO = { "1": "1 day", "3": "3 days", "5": "1 week" };
  const SORTS = {      // [Pro, Plain], order
    grade: [["Quick-trade score (high to low)", "Quick-trade score (best first)"], (r) => (r.qg == null ? -1 : r.qg + (r.qr || 0) / 1000 + (r.qe == null ? -9 : r.qe) / 1e5)],   // score, then the sum before a cap, then the average result
    exp: [["Expected return after costs (high to low)", "Best average result after costs"], (r, H) => r.h[H][0]],
    ratio: [["Risk-adjusted return (expected return ÷ volatility)", "Best for the risk (average result ÷ typical move)"], (r, H) => r.h[H][0] / r.h[H][2]],
    gain: [["Probability of a positive net return (high to low)", "Highest chance of a gain after costs"], (r, H) => (r.h[H][1] == null ? -1 : r.h[H][1])],
    cost: [["Round-trip cost (low to high)", "Cheapest to buy and sell"], (r) => -(r.rc == null ? 1 : r.rc)],
    calm: [["Volatility (low to high)", "Calmest (smallest typical move)"], (r, H) => -r.h[H][2]],
  };
  // a price that nobody trades doesn't move: that is no calm share. Such names stand after all others where the typical move decides the order
  const thin = (r) => { const u = r.g3 && r.g3.f ? r.g3.f.usd : null; return window.SITE.isNum(u) && u < window.QUICKGRADE.MIN_TURNOVER_USD; };
  const byMove = (sort) => sort === "calm" || sort === "ratio";
  const order = (rows, sort, H) => rows.sort((a, b) => (byMove(sort) ? thin(a) - thin(b) : 0) || SORTS[sort][1](b, H) - SORTS[sort][1](a, H));

  async function load() {
    if (DATA) return DATA;
    const next = window.NEXTCLOSE; if (next) next.load(["US", "HK"]).catch(() => {});
    const scores = LS.load(["US", "HK"]); scores.catch(() => {});                        // both files at the same time, not one after the other
    const E = window.EARLY || {}, early = E["data/quick.json"]; delete E["data/quick.json"];
    try { const r = await (early || fetch("data/quick.json", { cache: "no-cache" })); DATA = r.ok ? await r.json() : null; } catch (e) { DATA = null; }
    // the quick-trade score of each security: the current one, live or from the last close
    if (DATA && Array.isArray(DATA.rows)) {
      try {
        const G = await scores;
        if (G && G.rows) {
          // a security without a short-term forecast still has a quick-trade score: take its name and price from the index
          const have = new Set(DATA.rows.map((x) => x.id));
          if (Object.keys(G.rows).some((id) => !have.has(id))) {
            const ix = await fetch("data/index.json", { cache: "no-cache" });
            for (const x of ix.ok ? await ix.json() : []) if (G.rows[x.id] && !have.has(x.id)) DATA.rows.push({ ...x, h: {}, st: 99 });
          }
          apply(DATA);
        }
      } catch (e) { /* the ranking works without it */ }
    }
    return DATA;
  }

  // the current score of every security onto its row; again whenever the live scores change
  function apply(d) {
    const G = LS.closing();
    if (!G || !G.rows) return;
    d.grades = G;
    for (const x of d.rows) { const g = LS.row(x.id); x.qg = g ? g.g : null; x.qr = g ? g.raw : null; x.qe = g ? (g.ev || {}).net : null; x.qv = g ? g.v : null; x.g3 = g && G.version >= 4 ? g : null; }
  }

  // The score and the rating for keeping it about a year (the reader's value method), as a quiet line under the name: only
  // extra information, the score of this page is the quick-trade score. The number comes from the closing file (year).
  function yearLine(r) {
    const S = window.SITE, g = S.growthOn() && r.rt2, y = ((DATA && DATA.grades && DATA.grades.year) || {})[r.id], v = y ? y[g ? 1 : 0] : g ? r.sc2 : r.sc, w = g ? r.rt2 : r.rt;
    if (!w && !S.isNum(v)) return "";
    return `<div class="small muted s-yr"${L.attr("title", "1-year score (0-100) and rating, for a holding period of about 1 year. For information only: it changes neither the quick-trade score nor the order of this list.", "This site's score (0-100) for keeping it about a year. Only extra information: it changes neither the quick-trade score nor the order of this list.")}>${L("1 year:", "1 year:")} ${S.isNum(v) ? Math.round(v) + " " : ""}${S.esc(w || "")}</div>`;
  }
  const YEAR_NOTE = () => L.p("The main number on this page is the <b>quick-trade score</b>. The small gray “1 year” line is the 1-year score and rating, for information only: it does not affect the quick-trade score or the order.",
    "The big number is the <b>quick-trade score</b>, the main one on this page. The small gray “1 year” line is our score for keeping it about a year. It is only extra information: it doesn't change the quick-trade score or the order.", "small muted");

  // ------------------------------------------------------------------ the short-term model (Eq 90): how reliable, in words
  // Two records, kept apart: the backtest (years the models had not seen, many weeks) and the live record (scores
  // archived each night, checked against what happened next). Win rates from fewer than 20 results are not shown.
  const pp = (x, d = 2) => window.METRICS.pct(x, d, true);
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
        <th class="num">${L("95% confidence interval, net", "Likely true value, after costs (95% sure)")}</th><th class="num">${L("Hit rate, net", "How often it beat the average, after costs")}</th><th class="num">${L("Maximum drawdown, net", "Biggest fall from a peak, after costs")}</th><th class="num"${L.attr("title", "Annualized information ratio: mean excess return over the average security divided by its volatility, scaled to a year", "Average extra gain compared with the average share, divided by how much it varies, scaled to a year")}>${L("Annualized information ratio, net", "Extra gain for its ups and downs, a year (information ratio), after costs")}</th></tr></thead>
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
        `<b>Live record</b> (real days as they happened, since ${S.esc(first || "–")}): each night's 10% favorites, compared with the average share over the next days.`, "small")}
      <div style="overflow:auto"><table class="small qtrack"><thead><tr><th>${L("Horizon", "Holding time")}</th><th class="num">${L("Days (n)", "Number of days")}</th><th class="num">${L("Mean excess return, gross", "Average result vs the average share, before costs")}</th><th class="num">${L("Net of costs", "After costs")}</th>
        <th class="num">${L("Hit rate, net", "How often it beat the average, after costs")}</th><th class="num">${L("Maximum drawdown, net", "Biggest fall from a peak, after costs")}</th><th class="num"${L.attr("title", "Annualized information ratio of the excess return over the average security", "Average extra gain compared with the average share, divided by how much it varies, scaled to a year")}>${L("Annualized information ratio, net", "Extra gain for its ups and downs, a year (information ratio), after costs")}</th></tr></thead>
        <tbody>${rows}</tbody></table></div>
      ${anyFew ? L.p(`* Fewer than ${M.MIN_N} observations: insufficient for inference, so hit rates are suppressed and averages are volatile from day to day.`, `* Fewer than ${M.MIN_N} results: too few to judge. So we show no win rates, and the averages can swing a lot from day to day.`, "small muted") : ""}`;
  }
  function reliability(q, name) {
    if (!q) return "";
    if (q.status !== "ok") return `<li><b>${name}:</b> ${L("no short-horizon signal passed its out-of-sample test, so the model provides no rank tonight.", "no short-term clue passed its test on years it had not seen, so the model gives no rank tonight.")}</li>`;
    const used = ["1", "3", "5"].filter((h) => (q.weights || {})[h] > 0);
    const ev = window.QUICKGRADE && window.QUICKGRADE.modelEvidence ? window.QUICKGRADE.modelEvidence(q) : null;
    const conf = (p) => (p < 0.005 ? "under 1" : p > 0.995 ? "over 99" : String(Math.round(100 * p)));
    const cf = ev && window.SITE.isNum(ev.confidence) ? conf(ev.confidence) + "%" : null;
    const verdict = cf ? (ev.ok ? L(` <b>Passed its own test</b> (${cf} confidence that its top 10% outperformed the average after costs).`, ` <b>It passed its own test</b>: we are ${cf} sure that its top 10% did better than the average share after costs.`)
      : L(` <b>Did not pass its own test</b>: out of sample, its top 10% did not clearly outperform the average after costs (${cf} confidence; 80% required).`, ` <b>It did not pass its own test</b>: on years it had not seen, its top 10% wasn't clearly better than the average share after costs (we are ${cf} sure; 80% is needed).`)) : "";
    return `<li><b>${name}:</b> ${L(`based on the ${used.map((h) => HPRO[h]).join(", ")} model${used.length > 1 ? "s" : ""}.`, `built from the ${used.map((h) => HLABEL[h]).join(", ")} model${used.length > 1 ? "s" : ""}.`)}${verdict}
      <div class="track-box">${backtestTable(q)}</div><div class="track-box live">${liveTable(q)}</div></li>`;
  }
  // a price with the decimals of the stock's price step (site/metrics.js)
  const qp = (r, v) => (window.METRICS && window.SITE.isNum(v) ? (r.c ? r.c + " " : "") + window.METRICS.listPrice(r, v) : window.SITE.money(v, r.c));
  function livecell(r) {
    const S = window.SITE, lq = LIVEQ[r.m], q = lq && lq.q[r.id], day = ((DATA.quick || {})[r.m] || {}).day;
    // newer than the closes the quick-trade score used: a later day, or the same day's after hours
    if (!q || (day && (q.date < day || (q.date === day && q.session !== "post")))) return '<span class="muted">–</span>';
    const ch = q.session === "post" && q.date === day ? (r.p > 0 ? q.price / r.p - 1 : q.extChange) : (b => (b > 0 ? q.price / b - 1 : null))(window.PAGECORE.dayBefore(q, r.p, r.pd || day, r.m || state.m));   // after hours: since the official close
    const pre = q.session === "pre", post = q.session === "post", td = post && q.date === day;
    const lab = pre ? ["Pre-market", "Price before today's opening"] : post ? ["After hours", "Price after closing"] : ["Live", "Latest price"];
    return `<span${L.attr("title", `${lab[0]} quote at ${q.at}, delayed; change vs ${td ? "today's official close" : "the last close"}`, `${lab[1]}, from ${q.at} (a little late); the change is since ${td ? "today's closing price" : "the last closing price"}`)}>${qp(r, q.price)}<br><span class="${S.cls(ch)}">${S.pct(ch, 1, true)}</span>${q.session !== "regular" ? ` <span class="tag">${pre ? L("pre", "before opening") : L("AH", "after closing")}</span>` : ""}</span>`;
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
    order(rows, noScore ? "exp" : state.sort, H);
    const nThin = byMove(state.sort) ? rows.filter(thin).length : 0, few = `US$${window.QUICKGRADE.MIN_TURNOVER_USD.toLocaleString("en-US")}`;
    // ranking by the average result favors the bumpiest stocks: say so when it happens
    const med = (xs) => { const v = xs.filter(S.isNum).sort((a, b) => a - b); return v.length ? v[Math.floor(v.length / 2)] : NaN; };
    const topSig = med(rows.slice(0, 20).map((r) => r.h[H][2])), allSig = med(d.rows.filter((r) => r.h[H] && (state.li || !r.li)).map((r) => r.h[H][2]));
    const bm = [S.pct(topSig, 1), (topSig / allSig).toFixed(1), S.pct(allSig, 1)];
    const bumpy = state.sort === "exp" && rows.length >= 20 && topSig > 1.5 * allSig
      ? L.p(`<b>Note:</b> the top of this list is dominated by high-volatility securities. The top 20 have a typical volatility of ±${bm[0]} over this horizon, ${bm[1]}× that of the median security (±${bm[2]}). Higher volatility raises the mean return but also the size of losses and the uncertainty. To weigh both, sort by risk-adjusted return.`,
          `<b>Note:</b> the top of this list is mostly very bumpy shares. The top 20 typically move about ±${bm[0]} over this period, ${bm[1]}× as much as the usual share (±${bm[2]}). Bigger swings lift the average result, but they also make the losses bigger and the result less certain. To weigh both, sort by "Best for the risk".`, "small") : "";
    const tab = (attr, v, txt, on) => `<button type="button" data-${attr}="${v}" aria-pressed="${!!on}" class="${on ? "on" : ""}">${txt}</button>`;
    const lvTag = (r) => (S.isNum(r.lv) ? (r.lv > 0 ? r.lv + "× daily" : "−" + Math.abs(r.lv) + "× daily") : "leveraged");
    const tag = (r) => (r.t === "ETF" ? ' <span class="tag">ETF</span>' : "") +
      (r.li ? ` <span class="tag warn"${L.attr("title", "Leveraged or inverse fund (daily reset)", "A fund that multiplies or reverses the index's moves and starts again every day")}>${lvTag(r)}</span>` : "") +
      (r.cc ? ` <span class="tag warn"${L.attr("title", "Covered-call fund: sells call options for income, capping most of the upside", "A fund that earns income by giving away most of a big rise")}>covered call</span>` : "") +
      (thin(r) ? ` <span class="tag warn"${L.attr("title", `Typical daily turnover below ${few}: a price without trades looks calmer than it is`, `On a typical day less than ${few} changes hands. A price that nobody trades looks calmer than it is`)}>${L("illiquid", "hardly traded")}</span>` : "");
    const edge = (e, s) => e > 0 ? `1/${Math.max(1, Math.round(s / e)).toLocaleString()}` : "–";
    const th = (cl, pro, plain, tp, tn) => `<th class="${cl}"${tp ? L.attr("title", tp, tn) : ""}>${L(pro, plain)}</th>`;
    app.innerHTML = `
      ${L.p("Return distribution for buying now and closing after 1, 3 or 5 trading days. Close to random: a 50% chance is a coin flip, and costs are certain.", "What usually happens if you buy now and sell after a day, 3 days or a week. It is close to a coin flip (a 50% chance), and the trading costs are certain.", "lead")}
      ${viewTabs()}
      <div class="card">
        <div class="tabs" role="group" aria-label="Holding time">${tab("h", "1", "Next trading day", H === "1")}${tab("h", "3", "3 trading days", H === "3")}${tab("h", "5", "1 week", H === "5")}</div>
        <div class="controls">
          <label>${L("Sort by", "Order by")}<select id="qsort">${Object.entries(SORTS).map(([k, v]) => L.opt(k, v[0][0], v[0][1], k === state.sort)).join("")}</select></label>
        </div>
        <details class="filters"${state.filters ? " open" : ""}><summary>${L("Filters", "More choices")}</summary>
        <div class="tabs" role="group" aria-label="Market">${tab("m", "ALL", "All markets", state.m === "ALL")}${tab("m", "US", "United States", state.m === "US")}${tab("m", "HK", "Hong Kong", state.m === "HK")}</div>
        <div class="tabs" role="group" aria-label="Stocks or ETFs">${tab("t", "ALL", "Stocks and ETFs", state.t === "ALL")}${tab("t", "S", "Stocks", state.t === "S")}${tab("t", "ETF", "ETFs", state.t === "ETF")}</div>
        <div class="controls">
          <label class="check"><span><input type="checkbox" id="qpos" ${state.pos ? "checked" : ""}> ${L("Positive expected return after costs only", "Only show those with an average gain after costs")}</span></label>
          <label class="check"><span><input type="checkbox" id="qli" ${state.li ? "checked" : ""}> ${L("Include leveraged and inverse ETFs", "Also show funds that borrow or bet on falls (leveraged and inverse ETFs)")}</span></label>
          ${d.grades ? `<label class="check"><span><input type="checkbox" id="qok" ${state.ok ? "checked" : ""}> ${L("“Buy” only (at most 6 a day)", "Only \"Buy\" (at most 6 a day)")}</span></label>` : ""}
        </div></details>
        ${L.p(`<b>${positive.toLocaleString()}</b> of ${total.toLocaleString()} securities have a positive expected return after costs over “${esc2(label)}”.${state.li ? ' <span class="neg">Leveraged and inverse ETFs move 2–3× as much and reset daily: designed for single-day trades, with losses compounding quickly.</span>' : ""}`,
          `<b>${positive.toLocaleString()}</b> of ${total.toLocaleString()} are expected to make a gain on average after costs over "${esc2(label)}".${state.li ? ' <span class="neg">Leveraged and inverse ETFs move 2–3× as much and start again every day: they are made for trades of a single day, and losses add up fast.</span>' : ""}`, "small")}
        ${bumpy}
        ${nThin ? L.p(`${nThin} illiquid ${nThin === 1 ? "security is" : "securities are"} listed last (typical daily turnover below ${few}): without trades a price shows no volatility.`, `${nThin} hardly traded ${nThin === 1 ? "name stands" : "names stand"} at the end of this list (less than ${few} changes hands on a typical day). Their price only looks calm because nobody trades.`, "small") : ""}
        ${noScore ? window.PAGECORE.gone("Quick-trade scores", "Quick-trade scores", ["The list is sorted by expected return after costs instead.", "Until then this list is in order of the average result after costs."]) : ""}
        ${d.grades ? YEAR_NOTE() : ""}
        <div style="overflow:auto"><table class="qtable slist">
          <thead><tr><th class="num">#</th>${th("", "Security", "Name")}${d.grades ? th("num", "Quick-trade score", "Quick-trade score", "Quick-trade score (0-100): entry timing, relative strength, odds after costs, news and downside protection for a trade of up to 5 trading days. The label is set only by the score: Buy 65-100, Watch 60-64, Avoid 0-59. Buy must be earned in our test, and so far only US stocks have (not funds, not Hong Kong). There are at most 6 a day: the names with enough points that rose most over 12 months; the others stop at 64. Where past trades with 60 to 64 points made no money after costs, the table “Past results” says so.", "Is now a good moment to buy it for up to a week (5 trading days)? 0-100, higher is better. The label comes only from the score: Buy 65-100, Watch 60-64, Avoid 0-59. Buy must be earned in our test, and so far only US stocks have (not funds, not Hong Kong). There are at most 6 a day: the names with enough points that rose most over 12 months; the others stop at 64. Where past trades with 60 to 64 points made no money after costs, the table “Past results” says so.") : ""}<th class="opt">Market</th><th class="num">Price</th><th class="num">Now</th>
            ${th("num", "Expected net return", "Average result after costs")}${th("num", "Per 10,000", "On 10,000")}${th("num", "P(gain), net", "Chance of a gain")}
            ${th("num", "Volatility (±1σ)", "Typical move (±)")}${th("num", "Signal-to-noise", "Gain vs random swings")}${th("num", "95% VaR", "Bad case: 1-in-20 loss")}${th("num", "Round-trip cost", "Cost to buy and sell")}<th class="s-mo"><span class="sr-t">More</span></th></tr></thead>
          <tbody>${rows.slice(0, state.n).map((r, i) => {
            const [e, g, s, v, res] = r.h[H];
            return `<tr class="click${state.open.has(r.id) ? " open" : ""}" data-id="${S.esc(r.id)}"><td class="num muted s-n">${i + 1}</td>
              <td class="sn"><a href="#/stock/${encodeURIComponent(r.id)}/trade"><b>${S.esc(r.s)}</b></a>${tag(r)}<div class="muted small">${S.esc(r.n)}</div>${yearLine(r)}${res ? ` <span${L.attr("title", "Results expected within this period: event risk", "Results are expected in this period: extra risk")}>📅</span>` : ""}</td>
              ${d.grades ? `<td class="num sg qg">${r.qg == null ? '<span class="muted">–</span>' : `<b>${r.qg}</b> <span class="tag${r.qv === "Avoid" ? " warn" : r.qv === "Buy" ? " good" : ""}">${S.esc((r.qv || "").toLowerCase())}</span>`}</td>` : ""}
              <td class="s-x">${ml("Market", "Market")}${S.esc(r.m)}</td><td class="num s-x">${ml("Last price", "Last closing price")}${qp(r, r.p)}</td><td class="num s-x">${ml("Now", "Now")}${livecell(r)}</td>
              <td class="num s-px">${ml("Net return", "Average result")}<b class="${S.cls(e)}">${S.pct(e, 2, true)}</b></td><td class="num s-x" title="${S.esc(r.c)}">${ml("Per 10,000", "On 10,000")}${e > 0 ? "+" : ""}${S.num(10000 * e, 2)}</td>
              <td class="num s-tg">${ml("P(gain), net", "Chance of a gain")}${S.pct(g, 0)}</td><td class="num s-st">${ml("Volatility (±1σ)", "Typical move")}±${S.pct(s, 1)}</td><td class="num s-x">${ml("Signal-to-noise", "Gain vs random swings")}${edge(e, s)}</td>
              <td class="num s-x">${ml("95% VaR", "Bad case: 1-in-20 loss")}<span class="neg">${S.pct(v, 1)}</span></td><td class="num s-x">${ml("Round-trip cost", "Cost to buy and sell")}${S.pct(r.rc, 2)}</td>${moreCell(r)}</tr>`;
          }).join("") || `<tr><td colspan="14" class="muted">${state.ok ? L("No security is a quick-trade Buy today.", "Nothing is a quick-trade Buy today.") : L("No security matches these filters.", "Nothing matches these choices.")}</td></tr>`}</tbody>
        </table></div>
        ${rows.length > state.n ? `<p><button id="qmore" class="btn">${L(`Show ${Math.min(50, rows.length - state.n)} more (${(rows.length - state.n).toLocaleString()} remaining)`, `Show ${Math.min(50, rows.length - state.n)} more (${(rows.length - state.n).toLocaleString()} left)`)}</button></p>` : ""}
        <details class="small"><summary><b>${L("Column definitions", "What the columns mean")}</b></summary><ul>
          ${L.li("<b>Now:</b> the latest delayed live quote, when more recent than the last close.", "<b>Now</b> is the latest price from the live feed (a little late), when there is one newer than the last closing price.")}
          ${L.li("<b>Expected net return:</b> the mean return from buying now and closing at the end of the period, net of spread and fees (and Hong Kong stamp duty on shares). <b>Per 10,000</b> is the same in cash terms, in the security's currency: USD for US, HKD for Hong Kong.", "<b>Average result after costs:</b> what buying now and selling at the end of the period makes on average, after the gap between buying and selling prices and the fees (and Hong Kong stamp duty on shares). <b>On 10,000</b> is the same in money, in the share's own currency: USD for US, HKD for Hong Kong.")}
          ${L.li("<b>P(gain), net:</b> the probability that the position ends with a positive return after costs. It can be below 50% even when the mean return is positive: a small majority of such trades end slightly negative, while a few larger gains raise the mean.", "<b>Chance of a gain:</b> how often that trade ends with more money than it started, after costs. It can be under 50% even when the average result is a gain: slightly more than half of such trades end a little down, and a few bigger gains pull the average up.")}
          ${L.li("<b>Volatility (±1σ):</b> one standard deviation of the return over the period.", "<b>Typical move:</b> how far the price usually swings up or down over the period.")}
          ${L.li("<b>Signal-to-noise:</b> the expected gain divided by one standard deviation. “1/40” means the random swing is about 40 times the expected gain.", "<b>Gain vs random swings:</b> the average gain as a share of the typical move. \"1/40\" means the random swing is about 40 times bigger than the average gain.")}
          ${L.li("<b>95% VaR:</b> the loss exceeded in about 1 trade out of 20 over the period.", "<b>Bad case, 1-in-20 loss:</b> about 1 trade in 20 loses this much or more.")}
          ${L.li("<b>Quick-trade score:</b> 0–100, higher is better: entry timing, relative strength and trend, odds after costs, news and downside protection. The label is set only by the score (Buy 65–100, Watch 60–64, Avoid 0–59). Buy must be earned in our test, and so far only US stocks have (not funds, not Hong Kong). There are at most 6 a day: the names with enough points that rose most over 12 months; the others stop at 64. Where past trades with 60 to 64 points made no money after costs, the table “Past results” says so. See the first tab.",
            "<b>Quick-trade score:</b> 0–100, higher is better: is now a good moment, is it one of the strong ones, how likely and big a gain is, the news, and how safe it is if things go wrong. The label comes only from the score (Buy 65–100, Watch 60–64, Avoid 0–59). Buy must be earned in our test, and so far only US stocks have (not funds, not Hong Kong). There are at most 6 a day: the names with enough points that rose most over 12 months; the others stop at 64. Where past trades with 60 to 64 points made no money after costs, the table “Past results” says so. See the first tab.")}
          ${L.li("<b>Round-trip cost:</b> the estimated bid-ask spread plus fees for one purchase and sale. 📅 = results expected within the period.", "<b>Cost to buy and sell:</b> the estimated gap between buying and selling prices plus fees, for buying and later selling once. 📅 = the company is expected to report results during the period.")}
        </ul></details>
        <p class="muted small">${L("Not investment advice. The ranking changes every night. Historical accuracy by holding period:", "This is not advice on what to buy. The ranking changes every night. How accurate each holding time has been:")} <a href="#/track">Track record</a>.</p>
      </div>
      <div class="card plain" id="q-how"><h2>${L("Methodology and updates", "How this works")}</h2>
        ${L.p("For every stock and ETF: the distribution of returns from buying now and closing after 1, 3 or 5 trading days, i.e. the <b>expected return net of transaction costs</b>, the <b>probability of a gain</b> and the <b>volatility</b>. The figures are identical to the “Short-term outlook” table on each stock's page. The quick-trade score uses another estimate (the measured average after similar moments and at this time of the year), so its expected value can differ, even in sign.",
          "For every stock and ETF, the site works out what usually happens if you buy now and sell after the next trading day, 3 trading days or a week: the <b>average result after trading costs</b>, the <b>chance of a gain</b> and how much the price <b>typically moves</b>. These are the same numbers as the \"Short-term outlook\" table on each share's page. The quick-trade score works out its average in another way (from what happened after similar moments and at this time of the year), so the two can differ: one can even show a gain and the other a loss.")}
        <div class="notice small" style="margin:10px 0 0">${L("<b>The short-term models behind these numbers</b> are re-estimated every night on last day's, week's and month's returns, abnormal volume, overnight and intraday returns, recent results. Company shares only (ETFs have no model forecast). They are not a rating: the one quick-trade rating is the quick-trade score, which uses the model's rank only as a small adjustment (a fallen stock ranked in the lower half; in Hong Kong, a rank above 90). Test results:",
          "<b>The short-term models behind these numbers</b> learn every night from the last day's, week's and month's moves, unusual trading, moves while the market is closed and open, and recent results. Only for company shares (ETFs have no model forecast). They are not a rating: the one rating for a quick trade is the quick-trade score. It uses the model's rank only for a small adjustment (a fallen share that the model ranks in the lower half; in Hong Kong, a rank above 90). How the models did in their test:")}
          <ul style="margin:6px 0">${reliability((d.quick || {}).US, "United States")}${reliability((d.quick || {}).HK, "Hong Kong")}</ul></div>
        <div class="notice small" style="margin:10px 0 0">${(() => { const yr = esc2(((d.accuracy.US || {})[H] || {}).years || "recent years"); return L(`<b>Important.</b> Over 1 day to 1 week, returns are close to random. Out-of-sample directional accuracy of the short-term model (${yr}):`, `<b>Read this first.</b> Over a day or a week, prices move mostly at random. In tests on ${yr}, which it had not seen, the site's short-term model:`); })()}
          <ul style="margin:6px 0">${accuracyText(d, H)}</ul>
          ${L("50% would be random. Transaction costs, by contrast, are certain. Treat this list as where the odds are least unfavorable, not as recommendations; never use leverage for it, and review each stock's page (leverage check and 1-in-20 loss) before trading.",
            "50% would be the same as flipping a coin. Trading costs, on the other hand, are certain. So treat this list as \"where the odds are least bad\", not as tips, never borrow money for it, and look at each share's page (its leverage check and its 1-in-20 loss) before you trade.")}</div>
        ${Object.values(LIVEQ).some(Boolean) ? L.p(`<b>Now</b>: latest live quote (refreshed every 5 minutes in regular trading hours and every 10 in US pre-market and after-hours trading, delayed${state.m !== "US" ? "; Hong Kong by at least 15 minutes" : ""}; the page refreshes itself). The quick-trade score is recalculated with these prices; the other columns use official closing prices and are recalculated by the full update after each close (16:40 HKT and 16:25 New York time; on half days 12:40 and 13:25).`,
          `<b>Now</b> is the latest price from the live feed (refreshed every 5 minutes during trading hours, and every 10 before the US market opens and after it closes, a little late${state.m !== "US" ? "; Hong Kong by at least 15 minutes" : ""}; this page updates by itself). The quick-trade score is worked out again with these prices; the other columns use closing prices, and are worked out again after each day's close (16:40 HKT and 16:25 New York time; on half days 12:40 and 13:25).`, "small muted") : ""}
        <div id="q-updates" class="notice small" style="margin:12px 0"><b>${L("Update schedule", "When this page updates")}</b></div>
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
    wireRows(app, d);
  }
  const ml = (a, b) => `<div class="ml">${L(a, b)}</div>`;                                  // shown on phones, where the table heading is hidden
  // phones: the row's other numbers, one tap away
  const moreCell = (r) => `<td class="s-mo"><button type="button" class="btn" data-row aria-expanded="${state.open.has(r.id)}" aria-label="All numbers of ${window.SITE.esc(r.s)}"><span class="t-open">More</span><span class="t-close">Less</span></button></td>`;
  // above the list: one short line for each market; when something is wrong, the full words of site/livescore.js
  function standLine(m) {
    const o = LS.state(m), n = NAME[m][0], at = o.upd ? `${LS.hm(LS.minuteOf(o.upd, m))} ${m === "HK" ? "HKT" : "New York time"}` : "";
    if (o.missing || o.kind === "off" || LS.warnings(o).length) return LS.stateHTML(m);
    if (o.paused) return LS.stateHTML(m);
    const day = LS.dayText(LS.priceDay(o)), live = o.kind === "live" && o.ses === "regular";
    return `<div><span class="live-dot ${live ? "on" : ""}"></span>${live ? L(`${n}: live scores, updated ${at}.`, `${n}: live scores, last update at ${at}.`) : o.kind === "live" && o.ses === "lunch" ? L(`${n}: lunch break; the morning's last prices.`, `${n}: lunch break, so the last prices of the morning.`)
      : o.kind === "live" || o.kind === "over" ? L(`${n}: closed; the day's last prices.`, `${n}: closed, the last prices of the day.`) : L(`${n}: close of ${day}.`, `${n}: closing prices of ${day}.`)}</div>`;
  }
  const stands = () => `${standLine("HK")}${standLine("US")}<div>${L(...LS.checkText(["HK", "US"]))}</div>`;
  const stand = () => `<div class="small muted" id="q-stand">${stands()}</div>`;
  // shared by both views: what a row still hides on a phone, switch the view, the update times. site/app.js opens the page of a row that is clicked
  function wireRows(app, d) {
    app.querySelectorAll("[data-row]").forEach((b) => b.onclick = () => { const tr = b.closest("tr"), id = tr.dataset.id, on = !state.open.has(id); if (on) state.open.add(id); else state.open.delete(id); tr.classList.toggle("open", on); b.setAttribute("aria-expanded", on); });
    app.querySelectorAll("details.filters").forEach((x) => { x.ontoggle = () => { state.filters = x.open; }; });
    app.querySelectorAll("[data-view]").forEach((b) => b.onclick = () => { state.view = b.dataset.view; show(app, d); });
    fillUpdates();
  }
  const viewTabs = () => (DATA && DATA.grades && DATA.grades.version >= 4 ? `<div class="views"><div class="seg"><button type="button" data-view="score" aria-pressed="${state.view === "score"}" class="${state.view === "score" ? "on" : ""}">${L("Quick-trade ranking", "Best quick trades now")}</button><button type="button" data-view="outlook" aria-pressed="${state.view === "outlook"}" class="${state.view === "outlook" ? "on" : ""}">${L("1-day to 1-week outlook", "1-day to 1-week outlook")}</button></div></div>` : "");
  const show = (app, d) => (state.view === "score" && d.grades && d.grades.version >= 4 ? renderScore(app, d) : render(app, d));

  // ------------------------------------------------------------------ the quick-trade score's list
  const SSORT = {      // [Pro, Plain], order
    score: [["Quick-trade score (high to low)", "Quick-trade score (best first)"], (g) => window.PAGECORE.best(g)],
    moment: [["Entry timing (points, high to low)", "Best moment to buy (most points)"], (g) => g.pts.moment],
    strong: [["Relative strength, 12 months (high to low)", "Strongest over 12 months"], (g) => (g.f.rs == null ? -1 : g.f.rs)],
    low: [["How low (0–10, high to low)", "Lowest now"], (g) => g.lp],
    calm3: [["P(sudden drop) (low to high)", "Lowest chance of a sudden drop (3% or more in a day)"], (g) => (g.mv ? -g.mv[2] : -2)],
    jump3: [["P(sudden rise) (high to low)", "Highest chance of a sudden rise (3% or more in a day)"], (g) => (g.mv ? g.mv[3] : -1)],
    chance: [["P(first target before stop) (high to low)", "Highest chance of reaching the lower target before the stop"], (g) => g.od.p1],
    net: [["Expected value (high to low)", "Best average result"], (g) => g.ev.g],
    rr: [["Reward-to-risk (high to low)", "Most possible gain for each 1 risked"], (g) => g.plan.rr],
    drop: [["5-day return (low to high)", "Biggest fall in 5 days"], (g) => -g.f.r5],
    up: [["Score change today (largest rise first)", "Biggest rise in score today"], (g) => (g.lv && LS.moved(g) ? g.g - g.lv.cl : 0)],
    down: [["Score change today (largest drop first)", "Biggest drop in score today"], (g) => (g.lv && LS.moved(g) ? g.lv.cl - g.g : 0)],
  };
  // the list in one of these orders; equal ones by score
  const inOrder = (rows, k) => { const key = SSORT[k][1], score = SSORT.score[1]; return rows.slice().sort((a, b) => key(b.g3) - key(a.g3) || score(b.g3) - score(a.g3)); };
  // "biggest rise (drop) in score today" while no score has risen (fallen), as on a day without trading: say so instead of showing the first names as if they had
  const quiet = (rows, k) => ((k !== "up" && k !== "down") || !rows.length || rows.some((r) => SSORT[k][1](r.g3) > 0) ? "" : L.p(`No score in this list has ${k === "up" ? "risen" : "fallen"} since the last close, so the list below is ordered by score.`, `No score in this list has gone ${k === "up" ? "up" : "down"} since the last closing price. So the list below starts with the best scores.`, "small"));
  // what happened today, as a filter: [Pro, Plain], test
  const TODAY = {
    ALL: [["All", "All"], () => true],
    buy: [["New Buy, or no longer Buy", "Became a Buy, or stopped being one"], (g, id) => !!LS.buyMove(id)],
    label: [["Label changed since the last close", "Label changed since the last closing price"], (g) => !!(g.lv && LS.moved(g) && window.QUICKGRADE.label(g.lv.cl, g.no) !== g.v)],
    low: [["Fell to a low level today", "Price fell to a low level today"], (g) => !!(g.lv && g.lv.lo && g.lv.lo[1])],
    volume: [["Heavy volume (1.5 times the usual or more)", "Heavy trading (1.5 times the usual or more)"], (g) => !!(g.lv && g.lv.rv >= 1.5)],
    news: [["Official news since the last close", "Official company news since the last closing price"], (g) => !!(g.lv && g.lv.nw)],
    off: [["Not updated", "Not updated"], (g) => !!(g.lv && g.lv.s === "off")],
  };
  const NAME = { US: ["United States", "United States"], HK: ["Hong Kong", "Hong Kong"] };
  const pairL = (a, b) => [a, b];
  // "Price now": always the newest price there is. Outside the regular session (US early and late trading) that is newer than
  // the price the score uses; the score's own price then stands below it
  // no target, stop or chance for a share that becomes another thing within these days
  const newScale = (c) => { const on = L.date(c.q.x, { weekday: 1 }), w = c.ahead ? "from" : "since"; return L(`<b>No target or stop.</b> New price scale ${w} ${on}`, `<b>No target and no stop:</b> ${w} ${on} one share is worth something else`); };
  function nowCell(r, g) {
    const S = window.SITE, p = g.plan, own = S.isNum(p.c) ? p.c : p.e, lq = LIVEQ[r.m], q = lq && lq.q[r.id], day = ((DATA.quick || {})[r.m] || {}).day, lv = g.lv;
    const under = q && window.PAGECORE.belowStop(q, { plan: g.v === "Buy" && g.sell ? { stop: g.sell.s } : p, label: g.v || g.label }, day) ? `<div class="small warn-t">⚠ ${L("at or below the stop: no entry", "at or below the stop: don't buy")}</div>` : "";
    const newer = q && q.session !== "regular" && !(day && (q.date < day || (q.date === day && q.session !== "post"))) && !(lv && lv.t && lv.t >= q.time);
    const old = q && q.stale && !(day && q.date <= day) ? `<div class="small warn-t">⚠ ${L("last good price", "last good price")}</div>` : "";
    if (!newer) return `${qp(r, own)}${LS.priceCell(r.id, g)}${old}`;
    const td = q.session === "post", base = td ? (q.reg > 0 ? q.reg : q.date === day ? r.p : q.prev) : q.prev, ch = base > 0 ? q.price / base - 1 : null, pre = q.session === "pre";
    const ownT = window.METRICS ? window.METRICS.listPrice(r, own) : qp(r, own), at = `${q.date === window.LIVE.session(r.m).date ? "" : LS.dayText(q.date) + " "}${LS.hm(LS.minuteOf(q.time, r.m))}`;
    return `${qp(r, q.price)}<div class="small nw"><span class="${S.cls(ch)}"${L.attr("title", `Change since the ${td ? "close of the regular session" : "last close"}`, `Change since the ${td ? "closing price of the day" : "last closing price"}`)}>${S.pct(ch, 1, true)}</span> <span class="muted">${at}</span> <span class="tag"${L.attr("title", pre ? "Pre-market trade (thin trading before the opening)" : "After-hours trade (thin trading after the close)", pre ? "Traded before the opening, when few people trade" : "Traded after the closing, when few people trade")}>${pre ? L("pre", "before opening") : L("AH", "after closing")}</span></div>
      <div class="small muted nw">${L(`score at ${ownT}`, `score uses ${ownT}`)}</div>${under}${old}`;
  }
  // how the scores did in the past: by label for both tests, then by score range
  const QTday = (iso) => window.LIVESCORE.dayText(iso, true);
  function testTable(G) {
    const S = window.SITE, P = window.QUICKGRADE.pct, H = (G.history || {}).markets || {}, last = (h) => String(h.last || "").slice(0, 4), one = (h, k) => (h.test_all || []).find((b) => b.label === k);
    const RNG = { Buy: "65–100", Watch: "60–64", Avoid: "0–59" }, off = (m) => ((G.unearned || {})[m] || []), LAB = (m, k) => `${RNG[k]} (${off(m).includes(k) && k === "Buy" ? L("no Buy here", "no Buy here") : k})`;
    const line = (m, yrs, b) => {
      const nm = b.label === "top10" ? L("Each day's 10 highest scores", "Each day's 10 best scores") : LAB(m, b.label), n0 = `<tr><td>${NAME[m][0]}</td><td>${yrs}</td><td>${nm}</td>`;
      return b.n ? `${n0}<td class="num">${b.n.toLocaleString()}</td><td class="num">${b.days.toLocaleString()}</td><td class="num ${S.cls(b.net)}"><b>${P(b.net, 2, true)}</b></td><td class="num">${P(b.extra, 2, true)}</td><td class="num">${P(b.gain, 0)}</td><td class="num">${P(b.up8, 0)}</td><td class="num">${P(b.dn8, 0)}</td></tr>`
        : `${n0}<td class="num">0</td><td colspan="6" class="muted">${off(m).includes(b.label) ? L("held at 64: this label was not earned", "scores this high are held at 64 here, because the label was not earned in the test") : L("no case", "it never happened")}</td></tr>`;
    };
    const rows = Object.entries(H).map(([m, h]) => [["test_oos", `2020–${last(h)}`], ["test_all", `${String(h.first).slice(0, 4)}–${last(h)}`]].map(([k, yrs]) => (h[k] || []).filter((b) => RNG[b.label] || b.label === "top10").map((b) => line(m, yrs, b)).join("")).join("")).join("");
    if (!rows) return "";
    const by = ["65-100", "60-64", "50-59", "40-49", "30-39", "0-29"].map((k) => { const q = ["US", "HK"].map((m) => one(H[m] || {}, k)); return q.some(Boolean) ? `<tr><td>${k.replace("-", "–")}</td>${q.map((b) => (b && b.n ? `<td class="num">${b.n.toLocaleString()}</td><td class="num ${S.cls(b.net)}">${P(b.net, 2, true)}</td>` : '<td class="num">0</td><td class="num">–</td>')).join("")}</tr>` : ""; }).join("");
    // each kind of moment has its own record, and earns the Buy label only with it (kinds of quick_stats.json: old = the test on years nobody had looked at, now = since 2018)
    const KIND = { yearend: ["Stocks: the year's losers in its last trading days", "Shares that lost 20% or more in the year, bought in its last trading days"], other: ["Stocks: all other moments", "Shares: all other moments"], fund: ["Funds (ETFs)", "Funds (ETFs)"] };
    const two = (q, none) => (q && q.n ? `<td class="num">${q.n.toLocaleString()}</td><td class="num ${S.cls(q.net)}"><b>${P(q.net, 2, true)}</b></td><td class="num">${S.isNum(q.extra) ? P(q.extra, 2, true) : "–"}</td><td class="num">${P(q.gain, 0)}</td>` : `<td class="muted" colspan="4">${none}</td>`);
    const kinds = Object.entries(H).map(([m, h]) => Object.entries(h.kinds || {}).filter(([, k]) => k.now && k.now.n).map(([k, x]) => `<tr><td>${NAME[m][0]}</td><td>${L(...KIND[k])}</td>${two(x.old, L("not tested", "not tested"))}${two(x.now, "0")}<td>${x.ok ? `<b class="pos">${L("on", "on")}</b>` : L("off", "off")}</td></tr>`).join("")
      + (h.any ? `<tr class="muted"><td>${NAME[m][0]}</td><td>${L("For comparison: every stock on every day, sold the same way", "To compare: every share on every day, sold the same way")}</td>${two(h.any.old, L("not tested", "not tested"))}${two(h.any.now, "0")}<td></td></tr>` : "")).join("");
    const UK = ((H.US || {}).kinds || {}).other || {}, years = UK.old && UK.now ? [...Object.entries(UK.old.by_year || {}).map(([y, r]) => [y, r[0], r[1]]), ...Object.entries((UK.now.strict || {}).rows || {}).map(([y, r]) => [y, r[0], r[1]])].map(([y, n, v]) => `${y} ${P(v, 2, true)} (${n.toLocaleString()})`).join(", ") : "";
    const head = (a, b) => `<th class="num">${L(a, b)}</th>`;
    // the same score worked out during the trading day (scripts/research/midday.py)
    const MD = (G.history || {}).midday || {}, dt = (x) => QTday(x), mrow = (m, a, b, q, kept) => (q && q.n ? `<tr><td>${NAME[m][0]}</td><td>${L(a, b)}</td><td class="num">${q.n.toLocaleString()}</td><td class="num">${q.days.toLocaleString()}</td><td class="num ${S.cls(q.net)}"><b>${P(q.net, 2, true)}</b></td><td class="num">${P(q.alike, 2, true)}</td><td class="num">${P(q.gain, 0)}</td><td class="num">${kept === undefined ? "–" : P(kept, 0)}</td></tr>` : "");
    const midday = MD.US && MD.US.first ? `${L.p(`<b>Does a score calculated during the trading day hold up?</b> Replayed on hourly prices from ${dt(MD.US.first_day)} to ${dt(MD.US.last_day)}, with averages estimated on earlier years only: bought at the first hour mark of a day (10:30 at the earliest) at which the stock was one of the (at most 6) Buys, against the Buys of the close bought at the next open; stocks only, both sold by the rule of a Buy.`, `<b>Does a score worked out during the day hold up?</b> We replayed it on hourly prices from ${dt(MD.US.first_day)} to ${dt(MD.US.last_day)}, using only averages learned from earlier years. Bought at the first full hour of a day (10:30 at the earliest) at which the share was one of the (at most 6) Buys, compared with the Buys of the closing prices, bought at the next opening. Shares only, both sold by the steps of a Buy.`, "small")}
      <div style="overflow:auto"><table class="small qtrack qt-wrap"><thead><tr><th>${L("Market", "Market")}</th><th>${L("Entry", "When bought")}</th>${head("Trades (n)", "Number of trades")}${head("Days", "On how many days")}${head("Mean result, net", "Average result after costs")}${head("vs equally volatile stocks", "Better than shares that jump as much by")}${head("Hit rate, net", "Ended with a gain")}${head("Still 65 or more at the close", "Still 65 or more at the close")}</tr></thead><tbody>${["US", "HK"].map((m) => (MD[m] ? mrow(m, ...(m === "US" ? ["during the day, first hour as a Buy", "during the day, in its first hour as a Buy"] : ["during the day, first score of 65 or more", "during the day, at the first score of 65 or more"]), MD[m].first, MD[m].first.kept) + mrow(m, "closing score, next open", "closing score, at the next opening", MD[m].close) : "")).join("")}</tbody></table></div>
      ${L.p(`This is a check on years the rule was found in, not the proof of it. A price of the last trade can't always be bought in full. Scores before 10:30 are untested.`, `This is only a check: these are years in which we found the rule, so they don't prove it. And you can't always buy at exactly the last price. We could not test scores from before 10:30.`, "small")}` : "";
    const old = UK.old ? `${UK.old.from}–${UK.old.to}` : "–", kindTable = kinds ? `${L.p(`<b>Which kinds of moment have earned the Buy label?</b> Trades with 65 points or more (US stocks: only the 6 strongest of the day), sold by the rule of a Buy: at the first close above the 5-day average, at the latest on the 5th day, or at an emergency stop 3 ATR below the price. A kind earns the label when it passes a bar that was fixed beforehand, on older years that played no part in finding the rule (US stocks: ${old}), and when it has also made money and beaten the average stock since 2018 (t of at least 2 each). Until then its score stops at 64.`, `<b>Which kinds of moment have earned the Buy label?</b> These are the trades with 65 points or more (US shares: only the 6 strongest of the day), sold by the steps of a Buy: at the end of the first day that closes above its 5-day average, at the latest on the 5th day, or at an emergency stop 3 typical days' moves below the price. A kind earns the label when it passes an exam that we wrote down beforehand, on older years that we did not use to find the rule (US shares: ${old}), and when it has also made money and beaten the average share since 2018 (a t-value of at least 2 each, so probably not luck). Until then its score stops at 64.`, "small")}
      <div style="overflow:auto"><table class="small qtrack qt-wrap"><thead><tr><th>${L("Market", "Market")}</th><th>${L("Kind of moment", "Kind of moment")}</th>${head(`${old}: trades (n)`, `${old}: number of trades`)}${head("mean result, net", "average result after costs")}${head("vs average stock", "better than an average share by")}${head("hit rate, net", "ended with a gain")}${head(`2018–${last(H.US || {})}: trades (n)`, `2018–${last(H.US || {})}: number of trades`)}${head("mean result, net", "average result after costs")}${head("vs average stock", "better than an average share by")}${head("hit rate, net", "ended with a gain")}<th>${L("Buy label", "Buy label")}</th></tr></thead><tbody>${kinds}</tbody></table></div>
      ${years ? L.p(`<b>US Buys by year</b>, mean result after costs (number of trades): ${years}.`, `<b>US Buys year by year</b>: average result after costs (number of trades): ${years}.`, "small") : ""}` : "";
    return `${kindTable}${midday}${L.p(`<b>Two tests, after costs.</b> 2020–${last(H.US || {})}: each year scored with averages and probabilities estimated on the years before it only. All years since 2015: estimated on the same years, so it describes the past rather than testing the score. The point scales were chosen after seeing the whole history, so both flatter the score.`, `<b>Two tests, with costs taken off.</b> In 2020–${last(H.US || {})}, each year was scored only with averages and chances learned from the years before it. In the test over all years since 2015, the score had already seen those years, so that one describes the past rather than testing the score. We chose the point scales after seeing the whole history, so both make the score look a little too good.`, "small")}
      <div style="overflow:auto"><table class="small qtrack qt-wrap"><thead><tr><th>${L("Market", "Market")}</th><th>${L("Years", "Years")}</th><th>${L("Score (label)", "Score (label)")}</th><th class="num">${L("Trades (n)", "Number of trades")}</th><th class="num">${L("Days", "On how many days")}</th><th class="num">${L("Mean result, net", "Average result after costs")}</th><th class="num">${L("vs average stock", "Better than an average share by")}</th><th class="num">${L("Hit rate, net", "Ended with a gain")}</th><th class="num">${L("Touched +8%", "Rose 8% or more")}</th><th class="num">${L("Touched −8%", "Fell 8% or more")}</th></tr></thead><tbody>${rows}</tbody></table></div>
      ${L.p("<b>By score, all years.</b> In the US only the top group stands out (65 or more, sold by the rule of a Buy); below it a higher score did not reliably mean a better result. In Hong Kong results improve with the score, but trading costs keep every group negative; scores of 65 or more lost money too, so they are held at 64.", "<b>By score, all years.</b> In the US only the top group stands out (65 or more, sold by the steps of a Buy): below it, a higher score did not reliably mean a better result. In Hong Kong the results get better with the score, but trading costs keep every group at a loss; scores of 65 or more lost money too, so they are held at 64.", "small")}
      <div style="overflow:auto"><table class="small qtrack qt-wrap"><thead><tr><th>${L("Score", "Score")}</th><th class="num">${L("US: trades", "US: number of trades")}</th><th class="num">${L("US: mean result, net", "US: average result after costs")}</th><th class="num">${L("Hong Kong: trades", "Hong Kong: number of trades")}</th><th class="num">${L("Hong Kong: mean result, net", "Hong Kong: average result after costs")}</th></tr></thead><tbody>${by}</tbody></table></div>`;
  }
  // which well-known signals worked in this site's own history (the same trade for each, since 2015)
  const SIGNAL = {
    dip: ["Pullback in a strong uptrend (RSI(2) below 5)", "A short dip in a strong, rising share (2-day RSI under 5)"], dip_weak: ["The same pullback without strength", "The same dip in a weaker share"],
    fell5: ["Down 5% or more in 5 trading days", "Fell 5% or more in 5 trading days"], rsi30: ["RSI(14) below 30 (“oversold”)", "RSI under 30 (called \"oversold\")"], band: ["Below the lower Bollinger band", "Below the lower Bollinger band (far under its usual range)"],
    break: ["Breakout, volume at least 1.5 times the average", "A breakout with at least 1.5 times the usual trading"], break3: ["Breakout, volume at least 3 times the average", "A breakout with at least 3 times the usual trading"],
    year_high: ["New 250-day high", "A new highest price in 250 trading days"], winners: ["Top 10% by 12-month return", "The best 10% over 12 months"], jumped8: ["Up 8% or more in 5 trading days", "Rose 8% or more in 5 trading days"],
    good: ["Up 5% or more on results", "Rose 5% or more after its results"], bad: ["Low after results", "Low after its results"], due: ["Results due within 5 trading days", "Results about to come out (within 5 trading days)"],
    loser: ["The year's losers, last trading days of the year", "The year's losers, bought in the last trading days of the year"], loser_up: ["Of these: already up 5% or more in 5 trading days, or RSI(14) above 70", "Of these: those that had just jumped (5% or more in 5 trading days, or a 14-day RSI above 70)"], all: ["All stocks", "Every share"],
  };
  function signalTable(G) {
    const S = window.SITE, P = window.QUICKGRADE.pct, H = (G.history || {}).markets || {}, T = (m, k) => ((((H[m] || {}).tested || {})[k]) || {}).all;
    if (!T("US", "dip")) return "";
    const cell = (q, k) => { if (!q) return `<td class="num muted">–</td><td class="num muted">–</td><td class="muted">${L("not tested", "not tested")}</td>`;
      const [v, t] = q.alike, w = k === "all" ? "" : t >= 2 ? `<b class="pos">${L("better", "better")}</b>` : t <= -2 ? `<b class="neg">${L("worse", "worse")}</b>` : L("no clear difference", "no clear difference");
      return `<td class="num ${S.cls(q.net[0])}">${P(q.net[0], 2, true)}</td><td class="num">${k === "all" ? "–" : P(v, 2, true)}</td><td>${w}</td>`; };
    return `${L.p("The same trade (buy at the next open, stop, target, at most 5 trading days) after 14 well-known signals, on every stock of the site since 2015. “Against equally volatile stocks” compares with stocks of the same volatility on the same days; “better” or “worse” needs a t-value of at least 2. With 14 signals in two markets, one or two can pass by luck.", "We made the same trade (buy at the next opening, with a stop and a target, for 5 trading days at most) after 14 well-known signals, on every share of this site since 2015. \"Against similar shares\" compares with shares that jump around as much, on the same days. We only write \"better\" or \"worse\" when it is unlikely to be luck (a t-value of at least 2). With 14 signals in two markets, one or two can still look good by luck.", "small")}
      <div style="overflow:auto"><table class="small qtrack qt-wrap"><thead><tr><th>${L("Signal", "Signal")}</th><th class="num">${L("US: mean result, net", "US: average result after costs")}</th><th class="num">${L("US: against equally volatile stocks", "US: against similar shares")}</th><th>${L("US: verdict", "US: verdict")}</th><th class="num">${L("Hong Kong: mean result, net", "Hong Kong: average result after costs")}</th><th class="num">${L("Hong Kong: against equally volatile stocks", "Hong Kong: against similar shares")}</th><th>${L("Hong Kong: verdict", "Hong Kong: verdict")}</th></tr></thead>
      <tbody>${Object.entries(SIGNAL).map(([k, [a, b]]) => `<tr><td>${L(S.esc(a), S.esc(b))}</td>${cell(T("US", k), k)}${cell(T("HK", k), k)}</tr>`).join("")}</tbody></table></div>`;
  }
  // the "how low" numbers of one row on up to three short lines: how low and RSI, the last 5 and 20 days, the distance to the 20-day average
  function lowLines(g, f) {
    const S = window.SITE, QT = window.QTUI, bits = QT.lowBits(f).map(([x, y]) => [x, y]), rsi = bits.findIndex(([x]) => x.startsWith("RSI")), one = ([x, y]) => L(S.esc(x), S.esc(y));
    const first = [[`How low: ${QT.lowMark(g)}/10`, `How low: ${QT.lowMark(g)}/10`]].concat(rsi >= 0 ? bits.splice(rsi, 1) : []), days = bits.filter(([x]) => !x.startsWith("vs")), rest = bits.filter(([x]) => x.startsWith("vs"));
    return [first, days, rest].filter((q) => q.length).map((q) => `<div class="nw">${q.map(one).join(" · ")}</div>`).join("");
  }

  // why a market has no Buy, in one sentence: its kind of moment has not earned the word, or how far its best score is from 65. rows: the rows shown. "" when it has one
  function noBuy(m, rows, G, now) {
    const S = window.SITE, QG = window.QUICKGRADE, mine = rows.filter((r) => r.m === m && r.g3), H = ((G.history || {}).markets || {})[m] || {}, name = NAME[m][0];
    if (!mine.length || mine.some((r) => r.g3.v === "Buy")) return "";
    const no = QG.unearned(H).includes("Buy") ? QG.whyNot(H, m, "other") : null;
    const T = H.tried, tr = T && T.now ? L.split(L.join(` The best rule found so far (strong stocks near their one-year high, held 5 days) made ${QG.pct(T.net, 2, true)} per trade in ${T.from}–${T.to} and ${QG.pct(T.now.net, 2, true)} in ${T.now.from}–${T.now.to}, but on only ${T.n} trades in the older years: not proven.`, ` The best rule we have found so far (strong shares near their highest price in a year, kept 5 days) made ${QG.pct(T.net, 2, true)} per trade in ${T.from}–${T.to} and ${QG.pct(T.now.net, 2, true)} in ${T.now.from}–${T.now.to}. But the older years had only ${T.n} such trades, too few to prove anything.`)) : ["", ""];
    if (no) return L(`<b>${name}:</b> ${S.esc(no[0])}.${tr[0]}`, `<b>${name}:</b> ${S.esc(no[1])}. So don't buy here for a quick trade.${tr[1]}`);
    const mk = (G.market || {})[m] || {};
    if (mk.r5 <= -0.03) return L(`<b>${name}:</b> no Buy ${now[0]}: the index is ${QG.pct(mk.r5, 1, true)} over 5 trading days, and there are no Buys from −3% on.`, `<b>${name}:</b> no Buy ${now[1]}: the whole market moved ${QG.pct(mk.r5, 1, true)} in 5 trading days. When it falls 3% or more, we name no Buys.`);
    const best = mine.reduce((x, r) => (SSORT.score[1](r.g3) > SSORT.score[1](x.g3) ? r : x)), link = `<a href="#/stock/${encodeURIComponent(best.id)}/trade">${S.esc(best.s)}</a>`, g = best.g3, held = g.raw >= QG.BUY && g.g < QG.BUY;
    return L(`<b>${name}:</b> no Buy ${now[0]}. A Buy requires ${QG.BUY} points; the highest score is ${g.g} (${link}${held ? "; limited, see its page" : ""}).`, `<b>${name}:</b> no Buy ${now[1]}. A Buy needs ${QG.BUY} points, and the best score is ${g.g} (${link}${held ? "; its page says what holds it back" : ""}).`);
  }

  // the day's Buys of the markets shown, above the list: who they are, why these, what past ones did, and why a market has none. The filters
  // below the box don't change it. yr: the 1-year rating of a row
  function buysBox(d, G, now, yr) {
    const S = window.SITE, QG = window.QUICKGRADE, QT = window.QTUI, PB = window.PACEBOX, P = QG.pct, ms = ["US", "HK"].filter((m) => state.m === "ALL" || m === state.m), all = d.rows.filter((r) => r.g3 && ms.includes(r.m));
    const xs = all.filter((r) => r.g3.v === "Buy").sort((a, b) => SSORT.score[1](b.g3) - SSORT.score[1](a.g3)), none = ms.map((m) => noBuy(m, all, G, now)).filter(Boolean), B = QT.buyRecord(((G.history || {}).markets || {}).US), of = xs.length ? (xs[0].g3.pk || [])[2] : 0;
    const row = (r) => { const g = r.g3, s = g.sell; return `<tr><td><a href="#/stock/${encodeURIComponent(r.id)}/trade"><b>${S.esc(r.s)}</b></a><div class="muted small">${S.esc(r.n)}</div></td><td class="num"><b>${g.g}</b></td><td class="num">${nowCell(r, g)}</td>
      <td class="num b-x">${S.isNum(g.f.rs) ? `${P(g.f.rs, 0)}<div class="small muted">${L("of US stocks", "of US shares")}</div>` : "–"}</td><td class="num">${PB.cell(g, G)}</td><td class="num">${s ? `${QG.show({ market: r.m, is_etf: false }, s.s)}<div class="small muted">${P(s.s / g.plan.e - 1, 1, true)}</div>` : "–"}</td><td class="b-x">${S.esc(yr(r) || "–")}</td></tr>`; };
    // since when a Buy starts at 65, and what rules a name out: the rule changed twice within days, so the box says so
    const line = L.p(`Buy starts at ${QG.BUY} points (70 until December 31, 2026). Since January 1, 2027, a name with more than a ${P(QG.SUDDEN_MOST, 0)} chance of a sudden drop (a day that closes 3% or more lower) within 5 trading days, or with ${QG.SUDDEN_RUN[0]} or more of them in the last ${QG.SUDDEN_RUN[1]} trading days, can't be a Buy.`,
      `A Buy starts at ${QG.BUY} points; until December 31, 2026 it was 70. Since January 1, 2027 we also leave out names that can easily drop suddenly: a chance of more than ${P(QG.SUDDEN_MOST, 0)} that one day within a week ends 3% or more lower, or ${QG.SUDDEN_RUN[0]} or more such days in the last ${QG.SUDDEN_RUN[1]} trading days. A Buy can still drop suddenly.`, "small");
    const why = of > xs.length ? L.p(`${of} US names meet every condition. These ${xs.length} rose most over 12 months (the last month left out); more than ${QG.PICKS} are never named. The limit keeps the list short: on average the ${QG.PICKS} did as well as all of them, not better.`, `${of} US names fulfill every condition. We name at most ${QG.PICKS}: those that rose most over 12 months (the last month left out). This keeps the list short. In our tests these ${QG.PICKS} did as well as all of them together, not better.`, "small") : "";
    const low = xs.filter((r) => ["Reduce", "Avoid"].includes(yr(r))).map((r) => S.esc(r.s));
    return `<div class="card buys-box"><h2>${L(`Buys ${now[0]}: ${xs.length || "none"}`, `Our Buys ${now[1]}: ${xs.length ? `${xs.length} name${xs.length > 1 ? "s" : ""}` : "none"}`)}</h2>
      ${xs.length ? `<div style="overflow:auto"><table class="small buys-t"><thead><tr><th>${L("Security", "Name")}</th><th class="num">${L("Score", "Score")}</th><th class="num">${L("Price", "Price now")}</th><th class="num b-x"${L.attr("title", "Share of US stocks with a lower 12-month return, the last month left out", "How many of 100 US shares rose less over 12 months (the last month left out)")}>${L("12-month return: rank", "Rose more in 12 months than")}</th><th class="num"${L.attr("title", "P(a day that closes 3% or more lower / higher) within 5 trading days", "The chance that at least one day within 5 trading days ends 3% or more lower (▼) or higher (▲)")}>${L("Sudden drop / rise (3%+)", "Sudden drop / rise (3%+ in a day)")}</th><th class="num">${L("Emergency stop", "Emergency stop")}</th><th class="b-x">${L("1-year rating", "For 1 year")}</th></tr></thead><tbody>${xs.map(row).join("")}</tbody></table></div>
      ${why}${low.length ? L.p(`Reduce or Avoid for 1 year: ${low.join(", ")}. For a quick trade only.`, `${low.join(", ")}: our score for keeping it a year is low (Reduce or Avoid). So only for a quick trade: sell by the steps, don't keep ${low.length > 1 ? "them" : "it"}.`, "small") : ""}${B ? L.p(`${B.list[0]} Emergency stop and selling steps: on each page.`, `${B.list[1]} The emergency stop and the selling steps are on each page: follow them, or these numbers don't count.`, "small") : ""}` : ""}
      ${none.map((x) => `<p class="small">${x}</p>`).join("")}${PB.ninety(G)}${line}</div>`;
  }

  // the box "good for both": a 1-year Buy that is not an Avoid for a quick trade now (unless the reader asked for the label Avoid)
  const goodBoth = (year, label, lab) => ["Strong Buy", "Buy"].includes(year) && (lab !== "ALL" || label !== "Avoid");

  function renderScore(app, d) {
    const S = window.SITE, QG = window.QUICKGRADE, QT = window.QTUI, PB = window.PACEBOX, G = d.grades, P = QG.pct;
    const every = d.rows.filter((r) => r.g3 && (state.m === "ALL" || r.m === state.m) && (state.t === "ALL" || (state.t === "ETF") === (r.t === "ETF")) && (state.lev || !r.li));
    // names with too high a chance of a sudden drop are no quick trades: the list leaves them out unless the reader asks for them
    const base = state.risky ? every : every.filter((r) => !r.g3.risk), risky = every.filter((r) => r.g3.risk).length;
    const yr = (r) => (S.growthOn() && r.rt2) || r.rt || "", own = (r) => goodBoth(yr(r), "Watch", "ALL");                       // the 1-year rating beside the quick-trade score
    const rows = inOrder(base.filter((r) => (!state.both || goodBoth(yr(r), r.g3.v, state.lab)) && (state.lab === "ALL" || r.g3.v === state.lab) && (TODAY[state.day] || TODAY.ALL)[1](r.g3, r.id)), state.ssort);
    const cnt = (v) => base.filter((r) => r.g3.v === v).length, c = Object.fromEntries(QG.LABELS.map((v) => [v, cnt(v)]));
    const tab = (attr, v, txt, on) => `<button type="button" data-${attr}="${v}" aria-pressed="${!!on}" class="${on ? "on" : ""}">${txt}</button>`;
    const ref = (id) => { const r = byId.get(id); return r ? `<a href="#/stock/${encodeURIComponent(id)}">${S.esc(r.s)}</a>` : S.esc(id); }, byId = new Map(d.rows.map((r) => [r.id, r]));
    const live = ["US", "HK"].some((m) => LS.current(m) && LS.current(m).n.live), nowWord = live ? pairL("now", "now") : pairL("today", "today");
    const names = (xs) => xs.map((r) => `<a href="#/stock/${encodeURIComponent(r.id)}">${S.esc(r.s)}</a> ${r.g3.ahead.g}`).join(", ");
    const ahead = d.rows.filter((r) => r.g3 && r.g3.ahead).sort((a, b) => b.g3.ahead.g - a.g3.ahead.g), aday = ahead.length ? ahead[0].g3.ahead.day : null, ab = ahead.filter((r) => r.g3.ahead.v === "Buy").length;
    const LE = QG.losersEdge(((G.history || {}).markets || {}).US), L_ = LE.years, ln = L_.length, lu = LE.up, le = LE.avg, l2 = L_.slice(-2).map((x) => `${P(x.extra, 1, true)} (${x.year})`).join(` ${L("and", "and")} `);
    const th = (cl, pro, plain, tp, tn) => `<th class="${cl}"${tp ? L.attr("title", tp, tn) : ""}>${L(pro, plain)}</th>`;
    const buys = base.filter((r) => r.g3.v === "Buy").sort((a, b) => SSORT.score[1](b.g3) - SSORT.score[1](a.g3));
    const twice = buys.filter(own), both2 = twice.slice(0, 10).map((r) => `<a href="#/stock/${encodeURIComponent(r.id)}">${S.esc(r.s)}</a>`).join(", ") + (twice.length > 10 ? ", …" : "");
    const box = buysBox(d, G, nowWord, yr);
    const label3 = (v) => `<b>${c[v].toLocaleString()}</b> ${v}`;
    // with a filter on, the headline first counts what the list shows
    const hit = (v) => rows.filter((r) => r.g3.v === v).length, sieved = state.both || state.lab !== "ALL" || (state.day && state.day !== "ALL");
    const match = sieved ? L.p(`<b>${rows.length.toLocaleString()} match your filters:</b> ${QG.LABELS.map((v) => `${hit(v).toLocaleString()} ${v}`).join(", ")}. Before filtering:`, `<b>${rows.length.toLocaleString()} fit your choices:</b> ${QG.LABELS.map((v) => `${hit(v).toLocaleString()} ${v}`).join(", ")}. Without these choices it is:`, "small") : "";
    app.innerHTML = `
      ${L.p("One score (0–100) per security for a trade of up to 5 trading days.", "Is now a good moment to buy it for a week? Score 0–100.", "lead")}
      ${viewTabs()}
      <div class="stand">${stand()}${LS.button()}</div>
      ${box}
      <div class="card">
        <div class="tabs" role="group" aria-label="Market">${tab("m", "ALL", "All markets", state.m === "ALL")}${tab("m", "US", "United States", state.m === "US")}${tab("m", "HK", "Hong Kong", state.m === "HK")}</div>
        <div class="controls">
          <label>${L("Sort by", "Order by")}<select id="ssort">${Object.entries(SSORT).map(([k, v]) => L.opt(k, v[0][0], v[0][1], k === state.ssort)).join("")}</select></label>
          <label class="check"><span><input type="checkbox" id="sboth" ${state.both ? "checked" : ""}> ${L("Only Buy or Watch that is also rated Buy or Strong Buy for 1 year", "Only names good for both: Buy or Watch now, and a Buy for 1 year")}</span></label>
        </div>
        <details class="filters"${state.filters ? " open" : ""}><summary>${L("Filters", "More choices")}</summary>
        <div class="tabs" role="group" aria-label="Stocks or ETFs">${tab("t", "ALL", "Stocks and ETFs", state.t === "ALL")}${tab("t", "S", "Stocks", state.t === "S")}${tab("t", "ETF", "ETFs", state.t === "ETF")}</div>
        <div class="controls">
          <label>${L("Label", "Label")}<select id="slab">${[["ALL", "All labels"]].concat(QG.LABELS.map((v) => [v, v])).map(([k, v]) => L.opt(k, v, v, k === state.lab)).join("")}</select></label>
          <label>${L("Today", "Today")}<select id="sday">${Object.entries(TODAY).map(([k, v]) => L.opt(k, v[0][0], v[0][1], k === state.day)).join("")}</select></label>
          <label class="check"><span><input type="checkbox" id="slev" ${state.lev ? "checked" : ""}> ${L("Include leveraged and inverse ETFs", "Also show funds that borrow or bet on falls (leveraged and inverse ETFs)")}</span></label>
        </div></details>
        ${match}<p class="small">${QG.LABELS.map(label3).join(", ")}.${c.Buy ? (twice.length ? `<br>${L(`Also Buy or Strong Buy for 1 year: ${twice.length} of ${c.Buy} (${both2}).`, `Also a Buy for 1 year: ${twice.length} of ${c.Buy} (${both2}).`)}` : `<br>${L("None of the Buys is also a Buy for 1 year.", "None of the Buys is also a Buy for 1 year.")}`) : ""}</p>
        ${["HK", "US"].filter((m) => state.m === "ALL" || m === state.m).map((m) => QT.recordPanel(m, G, m in state.rec ? state.rec[m] : state.m === m && window.innerWidth > 640)).join("")}
        ${["HK", "US"].filter((m) => state.m === "ALL" || m === state.m).map((m) => QT.peoplePanel(m, G, !!state.who[m])).join("")}
        ${risky ? `<p class="small" id="srisk-line">⚠ ${state.risky ? L(`<b>${risky.toLocaleString()} names with a high risk of a sudden drop are shown too</b> (marked ⚠; never a Buy).`, `<b>${risky.toLocaleString()} names that can easily drop suddenly are shown too</b> (marked ⚠; they are never a Buy).`) : L(`<b>${risky.toLocaleString()} names are left out</b>: a sudden drop (3% or more in a day) is too likely for a quick trade.`, `<b>${risky.toLocaleString()} names are left out of this list</b>: they can too easily drop 3% or more in one day, so they are not for quick trades.`)} <button type="button" class="btn" id="srisk">${state.risky ? L("Leave them out", "Leave them out") : L("Show them", "Show them too")}</button></p>` : ""}
        ${quiet(rows, state.ssort)}
        ${YEAR_NOTE()}
        <div style="overflow:auto"><table class="qtable slist sl-score">
          <thead><tr><th class="num">#</th>${th("", "Security", "Name")}${th("num", "Score; change today", "Score; how it moved today", "Quick-trade score, 0-100", "Quick-trade score, 0-100 (higher is better)")}${th("num", "Price", "Price now")}${th("num s-nx", "Predicted next close", "Predicted price, next trading day", "Predicted closing price of the next trading day, its change, the 80% range, P(up) and the day. For information: it takes no part in the score", "What it may cost at the end of the next trading day: our best estimate and how far that is from now, the range it should end in 8 times out of 10, the chance of a rise and the day. Only extra information: the score doesn't use it")}${th("num", "Up or down 3%+ after 5 trading days", "Rise or drop in a week? (3% or more)", "The stock's own P(3% or more higher) and P(3% or more lower) at the close 5 trading days from now; the rest lies in between. Below: the range that held 80% of the results", "Out of 100 weeks like this one: how often this share ends 3% or more higher (▲), 3% or more lower (▼), or in between. Below: 8 out of 10 ended between these two changes")}${th("num s-sm", "Sudden drop / rise (3%+)", "Sudden drop / rise (3%+ in a day)", "P(at least one day that closes 3% or more lower / higher) within 5 trading days", "Of 100 such weeks, in how many at least one day ends 3% or more lower (▼) or higher (▲)")}${th("", "Set-up; how low (0–10)", "What is happening now; how low it is (0–10)", "How low: 5-day and 20-day return, RSI(14), distance to the 20-day moving average and to support", "How low: the change over 5 and 20 trading days, the RSI gauge (under 30 = fell a lot), the distance from its 20-day average price and from the nearest earlier low")}
            ${th("num", "Target range (5 trading days); P(before stop)", "Target price range (within a week), the rise, and the chance to get there before the stop", "First target: 1 ATR above the price; second target: 2 ATR. Below: the probability of the first / the second before the stop", "The lower target is 1 typical day's move above the price, the higher one 2. Below: the chance for the lower / the higher one")}
            ${th("num", "Stop-loss; reward-to-risk", "Stop (sell to limit the loss); possible gain per 1 risked", "Reward-to-risk: second target against the stop, before costs", "Possible gain per 1 risked: the higher target against the stop, before costs")}<th class="s-mo"><span class="sr-t">More</span></th></tr></thead>
          <tbody>${rows.slice(0, state.sn).map((r, i) => { const g = r.g3, p = g.plan, f = g.f, sell = g.v === "Buy" && g.sell ? g.sell : null, lvl = (x) => QG.show({ market: r.m, is_etf: r.t === "ETF" }, x), a = p.t1 / p.e - 1, b = p.t / p.e - 1, tags = LS.marks(r.id, g);
            return `<tr class="click${state.open.has(r.id) ? " open" : ""}" data-id="${S.esc(r.id)}"><td class="num muted s-n">${i + 1}</td>
              <td class="sn"><a href="#/stock/${encodeURIComponent(r.id)}/trade"><b>${S.esc(r.s)}</b></a> <span class="tag">${r.t === "ETF" ? "ETF" : "stock"}</span>${r.li ? ` <span class="tag warn"${L.attr("title", "Leveraged or inverse fund (daily reset)", "A fund that multiplies or reverses the index's moves and starts again every day")}>${S.isNum(r.lv) ? (r.lv > 0 ? r.lv : "−" + Math.abs(r.lv)) + "×" : "leveraged"}</span>` : ""}<div class="muted small">${S.esc(r.n)}</div>${yearLine(r)}${tags.length ? `<div class="ls-tags">${tags.map(LS.markHTML).join(" ")}</div>` : ""}</td>
              <td class="num sg"><b>${g.g}</b><div>${LS.pill(g.v, r.m)}</div>${g.rk ? `<div class="small muted s-rk"${L.attr("title", `Rank ${g.rk[0]} of ${g.rk[1]} in its market today`, `Number ${g.rk[0]} of ${g.rk[1]} in its market today`)}>${S.esc(r.m)} #${g.rk[0]}</div>` : ""}${LS.moveCell(r.id, g)}</td>
              <td class="num s-px">${nowCell(r, g)}${g.ex && g.ex.next.length ? `<div class="small sx"><span class="tag warn"${L.attr("title", "Ex-dividend on the next trading day: target range and stop are measured from the price without the dividend", "From the next trading day a buyer no longer gets the dividend, so the price should open lower by about that much; the targets and the stop already allow for it")}>${L("ex-dividend", "dividend leaves")} ${QT.day(g.ex.next[0].x)}${S.isNum(g.ex.next[0].a) ? ` −${+g.ex.next[0].a.toFixed(3)}` : ""}</span></div>` : ""}</td>
              <td class="num s-nx">${ml("Predicted next close", "Predicted price, next trading day")}${window.NEXTCLOSE ? window.NEXTCLOSE.cell(r, g) : ""}</td>
              <td class="num s-ud">${ml("Up or down 3%+ after 5 trading days", "Rise or drop in a week? (3% or more)")}${LS.rise(r, g, G)}</td>
              <td class="num s-sm">${ml("Sudden move (3%+)", "Sudden move of 3%+")}${PB.cell(g, G)}</td>
              <td class="slow s-x">${ml("Set-up and how low", "What is happening now, and how low it is")}<b>${L.dual(QG.SETUP[g.kind] || QG.SETUP.none)}</b><div class="small muted">${lowLines(g, f)}</div></td>
              ${g.change ? `<td class="s-tg small" colspan="2">${ml("Target range, stop", "Target price range, stop")}${newScale(g.change)}</td>` : `<td class="num s-tg">${ml("Target range", "Target price range")}${lvl(p.t1)} – ${lvl(p.t)}<div class="small"><b>${P(a, 1, true)} to ${P(b, 1, true)}</b></div><div class="small muted s-dk">${L("P", "chance")} ${P(g.od.p1, 0)} / ${P(g.od.pt, 0)}</div></td><td class="num s-x s-ph">${ml("P(target before stop)", "Chance to get there before the stop")}${P(g.od.p1, 0)} / ${P(g.od.pt, 0)}</td>
              ${sell ? `<td class="num s-st">${ml("Emergency stop", "Emergency stop (sell here)")}${lvl(sell.s)}<div class="small muted">${P(sell.s / p.e - 1, 1, true)}</div><div class="small muted s-dk">${L("sell rule on its page", "how to sell: see its page")}</div></td><td class="s-x s-ph">${ml("Selling", "When to sell")}${L("first close above the 5-day average, 5th day at the latest", "first close above its 5-day average, 5th day at the latest")}</td>`
                : `<td class="num s-st">${ml("Stop-loss", "Stop (sell here)")}${lvl(p.s)}<div class="small muted">${P(p.s / p.e - 1, 1, true)}</div><div class="small muted s-dk">${p.rr.toFixed(2)} : 1</div></td><td class="num s-x s-ph">${ml("Reward-to-risk", "Possible gain per 1 risked")}${p.rr.toFixed(2)}</td>`}`}${moreCell(r)}</tr>`; }).join("") || `<tr><td colspan="11" class="muted">${state.lab === "Buy" ? L("No security is a Buy today.", "Nothing is a Buy today.") : L("No security matches these filters.", "Nothing matches these choices.")}</td></tr>`}</tbody>
        </table></div>
        ${rows.length > state.sn ? `<p><button id="smore" class="btn">${L(`Show ${Math.min(50, rows.length - state.sn)} more (${(rows.length - state.sn).toLocaleString()} remaining)`, `Show ${Math.min(50, rows.length - state.sn)} more (${(rows.length - state.sn).toLocaleString()} left)`)}</button> <button id="sall" class="btn">${L(`Show all ${rows.length.toLocaleString()}`, `Show all ${rows.length.toLocaleString()}`)}</button></p>` : ""}
        <details class="small"><summary><b>${L("Column definitions", "What the columns mean")}</b></summary><ul>
          ${L.li("<b>Predicted next close:</b> estimate for the closing price of the day shown, the range that should hold it 8 times out of 10, and P(up). US names: the last price plus the average daily drift, and the part of a pre-market or after-hours move that usually lasts. Hong Kong names: what usually followed the last New York session. Direction is close to a coin flip in the US, slightly better in Hong Kong, where most of the move is already in the opening price. It takes no part in the score; tests and live record are on each security's page.", "<b>Predicted price, next trading day:</b> our estimate of the closing price on the day shown, the range it should end in 8 times out of 10, and the chance that it goes up. For US names it is the last price plus the small average rise of a day, and the part of a move before the opening or after the closing that usually lasts. For Hong Kong names it is what usually happened after such a day in New York. Up or down is close to a coin flip in the US and slightly better in Hong Kong, but there most of the move is already in the first price of the morning. The score doesn't use it; the tests and the real results are on each name's own page.")}
          ${L.li("<b>Up or down 3%+:</b> each stock's own chances to stand 3% or more higher (▲) or 3% or more lower (▼) at the close 5 trading days from now, before costs; the rest lies in between. How far is the stock's own number: it comes from the size of its and the market's recent moves and from results due, tested on years the formula had not seen. Which way is the usual split of its market, the same for every stock in it, because no sign we tested tells the direction of a single stock well. So a high ▲ comes with a high ▼: it means big moves and is no reason to buy. Funds show only the last line: their chances did not pass the test. Last line: the range that held 80% of the results. All of it is for holding 5 days; a Buy is sold by its own rule, with its own record.", "<b>Rise or drop in a week:</b> each share's own chances: out of 100 weeks like this one, how often it ends 3% or more higher (▲), 3% or more lower (▼), or in between, 5 trading days later and before costs. How far it may move is the share's own number: we work it out from how much the share and the whole market have moved lately, and from whether its results are due, and we tested it on years the formula had not seen. Which way is the usual split of its market, the same for every share in it, because nothing we tested tells the direction of one share well. So a high ▲ comes with a high ▼: it means big moves and is no reason to buy. Funds show only the last line, because their chances did not pass our test. Last line: 8 out of 10 ended between these two changes. All of this is for keeping it all 5 days; a Buy is sold by its own steps, and its record is on its page.")}
          ${L.li("<b>Sudden move</b> (something else: one single day, not the whole week): probability of at least one day that closes 3% or more lower (▼) or higher (▲) within 5 trading days. It comes from the size of the name's and the market's recent moves and from results due. Above 40% for a drop, or with 4 or more sudden drops in the last 20 trading days, a name can't be a Buy and is left out of the list.", "<b>Sudden drop or rise</b> (something else: one single day, not the whole week): the chance that at least one day within 5 trading days ends 3% or more lower (▼) or higher (▲). We work it out from how much the name and the whole market have moved lately, and from whether its results are due. Above 40% for a drop, or with 4 or more sudden drops in the last 20 trading days, it can't be a Buy and the list leaves it out.")}
          ${L.li("<b>Set-up:</b> the situation the probabilities are taken from, e.g. a pullback in a strong uptrend, a breakout, a decline, or none. <b>How low (0–10):</b> 5-day and 20-day return, RSI(14), distance to the 20-day moving average and to support; it earns at most 5 of the 100 points.", "<b>What is happening now:</b> the kind of moment, for example a short dip in a strong share, a breakout, a fall, or nothing special; the chances come from similar moments in the past. <b>How low (0–10):</b> the change over 5 and 20 trading days, the RSI gauge over 14 days (under 30 means it fell a lot), the distance from its 20-day average price and how close the nearest earlier low is; it earns 5 of the 100 points at most.")}
          ${L.li("<b>Score; change today:</b> below the score, the change since the update before (▲ up, ▼ down, = unchanged) and since the last close, and a small line of today's scores. <b>Price:</b> the last trade at the latest update, its change since the last close and its time on the exchange's clock.", "<b>Score; how it moved today:</b> under the score you see its change since the update before (▲ up, ▼ down, = no change) and since the last closing price, and a small line of today's scores. <b>Price now:</b> the latest trade at the last update, its change since the last closing price and its time on the exchange's clock.")}
          ${L.li("<b>US #1</b> under the label is the rank by score within its market today. It is only a position in the list; the label comes from the score.", "<b>US #1</b> under the label is its place by score in its own market today. It is only a place in the list; the label comes from the score.")}
          ${L.li("<b>1 year</b> under the name: the 1-year score (0–100) and rating for a holding period of about a year. For information only; it takes no part in the quick-trade score, its label or the order.", "<b>1 year</b> under the name: our score (0–100) and rating for keeping it about a year. It is only extra information and takes no part in the quick-trade score, its label or the order of the list.")}
          ${L.li("<b>Target range:</b> 1 to 2 ATR(14) above the price, the distance the price typically covers; not a forecast that it will.", "<b>Target price range:</b> 1 to 2 typical days' moves above today's price (measured over 14 days). It is how far the price often moves, not a promise that it will.")}
          ${L.li("<b>P(target before stop):</b> share of comparable past trades that reached the first and the second target before the stop, within 5 trading days.", "<b>Chance to get there before the stop:</b> how often comparable past trades reached the lower and the higher target before the stop, within 5 trading days.")}
          ${L.li("<b>Stop-loss:</b> 0.25 ATR below the nearest support, 1 to 2 ATR from the price. <b>Reward-to-risk:</b> (second target − price) ÷ (price − stop). A Buy shows its emergency stop instead, 3 ATR below the price; it is sold at the first close above its 5-day average, at the latest on the 5th day.", "<b>Stop:</b> sell there to limit the loss. It sits 0.25 of a typical day's move under the nearest earlier low, 1 to 2 typical days' moves from the price. <b>Possible gain for each 1 risked:</b> (higher target − price) ÷ (price − stop). A Buy shows its emergency stop instead, 3 typical days' moves below the price; it is sold at the end of the first day that closes above its 5-day average, at the latest on the 5th day.")}
        </ul></details>
        <p class="muted small">${L("Estimates to support a decision, not investment advice. The list changes every 5 minutes in trading hours.", "These are estimates to help you decide, not advice on what to buy. The list changes every 5 minutes in trading hours.")}</p>
      </div>
      <div class="card plain" id="q-how"><h2>${L("Methodology and updates", "How this works")}</h2>
        ${L.p("Every stock and ETF, ranked by one <b>quick-trade score</b> (0–100, higher is better): entry timing, relative strength, odds after costs, news and downside protection. Alongside: how low the price is, an estimated target range for the next 5 trading days, the probability of reaching it before the stop-loss, and each stock's own chances to end 3% or more higher or lower. The label is set only by the score: <b>Buy 65–100</b>, Watch 60–64, Avoid 0–59 (no quick trade now; not a view on holding for years). Buy must be earned in our test, and so far only US stocks have (not funds, not Hong Kong). There are at most 6 a day: the names with enough points that rose most over 12 months; the others stop at 64. Where past trades with 60 to 64 points made no money after costs, the table “Past results” says so.",
          "Every stock and ETF, best first, with one <b>quick-trade score</b> (0–100, higher is better): is now a good moment, is it one of the strong ones, how likely and big a gain is, the news, and how safe it is if things go wrong. Next to it: how low its price is now, how far it could rise in the next 5 trading days (the target range), the chance that it gets there before it hits the stop, and each share's own chances to end 3% or more higher or lower. The label comes only from the score: <b>Buy 65–100</b>, Watch 60–64, Avoid 0–59 (no quick trade now; it says nothing about keeping it for years). Buy must be earned in our test, and so far only US stocks have (not funds, not Hong Kong). There are at most 6 a day: the names with enough points that rose most over 12 months; the others stop at 64. Where past trades with 60 to 64 points made no money after costs, the table “Past results” says so.")}
        ${L.p("<b>What professionals look for:</b> not “low, so it must rise”, but a strong stock at a good moment, a planned exit, a limited loss, and odds slightly better than even after costs. Many Buys fail too: the test results on this page say how many.", "<b>What professionals look for:</b> not \"it is low, so it must go up\", but a strong share at a good moment, a planned exit, a limited loss, and a chance a little better than a coin flip after costs. Many Buys lose money too: the test results on this page say how many.")}
        <h3>${L("Status of the scores", "How new are these scores?")}</h3>
        <div class="ls-box" id="q-live"><div class="ls-top"><div class="ls-state">${LS.slot("HK")}${LS.slot("US")}</div></div>${LS.dayHTML(ref)}</div>
        ${L.p("Scores, targets and stops are recalculated every 5 minutes while a market trades, and once more from the official closing prices. Each row shows when its price is from and how the score moved today. Select a row for the full reasoning, the trade plan and the sources.", "Scores, targets and stops are worked out again every 5 minutes while a market trades, and once more from the official closing prices. Every row shows when its price is from and how its score moved today. Click a row for the full reasons, the plan and the sources.", "small muted")}
        <h3>${L("Buys and what is coming up", "Buys now, and what comes next")}</h3>
        ${ahead.length && S.isNum(le) ? L.p(`<b>Coming up:</b> the strongest pattern in our history is the US year-end rebound of the year's losers (stocks down 20% or more over 12 months, bought in the last 5 trading days of the year): on average ${P(le, 2)} better than comparable stocks, in ${lu} of ${ln} years, but only ${l2} in the last two. It opens at the close of ${QT.day(aday)}. At today's prices ${ab ? `${ab} would then be a Buy` : "none of them gets the Buy label, because this pattern has not earned it in our test"}; highest: ${names(ahead.slice(0, 6))}. Prices and news will change by then.`,
            `<b>Coming up:</b> the strongest pattern in our history comes around New Year in the US: shares that lost 20% or more in 12 months, bought in the last 5 trading days of the year, did ${P(le, 2)} better than similar shares on average, in ${lu} of ${ln} years, but only ${l2} in the last two. Those days start at the close of ${QT.day(aday)}. At today's prices ${ab ? `${ab} would then be a Buy` : "none of them gets the Buy label, because this pattern has not earned it in our test"}; the highest: ${names(ahead.slice(0, 6))}. Prices and news will change by then.`, "small") : ""}
        <details class="small" style="margin-top:10px"><summary><b>${L("How did these scores do in the past?", "How did these scores do in the past?")}</b></summary>${testTable(G)}</details>
        <details class="small"><summary><b>${L("Which well-known signals worked in our own history?", "Which famous signals really worked in our own history?")}</b></summary>${signalTable(G)}</details>
        <details class="small" id="q-sudden"><summary><b>${L("What causes sudden drops and rises (3% or more in a day)?", "What causes sudden drops and rises (3% or more in a day)?")}</b></summary>${PB.causes(G, ["US", "HK"])}</details>
        <details class="small"><summary><b>${L("Scoring methodology", "How the score works")}</b></summary>${QT.methodHTML(G)}</details>
        <div id="q-updates" class="notice small" style="margin:12px 0"><b>${L("Update schedule", "When this page updates")}</b></div>
      </div>`;
    const go = (sel, f) => { const el = document.getElementById(sel); if (el) f(el); };
    app.querySelectorAll("[data-m]").forEach((b) => b.onclick = () => { state.m = b.dataset.m; state.sn = 50; renderScore(app, d); });
    app.querySelectorAll("[data-t]").forEach((b) => b.onclick = () => { state.t = b.dataset.t; state.sn = 50; renderScore(app, d); });
    go("ssort", (el) => { el.onchange = () => { state.ssort = el.value; renderScore(app, d); }; });
    go("slab", (el) => { el.onchange = () => { state.lab = el.value; state.sn = 50; renderScore(app, d); }; });
    go("sday", (el) => { el.onchange = () => { state.day = el.value; state.sn = 50; renderScore(app, d); }; });
    go("srisk", (el) => { el.onclick = () => { state.risky = !state.risky; state.sn = 50; renderScore(app, d); }; });
    go("sboth", (el) => { el.onchange = () => { state.both = el.checked; state.sn = 50; renderScore(app, d); }; });
    app.querySelectorAll("[data-rec]").forEach((x) => { x.ontoggle = () => { state.rec[x.dataset.rec] = x.open; }; });
    app.querySelectorAll("[data-who]").forEach((x) => { x.ontoggle = () => { state.who[x.dataset.who] = x.open; }; });
    go("slev", (el) => { el.onchange = () => { state.lev = el.checked; renderScore(app, d); }; });
    go("smore", (el) => { el.onclick = () => { state.sn += 50; renderScore(app, d); }; });
    go("sall", (el) => { el.onclick = () => { state.sn = 1e6; renderScore(app, d); }; });
    wireRows(app, d);
  }
  function esc2(s) { return window.SITE.esc(s); }

  // how often each part of the page changes, with the latest and next times (Hong Kong's with New York time added)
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
    const day = (m) => (qd[m] && qd[m].day ? L.date(qd[m].day, { weekday: 1 }) : "–");
    if (!document.body.contains(el)) return;
    const hk = esc2(LV.whenText("HK", LV.nextUpdate("HK", null, st))), us = esc2(LV.whenText("US", LV.nextUpdate("US", null, st)));
    el.innerHTML = `<b>${L("Update schedule", "When this page updates")}</b><ul style="margin:6px 0 0">
      ${L.li(`<b>Live quotes</b> (“Now” and today's bars on stock charts): every <b>5 minutes</b> in regular trading, every <b>10</b> in US pre-market (04:00-09:30 New York time) and after-hours (16:00-20:00) trading; delayed, Hong Kong by at least 15 minutes. An open page picks up a new update some 30 to 60 seconds after it starts. Latest: Hong Kong ${last("HK")}; US ${last("US")}.`,
        `<b>Prices in "Now"</b> (and today's bars in the charts on each share's page): every <b>5 minutes</b> while a market trades, every <b>10</b> before the US opening (04:00-09:30 New York time) and after its close (16:00-20:00); a little late, and Hong Kong by at least 15 minutes. An open page gets each update by itself, some 30 to 60 seconds after it starts. Latest: Hong Kong ${last("HK")}; US ${last("US")}.`)}
      ${L.li(`<b>Quick-trade score, label, target range, stop-loss and odds</b>: recalculated with every one of these updates in regular trading, i.e. every <b>5 minutes</b> (Hong Kong 09:35–12:25 and 13:10–16:35 HKT, US 09:35–16:05 New York time), from the latest prices and the official company news (read again with each update). Fixed updates: <b>Hong Kong's lunch break</b> (12:00–13:00 HKT; the morning's last prices are in by about 12:20) and <b>12:00 New York time</b>. After each close they are recalculated once more from the official closing prices.`,
        `<b>Quick-trade score, label, target prices, stop and chances</b>: worked out again with every one of these updates while a market trades, so every <b>5 minutes</b> (Hong Kong 09:35–12:25 and 13:10–16:35 HKT, US 09:35–16:05 New York time), from the latest prices and the official company news (read again with each update). Two fixed updates: <b>Hong Kong's lunch break</b> (12:00–13:00 HKT; the last prices of the morning are in by about 12:20) and <b>12:00 New York time</b>. After each day's close they are worked out once more from the official closing prices.`)}
      ${L.li(`<b>Expected return, probability of a gain and volatility</b> (the 1-day to 1-week outlook): <b>once per trading day</b> per market, from closing prices, by the full update that starts after the close and completes about an hour later (company data such as new results follow about an hour after that). Next: Hong Kong ${hk}; US ${us}. Current data: closes of ${esc2(day("HK"))} (Hong Kong) and ${esc2(day("US"))} (US).`,
        `<b>Average result, chance of a gain and typical move</b> (the 1-day to 1-week outlook): <b>once a trading day</b> for each market, from that day's closing prices, by the full update that starts after the close and is ready about an hour later (company news such as new results follow about an hour after that). Next: Hong Kong ${hk}; US ${us}. Now from the closing prices of ${esc2(day("HK"))} (Hong Kong) and ${esc2(day("US"))} (US).`)}</ul>`;
  }

  async function page(app) {
    const d = await load();
    if (!d || !Array.isArray(d.rows) || !d.rows.length) {
      app.innerHTML = `<div class="card">${window.PAGECORE.gone("Quick-trade ranking", "The quick-trade list")}</div>`;
      return;
    }
    show(app, d);
    // the state above the list gets older although nothing new comes in; the timer ends with the page
    clearInterval(standTimer);
    standTimer = setInterval(() => { if (!document.body.contains(app)) { clearInterval(standTimer); return; } const e = document.getElementById("q-stand"), h = e && stands(); if (e && e._h !== h) { e._h = h; e.innerHTML = h; } }, 20000);
    if (window.LIVE) {   // the latest delayed prices, when the live feed has them, kept up to date while the page is open
      const fill = async (fresh) => {
        const got = [];
        for (const m of ["US", "HK"]) { if (window.SITE.painted) await window.SITE.painted(); got.push(await window.LIVE.quotes(m, fresh)); }      // the list is painted first
        LIVEQ = { US: got[0], HK: got[1] };
        if (fresh) { await LS.load(["US", "HK"], true); apply(d); }
        if (window.NEXTCLOSE) await window.NEXTCLOSE.load(["US", "HK"], fresh);
        if ((fresh || got.some(Boolean) || window.NEXTCLOSE) && document.querySelector(".qtable")) {
          const y = window.scrollY, open = [...app.querySelectorAll("details")].map((x) => x.open);
          show(app, d);
          app.querySelectorAll("details").forEach((x, i) => { if (open[i]) x.open = true; });
          window.scrollTo(0, y);
        }
      };
      if (quickWatch) quickWatch();
      quickWatch = window.LIVE.watch(() => { if (document.querySelector(".qtable")) fill(true); else { quickWatch(); quickWatch = null; } });
      fill(false);
    }
  }

  window.QUICK = { page, standLine, backtestTable, liveTable, order, noBuy, goodBoth, inOrder, quiet };
})();
