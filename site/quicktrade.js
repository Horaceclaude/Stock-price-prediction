/* The "Quick-trade check" card on a stock's page: is it a reasonable trade for 1 day to 1 week? The grade itself
   comes from site/quickgrade.js (the same file the nightly ranking uses), worked out here on this stock's own data;
   this file only shows it, sizes a position from the reader's account and risk, and updates the summary's
   "Is it good for a quick trade?" row. Nothing is sent anywhere; the account settings stay in this browser. */
(function () {
  "use strict";
  const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const isNum = (x) => typeof x === "number" && isFinite(x);
  const pct = (x, d = 1, sign = false) => (isNum(x) ? (sign && x > 0 ? "+" : "") + (x * 100).toFixed(d) + "%" : "–");
  const num = (x, d = 0) => (isNum(x) ? x.toLocaleString(undefined, { minimumFractionDigits: d, maximumFractionDigits: d }) : "–");
  const KEY = "qtAccount";
  const VERDICT = { "Reasonable trade": ["pill-total", "good"], Watch: ["pill-warn", "warn"], Avoid: ["pill-na", "bad"] };
  const LIGHT = { good: "🟢", warn: "🟠", bad: "🔴" };

  function account() {
    let a = {};
    try { a = JSON.parse(localStorage.getItem(KEY) || "{}") || {}; } catch (e) { a = {}; }
    return { amount: isNum(a.amount) && a.amount > 0 ? a.amount : 10000, currency: a.currency === "HKD" ? "HKD" : "USD",
             riskPct: isNum(a.riskPct) && a.riskPct > 0 && a.riskPct <= 0.05 ? a.riskPct : 0.01 };
  }
  function saveAccount(a) { try { localStorage.setItem(KEY, JSON.stringify(a)); } catch (e) { /* private mode */ } }
  async function getJSON(p) {
    try { const x = await fetch(p, { cache: "no-cache" }); return x.ok ? await x.json() : null; } catch (e) { return null; }
  }

  // one line on what each score saw
  function whyLines(g, r) {
    const f = g.facts, c = r.currency, M = window.METRICS;
    const P = (x) => M.price(r, x);
    const up = f.sma20prev != null && f.sma20 > f.sma20prev;
    return {
      liquidity: `a typical day trades ${c} ${num(f.turnover)}${c !== "USD" ? ` (about US$${num(f.turnoverUSD)})` : ""}; estimated gap between buyers and sellers ${pct(f.spread, 2)}${isNum(f.empty) ? `; ${pct(f.empty, 0)} of the last session's 5-minute slots had no trade` : ""}`,
      volatility: `a typical day's range (ATR 14) is ${pct(f.atrPct, 2)} of the price, ${isNum(f.costRatio) ? f.costRatio.toFixed(1) : "–"}× the ${pct(g.cost.roundTrip, 2)} it costs to buy and sell`,
      trend: `price ${pct(g.plan.entry / f.sma50 - 1, 1, true)} vs its 50-day average (${P(f.sma50)}); 20-day average ${f.sma20 > f.sma50 ? "above" : "below"} the 50-day and ${up ? "rising" : "falling"}; ${pct(f.ret20, 1, true)} over the last month; RSI ${num(f.rsi, 0)}`,
      levels: `stop: ${g.plan.stopWhy}; target: ${g.plan.targetWhy}`,
      events: g.events.length ? g.events.join("; ") : "no results expected and no ex-dividend pattern within the week (economic news is not covered)",
      reward: g.sim ? `${g.sim.rrNet.toFixed(1)} : 1 after costs; expected result ${pct(g.sim.ev, 2, true)} of the money put in (${g.sim.evR.toFixed(2)} × the risk)` : "no short-term model",
    };
  }

  function sizeHTML(g, r) {
    const a = account(), QG = window.QUICKGRADE, z = QG.size(g, r, { amount: a.amount, currency: a.currency, riskPct: a.riskPct });
    const c = r.currency;
    if (!z) return "";
    const fx = c !== a.currency ? `; ${a.currency === "USD" ? "US dollars" : "HK dollars"} converted at the HK dollar's peg, 7.8 per US dollar` : "";
    const res = z.shares > 0
      ? `Buy <b>${num(z.shares)} shares</b>${z.lot > 1 ? ` (${num(z.lots)} board lot${z.lots === 1 ? "" : "s"} of ${num(z.lot)})` : ""} for about ${c} ${num(z.notional)}: if the stop is hit you lose about <b>${c} ${num(z.risk)}</b>
         (your limit: ${c} ${num(z.budget)}, ${pct(a.riskPct, 1)} of the account${fx})${z.cashCapped ? ". The account's cash, not the risk limit, sets this size" : ""}.`
      : `<b>Not even one ${z.lot > 1 ? "board lot" : "share"} fits</b>: one ${z.lot > 1 ? `lot (${num(z.lot)} shares)` : "share"} risks about ${c} ${num(z.oneLotRisk)}, more than your limit of ${c} ${num(z.budget)}.`;
    return `<div class="controls fee-in qt-acc">
        <label>Account size<input data-qa="amount" type="number" min="0" step="1000" value="${a.amount}"></label>
        <label>in<select data-qa="currency"><option value="USD" ${a.currency === "USD" ? "selected" : ""}>US dollars</option><option value="HKD" ${a.currency === "HKD" ? "selected" : ""}>HK dollars</option></select></label>
        <label>Risk per trade (%)<input data-qa="risk" type="number" min="0.1" max="5" step="0.1" value="${+(a.riskPct * 100).toFixed(2)}"></label></div>
      <p class="small">${res} A gap through the stop (overnight news) can lose more than this.</p>`;
  }

  function cardHTML(g, g0, r) {
    const QG = window.QUICKGRADE, M = window.METRICS, c = r.currency, p = g.plan, s = g.sim;
    const [pill] = VERDICT[g.verdict] || ["pill-na"];
    const why = whyLines(g, r);
    const P = (x) => `${esc(c)} ${M.price(r, x)}`;
    const bar = (v) => `<span class="qt-bar"><span style="width:${(v * 10).toFixed(0)}%"></span></span>`;
    const head = g.verdict === "Reasonable trade" ? "It passes every condition below. That is not a promise: about half of such trades still lose."
      : g.verdict === "Watch" ? "Close, but not a trade yet: see what would need to change."
      : `Main reason: ${esc(g.main || "")}.`;
    return `<div class="card qt"><h2>⚡ Quick-trade check: 1 day to 1 week</h2>
      <p><span class="pill ${pill}" style="font-size:13px">${esc(g.verdict)}</span> <b style="font-size:18px">${g.score}/100</b> <span class="small">${head}</span></p>
      <p class="small muted">The trade checked: buy now (long only), then sell at the stop, at the target, or after 5 trading days, whichever comes first; every trading cost paid.${g0 !== g ? ` With your own trading costs; with the site's default costs it scores ${g0.score}/100 (${esc(g0.verdict)}), as on the Quick trades page.` : ""}</p>
      <div style="overflow:auto"><table class="small qt-subs"><tbody>
        ${Object.keys(QG.W).map((k) => `<tr><td><b>${esc(QG.NAMES[k])}</b><div class="muted">weight ${Math.round(QG.W[k] * 100)}%</div></td><td class="num" style="white-space:nowrap">${bar(g.subs[k])} ${g.subs[k].toFixed(1)}/10</td><td>${esc(why[k])}</td></tr>`).join("")}
      </tbody></table></div>
      <h3>The trade it would be</h3>
      <div style="overflow:auto"><table class="small"><tbody>
        <tr><td>Entry zone</td><td><b>${P(p.entryLo)} – ${P(p.entry)}</b></td><td class="muted">at or a little under the last close (${esc(g.asOf)}); don't chase it higher</td></tr>
        <tr><td>Stop-loss</td><td><b>${P(p.stop)}</b> (${pct(p.stop / p.entry - 1, 1, true)})</td><td class="muted">${esc(p.stopWhy)}</td></tr>
        <tr><td>Target</td><td><b>${P(p.target)}</b> (${pct(p.target / p.entry - 1, 1, true)})</td><td class="muted">${esc(p.targetWhy)}</td></tr>
        <tr><td>Reward : risk</td><td><b>${p.rr.toFixed(1)} : 1</b>${s ? `; after costs ${s.rrNet.toFixed(1)} : 1` : ""}</td><td class="muted">how far the target is, against how far the stop is</td></tr>
        ${s ? `<tr><td>In ${num(s.paths)} simulated weeks</td><td>target first <b>${pct(s.pTarget, 0)}</b>, stop first <b>${pct(s.pStop, 0)}</b>, neither <b>${pct(s.pNeither, 0)}</b></td><td class="muted">from the site's short-term model; "neither" = sold after 5 trading days</td></tr>
        <tr><td>Expected result after costs</td><td><b>${pct(s.ev, 2, true)}</b> of the money put in (${s.evR.toFixed(2)} × the risk)</td><td class="muted">the average over all those weeks; a real edge needs at least ${QG.EDGE_R.toFixed(2)} × the risk</td></tr>` : ""}
      </tbody></table></div>
      ${g.verdict === "Reasonable trade" ? `<h3>What would prove it wrong</h3><p class="small">A close below the stop (${P(p.stop)}), or no progress towards the target within 5 trading days: the model's small edge would have failed to show.</p>`
        : `<h3>What would need to change</h3><ul class="small">${(g.hard.length ? g.hard : []).concat(g.need).map((t) => `<li>${esc(t)}</li>`).join("")}</ul>`}
      <h3>Position size${g.verdict === "Reasonable trade" ? "" : " (if it qualifies)"}</h3>
      <div class="qt-size">${sizeHTML(g, r)}</div>
      <details class="small"><summary>How this grade works</summary>
        <p>Six scores out of 10, weighted into a total out of 100: liquidity 15%, volatility 15%, trend 15%, clear levels 15%, events 10%, reward for the risk 30%.
          The trade is played out on ${num(QG.PATHS)} possible next weeks from the site's own short-term model (the same as the Price simulator and When to sell, with the same tested volatility correction), with stops and targets filling as real orders do, gaps included.
          “Reasonable trade” needs every condition: an expected gain after costs of at least ${QG.EDGE_R.toFixed(2)} × the money at risk (smaller edges are within the model's own error), at least 1.5 : 1 after costs, liquidity and volatility scores of at least 6 and 5, an up-trend, no results due within the week, adequate confidence, and not a leveraged fund.
          Prices: the close of ${esc(g.asOf)}. Ex-dividend dates are guessed from past years, and economic news is not covered: check both before trading. Not investment advice.</p></details>
    </div>`;
  }

  async function render(el, r) {
    if (!el || !window.QUICKGRADE || !r || r.is_etf === undefined) return;
    const QG = window.QUICKGRADE, FE = window.FEES, fid = r.id.replace(":", "_");
    el.innerHTML = `<div class="card"><h2>⚡ Quick-trade check: 1 day to 1 week</h2><p class="small muted">Working it out…</p></div>`;
    const [P, I] = await Promise.all([getJSON("data/prices/" + fid + ".json"), getJSON("data/intraday/" + fid + ".json")]);
    const draw = () => {
      if (!document.body.contains(el)) return false;
      const user = FE && !FE.isDefault(r, FE.get(r)) ? FE.get(r) : null;
      let g0 = null, g = null;
      try {
        g0 = QG.grade(r, P, I, {});
        g = user ? QG.grade(r, P, I, { fees: { exchange: user.exchange, brokerage: user.brokerage, minComm: user.minComm, value: FE.tradeValue(r, user) } }) : g0;
      } catch (e) { g = null; }
      if (!g) { el.innerHTML = `<div class="card"><h2>⚡ Quick-trade check</h2><p class="small muted">Not enough price history or short-term model data for this one yet.</p></div>`; return true; }
      el.innerHTML = cardHTML(g, g0, r);
      // the summary's "Is it good for a quick trade?" row
      const row = document.getElementById("qt-row");
      if (row) {
        const lt = row.querySelector(".light"), ans = row.querySelector(".answer");
        if (lt) lt.textContent = LIGHT[(VERDICT[g.verdict] || [])[1]] || "🟠";
        if (ans) ans.textContent = `${g.verdict}: ${g.score}/100${g.verdict === "Reasonable trade" ? "" : g.verdict === "Watch" ? " — close, but no clear edge after costs yet" : g.main ? " — " + g.main : ""}`;
      }
      const box = el.querySelector(".qt-size");
      const bindAcc = () => box.querySelectorAll("[data-qa]").forEach((i) => { i.onchange = () => {
        const a = account(), v = (k) => box.querySelector(`[data-qa="${k}"]`);
        a.amount = Math.max(0, parseFloat(v("amount").value) || 0); a.currency = v("currency").value; a.riskPct = Math.min(0.05, Math.max(0.001, (parseFloat(v("risk").value) || 1) / 100));
        saveAccount(a); box.innerHTML = sizeHTML(g, r); bindAcc();
      }; });
      bindAcc();
      return true;
    };
    draw();
    // the reader's trading costs (Short-term outlook) change the grade: redraw
    if (el._qtFees) document.removeEventListener("fees:change", el._qtFees);
    el._qtFees = (e) => { if (!e.detail || e.detail.market === r.market) { if (!draw()) document.removeEventListener("fees:change", el._qtFees); } };
    document.addEventListener("fees:change", el._qtFees);
  }

  window.QTUI = { render };
})();
