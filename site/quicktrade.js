/* The "Quick-trade check" card on a stock's page: is it a good trade for 1 day to 1 week? The score and its numbers
   come from the nightly build (scripts/quick_grades.js with site/quickgrade.js, the same as the Quick trades page);
   this file shows them, prices the trade again with the reader's own trading costs when they set some, sizes a
   position from the reader's account and risk, and updates the summary's "Is it good for a quick trade?" row.
   Nothing is sent anywhere; the account settings stay in this browser. */
(function () {
  "use strict";
  const L = window.L;      // both wordings of every text (site/lang.js)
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

  // each part's reason, already as page HTML in both wordings
  function whyLines(g, row, r) {
    const QG = window.QUICKGRADE, f = row.f, c = r.currency, e = row.est || {}, ed = e.edge || {}, mk = r.market;
    const D = L.dual, turn = `${esc(c)} ${num(f.to)}${c !== "USD" ? ` (about US$${num(f.tousd)})` : ""}`, em = isNum(f.em) ? pct(f.em, 0) : null;
    const x5 = isNum(g.costRatio) ? g.costRatio.toFixed(1) : "–", rr = isNum(g.rrNet) ? g.rrNet.toFixed(2) : "–";
    return {
      liquidity: L(`Typical daily turnover ${turn}; estimated bid-ask spread ${pct(f.sp, 2)}${em ? `; ${em} of the last session's 5-minute intervals without a trade` : ""}`,
        `on a typical day ${turn} of it is traded; the estimated gap between buying and selling prices is ${pct(f.sp, 2)}${em ? `; in ${em} of the last session's 5-minute slots nobody traded it` : ""}`),
      volatility: L(`ATR(14) is ${pct(f.atrp, 2)} of the price, ${x5}× the ${pct(g.cost.roundTrip, 3)} round-trip cost (optimal: 1.5–4%, and at least 5× the cost)`,
        `on a typical day it moves about ${pct(f.atrp, 2)} of its price: ${x5}× the ${pct(g.cost.roundTrip, 3)} it costs to buy and later sell (best is 1.5–4%, and at least 5× the cost)`),
      trend: (() => {
        const M = ((GRADES || {}).model || {})[mk] || {}, mn = mk === "HK" ? "Hong Kong" : mk, st = L.split(QG.stateText(row.tr.st)), ce = sgn(ed.pm, 3);
        const chart = [`currently in a ${esc(st[0])}; in past weeks starting in this state, this same trade returned ${ce} × the risk relative to the average ${mk} stock`,
                       `now in ${esc(st[1])}; in past weeks that started like this, the same trade did ${ce} × the risk compared with an average ${mk} share`];
        if (row.tr.mu && isNum(row.tr.me)) {
          const pts = 0.2 * (row.sub.trend - row.tr.cs), pt = `${Math.abs(pts).toFixed(1)} point${Math.abs(pts) >= 0.95 && Math.abs(pts) < 1.05 ? "" : "s"}`;
          const dr = (q) => { const t = (row.tr.md || []).map(([x, up, fid]) => { const w = window.WORDS ? window.WORDS.driver({ f: fid || "", text: x }) : [x, x]; return `${up ? "▲" : "▼"} ${esc(w[q])}`; }); return t.length ? (q ? ` (moved most by: ${t.join("; ")})` : ` (largest drivers: ${t.join("; ")})`) : ""; };
          return L(`½ chart record: ${chart[0]}. ½ short-term model: today's forecast implies an expected edge of ${sgn(row.tr.me, 3)} × the risk over the average ${mk} stock, before costs, which ${pts >= 0 ? "adds" : "subtracts"} ${pt} ${pts >= 0 ? "to" : "from"} the total${dr(0)}`,
            `half comes from the chart: ${chart[1]}. The other half comes from the site's short-term model: today it expects this share to do ${sgn(row.tr.me, 3)} × the risk better than an average ${mk} share (before costs), which ${pts >= 0 ? "adds" : "takes"} ${pt} ${pts >= 0 ? "to" : "from"} the total${dr(1)}`);
        }
        const cf = isNum(M.confidence) ? (M.confidence < 0.005 ? "under 1" : Math.round(100 * M.confidence)) + "%" : null;
        const why = row.tr.mr == null ? (r.is_etf ? ["; no short-term model forecast for ETFs", ". Funds have no short-term model forecast"] : ["", ""])
          : [`; the short-term model is excluded in ${mn} tonight: out of sample, its top 10% did not clearly outperform the average stock after costs${cf ? ` (${cf} confidence; 80% required)` : ""}`,
             `. The short-term model doesn't count in ${mn} tonight: on years it hadn't seen, buying its top 10% wasn't clearly better than an average share after costs${cf ? ` (we are ${cf} sure; 80% is needed)` : ""}`];
        return L(`Chart record: ${chart[0]}${why[0]}`, `It comes from the chart: ${chart[1]}${why[1]}`);
      })(),
      news: (() => {
        const it = g.news.items.map((x) => { const [a, b] = L.split(x.title || x.why || ""), ef = isNum(x.effect) ? ` (${sgn(x.effect, 0)})` : "", dt = x.date ? x.date + ": " : ""; return [dt + esc(a) + ef, dt + esc(b) + ef]; });
        const tail = g.news.checked === "web" ? ["", ""] : [". Only the site's own data was checked (results dates estimated from past reports, past ex-dividend weeks): read today's headlines before trading", ". Only the site's own data was checked (dates for results guessed from past reports, and weeks when it paid dividends before): read today's news before you trade"];
        return it.length ? L(it.map((x) => x[0]).join("; ") + tail[0], it.map((x) => x[1]).join("; ") + tail[1]) : L("no results due and no ex-dividend pattern this week" + tail[0], "no results due, and no sign of a dividend date, this week" + tail[1]);
      })(),
      reward: L(`the lower of two scores: reward-to-risk after costs ${rr} : 1 → ${Math.round(g.rwRR)} (0.5 : 1 = 0, 1.5 : 1 = 50, 2.5 : 1 = 100), and the lower expected value, ${sgn(g.evLow, 3)} × the risk after costs → ${Math.round(g.rwEV)} (−0.25 = 0, 0 = 50, +0.25 = 100)`,
        `the lower of two scores. First, how much you could gain for each 1 you risk, after costs: ${rr} → ${Math.round(g.rwRR)} points (0.5 gives 0, 1.5 gives 50, 2.5 gives 100). Second, the average result after costs, taking the lower of our two estimates: ${sgn(g.evLow, 3)} × the risk → ${Math.round(g.rwEV)} points (−0.25 gives 0, 0 gives 50, +0.25 gives 100)`),
    };
  }

  function sizeHTML(g, r) {
    const a = account(), QG = window.QUICKGRADE, gap = g.est && isNum(g.est.Rs) ? Math.max(1, -g.est.Rs) : 1;
    const z = QG.size(g, r, { amount: a.amount, currency: a.currency, riskPct: a.riskPct }, gap);
    const c = r.currency;
    if (!z) return "";
    const from = a.currency === "USD" ? "US dollars" : "HK dollars", lot = z.lot > 1;
    const fx = c !== a.currency ? [`; ${from} converted at the HKD peg, 7.8 per USD`, `; your ${from} turned into ${c === "HKD" ? "HK dollars" : "US dollars"} at the fixed rate of 7.8 HK dollars per US dollar`] : ["", ""];
    const sh = `<b>${num(z.shares)} shares</b>${lot ? ` (${num(z.lots)} board lot${z.lots === 1 ? "" : "s"} of ${num(z.lot)})` : ""}`, u = lot ? "board lot" : "share", one = `${c} ${num(z.oneLotRisk)}`, bud = `${c} ${num(z.budget)}`;
    const res = z.shares > 0
      ? L(`Buy ${sh} for about ${c} ${num(z.notional)}. Loss at a clean stop: about ${c} ${num(z.riskClean)}; at the average past stop fill including gaps (${z.gap.toFixed(2)}× the planned loss): about <b>${c} ${num(z.risk)}</b> (risk budget: ${bud}, ${pct(a.riskPct, 1)} of the account${fx[0]})${z.cashCapped ? ". Available cash, not the risk budget, is the binding constraint" : ""}.`,
          `Buy ${sh} for about ${c} ${num(z.notional)}. If it sells exactly at your stop, you lose about ${c} ${num(z.riskClean)}. In the past, prices sometimes jumped past the stop, so an average stopped trade lost ${z.gap.toFixed(2)}× as much: about <b>${c} ${num(z.risk)}</b> (your limit: ${bud}, ${pct(a.riskPct, 1)} of the account${fx[1]})${z.cashCapped ? ". The size is set by how much cash you have, not by your risk limit" : ""}.`)
      : L(`<b>No whole ${u} fits the risk budget</b>: one ${lot ? `lot (${num(z.lot)} shares)` : "share"} risks about ${one}, above the budget of ${bud}.`,
          `<b>Not even one ${u} fits</b>: one ${lot ? `lot (${num(z.lot)} shares)` : "share"} could lose about ${one}, more than your limit of ${bud}.`);
    return `<div class="controls fee-in qt-acc">
        <label>${L("Account size", "How much money you trade with")}<input data-qa="amount" type="number" min="0" step="1000" value="${a.amount}"></label>
        <label>${L("Currency", "In")}<select data-qa="currency"><option value="USD" ${a.currency === "USD" ? "selected" : ""}>US dollars</option><option value="HKD" ${a.currency === "HKD" ? "selected" : ""}>HK dollars</option></select></label>
        <label>${L("Risk per trade (% of account)", "The most you accept to lose per trade (%)")}<input data-qa="risk" type="number" min="0.1" max="5" step="0.1" value="${+(a.riskPct * 100).toFixed(2)}"></label></div>
      <p class="small">${res} ${L("A large gap through the stop (overnight news) can still cause a larger loss.", "A big jump past the stop (for example after overnight news) can still lose more than this.")}</p>`;
  }

  // the one quick-trade rating in the page header: score, label, and the question it answers
  function ringHTML(g) {
    const LAB = { Buy: "var(--good)", Watch: "#E3A72F", Avoid: "#9AA5A3" }, col = LAB[g.label] || "var(--bar)";
    const rr = 50, c = 2 * Math.PI * rr, f = Math.max(0, Math.min(1, g.score / 100));
    return `<a href="#qt-card"${L.attr("title", "Quick-trade score for a 1-day to 1-week holding period (0-100, higher is better). The label is set only by the score: Buy 70-100, Watch 50-69, Avoid 0-49.", "Quick-trade score: how good it looks to buy now and sell within a week (0-100, higher is better). The label comes only from the score: Buy 70-100, Watch 50-69, Avoid 0-49.")}>
      <svg class="score-ring" viewBox="0 0 120 120" role="img" aria-label="Quick-trade score ${g.score} of 100">
        <circle cx="60" cy="60" r="${rr}" fill="none" stroke="var(--border)" stroke-width="10"/>
        <circle cx="60" cy="60" r="${rr}" fill="none" stroke="${col}" stroke-width="10" stroke-linecap="round" stroke-dasharray="${(c * f).toFixed(1)} ${c.toFixed(1)}" transform="rotate(-90 60 60)"/>
        <text x="60" y="68" text-anchor="middle" font-size="28" font-weight="700" fill="var(--text-primary)">${g.score}</text></svg></a>
      <div class="muted small">${L("Quick trade (1 day to 1 week)", "Quick trade: buy now, sell within a week")}</div>
      <div class="small"><span class="pill ${(LABEL[g.label] || ["pill-na"])[0]}">${esc(g.label)}</span></div>`;
  }

  // why it has this label: one sentence, as page HTML
  function headline(g) {
    if (g.label === "Buy") return L("All Buy conditions are met. This is not a guarantee: such trades often hit the stop.", "Every Buy condition is met. That is not a promise: even such trades often hit the stop.");
    const F = (s, pre, plainPre) => { const [a, b] = L.split(s); return L(`${pre}: ${esc(a)}.`, `${plainPre}: ${esc(b)}.`); };
    if (g.hard.length) return F(g.hard[0], "Capped at 49", "Held at 49 or less");
    if (g.cap) return F(g.gates[0] || "", `Capped at 69 (raw score ${g.raw})`, `Held at 69 (the parts add up to ${g.raw})`);
    return g.gates.length ? F(g.gates[0], "Not a Buy", "Not a Buy") : "";
  }

  function cardHTML(g, g0, row, r) {
    const QG = window.QUICKGRADE, M = window.METRICS, c = r.currency, p = g.plan, e = g.est || {}, D = L.dual;
    const [pill] = LABEL[g.label] || ["pill-na"];
    const why = whyLines(g, row, r);
    const P = (x) => `${esc(c)} ${M.price(r, x)}`;
    const bar = (v) => `<span class="qt-bar"><span style="width:${Math.round(v)}%"></span></span>`;
    const risk = p.entry - p.stop, reward = p.target - p.entry, need = pct(QG.P_EDGE, 0), rr = (reward / risk).toFixed(2), rn = isNum(g.rrNet) ? g.rrNet.toFixed(2) : "–";
    const ok = Object.entries((GRADES || {}).model || {}).filter(([, v]) => v && v.ok).map(([m]) => m), okTxt = ok.map((m) => (m === "HK" ? "Hong Kong" : m === "US" ? "the US" : m)).join(", ") || "none";
    const row3 = (a, b, x) => `<tr><td>${a}</td><td>${b}</td><td class="muted">${x}</td></tr>`;
    return `<div class="card qt"><h2>⚡ ${L("Quick-trade check: 1-day to 1-week horizon", "Quick-trade check: buy now, sell within a week")}</h2>
      <p><span class="pill ${pill}" style="font-size:13px">${esc(g.label)}</span> <b style="font-size:18px">${g.score}/100</b> <span class="small">${headline(g)}</span></p>
      ${L.p(`Higher is better; the label is set only by the score: Buy 70–100, Watch 50–69, Avoid 0–49. Trade evaluated: long at the last close, exited at the stop, at the target or after 5 trading days, whichever comes first, net of all transaction costs.${g0 !== g ? ` Using your own trading costs; at the site's default costs it scores ${g0.score}/100 (${esc(g0.label)}), as on the Quick trades page.` : ""}`,
        `Higher is always better. The label comes only from the score: Buy 70–100, Watch 50–69, Avoid 0–49. The trade we check: buy at the last closing price, then sell when it hits the stop, when it hits the target, or after 5 trading days, whichever happens first, with all trading costs taken off.${g0 !== g ? ` This uses your own trading costs; with the site's usual costs it scores ${g0.score}/100 (${esc(g0.label)}), as on the Quick trades page.` : ""}`, "small muted")}
      <div style="overflow:auto"><table class="small qt-subs"><tbody>
        ${Object.keys(QG.W).map((k) => { const w = Math.round(QG.W[k] * 100) + "%"; return `<tr><td><b>${D(QG.NAMES[k])}</b><div class="muted">${L(`weight ${w}`, `counts for ${w}`)}</div></td><td class="num" style="white-space:nowrap">${bar(g.subs[k])} ${Math.round(g.subs[k])}/100</td><td>${why[k]}</td></tr>`; }).join("")}
      </tbody></table></div>
      <h3>${L("Trade setup", "The trade it would be")}</h3>
      <div style="overflow:auto"><table class="small"><tbody>
        ${row3(L("Entry zone", "Buy at"), `<b>${P(p.entryLo)} – ${P(p.entry)}</b>`, L(`at or slightly below the last close (${esc(row.d)}); do not chase the price higher`, `at or a little under the last closing price (${esc(row.d)}); don't pay more by chasing it`))}
        ${row3(L("Stop-loss", "Sell to limit the loss at (stop)"), `<b>${P(p.stop)}</b> (${pct(p.stop / p.entry - 1, 1, true)})`, D(p.stopWhy))}
        ${row3(L("Target (take-profit)", "Sell to take the gain at (target)"), `<b>${P(p.target)}</b> (${pct(p.target / p.entry - 1, 1, true)})`, D(p.targetWhy))}
        ${row3(L("Reward-to-risk", "Possible gain for each 1 risked"), L(`<b>${rr} : 1</b>; net of costs ${rn} : 1`, `<b>${rr}</b>; after costs ${rn}`), L("(target − entry) ÷ (entry − stop)", "how far up the target is ÷ how far down the stop is"))}
        ${g.est ? row3(L(`Over ${num(e.n)} own past weeks and ${num(e.nPool)} other ${esc(r.market)} weeks in the same state`, `What happened in ${num(e.n)} of its own past weeks and ${num(e.nPool)} other ${esc(r.market)} weeks that started the same way`), L(`target first <b>${pct(e.pt, 0)}</b>, stop first <b>${pct(e.ps, 0)}</b>, neither <b>${pct(e.pn, 0)}</b>`, `reached the target first <b>${pct(e.pt, 0)}</b>, the stop first <b>${pct(e.ps, 0)}</b>, neither <b>${pct(e.pn, 0)}</b>`), L(`actual daily prices; “neither” = closed after 5 trading days; weight on its own history ${num(e.w, 2)}`, `from real daily prices; "neither" means it was sold after 5 trading days; its own history counts for ${num(e.w, 2)} (0 = not at all, 1 = fully)`)) : ""}
        ${g.est ? row3(L("p: target before stop", "Chance the target comes before the stop"), `<b>${num(g.p, 3)}</b> ${L(`(no-edge benchmark ${num(g.p0, 3)})`, `(with no advantage at all it would be ${num(g.p0, 3)})`)}`, L("p = P(target first) ÷ [P(target first) + P(stop first)]", "only counting the weeks that hit one of the two")) : ""}
        ${g.est ? row3(L("Expected value per share", "Average gain or loss per share"), L(`p × reward − (1 − p) × risk − costs = <b>${sgn(g.evUser, 3)}</b> (${pct(g.probUser, 0)} confidence above zero); whole plan, including weeks that reach neither level: <b>${sgn(g.evPS, 3)}</b> ${esc(c)} (${pct(g.probPos, 0)} confidence)`, `if every trade ran until the stop or the target: <b>${sgn(g.evUser, 3)}</b> (we are ${pct(g.probUser, 0)} sure it is above zero); counting the weeks that hit neither too: <b>${sgn(g.evPS, 3)}</b> ${esc(c)} (${pct(g.probPos, 0)} sure)`), L(`a Buy requires at least ${need} confidence for both`, `a Buy needs us to be at least ${need} sure of both`)) : ""}
        ${g.est ? row3(L("Edge over the average stock", "Better than an average share?"), L(`mean edge <b>${sgn(g.edgeNet, 3)} × the risk</b> net of costs; ${pct(g.probEdge, 0)} confidence that it is above zero`, `on average <b>${sgn(g.edgeNet, 3)} × the risk</b> better after costs; we are ${pct(g.probEdge, 0)} sure this advantage is real (above zero)`), L(`a Buy requires at least ${need}; otherwise the result is only market drift. Even then, a single trade outperforms the average stock only about half the time`, `a Buy needs at least ${need}; otherwise the gain just comes from the whole market rising. Even then, a single trade beats an average share only about half the time`)) : ""}
      </tbody></table></div>
      ${g.label === "Buy" ? `<h3>${L("Invalidation", "What would prove it wrong")}</h3>${L.p(`A close below the stop (${P(p.stop)}), or no progress towards the target within 5 trading days.`, `A closing price below the stop (${P(p.stop)}), or no progress towards the target within 5 trading days.`, "small")}`
        : `<h3>${L("Conditions still missing for a Buy", "What would need to change for a Buy")}</h3><ul class="small">${g.hard.concat(g.gates).map((t) => `<li>${D(t)}</li>`).join("") || `<li>${L("a higher score (70 or more)", "a higher score (70 or more)")}</li>`}</ul>`}
      <h3>${L("Position size", "How much to buy")}${g.label === "Buy" ? "" : L(" (if it qualifies)", " (if it became a Buy)")}</h3>
      <div class="qt-size">${sizeHTML(g, r)}</div>
      <details class="small"><summary>${L("Scoring methodology", "How this score works")}</summary>
        ${L.p(`Five part scores (0–100) are weighted into the total: liquidity 15%, volatility 15%, trend and momentum 20%, news and events 15%, reward for the risk 35% (the lower of the reward-to-risk score and the expected-value score). Trend and momentum: the historical record of the current chart state, as an edge over the average stock in units of the risk. Where the nightly short-term model outperformed the average stock after costs out of sample (at least 80% confidence; tonight: ${esc(okTxt)}), its forecast is converted into the same unit and the two are averaged equally. ETFs have no model forecast. This is the only quick-trade rating; the model is one of its inputs, not a separate rating. The probabilities are empirical, not model-based: the same trade (stop and target the same number of ATRs from the entry) is replayed over every past week, about 5 years, that started in the same short-term state (trend type and RSI zone), for this security and for every other security in its market; gaps through a level fill at the open, and a day touching both levels counts as the stop. The two samples are blended; the weight on the security's own history is set by the measured dispersion between securities. The score is capped at 69 unless there is at least ${need} confidence that both expected values after costs and the average edge over the average stock are above zero, the reward-to-risk after costs is at least ${QG.RR_MIN} : 1, no results are due within the week, and a person has verified the news (not negative); it is capped at 49 for a stale price, no trading, low liquidity (score under 30 or turnover under US$200,000 a day), excessive volatility (ATR above 10%) or a leveraged or inverse fund. Prices: close of ${esc(row.d)}. Not investment advice.`,
          `Five scores out of 100 are mixed into the total: how easily it trades (15%), how much it moves (15%), which way it is heading (20%), news and events (15%), and the reward for the risk (35%: the lower of the "gain for each 1 risked" score and the "average result" score). The heading part looks at past weeks that started with a chart like today's: how much better or worse did this same trade do than an average share, measured against the risk? In a market where the site's nightly short-term model did better than an average share after costs, on years it hadn't seen (we must be at least 80% sure; tonight: ${esc(okTxt)}), the model's forecast is turned into the same kind of number, and the two count half each. Funds have no model forecast. This is the only quick-trade rating on the site: the model is one part of it, not a rating by itself. The chances come from real history, not a formula: the same trade is replayed on every past week, about 5 years, that started the same way (same kind of trend, same RSI group), for this share and for every other one in its market. If the price jumped past a level overnight, we use the opening price; if a day touched both levels, we count the stop. The two groups are mixed; how much its own history counts depends on how different shares really are. The score is held at 69 unless we are at least ${need} sure that both average results after costs and its advantage over an average share are above zero, the gain for each 1 risked is at least ${QG.RR_MIN} after costs, no results come out within the week, and a person has checked the news (and it isn't bad). It is held at 49 if the price is old, nobody trades it, it is hard to trade (score under 30, or under US$200,000 a day), it jumps too much (more than 10% on a typical day), or it is a leveraged or inverse fund. Prices are the closing prices of ${esc(row.d)}. This is not advice on what to buy.`)}</details>
    </div>`;
  }

  async function render(el, r) {
    if (!el || !window.QUICKGRADE || !r || r.is_etf === undefined) return;
    const QG = window.QUICKGRADE, FE = window.FEES;
    el.innerHTML = `<div class="card"><h2>⚡ ${L("Quick-trade check: 1-day to 1-week horizon", "Quick-trade check: buy now, sell within a week")}</h2><p class="small muted">${L("Computing…", "Working it out…")}</p></div>`;
    const G = await grades(), row = G && G.rows ? G.rows[r.id] : null;
    const draw = () => {
      if (!document.body.contains(el)) return false;
      if (!row || !row.plan || !row.f) { el.innerHTML = `<div class="card"><h2>⚡ Quick-trade check</h2><p class="small muted">${L("Insufficient price history for this security.", "Not enough price history for this one yet.")}</p></div>`; return true; }
      const user = FE && !FE.isDefault(r, FE.get(r)) ? FE.get(r) : null;
      let g0 = null, g = null;
      try {
        g0 = priced(row, QG.costs(r));
        g = user ? priced(row, QG.costs(r, { exchange: user.exchange, brokerage: user.brokerage, minComm: user.minComm, value: FE.tradeValue(r, user) })) : g0;
      } catch (e) { g = null; }
      if (!g) { el.innerHTML = `<div class="card"><h2>⚡ Quick-trade check</h2><p class="small muted">${L("Insufficient data for this security.", "Not enough data for this one yet.")}</p></div>`; return true; }
      el.innerHTML = cardHTML(g, g0, row, r);
      const ringEl = document.getElementById("qt-ring");
      if (ringEl) ringEl.innerHTML = ringHTML(g);
      const rowEl = document.getElementById("qt-row");
      if (rowEl) {
        const lt = rowEl.querySelector(".light"), ans = rowEl.querySelector(".answer");
        if (lt) lt.textContent = LIGHT[(LABEL[g.label] || [])[1]] || "🟠";
        const rs = g.label === "Buy" ? ["all Buy conditions met", "every Buy condition is met"] : L.split(g.hard[0] || g.gates[0] || ""), hd = `${esc(g.label)}: ${g.score}/100`;
        if (ans) ans.innerHTML = rs[0] ? L(`${hd} — ${esc(rs[0])}`, `${hd} — ${esc(rs[1])}`) : hd;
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
