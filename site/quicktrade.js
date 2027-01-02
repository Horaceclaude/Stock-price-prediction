/* The "Quick-trade check" card on a stock's page: is now a good moment for a trade of up to a week (5 trading days)? The score
   and its numbers are worked out with site/quickgrade.js, the same as on the Quick trades page: every 5 minutes while the market
   trades (scripts/live_grades.js) and from the official closing prices after each close (scripts/quick_grades.js);
   site/livescore.js picks the current one. This file shows them, prices the trade again with the reader's own trading costs when
   they set some, sizes a position from the reader's account and risk, and updates the summary's "Is it good for a quick trade?"
   row. Nothing is sent anywhere; the account settings stay in this browser. */
(function () {
  "use strict";
  const L = window.L;      // both wordings of every text (site/lang.js)
  const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const isNum = (x) => typeof x === "number" && isFinite(x);
  const pct = (x, d = 1, sign = false) => window.QUICKGRADE.pct(x, d, sign);
  const num = (x, d = 0) => (isNum(x) ? x.toLocaleString(undefined, { minimumFractionDigits: d, maximumFractionDigits: d }) : "–");
  const p1 = (x) => (isNum(x) ? x.toFixed(1) : "–");
  const p2 = (x) => (isNum(x) ? x.toFixed(2) : "–");               // the sum line: with one decimal, 58.45 would read "58.5" next to a score of 58
  const KEY = "qtAccount";
  const LABEL = { Buy: ["pill-total", "good"], Watch: ["pill-warn", "warn"], Avoid: ["pill-na", "bad"] };
  const LIGHT = { good: "🟢", warn: "🟠", bad: "🔴" };
  const LS = window.LIVESCORE;
  let GRADES = null;                                    // the closing scores' file: also the test results and the market's state

  // before the reader has typed anything: an amount in the currency of the share on show
  function account(r) {
    let a = {};
    try { a = JSON.parse(localStorage.getItem(KEY) || "{}") || {}; } catch (e) { a = {}; }
    const cur = a.currency === "HKD" || a.currency === "USD" ? a.currency : r && r.currency === "HKD" ? "HKD" : "USD";
    return { amount: isNum(a.amount) && a.amount > 0 ? a.amount : cur === "HKD" ? 100000 : 10000, currency: cur, riskPct: isNum(a.riskPct) && a.riskPct > 0 && a.riskPct <= 0.05 ? a.riskPct : 0.01 };
  }
  function saveAccount(a) { try { localStorage.setItem(KEY, JSON.stringify(a)); } catch (e) { /* private mode */ } }
  // the closing scores and one market's live ones (or both markets')
  async function grades(m, fresh, id) { GRADES = await LS.load(m ? [m] : ["US", "HK"], fresh, id); return GRADES; }

  // the nightly row, priced with a set of costs (the site's defaults, or the reader's)
  // own: the reader's own costs, if any: { roundTrip, net: the average result after them }. The score, its label and its past record always use the site's usual costs, so one stock has one score on every page
  function own(row, r) {
    const QG = window.QUICKGRADE, FE = window.FEES, u = FE && !FE.isDefault(r, FE.get(r)) ? FE.get(r) : null;
    if (!u) return null;
    const c = QG.costs(r, { exchange: u.exchange, brokerage: u.brokerage, minComm: u.minComm, value: FE.tradeValue(r, u) });
    return { roundTrip: c.roundTrip, net: row.ev.g - c.roundTrip, cost: c };
  }
  function priced(row, cost) {
    const QG = window.QUICKGRADE, c = cost || { buy: row.cost.b, sell: row.cost.s, roundTrip: row.cost.rt };
    const g = Object.assign(QG.finish(QG.fromRow(row), c), { cost: c, plan: { entry: row.plan.e, close: isNum(row.plan.c) ? row.plan.c : row.plan.e, stop: row.plan.s, t1: row.plan.t1, target: row.plan.t, rr: row.plan.rr } });
    // a Buy is sold in the way that was tested (sellRule of quickgrade.js): its stop is the emergency stop, not the one the score's chances use (near)
    if (g.label === "Buy" && row.sell) { g.plan.near = g.plan.stop; g.plan.stop = row.sell.s; g.plan.line = row.sell.line; }
    return g;
  }

  // which kind of past days the chances come from: [Pro, Plain], completing "past days when ..."
  const SIT = {
    due: ["results were due within 5 trading days", "the company was about to report results (within 5 trading days)"],
    sell: ["the index was down 3% or more over 5 trading days", "the whole market had fallen 3% or more in 5 trading days"],
    sell10: ["the index was down 3% or more and the stock 10% or more over 5 trading days", "the whole market had fallen 3% or more in 5 trading days, and the share 10% or more"],
    results: ["the stock was low after publishing results", "the share was low after its results came out"],
    newshares: ["the stock was low after bad official news or an issue of new shares", "the share was low after bad official news or a sale of new shares"],
    good: ["the stock was up 5% or more over 5 trading days with results published in them", "the share was up 5% or more in 5 trading days, with its results in them"],
    break: ["the stock broke out of a quiet range to a 50-day high on at least 1.5 times its average volume", "the share rose above its highest price in 50 days, out of a quiet spell, with at least 1.5 times its usual trading"],
    dip: ["a strong stock in an uptrend had pulled back for a few days (RSI(2) below 5), without results, bad news or a market-wide fall", "a strong, rising share had dipped for a few days (2-day RSI under 5), with no results, bad news or fall of the whole market"],
    own10: ["the stock had fallen 10% or more in 5 trading days without a market-wide fall", "the share had fallen 10% or more in 5 trading days while the market had not"],
    own5: ["the stock had fallen 5–10% in 5 trading days without a market-wide fall", "the share had fallen 5–10% in 5 trading days while the market had not"],
    slide: ["the stock was low after a slower decline (RSI below 30, or down 15% or more in 20 trading days)", "the share was low after a slower fall (RSI under 30, or down 15% or more in 20 trading days)"],
    none: ["none of the special situations applied (no unusual fall, breakout or results)", "nothing special was going on (no unusual fall, no breakout, no results)"],
    f_sell: ["the index was down 3% or more over 5 trading days (funds)", "the whole market had fallen 3% or more in 5 trading days (funds)"],
    f_low: ["the fund was low (down 4% in 5 or 10% in 20 trading days, or RSI below 30)", "the fund was low (down 4% in 5 or 10% in 20 trading days, or RSI under 30)"],
    f_dip: ["a fund in an uptrend had pulled back for a few days (RSI(2) below 5)", "a rising fund had dipped for a few days (2-day RSI under 5)"],
    f_none: ["the fund had had no unusual fall", "the fund had not had an unusual fall"],
  };
  // where the average result comes from: [Pro, Plain] per step
  const STATE = {
    normal: ["average 5-day index return in ordinary weeks", "what the whole market makes in an ordinary week"],
    fall3: ["average 5-day index return after an index fall of 3–5%", "what the whole market makes in the week after it fell 3–5%"],
    fall5: ["average 5-day index return after an index fall of 5% or more", "what the whole market makes in the week after it fell 5% or more"],
    yearend: ["average 5-day index return at the turn of the year", "what the whole market makes in the days around New Year"],
  };
  const STEP = {
    gap: ["average stock relative to its index", "the usual share does a little worse than the whole market"],
    dip: ["set-up: pullback in a strong uptrend", "the kind of moment: a short dip in a strong, rising share"],
    break: ["set-up: breakout on high volume", "the kind of moment: a breakout with heavy trading"],
    good: ["set-up: strong reaction to results", "the kind of moment: a jump after good results"],
    hot: ["extended: up 8% or more in 5 trading days, or RSI(14) above 75", "it has just run up (8% or more in 5 trading days, or RSI above 75), and such shares did a little worse"],
    high: ["within 3% of its 250-day high in an uptrend", "it is within 3% of its highest price in a year, and rising"],
    strong: ["top 10% of its market by 12-month return", "it is in the best 10% of its market over 12 months"],
    weak: ["bottom 10% of its market by 12-month return", "it is in the worst 10% of its market over 12 months"],
    calm: ["limit: at most 0.6 ATR, because a calm stock takes only part of a market move", "a limit for calm ones: at most 0.6 of a typical day's move, because they take only part of what the market does"],
    own5: ["kind of fall: 5–10% in 5 trading days on its own", "the kind of fall: 5–10% in 5 trading days, on its own"],
    own10: ["kind of fall: 10% or more in 5 trading days on its own", "the kind of fall: 10% or more in 5 trading days, on its own"],
    slide: ["kind of fall: slower decline", "the kind of fall: a slower one"],
    results: ["kind of fall: on results", "the kind of fall: after its results"],
    newshares: ["kind of fall: bad official news or new shares", "the kind of fall: bad official news or new shares"],
    sell10: ["kind of fall: 10% or more in a falling market", "the kind of fall: 10% or more while the whole market fell"],
    rank_low: ["ranked in the lower half by the site's short-term model", "the site's short-term model ranks it in the lower half"],
    rank_high: ["ranked in the top 10% by the site's short-term model", "the site's short-term model ranks it in the top 10%"],
    loser: ["year-end rebound of the year's losers", "the year's losers often bounce around New Year"],
    plan: ["cost of using a stop (rebounds missed after stop-outs)", "what the stop costs on average (bounces missed after it has sold)"],
  };
  const both = (pair) => L(esc(pair[0]), esc(pair[1]));

  // how many shares the owner's money and loss limit allow, with the owner's own fees when they were filled in
  function sized(g, r, row) {
    const a = account(r), FE = window.FEES, fees = FE && !FE.isDefault(r, FE.get(r)) ? FE.get(r) : null, p = g.plan, gap = isNum(row.od.rs) ? Math.max(1, -row.od.rs / (1 - (p.near || p.stop) / p.entry)) : 1;
    return window.QUICKGRADE.size(g, r, { amount: a.amount, currency: a.currency, riskPct: a.riskPct, fees }, gap);
  }
  function sizeText(g, r, row) {
    const a = account(r), p = g.plan, z = sized(g, r, row), c = r.currency;
    if (!z) return "";
    const from = a.currency === "USD" ? "US dollars" : "HK dollars", lot = z.lot > 1;
    const fx = c !== a.currency ? [`; ${from} converted at the HKD peg, 7.8 per USD`, `; your ${from} turned into ${c === "HKD" ? "HK dollars" : "US dollars"} at the fixed rate of 7.8 HK dollars per US dollar`] : ["", ""];
    const sh = `<b>${num(z.shares)} share${z.shares === 1 ? "" : "s"}</b>${lot ? ` (${num(z.lots)} board lot${z.lots === 1 ? "" : "s"} of ${num(z.lot)})` : ""}`, u = lot ? "board lot" : "share", one = `${c} ${num(z.oneLotRisk)}`, bud = `${c} ${num(z.budget)}`;
    // how much money one share or one lot needs: enough for the risk limit, and enough to pay for it
    const need = Math.max(z.oneLotRisk / a.riskPct, z.oneLotCost) * (z.accountLocal > 0 ? a.amount / z.accountLocal : 1), mag = Math.pow(10, Math.max(0, Math.floor(Math.log10(need)) - 2));
    const enough = `${a.currency} ${num(Math.ceil(need / mag) * mag)}`, buys = `${lot ? `One lot (${num(z.lot)} shares)` : "One share"} costs about ${c} ${num(z.lot * p.entry)} before trading costs`;
    // the broker's minimum counts for this order's own size, which is not the one of the costs box
    const minFee = z.minFee ? L(` This includes the minimum commission (${c} ${num(z.minFee, 2)} per order, purchase and sale).`, ` Your broker's smallest fee is counted in it: ${c} ${num(z.minFee, 2)} to buy and the same to sell.`) : "";
    const res = z.shares > 0
      ? L(`Buy ${sh} for about ${c} ${num(z.notional)}. Loss at ${z.gap > 1.005 ? `a clean stop: about ${c} ${num(z.riskClean)}; at the average past stop fill including gaps (${z.gap.toFixed(2)}× the planned loss)` : "the stop"}: about <b>${c} ${num(z.risk)}</b> (risk budget: ${bud}, ${pct(a.riskPct, 1)} of the account${fx[0]})${z.cashCapped ? ". Available cash, not the risk budget, is the binding constraint" : ""}.`,
          `Buy ${sh} for about ${c} ${num(z.notional)}. If it sells at your stop, you lose about ${z.gap > 1.005 ? `${c} ${num(z.riskClean)}. In the past, prices sometimes jumped past the stop, so an average stopped trade lost ${z.gap.toFixed(2)}× as much: about <b>${c} ${num(z.risk)}</b>` : `<b>${c} ${num(z.risk)}</b>`} (your limit: ${bud}, ${pct(a.riskPct, 1)} of the account${fx[1]})${z.cashCapped ? ". The size is set by how much cash you have, not by your risk limit" : ""}.`) + minFee
      : !(z.oneLotRisk > z.budget) ? L(`<b>The account does not cover one ${u}.</b> ${buys}, so it needs about <b>${enough}</b>.`, `<b>Your money is not enough for one ${u}.</b> ${buys}, so you would need about <b>${enough}</b> to trade with.`)
      : L(`<b>No whole ${u} fits the risk budget</b>: one ${lot ? `lot (${num(z.lot)} shares)` : "share"} risks about ${one}, above the budget of ${bud}. ${buys}; at ${pct(a.riskPct, 1)} risk per trade it needs an account of about <b>${enough}</b>.`,
          `<b>Not even one ${u} fits</b>: one ${lot ? `lot (${num(z.lot)} shares)` : "share"} could lose about ${one}, more than your limit of ${bud}. ${buys}. To keep the loss at ${pct(a.riskPct, 1)} of your money, you would need about <b>${enough}</b> to trade with.`);
    return `${res} ${L("A large gap through the stop (overnight news) can still cause a larger loss.", "A big jump past the stop (for example after overnight news) can still lose more than this.")}`;
  }
  function sizeHTML(g, r, row) {
    const a = account(r), text = sizeText(g, r, row);
    return !text ? "" : `<div class="controls fee-in qt-acc">
        <label>${L("Account size", "How much money you trade with")}<input data-qa="amount" type="number" min="1" step="1000" value="${a.amount}"></label>
        <label>${L("Currency", "In")}<select data-qa="currency"><option value="USD" ${a.currency === "USD" ? "selected" : ""}>US dollars</option><option value="HKD" ${a.currency === "HKD" ? "selected" : ""}>HK dollars</option></select></label>
        <label>${L("Risk per trade (% of account)", "The most you accept to lose per trade (%)")}<input data-qa="risk" type="number" min="0.1" max="5" step="0.1" value="${+(a.riskPct * 100).toFixed(2)}"></label></div>
      <p class="small qt-res">${text}</p>`;
  }

  // the one quick-trade rating in the page header: score, label, and the question it answers
  // green only when the main rating is Buy too and its confidence isn't Low: a short-term circle never looks more certain than the
  // rating beside it (else amber for Buy and Watch, gray for Avoid)
  // the note under a Watch that made no money after costs in this market's test (quickgrade.js): once on a stock's page, never in a list
  const warnOf = (g, m, G) => { const w = g.label === "Watch" ? window.QUICKGRADE.warning(past(m, G), market(m)) : null; return w ? ` <span class="small muted rec"${L.attr("title", ...L.split(w[1]))}>${esc(w[0])}</span>` : ""; };
  function ringHTML(g, when, sc, m) {
    const agree = !!sc && sc.rating === "Buy" && sc.confidence !== "Low";
    const LAB = { Buy: agree ? "var(--good)" : "#E3A72F", Watch: "#E3A72F", Avoid: "#9AA5A3" }, col = LAB[g.label] || "#9AA5A3";
    const rr = 50, c = 2 * Math.PI * rr, f = Math.max(0, Math.min(1, g.score / 100));
    return `<a href="#qt-card"${L.attr("title", "Quick-trade score (0-100, higher is better): entry timing, relative strength, odds after costs, news and downside protection for a trade of up to 5 trading days. The label is set only by the score: Buy 65-100, Watch 60-64, Avoid 0-59. Buy must be earned in our test, and so far only US stocks have (not funds, not Hong Kong). Where past trades with 60 to 64 points made no money after costs, the table “Past results” says so. Avoid means no quick trade now; it is not a view on holding for years.", "Quick-trade score (0-100, higher is better): is now a good moment to buy it for up to a week (5 trading days)? The label comes only from the score: Buy 65-100, Watch 60-64, Avoid 0-59. The word Buy must be earned in our test, and so far only US shares have (not funds, not Hong Kong). There are at most 6 a day: the names with enough points that rose most over 12 months (the last month left out); the others stop at 64. Where past trades with 60 to 64 points made no money after costs, the table “Past results” says so. Avoid means no quick trade now; it says nothing about keeping it for years.")}>
      <svg class="score-ring" viewBox="0 0 120 120" role="img" aria-label="Quick-trade score ${g.score} of 100">
        <circle cx="60" cy="60" r="${rr}" fill="none" stroke="var(--border)" stroke-width="10"/>
        <circle cx="60" cy="60" r="${rr}" fill="none" stroke="${col}" stroke-width="10" stroke-linecap="round" stroke-dasharray="${(c * f).toFixed(1)} ${c.toFixed(1)}" transform="rotate(-90 60 60)"/>
        <text x="60" y="68" text-anchor="middle" font-size="28" font-weight="700" fill="var(--text-primary)">${g.score}</text></svg></a>
      <div class="muted small">${L("Quick trade (up to 5 trading days)", "Quick trade: a good moment to buy it for a week?")}</div>
      <div class="small"><span class="pill ${(LABEL[g.label] || ["pill-na"])[0]}">${esc(g.label)}</span>${warnOf(g, m)}</div>
      <div class="muted small">${when || ""}</div>`;
  }

  // "Thu Dec 24" from 2026-12-24 (the year is added when it isn't this one's)
  const day = (iso) => { const t = Date.parse(iso + "T12:00:00Z"); return isFinite(t) ? L.date(iso, { weekday: 1 }) : esc(iso); };

  const market = (m) => (m === "HK" ? "Hong Kong" : "US");
  // confidence in per cent: never shown as 100
  const sureTxt = (p) => (p > 0.995 ? "over 99" : p < 0.005 ? "under 1" : String(Math.floor(100 * p + 1e-9)));
  // how low the price is, 0-10 (a third of the 30-point scale in quickgrade.js)
  const lowMark = (row) => (row.lp / 3).toFixed(1);
  // what past trades with a score like this one made in this market, in years kept out of the score's averages: the record behind the label
  const past = (m, G) => (((G || GRADES || {}).history || {}).markets || {})[m] || {};
  // the days on which past trades are counted together (STATES of scripts/research/quick_stats.py)
  const PHASE = { normal: ["ordinary weeks", "ordinary weeks"], fall3: ["index down 3–5% in 5 days", "after the market fell 3% to 5% in a week"], fall5: ["index down 5% or more in 5 days", "after the market fell 5% or more in a week"], yearend: ["last 10 trading days of a year", "the last 10 trading days of a year"] };
  // what a past average is worth: [color, Pro, Plain]. 300 trades and t of 2 are the limits of the labels (quickgrade.js)
  // a loss is only called a loss when luck is an unlikely reason for it (t of -2 or less), the same rule as for a gain
  const worth = (n, net, t) => (n < 300 ? ["", "too few trades", "too few trades"] : t >= 2 ? ["good", "passed the test", "passed the test"] : t <= -2 ? ["bad", "lost after costs", "lost after costs"] : ["rec-mid", "not significant", "could be luck"]);
  // did such names rise more than the average one of the same day? (before costs, which are the same for both)
  const ahead = (b) => (!b.n || b.n < 300 || !isNum(b.extra_t) ? ["", "too few trades", "too few trades"] : b.extra_t >= 2 ? ["good", "beat the average", "rose more than the average"] : b.extra_t <= -2 ? ["bad", "below the average", "rose less than the average"] : ["rec-mid", "like the average", "no better than the average"]);
  const badge = (w) => `<span class="tag ${w[0]}">${L(w[1], w[2])}</span>`;
  // the result of each year as bars: [[year, trades, result], ...]
  function yearBars(ys, name) {
    const W = 340, H = 132, z = Math.max(...ys.map((y) => Math.abs(y[2]))) || 1, w = W / ys.length, mid = 58, k = 36 / z;
    return `<svg class="rec-years" viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(`${name}: ${ys.map((y) => `${y[0]} ${pct(y[2], 2, true)}`).join(", ")}`)}">
      ${ys.map(([y, n, v], i) => { const h = Math.max(1.5, Math.abs(v) * k), x = i * w + w / 2, up = v >= 0; return `<g><title>${y}: ${pct(v, 2, true)}, ${n.toLocaleString("en-US")} trades</title><rect x="${(x - w / 2 + 1).toFixed(1)}" y="0" width="${(w - 2).toFixed(1)}" height="${H}" fill="transparent"/>
        <rect class="${up ? "pos" : "neg"}" x="${(x - 12).toFixed(1)}" y="${(up ? mid - h : mid).toFixed(1)}" width="24" height="${h.toFixed(1)}" rx="3" fill="currentColor"/>
        <text x="${x.toFixed(1)}" y="${(up ? mid - h - 6 : mid + h + 14).toFixed(1)}" text-anchor="middle" font-size="11" fill="var(--text-primary)">${pct(v, 2, true)}</text><text x="${x.toFixed(1)}" y="${H - 6}" text-anchor="middle" font-size="11" fill="var(--text-secondary)">${y}</text></g>`; }).join("")}
      <line x1="0" x2="${W}" y1="${mid}" y2="${mid}" stroke="var(--border)" stroke-width="1"/></svg>`;
  }
  // The past results of a market's scores, once, as a table: each label, the same label on days like today's, and the average security. open: shown at once
  function recordPanel(m, G, open) {
    const g = G || GRADES || {}, H = past(m, g), find = (k) => (H.test_oos || []).find((b) => b.label === k) || {}, b = find("Watch"), buy = find("Buy"), all = find("all"), n = (x) => x.toLocaleString("en-US");
    if (!b.n || !all.n) return "";
    const y = `2020–${String(H.last || "").slice(0, 4)}`, mk = market(m), in_ = m === "US" ? "the US" : mk, st = b.by_state || {}, now = ((g.market || {})[m] || {}).state, wb = ahead(b), wy = buy.n ? ahead(buy) : null, cost = (H.cost || [])[0], M = (H.moves || {}).stock;
    const rose = (x) => { const i = M ? M.at.findIndex((q) => (x === "Buy" ? q >= window.QUICKGRADE.BUY : q >= window.QUICKGRADE.WATCH && q < window.QUICKGRADE.BUY)) : -1; return !M ? null : x === "all" ? M.up : i < 0 ? null : M.up + M.add[i]; }, sg = (v) => `<b class="${v > 0 ? "pos" : v < 0 ? "neg" : ""}">${pct(v, 2, true)}</b>`;
    const line = (name, k, up, extra, net, w, sub) => `<tr${sub ? ' class="rec-sub"' : ""}><td>${L(...name)}${w ? `<div>${badge(w)}</div>` : ""}</td><td class="num">${n(k)}</td><td class="num">${isNum(up) ? `<b>${pct(up, 0)}</b>` : "–"}</td><td class="num">${isNum(extra) ? sg(extra) : "–"}</td><td class="num muted">${pct(net, 2, true)}</td></tr>`;
    const phase = (k, a, p) => (st[k] ? line([`${a}: ${PHASE[k][0]}`, `${p}: ${PHASE[k][1]}`], st[k][0], null, null, st[k][2], worth(st[k][0], st[k][2], st[k][3]), true) : "");
    const better = b.extra > 0 && b.extra_t >= 2, costs = isNum(cost) ? pct(cost, 2) : "", d = pct(b.extra, 2);
    const net0 = b.net_t > -2 ? ["not reliably different from zero", "too close to zero to call it a gain or a loss"] : ["a loss that luck is unlikely to explain", "a real loss, not just bad luck"];
    const say = b.net > 0 ? [`Watch returned ${pct(b.net, 2, true)} on average, ${b.net_t >= 2 ? "reliably above zero" : `not reliably above zero (t ${b.net_t.toFixed(2)}; 2 is required)`}.`, `Watch made ${pct(b.net, 2, true)} on average${b.net_t >= 2 ? "" : ", so little that it can be luck"}.`]
      : better ? [`Watch in ${in_} did rise more than the average stock: by ${d} (each trade against the mean of its own day), more than luck would easily explain (t ${b.extra_t.toFixed(1)}). The edge is small: after the costs counted here (${costs} per round trip in a share) the mean was ${pct(b.net, 2, true)}, ${net0[0]}. Use it to find candidates, not as a reason to buy.`, `In ${in_}, Watch names really did rise more than the average share: by ${d} (each trade compared with the average of its own day), probably not just luck. But that is a small lead. After the costs we counted (${costs} to buy and sell a share), the average was ${pct(b.net, 2, true)}, ${net0[1]}. So use the list to find ideas, not as a reason to buy.`]
      : [`Watch in ${in_} did not beat the average stock reliably. Use it to find candidates, not as a reason to buy.`, `In ${in_}, Watch names did not reliably rise more than the average share. So use the list to find ideas, not as a reason to buy.`];
    if (buy.n) { const B = buyRecord(H); say[0] = `${B.says[0]} ${say[0]}`; say[1] = `${B.says[1]} ${say[1]}`; }
    const ys = Object.entries(b.by_year || {}).map(([q, [k, v]]) => [q, k, v]);
    return `<details class="rec-p" data-rec="${m}"${open ? " open" : ""}><summary><b>${L(`Past results: ${mk}`, `Past results: ${mk}`)}</b> ${wy ? `<span class="nw">Buy ${badge(wy)}</span> ` : ""}<span class="nw">Watch ${badge(wb)}</span></summary>
      <table class="small rec-t"><thead><tr><th>${L("Score at purchase", "Score when bought")}</th><th class="num">${L("Trades (n)", "Past trades")}</th><th class="num">${L("P(higher after 5 days), stocks", "Shares that end higher a week later (our estimate)")}</th><th class="num">${L("Against the average stock", "Better than the average share by")}</th><th class="num">${L("Mean, net of costs", "Average after costs")}</th></tr></thead><tbody>
        ${buy.n ? line(["Buy (65–100)", "Buy (65–100)"], buy.n, rose("Buy"), buy.extra, buy.net) : ""}${line(["Watch (60–64)", "Watch (60–64)"], b.n, rose("Watch"), b.extra, b.net)}
        ${now && now !== "normal" ? phase(now, "Watch, days like now", "Watch on days like now") : ""}${phase("normal", `Watch${now === "normal" ? ", days like now" : ""}`, `Watch${now === "normal" ? " on days like now" : ""}`)}
        ${line([`Average ${mk} security`, `Average ${mk} stock or fund`], all.n, rose("all"), null, all.net)}</tbody></table>
      ${L.p(say[0], say[1], "small")}
      ${ys.length > 1 ? `<details class="small"><summary>${L("Watch by year, and how this was tested", "Each year, and how we tested it")}</summary>${L.p(`Watch in ${in_}: mean result after costs by year.`, `Watch in ${in_}: the average result after costs, year by year.`, "small muted")}${yearBars(ys, `Watch in ${in_}`)}
        ${L.p(`Every past day of ${y} with such a score counts as one trade: bought at the next open, ${buy.n ? "a Buy sold by its own rule, the others " : "sold "}at the target, at the stop or after 5 trading days. Each year was scored only with averages of the years before it. The score had put this trade's chance of a gain after costs at ${pct(b.said_gain, 0)}; ${pct(b.gain, 0)} came true. “P(higher after 5 days)” is an estimate: counted without target, stop or costs, for stocks in ordinary weeks, and is shrunk toward the average where the evidence is thin. Before costs: ${pct(b.gross, 2, true)}. Costs: ${costs} for a share, ${pct((H.cost || [])[1], 2)} for a fund, both ways. Delisted companies are missing, so real results were probably somewhat worse.`,
          `Every day of ${y} with such a score counts as one trade: bought at the next opening price, ${buy.n ? "a Buy sold by its own rule, the others " : "sold "}at the target, at the stop or after 5 trading days. Each year was scored only with what the years before it had shown. The score had said that ${pct(b.said_gain, 0)} of these trades would end with a gain after costs; it was ${pct(b.gain, 0)}. "Shares that end higher a week later" is our estimate from past cases: without target, stop or costs, for shares in ordinary weeks, and closer to the average where we have few cases. Before costs the average was ${pct(b.gross, 2, true)}. Costs counted: ${costs} for a share and ${pct((H.cost || [])[1], 2)} for a fund, to buy and sell. Companies that have left the stock market since are missing, so the real results were probably a little worse.`)}</details>` : ""}</details>`;
  }
  // One year of following the page, replayed for everybody who could have started since 2020 (people() of scripts/research/quick_stats.py):
  // how many lost money with each habit. The line that is always visible says it for the habit most people have, several names a week
  const WHO = {
    list1: ["One name a week from the 60+ list, the whole account in it", "One name a week from this list (score 60 or more), with all the money in it"],
    list1x2: ["The same, with 2:1 leverage", "The same, with as much borrowed money on top (2 times)"],
    list5: ["Five names a week from the 60+ list", "Five names a week from this list"],
    best5: ["The five highest scores every week", "The five highest scores every week"],
    buy5: ["Buys only (max. five at a time), otherwise cash", "Only names that say Buy (five at most), and cash the rest of the time"],
    buy5fund: ["Buys only, otherwise the index fund", "Only names that say Buy, and an index fund the rest of the time"],
    fund: ["Index fund, bought once and held", "Just an index fund, bought once and kept"] };
  const peopleOf = (m, G) => { const Q = past(m, G).people || {}; return { ...Q, row: (k) => (Q.rows || []).find((x) => x.k === k) || null }; };
  const in100 = (x) => (x >= .995 ? "all of them" : `${Math.round(100 * x)} in 100`);
  function peoplePanel(m, G, open) {
    const g = G || GRADES || {}, Q = peopleOf(m, g), five = Q.row("list5"), fund = Q.row("fund"), buy = Q.row("buy5"), mk = market(m), in_ = m === "US" ? "the US" : mk, F = m === "US" ? "SPY" : "2800";
    if (!five || !fund) return "";
    const none = !buy || !buy.trades, luck = (Q.best5_lead || [])[1] < 2 && (Q.row("best5") || {}).mid > 0, tr = (x) => `<tr><td>${L(...WHO[x.k])}${x.k === "fund" ? ` (${F})` : ""}${x.k === "best5" && luck ? `<div>${badge(["rec-mid", "not significant", "could be luck"])}</div>` : ""}</td><td class="num">${x.k === "fund" ? 1 : x.trades}</td><td class="num"><b>${pct(x.lost, 0)}</b></td><td class="num"><b class="${x.mid > 0 ? "pos" : x.mid < 0 ? "neg" : ""}">${pct(x.mid, 0, true)}</b></td><td class="num">${pct(x.bad, 0, true)}</td></tr>`;
    const rows = Q.rows.filter((x) => WHO[x.k] && !(none && x.k.startsWith("buy"))).map(tr).join(""), MY = (d) => new Date(d + "T12:00:00Z").toLocaleDateString("en-US", { month: "long", year: "numeric", timeZone: "UTC" }), y = `from ${MY(Q.from)} to ${MY(Q.last)}`, cost = (past(m, g).cost || [])[0], yr = 50 * cost;
    const wait = none ? `<tr><td>${L("Waits for a Buy (none was given): cash", "Waits for a Buy. There was none, so the money stayed in cash")}</td><td class="num">0</td><td class="num"><b>0%</b></td><td class="num"><b>0%</b></td><td class="num">0%</td></tr>` : "";
    // the reason, from the same numbers: where costs decide (Hong Kong), and where they don't (US: one name instead of several)
    const one = Q.row("list1"), costly = five.free && five.lost - five.free[0] >= .1;
    const why = costly ? [`<b>Why:</b> one round trip in a share costs about ${pct(cost, 2)} in ${in_}; one a week turns that into about ${pct(yr, 0)} of the traded capital per year. Without costs, ${pct(five.free[0], 0)} would have lost (median ${pct(five.free[1], 0, true)}).`,
      `<b>Why?</b> Buying and selling a share once costs about ${pct(cost, 2)} in ${in_}. Do that every week, and about ${pct(yr, 0)} of the money you trade with is gone in a year, before any gain or loss. Without the costs of buying and selling, ${in100(five.free[0])} would have lost instead of ${in100(five.lost)}.`]
      : [`<b>Why:</b> costs are small in ${in_} (about ${pct(cost, 2)} per round trip${five.free ? `; without them ${pct(five.free[0], 0)} would have lost` : ""}). A single name hurts more: worst decile ${pct(one.bad, 0, true)} against ${pct(five.bad, 0, true)} with five names.`,
        `<b>Why?</b> Costs are small in ${in_}: about ${pct(cost, 2)} to buy and sell${five.free ? `. Without them, ${in100(five.free[0])} would have lost instead of ${in100(five.lost)}` : ""}. Putting everything in one name hurts more: with one name, 1 in 10 people did worse than ${pct(one.bad, 0, true)}; with five names, worse than ${pct(five.bad, 0, true)}.`];
    if (!none) {
      const f = [pct(buy.mid, 0, true), pct(fund.mid, 0, true)], beat = pct(1 - buy.under, 0);
      why[0] += ` Buys only (max. five at a time): median ${f[0]}, against ${f[1]} for the index fund held without trading; ${beat} of the Buy followers ended ahead of the fund.`;
      why[1] += ` People who took only names that say Buy ended at ${f[0]} in the middle; the index fund, bought once and kept, made ${f[1]}, and ${beat} of the Buy followers did better than it. So for most people, just keeping an index fund is hard to beat.`;
    }
    return `<details class="rec-p" data-who="${m}"${open ? " open" : ""}><summary><b>${L(`Reality check: ${mk}`, `Reality check: ${mk}`)}</b> <span class="small">${L(`${pct(five.lost, 0)} of one-year followers buying five 60+ names a week lost money`, `${in100(five.lost)} people lost money when they bought five names a week with 60 points or more for a year`)}</span></summary>
      ${L.p(`One-year followers simulated from ${Q.starts} start dates, one every 5th trading day (${y}; ${Q.n / Q.starts} random draws per date where names are drawn), scored with today's formula on the data of the day, without headlines. Results after costs; index and trades without dividends.`, `We replayed one year of following this page, for people who start in ${Q.starts} different weeks (${y}). They see the scores that today's formula would have given on that day, without the news headlines. After costs, without dividends.`, "small")}
      <div style="overflow:auto"><table class="small rec-t"><thead><tr><th>${L("Strategy", "What they did for a year")}</th><th class="num">${L("Trades", "Trades")}</th><th class="num">${L("Lost money", "Lost money")}</th><th class="num">${L("Median", "The middle person")}</th><th class="num">${L("Worst decile", "1 in 10 did worse than")}</th></tr></thead><tbody>${rows}${wait}</tbody></table></div>
      ${L.p(why[0], why[1], "small")}
      ${L.p(`Limits: only ${Math.round((Date.parse(Q.to) - Date.parse(Q.from)) / 315576e5)} separate years, so neighbors share most of their result; the rules, including which set-ups may be labeled Buy, were chosen with these years in view; delisted companies are missing (results are too good); borrowed money costs ${pct(Q.loan, 0)} a year. Names from the 60+ list are drawn at random.`, `Keep in mind: these are only about ${Math.round((Date.parse(Q.to) - Date.parse(Q.from)) / 315576e5)} separate years, so people who start close together have nearly the same result. We made the site's rules after seeing these years, also the rule which names may say Buy. And companies that have disappeared since are missing. So real people probably did a little worse. Names with 60 points or more are picked at random, and borrowed money costs ${pct(Q.loan, 0)} a year.`, "small muted")}</details>`;
  }
  // The five checks before money moves, for a Buy or a Watch: what went wrong for the followers who lost, turned round. The maximum price is rounded down to a price the exchange accepts. true = fine, false = stop, null = up to the owner
  function checks(g, r, row, G) {
    if (g.score < 60 || !g.plan) return [];
    const m = r.market, p = g.plan, f = row.f || {}, lv = row.lv || {}, S = window.LIVESCORE.state(m), today = isNum(lv.pc) && lv.t && S.today, trades = S.ses === "regular" || S.ses === "lunch", fresh = today && S.ses === "regular" && !S.old && lv.s === "live" && S.now / 1000 - lv.t <= 60 * window.LIVESCORE.LIMIT[m], base = today && trades ? lv.pc : p.close, M = window.METRICS, on = (x, dir) => M.roundToStep({ market: m, price: x, is_etf: !!r.is_etf }, x, dir), top = Math.max(on(base * (1 + .25 * f.atrp), -1), on(base, 0)), c = esc(r.currency), P = (x) => `${c} ${x === p.entry || x === p.close ? M.price(r, x) : window.QUICKGRADE.show(r, x)}`, H = past(m, G), Q = peopleOf(m, G), a5 = Q.row("list1"), x2 = Q.row("list1x2"), in_ = m === "US" ? "the US" : market(m);
    const out = [], ch = H.chased || {}, a = account(r), z = sized(g, r, row), cost = (g.own || g.cost).roundTrip;
    out.push(g.label === "Buy" ? [true, "<b>Label:</b> Buy.", "<b>It says Buy.</b>"] : [false, "<b>Label:</b> Watch, not Buy. No trade now.", "<b>It says Watch, not Buy.</b> Watch means: look at it, but don't buy it now."]);
    if (isNum(top) && isNum(f.atrp)) {
      const ok = !fresh ? null : p.entry <= top, was = lv.t ? window.PAGECORE.siteTime(new Date(lv.t * 1000).toISOString(), m) : "", then = fresh || !today ? ["", ""] : trades ? [` Last price known: ${P(p.entry)} (${was}), not current.`, ` The last price we know, ${P(p.entry)}, is from ${was}. It isn't the price now, so look at your broker's price first.`] : [" Trading has ended; check the price again before an order.", " Trading has ended for today, so look at the price again before you buy."], worse = ch.t <= -2 ? [` In ${in_}, 60+ names bought above it did ${pct(-ch.diff, 1)} worse than the others bought the same day.`, ` In ${in_}, names bought above it did ${pct(-ch.diff, 1)} worse on average than the others bought the same morning.`] : ["", ""];
      out.push([ok, `<b>Maximum entry:</b> ${P(top)} (last close + ¼ ATR)${fresh ? `; now ${P(p.entry)}` : ""}.${then[0]} Use a limit order.${worse[0]}`, `<b>Don't run after the price.</b> Pay ${P(top)} at most (the last closing price plus a quarter of a typical day's move).${fresh ? (ok ? ` It is ${P(p.entry)} now, so that is fine.` : ` It is ${P(p.entry)} now: too late for today.`) : then[1]} A "limit order" at your broker makes sure of it.${worse[1]}`]);
    }
    if (z) { const cur = esc(a.currency), amt = `${cur} ${num(a.amount)}`; out.push([null, `<b>Loss limit:</b> ${z.shares ? `at most ${num(z.shares)} shares for an account of ${amt}` : `one ${z.lot > 1 ? "board lot" : "share"} is too much for an account of ${amt}`} (${+(100 * a.riskPct).toFixed(1)}% risk); place the ${p.near ? "emergency stop" : "stop"} order at ${P(p.stop)} right after the purchase.`, `<b>Decide first how much you can lose.</b> With ${amt}, ${z.shares ? `buy ${num(z.shares)} share${z.shares === 1 ? "" : "s"} at most` : `even one ${z.lot > 1 ? "board lot" : "share"} is too much`}, so that a bad trade costs about ${+(100 * a.riskPct).toFixed(1)}% of your money. Right after you buy, place the order to sell at the ${p.near ? "emergency stop" : "stop"}, ${P(p.stop)}. You can change the amount under "How much to buy".`]); }
    if (a5 && x2) out.push([null, `<b>No leverage:</b> in the replay of one-year followers it raised the share of losers from ${pct(a5.lost, 0)} to ${pct(x2.lost, 0)}.`, `<b>Use only your own money.</b> In our replay, ${in100(a5.lost)} people lost money. With borrowed money on top, it was ${in100(x2.lost)}, and the middle person ended at ${pct(x2.mid, 0, true)} instead of ${pct(a5.mid, 0, true)}.`]);
    out.push([null, `<b>Frequency:</b> one round trip costs ${pct(cost, 2)}; one a week costs about ${pct(50 * cost, 1)} of the traded capital per year.`, `<b>Trade rarely.</b> Buying and selling this once costs ${pct(cost, 2)}. Doing that every week costs about ${50 * cost < .02 ? pct(50 * cost, 1) : pct(50 * cost, 0)} of the money in a year. No trade is also a good decision.`]);
    return out;
  }
  function checksHTML(g, r, row, G) {
    const C = checks(g, r, row, G), stop = C.filter((x) => x[0] === false).length;
    if (!C.length) return "";
    const mark = (v) => (v === true ? `<span class="pos"${L.attr("aria-label", "met", "fine")}>✓</span>` : v === false ? `<span class="neg"${L.attr("aria-label", "not met", "stop")}>✗</span>` : `<span class="muted" aria-label="your part">•</span>`);
    return `<div class="qt-checks${stop ? " stop" : ""}"><p><b>${L(`Pre-trade checklist: ${stop ? "do not trade now" : "nothing against it so far"}`, `Before you buy: ${C.length} checks. ${stop ? "Result now: don't buy." : "Nothing says stop so far; the points with a dot are up to you."}`)}</b></p><ul>${C.map(([v, x, y]) => `<li>${mark(v)}<span>${L(x, y)}</span></li>`).join("")}</ul></div>`;
  }
  // a high quick-trade score beside a low 1-year rating looks like a contradiction: say why it isn't one, and what it means for the trade
  function twoQuestions(g, row, sc) {
    if (!sc || !isNum(sc.score) || g.score < 60 || !["Hold", "Reduce", "Avoid"].includes(sc.rating)) return "";
    const lost = row && row.f && isNum(row.f.r250) && (row.kind === "loser" || (row.lift || [])[0] === "loser") ? row.f.r250 : null, yr = `${Math.round(sc.score)}/100, ${sc.rating}`;
    return L.p(`<b>Quick score ${g.score}, 1-year score ${Math.round(sc.score)}: two horizons.</b> The quick-trade score covers the next 5 trading days${lost ? ` (here a stock down ${pct(-lost, 0)} over 12 months, the group that tends to rebound around the year end)` : ""}; the 1-year rating (${esc(yr)}) covers value, quality, risk and trend. If the trade fails, exit ${g.label === "Buy" ? "by the selling rule of the Buy, on the 5th trading day at the latest" : "at the stop or after 5 trading days"}; the 1-year rating gives no reason to hold on.`,
      `<b>Why ${g.score} here but only ${Math.round(sc.score)} for 1 year?</b> They answer two different questions. This score asks: can it rise in the next 5 trading days?${lost ? ` This share lost ${pct(-lost, 0)} in 12 months, and such shares often bounce around New Year.` : ""} The 1-year rating (${esc(yr)}) asks: is it good to own for a year? So if you trade it, sell ${g.label === "Buy" ? "by the steps of the Buy, on the 5th trading day at the latest" : "at the target, at the stop or after 5 trading days"}. Don't keep it longer just because it lost.`, "small");
  }
  // The past results of the US Buys, sold by their own rule: old is the test on years nobody had looked at (2000-2012), now the years since 2018,
  // any every stock on every day, sold the same way. bad: the years in which the average Buy lost money. null: the market has no Buys
  function buyRecord(H) {
    const K = ((H || {}).kinds || {}).other || {}, o = K.old, q = K.now, A = (H || {}).any || {};
    if (!K.ok || !o || !q || !A.now || !A.old) return null;
    const n = (x) => x.toLocaleString("en-US"), bad = [...Object.entries(o.by_year || {}).filter(([, r]) => r[1] < 0).map(([y]) => y), ...Object.entries((q.strict || {}).rows || {}).filter(([, r]) => r[1] < 0).map(([y]) => y)], g = (x) => Math.round(100 * x), last = String(H.last || "").slice(0, 4);
    const span = (a, b) => (g(a) === g(b) ? `${g(a)}` : `${g(Math.min(a, b))} to ${g(Math.max(a, b))}`), two = span(o.gain, q.gain), any = span(A.old.gain, A.now.gain), fell = isNum(o.sudden) && isNum(q.sudden) ? span(o.sudden, q.sudden) : null, yrs = bad.length ? bad.length > 1 ? `${bad.slice(0, -1).join(", ")} and ${bad[bad.length - 1]}` : bad[0] : "";
    const now = Object.values((q.strict || {}).rows || {});
    return { o, q, A, wide: K.wide || q, bad: yrs, two, fell, any, last, lost: now.filter((r) => r[1] < 0).length, years: now.length,
      short: [`Past Buys, sold by the rule below: ${two}% ended with a gain, mean ${pct(o.net, 2, true)} (${o.from}–${o.to}) and ${pct(q.net, 2, true)} (2018–${last}) per trade after costs.`,
        `Of 100 past Buys, sold by the steps below, ${two} ended with a gain and the others with a loss. The average was small: ${pct(o.net, 2, true)} (${o.from}–${o.to}) and ${pct(q.net, 2, true)} (2018–${last}) per trade after costs.`],
      list: [`<b>Buys: ${two}% of past ones ended with a gain,</b> ${pct(o.net, 2, true)} (${o.from}–${o.to}) and ${pct(q.net, 2, true)} (2018–${last}) per trade after costs, if sold at the first close above the 5-day average, at the latest on the 5th trading day. The mean was a loss in ${yrs}.${fell ? ` After ${fell}% of them a sudden drop (3% or more in a day) came within 5 trading days.` : ""}`,
        `<b>What a Buy means:</b> of 100 past Buys, ${two} ended with a gain and the others with a loss, ${pct(o.net, 2, true)} (${o.from}–${o.to}) and ${pct(q.net, 2, true)} (2018–${last}) per trade on average after costs. That is about $${Math.round(1000 * Math.min(o.net, q.net))} on $1,000. It counts only when you sell at the end of the first day that closes above its 5-day average price, at the latest on the 5th trading day. In ${yrs} the average Buy lost money.${fell ? ` And ${fell} of 100 Buys still dropped 3% or more on one day within a week.` : ""}`],
      says: [`US Buys, sold by their own rule: ${pct(o.net, 2, true)} per trade after costs in ${o.from}–${o.to}, years that played no part in choosing the stocks to buy (${n(o.n)} trades, ${g(o.gain)}% gains, t ${o.net_t.toFixed(1)}), and ${pct(q.net, 2, true)} in 2018–${last} (${n(q.n)} trades, ${g(q.gain)}% gains, t ${q.net_t.toFixed(1)}). Loss years: ${yrs}.`,
        `US Buys, sold by their own steps, made ${pct(o.net, 2, true)} per trade after costs in ${o.from}–${o.to}, years that we did not use to choose which shares to buy (${n(o.n)} trades, ${g(o.gain)} of 100 with a gain), and ${pct(q.net, 2, true)} in 2018–${last} (${n(q.n)} trades, ${g(q.gain)} of 100 with a gain). In ${yrs} they lost money on average.`] };
  }
  // how a Buy is traded, step by step, with its record. live: the price is of now, during the trading day
  function buyHTML(g, r, row, live) {
    const QG = window.QUICKGRADE, p = g.plan, B = buyRecord(past(r.market));
    if (g.label !== "Buy" || !p.line || !B) return "";
    const P = (x) => `${esc(r.currency)} ${QG.show(r, x)}`, first = live ? p.line[0] : p.line[1], d0 = QG.dayOf(row.d), end = day(QG.iso(QG.tradingDay(d0, live ? QG.H - 1 : QG.H, r.market))), dn = pct(p.stop / p.entry - 1, 1, true), { o, q, A } = B, n = (x) => x.toLocaleString("en-US");
    return `<div class="notice qt-buy"><h3>${L("How to trade this Buy (the rule that was tested)", "How to trade this Buy, step by step")}</h3><ol class="small">
      ${L.li(`<b>Buy</b> ${live ? "now" : "at the next open"}, near ${P(p.entry)}. No entry at or below the emergency stop.`, `<b>Buy</b> ${live ? "now" : "when the market opens next"}, near ${P(p.entry)}. Don't buy if the price is at or below the emergency stop.`)}
      ${L.li(`<b>Emergency stop:</b> ${P(p.stop)} (${dn}), ${QG.EXIT_STOP} ATR below the ${live ? "current price" : "last close"}, fixed for the whole trade. Wide on purpose: near stops cost more than they saved in our tests.`, `<b>Emergency stop:</b> right after buying, place an order to sell at ${P(p.stop)} (${dn}). Never move it lower. It is far away on purpose: in our tests, near stops cost more than they saved.`)}
      ${L.li(`<b>Sell at the first close above the 5-day average</b>, the day of purchase included. ${live ? "Today" : "On the next trading day"} that means a close above ${P(first)}. The level is new every day: see “When to sell”.`, `<b>Sell at the end of the first day that closes above its 5-day average price</b>. The day you buy counts too. ${live ? "Today" : "On the next trading day"} that means: just before the market closes, sell if the price is above ${P(first)}. This price is new every day; the card "When to sell" works it out for you.`)}
      ${L.li(`<b>Time limit:</b> otherwise sell at the close of the 5th trading day (${end}), with a gain or a loss.`, `<b>Last day:</b> if that hasn't happened, sell at the end of the 5th trading day (${end}), with a gain or a loss.`)}</ol>
      ${L.p(`<b>Record of this rule, after costs.</b> ${o.from}–${o.to}, years that played no part in choosing the stocks to buy: ${n(o.n)} trades, ${pct(o.gain, 0)} gains, mean ${pct(o.net, 2, true)}. 2018–${B.last}: ${n(q.n)} trades, ${pct(q.gain, 0)} gains (mean gain ${pct(q.up, 1, true)}, mean loss ${pct(q.down, 1, true)}), mean ${pct(q.net, 2, true)}; one trade in 20 lost ${pct(-q.worst20, 1)} or more. Any US stock on any day, sold the same way: ${B.any}% gains, mean ${pct(A.old.net, 2, true)} and ${pct(A.now.net, 2, true)}. The mean Buy lost money in ${B.bad}. The edge is small; the Buys of one day tend to rise or fall together.`,
        `<b>What happened with such Buys before, after costs?</b> In ${o.from}–${o.to}, tested only once, after the rule was fixed: ${n(o.n)} trades, ${Math.round(100 * o.gain)} of 100 with a gain, ${pct(o.net, 2, true)} on average. In 2018–${B.last}: ${n(q.n)} trades, ${Math.round(100 * q.gain)} of 100 with a gain (the gains were ${pct(q.up, 1, true)} on average, the losses ${pct(q.down, 1, true)}), ${pct(q.net, 2, true)} on average; 1 trade in 20 lost ${pct(-q.worst20, 1)} or more. Any US share on any day, sold the same way: ${B.any} of 100 with a gain, ${pct(A.old.net, 2, true)} and ${pct(A.now.net, 2, true)} on average. In ${B.bad} the average Buy lost money. So the advantage is real in the past but small, and the Buys of one day tend to rise or fall together.`, "small")}</div>`;
  }
  // the main reason for the label: one sentence, as page HTML. A Buy comes with the record of its own kind: the year's losers in the
  // last days of the year, or all other moments
  function headline(g, max, m, row, G) {
    if (g.label === "Buy") {
      const B = buyRecord(past(m, G));
      return L(`All Buy conditions are met. This is not a guarantee.${B ? ` ${B.short[0]}` : ""}`, `Every Buy condition is met. That is not a promise.${B ? ` ${B.short[1]}` : ""}`);
    }
    const F = (s, pre, plainPre) => { const [a, b] = L.split(L.days(s)); return L(`${pre}: ${esc(a)}.`, `${plainPre}: ${esc(b)}.`); };
    if (g.hard.length) return F(g.hard[0], "Cannot score above 49", "It can't score above 49");
    // held at 64 because this kind of moment has not earned the Buy label: say that first, it is the reason that stays
    const no = g.cap === window.QUICKGRADE.CAP_GATE && row.rec ? window.QUICKGRADE.whyNot(past(m, G), m === "HK" ? "HK" : "US", row.rec) : null;
    if (no) return L(`The parts add up to ${g.raw}, but the score is capped at ${g.cap}: ${esc(no[0])}.`, `The parts add up to ${g.raw}, but we stop at ${g.cap}: ${esc(no[1])}.`);
    if (g.cap) return F(g.gates[0] || "", `The parts add up to ${g.raw}, but the score is capped at ${g.cap}`, `The parts add up to ${g.raw}, but we stop at ${g.cap}`);
    if (!g.gates.length) return "";
    const share = {}; for (const q of Object.keys(max)) share[q] = g.points[q] / max[q];
    const k = Object.keys(share).sort((a, b) => share[a] - share[b])[0], nm = L.split(window.QUICKGRADE.NAMES[k]);
    return F(g.gates[0], "Not a Buy", "Not a Buy") + " " + L(`Weakest part: ${esc(nm[0].toLowerCase())} (${p1(g.points[k])} of ${max[k]}).`, `What holds it back most: “${esc(nm[1])}” (${p1(g.points[k])} of ${max[k]} points).`);
  }

  // the key numbers of one row, for the card and for the list on the Quick trades page: [Pro, Plain] strings
  const lowBits = (f) => [isNum(f.r5) ? [`5-day ${pct(f.r5, 1, true)}`, `5 days ${pct(f.r5, 1, true)}`] : null, isNum(f.r20) ? [`20-day ${pct(f.r20, 1, true)}`, `20 days ${pct(f.r20, 1, true)}`] : null,
    [`RSI ${num(f.rsi)}`, `RSI ${num(f.rsi)}`], isNum(f.d20) ? [`vs 20-day MA ${pct(f.d20, 1, true)}`, `vs 20-day average ${pct(f.d20, 1, true)}`] : null].filter(Boolean);
  const DIV = ["dividends added back", "dividends added back"];       // why these returns can differ from the chart's

  function link(u) {
    try { const x = new URL(u); return /^https?:$/.test(x.protocol) ? ` <a href="${esc(x.href)}" target="_blank" rel="noopener noreferrer">${esc(x.hostname.replace(/^www\./, ""))}</a>` : ""; } catch (e) { return ""; }
  }

  // the ex-dividend dates inside the trade, in both wordings: [Pro, Plain] sentences (none for most)
  function exBits(row, r) {
    const M = window.METRICS, c = esc(r.currency), out = [], X = row.ex, C = row.change;
    if (C) out.push([`<b>New price scale ${C.ahead ? "from" : "since"} ${day(C.q.x)}</b>${C.q.u ? link(C.q.u) : ""}: ${C.ahead ? "a trade of up to 5 trading days would run across that day, so no stop, target or probability is shown, and every range and simulation on this page holds only until the day before" : "the older prices are not corrected for it yet, so no stop, target or probability is shown"}. The announcement names all days and terms.`,
      `<b>${C.ahead ? "From" : "Since"} ${day(C.q.x)} one share is worth something else</b>${C.q.u ? link(C.q.u) : ""}: ${C.ahead ? "a trade of up to 5 trading days would run across that day, so we show no stop, no target and no chance. Every price range and simulation on this page is good only until the day before" : "the older prices are not corrected for it yet, so we show no stop, no target and no chance"}. The company's paper names all days and terms.`]);
    if (!X) return out;
    const amt = (q) => (isNum(q.a) ? `${/^HKD /.test(q.raw || "HKD ") ? "" : "about "}${c} ${+q.a.toFixed(3)}` : ""), src = (q) => (q.u ? link(q.u) : "");
    for (const q of X.next) {
      out.push(isNum(q.a) ? [`<b>Ex-dividend on ${day(q.x)}</b> (${amt(q)} a share)${src(q)}: a buyer at the next open does not receive it and the price should open lower by about that amount. Targets, stop and percentages are therefore measured from ${c} ${M.price(r, row.plan.e)}, not from the last close of ${c} ${M.price(r, row.plan.c)}.`,
        `<b>From ${day(q.x)} a buyer no longer gets the dividend</b> of ${amt(q)} a share (the "ex-dividend" day)${src(q)}. The price should open lower by about that much. So the targets, the stop and the percentages here are measured from ${c} ${M.price(r, row.plan.e)}, not from the last closing price of ${c} ${M.price(r, row.plan.c)}.`]
        : [`<b>Ex-dividend on ${day(q.x)}</b>${src(q)}, amount not announced yet: the price should open lower by the dividend, so the levels here may be too high.`, `<b>From ${day(q.x)} a buyer no longer gets its dividend</b> (the "ex-dividend" day)${src(q)}. The amount isn't announced yet. The price should open lower by about that much, so the levels here may be too high.`]);
    }
    for (const q of X.later) {
      const a = amt(q);
      out.push([`<b>Ex-dividend on ${day(q.x)}</b>${a ? ` (${a} a share)` : " (amount not announced yet)"}${src(q)}: whoever holds it the day before receives the dividend, and the price should drop by about as much. Lower the stop and the targets by it from that day.`,
        `<b>On ${day(q.x)} the price should drop by about its dividend</b>${a ? ` (${a} a share)` : " (the amount isn't announced yet)"}${src(q)}. If you own it the day before, you get that dividend, so nothing is lost. Move the stop and the targets down by it from that day.`]);
    }
    return out;
  }

  // at the turn of the year: how much of the average result is the whole market's year-end effect, and what is left in an ordinary week
  function yearendHTML(g, row, m, G) {
    const S = past(m, G), mk = (row.ev.st.find(([k]) => k === "market") || [])[1], ls = (row.ev.st.find(([k]) => k === "loser") || [])[1], base = (S.base || {}).yearend, raw = (S.base || {}).yearend_raw;
    if (row.state !== "yearend" || (g.plan || {}).line || !isNum(g.usual) || !isNum(mk) || !base || !raw) return "";
    const y = raw.all[0] <= raw.since2003[0] ? raw.all : raw.since2003, ix = m === "HK" ? "Hang Seng Index" : "S&amp;P 500";
    return L.p(`<b>Year-end effect:</b> ${pct(mk, 2, true)} of the average result before costs comes from the whole market's usual move around New Year (${ix}: up in ${y[3]} of ${y[2]} years), not from this security. With an ordinary week's market average the result after costs would be <b>${pct(g.usual, 2, true)}</b> instead of ${pct(g.net, 2, true)}.${isNum(g.plain) && ls ? ` A further ${pct(ls, 2, true)} is the rebound of the year's losers, measured only for the last 5 trading days of a year. Without both, an ordinary week would give about <b>${pct(g.plain, 2, true)}</b>.` : ""}`,
      `<b>The time of year is in this number:</b> ${pct(mk, 2, true)} of the average result before costs is only the whole market's usual move around New Year (the ${ix} rose in ${y[3]} of ${y[2]} years). That part has nothing to do with this one in particular. With an ordinary week for the whole market, the average result after costs would be <b>${pct(g.usual, 2, true)}</b> instead of ${pct(g.net, 2, true)}.${isNum(g.plain) && ls ? ` Another ${pct(ls, 2, true)} comes from the usual bounce of the year's losers, which we only found in the last 5 trading days of a year. Without both, in an ordinary week, only about <b>${pct(g.plain, 2, true)}</b> would be left.` : ""}`, "notice small");
  }

  // what buying and selling costs, in one line: with the reader's own fees when they were filled in
  function costHTML(g, f) {
    const c = g.own ? g.own.roundTrip : g.cost.roundTrip, usual = pct(g.cost.roundTrip, 2), dear = g.own && g.own.net <= 0 && g.net > 0;
    return L.p(`<b>Costs:</b> a round trip costs about ${pct(c, 2)} ${g.own ? `with your fees (${usual} at the site's usual ones, which the score uses)` : "at the site's usual fees; enter your broker's under “Short-term outlook”"}, against a typical daily range of ${pct(f.atrp, 1)} (ATR).${dear ? ` <b>That is more than this trade makes on average (${pct(g.own.net + c, 2, true)}): too expensive with your fees.</b>` : ""}`,
      `<b>Costs:</b> buying and selling costs about ${pct(c, 2)} ${g.own ? `with your own fees (${usual} with the usual ones, which the score uses)` : "with the usual fees. Your broker may charge more or less: you can fill in your own fees under \"Short-term outlook\""}. On a typical day its lowest and its highest price are about ${pct(f.atrp, 1)} apart.${dear ? ` <b>With your fees this trade costs more than it makes on average (${pct(g.own.net + c, 2, true)}), so it is too expensive for you.</b>` : ""}`, "small");
  }
  // Can it rise or drop in the next 5 trading days? The chance, how far, and what speaks for each side
  const ofHundred = (p) => Math.round(100 * p);
  // the short answer beside a Buy: how past Buys ended, sold by their own rule
  const BUY_SAYS = (m) => { const B = buyRecord(past(m)); return B ? [`${B.two}% of past Buys ended with a gain, small on average (${pct(B.o.net, 2, true)} to ${pct(B.q.net, 2, true)})`, `${B.two} of 100 past Buys ended with a gain, but a small one on average (${pct(B.o.net, 2, true)} to ${pct(B.q.net, 2, true)})`] : ["all Buy conditions met, no promise", "every Buy condition is met, but that is no promise"]; };
  // a share that has just fallen a lot: does a fall go on? (measured: scripts/research/quick_stats.py, "fallen")
  function fallenHTML(r, row, S) {
    const x = (row.f || {}).r20, F = S.fallen;
    if (r.is_etf || !F || !isNum(x) || x > F.fall) return "";
    const mk = market(r.market), n = F.n.toLocaleString("en-US"), a = pct(F.up, 1), b = pct(F.same_days, 1), much = pct(-x, 0);
    return L.p(`<b>It fell ${much} in ${F.days} trading days.</b> A fall of ${pct(-F.fall, 0)} or more did not predict the next 5 trading days: ${a} of ${n} such ${mk} cases since ${F.first} ended higher, against ${b} of all stocks on the same days (t = ${F.t.toFixed(1).replace("-", "−")}). It can keep falling; the stop limits the loss.`,
      `<b>It fell ${much} in ${F.days} trading days.</b> Does a fall like this go on? The past gives no clear answer: of ${n} ${mk} cases since ${F.first} with a fall of ${pct(-F.fall, 0)} or more, ${a} ended higher a week later. For all shares on the same days it was ${b}, so about the same. It can still keep falling, and that is what the stop is for.`, "small");
  }
  const leanHTML = (v) => `<b class="${v.lean > 0 ? "pos" : v.lean < 0 ? "neg" : ""}">${v.lean > 0 ? "▲" : v.lean < 0 ? "▼" : "◆"} ${L.dual(window.QUICKGRADE.LEAN[v.lean])}</b>`;
  // the three outcomes after 5 trading days. wk: [3% or more higher, 3% or more lower], the rest lies in between
  const sides = (wk) => { const q = window.QUICKGRADE.outOf100(wk), [a, b, m] = q.n, w = (x) => `style="flex:${Math.max(x, 12)}"`;
    return `<div class="ud" role="img" aria-label="our estimate: ${b} in 100 end 3% or more lower, ${m} in between, ${a} in 100 end 3% or more higher"><span class="ud-d" ${w(b)}>▼ ${esc(q.down)}%</span><span class="ud-m" ${w(m)}>${esc(q.mid)}%</span><span class="ud-u" ${w(a)}>▲ ${esc(q.up)}%</span></div>
      <div class="ud-k small muted"><span>${L("3% or more lower", "3% or more lower")}</span><span>${L("in between", "in between")}</span><span>${L("3% or more higher", "3% or more higher")}</span></div>`; };
  // how good the three chances were on years their weights had not seen. W: week() of scripts/research/drops.py
  function weekCheck(W, mk) {
    const c = W.check, p = (x) => pct(x, 0), T = c.up.tenths, D = c.down.tenths, y = W.years.slice().sort((a, b) => (b[4] - b[3]) - (a[4] - a[3]))[0], n = c.up.n.toLocaleString("en-US"), to = W.years[W.years.length - 1][0];
    return `${L.p(`<b>The stock's own chances</b>, tested on ${n} cases of ${W.first}–${to}, each year with weights from the years before it only. Cases in ten groups, from the lowest chance to the highest:`, `<b>The share's own chances.</b> We tested them on ${n} past cases of ${W.first}–${to}; for each year we used only what the years before it had shown. Here are the cases in ten groups, from the lowest chance to the highest:`)}
        <table class="small rec-t"><thead><tr><th class="num">${L("3%+ higher: predicted", "3%+ higher: we said")}</th><th class="num">${L("Observed", "It came")}</th><th class="num">${L("3%+ lower: predicted", "3%+ lower: we said")}</th><th class="num">${L("Observed", "It came")}</th></tr></thead><tbody>${T.map((t, i) => `<tr><td class="num">${p(t[0])}</td><td class="num">${p(t[1])}</td><td class="num">${p(D[i][0])}</td><td class="num">${p(D[i][1])}</td></tr>`).join("")}</tbody></table>
        ${L.p(`Weak spot: in the worst year, ${y[0]}, ${p(y[3])} were predicted to end 3% or more lower and ${p(y[4])} did. A falling market brings more drops than shown here, and nobody knows beforehand when it comes.`, `Where it was wrong: in the worst year, ${y[0]}, we said that ${ofHundred(y[3])} of 100 would end 3% or more lower, and ${ofHundred(y[4])} did. When the whole market falls, there are more drops than shown here, and nobody knows beforehand when that comes.`)}`;
  }
  function riseHTML(g, r, row, G) {
    const QG = window.QUICKGRADE, S = past(r.market, G), v = QG.moveOf(S, r, row), mk = market(r.market), title = `<h3>${L("Rise or drop? Next 5 trading days", "Can it rise or drop in the next week?")}</h3>`;
    if (!v) return `<div class="qt-ud">${title}${L.p("Not measured for this security: the past cases contain no leveraged or inverse funds and nothing that is too thinly traded or too volatile for a 1-week trade.", "We have no number for this one. The past cases we count don't include funds that multiply or reverse an index, or names that are hardly traded or too jumpy for a week's trade.", "small muted")}</div>`;
    const wk = row.wk && !r.is_etf ? row.wk : null, WK = S.week, Q3 = wk ? window.QUICKGRADE.outOf100(wk) : null, u = ofHundred(v.up), a = ofHundred(v.avg), kind = r.is_etf ? ["ETF", "fund"] : ["stock", "share"], e = Math.max(1, Math.round(196 * v.se)), px = (x) => `${esc(r.currency)} ${esc(window.METRICS.price(r, g.plan.close * (1 + x), { snap: true }))}`, vs = u - a, C = v.checked, span = `${ofHundred(C.up + C.add[0])}% to ${ofHundred(C.up + C.add[C.add.length - 1])}%`;
    const cmp = [`the average ${mk} ${kind[0]}: ${a}%`, vs ? `for the average ${mk} ${kind[1]} it is ${a}, so this one is ${Math.abs(vs)} ${vs > 0 ? "better" : "worse"}` : `that is the same as for the average ${mk} ${kind[1]}`];
    const topOut = C.at && C.at[C.at.length - 1] >= QG.BUY ? ["Scores of 65 or more are too few for a line of their own. ", "Scores of 65 or more are too few for a line of their own in this table. "] : ["", ""];
    const now = !!row.state && row.state !== "normal";
    const T = ((row.ev || {}).st || []).filter(([k, x]) => k !== "plan" && Math.abs(x) >= 0.0003).sort((p, q) => Math.abs(q[1]) - Math.abs(p[1])).map(([k, x]) => [k === "market" ? STATE[row.state].map((t, i) => (now ? `${t} (${i ? `not in the ${u}` : `not in the ${u}%`})` : t)) : STEP[k] || [k, k], x]);
    const B = g.label === "Buy" ? buyRecord(S) : null; const N90 = (G || GRADES || {}).ninety;
    const note = (B ? L.p(`These numbers are for holding all 5 trading days. Sold by the rule of the Buy, ${B.two}% of past Buys ended with a gain: more often, but with smaller gains.`, `These numbers are for keeping it all 5 trading days. Sold by the steps of the Buy, ${B.two} of 100 past Buys ended with a gain: more often, but the gains are smaller.`, "small muted")
      + (N90 ? L.p(`Of ${N90.buys.n.toLocaleString("en-US")} past Buys, ${pct(N90.buys.week, 0)} were higher after 5 trading days; of all US stocks ${pct(N90.buys.any_week, 0)}. <a href="#/quick">Why no quick trade has a 90% chance</a>`, `Of ${N90.buys.n.toLocaleString("en-US")} past Buys, ${ofHundred(N90.buys.week)} in 100 were higher after 5 trading days, and of all US shares ${ofHundred(N90.buys.any_week)} in 100. <a href="#/quick">Why no quick trade has a 90% chance</a>`, "small muted") : "") : "")
      + (now ? L.p(`The ${u}% is for ordinary weeks. The market's phase (${esc(STATE[row.state][0])}) is not in it: it rests on few past days.`, `The ${u} is for an ordinary week. What the whole market often does in days like these is not in it: we have seen too few such days to count on it.`, "small muted") : "");
    const list = (w, none) => (w.length ? `<ul>${w.map(([t, x]) => `<li>${both(t)} <b class="${x > 0 ? "pos" : "neg"}">${pct(x, 2, true)}</b></li>`).join("")}</ul>` : `<p class="muted">${none}</p>`);
    return `<div class="qt-ud">${title}
      ${wk ? `${sides(wk)}
      ${L.p(`<b>This stock's own chances</b> for the close 5 trading days from now: <b>${esc(Q3.up)}%</b> to stand 3% or more higher, <b>${esc(Q3.down)}%</b> to stand 3% or more lower.${WK ? ` All ${mk} stocks since ${WK.first}: ${pct(WK.check.up.came, 0)} and ${pct(WK.check.down.came, 0)}.` : ""} <b>How far</b> is its own: it comes from the size of its own and its market's recent moves and from results due. <b>Which way</b> is not: ${WK ? pct(WK.split, 0) : "about half"} of the big moves of ${mk} stocks went up, and the same share is used for every one of them, because no sign we tested tells the direction of a single stock well. High numbers mean big moves, not a good trade.`, `<b>This share's own chances:</b> out of 100 weeks like this one, it ends 3% or more higher in about <b>${esc(Q3.up)}</b> and 3% or more lower in about <b>${esc(Q3.down)}</b>.${WK ? ` For all ${mk} shares since ${WK.first} it was ${ofHundred(WK.check.up.came)} and ${ofHundred(WK.check.down.came)}.` : ""} <b>How far</b> it may move is its own number: we work it out from how much this share and its whole market have moved lately, and from whether its results are due. <b>Which way</b> is not its own: ${WK ? `${ofHundred(WK.split)} of 100` : "about half"} big moves of ${mk} shares went up, and we use the same split for every one of them, because nothing we tested tells the direction of one share well. Big numbers mean big moves, not a good trade.`, "small")}` : L.p("No chances of its own here: for funds they did not pass our test. What we can show is how far such funds usually move.", "We show no chances of its own here: for funds they did not pass our test. What we can show is how far such funds usually move.", "small")}
      ${L.p(`<b>How far:</b> 80% of such cases ended between ${px(v.lo)} (${pct(v.lo, 1, true)}) and ${px(v.hi)} (${pct(v.hi, 1, true)}).`, `<b>How far?</b> 8 out of 10 ended between ${px(v.lo)} (${pct(v.lo, 1, true)}) and ${px(v.hi)} (${pct(v.hi, 1, true)}). The other 2 moved even further.`, "small")}
      ${L.p(`<b>Higher or lower at all? A group number, not this ${kind[0]}'s own:</b> ${u}% of past ${mk} ${kind[0]}s with a similar score ended higher after 5 trading days (± ${e} points; ${cmp[0]}): ${leanHTML(v)}. That is why many names show the same number.`, `<b>Higher or lower at all? This is a number for the whole group, not this ${kind[1]}'s own:</b> out of 100 ${mk} ${kind[1]}s with a score like this, about ${u} ended higher a week (5 trading days) later and ${100 - u} did not (give or take ${e}); ${cmp[1]}. ${leanHTML(v)}. That is why many names show the same number.`, "small")}
      <div class="grid g2 small ud-why"><div><b>${L("For a rise", "What speaks for a rise")}</b>${list(T.filter((x) => x[1] > 0), L("nothing measurable", "nothing we can measure"))}</div><div><b>${L("For a drop", "What speaks for a drop")}</b>${list(T.filter((x) => x[1] < 0), L("nothing measurable", "nothing we can measure"))}</div></div>
      ${fallenHTML(r, row, S)}
      ${note}
      <details class="small"><summary>${L("How reliable is this?", "How good is this number?")}</summary>
        ${wk && WK ? weekCheck(WK, mk) : ""}
        ${L.p(`<b>The group number.</b> Nobody can know the next week: these chances only run from ${span}. Checked on 2020–${String(S.last || "").slice(0, 4)}, each year with only the years before it:`, `<b>The group number.</b> Nobody can know what happens next week: even the lowest and the highest score only give ${span}. We checked them on 2020–${String(S.last || "").slice(0, 4)}; for each year we used only what the years before it had shown:`)}
        <table class="small rec-t"><thead><tr><th class="num">${L("Predicted", "We would have said")}</th><th class="num">${L("Observed", "What came true")}</th><th class="num">${L("Cases", "Cases")}</th></tr></thead><tbody>${(C.said || []).map(([p, q, k]) => `<tr><td class="num">${pct(p, 1)}</td><td class="num">${pct(q, 1)}</td><td class="num">${k.toLocaleString("en-US")}</td></tr>`).join("")}</tbody></table>
        ${L.p(`${topOut[0]}${pct(C.inside, 0)} of those cases ended inside the 80% range. Counted before costs, without target or stop, on ${C.n.toLocaleString("en-US")} cases since ${String(C.first).slice(0, 4)}; the effect of the score is shrunk by its own uncertainty. The percentages for and against are average effects on the next 5 trading days. Delisted companies are missing, so real chances are probably a little lower.`, `${topOut[1]}${pct(C.inside, 0)} of those cases ended inside the "8 out of 10" range. We counted ${C.n.toLocaleString("en-US")} past cases since ${String(C.first).slice(0, 4)}, before costs and without a target or a stop. The small percentages above say how much each point added to or took from the next 5 trading days on average. Companies that have left the stock market since are missing, so the real chances are probably a little lower.`)}</details></div>`;
  }
  function cardHTML(g, row, r) {
    const QG = window.QUICKGRADE, M = window.METRICS, c = r.currency, p = g.plan, f = row.f, od = row.od, ev = row.ev, nw = row.nw, D = (s, f) => L.days(L.dual(s, f)), fund = !!r.is_etf;
    const lv = (x) => (x === p.entry || x === p.close ? M.price(r, x) : QG.show(r, x)), P = (x) => `${esc(c)} ${lv(x)}`, up1 = p.t1 / p.entry - 1, up2 = p.target / p.entry - 1, dnS = p.stop / p.entry - 1, nearDn = (p.near || p.stop) / p.entry - 1;
    const bar = (v, m) => `<span class="qt-bar"><span style="width:${Math.round(100 * Math.max(0, Math.min(1, v / m)))}%"></span></span>`;
    const rrNet = (p.target * (1 - g.cost.sell) - p.entry * (1 + g.cost.buy)) / (p.entry * (1 + g.cost.buy) - p.stop * (1 - g.cost.sell));
    const exit = QG.iso(QG.tradingDay(QG.dayOf(row.d), QG.H, r.market)), doc = LS.current(r.market), mk = (doc && doc.index) || (GRADES.market || {})[r.market] || {};
    // during the trading day: the price is that of the last trade, and the trade would start now instead of at the next opening
    const zone = window.LIVE.CITY[r.market], now = LS.state(r.market), tr0 = row.lv && row.lv.t && window.LIVE.day(row.lv.t, r.market) === row.d ? LS.hm(LS.minuteOf(row.lv.t, r.market)) : null;
    const nowOn = !!(tr0 && doc && !doc.over && (now.ses === "regular" || now.ses === "lunch"));
    const pc = (x) => pct(x, 0), sure = sureTxt(g.conf), since = String((((GRADES.history || {}).markets || {})[r.market] || {}).first || "2015").slice(0, 4), mkt = market(r.market);
    const tile = (label, value, sub) => `<div class="stat"><div class="label">${label}</div><div class="value">${value}</div><div class="muted small">${sub}</div></div>`;
    const tr = (...cells) => `<tr>${cells.map((x, i) => `<td${i ? ' class="num"' : ""}>${x}</td>`).join("")}</tr>`;
    const pts = (v, m) => `${p1(v)} ${L(`of ${m}`, `of ${m}`)}`, info = `<span class="muted">–</span>`, spts = (v, m) => (Math.abs(v) < 0.05 ? "" : v > 0 ? "+" : "−") + pts(Math.abs(v), m);
    const s = f.sup, S = QG.PARTS, part = { moment: row.pts.moment, strength: row.pts.strength, odds: g.points.odds, news: row.pts.news, safety: row.pts.safety }, keys = Object.keys(S);
    const [pill] = LABEL[g.label] || ["pill-na"], st = SIT[od.sit] || SIT.none, mo = row.mo, low = lowMark(row), N = QG.NEWS, MO = QG.MOMENT, SF = QG.SAFETY, O = QG.ODDS, ST = QG.STRENGTH;
    const h3 = (q, a, b) => `<h3>${keys.indexOf(q) + 1}. ${L(a, b)} <span class="muted small">${p1(part[q])} ${L(`of ${S[q]} points`, `of ${S[q]} points`)}</span></h3>`;
    const table = (rows) => `<div style="overflow:auto"><table class="small qt-t qt-p"><tbody>${rows.filter(Boolean).join("")}</tbody></table></div>`;
    const kind = D(QG.SETUP[row.kind] || QG.SETUP.none), place = row.rk ? L(`rank ${row.rk[0]} of ${row.rk[1]} in the ${mkt === "US" ? "US" : "Hong Kong"} list today`, `number ${row.rk[0]} of ${row.rk[1]} in the ${mkt === "US" ? "US" : "Hong Kong"} list today`) : "";
    const steps = ev.st.map(([key, v]) => { const t = key === "market" ? STATE[row.state] : STEP[key] || [key, key];
      const b = key === "market" && fund ? L(` × ${num(row.beta, 2)} (its beta)`, ` × ${num(row.beta, 2)} (how much this fund moves with the market)`) : ""; return `<tr><td>${both(t)}${b}</td><td class="num">${pct(v, 2, true)}</td></tr>`; }).join("");
    const end = [[["second target first", "it reaches the top of the target range first"], od.pt, od.rt], [["stop first", "it hits the stop first"], od.ps, od.rs], [["neither; sold at the close of day 5", "neither: you sell at the end of day 5"], od.pn, od.rn]];
    const srcLine = fund ? L("Company filings do not apply to a fund.", "A fund has no company news of its own.") : nw.ch === "official" ? L(r.market === "US" ? "Official filings read: every SEC filing of the last 5 trading days." : "Official filings read: every HKEXnews announcement of the last 5 trading days.", r.market === "US" ? "Official company news was read: everything this company filed with the SEC (the US regulator) in the last 5 trading days." : "Official company news was read: everything this company published on HKEXnews (the Hong Kong exchange's news site) in the last 5 trading days.") : L("Official filings could not be read, so a Buy is not possible today.", "The official company news could not be read, so it can't be a Buy today.");

    // the two news feeds: when they were last read. Read before the day of this price: too old to say that there is no news
    const FH = (doc && doc.headlines) || GRADES.headlines, fr = FH && (mkt === "US" ? FH.us : FH.world), fs = fr ? Date.parse(fr) / 1000 : 0, ft = fs ? `${LS.dayText(window.LIVE.day(fs, r.market))}, ${esc(window.LIVE.clock(fs, r.market))}` : "";
    const feedLine = fund ? "" : `<li class="muted">${!fs || window.LIVE.day(fs, r.market) < row.d
      ? L(`Analyst actions and news articles: data unavailable (${ft ? `last read ${ft}` : "never read"}); they count as neutral.`, `Analysts' opinions and news articles: data unavailable (${ft ? `last read ${ft}` : "never read"}), so they count as neutral.`)
      : mkt === "US" ? L(`Analyst actions and news articles (Defense World, Investing.com) judged by fixed rules, no AI; last read ${ft}.`, `Analysts' opinions and news articles (from Defense World and Investing.com) were judged by fixed rules, without AI; last read ${ft}.`)
        : L(`Analyst headlines (Investing.com; few cover Hong Kong stocks) judged by fixed rules, no AI; last read ${ft}.`, `Headlines on analysts' opinions (from Investing.com; few are about Hong Kong shares) were judged by fixed rules, without AI; last read ${ft}.`)}</li>`;

    // the news lists of the collector (engine/newsfeed.py): up to when the counted headlines go
    const eqAt = nw.eq && nw.eq.at, headLine = `<li class="muted">${eqAt ? L(`Headlines counted up to ${esc(window.PAGECORE.siteTime(eqAt, r.market))}.`, `Headlines were counted up to ${esc(window.PAGECORE.siteTime(eqAt, r.market))}.`) : L("News lists: data unavailable for this score; headlines count as neutral.", "The news lists could not be read for this score, so headlines count as neutral.")}</li>`;

    // why each part has its points, in a few words
    const newsWhy = nw.pts.length ? L(`${N.neutral} is neutral`, `${N.neutral} is neutral`) + nw.pts.map(([t, v]) => `; ${v > 0 ? "+" : "−"}${Math.abs(v)} ${L("for", "for")} ${D(t)}`).join("")
      : eqAt ? L(`${N.neutral} is neutral: nothing found that counts`, `${N.neutral} is neutral: nothing found that counts for or against it`)
        : L("not known: the news lists could not be read, which counts as neutral", "not known: the news lists could not be read for this score, so it counts as neutral");
    const why = {
      moment: kind,
      strength: isNum(f.rs) ? L(`12-month return above ${pc(f.rs)} of ${mkt} stocks`, `did better over 12 months than ${pc(f.rs)} of the ${mkt} shares here`) : L("less than a year of prices", "less than a year of prices"),
      odds: L(`P(gain) ${pc(g.win)}; expected value ${pct(g.net, 2, true)} after costs`, `${pc(g.win)} chance of a gain; ${pct(g.net, 2, true)} on average after costs`),
      news: newsWhy,
      safety: row.mv ? L(`P(sudden drop) ${pc(row.mv[2])}${row.due ? "; results due" : ""}`, `${pc(row.mv[2])} chance of a sudden drop (3% or more in a day)${row.due ? "; its results come out soon" : ""}`) : L("chance of a sudden drop unknown", "we don't know its chance of a sudden drop"),
    };
    const most = keys.map((q) => S[q]).join(" + "), sum = keys.map((q) => p2(part[q])).join(" + ");
    const scoreTable = `<div style="overflow:auto"><table class="small qt-subs"><thead><tr><th>${L("Part", "Part of the score")}</th><th class="num">${L("Points", "Points")}</th><th>${L("Reason", "Why")}</th></tr></thead><tbody>
      ${keys.map((q) => `<tr><td><b>${D(QG.NAMES[q])}</b></td><td class="num" style="white-space:nowrap">${bar(part[q], S[q])} <b>${p1(part[q])}</b> ${L(`of ${S[q]}`, `of ${S[q]}`)}</td><td class="muted">${why[q]}</td></tr>`).join("")}
      <tr class="qt-sum"><td><b>${L("Total score", "All parts together")}</b></td><td class="num" style="white-space:nowrap"><b>${g.raw} ${L("of 100", "of 100")}</b></td><td class="muted">${sum} = ${p2(g.sum)}. ${L(`Maximum: ${most} = 100`, `The most possible is ${most} = 100`)}</td></tr>
      ${g.cap ? `<tr><td><b>${L("After the cap", "After the limit")}</b></td><td class="num"><b>${g.score} ${L("of 100", "of 100")}</b></td><td class="muted">${g.cap === 49 ? L("limit 49: see the reason above", "held at 49: see the reason above") : g.cap === 59 ? (row.risk ? L("limit 59: a sudden drop is too likely for a quick trade", "held at 59: a sudden drop is too likely for a quick trade") : L("limit 59: a lasting cause or an open danger in the news", "held at 59: bad news that will probably last, or an open danger")) : L("limit 64: a Buy condition is missing", "held at 64: something needed for a Buy is missing")}</td></tr>` : ""}
      </tbody></table></div>`;

    // a share that becomes another thing within these days: the levels and chances would be measured on a scale that is gone by then
    if (row.change) return `<div class="card qt"><h2>⚡ ${L("Quick-trade check: up to 5 trading days", "Quick-trade check: a good moment to buy it for up to a week (5 trading days)?")}</h2>
      <p><span class="pill ${pill}" style="font-size:13px">${esc(g.label)}</span> <b style="font-size:18px">${g.score}/100</b> <span class="small">${headline(g, S, r.market, row)}</span></p>
      <p class="notice small warn-t" id="qt-below" hidden></p>
      <div id="nx-box"></div>
      ${exBits(row, r).map(([a, b]) => `<p class="notice small">${L(a, b)}</p>`).join("")}
      <div class="grid g4 qt-tiles">${tile(tr0 ? L("Last trade", "Price now") : L("Last close", "Last closing price"), P(p.close), tr0 ? `${day(row.d)}, ${tr0} ${zone}` : day(row.d))}</div>
      ${LS.boxHTML(r, row, (x) => M.price(r, x))}</div>`;

    // 1 moment
    const lift = row.lift && { break: [`Breakout on ${num(f.vr, 1)} times the average volume: at least ${p1(row.lift[1])} points`, `A breakout with ${num(f.vr, 1)} times its usual trading earns at least ${p1(row.lift[1])} points`],
      good: [`Strong reaction to results (Hong Kong): at least ${p1(row.lift[1])} points`, `A jump after good results (Hong Kong) earns at least ${p1(row.lift[1])} points`],
      loser: [`Year-end rebound window for the year's losers (US stocks down 20% or more over 250 trading days at the last full close; last 5 trading days of the year)${row.lift[1] < MO.loser ? `, fewer than ${MO.loser} because the price has just run up` : ""}: at least ${p1(row.lift[1])} points`, `One of the year's losers: at the last closing price it was down 20% or more over 250 trading days, and these are the last 5 trading days of the year (US only)${row.lift[1] < MO.loser ? `, fewer than ${MO.loser} because its price has just jumped` : ""}: at least ${p1(row.lift[1])} points`] }[row.lift[0]];
    const momentTable = table([
      tr(L("Ordinary day (starting point)", "An ordinary day: the starting point"), "", p1(mo.usual)),
      tr(L(`Pullback in a strong uptrend: RSI(2) ${num(f.rsi2, 1)} (20 earns nothing, 5 or less earns all) × 12-month relative strength (50% earns nothing, 90% earns all) × uptrend`, `A short dip in a strong, rising ${fund ? "fund" : "share"}: its 2-day RSI is ${num(f.rsi2, 1)} (from 20 down to 5, points rise), it must have beaten more than 50% of the others over 12 months (all points at 90%), and its trend must point up`),
        f.a200 && f.o200 ? L("trend up", "trend up") : L("no uptrend", "trend not up"), spts(mo.dip, MO.dip)),
      tr(L(`Low price: ${low} of 10 on the scale below (the larger of this and the pullback counts)`, `Low price: ${low} of 10 on the "how low" scale below (only the larger of this and the short dip counts)`), "", spts(mo.low, MO.rebound)),
      tr(L("Extended: 5-day return above 5%, or RSI(14) above 70 with a 20-day return of at least 2%", "It has just run up: more than 5% in 5 trading days, or its 14-day RSI is above 70 and it rose at least 2% in 20 trading days"), `${pct(f.r5, 1, true)} / ${num(f.rsi)}`, spts(mo.run, MO.run[0])),
      lift ? tr(L(esc(lift[0]), esc(lift[1])), "", p1(row.lift[1])) : "",
    ]);
    const lowTable = table([
      tr(L("5-day return", "Change over the last 5 trading days"), `<b>${pct(f.r5, 1, true)}</b>`),
      tr(L("20-day return", "Change over the last 20 trading days"), `<b>${pct(f.r20, 1, true)}</b>`),
      tr(L("Distance to the 20-day moving average", "Compared with its average price of the last 20 days"), `<b>${pct(f.d20, 1, true)}</b>`),
      tr(L("RSI(14); below 30 is “oversold”", "RSI, a 0–100 gauge of recent falls and rises over 14 days; under 30 is called \"oversold\""), `<b>${num(f.rsi, 1)}</b>`),
      tr(L("Distance to the nearest support (dividends taken off earlier lows)", "Distance to the nearest earlier low (support), where falls stopped before; dividends paid since are taken off"), s ? `<b>${pct(s[0] / p.close - 1, 1, true)}</b> (${P(s[0])})` : L("none below", "none below")),
      tr(L("Against the 50-day and 200-day moving averages", "Compared with its average price of the last 50 and 200 days"), `${pct(f.d50, 1, true)} / ${pct(f.d200, 1, true)}`),
      tr(L("Below the 250-day high; 12-month return", "Below its highest price in 250 trading days; change over 12 months"), `${pct(f.dd, 1, true)} / ${pct(f.r250, 1, true)}`),
      tr(`<b>${L("Taken together (0 = not low, 10 = extremely low)", "All together (0 = not low, 10 = extremely low)")}</b>`, `<b>${low} ${L("of 10", "of 10")}</b>`),
    ]);
    // 2 strength
    const strengthTable = table([
      tr(L(`12-month return, last month excluded${isNum(f.mom) ? `: ${pct(f.mom, 1, true)}` : ""}; share of ${mkt} stocks with a lower one`, `Change over 12 months, leaving out the last one${isNum(f.mom) ? `: ${pct(f.mom, 1, true)}` : ""}; how many of the ${mkt} shares here did worse`), isNum(f.rs) ? `<b>${pc(f.rs)}</b>` : L("unknown", "unknown"), pts(row.st.rank, ST.rank)),
      tr(L("Price above its 200-day moving average", "Price above its average of the last 200 days"), `<b>${f.a200 ? L("yes", "yes") : L("no", "no")}</b>`, pts(row.st.above200, ST.above200)),
      tr(L("50-day average above the 200-day average", "Its 50-day average is above its 200-day average"), `<b>${f.o200 ? L("yes", "yes") : L("no", "no")}</b>`, pts(row.st.trend50, ST.trend50)),
    ]);
    // 3 odds
    const oddsTable = table([
      tr(L("Position ends with a gain after costs", "The trade ends with a gain after costs"), `<b>${pc(g.win)}</b>`, pts(g.rise.win, O.win[0])),
      tr(L("Expected value after costs", "Average result after costs"), `<b>${pct(g.net, 2, true)}</b>`, pts(g.rise.avg, O.avg[0])),
      tr(L("Sharp rise: touches +8% within 5 trading days", "Sharp rise: up 8% or more at some point within 5 trading days"), `<b>${pc(od.up)}</b>`, info),
      tr(L(`First target: ${P(p.t1)} (${pct(up1, 1, true)}, 1 ATR), before the stop`, `Reaches the lower target, ${P(p.t1)} (${pct(up1, 1, true)}, 1 typical day's move), before the stop`), `<b>${pc(od.p1)}</b>`, info),
      tr(L(`Second target: ${P(p.target)} (${pct(up2, 1, true)}, 2 ATR), before the stop`, `Reaches the higher target, ${P(p.target)} (${pct(up2, 1, true)}, 2 typical days' moves), before the stop`), `<b>${pc(od.pt)}</b>`, info),
      tr(p.near ? L(`Nearer stop, used only for these probabilities (your stop is the emergency stop): ${P(p.near)} (${pct(nearDn, 1, true)}), before the second target`, `Falls to ${P(p.near)} (${pct(nearDn, 1, true)}) before the higher target. We use this nearer stop only to work out these chances: your own stop is the emergency stop`)
        : L(`Stop: ${P(p.stop)} (${pct(nearDn, 1, true)}), before the second target`, `Hits the stop, ${P(p.stop)} (${pct(nearDn, 1, true)}), before the higher target`), `<b>${pc(od.ps)}</b>`, info),
    ]);
    // 5 safety
    const safetyTable = table([
      tr(L("Sudden drop (a day that closes 3% or more lower) within 5 trading days", "A sudden drop (one day that ends 3% or more lower) within 5 trading days"), row.mv ? `<b>${pc(row.mv[2])}</b>` : L("unknown", "not known"), pts(row.sf.sudden, SF.sudden[0])),
      tr(L("Touches −8% or lower within 5 trading days", "A fall of 8% or more at some point within 5 trading days"), `<b>${pc(od.dn)}</b>`, info),
      tr(L("Support below the price (dividends taken off earlier lows)", "An earlier low below the price, where buyers stepped in before (support; dividends paid since are taken off)"), s ? P(s[0]) : L("none", "none"), pts(row.sf.support, SF.support)),
      tr(L("No results due within 5 trading days", "No results come out within 5 trading days"), row.due ? L(`due ${row.due.date}`, `due ${row.due.date}`) : row.nodate ? L("date unknown", "we don't know the date") : L("none due", "none due"), pts(row.sf.due, SF.due)),
      tr(L("Typical daily turnover (US$200,000 earns nothing, US$1 million half, US$5 million all)", "Traded on a typical day (US$200,000 earns nothing, US$1 million half, US$5 million all)"), isNum(f.usd) ? `US$${num(f.usd)}` : L("not reported", "not known"), pts(row.sf.turnover, SF.turnover)),
    ]);
    const knife = [
      s ? L(`Nearest support: <b>${P(s[0])}</b>, ${s[1].toFixed(1)} ATR below the price (${s[2]}-day low${s[3] ? `, ${L.days(s[3])}` : ""}). A close below it would signal that a decline is continuing`, `The nearest price where buyers stepped in before (support) is <b>${P(s[0])}</b>, ${s[1].toFixed(1)} typical days' moves below (its lowest price in ${s[2]} days, on ${L.days(s[3])}). A close below it is a sign that a fall goes on`)
        : L("<b>No support below</b>: the price is at its lowest of the past 250 trading days, so there is no earlier low to stop a fall", "<b>No earlier low below it</b>: the price is at its lowest of the past 250 trading days, so there is no old floor (support) that could stop a fall"),
      isNum(f.d50) && isNum(f.d200) && f.d50 < 0 && f.d200 < 0 ? L(`Below its 50-day (${pct(f.d50, 1, true)}) and 200-day (${pct(f.d200, 1, true)}) moving averages: the longer trend is down`, `It is below its average price of the last 50 days (${pct(f.d50, 1, true)}) and of the last 200 days (${pct(f.d200, 1, true)}): the longer trend points down`) : "",
      row.due ? (row.due.after ? L(`<b>Results came out after this price</b> (${row.due.date}): the next price can jump`, `<b>Its results came out after this price</b> (${row.due.date}), so the next price can jump`)
        : row.due.notice ? L(`<b>Early company notice expected around ${row.due.date}</b> (as last year): the price can gap through the stop`, `<b>It may give an early notice about its figures around ${row.due.date}</b> (as it did last year): the price can jump past the stop`)
        : L(`<b>Results due ${row.due.sure ? "on" : "around"} ${row.due.date}</b>${row.due.sure ? "" : " (estimated)"}: the price can gap through the stop`, `<b>Its results come out ${row.due.sure ? "on" : "around"} ${row.due.date}</b>${row.due.sure ? "" : " (our estimate)"}: the price can jump past the stop`)) : "",
      isNum(f.usd) && row.sf.turnover < 0.97 * SF.turnover ? L(`Typical daily turnover of only about US$${num(f.usd)}: orders can move the price`, `Only about US$${num(f.usd)} of it is traded on a typical day, so your own order can move the price`) : "",
      row.nodate ? L("<b>Next results date unknown</b> to our sources: look it up before trading, because the price can gap through the stop on that day", "<b>We don't know when its next results come out</b>: look the date up before you trade, because the price can jump past the stop on that day") : "",
    ].filter(Boolean);
    const B = p.line ? buyRecord(past(r.market)) : null;                  // a Buy: sold by its own rule, so its tiles show that rule's record instead of the targets'
    return `<div class="card qt"><h2>⚡ ${L("Quick-trade check: up to 5 trading days", "Quick-trade check: a good moment to buy it for up to a week (5 trading days)?")}</h2>
      <p><span class="pill ${pill}" style="font-size:13px">${esc(g.label)}</span> <b style="font-size:18px">${g.score}/100</b> <span class="small">${headline(g, S, r.market, row)}</span></p>
      <p class="notice small warn-t" id="qt-below" hidden></p>
      ${buyHTML(g, r, row, nowOn)}
      <div id="nx-box"></div>
      ${riseHTML(g, r, row)}
      ${window.PACEBOX ? window.PACEBOX.html(r, row, GRADES) : ""}
      ${checksHTML(g, r, row)}
      ${twoQuestions(g, row, r.scorecard)}
      ${g.score >= 60 ? recordPanel(r.market) : ""}
      ${LS.boxHTML(r, row, (x) => M.price(r, x))}
      <p class="small"><b>${L("Set-up", "What is happening now")}:</b> ${kind}${place ? ` · ${place}` : ""}${g.label === "Avoid" ? `<br><span class="muted">${L("“Avoid” means no quick trade now. It is not a view on holding this for years; see the long-term rating for that.", "\"Avoid\" means: no quick trade now. It says nothing about keeping it for years; the long-term rating on this page is for that.")}</span>` : ""}</p>
      <div class="grid g4 qt-tiles">
        ${tr0 ? tile(L("Last trade", "Price now"), P(p.close), L(`${day(row.d)}, ${tr0} ${zone}`, `price of ${day(row.d)}, ${tr0} ${zone}`))
          : tile(L("Last close", "Last closing price"), P(p.close), L(`close of ${day(row.d)}`, `closing price of ${day(row.d)}`))}
        ${tile(L("How low", "How low it is now"), `${low}<span class="muted small"> / 10</span>`, lowBits(f).slice(0, 3).map((x) => `<span class="nw">${both(x)}</span>`).join(" · ") + (f.dv ? ` (${both(DIV)})` : ""))}
        ${tile(L("Target range", "Target price range"), `${lv(p.t1)} – ${lv(p.target)}`, L(`<b>${pct(up1, 1, true)} to ${pct(up2, 1, true)}</b> within 5 trading days`, `a rise of <b>${pct(up1, 1, true)} to ${pct(up2, 1, true)}</b>, within 5 trading days`))}
        ${B ? tile(L("Past Buys with a gain", "Past Buys that ended with a gain"), `${B.two}%`, L(`any US stock sold the same way: ${B.any}%`, `any US share, sold the same way: ${B.any}%`))
          + tile(L("Emergency stop", "Emergency stop (sell if it falls to)"), P(p.stop), L(`${pct(dnS, 1, true)}, fixed on the day of purchase`, `${pct(dnS, 1, true)}; it stays where it is from the day you buy`))
          + tile(L("Selling line", "Sell at the close if above"), P(nowOn ? p.line[0] : p.line[1]), nowOn ? L("today's close above it = sell", "if today ends above it, sell; tomorrow there is a new number") : L("next session's close above it = sell", "if the next trading day ends above it, sell; every day there is a new number"))
          + tile(L("Mean past result, net", "Average result of past Buys"), pct(B.q.net, 2, true), L(`2018–${B.last}, per trade after costs; ${pct(B.o.net, 2, true)} in ${B.o.from}–${B.o.to}`, `per trade after costs in 2018–${B.last}; ${pct(B.o.net, 2, true)} in ${B.o.from}–${B.o.to}`)) : `
        ${tile(L("P(target before stop)", "Chance to get there before the stop"), `${pc(od.p1)} / ${pc(od.pt)}`, L("first target / second target", "lower target / higher target"))}
        ${tile(L("Stop-loss", "Sell to limit the loss at (stop)"), P(p.stop), L(`${pct(dnS, 1, true)}; hit first in ${pc(od.ps)} of cases`, `${pct(dnS, 1, true)}; it is hit first in ${pc(od.ps)} of cases`))}
        ${tile(L("Reward-to-risk", "Possible gain for each 1 risked"), `${p.rr.toFixed(2)} : 1`, L(`second target (reached in ${pc(od.pt)}); net of costs ${rrNet.toFixed(2)} : 1`, `if it gets to the higher target (chance ${pc(od.pt)}); after costs ${rrNet.toFixed(2)} : 1`))}
        ${tile(L("Expected value, gross", "Average result of this trade"), pct(ev.g, 2, true), L(`${pct(g.net, 2, true)} net of the usual ${pct(g.cost.roundTrip, 2)} costs; ${g.seasonal ? `${pct(g.usual, 2, true)} with an ordinary week's market average, so ` : ""}${sure}% confidence that it is above zero, from the past cases alone`, `after the usual costs of ${pct(g.cost.roundTrip, 2)}: ${pct(g.net, 2, true)}${g.seasonal ? `, but in an ordinary week it would be ${pct(g.usual, 2, true)}. So we are` : ", and we are"} ${sure}% sure that it is above zero, going by the past cases alone`))}`}
        ${tile(L("P(+8% or more)", "Chance of a sharp rise (8% or more)"), pc(od.up), L(`at some point within 5 trading days; P(−8% or more): ${pc(od.dn)}`, `at some point within 5 trading days; a fall of 8% or more: ${pc(od.dn)}`))}
      </div>
      ${B ? L.p("The target range only shows how far the price typically moves. A Buy is not sold at a target: in our tests fixed targets cost more than they brought.", "The target range only shows how far the price typically moves. A Buy is not sold at a target: in our tests, fixed targets cost more than they brought.", "small muted") : L.p("The targets mark how far the price typically moves; they are not a prediction that it will get there. The average of all endings is the expected value, which is much smaller.", "The target range shows how far the price typically moves. It is not a promise that it gets there: many trades never do. That is why the average result is much smaller than the rise to the target.", "small muted")}
      ${B ? L.p("<b>Already bought?</b> The emergency stop here is for an entry now. Keep the one of your entry day and never lower it. Enter your purchase in “When to sell” below: it follows the rule day by day, also after the label has changed.", "<b>Already bought it?</b> The emergency stop here is for someone who buys now. Keep the one from the day you bought and never move it lower. Fill in your purchase in the card \"When to sell\" below: it follows the steps day by day, also when the label is no longer Buy.", "small") : L.p("<b>Already bought?</b> These levels are for an entry now and move with the price. Keep the stop, the targets and the time limit of your entry day; never lower a stop because the price fell.", "<b>Already bought it?</b> These prices are for someone who buys now, and they move with the price. Keep the stop, the targets and the last day from the day you bought. Never move your stop lower because the price fell.", "small")}
      ${costHTML(g, f)}
      ${yearendHTML(g, row, r.market)}
      ${exBits(row, r).map(([a, b]) => `<p class="notice small">${L(a, b)}</p>`).join("")}
      ${g.label === "Buy" ? L.p(`<b>Invalidation:</b> the emergency stop at ${P(p.stop)}, new bad company news, or no close above the 5-day average within 5 trading days.`, `<b>What would prove it wrong:</b> it falls to the emergency stop at ${P(p.stop)}, new bad news comes from the company, or no day closes above its 5-day average within 5 trading days.`, "small")
        : `<p class="small" style="margin-bottom:4px"><b>${L("Conditions still missing for a Buy", "What is still missing for a Buy")}</b></p><ul class="small">${g.hard.concat(g.gates).map((t) => `<li>${D(t)}</li>`).join("") || `<li>${L("a higher score (65 or more)", "a higher score (65 or more)")}</li>`}</ul>`}
      ${B ? "" : `<details><summary>${L("Trade plan", "The trade it would be")}</summary>
      <ol class="small">
        ${nowOn ? L.li(`<b>Entry:</b> ${now.ses === "lunch" ? "when trading resumes at 13:00" : "now"}, near ${P(p.entry)} (the trade of ${tr0} ${zone}); check the current quote first; no trade below the stop or above the second target.`, `<b>Buy</b> ${now.ses === "lunch" ? "when trading starts again at 13:00" : "now"}, near ${P(p.entry)} (the price of ${tr0} ${zone}). Look at the current price in your broker's app first. Don't buy if it is already below the stop or above the higher target.`)
          : L.li(`<b>Entry:</b> at the next open, near ${P(p.entry)}; no trade if it opens below the stop or above the second target.`, `<b>Buy</b> when the market opens next, near ${P(p.entry)}. Don't buy if it opens below the stop or above the higher target.`)}
        ${L.li(`<b>Stop-loss:</b> ${P(p.stop)} (${pct(dnS, 1, true)}), ${s && s[1] <= 1.75 ? "just below the nearest support, 1 to 2 ATR away" : "1.5 ATR below the price"}. A close below it invalidates the idea.`, `<b>Stop:</b> sell if it falls to ${P(p.stop)} (${pct(dnS, 1, true)}), ${s && s[1] <= 1.75 ? "just under the nearest earlier low, 1 to 2 typical days' moves away" : "1.5 typical days' moves below the price"}. A close below it means the idea was wrong.`)}
        ${L.li(`<b>Take profit:</b> ${P(p.t1)} (first target) to ${P(p.target)} (second target). The probabilities above assume selling at the second.`, `<b>Take the gain</b> between ${P(p.t1)} (lower target) and ${P(p.target)} (higher target). The average result above assumes you wait for the higher one.`)}
        ${L.li(`<b>Time limit:</b> sell at the close of the 5th trading day (around ${day(exit)}).`, `<b>Time limit:</b> if neither has happened, sell at the end of the 5th trading day (around ${day(exit)}).`)}
      </ol></details>`}
      <details><summary>${L("Position size", "How much to buy")}${g.label === "Buy" ? "" : L(" (if it qualifies)", " (if it became a Buy)")}</summary>
      <div class="qt-size">${sizeHTML(g, r, row)}</div></details>
      ${scoreTable}
      <details class="qt-work"><summary>${L("The workings: how each part was scored", "The workings: where each part's points come from")}</summary>

      ${h3("moment", "Entry timing: is now a good moment?", "Is now a good moment?")}
      ${momentTable}
      <h4>${L("How low is it now?", "How low is it now?")}</h4>
      ${lowTable}
      ${f.dv ? L.p(`Returns include the dividend of ${P(f.dv)} (ex-dividend within the last 20 trading days).`, `The dividend of ${P(f.dv)} paid out in the last 20 trading days is added back, so it doesn't look like a fall.`, "small muted") : ""}
      ${nw.cause ? `<p class="small"><b>${L("Cause of the decline", "Why it is low")}:</b> ${D(nw.cause[1])}.${nw.cause[2] ? link(nw.cause[2]) : ""}</p>` : `<p class="small muted">${L("No unusual decline to explain.", "It hasn't had an unusual fall, so there is no fall to explain.")}</p>`}

      ${h3("strength", "Relative strength and trend", "Is it one of the strong ones?")}
      ${strengthTable}

      ${h3("odds", "Probability and size of the gain", "How likely and how big is a gain?")}
      ${B ? L.p("These chances give the points of the score. They come from the trade with fixed targets and a near stop on which the score was built; a Buy is sold in another way (see above), with its own record.", "These chances decide the points of the score. They come from the trade with fixed targets and a near stop that the score was built on. A Buy is sold in another way (the steps above), and that way has its own record.", "small") : ""}
      ${oddsTable}
      ${L.p(`Probabilities are empirical: this trade (same stop and targets in ATRs) replayed on ${num(od.n)} past ${esc(r.market)} cases on ${num(od.days)} days since ${since} when ${esc(st[0])}, re-weighted so that their mean equals the expected value below.`, `The chances are counted from real past prices: the same kind of trade was replayed ${num(od.n)} times, on ${num(od.days)} days since ${since} when ${esc(st[1])} (${esc(r.market)}), and then adjusted so that their average fits the average result worked out below.`, "small muted")}
      <details class="small"><summary>${L("Expected value, step by step", "The average result, step by step")}</summary>
        <div class="grid g2"><div style="overflow:auto"><table class="small"><thead><tr><th>${L("Where the mean comes from (measured averages)", "Where the average comes from (measured in the past)")}</th><th class="num">%</th></tr></thead><tbody>${steps}
          <tr><td><b>${L("Mean before costs", "Average before costs")}</b></td><td class="num"><b>${pct(ev.g, 2, true)}</b></td></tr>
          <tr><td>${L("Round-trip transaction costs", "Cost to buy and sell")}</td><td class="num">−${pct(g.cost.roundTrip, 2)}</td></tr>
          <tr><td><b>${L("Expected value after costs", "Average result after costs")}</b></td><td class="num"><b>${pct(g.net, 2, true)}</b></td></tr></tbody></table></div>
        <div style="overflow:auto"><table class="small"><thead><tr><th>${L("Outcome", "How it can end")}</th><th class="num">${L("Probability", "Chance")}</th><th class="num">${L("Mean result", "Average result then")}</th><th class="num">${L("Product", "Chance × result")}</th></tr></thead><tbody>
          ${end.map(([t, q, v]) => `<tr><td>${both(t)}</td><td class="num">${pct(q, 1)}</td><td class="num">${pct(v, 2, true)}</td><td class="num">${isNum(v) ? pct(q * v, 2, true) : "–"}</td></tr>`).join("")}
          <tr><td><b>${L("Sum: mean before costs", "Added up: average before costs")}</b></td><td class="num"></td><td class="num"></td><td class="num"><b>${pct(od.pt * (od.rt || 0) + od.ps * (od.rs || 0) + od.pn * (od.rn || 0), 2, true)}</b></td></tr></tbody></table></div></div>
        ${g.seasonal && ev.u ? L.p(`Uncertainty: with an ordinary week's market average instead of the turn-of-the-year one, the mean before costs is ${pct(ev.u[0], 2, true)} ± ${pct(ev.u[1], 2)} (standard error), hence ${sure}% confidence that the expected value after costs is above zero (the lower of the two confidences counts). It knows only the past cases: companies that left the market are missing from them and the rule was chosen after seeing them, so the true confidence is lower.`, `How sure are we? The gain around New Year comes from few years, so we also work it out with an ordinary week's market average: ${pct(ev.u[0], 2, true)} before costs, give or take ${pct(ev.u[1], 2)}. That makes us ${sure}% sure that the average result after costs is really above zero (the lower of the two answers counts). But this counts past cases only. Companies that left the stock market are missing from them, and we made the rule after seeing them. So in real life we are less sure than that.`)
          : L.p(`Uncertainty of the mean: ±${pct(ev.se, 2)} (standard error), hence ${sure}% confidence that the expected value after costs is above zero. It knows only the past cases, so the true confidence is lower.`, `This average is itself uncertain, by about ±${pct(ev.se, 2)}. So we are ${sure}% sure that the average result after costs is really above zero. But this counts past cases only, so in real life we are less sure than that.`)}</details>
      <p class="small" style="margin-bottom:4px"><b>${L("Possible catalysts", "What could make it rise")}</b></p>
      <ul class="small">${nw.why.map(([t, u]) => `<li>${D(t)}${u ? link(u) : ""}</li>`).join("")}${row.ahead ? L.li(`At today's price it would score <b>${row.ahead.g}</b> (${row.ahead.v}) once that window opens at the close of ${day(row.ahead.day)}.`, `At today's price it would score <b>${row.ahead.g}</b> (${row.ahead.v}) when those days start, at the close of ${day(row.ahead.day)}.`) : ""}</ul>
      ${(nw.note || []).length ? `<p class="small" style="margin-bottom:4px"><b>${L("Also relevant", "Also good to know")}</b></p><ul class="small">${nw.note.map(([t, u]) => `<li>${D(t)}${u ? link(u) : ""}</li>`).join("")}</ul>` : ""}

      ${h3("news", "News", "News")}
      <ul class="small"><li>${L(`Starts at ${N.neutral} (neutral)`, `It starts at ${N.neutral}, which is neutral`)}</li>${nw.pts.map(([t, v, u]) => `<li>${v > 0 ? "+" : "−"}${Math.abs(v)}: ${D(t)}${u ? link(u) : ""}</li>`).join("")}
        <li class="muted">${srcLine}</li>${feedLine}${headLine}</ul>
      ${h3("safety", "Downside protection (falling-knife check)", "How safe is it if things go wrong? (falling-knife check)")}
      ${safetyTable}
      <ul class="small">${knife.map((x) => `<li>${x}.</li>`).join("")}</ul></details>
      ${window.NEWSBOX ? window.NEWSBOX.html(r, row) : ""}
      <details class="small"><summary>${L("Scoring methodology", "How this score works")}</summary>${methodHTML(GRADES)}
        ${L.p(`Prices: ${tr0 ? `last trade of ${day(row.d)}, ${tr0} ${zone}` : `close of ${day(row.d)}`}${mk.day ? `; index 5-day return ${pct(mk.r5, 1, true)}` : ""}. Not investment advice.`, `${tr0 ? `The price is the last trade of ${day(row.d)}, ${tr0} ${zone}` : `Prices are the closing prices of ${day(row.d)}`}${mk.day ? `; the whole market moved ${pct(mk.r5, 1, true)} in 5 trading days` : ""}. This is not advice on what to buy.`)}</details>
    </div>`;
  }

  // the method, shared by the stock page and the Quick trades page. G: quick_grades.json (for the test results)
  function methodHTML(G) {
    const i = (a, b) => L.li(a, b), T = (m) => ((((G || {}).history || {}).markets || {})[m] || {}), al = (m, k) => { const q = ((T(m).tested || {})[k] || {}).all; return q ? pct(q.alike[0], 2, true) : "–"; };
    const miss = ((B) => (!B ? [] : [B.q.net_t < 3 ? [`t ${B.q.net_t.toFixed(1)}, 3 required`, `a t-value of ${B.q.net_t.toFixed(1)}, 3 is needed`] : null, B.q.strict.net[1] < 2 ? [`t ${B.q.strict.net[1].toFixed(1)} with each year as one case, 2 required`, `counted year by year only ${B.q.strict.net[1].toFixed(1)}, 2 is needed`] : null,
      B.lost > Math.max(1, Math.floor(B.years / 5)) ? [`a loss in ${B.lost} of ${B.years} years`, `the average Buy lost money in ${B.lost} of ${B.years} years`] : null].filter(Boolean)))(buyRecord(T("US")));
    const Q = window.QUICKGRADE, HB = buyRecord(T("US")), wy = Q.whyNot(T("US"), "US", "yearend"), wf = Q.whyNot(T("US"), "US", "fund"), wh = Q.whyNot(T("HK"), "HK", "other");
    const nn = (q) => (q.n || 0).toLocaleString("en-US"), md = (((G || {}).history || {}).midday || {}).US || {};
    return `<ul>
      ${i(`<b>Definition.</b> A professional quick trade is not “a low price that must rise”. It is a strong security at a good moment (a short pullback, a breakout, a strong reaction to results) with a reason, a planned exit, a limited loss, enough liquidity and a small positive expected value after costs, repeated many times at small size. In this site's own history since 2015, stocks that had merely fallen 5% or more in 5 trading days did no better than equally volatile stocks (US ${al("US", "fell5")}, Hong Kong ${al("HK", "fell5")} within 5 trading days); short pullbacks in strong stocks did (US ${al("US", "dip")}, Hong Kong ${al("HK", "dip")}). Long positions only.`,
        `<b>What a professional quick trade is.</b> Not "a low price that must go up". It is a strong share at a good moment (a short dip, a breakout, a jump after good results), with a reason, a planned exit, a limited loss, enough trading to get out again, and a small gain on average after costs, done many times with small amounts. In our own history since 2015, shares that had simply fallen 5% or more in 5 trading days did no better than other shares that jump around as much (US ${al("US", "fell5")}, Hong Kong ${al("HK", "fell5")} within 5 trading days). Short dips in strong shares did do better (US ${al("US", "dip")}, Hong Kong ${al("HK", "dip")}). Only for buying, not for betting on falls.`)}
      ${i("<b>Score = entry timing (0–30) + relative strength and trend (0–20) + odds after costs (0–20) + news (0–10) + downside protection (0–20).</b> The maxima add up to 100. The label is set only by the score: Buy 65–100, Watch 60–64, Avoid 0–59. Buy must be earned in our test, and so far only US stocks have (not funds, not Hong Kong). There are at most 6 a day: the names with enough points that rose most over 12 months (the last month left out); the others stop at 64. Where past trades with 60 to 64 points made no money after costs, the table “Past results” says so. Avoid means no quick trade now, not a view on holding for years.", "<b>Score = is now a good moment (0–30) + is it one of the strong ones (0–20) + how likely and big a gain is (0–20) + news (0–10) + how safe it is if things go wrong (0–20).</b> The most possible adds up to 100. The label comes only from the score: Buy 65–100, Watch 60–64, Avoid 0–59. The word Buy must be earned in our test, and so far only US shares have (not funds, not Hong Kong). There are at most 6 a day: the names with enough points that rose most over 12 months (the last month left out); the others stop at 64. Where past trades with 60 to 64 points made no money after costs, the table “Past results” says so. Avoid means no quick trade now; it says nothing about keeping it for years.")}
      ${i("<b>Entry timing:</b> an ordinary day earns 10. A pullback adds up to 20: RSI(2), scaled linearly from 20 down to 5, times relative strength, scaled linearly from 50% to 90%, and only with the price above its 200-day average and the 50-day average above the 200-day; or, if larger, a low price adds up to 5. Extended prices lose up to 10 (5-day return from 5% to 15%, or RSI(14) from 70 to 85). Breakouts (50-day closing high out of a quiet range) earn at least 15 to 20 (volume 1.5 to 3 times the average), strong reactions to results in Hong Kong at least 28, the year's losers in the US (down 20% or more over 250 trading days at the last full close) at least 30 in the last 5 trading days of the year, fading to 10 as the price runs up (the same 5% to 15%, or RSI(14) 70 to 85).", "<b>Is now a good moment?</b> An ordinary day earns 10. A short dip adds up to 20: the lower the 2-day RSI (from 20 down to 5) and the stronger the share (from beating 50% of the others to 90%), the more, and only if its trend points up (price above its 200-day average and its 50-day average above the 200-day). Or, if that is more, a low price adds up to 5. A price that has just run up loses up to 10 (5% to 15% in 5 trading days, or RSI from 70 to 85). A breakout (above its highest price in 50 days, after a quiet spell) earns at least 15 to 20 (trading 1.5 to 3 times the usual), a jump after good results in Hong Kong at least 28, and one of the year's losers in the US (it was down 20% or more over 250 trading days at the last full closing price) at least 30 in the last 5 trading days of the year, falling to 10 if its price has already jumped (the same 5% to 15%, or RSI 70 to 85).")}
      ${i("<b>How low (0–10):</b> 5-day return (a third of the scale, full at −10%); 20-day return (full at −20%), distance to the 20-day average (full at −10%), RSI(14) (full at 25, none at 50) and distance to the nearest support (full within 1 ATR, none at 3), a sixth each. Dividends are added back. It earns at most 5 points, because being low alone did not predict a rebound.", "<b>How low it is (0–10):</b> a third of it comes from the change over 5 trading days (all at −10%), and a sixth each from the change over 20 days (all at −20%), the distance below its 20-day average price (all at −10%), the 14-day RSI (all at 25, nothing at 50) and how close the nearest earlier low is (all within 1 typical day's move, nothing at 3). Dividends are added back. It earns 5 points at most, because being low alone did not lead to a bounce in our tests.")}
      ${i("<b>Relative strength and trend:</b> 14 points × the share of the market's stocks with a lower 12-month return (last month excluded), 3 for a price above the 200-day average, 3 for a 50-day average above the 200-day average.", "<b>Is it one of the strong ones?</b> 14 points × the part of the market's shares that did worse over 12 months (the last month left out), 3 if the price is above its 200-day average, 3 if its 50-day average is above its 200-day average.")}
      ${i("<b>Odds:</b> probability of a gain after costs (10 points; 44% earns 0, 56% earns all), expected value after costs (10 points; −0.30% to +0.40%).", "<b>How likely and big a gain is:</b> the chance of ending with a gain after costs (10 points; 44% earns nothing, 56% earns all) and the average result after costs (10 points; from −0.30% to +0.40%).")}
      ${i("<b>News:</b> one formula, no AI: 5 + 4·(P − N)/(P + N + 2)·m + 2·(U − D)/(U + D + 1) + 1·(raised − cut)/(raised + cut + 1) + K − E − 4·B − 2·R + M, kept between 0 and 10. P and N count phrases of a fixed good and a fixed bad list in the newest 100 headlines about it at most, last 5 trading days; m = 0.5 + V/4 (0.5 to 1), V being stories of the last 24 hours over the daily average of 30 days; U and D are analysts' upgrades and downgrades; raised and cut are target changes of at least 5%; K is +1 or −1 when the price moved the same way as the headlines by at least 3% and at least 1.5 ATR against its market; E = 1 if results or a legally required report are due within 5 trading days; B = 1 for bad official news or new shares in a decline, or confirmed bad news found by key words; R = 1 for a decline on results; M = 1 for a market-wide decline. B, R and M were tested on prices since 2015, the other weights are judgment. Section 4 above shows every input and both word lists.", "<b>News:</b> one fixed sum, no AI. Everybody starts at 5. Then: up to 4 more or 4 less for good and bad words in the newest 100 headlines about it at most (last 5 trading days; the words count more when a lot is being written about it); up to 2 for banks that think better or worse of it than before; up to 1 for target prices changed by 5% or more; 1 when the price moved strongly the same way as the headlines (at least 3%, and at least 1.5 times its typical day's move, compared with its market); −1 when its results or a report required by law come out within 5 trading days; −4 if it fell with bad official news or a sale of new shares, or if the price confirms bad news found by key words; −2 if it fell after its results; +1 if it fell together with the whole market. The answer is never below 0 or above 10. The last three were tested on real prices since 2015; the others are a careful choice. Part 4 above shows every number and both word lists.")}
      ${i("<b>Downside protection:</b> probability of a sudden drop, a day that closes 3% or more lower, within 5 trading days (12 points; 40% earns 0, 5% earns all), support below the price (2), no results due within 5 trading days (3; 0 if the date is unknown), turnover (3; US$200,000 to US$5 million a day on a logarithmic scale: 3 × ln(turnover ÷ 200,000) ÷ ln(25), so US$1 million earns 1.5).", "<b>How safe it is if things go wrong:</b> the chance of a sudden drop, a day that ends 3% or more lower, within 5 trading days (12 points; 40% earns nothing, 5% earns all), an earlier low below the price (2), no results due within 5 trading days (3; 0 if we don't know the date), and enough trading (3; from US$200,000 to US$5 million a day; 3 × ln(amount ÷ 200,000) ÷ ln(25): every doubling adds the same, so US$1 million earns 1.5).")}
      ${i("<b>Limits.</b> At most 49 when the security can't sensibly be traded (stale price, turnover under US$200,000 a day, ATR above 10% or below 0.1%, leveraged or inverse fund, price pinned to a takeover offer). At most 59 when the probability of a sudden drop is above 40% or unknown, when there were 4 or more sudden drops in the last 20 trading days, or when bad news found by key words in the last 5 trading days is confirmed by the price (see News). At most 64 unless: the index is above −3% over 5 trading days, the next results date is known and not within the period, no decline on results, no bad official news, new shares or takeover, official filings read, costs below what past Buys returned, and a kind of moment that has earned the label (next point).", "<b>Limits.</b> At most 49 when it can't sensibly be traded (old price, under US$200,000 traded a day, a typical day's move above 10% or below 0.1%, a leveraged or inverse fund, or a price held still by a takeover offer). At most 59 when a sudden drop is too likely (a chance above 40%, or one we don't know), when it dropped suddenly on 4 or more of its last 20 trading days, or when bad news found by key words in the last 5 trading days is confirmed by the price (see News). At most 64 unless all of this is true: the whole market hasn't fallen 3% or more in 5 trading days, we know when its next results come out and it isn't within those days, it didn't fall after its results, there is no bad official news, no new shares and no takeover, we could read the official company news, the costs are smaller than what past Buys made, and this kind of moment has earned the label (next point).")}
      ${HB ? i(`<b>How the Buy label was earned.</b> The bar was written down before the first result: at least 300 trades in years that played no part in finding the rule; a mean gain after costs with a t of 3 or more; with each year as one case, a gain and more gains than losses (t of 2 or more each); better than the average stock of the same days (t of 2 or more); a gain at twice the costs; a loss in at most one year of five. The day's 6 strongest US stocks with 65 points or more (12-month return, the last month left out) passed it on ${HB.o.from}–${HB.o.to}: ${nn(HB.o)} trades, ${pct(HB.o.net, 2, true)} per trade (t ${HB.o.net_t.toFixed(1)}), ${pct(HB.o.gain, 0)} gains, ${pct(HB.o.extra, 2, true)} against the average stock (t ${HB.o.extra_t.toFixed(1)}), a loss in ${HB.o.bad_years} of ${Object.keys(HB.o.by_year).length} years. In 2018–${HB.last}, the years in which the rule was found: ${pct(HB.q.net, 2, true)} (t ${HB.q.net_t.toFixed(1)}), ${pct(HB.q.gain, 0)} gains; ${miss.length ? `there it misses the same bar (${miss.map((x) => x[0]).join("; ")})` : "there it passes the same bar"}. All names with 65 points or more did just as well (${pct((HB.o.wide || HB.o).net, 2, true)} and ${pct(HB.wide.net, 2, true)}): the limit of 6 keeps the list short, it doesn't raise the average. 2000–2012 had been looked at once before, the same day, for all those names together; 2013 and 2014 never. One part of the rule is not blind to ${HB.o.from}–${HB.o.to}: the sale at the first close above the 5-day average was picked on index prices of 1970–2014. The lead over the average stock is the fairer number here, because that stock is sold the same way. Other ideas failed the same bar, among them a model with 57 facts and decision trees. The line of 65 points replaced 70 on December 31, 2026. Not earned: ${wy[0].replace("no Buy label for ", "")}; ${wf[0].replace("no Buy label for ", "")}; ${wh[0].replace("no Buy label for ", "")}.`,
        `<b>How the word Buy was earned.</b> We wrote down the exam before we saw the first result: at least 300 trades in years that we did not use to find the rule; a gain on average after costs that is very unlikely to be luck (a t-value of 3 or more); counted year by year, a gain and more gains than losses (t of 2 or more each); better than the average share of the same days (t of 2 or more); still a gain with twice the costs; and a loss in at most one year of five. The day's 6 strongest US shares with 65 points or more (the ones that rose most over 12 months, the last month left out) passed it on ${HB.o.from}–${HB.o.to}: ${nn(HB.o)} trades, ${pct(HB.o.net, 2, true)} per trade (t ${HB.o.net_t.toFixed(1)}), ${pct(HB.o.gain, 0)} with a gain, ${pct(HB.o.extra, 2, true)} better than the average share (t ${HB.o.extra_t.toFixed(1)}), and a loss in ${HB.o.bad_years} of ${Object.keys(HB.o.by_year).length} years. In 2018–${HB.last}, the years in which we found the rule: ${pct(HB.q.net, 2, true)} (t ${HB.q.net_t.toFixed(1)}), ${pct(HB.q.gain, 0)} with a gain; ${miss.length ? `there it does not pass the same exam (${miss.map((x) => x[1]).join("; ")})` : "there it passes the same exam"}. All shares with 65 points or more did just as well (${pct((HB.o.wide || HB.o).net, 2, true)} and ${pct(HB.wide.net, 2, true)}): the limit of 6 keeps the list short, it doesn't make the average better. We had looked at 2000–2012 once before, on the same day, for all those shares together, but never at 2013 and 2014. And one part of the rule had seen ${HB.o.from}–${HB.o.to} before: we picked the way of selling, at the end of the first day above the 5-day average, on index prices of 1970–2014. The lead over the average share is the fairer number here, because that share is sold the same way. Other ideas failed the same exam, also a big computer model with 57 facts. The line of 65 points took the place of 70 on December 31, 2026. Not earned: ${wy[1].replace("no Buy for ", "")}; ${wf[1].replace("no Buy for ", "")}; ${wh[1].replace("no Buy for ", "")}.`) : ""}
      ${i(`<b>How a Buy is sold.</b> Bought at the next open; sold at the close of the first day that closes above its 5-day average (the day of purchase included), at the latest at the close of the 5th day, or at an emergency stop ${Q.EXIT_STOP} ATR below the last close before the purchase. A close is above its 5-day average exactly when it is above the average of the four closes before it, so the selling line of each day is known in advance.`, `<b>How a Buy is sold.</b> Bought at the next opening; sold at the end of the first day that closes above its 5-day average price (the day of the purchase counts), at the latest at the end of the 5th day, or at an emergency stop ${Q.EXIT_STOP} typical days' moves below the last closing price before the purchase. A closing price is above its 5-day average exactly when it is above the average of the four closing prices before it. That is why we can tell you each day's selling price in advance.`)}
      ${md.first && md.first.n ? i(`<b>During the trading day.</b> Every 5 minutes the day so far is taken as today's bar, and score, target range and stop are recalculated by the same rules from the latest prices and the official filings of the day (scripts/live_grades.js). A breakout needs 1.5 times a whole day's average volume before the close too; relative volume by time of day is shown for information and earns no points. Replayed on hourly prices since ${md.first_day.slice(0, 4)}, the (at most 6) US Buys of the moment, bought during the day and sold by the rule of a Buy, made ${pct(md.first.net, 2, true)} on average after costs (${nn(md.first)} trades), against ${pct(md.close.net, 2, true)} (${nn(md.close)} trades) for the Buys of the close, bought at the next open; ${pct(md.first.kept, 0)} of them still had 65 points or more at the close. During the day a Buy keeps its place while it has 65 points; free places go to the next strongest. Scores before 10:30 are untested.`,
        `<b>During the trading day.</b> Every 5 minutes the day so far counts as today's price bar, and the score, the target prices and the stop are worked out again by the same rules from the latest prices and the official company news of the day. A breakout needs 1.5 times a whole day's usual trading before the close too. How much a share is traded for the time of day is shown only as information and earns no points. We replayed this on hourly prices since ${md.first_day.slice(0, 4)}: the US Buys of the moment (at most 6), bought during the day and sold by the steps of a Buy, made ${pct(md.first.net, 2, true)} on average after costs (${nn(md.first)} trades), compared with ${pct(md.close.net, 2, true)} (${nn(md.close)} trades) for the Buys of the closing prices, bought at the next opening; ${pct(md.first.kept, 0)} of them still had 65 points or more at the close. During the day a Buy keeps its place while it has 65 points, and free places go to the next strongest. We could not test scores from before 10:30.`) : ""}
      ${i("<b>Probabilities and expected value</b> come from replaying this trade on every stock and fund on the site since 2015 (scripts/research/quick_stats.py). Index averages use the S&P 500 and the Hang Seng: the smaller of the average since 1970 (Hang Seng: 1986) and the average since 2003. Effects are measured in typical days' moves (ATR), so the same signal moves a volatile stock's average more than a calm one's; each is shrunk by its own uncertainty, while its full standard error counts in the confidence. A gap through a level fills at the open; a day touching both levels counts as the stop. The point scales were chosen after seeing all years, and only securities listed today are included; both flatter the averages.", "<b>The chances and the average result</b> come from replaying this trade on every share and fund on the site since 2015. For the whole market we use the S&P 500 and the Hang Seng: the smaller of the average since 1970 (Hang Seng: 1986) and the average since 2003. Every effect is measured in typical days' moves (ATR), so the same sign counts more for a jumpy share than for a calm one. The less certain an effect is, the less it counts, and all of its uncertainty goes into how sure we say we are. If the price jumps past a level overnight, we use the opening price; a day that touches both levels counts as the stop. We chose the point scales after seeing all the years, and companies that no longer exist are missing; both make the averages look a little too good.")}
    </ul>`;
  }

  // the page's header and its short answers show this score too; row(r) fills them again when they are drawn later than the card
  let HEAD = null;
  const row = (r) => { if (HEAD && HEAD.id === r.id) HEAD.fill(); };
  const now = (r) => (HEAD && HEAD.id === r.id ? { label: HEAD.g.label, score: HEAD.g.score, net: HEAD.g.net } : null);      // null until the card has been drawn
  async function render(el, r) {
    if (!el || !window.QUICKGRADE || !r || r.is_etf === undefined) return;
    const QG = window.QUICKGRADE, title = `<h2>⚡ ${L("Quick-trade check", "Quick-trade check")}</h2>`;
    el.innerHTML = `<div class="card qt-wait">${title}<p class="small muted">${L("Computing…", "Working it out…")}</p></div>`;
    let G = await grades(r.market, false, r.id);
    const when = (row) => { const O = LS.state(r.market), t = O.d && O.upd ? LS.hm(LS.minuteOf(O.upd, r.market)) + " " + window.LIVE.CITY[r.market] : "", lv = O.d && row.lv;
      if (O.missing || O.kind === "off" || (lv && lv.s === "off")) return L("not updated: data unavailable", "not updated: data unavailable");
      return lv && lv.s === "live" ? L(`updated ${t}`, `updated ${t}`) : L(`close of ${day(row.d)}`, `closing price of ${day(row.d)}`); };
    // the predicted next closing price (site/nextclose.js); Hong Kong's moves with New York's prices
    const NX = window.NEXTCLOSE;
    let extra = null;
    const nextBox = (row) => { const b = document.getElementById("nx-box"); if (!NX || !b || !row) return; const was = b.querySelector("details"), open = was && was.open; b.innerHTML = extra ? NX.box(r, row, extra) : ""; if (open && b.querySelector("details")) b.querySelector("details").open = true; };
    const nextLoad = async (fresh) => { if (!NX) return; await NX.load([r.market], fresh); extra = await NX.extras(fresh); if (document.body.contains(el)) nextBox(LS.row(r.id)); };
    const draw = () => {
      if (!document.body.contains(el)) return false;
      const row = G && G.version >= 4 && G.rows ? LS.row(r.id) : null;
      const none = () => { const q = document.getElementById("qt-ring"); if (q) q.innerHTML = `<div class="muted small">${L(...(G ? ["Quick-trade score: not available for this security", "Quick-trade score: not available for this one yet"] : ["Quick-trade score: data unavailable", "Quick-trade score: data unavailable right now"]))}</div>`; };
      if (!G) { none(); el.innerHTML = `<div class="card">${title}${window.PAGECORE.gone("Quick-trade score", "The quick-trade score")}</div>`; return true; }      // the file failed: that says nothing about the share
      const bad = !row && LS.failed(r.id);
      if (bad) { none(); el.innerHTML = `<div class="card">${title}<p class="small muted">${L(`No quick-trade score at present: a second, separate calculation or price source disagreed (${esc(bad[0])}). No score is shown rather than a wrong one.`, `No quick-trade score right now: when a second program checked it, something didn't match (${esc(bad[0])}). We show no score rather than a wrong one.`)}</p></div>`; return true; }
      if (!row || !row.plan || !row.f) { none(); el.innerHTML = `<div class="card">${title}<p class="small muted">${L("Insufficient price history for this security.", "Not enough price history for this one yet.")}</p></div>`; return true; }
      let g = null;
      try { g = priced(row); g.own = own(row, r); } catch (e) { g = null; }
      if (!g) { none(); el.innerHTML = `<div class="card">${title}<p class="small muted">${L("Insufficient data for this security.", "Not enough data for this one yet.")}</p></div>`; return true; }
      el.innerHTML = cardHTML(g, row, r);
      nextBox(row);
      if (window.PACEBOX) window.PACEBOX.fill(r);
      // a trade before the opening or after the close may already be below the stop: then the plan no longer holds
      const LV = window.LIVE, below = el.querySelector("#qt-below");
      if (LV && LV.quote && below) LV.quote(r).then((q) => {
        if (!window.PAGECORE.belowStop(q, g, row.d)) return;
        const at = `${QG.show(r, q.price)} (${LS.hm(LS.minuteOf(q.time, r.market))} ${LV.CITY[r.market]}, ${q.session === "pre" ? L.split(L("pre-market", "before the opening"))[L.pro ? 0 : 1] : L.split(L("after hours", "after the closing"))[L.pro ? 0 : 1]})`;
        below.innerHTML = L(`<b>The latest price, ${esc(r.currency)} ${at}, is at or below the stop.</b> The score still uses the last official close. No entry unless the price is back above the stop when trading opens.`,
          `<b>Careful: the newest price, ${esc(r.currency)} ${at}, is already at or below the stop.</b> The score still uses the last official closing price. Don't buy unless the price is back above the stop when the market opens.`);
        below.hidden = false;
      }).catch(() => {});
      const fill = () => {
      const ringEl = document.getElementById("qt-ring");
      if (ringEl) ringEl.innerHTML = ringHTML(g, when(row), r.scorecard, r.market);
      const rowEl = document.getElementById("qt-row");
      if (rowEl) {
        const lt = rowEl.querySelector(".light"), ans = rowEl.querySelector(".answer");
        if (lt) lt.textContent = LIGHT[(LABEL[g.label] || [])[1]] || "🟠";
        const rs = g.label === "Buy" ? BUY_SAYS(r.market) : L.split(L.days(g.hard[0] || g.gates[0] || "")), hd = `${esc(g.label)}: ${g.score}/100`;
        if (ans) ans.innerHTML = rs[0] ? L(`${hd} — ${esc(rs[0])}`, `${hd} — ${esc(rs[1])}`) : hd;
        const why = rowEl.querySelector(".muted"), p = g.plan, od = row.od, v = (x) => esc(QG.show(r, x)), up = [p.t1, p.target].map((x) => pct(x / p.entry - 1, 1, true)), link = `<a href="#qt-card">${L("Quick-trade check", "Quick-trade check")}</a>`;
        const [ka, kb] = L.split(QG.SETUP[row.kind] || QG.SETUP.none).map(esc), uv = QG.moveOf(past(r.market), r, row);
        if (why && row.change) why.innerHTML = `${L.dual(exBits(row, r)[0])} ${L("Details", "Details")}: ${link}.`;
        else if (why && p.line) why.innerHTML = L(`Set-up: ${ka}. Sell at the first close above the 5-day average, at the latest on the 5th trading day; emergency stop ${v(p.stop)} (${pct(p.stop / p.entry - 1, 1, true)}). Steps and record: ${link}.`,
          `What is happening now: ${kb}. Sell at the end of the first day that closes above its 5-day average price, at the latest on the 5th trading day. Emergency stop: ${v(p.stop)} (${pct(p.stop / p.entry - 1, 1, true)}). The steps and how it went before: ${link}.`);
        else if (why) why.innerHTML = L(`Set-up: ${ka}. Target range ${v(p.t1)}–${v(p.target)} (${up[0]} to ${up[1]}) within 5 trading days, reached before the stop with a probability of ${pct(od.p1, 0)} / ${pct(od.pt, 0)}; stop-loss ${v(p.stop)} (${pct(p.stop / p.entry - 1, 1, true)}).${uv && row.wk ? ` Its own chances after 5 trading days: ${ofHundred(row.wk[0])}% to stand 3% or more higher, ${ofHundred(row.wk[1])}% to stand 3% or more lower.` : ""} Details: ${link}.`,
          `What is happening now: ${kb}. It could rise to ${v(p.t1)}–${v(p.target)} (${up[0]} to ${up[1]}) within 5 trading days; the chance of getting there before the stop is ${pct(od.p1, 0)} for the lower price and ${pct(od.pt, 0)} for the higher one. Sell at ${v(p.stop)} (${pct(p.stop / p.entry - 1, 1, true)}) to limit the loss.${uv && row.wk ? ` Out of 100 weeks like this one, it ends 3% or more higher in about ${ofHundred(row.wk[0])} and 3% or more lower in about ${ofHundred(row.wk[1])}.` : ""} Details: ${link}.`);
      }
      };
      HEAD = { id: r.id, fill, g }; fill();
      document.dispatchEvent(new CustomEvent("qt:score", { detail: { id: r.id } }));      // for the cards that show this score too
      const box = el.querySelector(".qt-size");
      if (!box) return true;                                      // no trade to size: the share moves to another price scale
      const bindAcc = () => box.querySelectorAll("[data-qa]").forEach((i) => { i.onchange = () => {
        // a value outside the limits stays in its box, with a message; the sum goes on with the value before it
        const a = account(r), k = i.dataset.qa, F = window.SIMPLE.field;
        if (k === "currency") a.currency = i.value;
        else if (k === "amount") { const q = F(i, { min: 1, max: 1e10, keep: `${a.currency} ${num(a.amount)}` }); if (!q.ok) return; a.amount = q.v; }
        else { const q = F(i, { min: 0.1, max: 5, unit: "%", keep: `${+(a.riskPct * 100).toFixed(2)}%` }); if (!q.ok) return; a.riskPct = q.v / 100; }
        saveAccount(a); box.querySelector(".qt-res").innerHTML = sizeText(g, r, row);
      }; });
      bindAcc();
      return true;
    };
    // drawn again with new scores: what the reader has opened stays open, and nothing changes under their fingers
    const again = () => {
      const a = document.activeElement;
      if (a && el.contains(a) && a.matches("input, select, textarea")) { a.addEventListener("blur", () => setTimeout(again, 0), { once: true }); return; }
      const key = (x) => ((x.querySelector("summary") || {}).textContent || "").replace(/ \(if [^)]*\)/g, "").trim(), open = new Set([...el.querySelectorAll("details")].filter((x) => x.open).map(key));
      const bad = [...el.querySelectorAll("[data-qa][aria-invalid]")].map((x) => [x.dataset.qa, x.value]);      // refused, still in their boxes
      draw();
      el.querySelectorAll("details").forEach((x) => { if (open.has(key(x))) x.open = true; });
      bad.forEach(([k, v]) => { const i = el.querySelector(`[data-qa="${k}"]`); if (i) { i.value = v; i.onchange(); } });
    };
    draw();
    nextLoad().catch(() => {});
    if (el._qtLive) el._qtLive();
    el._qtLive = window.LIVE.watch(async (ch) => {
      if (!document.body.contains(el)) { el._qtLive(); return; }
      if (ch[r.market] || (r.market === "HK" && ch.US)) nextLoad(true).catch(() => {});
      if (!ch[r.market]) return;
      G = GRADES = (await LS.load([r.market], true, r.id)) || GRADES;
      if (document.body.contains(el)) again();
    });
    // the reader's trading costs (Short-term outlook) change the cost line and the size, not the score: redraw
    if (el._qtFees) document.removeEventListener("fees:change", el._qtFees);
    el._qtFees = (e) => { if (!e.detail || e.detail.market === r.market) { if (!document.body.contains(el)) document.removeEventListener("fees:change", el._qtFees); else again(); } };
    document.addEventListener("fees:change", el._qtFees);
  }

  window.QTUI = { buyRecord, buyHTML, exBits, render, row, now, account, priced, grades, lowBits, lowMark, methodHTML, day, LABEL, warnOf, headline, recordPanel, peoplePanel, checks, twoQuestions, yearendHTML, sizeText, riseHTML, costHTML, own };
})();
