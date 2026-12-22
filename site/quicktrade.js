/* The "Quick-trade check" card on a stock's page: is it a good trade for 1 day to 1 week? The score and its numbers
   come from the nightly build (scripts/quick_grades.js with site/quickgrade.js, the same as the Quick trades page);
   this file shows them, prices the trade again with the reader's own trading costs when they set some, sizes a
   position from the reader's account and risk, and updates the summary's "Is it good for a quick trade?" row.
   Nothing is sent anywhere; the account settings stay in this browser. */
(function () {
  "use strict";
  const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const isNum = (x) => typeof x === "number" && isFinite(x);
  const pct = (x, d = 1, sign = false) => (isNum(x) ? (sign && x > 0 ? "+" : "") + (x * 100).toFixed(d) + "%" : "–");
  const num = (x, d = 0) => (isNum(x) ? x.toLocaleString(undefined, { minimumFractionDigits: d, maximumFractionDigits: d }) : "–");
  const sgn = (x, d = 2) => (isNum(x) ? (x >= 0 ? "+" : "−") + Math.abs(x).toFixed(d) : "–");
  const KEY = "qtAccount";
  const LABEL = { Buy: ["pill-total", "good"], Watch: ["pill-warn", "warn"], Avoid: ["pill-na", "bad"] };
  const LIGHT = { good: "🟢", warn: "🟠", bad: "🔴" };
  let GRADES = null;

  function account() {
    let a = {};
    try { a = JSON.parse(localStorage.getItem(KEY) || "{}") || {}; } catch (e) { a = {}; }
    return { amount: isNum(a.amount) && a.amount > 0 ? a.amount : 10000, currency: a.currency === "HKD" ? "HKD" : "USD",
             riskPct: isNum(a.riskPct) && a.riskPct > 0 && a.riskPct <= 0.05 ? a.riskPct : 0.01 };
  }
  function saveAccount(a) { try { localStorage.setItem(KEY, JSON.stringify(a)); } catch (e) { /* private mode */ } }
  async function grades() {
    if (GRADES) return GRADES;
    try { const x = await fetch("data/quick_grades.json", { cache: "no-cache" }); GRADES = x.ok ? await x.json() : null; } catch (e) { GRADES = null; }
    return GRADES;
  }

  // the nightly row, priced with a set of costs (the site's defaults, or the reader's)
  function priced(row, cost) {
    const QG = window.QUICKGRADE, e = row.est;
    const est = e ? { mean: e.m, sd: e.sd, pt: e.pt, ps: e.ps, pn: e.pn, Rt: e.rt, Rs: e.rs, Rn: e.rn, n: e.n, nPool: e.np, w: e.w, zse: e.zse,
                      edge: e.edge ? { mean: e.edge.m, sd: e.edge.sd, poolMean: e.edge.pm } : null } : null;
    const nw = { score: row.news.s, items: row.news.items || [], resultsInWindow: !!row.news.rw, checked: row.news.ch };
    const f = QG.finish({ E: row.plan.e, S: row.plan.s, T: row.plan.t, atrPct: row.f.atrp, L: row.sub.liquidity, Tr: row.sub.trend, lev: !!row.lev, hard: row.hard || [] }, est, nw, cost);
    return Object.assign(f, { plan: { entry: row.plan.e, entryLo: row.plan.lo, stop: row.plan.s, target: row.plan.t, rr: row.plan.rr, stopWhy: row.plan.sw, targetWhy: row.plan.tw },
                              cost, est, news: nw });
  }

  function whyLines(g, row, r) {
    const QG = window.QUICKGRADE, f = row.f, c = r.currency, e = row.est || {}, ed = e.edge || {};
    return {
      liquidity: `a typical day trades ${c} ${num(f.to)}${c !== "USD" ? ` (about US$${num(f.tousd)})` : ""}; estimated gap between buyers and sellers ${pct(f.sp, 2)}${isNum(f.em) ? `; ${pct(f.em, 0)} of the last session's 5-minute slots had no trade` : ""}`,
      volatility: `a typical day's range (ATR 14) is ${pct(f.atrp, 2)} of the price, ${isNum(g.costRatio) ? g.costRatio.toFixed(1) : "–"}× the ${pct(g.cost.roundTrip, 3)} it costs to buy and sell (best: 1.5–4%, and at least 5× the cost)`,
      trend: (() => {
        const M = ((GRADES || {}).model || {})[r.market] || {}, mk = r.market === "HK" ? "Hong Kong" : r.market;
        const chartTxt = `now in a ${QG.stateText(row.tr.st)}, where this same trade did ${sgn(ed.pm, 3)} × the risk against the average ${r.market} share in past weeks`;
        if (row.tr.mu && isNum(row.tr.me)) {
          const pts = 0.2 * (row.sub.trend - row.tr.cs);
          return `half this chart state's record (${chartTxt}); half the site's short-term model: today's forecast gives an expected edge of ${sgn(row.tr.me, 3)} × the risk over the average ${r.market} share, before costs, which ${pts >= 0 ? "adds" : "takes"} ${Math.abs(pts).toFixed(1)} point${Math.abs(pts) >= 0.95 && Math.abs(pts) < 1.05 ? "" : "s"} ${pts >= 0 ? "to" : "from"} the total${(row.tr.md || []).length ? ` (moved most by: ${row.tr.md.map(([t, up]) => `${up ? "▲" : "▼"} ${t}`).join("; ")})` : ""}`;
        }
        const why = row.tr.mr == null ? (r.is_etf ? ". ETFs have no short-term model forecast" : "")
          : `. The short-term model doesn't count in ${mk} tonight: in years it had not seen, its top 10% did not clearly beat the average share after costs${isNum(M.confidence) ? ` (${M.confidence < 0.005 ? "under 1" : Math.round(100 * M.confidence)}% confidence; 80% needed)` : ""}`;
        return `this chart state's record: ${chartTxt}${why}`;
      })(),
      news: (g.news.items.length ? g.news.items.map((it) => `${it.date ? it.date + ": " : ""}${it.title || it.why}${isNum(it.effect) ? ` (${sgn(it.effect, 0)})` : ""}`).join("; ") : "no results due and no ex-dividend pattern this week") +
            (g.news.checked === "web" ? "" : ". Only the site's own data was checked (results dates estimated from past reports, past ex-dividend weeks): read today's headlines before trading"),
      reward: `the lower of two scores: ${isNum(g.rrNet) ? g.rrNet.toFixed(2) : "–"} : 1 after costs → ${Math.round(g.rwRR)} (0.5 : 1 = 0, 1.5 : 1 = 50, 2.5 : 1 = 100), and the lower expected value, ${sgn(g.evLow, 3)} × the risk after costs → ${Math.round(g.rwEV)} (−0.25 = 0, 0 = 50, +0.25 = 100)`,
    };
  }

  function sizeHTML(g, r) {
    const a = account(), QG = window.QUICKGRADE, gap = g.est && isNum(g.est.Rs) ? Math.max(1, -g.est.Rs) : 1;
    const z = QG.size(g, r, { amount: a.amount, currency: a.currency, riskPct: a.riskPct }, gap);
    const c = r.currency;
    if (!z) return "";
    const fx = c !== a.currency ? `; ${a.currency === "USD" ? "US dollars" : "HK dollars"} converted at the HK dollar's peg, 7.8 per US dollar` : "";
    const res = z.shares > 0
      ? `Buy <b>${num(z.shares)} shares</b>${z.lot > 1 ? ` (${num(z.lots)} board lot${z.lots === 1 ? "" : "s"} of ${num(z.lot)})` : ""} for about ${c} ${num(z.notional)}: a clean stop-out loses about ${c} ${num(z.riskClean)}; an average past stop-out, gaps included (${z.gap.toFixed(2)}× the planned loss), about <b>${c} ${num(z.risk)}</b>
         (your limit: ${c} ${num(z.budget)}, ${pct(a.riskPct, 1)} of the account${fx})${z.cashCapped ? ". The account's cash, not the risk limit, sets this size" : ""}.`
      : `<b>Not even one ${z.lot > 1 ? "board lot" : "share"} fits</b>: one ${z.lot > 1 ? `lot (${num(z.lot)} shares)` : "share"} risks about ${c} ${num(z.oneLotRisk)}, more than your limit of ${c} ${num(z.budget)}.`;
    return `<div class="controls fee-in qt-acc">
        <label>Account size<input data-qa="amount" type="number" min="0" step="1000" value="${a.amount}"></label>
        <label>in<select data-qa="currency"><option value="USD" ${a.currency === "USD" ? "selected" : ""}>US dollars</option><option value="HKD" ${a.currency === "HKD" ? "selected" : ""}>HK dollars</option></select></label>
        <label>Risk per trade (%)<input data-qa="risk" type="number" min="0.1" max="5" step="0.1" value="${+(a.riskPct * 100).toFixed(2)}"></label></div>
      <p class="small">${res} A big gap through the stop (overnight news) can still lose more than this.</p>`;
  }

  // the one quick-trade rating in the page header: score, label, and the question it answers
  function ringHTML(g) {
    const LAB = { Buy: "var(--good)", Watch: "#E3A72F", Avoid: "#9AA5A3" }, col = LAB[g.label] || "var(--bar)";
    const rr = 50, c = 2 * Math.PI * rr, f = Math.max(0, Math.min(1, g.score / 100));
    return `<a href="#qt-card" title="Quick-trade score for 1 day to 1 week (0-100, higher is better). The label comes only from the score: Buy 70-100, Watch 50-69, Avoid 0-49.">
      <svg class="score-ring" viewBox="0 0 120 120" role="img" aria-label="Quick-trade score ${g.score} of 100">
        <circle cx="60" cy="60" r="${rr}" fill="none" stroke="var(--border)" stroke-width="10"/>
        <circle cx="60" cy="60" r="${rr}" fill="none" stroke="${col}" stroke-width="10" stroke-linecap="round" stroke-dasharray="${(c * f).toFixed(1)} ${c.toFixed(1)}" transform="rotate(-90 60 60)"/>
        <text x="60" y="68" text-anchor="middle" font-size="28" font-weight="700" fill="var(--text-primary)">${g.score}</text></svg></a>
      <div class="muted small">Quick trade, 1 day to 1 week</div>
      <div class="small"><span class="pill ${(LABEL[g.label] || ["pill-na"])[0]}">${esc(g.label)}</span></div>`;
  }

  function headline(g) {
    if (g.label === "Buy") return "Every Buy condition is met. That is not a promise: even such trades often hit the stop.";
    if (g.hard.length) return `Held at 49 or less: ${esc(g.hard[0])}.`;
    if (g.cap) return `Held at 69 (raw ${g.raw}): ${esc(g.gates[0] || "")}.`;
    return g.gates.length ? `Not a Buy: ${esc(g.gates[0])}.` : "";
  }

  function cardHTML(g, g0, row, r) {
    const QG = window.QUICKGRADE, M = window.METRICS, c = r.currency, p = g.plan, e = g.est || {};
    const [pill] = LABEL[g.label] || ["pill-na"];
    const why = whyLines(g, row, r);
    const P = (x) => `${esc(c)} ${M.price(r, x)}`;
    const bar = (v) => `<span class="qt-bar"><span style="width:${Math.round(v)}%"></span></span>`;
    const risk = p.entry - p.stop, reward = p.target - p.entry;
    return `<div class="card qt"><h2>⚡ Quick-trade check: 1 day to 1 week</h2>
      <p><span class="pill ${pill}" style="font-size:13px">${esc(g.label)}</span> <b style="font-size:18px">${g.score}/100</b> <span class="small">${headline(g)}</span></p>
      <p class="small muted">Higher is always better. The label comes only from the score: Buy 70–100, Watch 50–69, Avoid 0–49. The trade checked: buy at the last close (long only), then sell at the stop, at the target, or after 5 trading days, whichever comes first; every trading cost paid.${g0 !== g ? ` With your own trading costs; with the site's default costs it scores ${g0.score}/100 (${esc(g0.label)}), as on the Quick trades page.` : ""}</p>
      <div style="overflow:auto"><table class="small qt-subs"><tbody>
        ${Object.keys(QG.W).map((k) => `<tr><td><b>${esc(QG.NAMES[k])}</b><div class="muted">weight ${Math.round(QG.W[k] * 100)}%</div></td><td class="num" style="white-space:nowrap">${bar(g.subs[k])} ${Math.round(g.subs[k])}/100</td><td>${esc(why[k])}</td></tr>`).join("")}
      </tbody></table></div>
      <h3>The trade it would be</h3>
      <div style="overflow:auto"><table class="small"><tbody>
        <tr><td>Entry zone</td><td><b>${P(p.entryLo)} – ${P(p.entry)}</b></td><td class="muted">at or a little under the last close (${esc(row.d)}); don't chase it higher</td></tr>
        <tr><td>Stop-loss</td><td><b>${P(p.stop)}</b> (${pct(p.stop / p.entry - 1, 1, true)})</td><td class="muted">${esc(p.stopWhy)}</td></tr>
        <tr><td>Target</td><td><b>${P(p.target)}</b> (${pct(p.target / p.entry - 1, 1, true)})</td><td class="muted">${esc(p.targetWhy)}</td></tr>
        <tr><td>Reward : risk</td><td><b>${(reward / risk).toFixed(2)} : 1</b>; after costs ${isNum(g.rrNet) ? g.rrNet.toFixed(2) : "–"} : 1</td><td class="muted">(target − entry) ÷ (entry − stop)</td></tr>
        ${g.est ? `<tr><td>In ${num(e.n)} of its own past weeks and ${num(e.nPool)} other ${esc(r.market)} weeks in the same state</td><td>target first <b>${pct(e.pt, 0)}</b>, stop first <b>${pct(e.ps, 0)}</b>, neither <b>${pct(e.pn, 0)}</b></td><td class="muted">real daily prices; "neither" = sold after 5 trading days; weight on its own history ${num(e.w, 2)}</td></tr>
        <tr><td>p: target before stop</td><td><b>${num(g.p, 3)}</b> (a no-edge coin flip would be ${num(g.p0, 3)})</td><td class="muted">p = target first ÷ (target first + stop first)</td></tr>
        <tr><td>Expected value per share</td><td>p × reward − (1 − p) × risk − costs = <b>${sgn(g.evUser, 3)}</b> (${pct(g.probUser, 0)} confidence it is above zero); whole plan, also counting weeks that hit neither level: <b>${sgn(g.evPS, 3)}</b> ${esc(c)} (${pct(g.probPos, 0)} confidence)</td><td class="muted">a Buy needs at least ${pct(QG.P_EDGE, 0)} confidence for both</td></tr>
        <tr><td>Better than the average stock?</td><td>on average <b>${sgn(g.edgeNet, 3)} × the risk</b> after costs; ${pct(g.probEdge, 0)} confidence that this average edge is above zero</td><td class="muted">a Buy needs at least ${pct(QG.P_EDGE, 0)}: otherwise it is just the market's drift. Even then, a single trade beats the average stock only about half the time</td></tr>` : ""}
      </tbody></table></div>
      ${g.label === "Buy" ? `<h3>What would prove it wrong</h3><p class="small">A close below the stop (${P(p.stop)}), or no progress towards the target within 5 trading days.</p>`
        : `<h3>What would need to change for a Buy</h3><ul class="small">${g.hard.concat(g.gates).map((t) => `<li>${esc(t)}</li>`).join("") || "<li>a higher score (70 or more)</li>"}</ul>`}
      <h3>Position size${g.label === "Buy" ? "" : " (if it qualifies)"}</h3>
      <div class="qt-size">${sizeHTML(g, r)}</div>
      <details class="small"><summary>How this score works</summary>
        <p>Five scores out of 100, weighted into the total: liquidity 15%, volatility 15%, trend and momentum 20%, news and events 15%, reward for the risk 35% (the lower of the reward-to-risk score and the expected-value score).
          Trend and momentum: this chart state's record, as an edge over the average share in units of the risk. In a market where the site's nightly short-term model beat the average share after costs in years it had not seen (at least 80% confidence; tonight: ${esc(Object.entries((GRADES || {}).model || {}).filter(([, v]) => v && v.ok).map(([m]) => (m === "HK" ? "Hong Kong" : m === "US" ? "the US" : m)).join(", ") || "none")}), the model's forecast is turned into the same kind of edge and the two are averaged half and half. ETFs have no model forecast. This is the only quick-trade rating: the model is one of its inputs, not a rating of its own.
          The chances come from history, not from a model: the same trade (stop and target the same number of typical day's ranges from the entry) is played out on every past week, about 5 years, that started in the same short-term state (kind of trend and RSI zone), for this security and for every other security in its market, with gaps through a level filled at the open and a day touching both levels counted as the stop.
          The two are blended; the weight on its own history is set by how much securities really differ, measured from the data.
          The score is held at 69 unless there is at least ${pct(QG.P_EDGE, 0)} confidence that both expected values after costs and the average edge over the average stock are above zero, the reward is at least ${QG.RR_MIN} times the risk after costs, no results are due within the week, and a person has checked the news (not negative); it is held at 49 for a stale price, no trading, too thin (liquidity score under 30 or under US$200,000 a day), too jumpy (ATR above 10%) or a leveraged or inverse fund.
          Prices: the close of ${esc(row.d)}. Not investment advice.</p></details>
    </div>`;
  }

  async function render(el, r) {
    if (!el || !window.QUICKGRADE || !r || r.is_etf === undefined) return;
    const QG = window.QUICKGRADE, FE = window.FEES;
    el.innerHTML = `<div class="card"><h2>⚡ Quick-trade check: 1 day to 1 week</h2><p class="small muted">Working it out…</p></div>`;
    const G = await grades(), row = G && G.rows ? G.rows[r.id] : null;
    const draw = () => {
      if (!document.body.contains(el)) return false;
      if (!row || !row.plan || !row.f) { el.innerHTML = `<div class="card"><h2>⚡ Quick-trade check</h2><p class="small muted">Not enough price history for this one yet.</p></div>`; return true; }
      const user = FE && !FE.isDefault(r, FE.get(r)) ? FE.get(r) : null;
      let g0 = null, g = null;
      try {
        g0 = priced(row, QG.costs(r));
        g = user ? priced(row, QG.costs(r, { exchange: user.exchange, brokerage: user.brokerage, minComm: user.minComm, value: FE.tradeValue(r, user) })) : g0;
      } catch (e) { g = null; }
      if (!g) { el.innerHTML = `<div class="card"><h2>⚡ Quick-trade check</h2><p class="small muted">Not enough data for this one yet.</p></div>`; return true; }
      el.innerHTML = cardHTML(g, g0, row, r);
      const ringEl = document.getElementById("qt-ring");
      if (ringEl) ringEl.innerHTML = ringHTML(g);
      const rowEl = document.getElementById("qt-row");
      if (rowEl) {
        const lt = rowEl.querySelector(".light"), ans = rowEl.querySelector(".answer");
        if (lt) lt.textContent = LIGHT[(LABEL[g.label] || [])[1]] || "🟠";
        if (ans) ans.textContent = `${g.label}: ${g.score}/100${g.label === "Buy" ? " — every Buy condition met" : g.hard.length ? " — " + g.hard[0] : g.gates.length ? " — " + g.gates[0] : ""}`;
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
    // the reader's trading costs (Short-term outlook) change the score: redraw
    if (el._qtFees) document.removeEventListener("fees:change", el._qtFees);
    el._qtFees = (e) => { if (!e.detail || e.detail.market === r.market) { if (!draw()) document.removeEventListener("fees:change", el._qtFees); } };
    document.addEventListener("fees:change", el._qtFees);
  }

  window.QTUI = { render, priced };
})();
