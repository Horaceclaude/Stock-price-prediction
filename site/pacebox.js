/* "Rise speed vs. drop speed" and the two chances of a sudden move (3% or more in a day): the card on the stock page, the column of the
   Quick trades list and the table of causes. All numbers come from files of the site's own update: the expected ones from the row of the
   scores (mv, worked out by site/movepace.js), the measured ones from data/score/ID.json ("moves"), the causes from quick_grades.json
   ("sudden", made by scripts/research/drops.py). scripts/check_quick.py works the first two out a second time. Nothing is worked out here but sums. */
(function () {
  "use strict";
  const L = window.L, isNum = (x) => typeof x === "number" && isFinite(x), pct = (x, d, sign) => window.QUICKGRADE.pct(x, d, sign);
  const full = (x) => `${Math.round(100 * x)}%`, of100 = (x) => (x < 0.005 ? "fewer than 1" : String(Math.round(100 * x)));
  const word = (m, etf) => (etf ? [`${m} fund`, `${m} fund`] : [`${m} stock`, `${m} share`]);
  const most = (G) => (isNum((G || {}).sudden_most) ? G.sudden_most : window.QUICKGRADE.SUDDEN_MOST);

  // the column of the list
  function cell(g, G) {
    const v = g.mv;
    if (!v) return `<span class="muted">${L("unknown", "not known")}</span>`;
    const far = v[2] > most(G);
    return `<div class="nw${far ? " neg" : ""}"><b>▼ ${full(v[2])}</b>${far ? ` <span${L.attr("title", "Above the limit for a quick trade", "Too high for a quick trade")}>⚠</span>` : ""}</div><div class="nw">▲ ${full(v[3])}</div>`;
  }

  // one chance as a bar from 0 to 100%, with a mark where the limit is
  const bar = (x, cls, limit) => `<span class="pb-bar" aria-hidden="true"><span class="${cls}" style="width:${(100 * x).toFixed(1)}%"></span>${limit ? `<i style="left:${100 * limit}%"></i>` : ""}</span>`;

  function html(r, row, G) {
    const v = row.mv, m = r.market === "HK" ? "HK" : "US", H = (((G || {}).history || {}).markets || {})[m] || {}, C = ((H.pace || {}).check || {})[r.is_etf ? "fund" : "stock"], W = word(m === "HK" ? "Hong Kong" : "US", r.is_etf), limit = most(G);
    const title = `<h3>${L("Rise speed vs. drop speed", "Rise speed vs. drop speed: how fast does it go up, how fast does it go down?")}</h3>`;
    if (!v) return `<div class="qt-ud" id="pace">${title}${L.p("Not available: fewer than 200 of the last 250 trading days have a price.", "We can't say: it has too few days with a price (we need 200 of the last 250).", "small muted")}</div>`;
    const [up, down, drop, rise] = v, risk = (row.risk || [])[0], even = Math.abs(up / down - 1) < 0.005;
    const own = row.v === "Buy" ? (((((((G || {}).history || {}).markets || {})[r.market] || {}).kinds || {}).other || {}).now) : null, buys = own && isNum(own.sudden) && own.sudden > own.said_sudden + 0.01 ? own : null;
    const usual = (k) => (C && C[k] ? L(`average ${W[0]} since 2018: ${full(C[k].came)}`, `the average ${W[1]} since 2018: ${full(C[k].came)}`) : "");
    const line = (k, x, cls, a, b) => `<div class="pb-row"><div>${L(a, b)}</div><div class="pb-n"><b>${full(x)}</b></div>${bar(x, cls, k === "drop" ? limit : 0)}<div class="small muted">${usual(k)}</div></div>`;
    return `<div class="qt-ud" id="pace">${title}
      ${risk ? `<p class="notice small warn-t">⚠ <b>${L("Not for a quick trade", "Not for a quick trade")}:</b> ${L.dual(risk)}.</p>` : ""}
      <h4>${L("Chance of a sudden move in the next 5 trading days (a day that closes 3% or more away from the close before)", "How likely is a sudden move within a week? (One day that ends 3% or more away from the day before)")}</h4>
      <div class="pb">${line("drop", drop, "pb-d", "▼ Sudden drop", "▼ Sudden drop")}${line("rise", rise, "pb-u", "▲ Sudden rise", "▲ Sudden rise")}</div>
      ${L.p(`The mark is the limit for a quick trade: with more than ${full(limit)} for a sudden drop a name can't be a Buy. Even ${full(drop)} is not zero: no stock is free of sudden drops.`, `In 100 such weeks, about ${of100(drop)} would bring at least one sudden drop and about ${of100(rise)} at least one sudden rise; some weeks bring both. The small mark is our limit: above ${full(limit)} for a sudden drop it can't be a Buy. A low number is not a promise: any share can drop suddenly.`, "small")}
      ${buys ? L.p(`For past Buys this chance was a little too low: predicted ${full(buys.said_sudden)}, observed ${full(buys.sudden)}.`, `For past Buys this chance was a little too low: we said ${of100(buys.said_sudden)} in 100, and a sudden drop came after ${of100(buys.sudden)} in 100.`, "small") : ""}
      <h4>${L("Expected speed, next 5 trading days", "How big are its moves likely to be in the next 5 trading days?")}</h4>
      ${L.p(`Average rising day <b class="pos">${pct(up, 2, true)}</b>, average falling day <b class="neg">${pct(-down, 2, true)}</b>${even ? ": about the same speed" : `: ${up > down ? "rises are" : "drops are"} ${pct(Math.max(up / down, down / up) - 1, 0)} larger`}.`, `On a day when it goes up, it should go up by about <b class="pos">${pct(up, 2)}</b>. On a day when it goes down, it should go down by about <b class="neg">${pct(down, 2)}</b>. ${even ? "So both are about the same speed." : `So its ${up > down ? "rises are" : "drops are"} about ${pct(Math.max(up / down, down / up) - 1, 0)} bigger than its ${up > down ? "drops" : "rises"}.`} This says how big the moves are, not which way it goes.`, "small")}
      <div id="pace-past"></div>
      ${good(C, W)}</div>`;
  }

  // how good the four numbers were: said and came, each year with only the years before it
  function good(C, W) {
    if (!C) return "";
    const rows = C.drop.tenths.map(([p, q], i) => `<tr><td class="num">${pct(p, 1)}</td><td class="num">${pct(q, 1)}</td><td class="num">${pct(C.rise.tenths[i][0], 1)}</td><td class="num">${pct(C.rise.tenths[i][1], 1)}</td></tr>`).join("");
    return `<details class="small"><summary>${L("How good are these numbers?", "How good are these numbers?")}</summary>
      ${L.p(`Checked on ${C.drop.n.toLocaleString("en-US")} days of ${W[0]}s since 2018; for each year only the years before it were used. In ten groups of equal size, lowest chance first:`, `We checked them on ${C.drop.n.toLocaleString("en-US")} past days of ${W[1]}s since 2018. For each year we used only what the years before it had shown. Here are ten groups of the same size, the calmest first:`)}
      <div style="overflow:auto"><table class="small rec-t"><thead><tr><th class="num">${L("Drop: predicted", "Sudden drop: we would have said")}</th><th class="num">${L("Drop: observed", "Sudden drop: what came true")}</th><th class="num">${L("Rise: predicted", "Sudden rise: we would have said")}</th><th class="num">${L("Rise: observed", "Sudden rise: what came true")}</th></tr></thead><tbody>${rows}</tbody></table></div>
      ${L.p(`Average rising day: predicted ${pct(C.up.said, 2)}, observed ${pct(C.up.came, 2)}; average falling day: ${pct(C.down.said, 2)} and ${pct(C.down.came, 2)}. Model: logistic (chances) and log-linear (speeds) in the average absolute change over 5, 20, 60 and 250 days, ATR ÷ price, the market's average absolute change over 5, 20 and 250 days, results due, and a market down 3% in 5 days. Single names can differ, and a sudden drop can come without any warning. Delisted companies are missing.`, `The average rising day: we would have said ${pct(C.up.said, 2)}, it was ${pct(C.up.came, 2)}. The average falling day: ${pct(C.down.said, 2)} and ${pct(C.down.came, 2)}. The numbers come from how much it moved a day over 5, 20, 60 and 250 days, how much the whole market moved, whether its results are due, and whether the market has just fallen 3%. One single share can still do something else, and a sudden drop can come without any warning. Companies that have left the stock market are missing.`)}</details>`;
  }

  // what its closing prices did: 20, 60 and 250 trading days. M: "moves" of data/score/ID.json
  function past(r, M) {
    const ns = ["20", "60", "250"].filter((n) => (M.w || {})[n]), cols = ns.map((n) => M.w[n]), L2 = (a, b) => L(a, b), day = (d) => L.days(d);
    if (!ns.length) return "";
    const tr = (t, f) => `<tr><td>${t}</td>${cols.map((c) => `<td class="num">${f(c)}</td>`).join("")}</tr>`, ok = (x, f) => (isNum(x) ? f(x) : "–");
    const k = cols[0], n = ns[0], [days, ups, downs, U, D, , , mean] = k, full2 = isNum(U) && isNum(D);
    const faster = full2 && Math.abs(U / D - 1) >= 0.005 ? (U > D ? [`Over ${n} trading days it rose faster than it dropped`, `Over the last ${n} trading days it rose faster than it dropped`] : [`Over ${n} trading days it dropped faster than it rose`, `Over the last ${n} trading days it dropped faster than it rose`]) : null;
    const list = (M.last || []).map(([d, x, mk, res]) => `<tr><td>${day(d)}</td><td class="num"><b class="${x > 0 ? "pos" : "neg"}">${pct(x, 1, true)}</b></td><td class="num">${ok(mk, (y) => pct(y, 1, true))}</td><td>${res ? L("results that day or the day before", "its results came out that day or the day before") : ""}</td></tr>`).join("");
    const all = M.w["250"] || cols[cols.length - 1], count = all[5] + all[6];
    return `<h4>${L("Measured speed", "What it really did")}</h4>
      ${faster ? `<p class="small"><b>${L(faster[0], faster[1])}</b>: ${L(`${pct(U, 2, true)} on the average rising day, ${pct(-D, 2, true)} on the average falling day`, `${pct(U, 2)} on an average rising day, ${pct(D, 2)} on an average falling day`)}.</p>` : ""}
      <div style="overflow:auto"><table class="small qt-t"><thead><tr><th>${L("Trading days", "The last ... trading days")}</th>${ns.map((x) => `<th class="num">${x}</th>`).join("")}</tr></thead><tbody>
        ${tr(L2("Rising / falling days", "Days it went up / down"), (c) => `${c[1]} / ${c[2]}`)}
        ${tr(L2("Rise speed: average rising day", "Rise speed (an average rising day)"), (c) => ok(c[3], (x) => pct(x, 2, true)))}
        ${tr(L2("Drop speed: average falling day", "Drop speed (an average falling day)"), (c) => ok(c[4], (x) => pct(-x, 2, true)))}
        ${tr(L2("Rise speed ÷ drop speed", "Rise speed ÷ drop speed (above 1: it rises faster)"), (c) => (isNum(c[3]) && c[4] > 0 ? (c[3] / c[4]).toFixed(2) : "–"))}
        ${tr(L2("Average day", "An average day, all days together"), (c) => pct(c[7], 2, true))}
        ${tr(L2("Sudden drops (3% or more)", "Sudden drops (3% or more in a day)"), (c) => `<b>${c[5]}</b>`)}
        ${tr(L2("Sudden rises (3% or more)", "Sudden rises (3% or more in a day)"), (c) => `<b>${c[6]}</b>`)}</tbody></table></div>
      ${L.p("This is a fact about the past, not a signal: in our tests since 2016, names that had risen faster than they dropped did not do better over the next 5 days. Dividends are added back.", "This is what happened, not a sign of what comes next. In our tests since 2016, shares that had risen faster than they dropped did no better in the next 5 trading days. Dividends are added back.", "small muted")}
      ${full2 ? `<details class="small"><summary>${L("The math, with its proof", "The math, and why it is always right")}</summary>
        ${L.p(`U = mean of the positive changes, D = mean size of the negative ones, p and q = shares of rising and falling days. Then mean day = p·U − q·D, exactly: p·U is the sum of all rises ÷ all days, q·D the sum of all drops ÷ all days, and their difference is the sum of all changes ÷ all days. Here, ${n} trading days: ${ups}/${days} × ${pct(U, 3)} − ${downs}/${days} × ${pct(D, 3)} = ${pct(ups / days * U - downs / days * D, 3, true)}; measured mean ${pct(mean, 3, true)}.`, `Add up all the rises and share them over all days. Add up all the drops and share them over all days. The first minus the second must be the average day, because nothing else is left. With its numbers for ${n} trading days: ${ups} of ${days} days went up by ${pct(U, 3)} on average, ${downs} of ${days} went down by ${pct(D, 3)}. ${ups}/${days} × ${pct(U, 3)} − ${downs}/${days} × ${pct(D, 3)} = ${pct(ups / days * U - downs / days * D, 3, true)}. The average of all days, worked out the other way, is ${pct(mean, 3, true)}: the same.`)}
        ${L.p(`Break-even: with these two speeds it needs more than D ÷ (U + D) = ${pct(D / (U + D), 1)} rising days (among days that move) to gain; it had ${pct(ups / (ups + downs), 1)}.`, `With these two speeds it has to go up on more than ${pct(D / (U + D), 1)} of the days it moves to make a gain (that is D ÷ (U + D)). It went up on ${pct(ups / (ups + downs), 1)}.`)}</details>` : ""}
      ${list ? `<details class="small"><summary>${L(`Its sudden moves in ${all[0]} trading days: ${all[5]} drops, ${all[6]} rises`, `Its sudden moves in the last ${all[0]} trading days: ${all[5]} drops and ${all[6]} rises`)}</summary>
        <div style="overflow:auto"><table class="small"><thead><tr><th>${L("Day", "Day")}</th><th class="num">${L("Change", "How much")}</th><th class="num">${L("Market that day", "The whole market that day")}</th><th>${L("Results", "Results")}</th></tr></thead><tbody>${list}</tbody></table></div>${count > M.last.length ? `<p class="muted">${L(`The newest ${M.last.length} are shown.`, `These are the newest ${M.last.length}.`)}</p>` : ""}</details>` : ""}
      <p class="muted small">${L(`Closing prices up to ${day(M.day)}.`, `From closing prices up to ${day(M.day)}.`)} <a href="#/quick">${L("What causes sudden moves?", "What causes sudden drops and rises?")}</a> ${L("(Quick trades page, “Methodology and updates”)", "(on the Quick trades page, under \"How this works\")")}</p>`;
  }
  const docs = {};
  // at once when the file is already here, so that a card drawn again during the day keeps its open parts
  async function fill(r) {
    const id = r.id, put = (M) => { const b = document.getElementById("pace-past"); if (b && M) b.innerHTML = past(r, M); }, old = docs[id];
    if (old && old.v) put(old.v);
    if (!old || Date.now() - old.at > 600000) docs[id] = { at: Date.now(), p: fetch(`data/score/${id.replace(":", "_")}.json`, { cache: "no-cache" }).then((x) => (x.ok ? x.json() : null)).then((x) => (x && x.moves) || null).catch(() => null) };
    const q = docs[id], v = await q.p;
    if (!q.v) { q.v = v || (old && old.v) || null; put(q.v); }
  }

  const WHY = {
    jumpy: ["Normal for this security (at most 1.5 typical daily moves)", "It always jumps this much: for this name 3% is an ordinary day (at most 1.5 of its typical daily moves)"],
    market: ["The whole market (index × beta explains at least half)", "The whole market moved (this explains at least half of it)"],
    industry: ["Its industry (the median stock moved at least half as much)", "Its whole industry moved (at least half as much)"],
    results: ["Its results, that day or the day before", "Its results came out that day or the day before"],
    news: ["Other official company news, that day or the day before", "Other official company news came out that day or the day before"],
    bad: ["Bad official news or new shares", "Bad official news, or the company sold new shares"],
    back: ["Reversal: it had moved 5% or more the other way in 5 days", "It turned around: it had gone 5% or more the other way in 5 days"],
    on: ["Continuation: it had already moved 5% or more this way in 5 days", "It kept going: it had already gone 5% or more this way in 5 days"],
    none: ["Nothing found in our data", "We found no reason in our data"],
  };
  // what was behind the sudden moves since 2016
  function causes(G, markets) {
    const S = (G || {}).sudden, ms = markets.filter((m) => ((S || {}).markets || {})[m]);
    if (!ms.length) return "";
    const one = (m) => {
      const q = S.markets[m], k = q.stock, T = k.drop.n.toLocaleString("en-US"), U = k.rise.n.toLocaleString("en-US"), mk = m === "HK" ? "Hong Kong" : "US", keys = Object.keys(WHY).sort((a, b) => (a === "none") - (b === "none") || k.drop.causes[b][0] - k.drop.causes[a][0]);
      return `<h4>${mk} ${L("stocks", "shares")}, ${q.first.slice(0, 4)}–${q.last.slice(0, 4)}</h4>
        ${L.p(`${T} sudden drops (${pct(k.drop.share, 1)} of all days of a stock) and ${U} sudden rises (${pct(k.rise.share, 1)}). In an average year ${pct(k.drop.names, 0)} of the stocks had at least one drop. Funds: ${pct(q.fund.drop.share, 1)} and ${pct(q.fund.rise.share, 1)} of the days.`, `${T} sudden drops (on ${pct(k.drop.share, 1)} of all days) and ${U} sudden rises (on ${pct(k.rise.share, 1)}). In an average year ${Math.round(100 * k.drop.names)} of 100 shares had at least one sudden drop. Funds are calmer: ${pct(q.fund.drop.share, 1)} and ${pct(q.fund.rise.share, 1)} of the days.`, "small")}
        <div style="overflow:auto"><table class="small"><thead><tr><th>${L("First cause that fits", "What was behind it (the first that fits)")}</th><th class="num">${L("Share of drops", "Of 100 sudden drops")}</th><th class="num">${L("Share of rises", "Of 100 sudden rises")}</th></tr></thead><tbody>${keys.map((x) => `<tr><td>${L(...WHY[x])}</td>${k.drop.causes[x][0] + k.rise.causes[x][0] ? `<td class="num">${pct(k.drop.causes[x][1], 1)}</td><td class="num">${pct(k.rise.causes[x][1], 1)}</td>` : `<td class="num muted" colspan="2">${L("not in our data", "not in our data")}</td>`}</tr>`).join("")}</tbody></table></div>
        ${L.p(`Results days are the most dangerous single days: ${pct(k.drop.on_results, 0)} of them brought a sudden drop, ${pct(k.rise.on_results, 0)} a sudden rise.`, `The days around its results are the most dangerous: ${pct(k.drop.on_results, 0)} of them brought a sudden drop, ${pct(k.rise.on_results, 0)} a sudden rise.`, "small")}`;
    };
    return `${ms.map(one).join("")}
      ${L.p("<b>What helps to see them coming:</b> the size of a name's usual moves (by far the most), the size of the whole market's moves, and results due. <b>What did not add anything in our tests:</b> RSI, beta, turnover, past returns, distance to the 200-day average, the worst day so far, news and more complex models (decision trees). So the chance says how likely a sudden drop is, never on which day it comes.", "<b>What helps to see them coming:</b> how much a name usually moves (by far the most important), how much the whole market moves, and whether results are due. <b>What did not help in our tests:</b> RSI, beta, how much it is traded, past gains, the distance to its 200-day average, its worst day so far, news, and more complicated models. So we can say how likely a sudden drop is, but never on which day it comes.", "small")}
      ${L.p("The causes are found by fixed rules. Newspaper stories of past years are not in our data, nor are Hong Kong's other official announcements, so some moves “without a cause” had one. Delisted companies are missing.", "We find the causes by fixed rules. We have no newspaper stories from past years, and for Hong Kong no other official announcements, so some moves \"without a reason\" did have one. Companies that have left the stock market are missing.", "small muted")}`;
  }

  /* "Can a quick trade win 90 times out of 100?" Everything from scripts/ninety.json (scripts/research/ninety.py): the Buys, the search for rules, what small
     goals do to the share of gains and to the average result, and the index over long times */
  function ninety(G) {
    const N = (G || {}).ninety;
    if (!N) return "";
    const B = N.buys, R = N.rules, T = N.trees, p2 = (x) => pct(x, 2, true), n = (x) => x.toLocaleString("en-US"), at = (d) => N.index.rows.find((r) => r[0] === d), hi = of100;
    const rows = N.plans.map((x) => `<tr><td class="num">${p2(x.goal)}</td><td class="num">${x.days} ${L("days", "days")}</td><td class="num"><b>${hi(x.buys.gain)}</b></td><td class="num">${hi(x.any.gain)}</td><td class="num pos">${p2(x.buys.up)}</td><td class="num neg">${p2(x.buys.down)}</td><td class="num">${p2(x.buys.net)}</td><td class="num">${p2(x.buys.fund)}</td></tr>`).join("");
    const small = N.plans[0], wins = Math.round(-small.buys.down / small.buys.up);
    return `<details class="small" id="q-ninety"><summary><b>${L("Can a quick trade have a 90% win rate?", "Can a quick trade win 90 times out of 100?")}</b></summary>
      ${L.p(`<b>We found no stock with a 90% chance of being higher in a week.</b> ${pct(B.any_week, 0)} of US stocks were higher after 5 trading days, and ${pct(B.week, 0)} of the past Buys. Sold by their rule, ${pct(B.steps, 0)} of the Buys ended with a gain (any US stock sold that way: ${pct(B.any_steps, 0)}); mean gain ${p2(B.up)}, mean loss ${p2(B.down)}, mean trade ${p2(B.net)}.`, `<b>We found no share with a 90% chance to be higher in a week.</b> After 5 trading days, ${hi(B.any_week)} of 100 US shares were higher, and ${hi(B.week)} of 100 past Buys. Sold by the steps, ${hi(B.steps)} of 100 Buys ended with a gain (any US share sold this way: ${hi(B.any_steps)}). The average gain was ${p2(B.up)}, the average loss ${p2(B.down)}, and all together ${p2(B.net)} per trade.`)}
      ${L.p(`<b>We searched for it.</b> Of ${n(R.tried)} rules tried on 2016–2021, ${R.over90} reached 90% (${R.first.n} cases on ${R.first.days} days). From 2022 on it reached ${pct(R.first.later, 0)}. The ${R.best.n} best rules with at least 30 days fell from ${pct(R.best.then, 0)} to ${pct(R.best.later, 0)}. Decision trees gave their top 1% a chance of ${pct(T.top.said, 0)}; ${pct(T.top.came, 0)} rose.`, `<b>We looked for it.</b> We tried ${n(R.tried)} rules on 2016–2021. Only ${R.over90} of them had 90 gains in 100 (${R.first.n} cases on ${R.first.days} days). From 2022 on it had ${hi(R.first.later)}. The ${R.best.n} best rules with at least 30 days fell from ${hi(R.best.then)} to ${hi(R.best.later)}. A more complex model (decision trees) was ${pct(T.top.said, 0)} sure of its best 1%, but only ${pct(T.top.came, 0)} of them rose.`)}
      ${L.p("<b>How a 90% win rate is made:</b> sell at a small goal, otherwise wait. Past Buys since 2018, after costs:", "<b>How a 90 is made:</b> sell at a tiny gain, and wait when it doesn't come. This is what that did to our past Buys since 2018, after costs:")}
      <div style="overflow:auto"><table class="small"><thead><tr><th class="num">${L("Goal", "Sell at")}</th><th class="num">${L("Time limit", "Wait at most")}</th><th class="num">${L("Gains, Buys (%)", "Buys with a gain, of 100")}</th><th class="num">${L("Gains, random stocks (%)", "Random shares with a gain, of 100")}</th><th class="num">${L("Mean gain", "Average gain")}</th><th class="num">${L("Mean loss", "Average loss")}</th><th class="num">${L("Mean trade", "All trades together")}</th><th class="num">${L("SPY, same days", "The fund SPY on the same days")}</th></tr></thead><tbody>${rows}</tbody></table></div>
      ${L.p(`Random stocks win as often, so a 90% win rate comes from the small goal, not from the stock. With the first goal one mean loss cancels about ${wins} mean gains. None of these plans was measurably ahead of SPY. Losses are taken at the time limit; delisted companies are missing, so real losses are larger.`, `Shares drawn at random win just as often. So 90 comes from the tiny goal, not from a good share. The few losses are big: in the first row one average loss eats up about ${wins} average gains. None of these plans was clearly better than simply holding the fund SPY. Companies that have left the stock market are missing, so the real losses are bigger.`)}
      ${L.p(`<b>What did rise 9 times out of 10: the whole market over many years.</b> The S&P 500 was higher after a week in ${pct(at(5)[1], 0)}, after a year in ${pct(at(250)[1], 0)}, after 10 years in ${pct(at(2500)[1], 0)} and after 15 years in ${pct(at(3750)[1], 0)} of all starts since ${N.index.first.slice(0, 4)} (without dividends). Its worst 10 years: ${pct(at(2500)[3], 0, true)}. Past results are no promise.`, `<b>What did rise 9 times out of 10: the whole US market, over many years.</b> We took every day since ${N.index.first.slice(0, 4)} as a start. The S&P 500 was higher after a week in ${pct(at(5)[1], 0)}, after a year in ${pct(at(250)[1], 0)}, after 10 years in ${pct(at(2500)[1], 0)} and after 15 years in ${pct(at(3750)[1], 0)} of cases (without dividends). But in the worst 10 years it changed by ${pct(at(2500)[3], 0, true)}. The past is no promise.`)}</details>`;
  }

  window.PACEBOX = { html, fill, cell, causes, ninety };
})();
