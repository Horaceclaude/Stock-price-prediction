/* The live scoreboard on the Track record page: what really happened after each label the site gave, after costs and against the market.
   The numbers come from engine/pipeline/scoreboard.py (data/meta.json, "scoreboard"). Under MIN_CASES finished cases a label shows no result. */
(function () {
  "use strict";
  const L = window.L, isNum = (x) => typeof x === "number" && isFinite(x);
  const pct = (x, d = 2, sign = true) => `${sign && x > 0 ? "+" : x < 0 ? "−" : ""}${(Math.abs(x) * 100).toFixed(d)}%`;
  const tee = (t) => `<span class="muted">(t = ${t < 0 ? "−" : ""}${Math.abs(t).toFixed(1)})</span>`;
  const count = (n) => (n || 0).toLocaleString("en-US");
  const NAME = { US: ["United States", "United States"], HK: ["Hong Kong", "Hong Kong"] }, FUND = { US: "SPY", HK: "2800.HK" };
  const HOLD = { 5: ["5 trading days", "a week (5 trading days)"], 21: ["21 trading days (interim)", "after 1 month (first look)"], 63: ["63 trading days (interim)", "after 3 months (second look)"], 252: ["252 trading days", "after 1 year (what the rating is for)"] };

  // From a t-value of 3 on a difference is called one, from 2 on a weak sign: with many labels looked at, 2 comes up by luck too often (Harvey, Liu and Zhu 2016)
  // what a row may say: "few" (no result), "early" (a result from too few different days) or "ok"
  const stateOf = (e, b) => ((e.n || 0) < (b.min_cases || 20) ? "few" : (e.days || 0) < (b.min_days || 20) ? "early" : "ok");

  function row(label, e, b, lists) {
    const st = stateOf(e, b), num = (x, d) => `<td class="num ${x > 0 ? "pos" : x < 0 ? "neg" : ""}">${pct(x, d)}</td>`;
    const n = `<td class="num">${count(e.n)}</td><td class="num">${count(e.days)}</td>`;
    if (st === "few") return `<tr><td><b>${label}</b></td>${n}<td colspan="4" class="muted">${e.n ? L(`too few finished cases (minimum ${b.min_cases || 20})`, `too few finished cases to say anything (we need ${b.min_cases || 20})`) : L("no finished case yet", "none has finished yet")}</td></tr>`;
    const sure = st === "early" ? `<span class="muted">${lists ? L(`early: ${e.days} of ${b.min_days || 20} lists`, `too early: ${e.days} of ${b.min_days || 20} lists`) : L(`early: ${e.days} of ${b.min_days || 20} days`, `too early: ${e.days} of ${b.min_days || 20} days`)}</span>`
      : !isNum(e.t) ? "–" : Math.abs(e.t) >= 3 ? `<b>${e.t > 0 ? L("better than the market", "better than the market") : L("worse than the market", "worse than the market")}</b> ${tee(e.t)}`
        : Math.abs(e.t) >= 2 ? `${e.t > 0 ? L("weak evidence of outperformance", "a weak sign: better than the market") : L("weak evidence of underperformance", "a weak sign: worse than the market")} ${tee(e.t)}`
        : `${L("no clear difference", "can't tell it from luck")} ${tee(e.t)}`;
    return `<tr><td><b>${label}</b></td>${n}${num(e.net)}${num(e.extra)}<td class="num">${pct(e.beat, 0, false)}</td><td class="sb-say">${sure}</td></tr>`;
  }

  function table(m, x, h, b, lists) {
    const s = (x.state || {})[h] || {}, title = `<h4>${L(...NAME[m])}: ${L(...(HOLD[h] || [h, h]))}</h4>`;
    const lost = s.lost ? L(`; ${count(s.lost)} can't be followed because the security left the site's list`, `; ${count(s.lost)} can't be followed, because the name is no longer on this site`) : "";
    const still = `<p class="small muted">${L(`${count(s.running)} cases still running`, `${count(s.running)} are still running`)}${lost}.</p>`;
    if (!Object.values(x.labels[h]).some((e) => e.n)) return `${title}<p class="small muted">${L(`No finished case yet; ${count(s.running)} running`, `None has finished yet. ${count(s.running)} are running`)}${lost}.</p>`;
    const th = (a, c, cl = "num") => `<th class="${cl}">${L(a, c)}</th>`;
    return `${title}
      <div style="overflow:auto"><table class="small"><thead><tr>${th("Label", "Label", "")}${th("Finished cases", "Finished cases")}${lists ? th("Monthly lists", "Monthly lists") : th("Days", "Different days")}${th("Mean return, net", "Average after costs")}${th("Against the market", "Against the market")}${th("Ahead of the market", "Beat the market")}${th("Verdict", "What it says", "")}</tr></thead>
      <tbody>${Object.entries(x.labels[h]).map(([k, e]) => row(k, e, b, lists)).join("")}</tbody></table></div>
      ${still}`;
  }

  function card(b) {
    const title = `<h2 id="scoreboard">${L("Live scoreboard: results of each label", "What really happened after each label")}</h2>`;
    if (!b || !b.quick || !b.year) return `<div class="card">${title}<p class="muted">${L("Available after the next full update.", "It appears after the next full update.")}</p></div>`;
    const day = (k) => { const d = ["US", "HK"].map((m) => (b[k][m] || {}).since).filter(Boolean).sort()[0]; return d ? L.date(d, { year: 1 }) : "–"; };
    const any = (k) => ["US", "HK"].some((m) => b[k][m] && Object.values(b[k][m].labels).some((t) => Object.values(t).some((e) => e.n >= (b.min_cases || 20))));
    const part = (k, lists) => ["US", "HK"].filter((m) => b[k][m]).map((m) => Object.keys(b[k][m].labels).sort((p, q) => p - q)
      .filter((h, i) => !i || Object.values(b[k][m].labels[h]).some((e) => e.n)).map((h) => table(m, b[k][m], h, b, lists)).join("")).join("");
    return `<div class="card">${title}
      ${L.p(`Only the labels saved by each day's full update count, with the rules of that day; none is recalculated. One case: bought at the close of the trading day after the label, sold at the close after the holding time, dividends included, minus one round trip of trading costs. The market is the index fund (${FUND.US}, ${FUND.HK}) between the same two closes. Under ${b.min_cases} finished cases no result is shown; under ${b.min_days} different days a result is marked early, because names move together and one good or bad week moves them all.`,
        `This shows how the labels did in real life. Each evening's labels are saved, and we never change them later, not even when we improve the rules. Then we pretend to buy at the next day's closing price, sell after the holding time, count the dividends and take off the trading costs. The market means simply buying the index fund (${FUND.US} or ${FUND.HK}) on the same days. With fewer than ${b.min_cases} finished cases we show no result. With fewer than ${b.min_days} different days we say "too early", because one good or bad week moves nearly all stocks together.`)}
      <h3>${L(`Quick-trade label (saved since ${day("quick")})`, `Quick trade: Buy, Watch or Avoid (saved since ${day("quick")})`)}</h3>
      ${any("quick") ? "" : L.p("The first cases finish 6 trading days after the first saved label.", "The first ones finish 6 trading days after the first saved label.", "small")}${L.p("Buy is a rare label: a type of set-up must have earned it in the tests on past prices. Its rows therefore fill slowly.", "Buy is a rare label, because a kind of trade must first have earned it in the tests on past prices. So its row fills slowly.", "small")}${part("quick", false)}
      <h3>${L(`1-year rating (saved since ${day("year")})`, `Rating for a year (saved since ${day("year")})`)}</h3>
      ${L.p("The first list of each month is followed. The 1- and 3-month results are interim: the rating is made for 12 months.", "We follow the first list of every month. The results after 1 and 3 months are only a first look, because this rating is made for a whole year.", "small")}${part("year", true)}</div>`;
  }

  window.SCOREBOARD = { card, stateOf };
})();
