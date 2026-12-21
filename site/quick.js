/* Quick trades: a ranking for holding a day to a week, built from each security's short-term numbers (the same
   numbers as the Short-term outlook table on its own page). Honest by design: it shows how often the expected gain
   is smaller than the trading cost, and how close to a coin flip short-term direction was in the site's own tests. */
(function () {
  "use strict";
  let DATA = null, LIVEQ = {}, quickWatch = null;
  const state = { h: "1", m: "ALL", t: "ALL", li: false, pos: false, ok: false, sort: "quick", n: 50 };
  const HLABEL = { "1": "next day", "3": "3 days", "5": "1 week" };
  const SORTS = {
    quick: ["Signal rank today (the Quick score: short-term signals)", (r) => (r.q == null ? -1 : r.q)],
    grade: ["Quick-trade score (best first)", (r) => (r.qg == null ? -1 : r.qg + (r.qr || 0) / 1000)],
    rise: ["Signal rank: biggest rise since yesterday", (r) => (r.dq == null ? -999 : r.dq)],
    exp: ["Best expected result after costs", (r, H) => r.h[H][0]],
    ratio: ["Best for the risk (expected ÷ typical move)", (r, H) => r.h[H][0] / r.h[H][2]],
    gain: ["Highest chance of a gain after costs", (r, H) => (r.h[H][1] == null ? -1 : r.h[H][1])],
    cost: ["Cheapest to buy and sell", (r) => -(r.rc == null ? 1 : r.rc)],
    calm: ["Calmest (smallest typical move)", (r, H) => -r.h[H][2]],
  };

  async function load() {
    if (DATA) return DATA;
    try { const r = await fetch("data/quick.json", { cache: "no-cache" }); DATA = r.ok ? await r.json() : null; } catch (e) { DATA = null; }
    // the quick-trade score of each security (scripts/quick_grades.js, with site/quickgrade.js)
    if (DATA && Array.isArray(DATA.rows)) {
      try {
        const r = await fetch("data/quick_grades.json", { cache: "no-cache" }), G = r.ok ? await r.json() : null;
        if (G && G.rows) { DATA.grades = G; for (const x of DATA.rows) { const g = G.rows[x.id]; if (g) { x.qg = g.g; x.qr = g.raw; x.qv = g.v; x.qm = (g.hard || [])[0] || (g.gates || [])[0] || (g.v === "Buy" ? "every Buy condition met" : ""); } } }
      } catch (e) { /* the ranking works without it */ }
    }
    return DATA;
  }

  // ------------------------------------------------------------------ Quick score (Eq 90): how reliable, in words
  // Two records, kept apart: the backtest (years the models had not seen, many weeks) and the live record (scores
  // archived each night, checked against what happened next). Win rates from fewer than 20 results are not shown.
  const pp = (x, d = 2) => (window.SITE.isNum(x) ? (x > 0 ? "+" : "") + (x * 100).toFixed(d) + "%" : "–");
  function backtestTable(q) {
    const S = window.SITE, M = window.METRICS, used = ["1", "3", "5"].filter((h) => (q.weights || {})[h] > 0);
    const rows = used.map((h) => {
      const t = ((q.tests || {})[h] || {}).top_decile;
      if (!t) return "";
      const ci = Array.isArray(t.net_ci95) ? `${pp(t.net_ci95[0])} to ${pp(t.net_ci95[1])}` : "after the next nightly update";
      return `<tr><td>${HLABEL[h]}</td><td class="num">${t.periods}</td><td class="num">${pp(t.gross_mean)}</td><td class="num"><b>${pp(t.net_mean)}</b></td>
        <td class="num">${ci}</td><td class="num">${M.rate(t.net_hit_rate, t.periods)}</td>
        <td class="num">${S.isNum(t.net_max_drawdown) ? pp(t.net_max_drawdown, 1) : "–"}</td><td class="num">${S.isNum(t.net_info_ratio_ann) ? t.net_info_ratio_ann.toFixed(2) : "–"}</td></tr>`;
    }).join("");
    if (!rows) return "";
    const t0 = ((q.tests || {})[used[0]] || {}), td = t0.top_decile || {};
    const span = td.first_date && td.last_date ? `${S.esc(td.first_date)} to ${S.esc(td.last_date)}` : S.esc(t0.test_years || "recent years");
    return `<p class="small"><b>Backtest, out of sample</b> (years the models had not seen: ${span}${S.isNum(td.n_universe) ? `; about ${Math.round(td.n_universe).toLocaleString()} securities ranked each week` : ""}).
        Buying the top 10% each week, compared with the average security:</p>
      <div style="overflow:auto"><table class="small qtrack"><thead><tr><th>Holding</th><th class="num">Tests (n)</th><th class="num">Avg vs universe, before costs</th><th class="num">After costs</th>
        <th class="num">After costs, 95% range</th><th class="num">Beat the average, after costs</th><th class="num">Max drawdown, after costs</th><th class="num" title="The Sharpe ratio of the return over the average security: average extra return divided by how much it varies, scaled to a year">Information ratio a year, after costs</th></tr></thead>
        <tbody>${rows}</tbody></table></div>`;
  }
  function liveTable(q) {
    const S = window.SITE, M = window.METRICS, lv = (q.live || {}).horizons || {};
    const first = (q.live || {}).first_day;
    if (!Object.keys(lv).length) return `<p class="small"><b>Live record</b> (forward, real time): starts with the first archived day${first ? " (" + S.esc(first) + ")" : ""}; every night's scores are kept and checked against what happened next.</p>`;
    const rows = Object.entries(lv).map(([h, v]) => {
      const n = v.days, few = !(n >= M.MIN_N);
      return `<tr><td>${HLABEL[h] || S.esc(h)}</td><td class="num">${n}</td><td class="num">${pp(v.gross_mean)}${few ? "*" : ""}</td><td class="num">${pp(v.net_mean)}${few ? "*" : ""}</td>
        <td class="num">${M.rate(v.net_hit_rate, n)}</td><td class="num">${few || !S.isNum(v.net_max_drawdown) ? "–" : pp(v.net_max_drawdown, 1)}</td><td class="num">${few || !S.isNum(v.net_info_ratio_ann) ? "–" : v.net_info_ratio_ann.toFixed(2)}</td></tr>`;
    }).join("");
    const anyFew = Object.values(lv).some((v) => !(v.days >= M.MIN_N));
    return `<p class="small"><b>Live record</b> (forward, real time, since ${S.esc(first || "–")}): the top 10% of each night's scores against the average security over the next days.</p>
      <div style="overflow:auto"><table class="small qtrack"><thead><tr><th>Holding</th><th class="num">Days (n)</th><th class="num">Avg vs universe, before costs</th><th class="num">After costs</th>
        <th class="num">Beat the average, after costs</th><th class="num">Max drawdown, after costs</th><th class="num" title="The Sharpe ratio of the return over the average security, scaled to a year">Information ratio a year, after costs</th></tr></thead>
        <tbody>${rows}</tbody></table></div>
      ${anyFew ? `<p class="small muted">* Fewer than ${M.MIN_N} results: too few to judge, so no win rates are shown and averages can swing a lot from day to day.</p>` : ""}`;
  }
  function reliability(q, name) {
    if (!q) return "";
    if (q.status !== "ok") return `<li><b>${name}:</b> no short-term signal passed its test on years it had not seen, so there is no Quick score tonight (better none than a made-up one).</li>`;
    const used = ["1", "3", "5"].filter((h) => (q.weights || {})[h] > 0);
    return `<li><b>${name}:</b> built from the ${used.map((h) => HLABEL[h]).join(", ")} model${used.length > 1 ? "s" : ""}.
      <div class="track-box">${backtestTable(q)}</div><div class="track-box live">${liveTable(q)}</div></li>`;
  }
  function drivers(qd) {
    return (qd || []).map(([t, up]) => `${up ? "▲" : "▼"} ${t}`).join("\n");
  }
  function qcell(r) {
    const S = window.SITE;
    if (r.q == null) return '<span class="muted">–</span>';
    const ch = r.dq == null || r.dq === 0 ? "" : ` <span class="${r.dq > 0 ? "pos" : "neg"} small">${r.dq > 0 ? "▲" : "▼"}${Math.abs(r.dq)}</span>`;
    return `<span class="qscore" title="${S.esc("Short-term rank " + r.q + "/100: how today's short-term signals rank it in its market (50 = average). Not a buy rating.\n" + drivers(r.qd))}"><b>${r.q}</b></span>${ch}`;
  }
  // a price with the decimals of the stock's price step (site/metrics.js)
  const qp = (r, v) => (window.METRICS && window.SITE.isNum(v) ? (r.c ? r.c + " " : "") + window.METRICS.listPrice(r, v) : window.SITE.money(v, r.c));
  function livecell(r) {
    const S = window.SITE, lq = LIVEQ[r.m], q = lq && lq.q[r.id], day = ((DATA.quick || {})[r.m] || {}).day;
    // newer than the closes the Quick score used: a later day, or the same day's after hours
    if (!q || (day && (q.date < day || (q.date === day && q.session !== "post")))) return '<span class="muted">–</span>';
    const ch = q.session === "post" && q.date === day ? (r.p > 0 ? q.price / r.p - 1 : q.extChange) : q.change;   // after hours: since the official close
    const lab = q.session === "pre" ? "Pre-market" : q.session === "post" ? "After hours" : "Live";
    return `<span title="${S.esc(lab + " at " + q.at + ", delayed" + (q.session === "post" && q.date === day ? "; change since today's close" : "; change since the last close"))}">${qp(r, q.price)} <span class="${S.cls(ch)}">${S.pct(ch, 1, true)}</span>${q.session !== "regular" ? ` <span class="tag">${q.session === "pre" ? "pre" : "AH"}</span>` : ""}</span>`;
  }

  // the Quick score card on a stock's own page
  function stockCard(el, r, mm) {
    if (!el) return;
    const S = window.SITE, q = (r.short_term || {}).quick_score, qa = (mm || {}).quick_score;
    if (!q || !S.isNum(q.score)) {
      el.innerHTML = r.is_etf ? `<div class="card"><h2>⚡ Quick score</h2><p class="small muted">ETFs have no Quick score: the short-term models behind it are trained on company shares. This fund's own short-term numbers (expected result after costs, typical move, 1-in-20 loss) are in the table below.</p></div>`
        : qa && qa.status && qa.status !== "ok" ? `<div class="card"><h2>⚡ Quick score</h2><p class="small muted">No Quick score tonight: ${S.esc(qa.status)}.</p></div>` : "";
      return;
    }
    const hist = (q.history || []).filter((x) => S.isNum(x[1]));
    const spark = hist.length >= 2 ? (() => {
      const W = 220, H = 44, n = hist.length;
      const pts = hist.map((x, k) => `${(k * W / (n - 1)).toFixed(1)},${(H - 4 - x[1] / 100 * (H - 8)).toFixed(1)}`).join(" ");
      return `<svg class="qspark" viewBox="0 0 ${W} ${H}" width="${W}" height="${H}" role="img" aria-label="Quick score over the last ${n} trading days"><line x1="0" x2="${W}" y1="${H / 2}" y2="${H / 2}" stroke="var(--border)" stroke-dasharray="3 3"/><polyline fill="none" stroke="var(--bar)" stroke-width="2" points="${pts}"/></svg>
        <div class="small muted">Last ${n} trading days: ${hist.map((x) => x[1]).join(" → ")}</div>`;
    })() : `<div class="small muted">The score's history builds up from ${S.esc(q.day)}, one point a trading day.</div>`;
    const ch = S.isNum(q.change) ? (q.change === 0 ? " (same as yesterday)" : ` <span class="${q.change > 0 ? "pos" : "neg"}">${q.change > 0 ? "▲" : "▼"} ${Math.abs(q.change)} since yesterday</span>`) : "";
    const byh = Object.entries(q.by_h || {}).map(([h, v]) => `${HLABEL[h]} <b>${v}</b>`).join(" · ");
    const M = window.METRICS, FE = window.FEES, net = {};
    for (const h of ["1", "3", "5"]) if (((r.short_term || {}).horizons || {})[h]) net[h] = FE ? FE.afterCosts(r, h).net : r.short_term.horizons[h].expected_net;
    const gate = M.quickGate(r, net), sn = M.signalToNoise(r);
    const volCtx = (f) => (f === "ivol_1m" || f === "vol_1m")
      ? ` (${f === "ivol_1m" ? "the stock's own moves only, last month" : "last month"}; total volatility forecast: ${S.pct(M.volFor(r, "5"), 0)} a year for the next week, ${S.pct(M.volYear(r), 0)} for the next year)` : "";
    el.innerHTML = `<div class="card"><h2>⚡ Short-term rank today: ${q.score}/100${ch}</h2>
      <p><b>${S.esc(M.rankText(q.score))}</b> — a cross-sectional rank, not a buy rating. It says how today's short-term signals rank <b>${S.esc(r.name)}</b> against the other securities in its market (50 is average, 90 the top 10% today),
        not whether it is likely to make money. It is recalculated every night from that day's closing prices.</p>
      ${gate.reasons.map((k, i) => `<p><span class="pill ${k === "negative" ? "pill-na" : "pill-warn"}">${S.esc(gate.texts[i])}</span>
        ${k === "negative" ? `<span class="small">Expected result after costs: ${["1", "3", "5"].filter((h) => S.isNum(net[h])).map((h) => `${HLABEL[h]} ${pp(net[h])}`).join(", ")} (with the trading costs set in the Short-term outlook).</span>`
          : `<span class="small">Confidence ${S.esc((r.scorecard || {}).confidence || "–")}, uncertainty ${S.esc((((r.scorecard || {}).uncertainty) || {}).level || "–")}: the edge is too small to tell from luck.</span>`}</p>`).join("")}
      ${sn ? `<p class="small"><b>Signal vs noise:</b> ${S.esc(sn.text)}.</p>` : ""}
      ${(q.drivers || []).length ? `<p class="small"><b>What moved it most today:</b></p><ul class="small qdrivers">${q.drivers.map((d) => `<li><span class="${d.up ? "pos" : "neg"}">${d.up ? "▲ raises" : "▼ lowers"}</span> the rank: ${S.esc(d.text)}${S.esc(volCtx(d.f))}</li>`).join("")}</ul>` : ""}
      ${byh ? `<p class="small">By holding period: ${byh}</p>` : ""}
      ${spark}
      <ul class="small">${reliability(qa, r.market === "HK" ? "Hong Kong" : "United States")}</ul>
      <p class="small muted">A high rank tilts the odds a little; it is not a sure thing. Over a few days most of a price's move is random, and buying and selling costs are certain: check “Expected return after costs” in the Short-term outlook below, especially in Hong Kong (stamp duty).</p></div>`;
    if (!el._feesBound) {      // the gate follows the trading costs the reader sets
      el._feesBound = true;
      const h = (e) => { if (!document.body.contains(el)) { document.removeEventListener("fees:change", h); return; } if (e.detail && e.detail.market === r.market) stockCard(el, r, mm); };
      document.addEventListener("fees:change", h);
    }
  }

  function accuracyText(d, H) {
    const S = window.SITE, acc = d.accuracy || {};
    const part = (m, name) => {
      const a = (acc[m] || {})[H];
      if (!a) return "";
      const dir = S.isNum(a.direction) ? `picked correctly whether a security would beat or lag the average one <b>${S.pct(a.direction, 1)}</b> of the time`
        : "had no tested view";
      const w = S.isNum(a.weight) && a.weight > 0 ? `the forecasts lean on it ${S.pct(a.weight, 0)}` : "the forecasts don't use it (it couldn't prove itself), so they rest on the normal market return";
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
    // ETFs have no Quick score: a list without any falls back to the expected result after costs
    const noScore = (state.sort === "quick" || state.sort === "rise") && !rows.some((r) => r.q != null);
    const key = SORTS[noScore ? "exp" : state.sort][1];
    rows.sort((a, b) => key(b, H) - key(a, H));
    // ranking by the average result favours the bumpiest stocks: say so when it happens
    const med = (xs) => { const v = xs.filter(S.isNum).sort((a, b) => a - b); return v.length ? v[Math.floor(v.length / 2)] : NaN; };
    const topSig = med(rows.slice(0, 20).map((r) => r.h[H][2])), allSig = med(d.rows.filter((r) => r.h[H] && (state.li || !r.li)).map((r) => r.h[H][2]));
    const bumpy = state.sort === "exp" && rows.length >= 20 && topSig > 1.5 * allSig
      ? `<p class="small"><b>Note:</b> the top of this list is mostly very bumpy securities. The top 20 typically move about ±${S.pct(topSig, 1)} over this period, ${(topSig / allSig).toFixed(1)}× as much as the typical security (±${S.pct(allSig, 1)}). Bigger swings lift the average result, but they also make the losses bigger and the result less certain. To weigh both, sort by “Best for the risk”.</p>` : "";
    const tab = (attr, v, txt, on) => `<button data-${attr}="${v}" class="${on ? "on" : ""}">${txt}</button>`;
    const tag = (r) => (r.t === "ETF" ? ' <span class="tag">ETF</span>' : "") +
      (r.li ? ` <span class="tag warn">${S.isNum(r.lv) ? (r.lv > 0 ? r.lv + "× daily" : "−" + Math.abs(r.lv) + "× daily") : "leveraged"}</span>` : "") +
      (r.cc ? ' <span class="tag warn">covered call</span>' : "");
    const edge = (e, s) => e > 0 ? `1/${Math.max(1, Math.round(s / e)).toLocaleString()}` : "–";
    app.innerHTML = `
      <div class="card plain"><h2>Quick trades: a ranking for holding a day to a week</h2>
        <p>For every stock and ETF, the site works out what usually happens if you buy now and sell after the next trading day, 3 trading days or a week:
        the <b>expected result after trading costs</b>, the <b>chance of a gain</b> and how much the price <b>typically moves</b>. These are the same numbers as the
        “Short-term outlook” table on each stock's page.</p>
        <div class="notice small" style="margin:10px 0 0"><b>⚡ Quick score: a short-term rank (0-100), new every trading day — not a buy rating.</b> Each night the short-term models are re-trained, tested on years they had not seen,
          and every security is ranked by today's signals (last day's, week's and month's moves, unusual volume, overnight and daytime returns, recent results...).
          50 = average, 90 = the top 10% today; ▲/▼ = change since yesterday; point at a score to see what moved it. Company shares only (no score for ETFs). How reliable it has been:
          <ul style="margin:6px 0">${reliability((d.quick || {}).US, "United States")}${reliability((d.quick || {}).HK, "Hong Kong")}</ul></div>
        <div class="notice small" style="margin:10px 0 0"><b>Read this first.</b> Over a day or a week, prices move mostly at random. In tests on ${esc2(((d.accuracy.US || {})[H] || {}).years || "recent years")} the site's short-term model:
          <ul style="margin:6px 0">${accuracyText(d, H)}</ul>
          50% would be a coin flip. Trading costs, on the other hand, are certain. So treat this list as “where the odds are least bad”, not as tips, never borrow
          for it, and check each stock's page (its leverage check and its 1-in-20 loss) before you trade.</div></div>
      <div class="card">
        <div id="q-updates" class="notice small" style="margin:0 0 12px"><b>When this page updates</b></div>
        <div class="tabs">${tab("h", "1", "Next trading day", H === "1")}${tab("h", "3", "3 trading days", H === "3")}${tab("h", "5", "1 week", H === "5")}</div>
        <div class="tabs">${tab("m", "ALL", "All markets", state.m === "ALL")}${tab("m", "US", "United States", state.m === "US")}${tab("m", "HK", "Hong Kong", state.m === "HK")}</div>
        <div class="tabs">${tab("t", "ALL", "Stocks and ETFs", state.t === "ALL")}${tab("t", "S", "Stocks", state.t === "S")}${tab("t", "ETF", "ETFs", state.t === "ETF")}</div>
        <div class="controls">
          <label>Sort by<select id="qsort">${Object.entries(SORTS).map(([k, v]) => `<option value="${k}" ${k === state.sort ? "selected" : ""}>${v[0]}</option>`).join("")}</select></label>
          <label class="check"><span><input type="checkbox" id="qpos" ${state.pos ? "checked" : ""}> Only show an expected gain after costs</span></label>
          <label class="check"><span><input type="checkbox" id="qli" ${state.li ? "checked" : ""}> Include leveraged and inverse ETFs</span></label>
          ${d.grades ? `<label class="check"><span><input type="checkbox" id="qok" ${state.ok ? "checked" : ""}> Only “Buy” (quick-trade score 70 or more)</span></label>` : ""}
        </div>
        ${d.grades ? (() => { const c = d.grades.counts || {};
          return `<p class="small"><b>Quick-trade score</b> (1 day to 1 week, out of 100, higher is better; long trades only). The label comes only from the score: <b>Buy 70–100</b>, Watch 50–69, Avoid 0–49. Today:
            <b>${(c.Buy || 0).toLocaleString()}</b> Buy, ${(c.Watch || 0).toLocaleString()} Watch, ${(c.Avoid || 0).toLocaleString()} Avoid.
            ${!c.Buy ? "None reaches 70 today: a score is held at 69 unless there is at least 80% confidence that the trade's expected value after costs is positive (both ways it is measured) and that it beats the average stock, the reward is at least 1.5 times the risk, no results are due within the week and a person has checked the news. The site doesn't force a pick." : "A Buy is still a bet, not a promise: even trades that pass every condition often hit the stop."}
            Each stock's page shows its five part scores, the trade's levels, the chances from past weeks and what would need to change.</p>`; })() : ""}
        <p class="small"><b>${positive.toLocaleString()}</b> of ${total.toLocaleString()} securities have an expected gain after costs for “${esc2(label)}”.
          ${state.li ? ' <span class="neg">Leveraged and inverse ETFs move 2–3× as much and reset every day: built for single-day trades, and losses add up fast.</span>' : ""}</p>
        ${bumpy}
        ${noScore ? `<p class="small"><b>ETFs have no Quick score</b> (the short-term models behind it are trained on company shares), so this list is sorted by the expected result after costs.</p>` : ""}
        ${(() => { const mv = rows.filter((r) => r.dq != null && r.dq !== 0);
          if (mv.length < 6) return "";
          const up = mv.slice().sort((a, b) => b.dq - a.dq).slice(0, 4), dn = mv.slice().sort((a, b) => a.dq - b.dq).slice(0, 4);
          const chip = (r) => `<a href="#/stock/${encodeURIComponent(r.id)}" class="chip">${S.esc(r.s)} <span class="${r.dq > 0 ? "pos" : "neg"}">${r.dq > 0 ? "▲" : "▼"}${Math.abs(r.dq)}</span> → ${r.q}</a>`;
          return `<p class="small"><b>Biggest Quick score changes since yesterday:</b> ${up.map(chip).join(" ")} · ${dn.map(chip).join(" ")}</p>`; })()}
        ${Object.values(LIVEQ).some(Boolean) ? `<p class="small muted"><b>Now</b> = the latest price from the live feed (refreshed every 5 minutes in trading hours and every 10 in the US pre-market and after hours, delayed${state.m !== "US" ? "; Hong Kong at least 15 minutes" : ""}; this page updates by itself). The Quick score itself uses closing prices: the full update after each close (16:40 HKT, 16:25 New York time) recalculates it.</p>` : ""}
        <div style="overflow:auto"><table class="qtable">
          <thead><tr><th class="num">#</th><th>Name</th>${d.grades ? '<th class="num" title="Quick-trade score for 1 day to 1 week (0-100, higher is better) and its label, which comes only from the score: Buy 70-100, Watch 50-69, Avoid 0-49. Point at it for the main reason.">Quick-trade score</th>' : ""}<th class="num" title="A different number: the short-term models\' rank of this security against the rest of its market today (0-100, 50 = average), and the change since yesterday. A rank, not a score for a trade: a rank of 100 can still be a poor trade after costs.">Signal rank (Quick score)</th><th class="opt">Market</th><th class="num opt">Price</th><th class="num opt">Now</th><th class="opt" title="The site's long-term rating (months to years), a different question from a quick trade.">Long-term rating</th>
            <th class="num">Expected after costs</th><th class="num opt">On 10,000</th><th class="num">Chance of a gain</th>
            <th class="num">Typical move (±)</th><th class="num opt">Edge vs noise</th><th class="num">1-in-20 loss</th><th class="num opt">Cost to buy and sell</th></tr></thead>
          <tbody>${rows.slice(0, state.n).map((r, i) => {
            const [e, g, s, v, res] = r.h[H];
            return `<tr class="click" data-id="${S.esc(r.id)}"><td class="num muted">${i + 1}</td>
              <td><b>${S.esc(r.s)}</b>${tag(r)} <span class="muted">${S.esc(r.n)}</span>${res ? ' <span title="A results announcement is expected in this period: extra risk">📅</span>' : ""}</td>
              ${d.grades ? `<td class="num qg" title="${S.esc(r.qm || "")}">${r.qg == null ? '<span class="muted">–</span>' : `<b>${r.qg}</b> <span class="tag${r.qv === "Avoid" ? " warn" : r.qv === "Buy" ? " good" : ""}">${S.esc((r.qv || "").toLowerCase())}</span>`}</td>` : ""}<td class="num">${qcell(r)}</td>
              <td class="opt">${S.esc(r.m)}</td><td class="num opt">${qp(r, r.p)}</td><td class="num opt">${livecell(r)}</td><td class="opt">${S.badge(S.growthOn() && r.rt2 ? r.rt2 : r.rt)}</td>
              <td class="num ${S.cls(e)}"><b>${S.pct(e, 2, true)}</b></td><td class="num opt ${S.cls(e)}" title="${S.esc(r.c)}">${e > 0 ? "+" : ""}${S.num(10000 * e, 2)}</td>
              <td class="num">${S.pct(g, 0)}</td><td class="num">±${S.pct(s, 1)}</td><td class="num opt">${edge(e, s)}</td>
              <td class="num neg">${S.pct(v, 1)}</td><td class="num opt">${S.pct(r.rc, 2)}</td></tr>`;
          }).join("") || `<tr><td colspan="15" class="muted">${state.ok ? "No security scores 70 or more on the quick-trade score today." : "Nothing matches these filters."}</td></tr>`}</tbody>
        </table></div>
        ${rows.length > state.n ? `<p><button id="qmore" class="more">Show ${Math.min(50, rows.length - state.n)} more (${(rows.length - state.n).toLocaleString()} left)</button></p>` : ""}
        <p class="small muted phone-only">On a phone some columns are hidden; turn the phone sideways or use a computer to see them all.</p>
        <details class="small"><summary><b>What the columns mean</b></summary><ul>
          <li><b>Quick score:</b> today's rank of the security's short-term signals within its market, 0-100 (50 = average); ▲/▼ is the change since yesterday. Point at it to see the signals that moved it most. <b>Now</b> is the latest delayed price from the live feed, when there is one newer than the last close.</li>
          <li><b>Expected after costs:</b> the average result of buying now and selling at the end of the period, after the price gap and fees (and Hong Kong stamp duty on shares). <b>On 10,000</b> is the same in money, in the stock's own currency: USD for US, HKD for Hong Kong.</li>
          <li><b>Chance of a gain:</b> how often that trade ends with more money than it started, after costs. It can be under 50% even when the expected result is positive: slightly more than half of such trades end a little down, and a few bigger gains lift the average.</li>
          <li><b>Typical move:</b> how far the price usually swings up or down over the period.</li>
          <li><b>Edge vs noise:</b> the expected gain as a share of the typical move. “1/40” means the random swing is about 40 times bigger than the expected gain.</li>
          <li><b>1-in-20 loss:</b> a bad case: about 1 trade in 20 loses this much or more.</li>
          <li><b>Quick-trade score:</b> out of 100 for buying now and selling within a week (at a stop, at a target, or after 5 trading days), higher is better: liquidity 15%, volatility 15%, trend and momentum 20%, news and events 15%, reward for the risk 35%. The chances come from what really happened in about 5 years of past weeks in the same situation. Labels come only from the score (Buy 70–100, Watch 50–69, Avoid 0–49), so a higher score never has a worse label. Point at a score for its main reason.</li>
          <li><b>Signal rank:</b> a different number, the short-term models' rank against the rest of the market (50 = average). It is not a trade score: a rank of 100 can still be a poor trade after costs.</li>
          <li><b>Cost to buy and sell:</b> the estimated price gap plus fees for one round trip. 📅 = a results announcement is expected during the period.</li>
        </ul></details>
        <p class="muted small">Not investment advice. The ranking changes every night. How accurate each holding period has been: <a href="#/track">Track record</a>.</p>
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
    const el = document.getElementById("q-updates"), L = window.LIVE;
    if (!el || !L) return;
    const st = await L.status(), ms = (st && st.markets) || {}, qd = (DATA && DATA.quick) || {};
    const last = (m) => {
      const u = ms[m] && ms[m].updated;
      if (!u) return "–";
      const t = new Date(u).getTime(), ago = Math.max(0, Math.round((Date.now() - t) / 60000));
      return esc2(L.clock(t / 1000, m)) + (ago < 90 ? ` (${ago < 1 ? "just now" : ago + " min ago"})` : "");
    };
    const day = (m) => (qd[m] && qd[m].day ? new Date(qd[m].day + "T12:00:00Z").toLocaleDateString("en-GB", { weekday: "short", day: "numeric", month: "short", timeZone: "UTC" }) : "–");
    if (!document.body.contains(el)) return;
    el.innerHTML = `<b>When this page updates</b><ul style="margin:6px 0 0">
      <li><b>Prices in “Now”</b> (and the charts' bars for today on each stock's page): every <b>5 minutes</b> while a market trades, every <b>10</b> in the US
        pre-market (04:00-09:30 New York time) and after hours (16:00-20:00); delayed, Hong Kong by at least 15 minutes. This page checks for new prices
        about every 90 seconds by itself. Latest: Hong Kong ${last("HK")}; US ${last("US")}.</li>
      <li><b>Quick score, expected result, chance of a gain and typical move</b>: <b>once a trading day</b> for each market, from that day's closing prices,
        by the full update that starts after the close and is ready about an hour later (company data such as new results follow about an hour after
        that). Next: Hong Kong ${esc2(L.whenText("HK", L.nextUpdate("HK")))}; US ${esc2(L.whenText("US", L.nextUpdate("US")))}.
        Now from the close of ${esc2(day("HK"))} (Hong Kong) and ${esc2(day("US"))} (US).</li></ul>`;
  }

  async function page(app) {
    const d = await load();
    if (!d || !Array.isArray(d.rows) || !d.rows.length) {
      app.innerHTML = `<div class="card"><h2>Quick trades</h2><p class="muted">The quick-trade ranking appears after the next nightly update.</p></div>`;
      return;
    }
    if (!d.rows.some((r) => r.q != null) && state.sort === "quick") state.sort = "exp";   // data from before the Quick score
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

  window.QUICK = { page, stockCard, backtestTable, liveTable };
})();
