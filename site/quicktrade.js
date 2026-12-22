/* The "Quick-trade check" card on a stock's page: is the price very low right now, with good reason to believe it will rise
   within a week, ideally sharply? The score and its numbers come from the nightly build (scripts/quick_grades.js with
   site/quickgrade.js, the same as the Quick trades page); this file shows them, prices the trade again with the reader's
   own trading costs when they set some, sizes a position from the reader's account and risk, and updates the summary's
   "Is it good for a quick trade?" row. Nothing is sent anywhere; the account settings stay in this browser. */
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
    const QG = window.QUICKGRADE, c = cost || { buy: row.cost.b, sell: row.cost.s, roundTrip: row.cost.rt };
    return Object.assign(QG.finish(QG.fromRow(row), c), { cost: c, plan: { entry: row.plan.e, close: isNum(row.plan.c) ? row.plan.c : row.plan.e, stop: row.plan.s, t1: row.plan.t1, target: row.plan.t, rr: row.plan.rr } });
  }

  // which kind of past days the chances come from: [Pro, Plain], completing "past days when ..."
  const SIT = {
    due: ["results were due within 5 trading days", "the company was about to report results (within 5 trading days)"],
    sell: ["the index was down 3% or more over 5 trading days", "the whole market had fallen 3% or more in 5 trading days"],
    sell10: ["the index was down 3% or more and the stock 10% or more over 5 trading days", "the whole market had fallen 3% or more in 5 trading days, and the share 10% or more"],
    results: ["the stock was low after publishing results", "the share was low after its results came out"],
    newshares: ["the stock was low after bad official news or an issue of new shares", "the share was low after bad official news or a sale of new shares"],
    own10: ["the stock had fallen 10% or more in 5 trading days without a market-wide fall", "the share had fallen 10% or more in 5 trading days while the market had not"],
    own5: ["the stock had fallen 5–10% in 5 trading days without a market-wide fall", "the share had fallen 5–10% in 5 trading days while the market had not"],
    slide: ["the stock was low after a slower decline (RSI below 30, or down 15% or more in 20 trading days)", "the share was low after a slower fall (RSI under 30, or down 15% or more in 20 trading days)"],
    none: ["the stock had had no unusual fall", "the share had not had an unusual fall"],
    f_sell: ["the index was down 3% or more over 5 trading days (funds)", "the whole market had fallen 3% or more in 5 trading days (funds)"],
    f_low: ["the fund was low (down 4% in 5 or 10% in 20 trading days, or RSI below 30)", "the fund was low (down 4% in 5 or 10% in 20 trading days, or RSI under 30)"],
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
    own5: ["kind of fall: 5–10% in 5 trading days on its own", "the kind of fall: 5–10% in 5 trading days, on its own"],
    own10: ["kind of fall: 10% or more in 5 trading days on its own", "the kind of fall: 10% or more in 5 trading days, on its own"],
    slide: ["kind of fall: slower decline", "the kind of fall: a slower one"],
    results: ["kind of fall: on results", "the kind of fall: after its results"],
    newshares: ["kind of fall: bad official news or new shares", "the kind of fall: bad official news or new shares"],
    sell10: ["kind of fall: 10% or more in a falling market", "the kind of fall: 10% or more while the whole market fell"],
    rank_low: ["ranked in the lower half by the site's short-term model", "the site's short-term model ranks it in the lower half"],
    rank_high: ["ranked in the top 10% by the site's short-term model", "the site's short-term model ranks it in the top 10%"],
    loser: ["year-end rebound of the year's losers", "the year's losers often bounce around New Year"],
    winner: ["top third by 12-month momentum", "one of the past 12 months' winners (top third)"],
    plan: ["cost of using a stop (rebounds missed after stop-outs)", "what the stop costs on average (bounces missed after it has sold)"],
  };
  const both = (pair) => L(esc(pair[0]), esc(pair[1]));

  function sizeHTML(g, r, row) {
    const a = account(), QG = window.QUICKGRADE, p = g.plan, gap = isNum(row.od.rs) ? Math.max(1, -row.od.rs / (1 - p.stop / p.entry)) : 1;
    const z = QG.size(g, r, { amount: a.amount, currency: a.currency, riskPct: a.riskPct }, gap);
    const c = r.currency;
    if (!z) return "";
    const from = a.currency === "USD" ? "US dollars" : "HK dollars", lot = z.lot > 1;
    const fx = c !== a.currency ? [`; ${from} converted at the HKD peg, 7.8 per USD`, `; your ${from} turned into ${c === "HKD" ? "HK dollars" : "US dollars"} at the fixed rate of 7.8 HK dollars per US dollar`] : ["", ""];
    const sh = `<b>${num(z.shares)} shares</b>${lot ? ` (${num(z.lots)} board lot${z.lots === 1 ? "" : "s"} of ${num(z.lot)})` : ""}`, u = lot ? "board lot" : "share", one = `${c} ${num(z.oneLotRisk)}`, bud = `${c} ${num(z.budget)}`;
    const res = z.shares > 0
      ? L(`Buy ${sh} for about ${c} ${num(z.notional)}. Loss at ${z.gap > 1.005 ? `a clean stop: about ${c} ${num(z.riskClean)}; at the average past stop fill including gaps (${z.gap.toFixed(2)}× the planned loss)` : "the stop"}: about <b>${c} ${num(z.risk)}</b> (risk budget: ${bud}, ${pct(a.riskPct, 1)} of the account${fx[0]})${z.cashCapped ? ". Available cash, not the risk budget, is the binding constraint" : ""}.`,
          `Buy ${sh} for about ${c} ${num(z.notional)}. If it sells at your stop, you lose about ${z.gap > 1.005 ? `${c} ${num(z.riskClean)}. In the past, prices sometimes jumped past the stop, so an average stopped trade lost ${z.gap.toFixed(2)}× as much: about <b>${c} ${num(z.risk)}</b>` : `<b>${c} ${num(z.risk)}</b>`} (your limit: ${bud}, ${pct(a.riskPct, 1)} of the account${fx[1]})${z.cashCapped ? ". The size is set by how much cash you have, not by your risk limit" : ""}.`)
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
    return `<a href="#qt-card"${L.attr("title", "Quick-trade score: how low the price is now and how likely a rise within 5 trading days is (0-100, higher is better). The label is set only by the score: Buy 70-100, Watch 50-69, Avoid 0-49.", "Quick-trade score: is the price very low now, and likely to rise within a week (5 trading days)? 0-100, higher is better. The label comes only from the score: Buy 70-100, Watch 50-69, Avoid 0-49.")}>
      <svg class="score-ring" viewBox="0 0 120 120" role="img" aria-label="Quick-trade score ${g.score} of 100">
        <circle cx="60" cy="60" r="${rr}" fill="none" stroke="var(--border)" stroke-width="10"/>
        <circle cx="60" cy="60" r="${rr}" fill="none" stroke="${col}" stroke-width="10" stroke-linecap="round" stroke-dasharray="${(c * f).toFixed(1)} ${c.toFixed(1)}" transform="rotate(-90 60 60)"/>
        <text x="60" y="68" text-anchor="middle" font-size="28" font-weight="700" fill="var(--text-primary)">${g.score}</text></svg></a>
      <div class="muted small">${L("Quick trade (low now, up within a week)", "Quick trade: low now, likely up within a week?")}</div>
      <div class="small"><span class="pill ${(LABEL[g.label] || ["pill-na"])[0]}">${esc(g.label)}</span></div>`;
  }

  // "Thu 24 Dec" from 2026-12-24 (the year is added when it isn't this one's)
  const day = (iso) => { const t = Date.parse(iso + "T12:00:00Z"); return isFinite(t) ? new Date(t).toLocaleDateString("en-GB", { weekday: "short", day: "numeric", month: "short", timeZone: "UTC" }) : esc(iso); };

  // the main reason for the label: one sentence, as page HTML
  function headline(g, max) {
    if (g.label === "Buy") return L("All Buy conditions are met. This is not a guarantee: such trades often hit the stop.", "Every Buy condition is met. That is not a promise: even such trades often hit the stop.");
    const F = (s, pre, plainPre) => { const [a, b] = L.split(s); return L(`${pre}: ${esc(a)}.`, `${plainPre}: ${esc(b)}.`); };
    if (g.hard.length) return F(g.hard[0], "Cannot score above 49", "It can't score above 49");
    if (g.cap) return F(g.gates[0] || "", `Capped at 69 (raw score ${g.raw})`, `Held at 69 (the parts add up to ${g.raw})`);
    if (!g.gates.length) return "";
    const share = { low: g.points.low / max.low, rise: g.points.rise / max.rise, news: g.points.news / max.news, risk: 1 - g.points.risk / max.risk }, k = Object.keys(share).sort((a, b) => share[a] - share[b])[0];
    const nm = L.split(window.QUICKGRADE.NAMES[k]).map((x) => x[0].toLowerCase() + x.slice(1)), v = k === "risk" ? `−${p1(g.points.risk)}` : p1(g.points[k]);
    return F(g.gates[0], "Not a Buy", "Not a Buy") + " " + L(`Weakest part: ${esc(nm[0])} (${v} of ${max[k]}).`, `What holds it back most: ${esc(nm[1])} (${v} of ${max[k]} points).`);
  }

  // the key numbers of one row, for the card and for the list on the Quick trades page: [Pro, Plain] strings
  const lowBits = (f) => [isNum(f.r5) ? [`5-day ${pct(f.r5, 1, true)}`, `5 days ${pct(f.r5, 1, true)}`] : null, isNum(f.r20) ? [`20-day ${pct(f.r20, 1, true)}`, `20 days ${pct(f.r20, 1, true)}`] : null,
    [`RSI ${num(f.rsi)}`, `RSI ${num(f.rsi)}`], isNum(f.d20) ? [`vs 20-day MA ${pct(f.d20, 1, true)}`, `vs 20-day average ${pct(f.d20, 1, true)}`] : null].filter(Boolean);

  function link(u) {
    try { const x = new URL(u); return /^https?:$/.test(x.protocol) ? ` <a href="${esc(x.href)}" target="_blank" rel="noopener noreferrer">${esc(x.hostname.replace(/^www\./, ""))}</a>` : ""; } catch (e) { return ""; }
  }

  // the ex-dividend dates inside the trade, in both wordings: [Pro, Plain] sentences (none for most)
  function exBits(row, r) {
    const M = window.METRICS, c = esc(r.currency), out = [], X = row.ex;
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

  function cardHTML(g, g0, row, r) {
    const QG = window.QUICKGRADE, M = window.METRICS, c = r.currency, p = g.plan, f = row.f, od = row.od, ev = row.ev, nw = row.nw, D = L.dual, fund = !!r.is_etf;
    const lv = (x) => (x === p.entry || x === p.close ? M.price(r, x) : QG.show(r, x)), P = (x) => `${esc(c)} ${lv(x)}`, up1 = p.t1 / p.entry - 1, up2 = p.target / p.entry - 1, dnS = p.stop / p.entry - 1;
    const bar = (v, m) => `<span class="qt-bar"><span style="width:${Math.round(100 * Math.max(0, Math.min(1, v / m)))}%"></span></span>`;
    const rrNet = (p.target * (1 - g.cost.sell) - p.entry * (1 + g.cost.buy)) / (p.entry * (1 + g.cost.buy) - p.stop * (1 - g.cost.sell));
    const exit = QG.iso(QG.tradingDay(QG.dayOf(row.d), QG.H, r.market)), mk = (GRADES.market || {})[r.market] || {};
    const pc = (x) => pct(x, 0), sure = Math.round(100 * g.conf), since = String((((GRADES.history || {}).markets || {})[r.market] || {}).first || "2015").slice(0, 4);
    const tile = (label, value, sub) => `<div class="stat"><div class="label">${label}</div><div class="value">${value}</div><div class="muted small">${sub}</div></div>`;
    const tr = (...cells) => `<tr>${cells.map((x, i) => `<td${i ? ' class="num"' : ""}>${x}</td>`).join("")}</tr>`;
    const pts = (v, m) => `${p1(v)} ${L(`of ${m}`, `of ${m}`)}`;
    const lowRow = (a, b, v, m) => tr(a, b, m ? pts(v, m) : `<span class="muted">${L("not scored", "no points, just to know")}</span>`);
    const s = f.sup, part = { low: row.pts.low, rise: g.points.rise, news: row.pts.news, risk: row.pts.risk }, sum = part.low + part.rise + part.news - part.risk;
    const [pill] = LABEL[g.label] || ["pill-na"], S = QG.PARTS, k = QG.LOW, st = SIT[od.sit] || SIT.none;
    const h3 = (n, a, b, v, m) => `<h3>${n}. ${L(a, b)} <span class="muted small">${v} ${L(`of ${m} points`, `of ${m} points`)}</span></h3>`;
    const knife = [
      L(`Probability of touching −8% within 5 trading days: <b>${pc(od.dn)}</b>`, `Chance of a fall of 8% or more at some point within 5 trading days: <b>${pc(od.dn)}</b>`),
      s ? L(`Nearest support: <b>${P(s[0])}</b>, ${s[1].toFixed(1)} ATR below the price (${s[2]}-day low, ${s[3]}). A close below it would signal that the decline is continuing`, `The nearest price where buyers stepped in before (support) is <b>${P(s[0])}</b>, ${s[1].toFixed(1)} typical days' moves below (its lowest price in ${s[2]} days, on ${s[3]}). A close below it is a sign that the fall goes on`)
        : L("<b>No support below</b>: the price is at its lowest of the past 250 trading days, so there is no earlier low to stop the fall", "<b>No earlier low below it</b>: the price is at its lowest of the past 250 trading days, so there is no old floor (support) that could stop the fall"),
      isNum(f.d50) && isNum(f.d200) ? (f.d50 < 0 && f.d200 < 0 ? L(`Below its 50-day (${pct(f.d50, 1, true)}) and 200-day (${pct(f.d200, 1, true)}) moving averages: the longer trend is down`, `It is below its average price of the last 50 days (${pct(f.d50, 1, true)}) and of the last 200 days (${pct(f.d200, 1, true)}): the longer trend points down`)
        : L(`Against its 50-day moving average: ${pct(f.d50, 1, true)}; 200-day: ${pct(f.d200, 1, true)}`, `Compared with its average price of the last 50 days: ${pct(f.d50, 1, true)}; of the last 200 days: ${pct(f.d200, 1, true)}`)) : "",
      row.due ? (row.due.after ? L(`<b>Results came out after the last close</b> (${row.due.date}): the next price can jump`, `<b>Its results came out after the last close</b> (${row.due.date}), so the next price can jump`)
        : L(`<b>Results due ${row.due.sure ? "on" : "around"} ${row.due.date}</b>${row.due.sure ? "" : " (estimated)"}: the price can gap through the stop`, `<b>Its results come out ${row.due.sure ? "on" : "around"} ${row.due.date}</b>${row.due.sure ? "" : " (our estimate)"}: the price can jump past the stop`)) : "",
      row.risk.thin > 0.05 ? L(`Typical daily turnover of only about US$${num(f.usd)}: orders can move the price`, `Only about US$${num(f.usd)} of it is traded on a typical day, so your own order can move the price`) : "",
    ].filter(Boolean);
    const steps = ev.st.map(([key, v]) => { const t = key === "market" ? STATE[row.state] : STEP[key] || [key, key];
      const b = key === "market" && fund ? L(` × ${num(row.beta, 2)} (its beta)`, ` × ${num(row.beta, 2)} (how much this fund moves with the market)`) : ""; return `<tr><td>${both(t)}${b}</td><td class="num">${pct(v, 2, true)}</td></tr>`; }).join("");
    const end = [[["second target first", "it reaches the top of the target range first"], od.pt, od.rt], [["stop first", "it hits the stop first"], od.ps, od.rs], [["neither; sold at the close of day 5", "neither: you sell at the end of day 5"], od.pn, od.rn]];
    const srcLine = fund ? L("Company filings do not apply to a fund.", "A fund has no company news of its own.") : nw.ch === "official" ? L(r.market === "US" ? "Official filings read: every SEC filing of the last 5 trading days." : "Official filings read: every HKEXnews announcement of the last 5 trading days.", r.market === "US" ? "Official company news was read: everything this company filed with the SEC (the US regulator) in the last 5 trading days." : "Official company news was read: everything this company published on HKEXnews (the Hong Kong exchange's news site) in the last 5 trading days.") : L("Official filings could not be read, so a Buy is not possible today.", "The official company news could not be read, so it can't be a Buy today.");
    const scoreTable = `<div style="overflow:auto"><table class="small qt-subs"><tbody>
      ${Object.keys(S).map((q) => `<tr><td><b>${D(QG.NAMES[q])}</b></td><td class="num" style="white-space:nowrap">${bar(part[q], S[q])} ${q === "risk" ? "−" : "+"}${p1(part[q])}</td><td class="muted">${q === "risk" ? L(`up to ${S[q]}, subtracted`, `takes off up to ${S[q]}`) : L(`up to ${S[q]}`, `up to ${S[q]}`)}</td></tr>`).join("")}
      <tr><td><b>${L("Sum, rounded", "Added up and rounded")}</b></td><td class="num"><b>${g.raw}</b></td><td class="muted">${p2(part.low)} + ${p2(part.rise)} + ${p2(part.news)} − ${p2(part.risk)} = ${p2(sum)}</td></tr>
      ${g.cap ? `<tr><td><b>${L("After the cap", "After the limit")}</b></td><td class="num"><b>${g.score}</b></td><td class="muted">${g.cap === 49 ? L("limit 49: see the first reason above", "held at 49: see the first reason above") : L("limit 69: a Buy condition is missing", "held at 69: something needed for a Buy is missing")}</td></tr>` : ""}
      </tbody></table></div>`;
    return `<div class="card qt"><h2>⚡ ${L("Quick-trade check: short-term rebound within 5 trading days", "Quick-trade check: is it very low now, and likely to rise within a week (5 trading days)?")}</h2>
      <p><span class="pill ${pill}" style="font-size:13px">${esc(g.label)}</span> <b style="font-size:18px">${g.score}/100</b> <span class="small">${headline(g, QG.PARTS)}</span></p>
      <div class="grid g4 qt-tiles">
        ${tile(L("Last close", "Price now"), P(p.close), L(`close of ${day(row.d)}`, `closing price of ${day(row.d)}`))}
        ${tile(L("How low", "How low it is now"), `${p1(part.low)}<span class="muted small"> / ${S.low}</span>`, lowBits(f).slice(0, 3).map((x) => both(x)).join(" · "))}
        ${tile(L("Target range", "Target price range"), `${lv(p.t1)} – ${lv(p.target)}`, L(`<b>${pct(up1, 1, true)} to ${pct(up2, 1, true)}</b> within 5 trading days`, `a rise of <b>${pct(up1, 1, true)} to ${pct(up2, 1, true)}</b>, within 5 trading days`))}
        ${tile(L("P(target before stop)", "Chance to get there before the stop"), `${pc(od.p1)} / ${pc(od.pt)}`, L("first target / second target", "lower target / higher target"))}
        ${tile(L("Stop-loss", "Sell to limit the loss at (stop)"), P(p.stop), L(`${pct(dnS, 1, true)}; hit first in ${pc(od.ps)} of cases`, `${pct(dnS, 1, true)}; it is hit first in ${pc(od.ps)} of cases`))}
        ${tile(L("Reward-to-risk", "Possible gain for each 1 risked"), `${p.rr.toFixed(2)} : 1`, L(`net of costs ${rrNet.toFixed(2)} : 1`, `after costs ${rrNet.toFixed(2)} : 1`))}
        ${tile(L("Expected value, net", "Average result after costs"), pct(g.net, 2, true), L(`${sure}% confidence that it is above zero`, `we are ${sure}% sure it is above zero`))}
        ${tile(L("P(+8% or more)", "Chance of a sharp rise (8% or more)"), pc(od.up), L(`at some point within 5 trading days; P(−8% or more): ${pc(od.dn)}`, `at some point within 5 trading days; a fall of 8% or more: ${pc(od.dn)}`))}
      </div>
      ${L.p("The targets mark how far the price typically moves; they are not a prediction that it will get there. The average of all endings is the expected value, which is much smaller.", "The target range shows how far the price typically moves. It is not a promise that it gets there: many trades never do. That is why the average result is much smaller than the rise to the target.", "small muted")}
      ${exBits(row, r).map(([a, b]) => `<p class="notice small">${L(a, b)}</p>`).join("")}
      ${scoreTable}

      ${h3(1, "How low is it now?", "How low is it now?", p1(part.low), S.low)}
      <div style="overflow:auto"><table class="small qt-t"><tbody>
        ${lowRow(L(`5-day return (full points at −10%)`, `Change over the last 5 trading days (all points at −10%)`), `<b>${pct(f.r5, 1, true)}</b>`, row.low.drop5, k.drop5[0])}
        ${lowRow(L(`20-day return (full points at −20%)`, `Change over the last 20 trading days (all points at −20%)`), `<b>${pct(f.r20, 1, true)}</b>`, row.low.drop20, k.drop20[0])}
        ${lowRow(L(`Distance to the 20-day moving average (full points at −10%)`, `Compared with its average price of the last 20 days (all points at −10%)`), `<b>${pct(f.d20, 1, true)}</b>`, row.low.avg20, k.avg20[0])}
        ${lowRow(L(`RSI(14); below 30 is “oversold” (full points at 25)`, `RSI, a 0–100 gauge of recent falls and rises over 14 days; under 30 is called "oversold" (all points at 25)`), `<b>${num(f.rsi, 1)}</b>`, row.low.rsi, k.rsi[0])}
        ${lowRow(L(`Distance to the nearest support (full points within 1 ATR)`, `Distance to the nearest earlier low (support), where falls stopped before (all points within 1 typical day's move)`), s ? `<b>${pct(s[0] / p.close - 1, 1, true)}</b> (${P(s[0])})` : L("none below", "none below"), row.low.support, k.support[0])}
        ${lowRow(L("Against the 50-day and 200-day moving averages", "Compared with its average price of the last 50 and 200 days"), `${pct(f.d50, 1, true)} / ${pct(f.d200, 1, true)}`)}
        ${lowRow(L("Below the 250-day high; 12-month return", "Below its highest price in 250 trading days; change over 12 months"), `${pct(f.dd, 1, true)} / ${pct(f.r250, 1, true)}`)}
      </tbody></table></div>
      ${f.dv ? L.p(`Returns include the dividend of ${P(f.dv)} (ex-dividend within the last 20 trading days).`, `The dividend of ${P(f.dv)} paid out in the last 20 trading days is added back, so it doesn't look like a fall.`, "small muted") : ""}
      ${nw.cause ? `<p class="small"><b>${L("Cause of the decline", "Why it is low")}:</b> ${D(nw.cause[1])}.${nw.cause[2] ? link(nw.cause[2]) : ""}</p>` : `<p class="small muted">${L("No unusual decline to explain.", "It hasn't had an unusual fall, so there is no fall to explain.")}</p>`}

      ${h3(2, "How likely is a rise, and how large?", "How likely is a rise, and how big?", p1(part.rise), S.rise)}
      <div style="overflow:auto"><table class="small qt-t"><tbody>
        ${tr(L(`First target: ${P(p.t1)} (${pct(up1, 1, true)}, 1 ATR), before the stop`, `Reaches the lower target, ${P(p.t1)} (${pct(up1, 1, true)}, 1 typical day's move), before the stop`), `<b>${pc(od.p1)}</b>`)}
        ${tr(L(`Second target: ${P(p.target)} (${pct(up2, 1, true)}, 2 ATR), before the stop`, `Reaches the higher target, ${P(p.target)} (${pct(up2, 1, true)}, 2 typical days' moves), before the stop`), `<b>${pc(od.pt)}</b>`)}
        ${tr(L(`Stop: ${P(p.stop)} (${pct(dnS, 1, true)}), before the second target`, `Hits the stop, ${P(p.stop)} (${pct(dnS, 1, true)}), before the higher target`), `<b>${pc(od.ps)}</b>`)}
        ${tr(L("Position ends with a gain after costs", "The trade ends with a gain after costs"), `<b>${pc(g.win)}</b> · ${pts(g.rise.win, QG.RISE.win[0])}`)}
        ${tr(L("Sharp rise: touches +8% within 5 trading days", "Sharp rise: up 8% or more at some point within 5 trading days"), `<b>${pc(od.up)}</b> · ${pts(g.rise.big, QG.RISE.big[0])}`)}
        ${tr(L("Expected value after costs", "Average result after costs"), `<b>${pct(g.net, 2, true)}</b> · ${pts(g.rise.avg, QG.RISE.avg[0])}`)}
      </tbody></table></div>
      ${L.p(`Probabilities are empirical: this trade (same stop and targets in ATRs) replayed on ${num(od.n)} past ${esc(r.market)} cases on ${num(od.days)} days since ${since} when ${esc(st[0])}, re-weighted so that their mean equals the expected value below.`, `The chances are counted from real past prices: the same kind of trade was replayed ${num(od.n)} times, on ${num(od.days)} days since ${since} when ${esc(st[1])} (${esc(r.market)}), and then adjusted so that their average fits the average result worked out below.`, "small muted")}
      <details class="small"><summary>${L("Expected value, step by step", "The average result, step by step")}</summary>
        <div class="grid g2"><div style="overflow:auto"><table class="small"><thead><tr><th>${L("Where the mean comes from (measured averages)", "Where the average comes from (measured in the past)")}</th><th class="num">%</th></tr></thead><tbody>${steps}
          <tr><td><b>${L("Mean before costs", "Average before costs")}</b></td><td class="num"><b>${pct(ev.g, 2, true)}</b></td></tr>
          <tr><td>${L("Round-trip transaction costs", "Cost to buy and sell")}</td><td class="num">−${pct(g.cost.roundTrip, 2)}</td></tr>
          <tr><td><b>${L("Expected value after costs", "Average result after costs")}</b></td><td class="num"><b>${pct(g.net, 2, true)}</b></td></tr></tbody></table></div>
        <div style="overflow:auto"><table class="small"><thead><tr><th>${L("Outcome", "How it can end")}</th><th class="num">${L("Probability", "Chance")}</th><th class="num">${L("Mean result", "Average result then")}</th><th class="num">${L("Product", "Chance × result")}</th></tr></thead><tbody>
          ${end.map(([t, q, v]) => `<tr><td>${both(t)}</td><td class="num">${pct(q, 1)}</td><td class="num">${pct(v, 2, true)}</td><td class="num">${isNum(v) ? pct(q * v, 2, true) : "–"}</td></tr>`).join("")}
          <tr><td><b>${L("Sum: mean before costs", "Added up: average before costs")}</b></td><td class="num"></td><td class="num"></td><td class="num"><b>${pct(od.pt * (od.rt || 0) + od.ps * (od.rs || 0) + od.pn * (od.rn || 0), 2, true)}</b></td></tr></tbody></table></div></div>
        ${L.p(`Uncertainty of the mean: ±${pct(ev.se, 2)} (standard error), hence ${sure}% confidence that the expected value after costs is above zero; a Buy requires 95%.`, `This average is itself uncertain, by about ±${pct(ev.se, 2)}. So we are ${sure}% sure that the average result after costs is really above zero; a Buy needs 95%.`)}</details>
      <p class="small" style="margin-bottom:4px"><b>${L("Possible catalysts", "What could make it rise")}</b></p>
      <ul class="small">${nw.why.map(([t, u]) => `<li>${D(t)}${u ? link(u) : ""}</li>`).join("")}${row.ahead ? L.li(`At today's price it would score <b>${row.ahead.g}</b> (${row.ahead.v}) once that window opens at the close of ${day(row.ahead.day)}.`, `At today's price it would score <b>${row.ahead.g}</b> (${row.ahead.v}) when those days start, at the close of ${day(row.ahead.day)}.`) : ""}</ul>

      ${h3(3, "News and catalysts", "News and reasons to rise", p1(part.news), S.news)}
      <ul class="small"><li>${L("Starts at 10 (neutral)", "It starts at 10, which is neutral")}</li>${nw.pts.map(([t, v, u]) => `<li>${v > 0 ? "+" : "−"}${Math.abs(v)}: ${D(t)}${u ? link(u) : ""}</li>`).join("")}
        ${nw.items.map((x) => `<li class="muted">${x.date ? esc(x.date) + ": " : ""}${D(x.title || x.why || "")}${x.source ? ` (${esc(x.source)})` : ""}${x.url ? link(x.url) : ""}</li>`).join("")}<li class="muted">${srcLine}</li></ul>

      ${h3(4, "Falling-knife check: could it keep falling?", "Could it keep falling? (falling-knife check)", "−" + p1(part.risk), S.risk)}
      <ul class="small">${knife.map((x) => `<li>${x}.</li>`).join("")}</ul>

      <h3>${L("Trade plan", "The trade it would be")}</h3>
      <ol class="small">
        ${L.li(`<b>Entry:</b> at the next open, near ${P(p.entry)}; no trade if it opens below the stop or above the second target.`, `<b>Buy</b> when the market opens next, near ${P(p.entry)}. Don't buy if it opens below the stop or above the higher target.`)}
        ${L.li(`<b>Stop-loss:</b> ${P(p.stop)} (${pct(dnS, 1, true)}), ${s && s[1] <= 1.75 ? "just below the nearest support, 1 to 2 ATR away" : "1.5 ATR below the price"}. A close below it invalidates the idea.`, `<b>Stop:</b> sell if it falls to ${P(p.stop)} (${pct(dnS, 1, true)}), ${s && s[1] <= 1.75 ? "just under the nearest earlier low, 1 to 2 typical days' moves away" : "1.5 typical days' moves below the price"}. A close below it means the idea was wrong.`)}
        ${L.li(`<b>Take profit:</b> ${P(p.t1)} (first target) to ${P(p.target)} (second target). The probabilities above assume selling at the second.`, `<b>Take the gain</b> between ${P(p.t1)} (lower target) and ${P(p.target)} (higher target). The average result above assumes you wait for the higher one.`)}
        ${L.li(`<b>Time limit:</b> sell at the close of the 5th trading day (around ${day(exit)}).`, `<b>Time limit:</b> if neither has happened, sell at the end of the 5th trading day (around ${day(exit)}).`)}
      </ol>
      ${g.label === "Buy" ? L.p(`<b>Invalidation:</b> a close below ${P(p.stop)}, new bad company news, or no progress within 5 trading days.`, `<b>What would prove it wrong:</b> a closing price below ${P(p.stop)}, new bad news from the company, or no progress within 5 trading days.`, "small")
        : `<p class="small" style="margin-bottom:4px"><b>${L("Conditions still missing for a Buy", "What is still missing for a Buy")}</b></p><ul class="small">${g.hard.concat(g.gates).map((t) => `<li>${D(t)}</li>`).join("") || `<li>${L("a higher score (70 or more)", "a higher score (70 or more)")}</li>`}</ul>`}

      ${g0 !== g ? L.p(`Uses your own trading costs; at the site's default costs it scores ${g0.score}/100 (${esc(g0.label)}), as on the Quick trades page.`, `This uses your own trading costs; with the site's usual costs it scores ${g0.score}/100 (${esc(g0.label)}), as on the Quick trades page.`, "small muted") : ""}
      <h3>${L("Position size", "How much to buy")}${g.label === "Buy" ? "" : L(" (if it qualifies)", " (if it became a Buy)")}</h3>
      <div class="qt-size">${sizeHTML(g, r, row)}</div>
      <details class="small"><summary>${L("Scoring methodology", "How this score works")}</summary>${methodHTML()}
        ${L.p(`Prices: close of ${esc(row.d)}${mk.day ? `; index 5-day return ${pct(mk.r5, 1, true)}` : ""}. Not investment advice.`, `Prices are the closing prices of ${esc(row.d)}${mk.day ? `; the whole market moved ${pct(mk.r5, 1, true)} in 5 trading days` : ""}. This is not advice on what to buy.`)}</details>
    </div>`;
  }

  // the method, shared by the stock page and the Quick trades page
  function methodHTML() {
    const i = (a, b) => L.li(a, b);
    return `<ul>
      ${i("<b>Definition.</b> A quick trade buys a security that is very low right now, with good reason to expect a rise within 5 trading days, ideally of 8% or more. Long positions only.", "<b>What we look for.</b> A quick trade buys something whose price is very low right now, with good reason to believe it will rise within 5 trading days, ideally by 8% or more. Only for buying, not for betting on falls.")}
      ${i("<b>Score = low now (0–30) + expected rise (0–50) + news and catalysts (0–20, 10 is neutral) − downside risk (0–30).</b> The label is set only by the score: Buy 70–100, Watch 50–69, Avoid 0–49.", "<b>Score = how low it is (0–30) + how likely and big a rise is (0–50) + news and reasons to rise (0–20, 10 is neutral) − what could go wrong (0–30).</b> The label comes only from the score: Buy 70–100, Watch 50–69, Avoid 0–49.")}
      ${i("<b>Low now:</b> 5-day return (10 points at −10%), 20-day return (5 at −20%), distance to the 20-day average (5 at −10%), RSI(14) (5 at 25, 0 at 50), distance to the nearest support (5 within 1 ATR, 0 at 3). Proportional in between; dividends are added back.", "<b>How low it is:</b> the change over 5 trading days (10 points at −10%), the change over 20 (5 points at −20%), the distance below its 20-day average price (5 points at −10%), the 14-day RSI (5 points at 25, 0 at 50), and how close the nearest earlier low is (5 points within 1 typical day's move, 0 at 3). In between, points rise evenly; dividends are added back.")}
      ${i("<b>Expected rise:</b> probability of a gain after costs (20 points; 44% earns 0, 58% earns all), probability of touching +8% (15 points; 3% to 25%), expected value after costs (15 points; 0% to 0.60%).", "<b>How likely and big a rise is:</b> the chance of ending with a gain after costs (20 points; 44% earns 0, 58% earns all), the chance of a rise of 8% or more (15 points; from 3% to 25%), and the average result after costs (15 points; from 0% to 0.60%).")}
      ${i("<b>News and catalysts:</b> 10 is neutral; +3 no official company news behind the fall (US stocks), +3 market-wide fall, +4 year-end rebound window for the year's losers (US), −4 fall on results, −8 bad official news or new shares, −5 to +5 for all news checked by a person taken together (valid for 7 days).", "<b>News and reasons to rise:</b> 10 is neutral; +3 if no official company news is behind the fall (US shares), +3 if the whole market fell, +4 in the days when the year's losers tend to bounce (US), −4 if the fall came with its results, −8 for bad official news or new shares, −5 to +5 for all the news a person has checked, taken together (it counts for 7 days).")}
      ${i("<b>Downside risk:</b> probability of touching −8% (15 points; 8% to 40%), no support below (3), results due within 5 trading days (8), thin turnover (up to 4).", "<b>What could go wrong:</b> the chance of a fall of 8% or more (15 points; from 8% to 40%), no earlier low below the price (3), results due within 5 trading days (8), little trading (up to 4).")}
      ${i("<b>Limits.</b> At most 49 when the expected value after costs is zero or negative, or the security can't sensibly be traded (stale price, turnover under US$200,000 a day, ATR above 10% or below 0.1%, leveraged or inverse fund). At most 69 unless: 95% confidence that the expected value after costs is positive, at least 12 points for low now, an index above −3% over 5 trading days, no results due, no fall on results, no bad official news, new shares or takeover, no lasting cause found when a person checked the news, and official filings read.", "<b>Limits.</b> At most 49 when the trade loses money on average after costs, or it can't sensibly be traded (old price, under US$200,000 traded a day, a typical day's move above 10% or below 0.1%, a leveraged or inverse fund). At most 69 unless all of this is true: we are 95% sure the average result after costs is above zero, it has at least 12 points for being low, the whole market hasn't fallen 3% or more in 5 trading days, no results are due, the fall didn't come with results, there is no bad official news, sale of new shares or takeover, a person who checked the news found no lasting reason for the fall, and the official company news could be read.")}
      ${i("<b>Probabilities and expected value</b> come from replaying this trade on every stock and fund on the site since 2015 (scripts/research/quick_stats.py). Index averages use the S&P 500 since 1970 and the Hang Seng since 1986; every measured effect is shrunk by its own uncertainty. A gap through a level fills at the open; a day touching both levels counts as the stop. Only securities listed today are included, which flatters the averages slightly.", "<b>The chances and the average result</b> come from replaying this trade on every share and fund on the site since 2015. For the whole market we use the S&P 500 since 1970 and the Hang Seng since 1986; the less certain an effect is, the less it counts. If the price jumps past a level overnight, we use the opening price; a day that touches both levels counts as the stop. Companies that no longer exist are missing, which makes the averages look a little too good.")}
    </ul>`;
  }

  async function render(el, r) {
    if (!el || !window.QUICKGRADE || !r || r.is_etf === undefined) return;
    const QG = window.QUICKGRADE, FE = window.FEES, title = `<h2>⚡ ${L("Quick-trade check", "Quick-trade check")}</h2>`;
    el.innerHTML = `<div class="card">${title}<p class="small muted">${L("Computing…", "Working it out…")}</p></div>`;
    const G = await grades(), row = G && G.version >= 3 && G.rows ? G.rows[r.id] : null;
    const draw = () => {
      if (!document.body.contains(el)) return false;
      if (!row || !row.plan || !row.f) { el.innerHTML = `<div class="card">${title}<p class="small muted">${L("Insufficient price history for this security.", "Not enough price history for this one yet.")}</p></div>`; return true; }
      const user = FE && !FE.isDefault(r, FE.get(r)) ? FE.get(r) : null;
      let g0 = null, g = null;
      try {
        g0 = priced(row);
        g = user ? priced(row, QG.costs(r, { exchange: user.exchange, brokerage: user.brokerage, minComm: user.minComm, value: FE.tradeValue(r, user) })) : g0;
      } catch (e) { g = null; }
      if (!g) { el.innerHTML = `<div class="card">${title}<p class="small muted">${L("Insufficient data for this security.", "Not enough data for this one yet.")}</p></div>`; return true; }
      el.innerHTML = cardHTML(g, g0, row, r);
      const ringEl = document.getElementById("qt-ring");
      if (ringEl) ringEl.innerHTML = ringHTML(g);
      const rowEl = document.getElementById("qt-row");
      if (rowEl) {
        const lt = rowEl.querySelector(".light"), ans = rowEl.querySelector(".answer");
        if (lt) lt.textContent = LIGHT[(LABEL[g.label] || [])[1]] || "🟠";
        const rs = g.label === "Buy" ? ["all Buy conditions met", "every Buy condition is met"] : L.split(g.hard[0] || g.gates[0] || ""), hd = `${esc(g.label)}: ${g.score}/100`;
        if (ans) ans.innerHTML = rs[0] ? L(`${hd} — ${esc(rs[0])}`, `${hd} — ${esc(rs[1])}`) : hd;
        const why = rowEl.querySelector(".muted"), p = g.plan, od = row.od, v = (x) => esc(QG.show(r, x)), up = [p.t1, p.target].map((x) => pct(x / p.entry - 1, 1, true)), link = `<a href="#qt-card">${L("Quick-trade check", "Quick-trade check")}</a>`;
        if (why) why.innerHTML = L(`Low now: ${p1(row.pts.low)} of 30 points. Target range ${v(p.t1)}–${v(p.target)} (${up[0]} to ${up[1]}) within 5 trading days, reached before the stop with a probability of ${pct(od.p1, 0)} / ${pct(od.pt, 0)}; stop-loss ${v(p.stop)} (${pct(p.stop / p.entry - 1, 1, true)}). Expected value after costs: ${pct(g.net, 2, true)}. Details: ${link}.`,
          `How low it is: ${p1(row.pts.low)} of 30 points. It could rise to ${v(p.t1)}–${v(p.target)} (${up[0]} to ${up[1]}) within 5 trading days; the chance of getting there before the stop is ${pct(od.p1, 0)} for the lower price and ${pct(od.pt, 0)} for the higher one. Sell at ${v(p.stop)} (${pct(p.stop / p.entry - 1, 1, true)}) to limit the loss. Average result after costs: ${pct(g.net, 2, true)}. Details: ${link}.`);
      }
      const box = el.querySelector(".qt-size");
      const bindAcc = () => box.querySelectorAll("[data-qa]").forEach((i) => { i.onchange = () => {
        const a = account(), v = (k) => box.querySelector(`[data-qa="${k}"]`);
        a.amount = Math.max(0, parseFloat(v("amount").value) || 0); a.currency = v("currency").value; a.riskPct = Math.min(0.05, Math.max(0.001, (parseFloat(v("risk").value) || 1) / 100));
        saveAccount(a); box.innerHTML = sizeHTML(g, r, row); bindAcc();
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

  window.QTUI = { exBits, render, priced, grades, lowBits, methodHTML, day, LABEL };
})();
