/* The predicted next closing price on the Quick trades list and on the stock page: loads the numbers (data/tomorrow/, scripts/tomorrow.js),
   lets site/tomorrow.js work the forecast out from the newest prices, and says in words what it rests on and how good such forecasts were.
   It is extra information: the quick-trade score doesn't use it. */
(function () {
  "use strict";
  const L = window.L, T = window.TOMORROW, esc = (s) => window.SITE.esc(s), P = (x, d, sign) => window.QUICKGRADE.pct(x, d, sign);
  const docs = {}, quotes = {}, KEEP = 600000;      // a file of the nightly update is asked for again after 10 minutes at the earliest
  function file(name, fresh) {
    const k = docs[name];
    if (k && (!fresh || Date.now() - k.at < KEEP)) return k.p;
    const e = (docs[name] = { at: Date.now() });
    e.p = fetch(`data/tomorrow/${name}.json`, { cache: "no-cache" }).then((r) => (r.ok ? r.json() : null)).catch(() => null)
      .then(async (x) => { if (x) return x; if (docs[name] === e) delete docs[name]; return k ? k.p : null; });
    return e.p;
  }
  const D = {};
  // Hong Kong's forecast needs the US prices too
  async function load(markets, fresh) {
    const ask = markets.includes("HK") ? ["US", "HK"] : markets, live = window.LIVE;
    const got = await Promise.all(ask.map((m) => (live ? live.quotes(m, fresh ? "kept" : undefined).catch(() => null) : null)));
    ask.forEach((m, i) => { if (got[i]) quotes[m] = got[i].q; });
    const files = await Promise.all(markets.map((m) => file(m, fresh)));
    markets.forEach((m, i) => { if (files[i] && files[i].rows && files[i].stats) D[m] = files[i]; });
    return markets.some((m) => D[m]);
  }
  // g: its row of the quick-trade scores: while the market trades, the forecast starts from the price the page shows
  function of(id, m, g, now) {
    if (!D[m]) return { none: "file" };
    const q = (quotes[m] || {})[id], t = g && g.lv && g.lv.t, own = g && g.plan ? (window.SITE.isNum(g.plan.c) ? g.plan.c : g.plan.e) : null;
    const use = t && own > 0 && (!q || t >= q.time) && T.phase(m, D[m].day, now || Date.now()).name === "open" ? { price: own, time: t, session: "regular", date: T.clock(t * 1000, m).date } : q;
    return T.forecast(D[m], id, { ...(quotes[m] || {}), [id]: use }, quotes.US, now || Date.now());
  }
  const NONE = {
    file: ["not available: the file could not be loaded", "not available right now: its file could not be loaded"],
    data: ["not available: too short a price history", "not available: it has too few past prices"],
    check: ["not shown: a second, separate calculation did not match", "not shown: a second program worked it out again and got something else"],
    change: ["not available: from that day the share is on another price scale (rights issue, split or similar)", "not available: from that day one share is worth something else (new shares, a split or similar)"],
    old: ["not available: no trade in the last 5 trading days", "not available: nobody traded it in the last 5 trading days"],
    behind: ["not available: the last closing prices are missing", "not available: the last closing prices are missing"],
    price: ["waiting for today's first trade", "waiting for today's first price"],
    close: ["waiting for today's closing price", "waiting for today's closing price"],
  };
  const day = (iso) => L.date(iso, { weekday: 1 }), show = (r, x) => window.QUICKGRADE.show(r, x), hundred = (p) => Math.round(100 * p), tone = (up) => (up >= 0.55 ? "pos" : up <= 0.45 ? "neg" : "muted");
  // an estimated price is put on a step the market can trade at; its change is that of the price shown, so that the reader can check it
  const est = (r, x) => window.METRICS.price({ market: r.market, is_etf: r.is_etf, price_step: r.price_step, price: x }, x, { snap: true });
  const change = (r, f, x) => +est(r, x === undefined ? f.price : x).replace(/,/g, "") / f.from - 1;
  // the cell of the list. r: a row of the list (market m, type t), g: its scores
  function cell(r, g) {
    const f = of(r.id, r.m, g), w = { market: r.m, is_etf: r.t === "ETF" };
    if (f.none) return `<span class="muted">–</span><div class="small muted why-none">${L(...NONE[f.none])}</div>`;
    return `<b>${est(w, f.price)}</b> <span class="small ${tone(f.up)}">${P(change(w, f), 1, true)}</span><div class="small muted nw">${f.live ? "vs now" : "vs close"} ${show(w, f.from)}</div><div class="small muted nw">${est(w, f.lo)} – ${est(w, f.hi)}</div>
      <div class="small muted nw">${L(`P(up) ${hundred(f.up)}%`, `up: ${hundred(f.up)} in 100`)}</div><div class="small muted nw">${day(f.target)}</div>`;
  }

  // what the forecast rests on, in words
  function reason(f, r, d) {
    const back = `${esc(r.currency)} ${show(r, f.from)}`, us = r.market === "US", x = (v) => P(Math.exp(v) - 1, 1, true), s = f.seen || {};
    const when = f.session === "post" ? ["after the close", "after the market closed"] : ["before the opening", "before the opening"];
    if (f.live) return [`The market is open. The forecast starts from the last trade (${back})${us ? " and adds only the average daily drift" : ""}: nothing we tested says where the next session will take it.`,
      `The market is open. The forecast starts from the price now (${back})${us ? " and adds only the small average rise of a day" : ""}: nothing we tested can say where the price goes on the next day.`];
    if (f.kind === "ext") return [`It trades ${when[0]}: ${x(s.own)} against the close of ${back}. The forecast keeps the part of such a move that was still there at the next close in the past.`,
      `It is being traded ${when[1]}: ${x(s.own)} compared with the closing price of ${back}. The forecast keeps the part of such a move that was usually still there at the next closing.`];
    if (f.kind === "market") return [`No trade of its own ${when[0]}; the whole market (SPY) stands at ${x(s.spy)}, and the forecast moves with it as this security usually does.`,
      `Nobody has traded it ${when[1]} yet. The whole US market (the fund SPY) is at ${x(s.spy)}, and the forecast moves with it as much as this one usually does.`];
    if (f.kind === "night" || f.kind === "both") return [`Measured from New York's last close before Hong Kong's close: the S&P 500 fund SPY ${x(s.spy)}, the fund FXI (large Chinese companies listed in Hong Kong) ${x(s.fxi)}${s.own !== null ? `, its own US-listed share ${x(s.own)}` : ""}${f.part < 1 ? "; the New York session is not over yet" : ""}. The forecast is what usually followed for this security. What FXI moved before New York opened counts for little, because Hong Kong had mostly made that move itself.`,
      `Prices in New York, compared with the last closing there before Hong Kong closed: SPY (the 500 big US companies) ${x(s.spy)}, and FXI (big Chinese companies listed in Hong Kong) ${x(s.fxi)}${s.own !== null ? `; its own share in New York ${x(s.own)}` : ""}${f.part < 1 ? ". Trading in New York is not over yet" : ""}. The forecast is what usually happened to this one after such moves. What FXI moved before New York opened counts for little, because Hong Kong had mostly made that move already.`];
    return us ? [`Nobody has traded since the close of ${back}, so the forecast is that close plus the average daily drift. It gets more precise once trading before the opening starts.`,
      `There is no newer price than the closing price of ${back}, so the forecast is that price plus the small average rise of a day. It gets better once people trade before the opening.`]
      : [`New York has not traded since Hong Kong's close (${back}), so the best estimate is no change. It gets more precise once New York trades.`,
        `New York has not traded since Hong Kong closed (${back}), so our best estimate is: no change. It gets better once New York trades.`];
  }
  // how good such forecasts were: in the test, and since they are on this page
  function proof(f, r, d, rec) {
    const row = d.rows[r.id], S = d.stats[r.market][["stocks", "funds", "both"][row.g]], us = r.market === "US", n = (v) => Math.round(v).toLocaleString("en-US"), ys = S.years.map((y) => y.inside), kind = us ? (row.g === 1 ? ["US ETFs", "US funds"] : ["US stocks", "US shares"]) : row.g === 1 ? ["Hong Kong ETFs", "Hong Kong funds"] : row.g === 2 ? ["Hong Kong stocks with a US listing", "Hong Kong shares that also trade in New York"] : ["Hong Kong stocks", "Hong Kong shares"];
    const E = us ? d.stats.US.ext : null, e = E && E.late && (E.late[row.g === 1 ? "funds" : "stocks"] || {}).test, since = S.years[0].year;
    const a = `${n(S.n)}`, miss = [P(S.miss, 2), P(S.miss0, 2)];
    const out = [us ? [`<b>With the last close alone</b>, tested on ${a} days of ${kind[0]} since ${since}: the next close was higher in ${P(S.up, 1)} of cases, and the average miss was ${miss[0]}, the same as for “no change” (${miss[1]}). So the direction is close to a coin flip, and the range is the useful part.`,
      `<b>From the closing price alone</b>, tested on ${a} past days of ${kind[1]} since ${since}: the next closing price was higher ${P(S.up, 1)} of the time, and the forecast was off by ${miss[0]} on average, no better than saying “no change” (${miss[1]}). So up or down is close to a coin flip, and the range is the useful part.`]
      : [`<b>After a full New York session</b>, tested on ${a} days of ${kind[0]} since ${since}, each with earlier data only: right direction in ${P(S.right, 1)} of cases; average miss ${miss[0]} against ${miss[1]} for “no change”. <b>Most of it is in the opening price already</b>: from the opening to the close the direction was right in only ${P(S.open, 1)}, so it is not a profit to catch.`,
        `<b>After a full day in New York</b>, tested on ${a} past days of ${kind[1]} since ${since}, each time with older data only: up or down was right ${P(S.right, 1)} of the time, and the forecast was off by ${miss[0]} on average (saying “no change”: ${miss[1]}). <b>Most of the move is already there when Hong Kong opens</b>: from the opening to the closing it was right only ${P(S.open, 1)} of the time, so you can't earn the predicted move by buying in the morning.`]];
    if (e) out.push([`<b>With the price shortly before the opening</b> (last 90 minutes; test year ${e.year}, ${n(e.n)} cases): right direction in ${P(e.right, 1)}, and the average miss was ${P(1 - e.error, 0)} smaller than for “no change”. That move, too, is in the opening price already.`,
      `<b>With the price shortly before the opening</b> (the last 90 minutes; test year ${e.year}, ${n(e.n)} cases): up or down was right ${P(e.right, 1)} of the time, and the forecast was off by ${P(1 - e.error, 0)} less than saying “no change”. That move, too, is already there when the market opens.`]);
    const al = us && f.kind === "market" ? ((f.session === "pre" && E.late.alone) || null) : null;
    if (al) out.push([`<b>Without a trade of its own</b>, as now, the market's move alone gave the right direction in ${P(al.right, 1)} of ${n(al.n)} cases since ${+al.since}, with an average miss only ${P(1 - al.error, 1)} smaller than for “no change”.`,
      `<b>As long as nobody has traded it yet</b>, as now, the whole market's move alone was right about up or down ${P(al.right, 1)} of the time (${n(al.n)} cases since ${+al.since}), and the forecast was off by only ${P(1 - al.error, 1)} less than saying “no change”.`]);
    out.push([`<b>The 80% range</b> held between ${P(Math.min(...ys), 0)} and ${P(Math.max(...ys), 0)} of the closes in each year of the test (its width was set on these same years, so this is not an independent test): about 2 of 10 closes fall outside, and large news moves far outside.`,
      `<b>The range for 8 out of 10</b> held between ${P(Math.min(...ys), 0)} and ${P(Math.max(...ys), 0)} of the closing prices in each year of the test. We set its width on these same years, so that is no fully fair test. About 2 out of 10 end outside, and after big news far outside.`]);
    const R = rec && rec[r.market];
    out.push(R && R.n ? [`<b>Live record</b> since ${day(R.since)}: ${R.days} trading day${R.days === 1 ? "" : "s"}, ${n(R.n)} forecasts of all ${us ? "US" : "Hong Kong"} names, right direction in ${P(R.right, 1)}, ${P(R.inside, 1)} inside the range, average miss ${P(R.miss, 2)} (“no change”: ${P(R.miss0, 2)}).${R.days < 20 ? " Fewer than 20 days: too few to judge." : ""}`,
      `<b>Real results</b> since ${day(R.since)}: ${R.days} trading day${R.days === 1 ? "" : "s"}, ${n(R.n)} forecasts of all ${us ? "US" : "Hong Kong"} names. Up or down was right ${P(R.right, 1)} of the time, ${P(R.inside, 1)} ended inside the range, and they were off by ${P(R.miss, 2)} on average (saying “no change”: ${P(R.miss0, 2)}).${R.days < 20 ? " Fewer than 20 days: too few to judge." : ""}`]
      : ["<b>Live record:</b> starts with the first forecast that was kept before an opening.", "<b>Real results:</b> they start with the first forecast that was saved before an opening."]);
    out.push(["The names tested are those listed today; delisted companies are missing. The site's own short-term model found no signal that predicts the next day, so it isn't used here.", "We tested the names that exist today; companies that have left the market are missing. Our own short-term model found nothing that predicts the next day, so it isn't used here."]);
    return out;
  }
  // the box in the quick-trade check of a stock page. r: the stock's file
  function box(r, g, extra) {
    const f = of(r.id, r.market, g), d = D[r.market], x = extra || {};
    if (f.none) return `<div class="qt-ud nx"><h3>${L("Predicted next closing price", "What price on the next trading day?")}</h3><p class="small muted">${L(...NONE[f.none])}${f.target ? ` (${day(f.target)})` : ""}</p></div>`;
    const c = esc(r.currency), px = (v) => `${c} ${show(r, v)}`, ex = (v) => `${c} ${est(r, v)}`, up = hundred(f.up), row = d.rows[r.id], today = T.clock(Date.now(), r.market).date === f.target, K = x.last && x.last[r.id];
    const say = up >= 45 && up <= 55 ? ["close to a coin flip", "that is close to a coin flip"] : up > 55 ? ["leaning up", "a rise is more likely than a fall"] : ["leaning down", "a fall is more likely than a rise"];
    const rows = proof(f, r, d, x.record);
    return `<div class="qt-ud nx"><h3>${L(`Predicted closing price, ${day(f.target)}${today ? " (today)" : ""}`, `What price ${today ? "at today's close" : "on the next trading day"}? (${day(f.target)})`)}</h3>
      <p class="ud-top"><b>${ex(f.price)}</b> <span class="${tone(f.up)}">${P(change(r, f), 2, true)}</span> <span class="small muted">${L(`from ${f.live ? "the last trade" : "the last close"}, ${px(f.from)}`, `from ${f.live ? "the price now" : "the last closing price"}, ${px(f.from)}`)}</span></p>
      ${L.p(`<b>80% range:</b> ${ex(f.lo)} to ${ex(f.hi)} (${P(change(r, f, f.lo), 1, true)} to ${P(change(r, f, f.hi), 1, true)}). <b>P(close above ${px(f.from)}): ${up}%</b>, ${say[0]}.`,
        `<b>In 8 out of 10 cases</b> it should end between ${ex(f.lo)} and ${ex(f.hi)} (${P(change(r, f, f.lo), 1, true)} to ${P(change(r, f, f.hi), 1, true)}). <b>Chance that it ends above ${px(f.from)}: ${up} in 100</b>; ${say[1]}.`, "small")}
      ${L.p(...reason(f, r, d), "small")}
      ${f.off ? L.p(`Ex-dividend on that day: the forecast is already lower by the dividend of ${c} ${+f.off.toFixed(4)}.`, `From that day a buyer no longer gets the dividend of ${c} ${+f.off.toFixed(4)}, so the forecast is already lower by it.`, "small") : ""}
      ${row.f ? L.p("<b>Results are due around that day</b>: the price can jump far outside the range.", "<b>Its results come out around that day</b>: the price can jump far outside the range.", "small warn-t") : ""}
      ${K ? L.p(`Last forecast, for ${day(K[0])}: ${ex(K[2])} (${est(r, K[3])} to ${est(r, K[4])}); it closed at ${px(K[5])}, ${K[5] >= K[3] && K[5] <= K[4] ? "inside" : "<b>outside</b>"} the range.`, `Our last forecast, for ${day(K[0])}, was ${ex(K[2])} (${est(r, K[3])} to ${est(r, K[4])}). It ended at ${px(K[5])}, ${K[5] >= K[3] && K[5] <= K[4] ? "inside" : "<b>outside</b>"} that range.`, "small muted") : ""}
      ${L.p("For information: the quick-trade score doesn't use this forecast.", "Only extra information: the quick-trade score doesn't use it.", "small muted")}
      <details class="small"><summary>${L("How accurate is this?", "How good is this forecast?")}</summary><ul>${rows.map(([a, b]) => L.li(a, b)).join("")}</ul></details></div>`;
  }
  async function extras(fresh) { const [record, last] = await Promise.all([file("record", fresh), file("last", fresh)]); return { record, last }; }

  window.NEXTCLOSE = { load, of, cell, box, extras, proof, D };
})();
