/* "Learn the math": step-by-step lessons covering every equation the site uses. Each lesson states the question,
   explains the formula symbol by symbol, works it through with the real numbers of the stock or fund the reader picks,
   offers a calculator, names who uses the method (banks, regulators, funds), lists common mistakes and ends with a
   check-yourself question. The last two put everything together: a case study in the steps of an investment-bank analyst, and how signals become scores. */
(function () {
  "use strict";
  const L = window.L;      // both wordings of every text (site/lang.js): L(professional, plain); formulas and numbers are the same in both
  const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const isNum = (x) => typeof x === "number" && isFinite(x);
  const pct = (x, d = 1, sign = false) => window.METRICS.pct(x, d, sign);      // the site's one rule for percentages (site/metrics.js)
  const num = (x, d = 2) => isNum(x) ? x.toLocaleString(undefined, { minimumFractionDigits: d, maximumFractionDigits: d }) : "–";
  const money = (x, c, d) => {
    if (!isNum(x)) return "–";
    const dd = d === undefined ? (Math.abs(x) < 100 ? 2 : 0) : d;
    return (x < 0 ? "-" : "") + (c ? c + " " : "") + Math.abs(x).toLocaleString(undefined, { minimumFractionDigits: dd, maximumFractionDigits: dd });
  };
  const big = (x, c) => {
    if (!isNum(x)) return "–";
    const a = Math.abs(x), u = a >= 1e12 ? [1e12, " trillion"] : a >= 1e9 ? [1e9, " billion"] : a >= 1e6 ? [1e6, " million"] : [1, ""];
    return (x < 0 ? "-" : "") + (c ? c + " " : "") + (a / u[0]).toFixed(u[1] ? 2 : 0) + u[1];
  };
  const years = (x) => !isNum(x) || x <= 0 ? "–" : x >= 1e6 ? "more than a million years" : x >= 100 ? `${num(x, 0)} years` : x >= 1 ? `${num(x, 1)} years` : `${num(x * 12, 1)} months`;
  const EQ = (r, n) => (r.equations || {})[String(n)] || {};
  const D = (r, n) => EQ(r, n).detail || {};
  const V = (r, n) => EQ(r, n).value;
  const kind = (r) => r.is_etf ? "fund" : "stock";
  // a note the engine wrote about a method, as [professional, plain]
  const noteOf = (r, n, alt) => { const x = EQ(r, n).note; return x ? (window.WORDS ? window.WORDS.tr(x).map(esc) : [esc(x), esc(x)]) : alt || ["not available", "we don't have it"]; };

  // ------------------------------------------------------------------ math helpers
  // standard normal CDF (Abramowitz & Stegun 26.2.17)
  function Phi(x) {
    const t = 1 / (1 + 0.2316419 * Math.abs(x)), d = 0.3989423 * Math.exp(-x * x / 2);
    const p = d * t * (0.3193815 + t * (-0.3565638 + t * (1.781478 + t * (-1.821256 + t * 1.330274))));
    return x > 0 ? 1 - p : p;
  }
  // inverse normal CDF (Acklam)
  function PhiInv(p) {
    if (p <= 0) return -Infinity;
    if (p >= 1) return Infinity;
    const a = [-39.69683028665376, 220.9460984245205, -275.9285104469687, 138.357751867269, -30.66479806614716, 2.506628277459239];
    const b = [-54.47609879822406, 161.5858368580409, -155.6989798598866, 66.80131188771972, -13.28068155288572];
    const c = [-0.007784894002430293, -0.3223964580411365, -2.400758277161838, -2.549732539343734, 4.374664141464968, 2.938163982698783];
    const d = [0.007784695709041462, 0.3224671290700398, 2.445134137142996, 3.754408661907416];
    const tail = (q) => (((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1);
    if (p < 0.02425) return tail(Math.sqrt(-2 * Math.log(p)));
    if (p > 1 - 0.02425) return -tail(Math.sqrt(-2 * Math.log(1 - p)));
    const q = p - 0.5, r = q * q;
    return (((((a[0] * r + a[1]) * r + a[2]) * r + a[3]) * r + a[4]) * r + a[5]) * q / (((((b[0] * r + b[1]) * r + b[2]) * r + b[3]) * r + b[4]) * r + 1);
  }
  // Student-t CDF through the regularized incomplete beta function (Numerical Recipes)
  function lgamma(x) {
    const g = [0.99999999999980993, 676.5203681218851, -1259.1392167224028, 771.32342877765313, -176.61502916214059, 12.507343278686905, -0.13857109526572012, 9.9843695780195716e-6, 1.5056327351493116e-7];
    if (x < 0.5) return Math.log(Math.PI / Math.sin(Math.PI * x)) - lgamma(1 - x);
    x -= 1;
    let a = g[0];
    const t = x + 7.5;
    for (let i = 1; i < 9; i++) a += g[i] / (x + i);
    return 0.5 * Math.log(2 * Math.PI) + (x + 0.5) * Math.log(t) - t + Math.log(a);
  }
  function betacf(a, b, x) {
    const TINY = 1e-300;
    let c = 1, d = 1 - (a + b) * x / (a + 1);
    if (Math.abs(d) < TINY) d = TINY;
    d = 1 / d;
    let h = d;
    for (let m = 1; m <= 300; m++) {
      const m2 = 2 * m;
      let aa = m * (b - m) * x / ((a - 1 + m2) * (a + m2));
      d = 1 + aa * d; if (Math.abs(d) < TINY) d = TINY;
      c = 1 + aa / c; if (Math.abs(c) < TINY) c = TINY;
      d = 1 / d; h *= d * c;
      aa = -(a + m) * (a + b + m) * x / ((a + m2) * (a + 1 + m2));
      d = 1 + aa * d; if (Math.abs(d) < TINY) d = TINY;
      c = 1 + aa / c; if (Math.abs(c) < TINY) c = TINY;
      d = 1 / d;
      const del = d * c;
      h *= del;
      if (Math.abs(del - 1) < 3e-14) break;
    }
    return h;
  }
  function ibeta(a, b, x) {
    if (x <= 0) return 0;
    if (x >= 1) return 1;
    const bt = Math.exp(lgamma(a + b) - lgamma(a) - lgamma(b) + a * Math.log(x) + b * Math.log(1 - x));
    return x < (a + 1) / (a + b + 2) ? bt * betacf(a, b, x) / a : 1 - bt * betacf(b, a, 1 - x) / b;
  }
  function tCdf(t, nu) {
    const p = 0.5 * ibeta(nu / 2, 0.5, nu / (nu + t * t));
    return t > 0 ? 1 - p : p;
  }
  // Black-Scholes-Merton (T in years)
  function bsm(S, K, T, r, sig) {
    const sq = sig * Math.sqrt(T), d1 = (Math.log(S / K) + (r + sig * sig / 2) * T) / sq, d2 = d1 - sq;
    return { call: S * Phi(d1) - K * Math.exp(-r * T) * Phi(d2), put: K * Math.exp(-r * T) * Phi(-d2) - S * Phi(-d1), d1, d2 };
  }

  // ------------------------------------------------------------------ building blocks
  // texts are given as [professional, plain]; a plain string is the same in both (numbers, tables)
  const two = (x) => (Array.isArray(x) ? L(x[0], x[1]) : x);
  const steps = (items) => `<ol class="worked">${items.filter(Boolean).map((x) => `<li>${two(x)}</li>`).join("")}</ol>`;
  // several formulas in one string are separated by 3+ spaces; each gets its own line. Legend: [symbol, professional, plain]
  const formula = (f, legend) => `<div class="formula mono">${f.split(/\s{3,}/).map((x) => `<div>${x}</div>`).join("")}</div>${legend ? `<ul class="symbols small">${legend.map(([sym, pro, plain]) => `<li><span class="mono">${sym}</span> = ${L(pro, plain)}</li>`).join("")}</ul>` : ""}`;
  const question = (pro, plain) => `<p><b>The question:</b> ${L(pro, plain)}</p>`;
  const example = (r) => { const day = window.SIMPLE && r.price_date ? window.SIMPLE.longDay(r.price_date) : ""; return `<p class="small"><b>${L(`Worked example: ${esc(r.symbol)}`, `Worked example with ${esc(r.symbol)}'s own numbers`)}</b>${day ? ` <span class="muted">(${L(`prices: last close, ${day}`, `prices: the last closing price, ${day}`)})</span>` : ""}</p>`; };
  const who = (pro, plain) => `<p class="small used-by"><b>🏦 ${L("Used by:", "Who uses it:")}</b> ${L(pro, plain)}</p>`;
  const mistakes = (xs) => `<p class="small"><b>${L("Common errors:", "Common mistakes:")}</b></p><ul class="small">${xs.map((x) => `<li>${two(x)}</li>`).join("")}</ul>`;
  const quiz = (q, a) => `<details class="quiz small"><summary><b>${L("Test question:", "Check yourself:")}</b> ${two(q)}</summary><p>${two(a)}</p></details>`;
  const missing = (pro, plain) => `<p class="small flag">${L(`${pro} unavailable for this security. Select another one above to see this step with actual figures.`, `We don't have ${plain} for this one. Pick another stock or fund above to see this step with real numbers.`)}</p>`;
  const calc = (id, title, inputs) => `<div class="calc" data-calc="${id}"><b>${L("Calculator:", "Try it yourself:")} ${two(title)}</b><div class="controls">
    ${inputs.map(([k, label, v, step, from]) => `<label>${two(label)}${from ? ` <span class="muted">(${two(from)})</span>` : ""}<input type="number" data-k="${k}" value="${v}" step="${step || "any"}"></label>`).join("")}</div><div class="calc-out small"></div></div>`;
  const CALCS = {};

  // ------------------------------------------------------------------ one number, one meaning
  // Numbers that several lessons show: return on equity, betas, volatilities, the trading cost, growth, expected and required returns. Each is
  // defined here once: its value, its decimals and the words that say what it covers. Q(r) writes them: p and n = the number with its words (Pro,
  // Plain), x = the number alone, where the same step already says the words. tests/test_lessons.py checks that no lesson shows one without them.
  const hz = (r, k) => ((r.short_term || {}).horizons || {})[k] || {}, sigma = (r) => ((r.forecast || {}).volatility || {}).sigma_1y, YEAR = Math.sqrt(252);
  const garch = (r) => (isNum(D(r, 21).alpha) ? D(r, 21) : D(r, 20)), finYears = (r) => (r.financials || {}).years || [];
  // a profit with a negative return, or a loss with a positive one, means that shareholders' equity is below zero: then the ratio says nothing
  const lastRoe = (r) => { const y = finYears(r).slice(-1)[0] || {}; return { roe: isNum(y.roe) ? y.roe : null, below: isNum(y.roe) && isNum(y.net_income) && y.roe * y.net_income < 0 }; };
  const roeAvg = (r) => (isNum(D(r, 9).roe_avg_equity) ? D(r, 9).roe_avg_equity : lastRoe(r).below ? null : lastRoe(r).roe);
  // only one year-end on file: the "average" is then the year-end figure
  const oneEnd = (r) => (isNum(D(r, 9).dupont_roe) ? Math.abs(D(r, 9).dupont_roe - roeAvg(r)) < 1e-9 : finYears(r).length < 2);
  const SCOPE = {
    "roe.avg": [roeAvg, 1, (r) => (oneEnd(r) ? ["last full year, year-end equity, because the earlier year is missing", "last full year, on the year-end figure, because the earlier year is missing"] : ["last full year, average equity of the last two year-ends", "last full year, on the average of the last two year-ends"])],
    "roe.peer": [(r) => V(r, 37), 1, ["comparable companies, long run", "similar companies, in the long run"]],
    "beta.capm": [(r) => D(r, 16).beta_used, 2, (r) => (r.is_etf ? ["2 years of daily returns", "2 years of daily moves"] : ["2 years of daily returns, adjusted toward 1", "2 years of daily moves, pulled toward 1"])],
    "beta.raw": [(r) => V(r, 15), 2, (r) => (r.is_etf ? ["2 years of daily returns", "2 years of daily moves"] : ["2 years of daily returns, not adjusted", "2 years of daily moves, as measured"])],
    "beta.now": [(r) => V(r, 23), 2, ["today's estimate, updated daily over 3 years", "today's estimate, updated every day over 3 years"]],
    "beta.ago": [(r) => D(r, 23).beta_1y_ago, 2, ["the same estimate a year ago", "the same estimate a year ago"]],
    "beta.six": [(r) => (D(r, 17).loadings || {}).MKT, 2, (r) => (/monthly/.test(EQ(r, 17).note || "") ? ["5 years of monthly returns, beside five style factors", "5 years of monthly moves, with five styles counted apart"] : ["3 years of daily returns, beside five style factors", "3 years of daily moves, with five styles counted apart"])],
    "beta.vix": [(r) => window.METRICS.optionVol(r).beta, 2, ["last year of daily returns", "the last year of daily moves"]],
    "vol.past": [(r) => D(r, 1).vol_annual, 1, ["last year, closing prices, annualized", "last year, from closing prices, per year"]],
    "vol.hl1": [(r) => V(r, 47), 1, ["last year, daily highs and lows, annualized", "last year, from daily highs and lows, per year"]],
    "vol.hl3": [(r) => D(r, 47).last_3_months, 1, ["last 3 months, daily highs and lows, annualized", "last 3 months, from daily highs and lows, per year"]],
    "vol.ewma": [(r) => V(r, 22), 1, ["now, recent days weighted most, annualized", "now, the latest days count most, per year"]],
    "vol.garch": [(r) => garch(r).current_vol, 1, ["now, by GARCH, annualized", "now, by GARCH, per year"]],
    "vol.long": [(r) => garch(r).long_run_vol, 1, ["long-run level, by GARCH, annualized", "its normal level, by GARCH, per year"]],
    "vol.har": [(r) => V(r, 48), 1, ["next year, by HAR alone", "next year, by HAR alone"]],
    "vol.day": [(r) => hz(r, "1").sigma, 2, ["one-day forecast for the next trading day", "our guess for the next trading day"]],
    "vol.dayyear": [(r) => (isNum(hz(r, "1").sigma) ? hz(r, "1").sigma * YEAR : null), 1, ["a year, if every day were like the next one", "a year, if every day were like tomorrow"]],
    "vol.month": [(r) => hz(r, "21").sigma, 1, ["forecast for one month", "our guess for one month"]],
    "vol.year": [sigma, 1, ["forecast for the next year", "our guess for the next year"]],
    "vol.option": [(r) => window.METRICS.optionVol(r).value, 1, (r) => (window.METRICS.optionVol(r).kind === "vix" ? ["VIX-based proxy, annualized", "estimate from the VIX, per year"] : ["from its option prices, annualized", "from its option prices, per year"])],
    "vol.vixown": [(r) => window.METRICS.optionVol(r).own, 1, ["its non-market part, last year of daily returns", "the part of its own, last year of daily moves"]],
    "vol.own": [(r) => V(r, 36), 1, ["the part no style explains, annualized", "the part that is its own, per year"]],
    "cost.trip": [(r) => V(r, 63), 3, (r) => (r.market === "HK" ? ["one purchase and sale: spread, fees and a typical commission", "buying and selling once: price gap, fees and a usual commission"] : ["one purchase and sale: spread and fees, no commission", "buying and selling once: price gap and fees, no commission"])],
    "growth.kept": [(r) => V(r, 9), 1, ["a year, from retained earnings alone", "a year, only from the profit it keeps"]],
    "growth.start": [(r) => (r.dcf_steps || {}).growth_start, 1, ["first year of the DCF", "first year of this sum"]],
    "growth.end": [(r) => (r.dcf_steps || {}).growth_terminal, 1, ["long-run growth", "long-run growth"]],
    "growth.dividend": [(r) => D(r, 7).growth, 1, ["dividend growth a year, in perpetuity", "growth of the dividend a year, forever"]],
    "growth.sales": [(r) => V(r, 76), 1, ["latest report, against the same period a year earlier", "latest report, against the same months a year earlier"], true],
    "growth.years": [(r) => (r.financials || {}).revenue_cagr, 1, (r) => [`average a year over ${finYears(r).length - 1} years`, `average a year over ${finYears(r).length - 1} years`], true],
    "return.past": [(r) => (isNum(V(r, 1)) ? Math.expm1(V(r, 1)) : null), 1, ["last year, price change", "last year, change of the price"], true],
    "return.year": [(r) => (r.forecast || {}).expected_total_return, 1, ["mean for the next year, dividends included", "average for the next year, dividends included"], true],
    "return.excess": [(r) => (r.sizing_inputs || {}).mu_excess, 2, ["next year, above cash, after costs", "next year, above cash, after costs"]],
    "return.day": [(r) => hz(r, "1").expected_gross, 3, ["next trading day, before costs", "next trading day, before costs"]],
    "return.month": [(r) => hz(r, "21").expected_gross, 2, ["next month, before costs", "next month, before costs"]],
    "return.monthnet": [(r) => hz(r, "21").expected_net, 2, ["next month, after costs", "next month, after costs"], true],
    "rate.equity": [(r) => V(r, 16), 2, ["a year, required by shareholders, CAPM", "a year, what shareholders need, CAPM"]],
    "rate.wacc": [(r) => (r.dcf_steps || {}).wacc, 2, ["a year, shareholders and lenders together, WACC", "a year, shareholders and lenders together, WACC"]],
    "rate.price": [(r) => V(r, 39), 2, ["a year, implied by today's price", "a year, hidden in today's price"]],
  };
  const Q = (r) => {
    const words = (k, i) => { const w = SCOPE[k][2]; return (typeof w === "function" ? w(r) : w)[i]; };
    const x = (k) => { const [v, d, , sign] = SCOPE[k], y = v(r); return `<span data-q="${k}">${!isNum(y) ? "not known" : k.startsWith("beta.") ? num(y, 2) : pct(y, d, !!sign)}</span>`; };
    return { x, p: (k) => `<b>${x(k)}</b> (${words(k, 0)})`, n: (k) => `<b>${x(k)}</b> (${words(k, 1)})`, words, from: (k) => [words(k, 0), words(k, 1)] };
  };

  // the one-day forecast beside the one-year figure, and why they differ: [Pro, Plain], or "" without both
  function dayAndYear(r) {
    const q = Q(r), d = SCOPE["vol.dayyear"][0](r), y = sigma(r);
    if (!isNum(d) || !isNum(y) || !y) return "";
    const why = d < 0.95 * y ? ["the one-year figure is higher because calm periods end", "the figure for the year is higher, because calm times end"]
      : d > 1.05 * y ? ["the one-year figure is lower because turbulent periods fade", "the figure for the year is lower, because stormy times calm down"] : ["the two are close: its volatility is near its usual level now", "the two are close: it swings about as much as usual now"];
    return [`One day against one year: ${q.p("vol.dayyear")}; ${q.p("vol.year")}. ${why[0][0].toUpperCase()}${why[0].slice(1)}.`, `One day and one year side by side: ${q.n("vol.dayyear")}; ${q.n("vol.year")}. ${why[1][0].toUpperCase()}${why[1].slice(1)}.`];
  }

  // DuPont with averages of the last two year-ends, so that the three parts multiply to the return on equity used everywhere else. From the
  // published figures, per 1 of sales: average equity = profit ÷ ROE, assets at a year-end = profit ÷ return on assets
  function dupont(r) {
    const d = D(r, 9), ys = finYears(r), y = ys[ys.length - 1] || {}, p = ys[ys.length - 2] || {}, m = d.dupont_net_margin, roe = d.roe_avg_equity;
    if (!isNum(d.dupont_roe) || !isNum(roe) || !roe || !isNum(m) || !m || !d.dupont_asset_turnover) return null;
    const last = 1 / d.dupont_asset_turnover, first = isNum(p.net_income) && p.roa ? p.net_income / p.roa / y.revenue : null;
    const both = !oneEnd(r) && isNum(first) && first > 0, assets = both ? (last + first) / 2 : last;
    return { margin: m, turnover: 1 / assets, multiplier: assets * roe / m, roe, assets: both, equity: !oneEnd(r) };
  }

  // the four betas side by side; here: the one of this lesson. It is open in the CAPM lesson and folded in the other three
  function betaTable(r, here) {
    const q = Q(r), none = ["not known", "not known"];
    const rows = [["capm", "beta.capm", r.is_etf ? ["Beta (CAPM)", "The beta for the fair return (CAPM)"] : ["Adjusted beta (CAPM)", "The beta for the fair return (CAPM)"], ["required return, and with it the valuation and the start of the 1-year forecast; risk points of the 1-year score", "the fair return, and with it our value and the start of the 1-year forecast; also the risk points of the 1-year score"]],
      ["regimes", "beta.now", ["Time-varying beta (Kalman filter)", "The beta of today (Kalman filter)"], ["information only: shows how the link to the market is changing", "only to show how its link to the market is changing"]],
      ["factors", "beta.six", ["Market loading of the six-factor model", "The beta beside five styles"], ["split of its risk (Eq 86) and the factor-model return (Eq 17)", "how much of its risk you can spread away (Eq 86), and a second opinion on the fair return (Eq 17)"]],
      ["options", "beta.vix", ["Beta in the VIX-based proxy", "The beta in the estimate from the VIX"], ["short-term volatility forecast", "our guess of its swings over the next days"]]];
    const body = rows.map(([id, k, name, use]) => { const known = isNum(SCOPE[k][0](r)), off = k === "beta.vix" && r.market === "HK" ? ["not used in Hong Kong", "not used in Hong Kong"] : none;
      return `<tr${id === here ? ' class="on"' : ""}><td>${id === here ? "<b>" : ""}${L(...name)}${id === here ? "</b>" : ` (${lref(id)})`}</td><td>${known ? L(q.words(k, 0), q.words(k, 1)) : "–"}</td><td class="num">${known ? `<b>${q.x(k)}</b>` : L(...off)}</td><td>${L(...use)}</td></tr>`; }).join("");
    return `<details class="betas"${here === "capm" ? " open" : ""}><summary class="small"><b>The four betas of this ${kind(r)}</b></summary>
      ${L.p("Beta depends on the days used and on what else is in the model, so four methods give four values. None is wrong; each is used for one purpose.", "Beta depends on which days you look at and how you measure. So four methods give four numbers. None is wrong; each has its own job.", "small")}
      <div style="overflow:auto"><table class="small"><thead><tr><th>Beta</th><th>${L("Data window", "Which days")}</th><th class="num">Value</th><th>${L("Used for", "What we use it for")}</th></tr></thead><tbody>${body}</tbody></table></div></details>`;
  }
  // what each box of a calculator accepts; anything else stays in the box with a message, and the result keeps the last good number
  const UP = (max) => ({ above: 0, max }), IN = (min, max) => ({ min, max }), ANY = IN(-1e12, 1e12);
  const LIM = {
    compound: { a: UP(1e12), r: IN(-99, 1000), n: IN(0, 200), l: IN(0, 99) }, vol: { v: UP(1000), a: UP(1e12) }, ewma: { s: UP(100), m: IN(-99, 1000) }, tails: { k: UP(8), nu: IN(2.1, 200) }, var: { s: UP(100), a: UP(1e12), d: IN(1, 250) },
    regime: { pc: IN(0, 99.9), ps: IN(0, 99.9) }, capm: { rf: IN(-5, 50), b: IN(-10, 10), e: IN(-20, 50) }, dcfsens: { dw: IN(-20, 50), dg: IN(-20, 20) }, comps: { e: UP(1e6), pe: UP(1000), p: UP(1e7) }, gordon: { d: UP(1e6), r: UP(100), g: IN(-50, 99) },
    accruals: { ni: ANY, cfo: ANY, ta: UP(1e12) }, tsmom: { r: IN(-100, 10000), c: IN(-5, 50), s: UP(1000) }, bsm: { S: UP(1e7), K: UP(1e7), days: IN(1, 3650), sig: UP(500), r: IN(-5, 50) }, law: { ic: IN(-1, 1), b: IN(0, 1e6) },
    bl: { p: IN(-100, 1000), sp: UP(1000), v: IN(-100, 1000), sv: UP(1000) }, mc: { mu: IN(-99, 1000), sig: UP(400), s0: UP(1e7) }, kelly: { m: IN(-100, 1000), s: UP(1000), f: IN(0, 100) }, div: { s: UP(1000), rho: IN(0, 1), n: IN(1, 10000) },
    rc: { w: IN(0, 100), s1: UP(1000), s2: UP(1000), rho: IN(-1, 1) }, cost: { c: IN(0, 100), n: IN(0, 10000), g: IN(-100, 1000) }, lev: { L: IN(1, 20), m: IN(1, 95), R: IN(-100, 1000), b: IN(0, 100) },
    kupiec: { n: IN(1, 1e6), x: IN(0, 1e6), p: IN(0.01, 50) }, dsr: { sr: IN(-10, 10), y: IN(0.5, 100), n: IN(1, 1e6) },
  };

  // ------------------------------------------------------------------ lessons
  const PARTS = [["Foundations", "The basics"], ["Risk, the way banks measure it", "Risk, the way banks measure it"], ["Value, the way investment banks value companies", "What a company is worth, the way big banks work it out"],
    ["Expected return and signals, the way quant funds work", "What you can expect to earn, the way computer-driven funds work it out"], ["From forecast to portfolio", "From a forecast to what you should hold"], ["Testing honestly", "Testing honestly"], ["Putting it all together", "Putting it all together"]];
  const LESSONS = [];
  const titleOf = (l, r) => (l.titleFor && r ? l.titleFor(r) : l.title);      // the title of one lesson depends on what data the stock has
  // cross-reference to another lesson (opened and scrolled to without reloading the page)
  const lref = (id, text) => {
    const i = LESSONS.findIndex((l) => l.id === id);
    return i < 0 ? text || "" : `<a href="#" class="lref" data-l="${id}">${text || "lesson " + (i + 1)}</a>`;
  };

  // ============================== Part 1: foundations
  LESSONS.push({ id: "returns", part: 0, eqs: [1], title: ["Returns and compounding", "Gains, losses and how money grows"], body(r) {
    const c = r.currency, v = V(r, 1), p = r.price, p0 = isNum(v) ? p / Math.exp(v) : null;
    const up5 = isNum(v) ? `${money(1000, c, 0)} × (1 ${Math.expm1(v) >= 0 ? "+" : "−"} ${num(Math.abs(Math.expm1(v)), 4)})⁵ = <b>${money(1000 * Math.exp(5 * v), c, 0)}</b>` : "";
    return `${question("how are gains and losses measured, and how do returns compound over multiple years?", "how do we measure a gain or a loss, and how does money grow over many years?")}
      ${formula("simple return  R = P₁ / P₀ − 1          log return  r = ln(P₁ / P₀)          growth  Pₙ = P₀ × (1 + R)ⁿ",
        [["P₀", "initial price", "the price at the start"], ["P₁", "price at the end of the period", "the price later"], ["ln", "natural logarithm", "the natural logarithm: a button on a calculator that turns multiplying into adding"], ["n", "number of years", "the number of years"]])}
      ${L.p("<b>Log returns</b> are preferred in professional work because they are additive over time: the 1-year log return is the sum of the 252 daily log returns. Simple returns are not additive (+10% followed by −10% is not 0% but −1%).", "Professionals use <b>log returns</b> because you can simply add them up: the log return of a year is the sum of the log returns of its 252 trading days. Ordinary percentages don't add up: +10% and then −10% is not 0%, it is −1%. Example: 100 goes up 10% to 110, then down 10% to 99.", "small")}
      ${example(r)}
      ${isNum(v) ? steps([
        [`Current price: P₁ = ${money(p, c)}.`, `Today's price: P₁ = ${money(p, c)}.`],
        [`Its 1-year log return (Eq 1) is r = ${num(v, 4)}.`, `Its log return over the last year (Eq 1) was r = ${num(v, 4)}.`],
        [`The price one year ago was therefore P₀ = P₁ / eʳ = ${money(p, c)} / e^${num(v, 4)} = <b>${money(p0, c)}</b>.`, `So a year ago the price was P₀ = P₁ / eʳ = ${money(p, c)} / e^${num(v, 4)} = <b>${money(p0, c)}</b>. (eʳ is a calculator button too: it undoes ln.)`],
        [`The simple return is R = eʳ − 1 = e^${num(v, 4)} − 1 = ${Q(r).p("return.past")}.`, `As an ordinary percentage: R = eʳ − 1 = e^${num(v, 4)} − 1 = ${Q(r).n("return.past")}.`],
        [`Compounded at that rate for 5 years: ${up5}. (A strong assumption: one year's return says little about the next.)`, `If money kept growing at that pace for 5 years: ${up5}. (That is a big "if": one year says little about the next.)`],
      ]) : missing("The 1-year return is", "the 1-year return")}
      ${L.p("<b>Asymmetry of losses:</b> after a loss of L, the gain required to break even is L / (1 − L): −20% requires +25%, −50% requires +100%, −80% requires +400%. This is why risk control takes priority.", "<b>The cruel math of losses:</b> after a fall you need a bigger rise to get back. The sum is: loss L / (1 − L). After −20% you need +25%, after −50% you need +100%, after −80% you need +400%. Example: 100 falls by half to 50; to get back to 100, it must double. That is why avoiding big losses comes first.", "small")}
      ${calc("compound", ["compound growth", "how money grows"], [["a", "Amount", 1000, 100], ["r", ["Annual return (%)", "Return per year (%)"], 7, 0.5], ["n", "Years", 10, 1], ["l", ["Loss (%)", "A loss of (%)"], 30, 5]])}
      ${who("every bank and fund measures returns this way; compounding is the first chapter of the CFA curriculum.", "every bank and fund measures gains this way. Growth on top of growth (compounding) is the first chapter of the course for the CFA, a hard exam for finance professionals.")}
      ${mistakes([["Adding percentage returns: +50% followed by −50% leaves 75% of the initial capital, not 100%.", "Adding percentages: after +50% and then −50% you have 75% of your money left, not 100%."], ["Comparing a 3-year return with a 1-year return without annualizing both.", "Comparing a 3-year gain with a 1-year gain without turning both into \"per year\" first."]])}
      ${quiz(["a stock declines 40%. What gain is required to break even?", "a stock falls 40%. How much must it rise to get back to where it started?"], ["0.40 / (1 − 0.40) = 0.667, i.e. +66.7%.", "0.40 / (1 − 0.40) = 0.667, so +66.7%. Example: 100 falls to 60; it must gain 40, and 40 is 66.7% of 60."])}`;
  } });
  CALCS.compound = (v) => {
    const fv = v.a * Math.pow(1 + v.r / 100, v.n), need = v.l / (100 - v.l);
    return L(`${money(v.a, "", 0)} compounded at ${v.r}% a year for ${v.n} years grows to <b>${money(fv, "", 0)}</b> (×${num(fv / v.a, 2)}). A ${v.l}% loss requires a <b>${pct(need, 1)}</b> gain to break even.`,
      `${money(v.a, "", 0)} growing ${v.r}% a year for ${v.n} years becomes <b>${money(fv, "", 0)}</b> (×${num(fv / v.a, 2)}). After a ${v.l}% loss you need a <b>${pct(need, 1)}</b> gain to get back.`);
  };

  LESSONS.push({ id: "volatility", part: 0, eqs: [1, 47], title: ["Volatility: the magnitude of price moves", "Volatility: how bumpy is the ride?"], body(r) {
    const c = r.currency, vol = D(r, 1).vol_annual, day = isNum(vol) ? vol / Math.sqrt(252) : null, yz = V(r, 47), yz3 = D(r, 47).last_3_months;
    const late = isNum(yz3) && yz3 > yz * 1.15 ? [", indicating higher recent volatility", ", so it has been bumpier lately"] : isNum(yz3) && yz3 < yz * 0.85 ? [", indicating lower recent volatility", ", so it has been calmer lately"] : ["", ""];
    return `${question("what is the typical magnitude of the security's price moves?", "how much does the price usually move?")}
      ${formula("σ_daily = standard deviation of daily log returns          σ_year = σ_daily × √252",
        [["σ (sigma)", "volatility: the standard deviation of returns, i.e. the typical size of a move in either direction", "volatility: the usual size of a move, up or down"], ["252", "trading days in a year", "the number of trading days in a year"], ["√", "square root: variances are additive over time, so volatility scales with the square root of time", "square root, a calculator button: ups and downs partly cancel out, so swings grow with the square root of time, not with time itself. Example: over 4 days the usual move is about 2 times a one-day move, not 4 times"]])}
      ${L.p(`<b>Normal-distribution rule of thumb:</b> about 2 days in 3 move less than one σ, 19 in 20 less than 2σ. Actual markets show more extreme days than the normal distribution (fat tails), covered in ${lref("tails")}.`, `<b>Rule of thumb:</b> on about 2 days in 3 the price moves less than one σ, and on 19 days in 20 less than 2σ. The rule comes from the bell curve: most days are ordinary, very few are extreme. Real markets have more extreme days than that (called fat tails); ${lref("tails")} is about them.`, "small")}
      ${example(r)}
      ${isNum(vol) ? steps([
        [`Standard deviation of its last 252 daily returns, times √252 (Eq 1): σ_year = ${Q(r).p("vol.past")}.`, `From its daily moves of the last 252 trading days (Eq 1): σ_year = ${Q(r).n("vol.past")}.`],
        [`Daily, on that last-year basis: σ_daily = ${Q(r).p("vol.past")} / √252 = ${Q(r).x("vol.past")} / 15.87 = <b>${pct(day, 2)}</b>, equivalent to about ±${money(10000 * day, c, 0)} on a ${money(10000, c, 0)} position on a typical day.`, `For one day, going by last year: σ_daily = ${Q(r).n("vol.past")} / √252 = ${Q(r).x("vol.past")} / 15.87 = <b>${pct(day, 2)}</b>. If you hold ${money(10000, c, 0)} of it, that is about ±${money(10000 * day, c, 0)} on a usual day.`],
        [`Weekly (5 days): ${pct(day, 2)} × √5 = <b>${pct(day * Math.sqrt(5), 2)}</b>. Monthly (21 days): ${pct(day, 2)} × √21 = <b>${pct(day * Math.sqrt(21), 1)}</b>.`, `For a week (5 days): ${pct(day, 2)} × √5 = <b>${pct(day * Math.sqrt(5), 2)}</b>. For a month (21 days): ${pct(day, 2)} × √21 = <b>${pct(day * Math.sqrt(21), 1)}</b>.`],
        isNum(yz) ? [`A more efficient estimator uses each day's open, high, low and close rather than the close alone (Yang-Zhang, Eq 47); it needs about 7 times fewer days for the same precision. Result: ${Q(r).p("vol.hl1")} and ${Q(r).p("vol.hl3")}${late[0]}.`, `A sharper way looks at each day's first, highest, lowest and last price, not just the last one (it is called Yang-Zhang, Eq 47). It needs about 7 times fewer days to be just as exact. Result: ${Q(r).n("vol.hl1")} and ${Q(r).n("vol.hl3")}${late[1]}.`] : "",
      ]) : missing("Volatility is", "its volatility")}
      ${calc("vol", ["converting annualized volatility to shorter horizons", "from a yearly swing to a daily one"], [["v", ["Annualized volatility (%)", "Swing in a year (%)"], isNum(vol) ? Math.round(vol * 100) : 25, 1, isNum(vol) ? Q(r).from("vol.past") : null], ["a", "Amount", 10000, 1000]])}
      ${who("J.P. Morgan's RiskMetrics made daily volatility the basis of bank risk management in 1994; the √time rule is in every risk textbook; options traders use range-based estimators such as Yang-Zhang.", "in 1994 the bank J.P. Morgan made daily volatility the basis of how banks manage risk (its system is called RiskMetrics); the square-root-of-time rule is in every textbook about risk; options traders use methods such as Yang-Zhang.")}
      ${mistakes([["Interpreting 25% volatility as a 25% price move: it measures typical magnitude, not direction.", "Thinking 25% volatility means the price will move 25%: it is a usual size of swings, and it says nothing about up or down."], ["Multiplying daily volatility by 252 instead of √252.", "Multiplying the daily swing by 252 instead of by the square root, √252."]])}
      ${quiz(["daily volatility is 2%. What is the typical move over 4 weeks (20 trading days)?", "the usual move in a day is 2%. What is the usual move over 4 weeks (20 trading days)?"], ["2% × √20 ≈ 2% × 4.47 ≈ 8.9%.", "2% × √20 ≈ 2% × 4.47 ≈ 8.9%, not 2% × 20."])}`;
  } });
  CALCS.vol = (v) => {
    const d = v.v / 100 / Math.sqrt(252);
    return L(`Daily ±${pct(d, 2)} (±${money(v.a * d, "", 0)}), weekly ±${pct(d * Math.sqrt(5), 2)}, monthly ±${pct(d * Math.sqrt(21), 1)} (±${money(v.a * d * Math.sqrt(21), "", 0)}).`,
      `Usual day ±${pct(d, 2)} (±${money(v.a * d, "", 0)}), week ±${pct(d * Math.sqrt(5), 2)}, month ±${pct(d * Math.sqrt(21), 1)} (±${money(v.a * d * Math.sqrt(21), "", 0)}).`);
  };

  // ============================== Part 2: risk
  LESSONS.push({ id: "garch", part: 1, eqs: [20, 21, 22, 48, 78], title: ["Volatility forecasting: EWMA (J.P. Morgan RiskMetrics), GARCH and HAR", "How bumpy will tomorrow be? Three methods banks use (EWMA, GARCH and HAR)"], body(r) {
    const ew = V(r, 22), g = D(r, 21), g20 = D(r, 20), w = D(r, 78), har = V(r, 48);
    const dEw = isNum(ew) ? ew / Math.sqrt(252) : null, shock = 0.02;
    const newEw = isNum(dEw) ? Math.sqrt(0.94 * dEw * dEw + 0.06 * shock * shock) : null;
    const gg = isNum(g.alpha) ? g : g20;
    const pers = gg.persistence, half = isNum(pers) && pers < 1 ? Math.log(0.5) / Math.log(pers) : null;
    const NAMES = { gjr_t: ["GJR-GARCH", "GJR-GARCH"], garch_t: ["GARCH", "GARCH"], ewma: ["EWMA", "EWMA"], har: ["HAR", "HAR"], vix_beta: ["VIX × beta", "the market's fear index × beta"], implied: ["option-implied", "what the options market expects"] };
    const ws = Object.entries(w).filter(([k]) => k.startsWith("weight_")).sort((a, b) => b[1] - a[1]);
    const weights = (i) => esc(ws.map(([k, x]) => `${(NAMES[k.slice(7)] || [k.slice(7), k.slice(7)])[i]} ${pct(x, 0)}`).join(", "));
    return `${question("volatility clusters: calm weeks follow calm weeks, turbulent weeks follow turbulent ones. How is tomorrow's volatility forecast?", "swings come in waves: calm weeks follow calm weeks, stormy weeks follow stormy ones. How do we guess how much the price will swing tomorrow?")}
      ${formula("EWMA:  σ²ₜ = λ·σ²ₜ₋₁ + (1 − λ)·r²ₜ₋₁        GARCH:  σ²ₜ = ω + α·ε²ₜ₋₁ + β·σ²ₜ₋₁  (GJR adds γ·ε²ₜ₋₁ when ε < 0)        HAR:  RVₜ₊₁ = c + b_d·RV_day + b_w·RV_week + b_m·RV_month",
        [["σ²ₜ", "variance forecast for day t (volatility squared)", "our guess of the swings on day t, squared (called the variance)"], ["λ = 0.94", "RiskMetrics' weight on the previous day's forecast", "how much yesterday's guess counts in the RiskMetrics method; the rest of the weight goes to yesterday's real move"], ["r, ε", "previous day's return and its unexpected part", "yesterday's move, and the part of it that was a surprise"], ["ω, α, β, γ", "parameters estimated on up to 10 years of this security's prices", "numbers the computer finds by fitting the formula to up to 10 years of this one's prices"], ["α + β + γ/2", "persistence: the rate at which a shock decays", "persistence: how slowly the effect of a big day wears off (close to 1 = very slowly)"], ["RV", "realized variance over the last day, week and month (HAR combines short- and long-memory components)", "how much the price really swung over the last day, week and month. HAR mixes the three, because some traders react quickly and others slowly"]])}
      ${example(r)}
      ${(() => {
        const items = [
          isNum(dEw) ? [`Current EWMA volatility (Eq 22): ${Q(r).p("vol.ewma")} = ${pct(dEw, 2)} a day by this method. <b>What if</b> the next day's return were 2%? (An invented move to show the formula, not a forecast.) The updated estimate would be √(0.94 × ${num(dEw, 4)}² + 0.06 × 0.02²) = <b>${pct(newEw, 2)} a day</b>: a single large move raises the estimate immediately.`, `Its swing by EWMA (Eq 22): ${Q(r).n("vol.ewma")} = ${pct(dEw, 2)} a day by this method. <b>What if</b> the price moved 2% tomorrow? (We made up this move to show the formula. It is not our forecast.) The new guess would be √(0.94 × ${num(dEw, 4)}² + 0.06 × 0.02²) = <b>${pct(newEw, 2)} a day</b>. So one big day pushes the guess up at once.`] : "",
          isNum(gg.alpha) ? [`GARCH parameters estimated for this ${kind(r)}: α = ${num(gg.alpha, 3)}, β = ${num(gg.beta, 3)}${isNum(gg.gamma) ? `, γ = ${num(gg.gamma, 3)}` : ""}. Persistence = <b>${num(pers, 4)}</b>.${isNum(gg.gamma) && gg.gamma > 0.02 ? ` γ > 0: declines raise volatility more than rises (the "leverage effect").` : ""}`, `The numbers GARCH found for this ${kind(r)}: α = ${num(gg.alpha, 3)}, β = ${num(gg.beta, 3)}${isNum(gg.gamma) ? `, γ = ${num(gg.gamma, 3)}` : ""}. Persistence = <b>${num(pers, 4)}</b>.${isNum(gg.gamma) && gg.gamma > 0.02 ? ` γ > 0 means that after a fall it swings more than after a rise (called the "leverage effect").` : ""}`] : "",
          isNum(half) ? [`Half-life of a volatility shock: ln(0.5) / ln(${num(pers, 4)}) = <b>${num(half, 0)} trading days</b>.`, `Half of the effect of a big day has worn off after ln(0.5) / ln(${num(pers, 4)}) = <b>${num(half, 0)} trading days</b>.`] : "",
          isNum(gg.long_run_vol) ? [`Long-run volatility = √(ω / (1 − persistence) × 252) = ${Q(r).p("vol.long")}, against ${Q(r).p("vol.garch")}; the forecast reverts from the current level toward the long-run level.`, `Its normal swing in the long run = √(ω / (1 − persistence) × 252) = ${Q(r).n("vol.long")}. Today: ${Q(r).n("vol.garch")}. So the guess moves step by step from today's level back to the normal one.`] : "",
          isNum(har) ? [`HAR (Eq 48), based on daily, weekly and monthly realized variance, forecasts ${Q(r).p("vol.har")}.`, `HAR (Eq 48), made from how much it really swung over the last day, week and month, guesses ${Q(r).n("vol.har")}.`] : "",
          ws.length ? [`Model selection: each model was estimated on older prices and tested on the most recent years, which it had not seen, scored by QLIKE loss (Eq 78); forecasts are combined using the weights earned: <b>${weights(0)}</b>.`, `Which method guesses best? Each one learned from older prices and was then tested on the last years, which it had not seen. Mistakes were scored with a rule called QLIKE (Eq 78: lower = better). The guesses are mixed, and the better ones count more: <b>${weights(1)}</b>.`] : "",
          isNum(hz(r, "1").sigma) ? [`Result for the next day: σ = ${Q(r).p("vol.day")}.`, `The result for tomorrow: a usual move of σ = ${Q(r).n("vol.day")}.`] : "",
          dayAndYear(r),
        ].filter(Boolean);
        return items.length ? steps(items) : missing("The volatility models are", "the volatility models");
      })()}
      ${calc("ewma", ["the RiskMetrics update", "how one big day changes the guess (RiskMetrics)"], [["s", ["Current daily volatility (%)", "Usual daily swing today (%)"], isNum(dEw) ? +(dEw * 100).toFixed(2) : 1.5, 0.1], ["m", ["Next day's return (%)", "Tomorrow's move (%)"], 3, 0.5]])}
      ${who("EWMA with λ = 0.94 is J.P. Morgan's RiskMetrics (1994). GARCH earned Robert Engle the 2003 Nobel Prize and runs in bank risk systems and on options desks. HAR (Corsi 2009) is used by volatility traders. QLIKE (Patton 2011) is the standard loss function for volatility forecasts.", "EWMA with λ = 0.94 is the RiskMetrics method of the bank J.P. Morgan (1994). GARCH won Robert Engle the 2003 Nobel Prize; banks use it to measure risk, and options traders use it too. HAR (Corsi 2009) is used by people who trade on swings. QLIKE (Patton 2011) is the usual way to score guesses about swings.")}
      ${mistakes([["Using last year's volatility as tomorrow's forecast: after a shock, volatility stays elevated for weeks.", "Using last year's swings as tomorrow's: after a big shock, prices swing more for weeks."], ["Relying on a single model: here several are tested out of sample and the results determine their weights.", "Trusting one method: here several are tested on days they had not seen, and the results decide how much each one counts."]])}
      ${quiz(["daily volatility is 1% and the next day's return is 5%. What is the updated EWMA forecast?", "the usual daily swing is 1%, and tomorrow the price moves 5%. What is the new EWMA guess?"], "√(0.94 × 0.01² + 0.06 × 0.05²) = √(0.000094 + 0.00015) = √0.000244 ≈ 1.56%.")}`;
  } });
  CALCS.ewma = (v) => {
    const s = v.s / 100, m = v.m / 100, n = Math.sqrt(0.94 * s * s + 0.06 * m * m);
    return `${L("Updated daily volatility", "New usual daily swing")} = √(0.94 × ${num(s, 4)}² + 0.06 × ${num(m, 4)}²) = <b>${pct(n, 2)}</b> (${pct(n * Math.sqrt(252), 1)} ${L("annualized", "a year")}).`;
  };

  LESSONS.push({ id: "tails", part: 1, eqs: [44, 45, 82, 26], title: ["Fat tails: why crashes are far more frequent than the normal distribution implies", "Fat tails: why crashes happen far more often than the bell curve says"], body(r) {
    const nu = V(r, 44), d44 = D(r, 44), es99 = V(r, 45), d45 = D(r, 45), d26 = D(r, 26), lam = V(r, 26), nShocks = V(r, 82);
    const h1 = ((r.short_term || {}).horizons || {})["1"], sig = h1 ? h1.sigma : null;
    const pN = Phi(-4), pT = isNum(nu) && nu > 2 ? tCdf(-4 * Math.sqrt(nu / (nu - 2)), nu) : null;
    const four = (i) => (isNum(sig) ? `, 4 × ${Q(r)[i]("vol.day")} = ${pct(4 * sig, 1)} in one day` : "");
    return `${question("how frequent are extreme losses? Under a normal distribution, a decline of 4 standard deviations occurs once in about 125 years; actual stocks show several per decade.", "how often do really bad days happen? The bell curve says a fall of 4 times the usual daily move comes once in about 125 years. Real stocks have several in ten years.")}
      ${formula("Student-t:  f(x) ∝ (1 + x²/ν)^(−(ν+1)/2)        extreme values:  P(L > u + y | L > u) = (1 + ξ·y/β)^(−1/ξ)        filtered history:  rₜ₊₁ = σₜ₊₁ × zₛ,  zₛ = rₛ / σₛ",
        [["ν (nu)", "degrees of freedom: lower values mean fatter tails (above 30 the distribution is close to normal)", "how fat the tails are: a low number = more extreme days (above 30 it is almost the bell curve)"], ["u", "a high loss threshold (the worst 5–10% of days)", "the line where really bad days start (the worst 5–10% of days)"], ["ξ (xi)", "tail index: 0 = thin tails that decay quickly, above 0.2 = very heavy tails", "how heavy the worst losses are: 0 = extreme losses fade out fast, above 0.2 = very big losses are quite possible"], ["β", "scale of losses beyond the threshold", "the usual size of the losses beyond that line"], ["zₛ", "standardized shock: a past day's return divided by that day's volatility forecast", "a past day's move divided by the usual move at that time. Example: a 3% move when 1% was usual = 3"]])}
      ${example(r)}
      ${isNum(nu) ? steps([
        [`Fitting a Student-t distribution to daily shocks gives ν = <b>${num(nu, 2)}</b>. The fit is far superior to the normal distribution: AIC ${num(d44.aic_t, 0)} against ${num(d44.aic_normal, 0)} (lower is better; a difference above 10 is decisive).`, `The curve that fits its daily moves best (called Student-t) has ν = <b>${num(nu, 2)}</b>. It fits much better than the bell curve: a score (AIC) of ${num(d44.aic_t, 0)} against ${num(d44.aic_normal, 0)}, where lower is better and a gap above 10 settles it.`],
        [`Frequency of a decline of 4 daily standard deviations${four("p")}. Normal distribution: P(Z < −4) = ${num(pN * 1e6, 1)} per million days, about once in <b>${years(1 / (pN * 252))}</b>. Student-t with ν = ${num(nu, 2)}: P = ${isNum(pT) ? num(pT * 1e6, 0) : "–"} per million, about once in <b>${years(isNum(pT) ? 1 / (pT * 252) : null)}</b>${isNum(pT) ? `, ${num(pT / pN, 0)} times more frequent` : ""}.`, `How often does it fall by 4 times its usual daily move${four("n")}? The bell curve says P(Z < −4): ${num(pN * 1e6, 1)} days in a million, about once in <b>${years(1 / (pN * 252))}</b>. The curve that fits (ν = ${num(nu, 2)}) says ${isNum(pT) ? num(pT * 1e6, 0) : "–"} days in a million, about once in <b>${years(isNum(pT) ? 1 / (pT * 252) : null)}</b>${isNum(pT) ? `, ${num(pT / pN, 0)} times more often` : ""}.`],
        isNum(es99) ? [`Extreme value theory (Eq 45) is fitted to the worst days only: tail index ξ = <b>${num(d45.xi, 3)}</b>. It puts the 1-day 99% VaR (1-in-100 daily loss) at <b>${pct(d45.var_99_1d, 2)}</b> and the average loss beyond it (ES₉₉) at <b>${pct(es99, 2)}</b>.`, `Another method (extreme value theory, Eq 45) looks only at the worst days: ξ = <b>${num(d45.xi, 3)}</b>. It says that on 1 day in 100 the loss is <b>${pct(d45.var_99_1d, 2)}</b> or more (called VaR₉₉), and that on those worst days it is <b>${pct(es99, 2)}</b> on average (called ES₉₉).`] : "",
        isNum(lam) ? [`Moves beyond 3.5 standard deviations are modeled as jumps (Merton, Eq 26): about <b>${num(lam, 1)} a year</b>, with a mean of ${pct(d26.mean_jump, 1, true)} and a dispersion of ±${pct(d26.jump_sd, 1)}. The 1-year simulation includes them.`, `Moves bigger than 3.5 times the usual one count as jumps (Merton, Eq 26): about <b>${num(lam, 1)} a year</b>, ${pct(d26.mean_jump, 1, true)} on average, give or take ${pct(d26.jump_sd, 1)}. The 1-year simulation includes them.`] : "",
        isNum(nShocks) ? [`For the short-term ranges the site resamples this ${kind(r)}'s own <b>${num(nShocks, 0)}</b> standardized past shocks (filtered historical simulation, Eq 82), rescaled to current volatility, so the tails take the security's empirical shape rather than an assumed distribution.`, `For the short-term ranges the site replays this ${kind(r)}'s own <b>${num(nShocks, 0)}</b> past daily moves, scaled to how much it swings now (filtered historical simulation, Eq 82). So the bad days have the shape they really had, not one we assumed.`] : "",
      ]) : missing("The fat-tail fit is", "the fat-tail numbers")}
      ${calc("tails", ["frequency of a k-sigma day", "how rare is a really bad day?"], [["k", ["Size of the decline (standard deviations)", "Size of the fall (in usual daily moves)"], 4, 0.5], ["nu", ["Degrees of freedom ν", "How fat the tails are, ν (lower = fatter)"], isNum(nu) ? +nu.toFixed(1) : 4, 0.5]])}
      ${who("Student-t GARCH (Bollerslev 1987) is standard in bank volatility models; extreme value theory (McNeil & Frey 2000) is used in bank and insurance capital models; filtered historical simulation is used in bank VaR systems and by clearing houses such as Eurex (its Prisma margin model).", "banks use fat-tailed curves in their models of swings (Student-t GARCH, Bollerslev 1987); banks and insurers use extreme value theory (McNeil & Frey 2000) to decide how much money to keep for bad times; bank risk systems and clearing houses, which stand between buyers and sellers, replay past days (filtered historical simulation), for example Eurex in its Prisma model.")}
      ${mistakes([["Assuming a \"six-sigma\" day occurs once in millions of years: in financial markets it does not.", "Believing that a \"six-sigma\" day (six times the usual move) comes once in millions of years: in markets it comes much more often."], ["Sizing positions or leverage with risk figures based on the normal distribution.", "Deciding how much to buy or borrow with risk numbers from the bell curve."]])}
      ${quiz(["why is the normal distribution inadequate for risk measurement?", "why can't we just use the bell curve for risk?"], ["Returns have fat tails: large moves occur tens of times more often than the normal distribution predicts, so normal-based risk figures understate the losses that matter most.", "Because real price moves have fat tails: big moves happen tens of times more often than the bell curve says. Risk numbers from the bell curve make the losses that matter most look too small."])}`;
  } });
  CALCS.tails = (v) => {
    const pn = Phi(-v.k), nu = Math.max(v.nu, 2.1), pt = tCdf(-v.k * Math.sqrt(nu / (nu - 2)), nu);
    return `${L("Normal distribution", "Bell curve")}: once in <b>${years(1 / (pn * 252))}</b>. ${L("Student-t", "The curve with fat tails")} (ν = ${num(nu, 1)}): once in <b>${years(1 / (pt * 252))}</b>, ${num(pt / pn, 0)} ${L("times more frequent", "times more often")}.`;
  };

  LESSONS.push({ id: "var", part: 1, eqs: [29, 85], title: ["Value at Risk and Expected Shortfall (Basel standards)", "How bad is a bad day? Value at Risk and Expected Shortfall (the rules banks follow)"], body(r) {
    const c = r.currency, H = (r.short_term || {}).horizons || {}, h1 = H["1"], fr = (r.short_term || {}).frtb || {}, fc = r.forecast || {};
    return `${question("what loss should be expected on a bad day, over a bad two weeks and in a bad year?", "on a bad day, in a bad two weeks or in a bad year, how much could I lose?")}
      ${formula("VaR₉₅ ≈ 1.645 × σ  (bell curve)          ES_α = average loss on the days worse than VaR_α",
        [["VaR₉₅", "95% Value at Risk: a loss exceeded on only 1 day in 20", "Value at Risk: on 1 day in 20 you lose more than this"], ["ES", "Expected Shortfall: the average severity of those worst days", "Expected Shortfall: how bad those worst days are on average"], ["97.5%, 10 days", "the Basel trading-book standard against which banks hold capital", "the rule for banks (called Basel): they must keep money aside for the worst 2.5% of 10-day periods"]])}
      <p class="small"><b>${L(`Worked example: ${esc(r.symbol)} (position of ${money(10000, c, 0)})`, `Worked example with ${esc(r.symbol)}: you hold ${money(10000, c, 0)} of it`)}</b></p>
      ${h1 ? steps([
        [`Volatility forecast for the next day (${lref("garch")}): σ = ${Q(r).p("vol.day")}.`, `Tomorrow's usual move (${lref("garch")}): σ = ${Q(r).n("vol.day")}.`],
        dayAndYear(r),
        [`Normal-distribution VaR₉₅ = 1.645 × ${Q(r).p("vol.day")} = <b>${pct(1.645 * h1.sigma, 2)}</b> (${money(10000 * 1.645 * h1.sigma, c, 0)}).`, `By the simple bell-curve formula, the 1-in-20 loss is VaR₉₅ = 1.645 × ${Q(r).n("vol.day")} = <b>${pct(1.645 * h1.sigma, 2)}</b> (${money(10000 * 1.645 * h1.sigma, c, 0)}).`],
        [`The site's simulation uses this ${kind(r)}'s own history of shocks (including fat tails) and transaction costs: VaR₉₅ = <b>${pct(h1.var_95, 2)}</b> (${money(10000 * h1.var_95, c, 0)}).`, `The site's simulation uses how this ${kind(r)} really moved in the past (extreme days too) and counts trading costs. It says VaR₉₅ = <b>${pct(h1.var_95, 2)}</b> (${money(10000 * h1.var_95, c, 0)}).`],
        isNum(fr.es975_1d) ? [`1-day Expected Shortfall at 97.5%: the average loss on the worst 2.5% of days is <b>${pct(fr.es975_1d, 2)}</b> (${money(10000 * fr.es975_1d, c, 0)}).`, `Expected Shortfall for 1 day (97.5%): on the worst 2.5% of days you lose <b>${pct(fr.es975_1d, 2)}</b> on average (${money(10000 * fr.es975_1d, c, 0)}).`] : "",
        isNum(fr.es975_10d) ? [`The Basel standard, 97.5% over 10 trading days (Eq 85): <b>${pct(fr.es975_10d, 1)}</b>, or ${money(10000 * fr.es975_10d, c, 0)}. A bank holding this position would allocate capital against roughly this loss.`, `The rule for banks, 97.5% over 10 trading days (Eq 85): <b>${pct(fr.es975_10d, 1)}</b>, or ${money(10000 * fr.es975_10d, c, 0)}. A bank that held this would have to keep money aside for roughly this loss.`] : "",
        isNum(fc.es_99) ? [`Over a full year (Eq 29): VaR₉₉ = ${pct(fc.var_99, 0)}, and the average of the worst 1% of simulated years is ES₉₉ = <b>${pct(fc.es_99, 0)}</b>.`, `Over a whole year (Eq 29): in 1% of the simulated years the loss is ${pct(fc.var_99, 0)} or more (VaR₉₉), and in that worst 1% it is <b>${pct(fc.es_99, 0)}</b> on average (ES₉₉).`] : "",
      ]) : missing("The short-term risk simulation is", "the short-term risk numbers")}
      ${L.p("Why two measures? VaR states how often a severe loss occurs; Expected Shortfall states how severe it is when it does. After 2008 the Basel Committee moved banks from 99% VaR to 97.5% Expected Shortfall because VaR ignores the size of the largest losses.", "Why two measures? VaR says how often a bad loss happens. Expected Shortfall says how bad it is when it does. After the crisis of 2008 the Basel Committee, which writes the rules for banks, moved them from 99% VaR to 97.5% Expected Shortfall, because VaR ignored how big the worst losses are.", "small")}
      ${calc("var", ["VaR and ES under a normal distribution", "a bad loss by the bell curve"], [["s", ["Daily volatility (%)", "Usual daily move (%)"], h1 ? +(h1.sigma * 100).toFixed(2) : 1.5, 0.1, h1 ? Q(r).from("vol.day") : null], ["a", "Amount", 10000, 1000], ["d", "Days", 10, 1]])}
      ${who("J.P. Morgan RiskMetrics (VaR, 1994); the Basel Committee's market-risk rules (VaR from 1996, 97.5% Expected Shortfall under FRTB, 2019).", "the bank J.P. Morgan (VaR in its RiskMetrics system, 1994), and the world's rules for how much money banks must keep for trading losses, written by the Basel Committee (VaR from 1996; 97.5% Expected Shortfall in the newer rules, called FRTB, 2019).")}
      ${mistakes([["Interpreting VaR as the worst case: by definition it is exceeded 5% of the time.", "Reading VaR as the worst that can happen: you lose more than that 5% of the time."], ["Applying the normal distribution to single stocks: actual tail losses are larger, which is why the simulation is used.", "Using the bell curve for a single stock: real bad days are worse, and that is why we use the simulation."]])}
      ${quiz(["VaR₉₅ is 3%. On how many of 100 trading days should the loss exceed 3%?", "VaR₉₅ is 3%. On how many of 100 trading days would you expect to lose more than 3%?"], ["About 5 days: VaR₉₅ is the loss exceeded on 1 day in 20.", "About 5 days. VaR₉₅ is the loss that is beaten on 1 day in 20."])}`;
  } });
  CALCS.var = (v) => {
    const s = v.s / 100 * Math.sqrt(Math.max(v.d, 1)), var95 = 1.645 * s, es975 = s * Math.exp(-1.96 * 1.96 / 2) / Math.sqrt(2 * Math.PI) / 0.025;
    return L(`Over ${v.d} day(s): σ = ${pct(s, 2)}; VaR₉₅ = 1.645σ = <b>${pct(var95, 2)}</b> (${money(v.a * var95, "", 0)}); normal-distribution ES₉₇.₅ = σ × φ(1.96) / 0.025 = <b>${pct(es975, 2)}</b> (${money(v.a * es975, "", 0)}). Fat tails make actual figures larger.`,
      `Over ${v.d} day(s) the usual move is σ = ${pct(s, 2)}. The 1-in-20 loss: VaR₉₅ = 1.645σ = <b>${pct(var95, 2)}</b> (${money(v.a * var95, "", 0)}). The average of the worst 2.5%: ES₉₇.₅ = σ × φ(1.96) / 0.025 = <b>${pct(es975, 2)}</b> (${money(v.a * es975, "", 0)}). Real markets have more extreme days, so the true numbers are larger.`);
  };

  LESSONS.push({ id: "stress", part: 1, eqs: [84], title: ["Stress tests: repeating past crises (Federal Reserve style)", "Stress tests: what if a past crisis happened again?"], body(r) {
    const c = r.currency, S = r.stress || [], W = window.WORDS;
    return `${question("averages and ranges are estimated from ordinary periods. What loss would a crisis cause?", "averages and ranges come from normal times. What happens in a real crisis?")}
      ${formula("loss in a scenario = P(crisis low) / P(pre-crisis peak) − 1          if not listed yet:  β × market loss",
        [["β (beta)", `sensitivity to market moves (${lref("capm")})`, `how strongly it moves with the whole market (${lref("capm")})`]])}
      ${S.length ? `<div style="overflow:auto"><table class="small"><thead><tr><th>${L("Scenario", "Crisis")}</th><th>Dates</th><th class="num">${L("Market", "Whole market")}</th><th class="num">${esc(r.symbol)}</th><th class="num">${L(`Value of ${money(10000, c, 0)}`, `${money(10000, c, 0)} becomes`)}</th></tr></thead><tbody>
        ${S.map((x) => `<tr><td>${W ? L(...W.scenario(x.scenario).map(esc)) : esc(x.scenario)}</td><td class="small">${esc(x.start)} → ${esc(x.end)}</td><td class="num neg">${pct(x.market, 0)}</td><td class="num ${x.this < 0 ? "neg" : "pos"}">${pct(x.this, 0)}${x.kind === "actual" ? "" : " *"}</td><td class="num">${money(10000 * (1 + x.this), c, 0)}</td></tr>`).join("")}</tbody></table></div>
        ${L.p("* estimated as beta × the market decline, because the security was not listed at the time.", "* our estimate: its beta (how strongly it follows the market) × the market's fall, because it wasn't on the stock exchange yet.", "small muted")}` : missing("Stress-test history is", "its history in past crises")}
      ${L.p("A stress test shows the portfolio value that would have been observed at the low point of a crisis. Prices recovered after each of these crises, but only investors who were not forced to sell at the low benefited (no leverage, no urgent liquidity need).", "A stress test shows how much money you could really see at the worst moment of a crisis. Prices recovered after each of these crises, but only for people who did not have to sell at the bottom (no borrowed money, no urgent need for the cash).", "small")}
      ${who("the Federal Reserve's annual CCAR/DFAST tests and the European Banking Authority's stress tests apply crisis scenarios to banks in this way.", "every year the US central bank (its tests are called CCAR and DFAST) and the European Banking Authority ask banks the same question: would you survive a crisis like this?")}
      ${mistakes([["Assuming that the next crisis will resemble the last.", "Thinking the next crisis will look like the last one."], ["Investing capital that may be needed during a crisis.", "Investing money you may need during a crisis."]])}
      ${quiz(["a stock has a beta of 1.5 and the market declines 40%. What loss does the beta-based stress test predict?", "a stock moves 1.5 times as much as the market (beta 1.5), and the market falls 40%. What does this simple test predict?"], "1.5 × −40% = −60%.")}`;
  } });

  LESSONS.push({ id: "regimes", part: 1, eqs: [2, 3, 19, 23, 24, 46], title: ["Market regimes, random walks and time-varying betas", "Market moods, random walks and changing betas"], body(r, ctx) {
    const reg = D(r, 46), pS = V(r, 46), kal = V(r, 23), d23 = D(r, 23), adf = V(r, 2), vr = V(r, 3), d3 = D(r, 3), ar = V(r, 19);
    const ou = (ctx.mk || {}).ou || {}, w = (r.forecast || {}).view_weights || {};
    return `${question("do markets switch between regimes, and do past prices contain information about the next move?", "do markets have moods? And do past prices say anything about the next move?")}
      ${formula("random-walk test (ADF):  Δpₜ = a + b·t + γ·pₜ₋₁ + … ,  H₀: γ = 0          variance ratio:  VR(q) = Var(q-day return) / (q × Var(1-day return))          regimes:  rₜ | state ~ N(μₛ, σₛ²),  average stay = 1 / (1 − p_stay)          Kalman beta:  βₜ = βₜ₋₁ + K·(rₜ − βₜ₋₁·mₜ)          mean reversion:  dX = κ(θ − X)dt + σdW,  half-life = ln 2 / κ",
        [["p", "log price", "the price, after pressing the ln button"], ["VR", "equals 1 for a random walk; above 1 indicates trending, below 1 mean reversion", "1 = the price wanders at random; above 1 = moves tend to go on; below 1 = moves tend to bounce back"], ["state", "calm or stressed regime, each with its own volatility", "the mood, calm or stressed; each has its own usual swing"], ["K", "Kalman gain: the weight of today's surprise in updating beta", "how much today's surprise changes our estimate of beta"], ["m", "market return", "the move of the whole market"], ["κ (kappa)", "speed of mean reversion; θ is the level it reverts to", "how fast a gap closes; θ is the level it goes back to"]])}
      ${example(r)}
      ${steps([
        isNum(adf) ? [`Unit-root test (Eq 2): p-value = <b>${num(adf, 2)}</b>. ${adf > 0.05 ? "Above 0.05: a random walk cannot be rejected, which is why every model here uses returns rather than price levels." : "Below 0.05: some evidence of reversion toward a trend, although the models still use returns."}`, `Does the price wander at random? (Eq 2) The test gives <b>${num(adf, 2)}</b> (called a p-value). ${adf > 0.05 ? "That is above 0.05, so it wanders like a random walk. That is why every model here studies the moves, not the price itself." : "That is below 0.05: some sign that it is pulled back toward a trend line, but the models still study the moves."}`] : "",
        isNum(vr) ? [`Variance ratios (Eq 3): VR(5) = ${num(d3.vr5, 2)}, VR(21) = <b>${num(vr, 2)}</b>, VR(63) = ${num(d3.vr63, 2)}. ${isNum(d3.p21) ? `The 21-day p-value is ${num(d3.p21, 2)}: ${d3.p21 > 0.05 ? "not statistically distinguishable from a random walk" : "a statistically significant departure from a random walk"}.` : ""}`, `Do moves go on or bounce back? (Eq 3) Over 5 days: VR(5) = ${num(d3.vr5, 2)}, over 21 days: VR(21) = <b>${num(vr, 2)}</b>, over 63 days: VR(63) = ${num(d3.vr63, 2)}. ${isNum(d3.p21) ? `The chance that the 21-day result is just luck is ${num(d3.p21, 2)}: ${d3.p21 > 0.05 ? "we can't tell it from wandering at random" : "it really isn't wandering at random"}.` : ""}`] : "",
        isNum(pS) ? [`Two regimes (Hamilton, Eq 46): weekly volatility of ±${pct(reg.calm_vol_weekly, 2)} in the calm state (${pct(reg.calm_vol_weekly * Math.sqrt(52), 0)} annualized) and ±${pct(reg.stress_vol_weekly, 2)} in the stressed state (${pct(reg.stress_vol_weekly * Math.sqrt(52), 0)} annualized). Expected duration of a stressed spell: about ${num(reg.stress_duration_weeks, 1)} weeks. Current probability of the stressed state: <b>${pct(pS, 0)}</b>.`, `It has two moods (Hamilton's method, Eq 46). In calm weeks it moves about ±${pct(reg.calm_vol_weekly, 2)} (${pct(reg.calm_vol_weekly * Math.sqrt(52), 0)} a year), in stressed weeks ±${pct(reg.stress_vol_weekly, 2)} (${pct(reg.stress_vol_weekly * Math.sqrt(52), 0)} a year). A stressed time lasts about ${num(reg.stress_duration_weeks, 1)} weeks. The chance that it is in the stressed mood now: <b>${pct(pS, 0)}</b>.`] : "",
        isNum(kal) ? [`Time-varying beta from a Kalman filter (Eq 23): ${Q(r).p("beta.now")}${isNum(d23.beta_1y_ago) ? ` against ${Q(r).p("beta.ago")}` : ""}. Betas are not constant, which is why hedge ratios are re-estimated continuously.`, `How strongly it follows the market, worked out again every day (Kalman filter, Eq 23): ${Q(r).n("beta.now")}${isNum(d23.beta_1y_ago) ? `; ${Q(r).n("beta.ago")}` : ""}. This number (beta) changes over time, so people who use it to protect themselves must keep updating it.`] : "",
        ou.ok ? [`Market-wide (Eq 24), the gap between price and the model's fair value closes by about <b>${pct(ou.closure_1y, 0)}</b> a year (half-life ${num(ou.half_life, 1)} years): valuation gaps close slowly.`, `Across the whole market (Eq 24), the gap between the price and our estimate of the value shrinks by about <b>${pct(ou.closure_1y, 0)}</b> a year; half of it is gone after ${num(ou.half_life, 1)} years. Such gaps close slowly.`] : "",
        isNum(ar) ? [`ARIMA, the classical time-series forecast (Eq 19), gives a 12-month log return of ${pct(ar, 1, true)}. Such forecasts barely outperform the historical mean, so Black-Litterman assigns it a weight of only <b>${pct(w["ARIMA time series"], 1)}</b> (${lref("bl")}).`, `ARIMA, the classic way to forecast from past moves alone (Eq 19), expects ${pct(ar, 1, true)} over 12 months (as a log return). Such forecasts are hardly better than just saying "average", so it gets only <b>${pct(w["ARIMA time series"], 1)}</b> of the say in our forecast (${lref("bl")}).`] : "",
      ])}
      ${betaTable(r, "regimes")}
      ${calc("regime", ["expected duration of a regime", "how long do moods last?"], [["pc", ["Probability that a calm week is followed by a calm week (%)", "Chance a calm week is followed by a calm week (%)"], 98, 0.5], ["ps", ["Probability that a stressed week is followed by a stressed week (%)", "Chance a stressed week is followed by a stressed week (%)"], 90, 0.5]])}
      ${who("Hamilton's regime-switching model (1989) is used by central banks and macro research teams; the Kalman filter by quant desks to track changing betas and hedge ratios; the Dickey-Fuller and variance-ratio tests (Lo & MacKinlay 1988) are standard checks before modeling a price series.", "central banks and teams that study the whole economy use Hamilton's two-moods model (1989); computer-driven trading teams use the Kalman filter to follow how strongly a stock moves with the market; the two random-walk tests (Dickey-Fuller, and Lo & MacKinlay 1988) are the usual first check before anyone models a price.")}
      ${mistakes([["Inferring patterns from price charts that pass no statistical test.", "Seeing patterns in price charts that pass no test."], ["Assuming that today's beta equals last year's.", "Thinking a stock follows the market today exactly as it did last year."]])}
      ${quiz(["a stressed week is followed by another stressed week with 90% probability. What is the expected duration of a stressed spell?", "a stressed week is followed by another stressed week 90% of the time. How long does a stressed time last on average?"], "1 / (1 − 0.90) = 10 weeks.")}`;
  } });
  CALCS.regime = (v) => {
    const pc = Math.min(v.pc, 99.9) / 100, ps = Math.min(v.ps, 99.9) / 100, share = (1 - pc) / ((1 - pc) + (1 - ps));
    return L(`Expected duration: calm spells <b>${num(1 / (1 - pc), 1)} weeks</b>, stressed spells <b>${num(1 / (1 - ps), 1)} weeks</b>; long-run share of time in the stressed state <b>${pct(share, 0)}</b>.`,
      `Calm times last <b>${num(1 / (1 - pc), 1)} weeks</b> on average, stressed times <b>${num(1 / (1 - ps), 1)} weeks</b>. In the long run the market is stressed <b>${pct(share, 0)}</b> of the time.`);
  };

  // ============================== Part 3: value
  LESSONS.push({ id: "capm", part: 2, eqs: [15, 16, 40, 41], title: ["Beta and the CAPM: the required return", "Beta and CAPM: what return should you demand?"], body(r) {
    const b = V(r, 15), d16 = D(r, 16), re = V(r, 16), d41 = D(r, 41), sum = d16.rf + d16.beta_used * d16.erp + (d16.crp_adjustment || 0), floor = re - sum > 5e-5;      // the engine keeps a least premium over cash
    return `${question(`what excess return compensates fairly for this ${kind(r)}'s risk?`, `how much extra return is fair for taking this ${kind(r)}'s risk?`)}
      ${formula("β = Cov(rᵢ, r_m) / Var(r_m)          adjusted β = 0.67 × β + 0.33          E[R] = r_f + β × ERP (+ country premium)",
        [["β", "sensitivity to market returns (the slope of a regression of its daily returns on the market's)", "beta: how much it moves when the whole market moves. Example: beta 1.5 = when the market moves 10%, it usually moves 15%"], ["r_f", "risk-free rate (government bills)", "the return without risk: what short-term government debt pays"], ["ERP", "equity risk premium: the expected excess return of the market over r_f", "the extra yearly return people expect from shares in general, on top of the return without risk"]])}
      ${example(r)}
      ${isNum(b) && isNum(re) ? steps([
        [`Regressing 2 years of daily returns on the market gives β = ${Q(r).p("beta.raw")}: a 10% market move was associated with about ${num(10 * b, 1)}% for ${esc(r.symbol)}.`, `From its daily moves over 2 years: β = ${Q(r).n("beta.raw")}. When the market moved 10%, ${esc(r.symbol)} moved about ${num(10 * b, 1)}%.`],
        r.is_etf ? [`For funds the raw beta is used (a 3× fund genuinely has a beta near 3).`, `For funds we use this beta as it is (a fund built to move 3× as much as the market really has a beta near 3).`] : [`Betas tend to revert toward 1, so the adjusted beta is 0.67 × ${Q(r).p("beta.raw")} + 0.33 = ${Q(r).p("beta.capm")}.`, `Over time betas drift toward 1 (the market itself), so we pull it part of the way: 0.67 × ${Q(r).n("beta.raw")} + 0.33 = ${Q(r).n("beta.capm")}.`],
        [`Risk-free rate r_f = ${pct(d16.rf, 2)}; equity risk premium ERP = ${pct(d16.erp, 2)} (Eq 40: the return that equates the current index level with the value of its expected cash payouts, less r_f).`, `The return without risk: r_f = ${pct(d16.rf, 2)}. The extra for shares in general: ERP = ${pct(d16.erp, 2)} (Eq 40: worked out from what all companies together are expected to pay out, compared with today's prices).`],
        isNum(d41.crp_country) ? [`Country risk (Eq 41): ${esc(d16.country || "")} carries a premium of ${pct(d41.crp_country, 2)}; the increment relative to this market's home country is ${pct(d16.crp_adjustment || 0, 2)}.`, `Some countries are riskier (Eq 41): for ${esc(d16.country || "")} investors ask ${pct(d41.crp_country, 2)} extra. Compared with this market's own country, that adds ${pct(d16.crp_adjustment || 0, 2)}.`] : "",
        [`E[R] = ${pct(d16.rf, 2)} + ${Q(r).p("beta.capm")} × ${pct(d16.erp, 2)}${isNum(d16.crp_adjustment) && d16.crp_adjustment > 0 ? ` + ${pct(d16.crp_adjustment, 2)}` : ""} = ${floor ? `${pct(sum, 2)}. The site never uses less than r_f + ${pct(re - d16.rf, 0)}, so here it is ${Q(r).p("rate.equity")}` : `${Q(r).p("rate.equity")}`}.`, `So the fair yearly return is E[R] = ${pct(d16.rf, 2)} + ${Q(r).n("beta.capm")} × ${pct(d16.erp, 2)}${isNum(d16.crp_adjustment) && d16.crp_adjustment > 0 ? ` + ${pct(d16.crp_adjustment, 2)}` : ""} = ${floor ? `${pct(sum, 2)}. We never use less than r_f + ${pct(re - d16.rf, 0)}, so here it is ${Q(r).n("rate.equity")}` : `${Q(r).n("rate.equity")}`}.`],
        [`This is the prior of the 1-year forecast. Other models can shift it, but only to the extent supported by their validated accuracy (${lref("bl")}).`, `This is where the 1-year forecast starts. Other models can move it, but only as far as their test results deserve (${lref("bl")}).`],
      ]) : missing("Beta is", "its beta")}
      ${betaTable(r, "capm")}
      ${calc("capm", ["CAPM", "the fair return (CAPM)"], [["rf", ["Risk-free rate (%)", "Return without risk (%)"], isNum(d16.rf) ? +(d16.rf * 100).toFixed(2) : 4, 0.25], ["b", "Beta", isNum(d16.beta_used) ? +d16.beta_used.toFixed(2) : 1, 0.1, isNum(d16.beta_used) ? Q(r).from("beta.capm") : null], ["e", ["Equity risk premium (%)", "Extra return for shares in general (%)"], isNum(d16.erp) ? +(d16.erp * 100).toFixed(2) : 5, 0.25]])}
      ${who("CAPM (Sharpe 1964, Nobel Prize 1990) sets the cost of equity at banks and companies worldwide. Bloomberg's \"adjusted beta\" uses exactly 0.67 × raw + 0.33. Damodaran's implied equity and country risk premiums are used by valuation teams worldwide.", "banks and companies all over the world use CAPM (Sharpe 1964, Nobel Prize 1990) to decide what return shareholders should get. Bloomberg's \"adjusted beta\" uses exactly the same sum, 0.67 × beta + 0.33. Teams that value companies use Professor Damodaran's numbers for the extra return of shares and of risky countries.")}
      ${mistakes([["Equating a high beta with a better stock: it means greater sensitivity to the market, which warrants a higher return but brings larger declines.", "Thinking a high beta means a better stock: it means bigger swings with the market. You should be paid more for that, but the falls are bigger too."], ["Applying beta to risks the market does not drive (company-specific news).", "Using beta for things the whole market has nothing to do with, such as news about one company."]])}
      ${quiz(["risk-free rate 4%, beta 1.2, equity risk premium 5%. What return does the CAPM require?", "the return without risk is 4%, beta is 1.2, and shares in general should earn 5% extra. What return does CAPM ask for?"], "4% + 1.2 × 5% = 10%.")}`;
  } });
  CALCS.capm = (v) => `E[R] = ${v.rf}% + ${v.b} × ${v.e}% = <b>${num(v.rf + v.b * v.e, 2)}% a year</b>.`;

  LESSONS.push({ id: "dcf", part: 2, eqs: [4, 5, 6], title: ["Discounted cash-flow valuation (the investment-bank approach)", "What is a company worth? Adding up its future cash (DCF, the big-bank way)"], body(r) {
    const c = r.currency, s = r.dcf_steps, d5 = D(r, 5);
    if (r.is_etf) return L.p("A fund holds many companies, so it is valued from its holdings (net asset value), not from cash flows of its own. Select a company above to see a full DCF.", "A fund owns many companies, so it is worth what those companies are worth together (its net asset value); it has no cash of its own to add up. Pick a company above to see the full sum.", "small");
    if (!s) return `${missing("A discounted cash-flow value is", "a value from future cash (DCF)")}${L.p(`DCF is not applied to banks and insurers (their debt is an operating input, not financing) or to companies with negative free cash flow. ${lref("othervalue", "The residual income lesson")} covers banks.`, `We skip this method for banks and insurers (for them, borrowed money is what they work with, not just a way to pay for the business) and for companies that pay out more cash than they bring in. ${lref("othervalue", "The lesson about residual income")} covers banks.`, "small muted")}`;
    const N = s.years.length, last = s.years[N - 1];
    // steps shared by the two forms of the model
    const wacc = isNum(d5.cost_equity) ? (() => { const f = (i) => `E/V × cost of equity + D/V × cost of debt × (1 − tax) = ${pct(1 - d5.debt_to_value, 0)} × ${Q(r)[i]("rate.equity")} + ${pct(d5.debt_to_value, 0)} × ${pct(d5.cost_debt, 2)} × (1 − ${pct(d5.tax_rate, 0)}) = ${Q(r)[i]("rate.wacc")}`;
      return [`WACC (Eq 5) = ${f("p")}.`, `The yearly return that the people who put in the money need, called WACC (Eq 5): the shareholders' part times what they ask, plus the lenders' part times their interest after tax. ${f("n")}.`]; })() : [`Discount rate: ${Q(r).p("rate.wacc")}.`, `The yearly return needed: ${Q(r).n("rate.wacc")}.`];
    const sum = [`Sum of the ${N} years: <b>${big(s.pv_explicit, c)}</b>.`, `The ${N} years together are worth <b>${big(s.pv_explicit, c)}</b> today.`];
    const ev = [`Enterprise value = ${big(s.pv_explicit, c)} + ${big(s.pv_terminal, c)} = <b>${big(s.ev, c)}</b>.`, `The whole business (called enterprise value) = ${big(s.pv_explicit, c)} + ${big(s.pv_terminal, c)} = <b>${big(s.ev, c)}</b>.`];
    const zeroDebt = window.METRICS && window.METRICS.debtAsZero(r) ? window.METRICS.DEBT.value : null;       // no debt figure on file: said where the debt is taken off
    const br = bridge(s, c).map((x, i) => (zeroDebt ? `${x} (${zeroDebt[i].replace(/\.$/, "")})` : x)), per = `= <b>${money(s.per_share, c)}`, vs = `${money(r.price, c)} (${pct(s.per_share / r.price - 1, 0, true)})`;
    const end = [`${br[0]}, divided by ${big(s.shares)} shares ${per} per share</b>, against the current price of ${vs}.`, `${br[1]}. Then divide by the ${big(s.shares)} shares: ${per} per share</b>, against today's price of ${vs}.`];
    const tvShare = pct(s.pv_terminal / s.ev, 0), tvEnd = `= ${big(s.terminal_value, c)}; in today's money × ${num(last.discount_factor, 3)} = <b>${big(s.pv_terminal, c)}</b>`;
    const sens = `<div class="calc" data-calc="dcfsens"><b>${L("Calculator: sensitivity of the value", "Try it yourself: how much does the value change?")}</b><div class="controls"><label>${L("Change in WACC (percentage points)", "Change the yearly return needed (WACC) by (points)")}<input type="number" data-k="dw" value="1" step="0.25"></label><label>${L("Change in long-run growth (percentage points)", "Change the long-run growth by (points)")}<input type="number" data-k="dg" value="0" step="0.25"></label></div><div class="calc-out small"></div></div>`;
    const q0 = question("what is the present value of the cash the business will generate?", "what is the whole business worth today, based on the cash it will bring in?");
    const ERR = [["Overlooking that most of the value lies in the terminal value: small changes in WACC or growth move it substantially (see the calculator).", "Forgetting that most of the value comes from the far future: a small change in the return needed or in growth moves it a lot (try the calculator)."],
      ["Assuming a perpetual growth rate above that of the economy.", "Letting a company grow faster than the whole economy forever. That is impossible: it would end up bigger than the economy."],
      [`Treating the result as precise: banks present a range (see the football field in ${lref("workflow")}).`, `Treating the result as exact: banks show it as a range (see the "football field" chart in ${lref("workflow")}).`]];
    if (s.model === "value_driver") {
      const rowsV = s.years.map((y) => `<tr><td>${y.year}</td><td class="num">${pct(y.growth, 1)}</td><td class="num">${big(y.nopat, c)}</td><td class="num">${pct(y.return_on_new_capital, 0)}</td><td class="num">${pct(y.reinvestment_rate, 0)}</td><td class="num">${big(y.fcff, c)}</td><td class="num">${num(y.discount_factor, 3)}</td><td class="num">${big(y.pv, c)}</td></tr>`).join("");
      return `${q0}
      ${formula("FCFFₜ = NOPATₜ × (1 − gₜ / RONICₜ)          Value = Σₜ FCFFₜ / (1 + WACC)ᵗ + TV / (1 + WACC)ᴺ          TV = NOPAT_N × (1 + g) × (1 − g / RONIC) / (WACC − g)",
        [["NOPAT", "net operating profit after tax: profit before payments to lenders", "operating profit after tax: what the business itself earns, before paying interest to lenders"], ["RONIC", "return on new invested capital: the return earned on each additional unit invested", "what each new dollar put into the business earns in a year"], ["g / RONIC", "reinvestment rate: the share of profit that must be reinvested to grow at g", "the part of the profit that must go back into the business to grow by g. Example: to grow 5% when new money earns 20%, put back 5 ÷ 20 = 25%"], ["FCFF", "free cash flow to the firm", "free cash flow: the cash left over for lenders and shareholders"], ["WACC", `weighted average cost of capital: the return required by lenders and shareholders (${lref("capm")} derives the equity component)`, `the yearly return lenders and shareholders need (${lref("capm")} explains the shareholders' part)`], ["TV", "terminal value: the value of all cash flows after year N", "terminal value: everything that comes after year N"]])}
      ${example(r)}
      ${L.p("This is the \"value driver\" form of discounted cash-flow valuation, used in McKinsey's <i>Valuation</i> and by Professor Damodaran: a company reinvests only what its growth requires, so a year of heavy investment does not make a fast-growing, high-return company appear worthless.", "This is the version of the method in McKinsey's book <i>Valuation</i>, also used by Professor Damodaran (its name: \"value driver\"). A company only has to put back what its growth needs. So one year of heavy investing doesn't make a fast-growing company with high returns look worthless.", "small")}
      ${steps([
        [`Net operating profit after tax (NOPAT): <b>${big(s.nopat0, c)}</b> a year (midway between the latest year and the median of the last 3, so a peak year receives only half weight).`, `What the business earns a year after tax (NOPAT): <b>${big(s.nopat0, c)}</b>. That is halfway between the latest year and the middle one of the last 3, so a very good year counts only half.`],
        [`Return on invested capital (ROIC) = NOPAT ÷ (shareholders' equity + debt − cash): <b>${pct(s.roic0, 0)}</b> (bounded between the discount rate and 100%). It fades to <b>${pct(s.ronic_terminal, 0)}</b> in the long run: strong companies retain about half of their excess over the discount rate (30% at most).`, `What it earns a year on the money in the business (ROIC) = NOPAT ÷ (shareholders' money + debt − cash): <b>${pct(s.roic0, 0)}</b> (we keep it between the yearly return needed and 100%). Competitors catch up, so it slowly falls to <b>${pct(s.ronic_terminal, 0)}</b>: strong companies keep about half of their edge over the return needed (30% at most).`],
        wacc,
        [`Growth starts at ${Q(r).p("growth.start")} and fades to ${Q(r).p("growth.end")} over ${N} years. Each year NOPAT grows, the reinvestment rate equals growth ÷ return on new capital, the remainder is free cash flow, discounted by 1 / (1 + WACC of ${Q(r).x("rate.wacc")})ᵗ:`, `Growth starts at ${Q(r).n("growth.start")} and slows to ${Q(r).n("growth.end")} over ${N} years. Each year: the profit grows; part of it goes back into the business (growth ÷ what new money earns); the rest is free cash. Cash you get later is worth less today, so year t is multiplied by 1 / (1 + WACC of ${Q(r).x("rate.wacc")})ᵗ:`],
        `<div style="overflow:auto"><table class="small"><thead><tr><th>Year</th><th class="num">Growth</th><th class="num">${L("NOPAT", "Profit after tax (NOPAT)")}</th><th class="num">${L("Return on new capital", "What new money earns")}</th><th class="num">${L("Reinvestment rate", "Part put back")}</th><th class="num">${L("FCFF", "Free cash (FCFF)")}</th><th class="num">${L("Discount factor", "What 1 is worth today")}</th><th class="num">${L("Present value", "Worth today")}</th></tr></thead><tbody>${rowsV}</tbody></table></div>`,
        sum,
        (() => { const f = `${big(last.nopat, c)} × (1 + long-run growth of ${Q(r).x("growth.end")}) × (1 − ${pct(s.terminal_reinvestment_rate, 0)}) / (WACC of ${Q(r).x("rate.wacc")} − ${Q(r).x("growth.end")}) ${tvEnd}`;
          return [`Terminal value at year ${N}, with ${pct(s.terminal_reinvestment_rate, 0)} reinvested: ${f} (${tvShare} of the total, which is why the long-run assumptions are critical).`, `Everything after year ${N}, with ${pct(s.terminal_reinvestment_rate, 0)} put back into the business: ${f}. That is ${tvShare} of the total, which is why our guesses about the far future matter so much.`]; })(),
        ev, end,
      ])}
      ${sens}
      ${who("DCF is the main intrinsic-value method in investment-bank equity research, M&A fairness opinions and the CFA curriculum; the value-driver form is taught in McKinsey's Valuation (Koller, Goedhart & Wessels) and by Aswath Damodaran.", "this is the main way analysts at big banks work out what a company is worth. It is also used to judge whether the price in a takeover is fair, and it is taught in the course for the CFA exam. This version is taught in McKinsey's book Valuation (Koller, Goedhart & Wessels) and by Aswath Damodaran.")}
      ${mistakes([ERR[0], ["Treating growth as costless: growth requires investment, and the lower the return on new capital, the higher the reinvestment required.", "Thinking growth is free: growing needs money, and the less a company earns on new money, the more it must put back."], ERR[1], ERR[2]])}
      ${quiz(["next year's NOPAT is 100, perpetual growth 3%, return on new capital 15%, WACC 9%. What is the business worth?", "next year's profit after tax is 100, it grows 3% a year forever, new money earns 15%, and the people who put in the money need 9%. What is the business worth?"], ["Reinvestment rate 3% / 15% = 20%, so free cash flow is 80; 80 / (0.09 − 0.03) = 1,333.", "It must put back 3% / 15% = 20% of the profit, so 80 is free cash; 80 / (0.09 − 0.03) = 1,333."])}`;
    }
    const rows = s.years.map((y) => `<tr><td>${y.year}</td><td class="num">${pct(y.growth, 1)}</td><td class="num">${big(y.fcff, c)}</td><td class="num">${num(y.discount_factor, 3)}</td><td class="num">${big(y.pv, c)}</td></tr>`).join("");
    return `${q0}
      ${formula("Value = Σₜ FCFFₜ / (1 + WACC)ᵗ + TV / (1 + WACC)ᴺ          TV = FCFF_N × (1 + g) / (WACC − g)          per share = (Value − net debt) / shares",
        [["FCFF", "free cash flow to the firm: cash after operating costs, taxes and investment", "free cash flow: the cash left after running costs, taxes and investment"], ["WACC", `weighted average cost of capital: the return required by lenders and shareholders (${lref("capm")} derives the equity component)`, `the yearly return lenders and shareholders need (${lref("capm")} explains the shareholders' part)`], ["TV", "terminal value: all cash flows after year N, assuming constant perpetual growth g", "terminal value: everything after year N, if it keeps growing steadily by g forever"], ["g", "long-run growth, kept below that of the economy", "the growth in the long run, kept below the growth of the whole economy"]])}
      ${example(r)}
      ${steps([
        [`Free cash flow (Eq 4) = operating profit × (1 − tax) + depreciation − investment − increase in working capital. Median of the last 3 years: FCFF₀ = <b>${big(s.fcff0, c)}</b> a year.`, `Free cash (Eq 4) = operating profit after tax + depreciation (a cost on paper only) − investment − extra money tied up in stock and unpaid bills. The middle one of the last 3 years: FCFF₀ = <b>${big(s.fcff0, c)}</b> a year.`],
        wacc,
        [`Growth starts at ${Q(r).p("growth.start")} and fades to ${Q(r).p("growth.end")} over ${N} years. Each year's cash flow is multiplied by the discount factor 1 / (1 + WACC of ${Q(r).x("rate.wacc")})ᵗ:`, `Growth starts at ${Q(r).n("growth.start")} and slows to ${Q(r).n("growth.end")} over ${N} years. Cash you get later is worth less today, so the cash of year t is multiplied by 1 / (1 + WACC of ${Q(r).x("rate.wacc")})ᵗ:`],
        `<div style="overflow:auto"><table class="small"><thead><tr><th>Year</th><th class="num">Growth</th><th class="num">${L("FCFF", "Free cash (FCFF)")}</th><th class="num">${L("Discount factor", "What 1 is worth today")}</th><th class="num">${L("Present value", "Worth today")}</th></tr></thead><tbody>${rows}</tbody></table></div>`,
        sum,
        (() => { const f = `${big(last.fcff, c)} × (1 + long-run growth of ${Q(r).x("growth.end")}) / (WACC of ${Q(r).x("rate.wacc")} − ${Q(r).x("growth.end")}) ${tvEnd}`;
          return [`Terminal value at year ${N}: ${f} (${tvShare} of the total, which is why the long-run assumptions are critical).`, `Everything after year ${N}: ${f}. That is ${tvShare} of the total, which is why our guesses about the far future matter so much.`]; })(),
        ev, end,
      ])}
      ${sens}
      ${who("DCF is the main intrinsic-value method in investment-bank equity research, M&A fairness opinions and the CFA curriculum (see Rosenbaum & Pearl, Investment Banking: Valuation; McKinsey, Valuation).", "this is the main way analysts at big banks work out what a company is worth. It is also used to judge whether the price in a takeover is fair, and it is taught in the course for the CFA exam (books: Rosenbaum & Pearl, Investment Banking: Valuation; McKinsey, Valuation).")}
      ${mistakes(ERR)}
      ${quiz(["next year's cash flow is 100, WACC 9%, perpetual growth 3%. What is the business worth?", "next year's free cash is 100, it grows 3% a year forever, and the people who put in the money need 9% a year. What is the business worth?"], "100 / (0.09 − 0.03) = 1,667.")}`;
  } });

  LESSONS.push({ id: "comps", part: 2, eqs: [10], title: ["Comparable companies (\"trading comps\")", "Pricing a company like its neighbors: comparable companies (\"comps\")"], body(r) {
    const c = r.currency, d = D(r, 10);
    if (r.is_etf) return L.p("Comparable-company analysis values one company against its peers, so it does not apply to a fund. Select a company above.", "This method compares one company with similar ones, so it doesn't fit a fund. Pick a company above.", "small");
    return `${question("what would the shares be worth if the market priced the company in line with its peers?", "what would one share be worth if people paid as much for this company as for similar ones?")}
      ${formula("value per share = EPS × peer P/E          or   (EBITDA × peer EV/EBITDA − net debt) / shares          banks:  book value per share × peer P/B",
        [["EPS", "earnings per share", "earnings per share: the yearly profit belonging to one share"], ["P/E", "price ÷ earnings per share; \"peer\" denotes the median of comparable companies", "price ÷ yearly profit per share. \"Peer\" = the middle one of similar companies. Example: price 60, profit 4 per share: P/E 15"], ["EBITDA", "earnings before interest, tax, depreciation and amortization (a proxy for operating cash earnings)", "profit before interest, tax and wear and tear on what it owns (close to the cash the business earns)"], ["EV", "enterprise value = market value of the shares + net debt", "enterprise value: the price of all its shares together + its debt − its cash"], ["P/B", "price ÷ book value per share", "price ÷ book value (what the company owns minus what it owes, per share)"]])}
      ${example(r)}
      ${isNum(d.peer_pe) || isNum(d.peer_ev_ebitda) ? steps([
        isNum(d.peer_pe) ? [`Peers trade at a median P/E of <b>${num(d.peer_pe, 1)}</b>${isNum(d.pe) ? `, implying <b>${money(d.pe, c)}</b> per share for ${esc(r.symbol)}` : ""}.`, `For similar companies, people pay <b>${num(d.peer_pe, 1)}</b> times the yearly profit (the middle one)${isNum(d.pe) ? `. At that rate ${esc(r.symbol)} is worth <b>${money(d.pe, c)}</b> per share` : ""}.`] : "",
        isNum(d.peer_ev_ebitda) ? [`Peers trade at a median EV/EBITDA of <b>${num(d.peer_ev_ebitda, 1)}</b>${isNum(d.ev_ebitda) ? `, implying <b>${money(d.ev_ebitda, c)}</b> per share` : ""}.`, `For the whole business (debt included), they pay <b>${num(d.peer_ev_ebitda, 1)}</b> times the cash-like profit (EV/EBITDA)${isNum(d.ev_ebitda) ? `, which gives <b>${money(d.ev_ebitda, c)}</b> per share` : ""}.`] : "",
        isNum(d.peer_pb) && isNum(d.pb) ? [`Price-to-book (used for banks): the peer multiple of ${num(d.peer_pb, 2)}× book implies ${money(d.pb, c)} per share.`, `Price compared with book value (used for banks): similar ones cost ${num(d.peer_pb, 2)}× what they own minus what they owe, which gives ${money(d.pb, c)} per share.`] : "",
        isNum(V(r, 10)) ? [`The median of these, <b>${money(V(r, 10), c)}</b>, is the comparables value, against the current price of ${money(r.price, c)}.`, `The middle one of these, <b>${money(V(r, 10), c)}</b>, is the result of this method; today's price is ${money(r.price, c)}.`] : "",
      ]) : missing("Peer multiples are", "the prices of similar companies")}
      ${calc("comps", ["a P/E valuation", "a value from the P/E of similar companies"], [["e", ["Earnings per share", "Yearly profit per share"], 5, 0.1], ["pe", ["Peer P/E", "P/E of similar companies"], 18, 0.5], ["p", ["Current price", "Today's price"], 80, 1]])}
      ${who("\"trading comparables\" are used by investment banks to price IPOs, advise on mergers and set target prices in equity research.", "big banks use this method (\"trading comparables\") to set the price when a company first sells its shares to the public (an IPO), to advise on takeovers, and to set target prices for shares.")}
      ${mistakes([["Using peers that are not genuinely comparable.", "Comparing with companies that aren't really similar."], ["If the entire sector is overvalued, comparables indicate \"fair\" while everything is expensive, which is why DCF is used alongside.", "If the whole industry is too expensive, this method says \"fair\" although everything is expensive. That's why we also add up the future cash (DCF)."]])}
      ${quiz(["EPS is 4 and peers trade at 15 times earnings. What is the comparables value?", "a company earns 4 per share a year, and similar companies cost 15 times their yearly profit. What is one share worth by this method?"], "4 × 15 = 60 per share.")}`;
  } });
  CALCS.comps = (v) => { const val = v.e * v.pe; return `${L("Value", "Value")} = ${v.e} × ${v.pe} = <b>${num(val, 2)}</b> per share, ${pct(val / v.p - 1, 0, true)} ${L("relative to the price of", "compared with the price of")} ${v.p}.`; };

  LESSONS.push({ id: "othervalue", part: 2, eqs: [7, 8, 9, 37, 38, 39, 88], title: ["Alternative valuation models: dividends, residual income, profitability fade and implied cost of capital", "More ways to find the value: dividends, book value, fading profits, and what the price itself says"], body(r) {
    const c = r.currency, d7 = D(r, 7), v7 = V(r, 7), d8 = D(r, 8), v8 = V(r, 8), d9 = D(r, 9), dp9 = dupont(r), d37 = D(r, 37), v37 = V(r, 37), icc = V(r, 39), d39 = D(r, 39), d88 = D(r, 88), fit88 = (EQ(r, 88).note || "").match(/fit over (\d+) companies, R² ([\d.]+)/), e38 = V(r, 38), re = V(r, 16);
    if (r.is_etf) return L.p("These models use a company's dividends, book value and earnings, so they do not apply to a fund. Select a company above.", "These methods read a company's dividends, book value and profits, so they don't fit a fund. Pick a company above.", "small");
    const nt = (n) => noteOf(r, n, ["not used", "not used"]);
    // residual income, recomputed step by step from the stored inputs (same math as the engine)
    let riRows = "", riCheck = null;
    if (isNum(d8.book_per_share) && isNum(d8.cost_equity)) {
      let b = d8.book_per_share, pv = 0, ri = 0;
      const rho = d8.fade || 0.62, rr = d8.cost_equity, rows = [];
      for (let t = 1; t <= 12; t++) {
        const roe = d8.roe_long_run + Math.pow(rho, t) * (d8.roe_now - d8.roe_long_run);
        ri = (roe - rr) * b;
        const p = ri / Math.pow(1 + rr, t);
        pv += p;
        if (t <= 5) rows.push(`<tr><td>${t}</td><td class="num">${money(b, c)}</td><td class="num">${pct(roe, 1)}</td><td class="num">${money(ri, c)}</td><td class="num">${money(p, c)}</td></tr>`);
        b += roe * b * (1 - d8.payout);
      }
      const term = ri * rho / (1 + rr - rho) / Math.pow(1 + rr, 12);
      riCheck = { pv, term, total: d8.book_per_share + pv + term };
      riRows = `<div style="overflow:auto"><table class="small"><thead><tr><th>Year</th><th class="num">${L("Opening book value", "Book value at the start")}</th><th class="num">${L("ROE", "Return on it (ROE)")}</th><th class="num">${L("Residual income", "Extra profit")}</th><th class="num">${L("Present value", "Worth today")}</th></tr></thead><tbody>${rows.join("")}</tbody></table></div>`;
    }
    const cut = isNum(d8.roe_now) && isNum(d9.roe_avg_equity) && Math.abs(d8.roe_now - d9.roe_avg_equity) > 1e-6 ? [`, counted here as ${pct(d8.roe_now, 0)} (the limit of this method)`, `, counted here as ${pct(d8.roe_now, 0)} (the limit of this method)`] : ["", ""];
    const dp = isNum(d7.dividend_per_share) ? { d0: money(d7.dividend_per_share, c), d1: money(d7.dividend_per_share * (1 + d7.growth), c) } : null;
    return `${question("DCF is not the only approach. What do dividends, book value and the current price itself imply?", "adding up future cash isn't the only way. What do dividends, book value and today's price itself tell us?")}
      ${formula("dividend model:  P₀ = D₁ / (r − g)          residual income:  V₀ = B₀ + Σ (ROEₜ − r)·Bₜ₋₁ / (1 + r)ᵗ          profit fade:  ROEₜ = ROE* + 0.62ᵗ·(ROE₀ − ROE*)          DuPont:  ROE = margin × turnover × leverage          implied cost of capital:  the r that makes V₀(r) = price          banks and insurers:  value = book value × e^(a + b × ROE)",
        [["D₁", "next year's dividend per share", "the dividend you get for one share next year"], ["r", `cost of equity from the CAPM (${lref("capm")})`, `the yearly return shareholders need (${lref("capm")})`], ["g", "perpetual dividend growth", "how much the dividend grows a year, forever"], ["B", "book value per share (paid-in capital plus retained earnings)", "book value per share: what shareholders put in, plus the profits the company kept"], ["ROE", "return on equity = net profit ÷ book value", "return on equity: the yearly profit ÷ that book value. Example: profit 15 on a book value of 100 = 15%"], ["ROE*", "long-run ROE of comparable companies; high profitability attracts competition, so ROE reverts toward it", "the usual ROE of similar companies in the long run. High profits attract competitors, so a company's ROE slowly moves toward it"], ["a, b", "fitted across this market's listed banks and insurers: what the market pays per unit of book value at each ROE (Eq 88)", "two numbers found from this market's own banks and insurers: how much people pay for each 1 of book value, for each level of ROE (Eq 88)"]])}
      ${example(r)}
      ${steps([
        dp9 ? (() => { const deep = dp9.multiplier > 8, rich = dp9.margin > 0.2;
          const basis = dp9.assets ? ["Assets and equity are averages of the last two year-ends.", "What it owns and what belongs to shareholders are the average of the last two year-ends."] : dp9.equity ? ["Equity is the average of the last two year-ends; assets are the year-end figure, because the earlier year is missing.", "What belongs to shareholders is the average of the last two year-ends; what it owns is the year-end figure, because the earlier year is missing."]
            : ["Assets and equity are year-end figures, because the earlier year is missing.", "What it owns and what belongs to shareholders are year-end figures, because the earlier year is missing."];
          return [`DuPont analysis (Eq 9): net margin ${pct(dp9.margin, 1)} × asset turnover ${num(dp9.turnover, 2)} × equity multiplier ${num(dp9.multiplier, 2)} = ROE of ${Q(r).p("roe.avg")}. ${basis[0]} ${deep ? "The high equity multiplier indicates high leverage, normal for banks." : rich ? "Most of it is attributable to a high profit margin." : ""}`,
            `Where does its return come from? (DuPont, Eq 9) Of each 100 of sales it keeps ${pct(dp9.margin, 1)} as profit × for each 1 it owns it sells ${num(dp9.turnover, 2)} a year × for each 1 of shareholders' money it owns ${num(dp9.multiplier, 2)} = ROE of ${Q(r).n("roe.avg")}. ${basis[1]} ${deep ? "The last number is high: it works with a lot of borrowed money, which is normal for banks." : rich ? "Most of it comes from keeping a big part of its sales as profit." : ""}`]; })() : "",
        lastRoe(r).below ? ["Return on equity and DuPont (Eq 9): not meaningful, because shareholders' equity is negative.", "Its return on shareholders' money (DuPont, Eq 9): a number without meaning here, because the company owes more than it owns."] : "",
        isNum(V(r, 9)) && isNum(d9.payout) ? (() => { const w = window.SIMPLE.tooFast(V(r, 9));
          return [`Sustainable growth (Eq 9) = ROE × (1 − payout ratio) = ${Q(r).p("roe.avg")} × (1 − ${pct(d9.payout, 0)}) = ${Q(r).p("growth.kept")}.${w[0]}`, `How fast can it grow with only the profit it keeps? (Eq 9) ROE × (1 − the part paid out) = ${Q(r).n("roe.avg")} × (1 − ${pct(d9.payout, 0)}) = ${Q(r).n("growth.kept")}.${w[1]}`]; })() : "",
        isNum(v37) && isNum(d37.roe_now) ? (() => { const f = `${Q(r).x("roe.peer")} + 0.62⁵ × (${Q(r).x("roe.avg")} − ${Q(r).x("roe.peer")}) = <b>${pct(d37.roe_in_5y, 1)}</b>`;
          return [`Profitability fade (Eq 37): ROE ${Q(r).p("roe.avg")}, ROE* = ${Q(r).p("roe.peer")}. In 5 years: ${f}.`, `Profits fade toward normal (Eq 37): its ROE is ${Q(r).n("roe.avg")} and ROE* = ${Q(r).n("roe.peer")}. In 5 years we expect ${f}.`]; })() : "",
        isNum(v7) && dp ? (() => { const f = (i) => `${dp.d1} / (${Q(r)[i]("rate.equity")} − ${Q(r).x("growth.dividend")}) = <b>${money(v7, c)}</b>`;
          return [`Dividend discount model (Eq 7): current dividend ${dp.d0}, growing at ${Q(r).p("growth.dividend")} → D₁ = ${dp.d1}. Value = ${f("p")}.`, `Value from the dividends (Eq 7): this year's dividend is ${dp.d0} and grows by ${Q(r).n("growth.dividend")}, so next year's is D₁ = ${dp.d1}. Value = ${f("n")}.`]; })() : [`Dividend discount model (Eq 7): ${nt(7)[0]}.`, `Value from the dividends (Eq 7): ${nt(7)[1]}.`],
        isNum(v8) && riCheck ? `${L(`Residual income (Eq 8): starting from book value B₀ = ${money(d8.book_per_share, c)}, each year adds the profit in excess of shareholders' required return, (ROE − ${Q(r).p("rate.equity")}) × B, with ROE fading from ${Q(r).p("roe.avg")}${cut[0]} toward ${Q(r).p("roe.peer")} and ${pct(1 - d8.payout, 0)} of earnings retained:`,
            `Value from book value plus extra profits (residual income, Eq 8): start from what the company owns minus what it owes, B₀ = ${money(d8.book_per_share, c)} per share. Each year add only the profit above what shareholders need, (ROE − ${Q(r).n("rate.equity")}) × B. Its ROE slowly moves from ${Q(r).n("roe.avg")}${cut[1]} toward ${Q(r).n("roe.peer")}, and it keeps ${pct(1 - d8.payout, 0)} of its profits:`)}${riRows}${L(`Years 1–12 add <b>${money(riCheck.pv, c)}</b>; the residual after year 12 adds ${money(riCheck.term, c)}.`, `Years 1–12 add <b>${money(riCheck.pv, c)}</b>; everything after year 12 adds ${money(riCheck.term, c)}.`)} Value = ${money(d8.book_per_share, c)} + ${money(riCheck.pv, c)} + ${money(riCheck.term, c)} = <b>${money(v8, c)}</b> per share, ${L("against the current price of", "against today's")} ${money(r.price, c)}.` : [`Residual income (Eq 8): ${nt(8)[0]}.`, `Value from book value plus extra profits (residual income, Eq 8): ${nt(8)[1]}.`],
        isNum(e38) ? [`Next year's earnings, forecast cross-sectionally from size, dividends and past profitability (Eq 38): <b>${big(e38, c)}</b>.`, `Next year's profit, guessed from patterns across all companies (their size, dividends and past profits; Eq 38): <b>${big(e38, c)}</b>.`] : "",
        isNum(icc) && isNum(re) ? [`Implied cost of capital (Eq 39): the return that equates the residual-income value with the current price is ${Q(r).p("rate.price")}, against ${Q(r).p("rate.equity")}. ${d39.spread_vs_cost_of_equity < -0.01 ? "Investors currently accept less than the CAPM requires, so the stock appears expensive (or the market expects higher earnings than the model)." : d39.spread_vs_cost_of_equity > 0.01 ? `Investors currently receive more than the CAPM requires, so the stock appears cheap (or the market expects earnings to decline).${window.METRICS.notBelieved(r) ? ` ${window.METRICS.wildWhy(r)[0]}.` : ""}` : "Close to the CAPM requirement: fairly priced on this measure."}`,
          `Now turn it around (Eq 39): which yearly return makes this value equal to today's price? ${Q(r).n("rate.price")}, against ${Q(r).n("rate.equity")}. ${d39.spread_vs_cost_of_equity < -0.01 ? "People who buy today accept less than what is fair, so the stock looks expensive (or the market expects higher profits than we do)." : d39.spread_vs_cost_of_equity > 0.01 ? `People who buy today get more than what is fair, so the stock looks cheap (or the market expects its profits to fall).${window.METRICS.notBelieved(r) ? ` ${window.METRICS.wildWhy(r)[1]}.` : ""}` : "That is about what is fair, so by this measure the price is about right."}`] : "",
        isNum(V(r, 88)) && isNum(d88.value_per_share) ? (() => { const f = `${money(d88.value_per_share / V(r, 88), c)} × ${num(V(r, 88), 3)} = <b>${money(d88.value_per_share, c)}</b>`;
          return [`Warranted price-to-book for banks and insurers (Eq 88): at a ROE of ${Q(r).p("roe.avg")} the market pays e^(a + b × ROE) = ${num(V(r, 88), 3)} times book value${fit88 ? `, fitted over ${fit88[1]} companies (R² ${fit88[2]})` : ""}. Value per share = book value × that = ${f}.`,
            `Value of a bank or insurer (Eq 88): with a ROE of ${Q(r).n("roe.avg")}, people in this market pay e^(a + b × ROE) = ${num(V(r, 88), 3)} times book value${fit88 ? ` (found from ${fit88[1]} companies; R² ${fit88[2]}, where 1 is a perfect fit)` : ""}. One share = book value × that = ${f}.`]; })()
          : [`Warranted price-to-book (Eq 88): not used for this company: ${nt(88)[0]}. <span class="eg">Example: a bank with a ROE at which the market pays 0.8 times book value, and book value of 50 per share, is worth 0.8 × 50 = 40 per share.</span>`, `Value of a bank or insurer (Eq 88): not used for this company. ${nt(88)[1]}. <span class="eg">Example: people pay 0.8 times book value for a bank that earns this much, and its book value is 50 per share: 0.8 × 50 = 40 per share.</span>`],
      ])}
      ${calc("gordon", ["the dividend discount model", "a value from the dividends"], [["d", ["Current annual dividend", "Dividend this year"], isNum(d7.dividend_per_share) ? +d7.dividend_per_share.toFixed(2) : 2, 0.1], ["r", ["Required return (%)", "Yearly return you need (%)"], isNum(re) ? +(re * 100).toFixed(1) : 8, 0.25], ["g", ["Perpetual growth (%)", "Growth of the dividend, forever (%)"], isNum(d7.growth) ? +(d7.growth * 100).toFixed(1) : 3, 0.25]])}
      ${who("sell-side analysts value banks and insurers with residual income; the dividend model is used for utilities and REITs; profitability fade rates are central to UBS's HOLT framework and McKinsey's valuation work; implied cost of capital (Gebhardt, Lee & Swaminathan 2001) is used by strategists to gauge expected returns.", "analysts at banks use residual income to value other banks and insurers; the dividend method is used for water and power companies and for property funds (REITs), because they pay steady dividends; how fast profits fade is a key part of UBS's HOLT system and of McKinsey's valuation work; experts use the return hidden in the price (Gebhardt, Lee & Swaminathan 2001) to judge what shares may earn.")}
      ${mistakes([["Applying the dividend model to a company with a low payout ratio.", "Using the dividend method for a company that pays out only a little of its profit."], ["Allowing growth to approach the required return in P = D₁ / (r − g): the value diverges.", "Letting the growth come close to the return you need in P = D₁ / (r − g): you divide by almost nothing, and the value shoots up without limit."]])}
      ${quiz(["book value 50 per share, ROE 15% in perpetuity, required return 10%, no growth in book value. What is the residual-income value?", "book value is 50 per share, the company earns 15% on it a year forever, shareholders need 10%, and the book value doesn't grow. What is one share worth?"], ["50 + (0.15 − 0.10) × 50 / 0.10 = 50 + 25 = 75.", "50 + (0.15 − 0.10) × 50 / 0.10 = 50 + 25 = 75: the book value, plus the extra profits."])}`;
  } });
  CALCS.gordon = (v) => {
    const r = v.r / 100, g = v.g / 100;
    if (r - g <= 0.005) return `<span class="flag">${L("The required return must exceed the growth rate: the formula divides by r − g.", "The return you need must stay above the growth: the formula divides by r − g.")}</span>`;
    const d1 = v.d * (1 + g), val = d1 / (r - g), val2 = v.d * (1 + g - 0.01) / (r - g + 0.01);      // one point less, next year's dividend included
    return `D₁ = ${num(v.d, 2)} × (1 + ${num(g, 3)}) = ${num(d1, 2)}; value = ${num(d1, 2)} / (${num(r, 3)} − ${num(g, 3)}) = <b>${num(val, 2)}</b>. ${L("Growth lower by 1 percentage point gives", "With 1 point less growth it is only")} ${num(val2, 2)} (${pct(val2 / val - 1, 0, true)}).`;
  };

  LESSONS.push({ id: "health", part: 2, eqs: [11, 12, 83], title: ["Financial health: Piotroski F-score, Altman Z-score and Moody's KMV", "Is the company healthy? Three famous tests (Piotroski, Altman and Moody's KMV)"], body(r) {
    if (r.is_etf) return L.p("These tests use a company's financial statements, so they do not apply to a fund. Select a company above.", "These checks read a company's accounts, so they don't fit a fund. Pick a company above.", "small");
    const p = D(r, 11), z = EQ(r, 12), k = D(r, 83), dd = V(r, 83), c = r.currency;
    const TEST = { roa_positive: ["positive return on assets", "it made a profit"], cfo_positive: ["positive operating cash flow", "the business brought in cash"], roa_improving: ["return on assets improved", "it earned more on what it owns than a year ago"], cfo_exceeds_net_income: ["operating cash flow exceeds net income (earnings quality)", "it brought in more cash than the profit it reported (a good sign)"], leverage_falling: ["leverage declined", "it has less debt for its size than a year ago"], current_ratio_rising: ["current ratio improved (short-term liquidity)", "it can pay its bills of the next year more easily than a year ago"], no_new_shares: ["no new shares issued", "it made no new shares"], gross_margin_rising: ["gross margin improved", "it keeps more of its sales after the cost of making its products"], asset_turnover_rising: ["asset turnover improved", "it sells more for each 1 it owns"] };
    const ZONE = { safe: ["safe zone", "safe zone"], gray: ["gray zone", "gray zone (unclear)"], distress: ["distress zone", "danger zone"] }, zn = ZONE[(z.detail || {}).zone] || [esc((z.detail || {}).zone || ""), esc((z.detail || {}).zone || "")];
    const xT = (key) => (TEST[key] ? L(...TEST[key]) : esc(key.replace(/_/g, " ")));
    const ddNote = noteOf(r, 83, ["Distance to default is not available for this stock.", "We don't have this safety distance for this stock."]), zNote = noteOf(r, 12, ["Not available.", "We don't have it."]);
    return `${question("what is the probability that the company encounters financial distress?", "could this company get into money trouble?")}
      ${L.p("<b>Piotroski F-score (Eq 11):</b> nine binary tests comparing the latest financial statements with the prior year.", "<b>Piotroski F-score (Eq 11):</b> 9 yes-or-no questions that compare the latest accounts with the year before.", "small")}
      ${Object.keys(p).length ? `<ul class="small">${Object.entries(p).map(([key, x]) => `<li>${x ? "✅" : x === false || x === 0 ? "❌" : "–"} ${xT(key)}</li>`).join("")}</ul><p class="small">Score: <b>${V(r, 11)}</b> of 9 passed (8–9 strong, 0–2 weak).</p>` : missing("The Piotroski tests are", "these 9 answers")}
      ${formula("Altman Z″ = 6.56·X₁ + 3.26·X₂ + 6.72·X₃ + 1.05·X₄",
        [["X₁", "working capital ÷ total assets", "money for the bills of the next year (what it can turn into cash soon minus what it must pay soon) ÷ everything it owns"], ["X₂", "retained earnings ÷ total assets", "profits kept in the company over the years ÷ everything it owns"], ["X₃", "operating profit ÷ total assets", "operating profit ÷ everything it owns"], ["X₄", "book equity ÷ total liabilities", "what belongs to shareholders ÷ everything it owes"], ["zones", "above 2.6 safe, 1.1–2.6 gray, below 1.1 distress", "above 2.6 safe, 1.1–2.6 unclear, below 1.1 danger"]])}
      <p class="small">${z.status === "used" ? `${esc(r.symbol)}: Z = <b>${num(z.value, 2)}</b>, ${L(...zn)} (Eq 12).` : L(...zNote)}</p>
      ${formula("E = V·N(d₁) − F·e^(−rT)·N(d₂)      σ_E·E = N(d₁)·σ_V·V      DD = [ln(V/F) + (r − σ_V²/2)T] / (σ_V·√T)      PD = N(−DD)",
        [["E", "market value of equity", "what all its shares cost together"], ["V", "market value of the firm's assets (unobserved; solved for)", "what the whole company is worth (nobody can see this number, so we solve for it)"], ["F", "debt", "its debt"], ["σ_E, σ_V", "volatility of the equity and of the assets", "how much the share price swings, and how much the value of the whole company swings"], ["N()", "cumulative standard normal distribution", "the chance given by the bell curve"], ["DD", "distance to default, in standard deviations", "distance to default: how many usual yearly swings away it is from failing to pay its debts (more = safer)"], ["PD", "probability of default", "the chance that it fails to pay within the year"]])}
      ${isNum(dd) ? steps([
        [`Equity is a residual claim after debt is repaid, equivalent to a call option on the firm's assets with strike price F (Merton 1974).`, `Shareholders own what is left after the debt F is paid. That works like an option: a right to take the company by paying off the debt (Merton 1974).`],
        [`Inputs: E = ${big(k.equity_value, c)}, σ_E = ${Q(r).p("vol.year")}, F = ${big(k.debt, c)}, r = risk-free rate, T = 1 year.`, `What we put in: all shares cost E = ${big(k.equity_value, c)}, the share price swings σ_E = ${Q(r).n("vol.year")}, the debt is F = ${big(k.debt, c)}, r = the return without risk, T = 1 year.`],
        [`Solving the two equations gives V = <b>${big(k.asset_value, c)}</b> and σ_V = <b>${pct(k.asset_volatility, 1)}</b>.`, `Solving the two equations: the whole company is worth V = <b>${big(k.asset_value, c)}</b>, and that value swings σ_V = <b>${pct(k.asset_volatility, 1)}</b> a year.`],
        [`DD = <b>${num(dd, 2)}</b>: the asset value would have to decline by ${num(dd, 1)} standard deviations to fall below the debt.`, `DD = <b>${num(dd, 2)}</b>: the company's value would have to fall by ${num(dd, 1)} usual yearly swings before it is worth less than its debt.`],
        [`PD = N(−${num(dd, 2)}) = <b>${k.default_probability_1y < 0.0001 ? "under 0.01%" : pct(k.default_probability_1y, 2)}</b>: probability of default within a year (Eq 83; an approximate risk-neutral figure; Moody's calibrates its own to historical default rates).`, `The chance that it fails to pay its debts within a year: PD = N(−${num(dd, 2)}) = <b>${k.default_probability_1y < 0.0001 ? "under 0.01%" : pct(k.default_probability_1y, 2)}</b> (Eq 83). It is a rough number; Moody's adjusts its own version to how often companies really failed in the past.`],
      ]) : `<p class="small">${L(...ddNote)}</p>`}
      ${who("Piotroski's score is a popular screen at asset managers; banks and credit analysts have used Altman's Z since 1968; Moody's KMV Expected Default Frequency is built on the Merton model.", "firms that manage other people's money often use Piotroski's score to filter stocks; banks and people who judge loans have used Altman's Z since 1968; Moody's, which rates how safe debts are, built its KMV system on the Merton model.")}
      ${mistakes([["Applying Altman or KMV to banks and insurers: the models are not valid there, which is why the site marks them \"not applicable\".", "Using Altman or KMV for banks and insurers: they don't fit, which is why this site doesn't use them there."], ["Ignoring a distress signal because the valuation looks low: low valuations and distress often coincide.", "Ignoring a danger sign because the share looks cheap: cheap and in trouble often go together."]])}
      ${quiz(["what does a distance to default of 3 approximately imply?", "a company has a distance to default of 3. What does that mean, roughly?"], ["The asset value would have to decline by 3 standard deviations to fall below the debt; under a normal distribution the probability is about 0.13% in a year.", "The company's value would have to fall by 3 usual yearly swings before it is worth less than its debt. By the bell curve, the chance of that is about 0.13% in a year."])}`;
  } });

  LESSONS.push({ id: "quality", part: 2, eqs: [13, 14, 42, 43, 75, 76], title: ["Earnings quality: accounting red flags", "Are the profits real? Warning signs that professionals check in the accounts"], body(r) {
    if (r.is_etf) return L.p("These tests use a company's financial statements, so they do not apply to a fund. Select a company above.", "These checks read a company's accounts, so they don't fit a fund. Pick a company above.", "small");
    const m = V(r, 13), comps = D(r, 13).components || {}, acc = V(r, 42), gpa = V(r, 43), sue = V(r, 14), iss = V(r, 75), gr = V(r, 76), d76 = D(r, 76);
    const B = [["DSRI", 0.92, "receivables growing faster than sales", "customers owe it more money, compared with its sales"], ["GMI", 0.528, "deteriorating gross margin", "it keeps less of its sales after the cost of making its products"], ["AQI", 0.404, "a rising share of intangible, hard-to-verify assets", "more things on its books whose value is hard to check"], ["SGI", 0.892, "sales growth (fast growers face pressure to meet expectations)", "how fast its sales grow (fast growers are under pressure to keep it up)"], ["DEPI", 0.115, "slower depreciation (inflates earnings)", "it writes off its machines more slowly, which makes profit look better"], ["SGAI", -0.172, "overheads relative to sales", "office and selling costs, compared with its sales"], ["TATA", 4.679, "earnings not backed by cash", "profit that hasn't come in as cash"], ["LVGI", -0.327, "rising leverage", "more debt than before"]];
    const rows = B.map(([k, w, t, tp]) => isNum(comps[k]) ? `<tr><td>${k}</td><td class="small">${L(t, tp)}</td><td class="num">${num(comps[k], 3)}</td><td class="num">${num(w, 3)}</td><td class="num">${num(w * comps[k], 3)}</td></tr>` : "").join("");
    const n13 = noteOf(r, 13), n14 = noteOf(r, 14);
    return `${question("are reported earnings backed by cash, and is their improvement genuine?", "are the reported profits backed by real cash, and are they really getting better?")}
      ${formula("Beneish M = −4.84 + 0.92·DSRI + 0.528·GMI + 0.404·AQI + 0.892·SGI + 0.115·DEPI − 0.172·SGAI + 4.679·TATA − 0.327·LVGI   (flag if M > −1.78)          accruals = (profit − operating cash flow) / assets          gross profitability = gross profit / assets          net issuance = ln(shares now / shares a year ago)",
        [["each index", "current-year ratio ÷ prior-year ratio (1 = unchanged)", "this year's number ÷ last year's (1 = no change)"], ["accruals", "the non-cash component of earnings; high accruals tend to reverse", "the part of the profit that hasn't come in as cash yet; a lot of it often disappears again"], ["SUE", "standardized unexpected earnings: (EPS − EPS a year earlier − usual change) / usual variation", "how surprising the latest profit is: (profit per share − the same a year earlier − the usual change) / how much it usually varies"]])}
      ${example(r)}
      ${isNum(m) && rows ? `<div style="overflow:auto"><table class="small"><thead><tr><th>${L("Index", "Name")}</th><th>${L("Indicator", "What it checks")}</th><th class="num">Value</th><th class="num">${L("Coefficient", "Weight")}</th><th class="num">${L("Contribution", "Weight × value")}</th></tr></thead><tbody>${rows}</tbody></table></div>
        ${L.p(`M = −4.84 + the sum of the last column = <b>${num(m, 2)}</b> (Eq 13). ${m > -1.78 ? "Above −1.78: <b>flagged</b>. Grounds for a close reading of the accounts, not evidence of wrongdoing." : "Below −1.78: no manipulation flag."}`, `M = −4.84 + the last column added up = <b>${num(m, 2)}</b> (Eq 13). ${m > -1.78 ? "That is above −1.78, so there is a <b>warning</b>. It is a reason to read the accounts carefully, not proof that anything is wrong." : "That is below −1.78: no warning."}`, "small")}` : `<p class="small">${L(`Beneish M-score: ${n13[0]}.`, `Beneish M-score (a test for dressed-up profits): ${n13[1]}.`)}</p>`}
      ${steps([
        isNum(acc) ? [`Accruals (Eq 42) = <b>${pct(acc, 1)}</b> of assets. ${acc < 0 ? "Operating cash flow exceeds reported earnings: a positive sign." : acc > 0.05 ? "Earnings substantially exceed cash flow: a warning sign (such earnings tend to reverse)." : "Earnings and cash flow are broadly consistent."}`, `Profit that isn't cash yet (accruals, Eq 42) = <b>${pct(acc, 1)}</b> of what it owns. ${acc < 0 ? "More cash came in than the profit it reported: a good sign." : acc > 0.05 ? "The profit is far ahead of the cash: a warning sign (such profits tend to fall back)." : "Profit and cash roughly match."}`] : "",
        isNum(gpa) ? [`Gross profitability (Eq 43) = gross profit / assets = <b>${pct(gpa, 1)}</b>. Higher is better; it is among the most robust quality measures in the literature.`, `Gross profit for its size (Eq 43) = gross profit / everything it owns = <b>${pct(gpa, 1)}</b>. Higher is better; in research it is one of the most reliable signs of a good business.`] : "",
        isNum(sue) ? [`Earnings surprise (Eq 14): <b>${num(sue, 2)}</b> standard deviations. ${sue > 1 ? "A clearly positive surprise; prices often continue to drift upward for weeks." : sue < -1 ? "A clearly negative surprise; prices often continue to drift downward." : "No material surprise."}`, `How surprising were its latest profits? (Eq 14): <b>${num(sue, 2)}</b> times the usual variation. ${sue > 1 ? "A clearly good surprise; after one, prices often keep rising for weeks." : sue < -1 ? "A clearly bad surprise; after one, prices often keep falling." : "No big surprise."}`] : [`Earnings surprise (Eq 14): ${n14[0]}.`, `How surprising were its latest profits? (Eq 14): ${n14[1]}.`],
        isNum(iss) ? [`Net share issuance (Eq 75) = <b>${pct(iss, 1, true)}</b>. ${iss < -0.005 ? "The company repurchased shares, which usually signals confidence." : iss > 0.02 ? "New shares were issued; issuers have historically underperformed." : "Little change in the share count."}`, `Change in its number of shares (Eq 75) = <b>${pct(iss, 1, true)}</b>. ${iss < -0.005 ? "It bought back its own shares, which usually means its managers are confident." : iss > 0.02 ? "It made new shares; companies that do this have usually done worse later." : "Hardly any change."}`] : "",
        isNum(gr) ? [`Growth (Eq 76): revenue ${Q(r).p("growth.sales")}${isNum(d76.earnings_growth) ? `, earnings ${pct(d76.earnings_growth, 1, true)}` : ""}${isNum(d76.margin_change) ? `, margin ${pct(d76.margin_change, 1, true)} points` : ""}.`, `Growth (Eq 76): sales ${Q(r).n("growth.sales")}${isNum(d76.earnings_growth) ? `, profit ${pct(d76.earnings_growth, 1, true)}` : ""}${isNum(d76.margin_change) ? `, the part of its sales it keeps as profit ${pct(d76.margin_change, 1, true)} points` : ""}.`] : "",
      ])}
      ${calc("accruals", ["the accruals check", "is the profit backed by cash?"], [["ni", ["Net income", "Profit"], 100, 10], ["cfo", ["Operating cash flow", "Cash the business brought in"], 120, 10], ["ta", ["Total assets", "Everything it owns"], 1000, 50]])}
      ${who("the Beneish model is used by forensic accountants and short sellers (Cornell students flagged Enron with it in 1998); accruals (Sloan 1996), gross profitability (Novy-Marx 2013) and issuance (Pontiff & Woodgate 2008) are quality factors used by quant managers; earnings surprises drive \"post-earnings drift\" strategies (Bernard & Thomas 1989).", "accounting detectives and short sellers (people who bet on a fall) use the Beneish test; with it, students at Cornell University raised a warning about Enron in 1998, a company that later collapsed. Computer-driven funds use the other three: profit without cash (Sloan 1996), gross profit for its size (Novy-Marx 2013) and new shares (Pontiff & Woodgate 2008). Some traders buy after good surprises, because prices keep drifting (Bernard & Thomas 1989).")}
      ${mistakes([["Treating a red flag as proof; it is grounds for a close reading of the accounts.", "Treating a warning as proof. It is a reason to read the accounts carefully."], ["Welcoming earnings growth that is not matched by cash flow.", "Being happy about growing profits when the cash doesn't grow with them."]])}
      ${quiz(["net income is 100 and operating cash flow is 40, with assets of 1,000. What are the accruals?", "a company reports a profit of 100, but only 40 came in as cash. It owns 1,000. How big is the part that isn't cash?"], ["(100 − 40) / 1,000 = 6% of assets: earnings substantially exceed cash flow, a warning sign.", "(100 − 40) / 1,000 = 6% of what it owns: the profit is far ahead of the cash, a warning sign."])}`;
  } });
  CALCS.accruals = (v) => {
    const a = (v.ni - v.cfo) / Math.max(v.ta, 1);
    return `${L("Accruals", "Profit that isn't cash yet")} = (${v.ni} − ${v.cfo}) / ${v.ta} = <b>${pct(a, 1)}</b>: ${a < 0 ? L("cash flow exceeds earnings, a positive sign", "more cash than profit, a good sign") : a > 0.05 ? L("earnings substantially exceed cash flow, a warning sign", "profit far ahead of cash, a warning sign") : L("earnings and cash flow are broadly consistent", "profit and cash roughly match")}.`;
  };

  // ============================== Part 4: expected return and signals
  LESSONS.push({ id: "factors", part: 3, eqs: [17, 36, 86], title: ["Factor models and risk decomposition (Fama-French, MSCI Barra)", "What moves it? Investing styles, and the part of the risk you can remove"], body(r) {
    const d17 = D(r, 17), lo = d17.loadings || {}, rs = r.risk_split || {}, iv = V(r, 36);
    const NAMES = { MKT: ["the market", "the whole market"], SMB: ["small-cap stocks", "small companies"], HML: ["value stocks (high book-to-market)", "cheap companies (called value)"], RMW: ["highly profitable companies", "companies with high profits"], CMA: ["companies that invest conservatively", "companies that spend little on expanding"], WML: ["past-year winners (momentum)", "stocks that rose most over the last year (momentum)"], Mom: ["past-year winners (momentum)", "stocks that rose most over the last year (momentum)"] };
    const like = (x) => (Math.abs(x) < 0.1 ? ["shows little exposure to", "it behaves little like"] : x > 0 ? ["behaves like", "it behaves like"] : ["behaves inversely to", "it behaves the opposite way to"]);
    return `${question(`which systematic styles drive this ${kind(r)}, and what share of its risk is diversifiable?`, `which big "styles" move this ${kind(r)}, and how much of its risk can you remove by spreading your money?`)}
      ${formula("Rᵢ − r_f = α + b·MKT + s·SMB + h·HML + r·RMW + c·CMA + m·WML + ε          specific risk share = 1 − R²",
        [["MKT, SMB, …", "returns of the market and five well-known style factors", "the returns of six well-known groups: the whole market, small companies, cheap companies, companies with high profits, companies that spend little on expanding, and recent winners"], ["b, s, h, …", "factor loadings: sensitivity to each factor", "loadings: how much it behaves like each group"], ["ε", "residual: company-specific return", "what is left: news about this company alone"], ["R²", "share of return variance explained by the factors", "the part of its ups and downs that the groups explain"]])}
      ${example(r)}
      ${Object.keys(lo).length ? steps(Object.entries(lo).filter(([k]) => k !== "alpha").map(([k, x]) => { const nm = NAMES[k] || [esc(k), esc(k)], mv = k === "MKT" ? num(10 * x, 1) : null;
        return [`${esc(k)} loading ${k === "MKT" ? Q(r).p("beta.six") : `<b>${num(x, 2)}</b>`}: ${like(x)[0]} ${nm[0]}${mv ? ` (a 10% market move corresponds to about ${mv}%)` : ""}.`, `${esc(k)}: ${k === "MKT" ? Q(r).n("beta.six") : `<b>${num(x, 2)}</b>`}, so ${like(x)[1]} ${nm[1]}${mv ? ` (when the market moves 10%, it moves about ${mv}%)` : ""}.`]; })) : missing("Factor loadings are", "these style numbers")}
      ${betaTable(r, "factors")}
      ${isNum(rs.systematic) ? steps([
        [`The market${rs.model === "factor model" ? " and these styles" : ""} explain R² = <b>${pct(rs.systematic, 0)}</b> of its return variance (Eq 86); this systematic component cannot be diversified away.`, `The whole market${rs.model === "factor model" ? " and these styles" : ""} explain R² = <b>${pct(rs.systematic, 0)}</b> of its ups and downs (Eq 86). You can't get rid of that part by owning more stocks.`],
        [`The remaining <b>${pct(rs.specific, 0)}</b> is specific to ${esc(r.symbol)}${isNum(iv) ? `, equivalent to idiosyncratic volatility (Eq 36) of ${Q(r).p("vol.own")}` : ""}. In a portfolio of 20–30 different holdings, most of this component diversifies away (${lref("diversify")}).`, `The other <b>${pct(rs.specific, 0)}</b> belongs to ${esc(r.symbol)} alone${isNum(iv) ? `; by itself it would swing (Eq 36) ${Q(r).n("vol.own")}` : ""}. If you own 20–30 different things, most of this part cancels out (${lref("diversify")}).`],
      ]) : ""}
      ${who("Fama-French factors (Eugene Fama, Nobel Prize 2013) are the basis of factor investing at Dimensional Fund Advisors and AQR. MSCI Barra's risk models, used across the asset-management industry, split risk into factor and specific components in the same way.", "the Fama-French styles (Eugene Fama, Nobel Prize 2013) are the basis of how the fund companies Dimensional Fund Advisors and AQR invest. MSCI Barra's risk models, used by many companies that manage money, split risk in the same way: a part from the styles and a part from the company itself.")}
      ${mistakes([["Assuming that 5 technology stocks are diversified: they share the same style risk.", "Thinking 5 technology stocks are a good mix: they all swing with the same style."], ["Chasing a style after a year of strong performance.", "Buying a style because it did well for a year."]])}
      ${quiz(["R² is 30%. What share of the stock's variance could diversification remove?", "R² is 30%. How much of the stock's ups and downs could you remove by owning many different stocks?"], ["Up to the idiosyncratic 70% (in variance terms); the 30% systematic component remains.", "Up to the 70% that belongs to the company alone (measured on squared swings, the variance); the 30% from the market and the styles stays."])}`;
  } });

  // the ranking model's signals, as [professional, plain]
  const SIG_NAMES = { mom_12_1: ["12-month momentum", "rise over the last year"], rev_1m: ["1-month reversal", "last month's move, reversed"], vol_yz_3m: ["volatility", "how much it swings"], ivol_3m: ["idiosyncratic volatility", "its own swings, beyond the market's"], beta_1y: ["beta", "how strongly it follows the market (beta)"], amihud_3m: ["illiquidity", "how thinly it trades"], log_mcap: ["company size", "size of the company"], bm: ["book-to-market (value)", "book value compared with the price"], ep: ["earnings yield", "profit for the price paid"], fv_gap: ["gap to fair value", "gap between the price and our value"], icc_spread: ["implied cost of capital", "the return hidden in the price"], gp_a: ["gross profitability", "gross profit for its size"], accruals: ["accruals", "profit that isn't cash yet"], fscore: ["Piotroski score", "9 health tests (Piotroski)"], zscore: ["Altman Z", "bankruptcy test (Altman Z)"], mscore: ["Beneish M", "test for dressed-up profits (Beneish M)"], roe: ["return on equity", "return on shareholders' money"], asset_growth: ["asset growth", "how fast it grows what it owns"], sue: ["earnings surprise", "how surprising its profits were"], tone: ["report tone", "tone of its report"], similarity: ["report similarity", "how similar its report is to last year's"], insider_npr: ["insider buying", "its own managers buying"], short_ratio: ["short selling", "bets on a fall"], rev_growth: ["revenue growth", "growth of its sales"], earn_growth: ["earnings growth", "growth of its profit"], margin_chg: ["margin change", "change in the part of sales it keeps"], net_issuance: ["share issuance", "making new shares"], tone_chg: ["change in report tone", "change in its report's tone"] };
  const sigName = (k, i) => esc((SIG_NAMES[k] || [k, k])[i]);
  LESSONS.push({ id: "signals", part: 3, eqs: [18, 35, 64, 65, 72, 73, 74, 81], title: ["Momentum, trend and short-term anomalies: what survives out-of-sample testing?", "Do past price moves predict the next ones? Which patterns pass an honest test?"], body(r, ctx) {
    const P = (r.signals || {}).percentiles || {}, mk = ctx.mk || {}, it = mk.ic_table || {}, sel = mk.selected || [];
    const tsm = D(r, 81), ts = V(r, 81);
    const used = (k, s) => (sel.includes(k) ? ["✅ used", "✅ used"] : s.excluded === "survivorship" ? ["off: survivorship bias", "off: the test is unfair, because companies that failed are missing"] : s.excluded === "wrong sign" ? ["off: sign opposite to published research", "off: works the opposite way to what research found"]
      : (s.n || 0) < 36 ? [`insufficient history (${s.n || 0} months, 36 required)`, `not enough past data (${s.n || 0} months, we need 36)`] : Math.abs(s.t_nw || 0) > 3 ? ["not selected in the most recent training window", "not chosen in the latest years the model learned from"] : ["not significant (|t| ≤ 3)", "too weak: it could be luck (t is 3 or less)"]);
    const rowsIC = Object.entries(it).filter(([, s]) => isNum(s.mean_ic) && s.mean_ic !== 0).sort((a, b) => Math.abs(b[1].t_nw || 0) - Math.abs(a[1].t_nw || 0)).slice(0, 12)
      .map(([k, s]) => `<tr><td>${L(sigName(k, 0), sigName(k, 1))}</td><td class="num">${num(s.mean_ic, 3)}</td><td class="num">${num(s.t_nw, 1)}</td><td>${L(...used(k, s))}</td></tr>`).join("");
    return `${question("do recent price moves predict future returns, and which patterns survive an honest test?", "do recent price moves say anything about the next ones? Which patterns pass an honest test?")}
      ${formula("momentum = P(1 month ago) / P(12 months ago) − 1          reversal = −(last month's return)          MAX = largest daily gain last month          52-week ratio = P / 52-week high          trend: position = sign(r₁₂ − r_f) × min(40% / σ, 2)          overnight = Σ ln(open / previous close)",
        [["momentum", "past-year winners tend to continue outperforming for some time (excluding the latest month)", "stocks that rose most over the past year tend to keep doing well for a while (the last month is left out)"], ["reversal", "last month's losers often rebound and winners give back part of their gains", "last month's losers often bounce back, and winners give back a little"], ["MAX", "\"lottery\" stocks with very large single-day gains tend to underperform subsequently", "\"lottery\" stocks that jumped a lot in a single day tend to do worse later"], ["trend", "time-series momentum: the security's own past return determines a long or short position, scaled to a volatility target of 40%", "if it did better than cash over the last year, hold it; if not, stay out or bet on a fall. The more it swings, the less you hold (aiming at swings of 40% a year)"]])}
      ${example(r)}
      ${steps([
        isNum(V(r, 18)) ? [`12-1 momentum (Eq 18): <b>${pct(V(r, 18), 1, true)}</b>${isNum(P.mom_12_1) ? `, above ${pct(P.mom_12_1, 0)} of the market` : ""}.`, `Its rise or fall over the past year, last month left out (12-1 momentum, Eq 18): <b>${pct(V(r, 18), 1, true)}</b>${isNum(P.mom_12_1) ? `, more than ${pct(P.mom_12_1, 0)} of the other stocks in its market` : ""}.`] : "",
        isNum(V(r, 35)) ? [`Reversal (Eq 35): <b>${pct(V(r, 35), 1, true)}</b> (the negative of last month's return).`, `Reversal (Eq 35): <b>${pct(V(r, 35), 1, true)}</b>. That is last month's move with the sign turned around: plus means it fell and may bounce back.`] : "",
        isNum(V(r, 64)) ? [`Maximum daily return last month (Eq 64): <b>${pct(V(r, 64), 1)}</b>. Price relative to the 52-week high (Eq 65): <b>${pct(V(r, 65), 0)}</b>.`, `Its best single day last month (Eq 64): <b>${pct(V(r, 64), 1)}</b>. Today's price as a part of its highest price of the last 52 weeks (Eq 65): <b>${pct(V(r, 65), 0)}</b>.`] : "",
        isNum(ts) ? [`Trend (Eq 81): 12-month return in excess of cash = <b>${pct(ts, 1, true)}</b>, so the trend signal is <b>${tsm.signal > 0 ? "up (long)" : "down (short)"}</b>; targeting 40% volatility, a trend follower would hold a position of ${num(tsm.vol_scaled_position, 2)}× capital.`, `Trend (Eq 81): over 12 months it earned <b>${pct(ts, 1, true)}</b> compared with cash, so the trend signal is <b>${tsm.signal > 0 ? "up (hold it)" : "down (stay out, or bet on a fall)"}</b>. A trend trader who wants swings of 40% a year would put ${num(tsm.vol_scaled_position, 2)}× their money in it.`] : "",
        isNum(V(r, 72)) ? [`Last month's overnight returns summed to ${pct(V(r, 72), 1, true)}, intraday returns to ${pct(D(r, 72).daytime, 1, true)} (Eq 72).`, `Last month it moved ${pct(V(r, 72), 1, true)} in total while the market was closed, and ${pct(D(r, 72).daytime, 1, true)} during trading hours (Eq 72).`] : "",
        isNum(V(r, 74)) ? [`Seasonality (Eq 74): the average return in this calendar month over past years is <b>${pct(V(r, 74), 1, true)}</b>.`, `Time of the year (Eq 74): in this month it moved <b>${pct(V(r, 74), 1, true)}</b> on average in past years.`] : "",
      ])}
      ${rowsIC ? `${L.p(`<b>Rank correlation of each signal with stocks' subsequent 12-month returns in the ${esc(r.market)} market</b> (information coefficient, IC; t above 3 required; sector momentum, Eq 73, and the short-horizon tests are reported on the Track record page):`, `<b>How well did each signal order the stocks of the ${esc(r.market)} market by what they earned over the next 12 months?</b> IC = 0 means no better than guessing, 1 means perfect. "t" shows how sure we are that it isn't luck; we ask for more than 3. (The trend of whole industries, Eq 73, and the tests for short periods are on the Track record page.)`, "small")}
        <div style="overflow:auto"><table class="small"><thead><tr><th>Signal</th><th class="num">IC</th><th class="num">t</th><th>${L("Status", "Used?")}</th></tr></thead><tbody>${rowsIC}</tbody></table></div>
        ${L.p("An IC of 0.05 appears small, but across hundreds of stocks every month it can be worth several percent a year. Most patterns fail the test, which is the honest result.", "An IC of 0.05 sounds tiny, but over hundreds of stocks every month it can be worth a few percent a year. Most patterns fail the test. That is the honest result.", "small muted")}` : ""}
      ${calc("tsmom", ["the trend-following rule", "the trend rule"], [["r", ["12-month return (%)", "Return over the last 12 months (%)"], isNum(ts) ? +(((ts) + ((r.forecast || {}).risk_free || 0.04)) * 100).toFixed(1) : 15, 1], ["c", ["Risk-free rate (%)", "What cash pays (%)"], +(((r.forecast || {}).risk_free || 0.04) * 100).toFixed(2), 0.25], ["s", ["Annualized volatility (%)", "Swing in a year (%)"], +((((r.forecast || {}).volatility || {}).sigma_1y || 0.25) * 100).toFixed(0), 1, isNum(sigma(r)) ? Q(r).from("vol.year") : null]])}
      ${who("AQR (\"Value and Momentum Everywhere\", Asness, Moskowitz & Pedersen 2013) and Man AHL run momentum and trend strategies; MSCI publishes momentum indexes; trend following is the core of managed-futures funds (Moskowitz, Ooi & Pedersen 2012).", "the fund companies AQR (its study \"Value and Momentum Everywhere\", Asness, Moskowitz & Pedersen 2013) and Man AHL invest this way; MSCI publishes lists of stocks with strong momentum; following trends is the main method of funds that trade futures, contracts on a later price (Moskowitz, Ooi & Pedersen 2012).")}
      ${mistakes([["Buying a stock solely because it has risen: momentum works on average across hundreds of stocks, not reliably for any single one.", "Buying a stock only because it went up: this works on average over hundreds of stocks, not reliably for one."], ["Relying on a chart pattern that has never been tested out of sample.", "Believing a chart pattern that was never tested on prices it hadn't seen."]])}
      ${quiz(["a stock returned 30% last year, cash yields 4% and its volatility is 50%. What position does the trend rule take?", "a stock rose 30% last year, cash pays 4%, and the stock swings 50% a year. How much does the trend rule hold?"], ["Signal up (30% > 4%); position = 40% / 50% = 0.8 of capital.", "The signal is up (30% is more than 4%); how much: 40% / 50% = 0.8 of the money."])}`;
  } });
  CALCS.tsmom = (v) => {
    const up = v.r > v.c, size = Math.min(40 / Math.max(v.s, 1), 2);
    return `${L("Signal", "Signal")}: <b>${up ? L("up (long)", "up (hold it)") : L("down (avoid or short)", "down (stay out, or bet on a fall)")}</b>; ${L("position", "how much")} = min(40% / ${v.s}%, 2) = <b>${num(size, 2)}×</b> ${L("capital", "of the money")}${size > 1 ? L(" (above 1 requires leverage: the rule was designed for futures)", " (above 1 means borrowing: the rule was made for futures, contracts on a later price)") : ""}.`;
  };

  LESSONS.push({ id: "options", part: 3, eqs: [25, 27, 77], title: ["Option-implied expectations: Black-Scholes and implied volatility", "What do option prices tell us? Black-Scholes and implied volatility"],
    titleFor(r) { return window.METRICS.optionVol(r).kind === "vix" ? ["Option pricing: Black-Scholes and a VIX-based proxy for volatility", "What do option prices tell us? Black-Scholes and an estimate from the VIX"] : this.title; }, body(r) {
    const c = r.currency, iv = V(r, 27), d27 = D(r, 27), ev = V(r, 77), h1 = ((r.short_term || {}).horizons || {})["1"];
    const gbm = V(r, 25), q = (r.forecast || {}).price_quantiles || {}, rf = (r.forecast || {}).risk_free || 0.04;
    const ov = window.METRICS.optionVol(r), vix = ov.kind === "vix", month = isNum(iv) ? r.price * iv * Math.sqrt(21 / 252) : null, n27 = noteOf(r, 27);
    return `${question("option prices reveal the magnitude of price moves the market expects. How are they interpreted?", "option prices show how much people expect a price to move. How do we read them?")}
      ${L.block('<p class="small">A <b>call option</b> confers the right, but not the obligation, to buy the underlying at a fixed strike price until expiry, in exchange for a premium.</p>', '<p class="small">An option is a contract. A <b>call option</b> gives you the right, but not the duty, to buy a share at a fixed price until a fixed date; you pay a small amount for that right. <span class="eg">Example: the share costs 100. You pay 3 for the right to buy it at 100 within a month. If it rises to 110, you gain 10 − 3 = 7; if it falls, you lose only the 3.</span></p>')}
      ${formula("C = S·N(d₁) − K·e^(−rT)·N(d₂)      d₁ = [ln(S/K) + (r + σ²/2)·T] / (σ√T)      d₂ = d₁ − σ√T          implied volatility = the σ that makes C equal the market price          expected move ≈ S × σ × √(days / 252)",
        [["C", "price of a call option (the right to buy at K)", "the price of a call option (the right to buy at K)"], ["S", "current price of the underlying", "today's share price"], ["K", "strike price", "strike price: the fixed price at which you may buy"], ["T", "time to expiry in years", "time until the right ends, in years"], ["N()", "cumulative standard normal distribution", "the chance given by the bell curve"], ["σ", "volatility: the only unobservable input, so the market price reveals it", "how much the price will swing. Nobody knows this number, but the price people pay for the option gives away what they expect"]])}
      ${example(r)}
      ${steps([
        isNum(d27.bsm_atm_call) ? [`On HKEX, an at-the-money call option on ${esc(r.symbol)} costs about ${money(d27.bsm_atm_call, c)}. Inverting Black-Scholes for σ gives the implied volatility (Eq 27): ${Q(r).p("vol.option")}.`, `On the Hong Kong exchange (HKEX), the right to buy ${esc(r.symbol)} at about today's price costs about ${money(d27.bsm_atm_call, c)}. Solving the formula for σ: people expect swings (called implied volatility, Eq 27) of ${Q(r).n("vol.option")}.`] : "",
        vix ? (() => { const f = (i) => (isNum(ov.beta) ? `σ = √((beta × ${esc(ov.index)})² + own swings²) = √((${Q(r)[i]("beta.vix")} × ${pct(ov.level, 1)})² + ${Q(r)[i]("vol.vixown")}²) = ` : "σ = ") + Q(r)[i]("vol.option");
          return [`No option prices are available here for ${esc(r.symbol)}, so its implied volatility is not known. In its place stands a VIX-based proxy (Eq 27): ${f("p")}. It is not the option market's own price for this ${kind(r)}.`,
            `We have no option prices for ${esc(r.symbol)}, so we can't read what people expect for it. Instead we make an estimate from the VIX, the "fear index" of the whole US market (Eq 27): ${f("n")}. This is not the market's own option price for this ${kind(r)}.`]; })() : "",
        !ov.kind ? [`No figure for this ${kind(r)} (Eq 27): ${n27[0]}.`, `No number for this ${kind(r)} (Eq 27): ${n27[1]}.`] : "",
        isNum(month) ? [`${vix ? "Move over one month by this proxy" : "Option-implied move over one month"}: ${money(r.price, c)} × ${Q(r).p("vol.option")} × √(21/252) = <b>±${money(month, c)}</b> (about ±${pct(iv * Math.sqrt(21 / 252), 1)}), i.e. the range covering roughly 2 outcomes in 3.`, `So over a month (21 trading days) ${vix ? "this estimate gives" : "the options market expects"} a move of ${money(r.price, c)} × ${Q(r).n("vol.option")} × √(21/252) = <b>±${money(month, c)}</b> (about ±${pct(iv * Math.sqrt(21 / 252), 1)}). About 2 times in 3 the real move should be smaller than that.`] : "",
        isNum(d27.weight_in_short_term) ? [`Weight in the short-term forecast: <b>${pct(d27.weight_in_short_term, 0)}</b>, earned in the out-of-sample volatility test (${lref("garch")}).`, `How much our short-term forecast listens to it: it earned <b>${pct(d27.weight_in_short_term, 0)}</b> of the say in the honest test of swings (${lref("garch")}).`] : "",
        isNum(ev) && h1 ? [`Results days (Eq 77): this company's results-day variance was ${num(ev, 1)}× normal, so a normal day's ±${Q(r).p("vol.day")} becomes about ±${pct(h1.sigma * Math.sqrt(ev), 2)} on a results day.`, `Days when it reports results (Eq 77): the variance (the squared swing) was ${num(ev, 1)}× that of a normal day. We take the square root, so a usual move of ±${Q(r).n("vol.day")} becomes about ±${pct(h1.sigma * Math.sqrt(ev), 2)} on such a day.`] : "",
        isNum(gbm) && isNum(q["0.5"]) ? [`The textbook Black-Scholes setting (constant volatility, no jumps, Eq 25) puts the median price in one year at ${money(gbm, c)}; the site's full simulation, with fat tails, jumps and time-varying volatility, at ${money(q["0.5"], c)}.`, `In the simple world of the textbook (swings never change, no sudden jumps, Eq 25), the middle price in a year is ${money(gbm, c)}. The site's full simulation, with extreme days, jumps and changing swings, says ${money(q["0.5"], c)}.`] : "",
      ])}
      ${betaTable(r, "options")}
      ${calc("bsm", ["Black-Scholes option pricing", "the price of an option (Black-Scholes)"], [["S", ["Underlying price", "Share price"], +num(r.price, 2).replace(/,/g, ""), 1], ["K", ["Strike", "Strike (fixed price)"], +num(r.price, 2).replace(/,/g, ""), 1], ["days", ["Days to expiry", "Days until the right ends"], 30, 1], ["sig", ["Volatility (%)", "Swing in a year (%)"], isNum(iv) ? Math.round(iv * 100) : 25, 1, isNum(iv) ? Q(r).from("vol.option") : null], ["r", ["Interest rate (%)", "Interest rate (%)"], +(rf * 100).toFixed(2), 0.25]])}
      ${who("Black-Scholes-Merton (Nobel Prize 1997) prices options on every derivatives desk; Cboe computes the VIX from S&P 500 options; options traders price the \"earnings move\" around results.", "every team that trades options uses this formula (Black-Scholes-Merton, Nobel Prize 1997). The exchange Cboe works out the VIX, the \"fear index\" of the US market, from options on the S&P 500. Options traders also guess how far a price will jump when a company reports its results.")}
      ${mistakes([["Interpreting implied volatility as a directional forecast: it indicates only the expected magnitude of moves.", "Thinking implied volatility says whether the price will rise or fall: it only says how big the moves may be."], ["Overlooking that options become expensive immediately before results and cheap immediately afterwards.", "Forgetting that options get expensive just before results and cheap right after."]])}
      ${quiz(["price 100, implied volatility 32%. What move does the options market expect over the next 63 trading days (3 months)?", "the price is 100, and option prices say it swings 32% a year. What move do they expect over the next 63 trading days (3 months)?"], "100 × 0.32 × √(63/252) = 100 × 0.32 × 0.5 = ±16.")}`;
  } });
  CALCS.bsm = (v) => {
    const T = Math.max(v.days, 1) / 365, o = bsm(v.S, v.K, T, v.r / 100, Math.max(v.sig, 0.1) / 100);
    const mv = num(v.S * v.sig / 100 * Math.sqrt(T), 2);
    return L(`d₁ = ${num(o.d1, 3)}, d₂ = ${num(o.d2, 3)}. Call = <b>${num(o.call, 2)}</b>, put = <b>${num(o.put, 2)}</b>. Implied move to expiry ≈ ±${mv}.`, `d₁ = ${num(o.d1, 3)}, d₂ = ${num(o.d2, 3)}. The right to buy (a call) costs <b>${num(o.call, 2)}</b>, the right to sell (a put) <b>${num(o.put, 2)}</b>. Usual move until the end ≈ ±${mv}.`);
  };

  // mini word lists for the text calculator (the engine uses a much larger Loughran-McDonald-style lexicon)
  const POS = new Set("achieve achieved benefit benefits best better boost confident excellent exceed exceeded gain gains good great grew grow growth improve improved improvement increase increased innovative leading opportunity opportunities outperform positive profit profitable progress record recovery robust solid strong stronger success successful upgrade".split(" "));
  const NEG = new Set("adverse bad challenging claims closure concern concerns decline declined decrease decreased default delay difficult down downgrade fail failed failure fall fell impairment investigation lawsuit litigation loss losses negative penalty problem problems restructuring risk risks shortfall slowdown uncertain uncertainty volatile weak weakness worse".split(" "));
  LESSONS.push({ id: "text", part: 3, eqs: [49, 50, 51, 52], title: ["Textual analysis, insider trades and short interest", "Reading reports, insiders and short sellers"], body(r) {
    const tone = V(r, 49), d49 = D(r, 49), sim = V(r, 50), npr = V(r, 51), sh = V(r, 52), shNote = EQ(r, 52).note || "", rep49 = esc((EQ(r, 49).note || "").split(";").slice(-1)[0].trim());
    const n49 = noteOf(r, 49), n50 = noteOf(r, 50), n51 = noteOf(r, 51), dtc = shNote.includes("days to cover");
    return `${question("do the wording of company reports, insider trades and short positions provide early warning signals?", "can the words in company reports, the trades of a company's own managers, and people who bet on a fall warn us early?")}
      ${formula("tone = (positive words − negative words) / (positive + negative)          similarity = cos θ = (A·B) / (|A|·|B|)          insider ratio = (buys − sells) / (buys + sells)          days to cover = shares sold short / average daily volume",
        [["A, B", "word-count vectors of the current and previous report", "how often each word appears in this report and in the previous one"], ["cos θ", "cosine similarity: 1 = identical wording, 0 = no words in common", "1 = the same words, 0 = no words in common"], ["insider", "a company's own directors and senior managers (legal, reported trades)", "a company's own directors and top managers; their trades are legal and must be reported"], ["sold short", "shares borrowed and sold in the expectation of buying them back at a lower price", "shares someone borrowed and sold, hoping to buy them back cheaper: a bet on a fall"]])}
      ${example(r)}
      ${steps([
        isNum(tone) ? [`Report tone (Eq 49): <b>${num(tone, 2)}</b> over ${num(d49.words, 0)} words (${rep49}). Financial reports are typically negative in tone (risk disclosures), so changes are more informative than the level.`, `Does its report sound good or bad? (Eq 49) <b>${num(tone, 2)}</b> over ${num(d49.words, 0)} words (${rep49}). Company reports usually sound negative, because they must list every risk. So a change tells you more than the number itself.`] : [`Report tone (Eq 49): ${n49[0]}.`, `Does its report sound good or bad? (Eq 49) ${n49[1]}.`],
        isNum(sim) ? [`Similarity to the previous report (Eq 50): <b>${num(sim, 3)}</b>. ${sim > 0.9 ? "Little changed. Research found that companies making substantial changes to their reports subsequently underperform (\"Lazy Prices\")." : "Substantially changed: the rewritten sections merit reading."}`, `Is the report like last year's? (Eq 50) <b>${num(sim, 3)}</b>, where 1 = the same words. ${sim > 0.9 ? "Little changed. Research found that companies that change their reports a lot do worse later (a study called \"Lazy Prices\")." : "A lot changed: worth reading what was rewritten."}`] : [`Report similarity (Eq 50): ${n50[0]}.`, `Is the report like last year's? (Eq 50) ${n50[1]}.`],
        isNum(npr) ? [`Insiders (Eq 51): net purchase ratio of <b>${num(npr, 2)}</b> over 6 months (+1 = purchases only, −1 = sales only).`, `What did its own directors and managers do over the last 6 months? (Eq 51) <b>${num(npr, 2)}</b>, where +1 = they only bought and −1 = they only sold.`] : [`Insiders (Eq 51): ${n51[0]}.`, `What did its own directors and managers do? (Eq 51) ${n51[1]}.`],
        isNum(sh) ? [`Short selling (Eq 52): <b>${dtc ? num(sh, 1) + " days to cover" : pct(sh, 0) + " of reported volume"}</b>. ${shNote.includes("FINRA") ? "Around 40–50% is normal in the US, because market makers sell short to fill buy orders; only unusual changes are informative." : dtc ? "This is the number of days of average volume needed for short sellers to repurchase their positions; above 5–10 days is high." : ""}`, `How many people bet on a fall? (short selling, Eq 52) <b>${dtc ? num(sh, 1) + " days to cover" : pct(sh, 0) + " of the reported trades"}</b>. ${shNote.includes("FINRA") ? "Around 40–50% is normal in the US, because the firms that keep trading going (market makers) sell this way to serve buyers. Only unusual changes tell you something." : dtc ? "It would take this many days of normal trading for them all to buy back; above 5–10 days is a lot." : ""}`] : "",
      ])}
      <div class="calc" data-calc="text"><b>${L("Calculator: tone and similarity of two short texts", "Try it yourself: do two short texts sound good or bad, and are they alike?")}</b><div class="controls" style="display:block">
        <label style="display:block">${L("Prior-year text", "Last year's text")}<textarea data-k="a" rows="2" style="width:100%">Revenue grew strongly and profit reached a record. We see good opportunities.</textarea></label>
        <label style="display:block">${L("Current-year text", "This year's text")}<textarea data-k="b" rows="2" style="width:100%">Revenue declined and we recorded an impairment. Litigation risk and uncertainty remain.</textarea></label></div><div class="calc-out small"></div></div>
      ${who("Loughran & McDonald's finance word lists are used by text-analysis teams at banks and quant funds; \"Lazy Prices\" (Cohen, Malloy & Nguyen 2020) is a published quant signal; insider trades (Seyhun 1986) and short interest are followed by hedge funds and prime brokers.", "teams at banks and computer-driven funds that let programs read reports use the finance word lists of Loughran & McDonald; \"Lazy Prices\" (Cohen, Malloy & Nguyen 2020) is a published way to use changes in reports; hedge funds, and the banks that serve them, follow the trades of managers (Seyhun 1986) and bets on a fall.")}
      ${mistakes([["Interpreting a single insider sale as negative: insiders sell for many reasons (taxes, a house purchase). Purchases are the stronger signal.", "Reading one sale by a manager as bad news: people sell for many reasons (taxes, a house). Buying tells you more."], ["Assessing tone with general-purpose word lists: \"liability\" or \"tax\" are not negative in finance, which is why finance-specific lists exist.", "Judging the tone with everyday words: \"liability\" or \"tax\" aren't bad words in a company report, which is why there are special word lists for finance."]])}
      ${quiz(["a report contains 30 positive and 70 negative finance words. What is its tone score?", "a report has 30 positive and 70 negative finance words. What is its tone?"], "(30 − 70) / (30 + 70) = −0.40.")}`;
  } });
  const words = (s) => (String(s).toLowerCase().match(/[a-z]+/g) || []);
  CALCS.text = (v, box) => {
    const ta = box.querySelectorAll("textarea"), A = words(ta[0].value), B = words(ta[1].value);
    const tone = (w) => { const p = w.filter((x) => POS.has(x)).length, n = w.filter((x) => NEG.has(x)).length; return p + n ? { t: (p - n) / (p + n), p, n } : { t: 0, p, n }; };
    const cnt = (w) => w.reduce((m, x) => (m[x] = (m[x] || 0) + 1, m), {});
    const ca = cnt(A), cb = cnt(B);
    let dot = 0, na = 0, nb = 0;
    Object.keys(ca).forEach((k) => { na += ca[k] * ca[k]; if (cb[k]) dot += ca[k] * cb[k]; });
    Object.keys(cb).forEach((k) => { nb += cb[k] * cb[k]; });
    const ta1 = tone(A), tb = tone(B), simv = na && nb ? dot / Math.sqrt(na * nb) : 0;
    return L(`Prior year: ${ta1.p} positive, ${ta1.n} negative → tone <b>${num(ta1.t, 2)}</b>. Current year: ${tb.p} positive, ${tb.n} negative → tone <b>${num(tb.t, 2)}</b>. Similarity cos θ = <b>${num(simv, 2)}</b>.`,
      `Last year: ${ta1.p} good words, ${ta1.n} bad words → tone <b>${num(ta1.t, 2)}</b>. This year: ${tb.p} good, ${tb.n} bad → tone <b>${num(tb.t, 2)}</b>. How alike they are: cos θ = <b>${num(simv, 2)}</b>.`);
  };

  LESSONS.push({ id: "ml", part: 3, eqs: [32, 53, 54, 55, 56, 66, 33], title: ["Machine learning: construction and validation of the stock-ranking model", "Machine learning: how a computer learns to rank stocks, and how good it really is"], body(r, ctx) {
    const mk = ctx.mk || {}, ev = mk.evaluation || {}, ic = ev.ic || {}, bg = ev.bates_granger_weights || {}, mse = ev.model_mse || {}, dm = ev.diebold_mariano || {};
    const alpha = V(r, 55), wcs = ((r.forecast || {}).view_weights || {})["cross-sectional model"], n = mk.n_stocks_now;
    const MN = { fm: ["Fama-MacBeth (linear)", "Fama-MacBeth (straight lines)"], enet: ["elastic net", "elastic net (drops weak signals)"], gbt: ["boosted trees", "boosted trees (many yes-or-no questions)"], mlp: ["neural network", "neural network"] };
    const blend = (i) => Object.entries(bg).map(([k, x]) => `${(MN[k] || [k, k])[i]} ${pct(x, 0)}`).join(", "), errs = Object.entries(mse).map(([k, x]) => num(x, 4)).join(" / ");
    const seld = (i) => ((mk.selected || []).length ? mk.selected.map((k) => sigName(k, i)).join(", ") : "none passed"), npred = (ev.n_predictions || 0).toLocaleString();
    return `${question("how does a machine-learning model rank hundreds of stocks, and how is its validity established?", "how does a computer learn to rank hundreds of stocks, and how do we know if it works?")}
      ${steps([
        ["Each month every signal (momentum, value, profitability, …) is transformed into a cross-sectional rank between −0.5 and +0.5, so that no single value dominates.", "Every month, each signal (how much the price rose, how cheap it is, how profitable, …) is turned into a rank among all stocks, from −0.5 (lowest) to +0.5 (highest). So one crazy number can't take over."],
        ["Target variable: each stock's return over the next 12 months in excess of the market average.", "What the computer must learn to guess: how much each stock earns over the next 12 months, compared with the average of all stocks."],
        [`A signal is admitted only if its information coefficient has t > 3 in the training years and its sign agrees with published research. Company size and trading volume are never used, because in free data they mostly capture survivorship bias (${lref("testing")}).`, `A signal may join only if it worked clearly better than luck in the years used for learning (t > 3), and in the direction that published research found. Company size and trading volume are never used: free data leave out companies that failed, which makes these two look better than they are (${lref("testing")}).`],
        ["Four models learn from the admitted signals: Fama-MacBeth (average of monthly regressions, Eq 54), elastic net (a regression that shrinks weak signals to zero, Eq 32), gradient-boosted trees (hundreds of shallow decision trees, each correcting the previous ones, Eq 55) and a three-layer neural network (Eq 66).", "Four methods learn from these signals: Fama-MacBeth (fits straight lines every month and averages them, Eq 54); elastic net (the same idea, but it drops weak signals, Eq 32); boosted trees (hundreds of small lists of yes-or-no questions, each fixing the mistakes of the ones before, Eq 55); and a neural network with three layers (it finds complicated patterns by itself, Eq 66)."],
        ["Walk-forward validation: train on years before Y, predict every month of year Y, advance one year, repeat. The model is never tested on data it was trained on.", "Test it fairly: learn from the years before year Y, guess every month of year Y, move one year on, and repeat. The computer never sees the answers it is tested on."],
        ["The four forecasts are combined with Bates-Granger weights (Eq 56): each weight is proportional to 1 / the model's out-of-sample error.", "Mix the four guesses (Bates-Granger, Eq 56): the smaller a method's mistakes on new data, the more it counts (its weight is proportional to 1 / its mistakes)."],
        ["Evaluation: information coefficient (Eq 53), its t-statistic with Newey-West errors (Eq 60), out-of-sample R², and the Diebold-Mariano test against a no-skill forecast (Eq 33).", "Give it marks: does its order match what happened (information coefficient, Eq 53)? Could that be luck (t-statistic, Eq 60)? How much of the moves does it explain (R²)? Is it better than having no skill at all (Diebold-Mariano test, Eq 33)?"],
      ])}
      ${formula("IC = rank correlation(forecast, later return)          IR ≈ IC × √breadth  (Grinold-Kahn)          R²_OS = 1 − Σ(r − r̂)² / Σ(r − r̄)²          wᵢ = (1/MSEᵢ) / Σⱼ(1/MSEⱼ)          elastic net: min Σ(r − z'b)² + λ[α·|b|₁ + (1 − α)·|b|²₂]",
        [["IC", "information coefficient: the rank correlation between forecasts and realized returns", "information coefficient: how well the guessed order matches what really happened (0 = like guessing, 1 = perfect)"], ["IR", "information ratio: active return per unit of active risk", "information ratio: how much extra return you get for each unit of extra risk"], ["breadth", "number of independent bets (stocks × rebalances)", "how many separate bets it makes (stocks × times it changes its choice)"], ["r̂", "model forecast; r̄ = the no-skill forecast (zero excess return)", "the model's guess; r̄ = the guess of someone with no skill (\"every stock earns the average\")"], ["MSE", "mean squared error", "the average size of the mistakes, squared"], ["λ, α", "strength and type of shrinkage in the elastic net", "how strongly the elastic net pushes weak signals to zero"]])}
      <p class="small"><b>${L(`Out-of-sample results, ${esc(r.market)} market:`, `The real test results for the ${esc(r.market)} market:`)}</b></p>
      ${isNum(ic.mean_ic) ? steps([
        [`Test period ${esc(ev.test_years || "–")}: ${npred} out-of-sample stock-month forecasts.`, `Tested on the years ${esc(ev.test_years || "–")}: ${npred} guesses (one stock in one month each) on data it had not seen.`],
        [`Mean IC <b>${num(ic.mean_ic, 3)}</b> (t = ${num(ic.t_nw, 1)}); the IC was positive in ${pct(ic.hit_rate, 0)} of months.`, `Its order matched reality with an average IC of <b>${num(ic.mean_ic, 3)}</b> (how sure we are that it isn't luck: t = ${num(ic.t_nw, 1)}). It was better than guessing in ${pct(ic.hit_rate, 0)} of the months.`],
        isNum(n) ? [`Fundamental law: IR ≈ ${num(ic.mean_ic, 3)} × √${n} ≈ ${num(ic.mean_ic * Math.sqrt(n), 2)} (an upper bound: stocks are not independent bets).`, `What that could be worth: IR ≈ ${num(ic.mean_ic, 3)} × √${n} ≈ ${num(ic.mean_ic * Math.sqrt(n), 2)}. In reality it is less, because stocks tend to move together, so they aren't separate bets.`] : "",
        [`Out-of-sample R² = <b>${pct(ev.r2_oos, 2)}</b>. Even good models explain only a few percent of stock returns; the best published neural networks explain under 1% a month.`, `It explains R² = <b>${pct(ev.r2_oos, 2)}</b> of what stocks really did. Even good models explain only a few percent; the best published neural networks explain under 1% a month.`],
        isNum(dm.pvalue) ? [`Diebold-Mariano p-value = ${num(dm.pvalue, 3)} (${dm.pvalue < 0.05 ? "significantly better than no skill" : "not significantly better than no skill"}).`, `If it had no skill at all, a result this good would come up with a chance of ${num(dm.pvalue, 3)} (Diebold-Mariano test; 1 = always). ${dm.pvalue < 0.05 ? "That is so rare that it is probably better than no skill." : "That is not rare enough to say it is better than no skill."}`] : "",
        Object.keys(bg).length ? [`Combination weights: ${blend(0)} (errors ${errs}: almost equal, hence almost equal weights).`, `How much each method counts: ${blend(1)}. Their mistakes are almost the same size (${errs}), so their weights are too.`] : "",
        [`Signals currently in use: <b>${seld(0)}</b>.`, `Signals used now: <b>${seld(1)}</b>.`],
      ]) : L.p("The market-level test results load with the market data; see the Track record page.", "The test results for the whole market load together with the market's data; see the Track record page.", "small muted")}
      ${isNum(alpha) ? L.p(`For ${esc(r.symbol)}: the combined model's 12-month view is <b>${pct(alpha, 1, true)}</b> relative to the market${isNum(wcs) ? `, and Black-Litterman gives that view a weight of ${pct(wcs, 0)} (${lref("bl")})` : ""}.`, `For ${esc(r.symbol)}: over 12 months the mixed model expects <b>${pct(alpha, 1, true)}</b> compared with the market${isNum(wcs) ? `. In our forecast that opinion gets ${pct(wcs, 0)} of the say (${lref("bl")})` : ""}.`, "small") : ""}
      ${L.p("<b>Survivorship bias:</b> the test follows today's constituents back in time; companies that shrank or failed are missing. This inflates every figure above. Treat them as an upper bound.", "<b>A warning about this test (survivorship bias):</b> it follows today's companies back in time. Companies that shrank or went bust are missing, so every number above looks better than it should. Read them as the best case.", "small flag")}
      ${calc("law", ["the fundamental law of active management", "skill × number of bets (the fundamental law)"], [["ic", ["Information coefficient", "How well the order matches (IC)"], 0.05, 0.01], ["b", ["Independent bets per year", "Separate bets per year"], 100, 10]])}
      ${who("Gu, Kelly & Xiu (2020, \"Empirical Asset Pricing via Machine Learning\") compared exactly these model families; Bryan Kelly leads machine-learning research at AQR. The fundamental law (Grinold & Kahn, written at Barra) is how quant managers judge signals. Bates-Granger combination is standard in central-bank forecasting.", "a well-known study compared exactly these kinds of methods (Gu, Kelly & Xiu 2020, \"Empirical Asset Pricing via Machine Learning\"); one of its authors, Bryan Kelly, leads this research at the fund company AQR. Computer-driven funds judge their signals with the \"fundamental law\" (Grinold & Kahn, written at the company Barra). Central banks often mix forecasts the Bates-Granger way.")}
      ${mistakes([["Relying on accuracy measured on the training data.", "Trusting how good a model looks on the data it learned from."], ["Accepting a website's \"90% accuracy\" claim without a dated, out-of-sample record (this site's records are on the Track record page).", "Believing a website that says \"90% accuracy\" but shows no dated test on new data (this site's tests are on the Track record page)."]])}
      ${quiz(["a model has an IC of 0.04 and makes 400 independent bets a year. What information ratio does the fundamental law imply?", "a model has an IC of 0.04 and makes 400 separate bets a year. What information ratio does the rule give?"], "0.04 × √400 = 0.04 × 20 = 0.8.")}`;
  } });
  CALCS.law = (v) => L(`IR ≈ ${v.ic} × √${v.b} = <b>${num(v.ic * Math.sqrt(Math.max(v.b, 0)), 2)}</b> (above 0.5 is good for a professional fund; actual bets are correlated, so the true figure is lower).`, `IR ≈ ${v.ic} × √${v.b} = <b>${num(v.ic * Math.sqrt(Math.max(v.b, 0)), 2)}</b> (above 0.5 is good for a professional fund; real bets often win or lose together, so the true number is lower).`);

  LESSONS.push({ id: "bl", part: 3, eqs: [31], title: ["Combining views: the Black-Litterman model (Goldman Sachs)", "Mixing several opinions into one forecast (Black-Litterman, from Goldman Sachs)"], body(r) {
    const fc = r.forecast || {}, w = window.SIMPLE ? Object.fromEntries(window.SIMPLE.mix(r).weights) : fc.view_weights || {}, prior = fc.prior_expected_return, post = fc.posterior_log_mean, d31 = D(r, 31);
    const pl = d31.prior, alpha = fc.alpha_cross_sectional, ar = V(r, 19);
    const views = { prior: pl, "cross-sectional model": isNum(pl) && isNum(alpha) ? pl + alpha : null, "ARIMA time series": ar };
    const VN = { prior: ["Prior (CAPM)", "The starting point (CAPM)"], "cross-sectional model": ["Cross-sectional model", "The stock-ranking model"], "ARIMA time series": ["ARIMA time-series model", "The forecast from past moves alone (ARIMA)"] }, vn = (k) => VN[k] || [esc(k), esc(k)];
    const parts = Object.entries(w).filter(([k, x]) => isNum(x) && isNum(views[k]));
    const sum = parts.reduce((s, [k, x]) => s + x * views[k], 0), ok = parts.length === Object.keys(w).length && isNum(post) && Math.abs(sum - post) < 0.003;
    const fsum = `${parts.map(([k, x]) => `${num(x, 3)} × ${pct(views[k], 2)}`).join(" + ")} = <b>${pct(post, 2, true)}</b>`;
    return `${question("several models provide views. How much should each influence the forecast?", "several models have an opinion. How much should each one move the forecast?")}
      ${formula("posterior = (prior / τΣ + Σᵢ viewᵢ / Ωᵢ) / (1 / τΣ + Σᵢ 1 / Ωᵢ)          i.e. a weighted average with weights ∝ 1 / uncertainty",
        [["prior", `the required return from the CAPM (${lref("capm")})`, `the starting point: the fair return for its risk (${lref("capm")})`], ["viewᵢ", "a view, e.g. from the stock-ranking model or a time-series forecast", "an opinion, for example from the stock-ranking model, or from past moves alone"], ["Ωᵢ", "uncertainty of that view, set from the out-of-sample accuracy of that type of view", "how unsure that opinion is; we measure it by how well this kind of opinion guessed returns it had not seen"], ["τΣ", "uncertainty of the prior", "how unsure the starting point is"], ["posterior", "the combined forecast", "the result: all opinions mixed into one forecast"]])}
      ${L.p("Each view's weight depends on its demonstrated reliability. An unreliable view receives almost no weight.", "In words: how much each opinion counts depends on how often it proved right. An opinion you can't rely on gets almost no say.", "small")}
      ${example(r)}
      ${steps([
        [`Prior: ${Q(r).p("rate.equity")}${isNum(pl) ? `, or ${pct(pl, 2)} as a median log return (half the variance taken off)` : ""}.`, `The starting point: ${Q(r).n("rate.equity")}${isNum(pl) ? `. As a middle result (a log return, with half of the swings squared taken off) that is ${pct(pl, 2)}` : ""}.`],
        ...Object.entries(w).map(([k, x]) => [`${vn(k)[0]}${isNum(views[k]) ? `: view of ${pct(views[k], 2, true)}` : ""}; weight earned: <b>${pct(x, 1)}</b>.`, `${vn(k)[1]}${isNum(views[k]) ? ` says ${pct(views[k], 2, true)}` : ""}; how much it counts: <b>${pct(x, 1)}</b>.`]),
        ok ? [`Weighted average: ${fsum}.`, `Mixed together, each opinion times how much it counts: ${fsum}.`] : [`Result (annual log return): <b>${pct(post, 2, true)}</b>.`, `The result (as a yearly log return): <b>${pct(post, 2, true)}</b>.`],
        [`Plus half the variance, converted to a simple return: expected total return of ${Q(r).p("return.year")}. This is the center of the Monte Carlo simulation (${lref("montecarlo")}).`, `Now add half of the swings squared again, and turn it back into an ordinary percentage: it should earn ${Q(r).n("return.year")}. That is the middle of the 20,000 simulated futures (${lref("montecarlo")}).`],
      ])}
      ${calc("bl", ["combining two views", "mix two opinions"], [["p", ["Prior (%)", "Starting point (%)"], 8, 0.5], ["sp", ["Its uncertainty (± %)", "How unsure it is (± %)"], 3, 0.5], ["v", ["Model view (%)", "A model's opinion (%)"], 14, 0.5], ["sv", ["Its uncertainty (± %)", "How unsure it is (± %)"], 6, 0.5]])}
      ${who("developed at Goldman Sachs by Fischer Black and Robert Litterman (1990–92); widely used by asset managers to combine forecasts with market equilibrium.", "invented at the bank Goldman Sachs by Fischer Black and Robert Litterman (1990–92). Many firms that manage money use it to mix their own forecasts with what the market already expects.")}
      ${mistakes([["Relying on a model's view because it is sophisticated: here every view must earn its weight in testing.", "Trusting a model because it sounds clever: here every opinion must earn its say in tests."]])}
      ${quiz(["prior 8% (± 2%) and a view of 12% (± 4%). What is the combined estimate?", "the starting point is 8% (give or take 2%), and a model says 12% (give or take 4%). What is the mix?"], ["Weights ∝ 1/variance: 1/4 and 1/16 → 80% and 20%. Combined = 0.8 × 8% + 0.2 × 12% = 8.8%.", "The surer opinion counts more, by 1 ÷ (how unsure it is)²: 1/4 and 1/16, which makes 80% and 20%. The mix = 0.8 × 8% + 0.2 × 12% = 8.8%."])}`;
  } });
  CALCS.bl = (v) => {
    const a = 1 / Math.pow(Math.max(v.sp, 0.01), 2), b = 1 / Math.pow(Math.max(v.sv, 0.01), 2), wa = a / (a + b);
    const f = `${num(wa, 2)} × ${v.p}% + ${num(1 - wa, 2)} × ${v.v}% = <b>${num(wa * v.p + (1 - wa) * v.v, 2)}%</b>`, u = num(1 / Math.sqrt(a + b), 2);
    return L(`Weights ∝ 1 / uncertainty²: prior <b>${pct(wa, 0)}</b>, view <b>${pct(1 - wa, 0)}</b>. Combined = ${f}, uncertainty ± ${u}%.`, `The surer one counts more (1 / uncertainty²): the starting point <b>${pct(wa, 0)}</b>, the model <b>${pct(1 - wa, 0)}</b>. The mix = ${f}, give or take ${u}%.`);
  };

  LESSONS.push({ id: "montecarlo", part: 3, eqs: [28, 25], title: ["Monte Carlo simulation: 20,000 price paths", "Playing out 20,000 possible futures (Monte Carlo)"], body(r) {
    const c = r.currency, fc = r.forecast || {}, q = fc.price_quantiles || {};
    return `${question("rather than a point forecast, what is the full distribution of the price in one year?", "instead of one guess, what is the whole range of possible prices in a year?")}
      ${formula("Sₜ₊₁ = Sₜ × exp( (μ − σ²/2)·Δt + σ·√Δt·Z )      repeated 252 times per path, for 20,000 paths",
        [["S", "price", "the price"], ["μ", `expected annual return (from ${lref("bl")})`, `the average return per year (from ${lref("bl")})`], ["σ", "annualized volatility (time-varying here, as in GARCH)", "how much it swings in a year (here it changes from day to day, as in GARCH)"], ["Δt", "one day = 1/252 year", "one trading day = 1/252 of a year"], ["Z", "a random draw from a fat-tailed distribution, plus jumps and calm/stressed regimes", "a random number, like rolling dice, with extreme days, sudden jumps, and calm and nervous times built in"]])}
      ${example(r)}
      ${steps([
        [`Inputs: S₀ = ${money(r.price, c)}; expected total return ${Q(r).p("return.year")}; volatility ${Q(r).p("vol.year")}.`, `Start: today's price S₀ = ${money(r.price, c)}; return ${Q(r).n("return.year")}; swings ${Q(r).n("vol.year")}.`],
        [`Across 20,000 simulated years: median <b>${money(q["0.5"], c)}</b>; 80% interval <b>${money(q["0.1"], c)}</b> to <b>${money(q["0.9"], c)}</b>; 95% interval ${money(q["0.025"], c)} to ${money(q["0.975"], c)}.`, `The computer plays out 20,000 possible years. Half of them end below <b>${money(q["0.5"], c)}</b> (the middle one); 8 in 10 end between <b>${money(q["0.1"], c)}</b> and <b>${money(q["0.9"], c)}</b>; 19 in 20 between ${money(q["0.025"], c)} and ${money(q["0.975"], c)}.`],
        [`Probability of a higher price: ${pct(fc.prob_price_up, 0)}; probability of outperforming cash: ${pct(fc.prob_beat_cash, 0)}.`, `In ${pct(fc.prob_price_up, 0)} of them the price ends higher than today; in ${pct(fc.prob_beat_cash, 0)} you do better than keeping the money in cash.`],
        isNum(V(r, 25)) ? [`For comparison, the textbook model (geometric Brownian motion, Eq 25) puts the median at ${money(V(r, 25), c)}.`, `For comparison, the simple textbook version (no jumps, swings never change, Eq 25) puts the middle at ${money(V(r, 25), c)}.`] : "",
      ])}
      <div class="calc" data-calc="mc"><b>${L("Calculator: 2,000 simulated years in the browser", "Try it yourself: play out 2,000 possible years in your browser")}</b><div class="controls"><label>${L("Expected return (%)", "Average return a year (%)")}<input type="number" data-k="mu" value="${num((fc.expected_total_return || 0.07) * 100, 1)}" step="0.5"></label><label>${L("Volatility (%)", "Swing in a year (%)")}<input type="number" data-k="sig" value="${num(((fc.volatility || {}).sigma_1y || 0.25) * 100, 0)}" step="1"></label><label>${L("Initial price", "Price at the start")}<input type="number" data-k="s0" value="${num(r.price, 2).replace(/,/g, "")}" step="any"></label></div><div class="calc-out small"></div></div>
      ${who("Monte Carlo simulation (Boyle 1977) is the engine of bank risk systems and derivatives pricing.", "banks use this method (Boyle 1977) to measure their risk and to price options and similar contracts. It is named after the casino, because it uses random numbers.")}
      ${mistakes([["Interpreting the median path as the forecast: the entire distribution is the forecast.", "Reading the middle line as the forecast: the whole range is the forecast."], ["Underestimating the width of the range: a single stock's one-year outcome is highly uncertain.", "Forgetting how wide the range is: nobody knows well where one stock will be in a year."]])}
      ${quiz(["in 20,000 simulated years, 12,400 end above the current price. What is the probability of a gain?", "in 20,000 simulated years, 12,400 end higher than today. What is the chance of a gain?"], "12,400 / 20,000 = 62%.")}`;
  } });
  CALCS.mc = (v) => {
    let seed = 7;
    const rnd = () => { seed = (seed * 16807) % 2147483647; return seed / 2147483647; };
    const gauss = () => Math.sqrt(-2 * Math.log(rnd() || 1e-9)) * Math.cos(2 * Math.PI * rnd());
    const mu = Math.log(1 + v.mu / 100), sig = v.sig / 100, out = [];
    for (let i = 0; i < 2000; i++) {
      let s = 0;
      for (let d = 0; d < 252; d++) s += (mu - 0.5 * sig * sig) / 252 + sig / Math.sqrt(252) * gauss();
      out.push(v.s0 * Math.exp(s));
    }
    out.sort((a, b) => a - b);
    const q = (p) => out[Math.floor(p * out.length)];
    const up = pct(out.filter((x) => x > v.s0).length / out.length, 0);
    return L(`2,000 simulated years: median <b>${num(q(0.5), 2)}</b>; 80% interval <b>${num(q(0.1), 2)}</b> to <b>${num(q(0.9), 2)}</b>; probability of a gain ${up}.`, `Of 2,000 possible years: the middle one ends at <b>${num(q(0.5), 2)}</b>; 8 in 10 end between <b>${num(q(0.1), 2)}</b> and <b>${num(q(0.9), 2)}</b>; ${up} end higher than the start.`);
  };

  // ============================== Part 5: from forecast to portfolio
  LESSONS.push({ id: "kelly", part: 4, eqs: [61, 62], title: ["Position sizing: the Kelly criterion and risk budgets", "How much to buy: the Kelly formula and a limit on what you can lose"], body(r) {
    const si = r.sizing_inputs || {}, sc = r.scorecard || {}, prof = ((sc.sizing || {}).profiles || {}).balanced || { kelly_fraction: 0.5, max_weight: 0.1, es_budget: 0.04 };
    const full = isNum(si.mu_excess) && isNum(si.sigma2) ? si.mu_excess / (si.sigma2 + Math.max(si.param_var || 0, 0)) : null;
    return `${question("what share of capital should be allocated to this single position?", "what part of my money should go into this one thing?")}
      ${formula("f* = (μ − r_f) / (σ² + Var(μ̂))          then f = fraction × f*, capped by the risk budget  B / ES₉₉  and a maximum weight",
        [["f*", "full-Kelly fraction of capital", "the part of your money that the formula says to put in"], ["μ − r_f", "expected return in excess of cash, net of trading costs", "the average gain above what cash pays, after trading costs"], ["σ²", "variance of returns", "its swing, squared (the variance)"], ["Var(μ̂)", "estimation uncertainty of μ, which reduces the position", "how unsure we are about the average gain itself; the less sure, the smaller the bet"], ["fraction", "25% / 50% / 75% for conservative / balanced / aggressive profiles", "we use only a part of the result: 25% / 50% / 75% for conservative / balanced / aggressive"], ["ES₉₉", "average loss in the worst 1% of years", "the average loss in the worst 1% of years"], ["B", "risk budget: the maximum loss of total capital accepted in such a year", "the most you accept to lose, out of all your money, in such a very bad year"]])}
      <p class="small"><b>${L(`Worked example: ${esc(r.symbol)} (balanced profile)`, `Worked example with ${esc(r.symbol)} (balanced profile)`)}</b></p>
      ${isNum(full) ? steps([
        [`Expected excess return: μ − r_f = ${Q(r).p("return.excess")}; variance σ² = ${num(si.sigma2, 4)}; estimation uncertainty Var(μ̂) = ${num(si.param_var, 4)}.`, `The average gain: μ − r_f = ${Q(r).n("return.excess")}. Its swing, squared: σ² = ${num(si.sigma2, 4)}. How unsure we are about the gain: Var(μ̂) = ${num(si.param_var, 4)}.`],
        [`Full Kelly (Eq 61): f* = ${num(si.mu_excess, 4)} / (${num(si.sigma2, 4)} + ${num(si.param_var, 4)}) = <b>${pct(full, 1)}</b> of capital.`, `The Kelly formula (Eq 61): f* = ${num(si.mu_excess, 4)} / (${num(si.sigma2, 4)} + ${num(si.param_var, 4)}) = <b>${pct(full, 1)}</b> of your money.`],
        [`A fraction is used because the inputs are uncertain: × ${num(prof.kelly_fraction, 2)} = <b>${pct(full * prof.kelly_fraction, 1)}</b>.`, `Our inputs may be wrong, so professionals use only a part of it: × ${num(prof.kelly_fraction, 2)} = <b>${pct(full * prof.kelly_fraction, 1)}</b>.`],
        [`Risk budget (Eq 62): a 1-in-100 year (ES₉₉ = ${pct(si.es99, 0)}) may cost at most ${pct(prof.es_budget, 0)} of capital, hence f ≤ ${pct(prof.es_budget, 0)} / ${pct(si.es99, 0)} = <b>${pct(prof.es_budget / si.es99, 1)}</b>.`, `A limit on what you can lose (Eq 62): in a very bad year (1 in 100) it loses ${pct(si.es99, 0)} on average (ES₉₉). That may cost you at most ${pct(prof.es_budget, 0)} of all your money, so f ≤ ${pct(prof.es_budget, 0)} / ${pct(si.es99, 0)} = <b>${pct(prof.es_budget / si.es99, 1)}</b>.`],
        [`Maximum weight per holding: ${pct(prof.max_weight, 0)}. The final position is the smallest of these${sc.rating === "Hold" ? ", halved because of the Hold rating" : ""}${!(sc.sizing || {}).allowed ? "; here, however, the rating precludes a purchase" : ""}.`, `Never more than ${pct(prof.max_weight, 0)} in one thing. The final amount is the smallest of these numbers${sc.rating === "Hold" ? ", cut in half because it is rated Hold" : ""}${!(sc.sizing || {}).allowed ? ". But here the rating says not to buy it at all" : ""}.`],
      ]) : missing("The sizing inputs are", "the numbers for this")}
      ${calc("kelly", ["the Kelly fraction", "how much to put in (Kelly)"], [["m", ["Expected excess return (%)", "Average gain above cash (%)"], isNum(si.mu_excess) ? +(si.mu_excess * 100).toFixed(1) : 4, 0.5], ["s", ["Volatility (%)", "Swing in a year (%)"], isNum(si.sigma2) ? +(Math.sqrt(si.sigma2) * 100).toFixed(0) : 25, 1], ["f", ["Fraction of Kelly (%)", "Part of the result to use (%)"], 50, 25]])}
      ${who("Ed Thorp's bet-sizing rule (Kelly 1956), used by quant traders; banks and funds cap positions with risk budgets in the same way.", "the rule for how much to bet that Ed Thorp used (Kelly 1956); computer-driven traders use it. Banks and funds limit what they hold in the same way: by how much it could lose.")}
      ${mistakes([["Betting full Kelly: if the inputs are slightly optimistic, full Kelly produces severe losses.", "Using the full Kelly number: if your guesses are a little too hopeful, you lose a lot."], [`Ignoring correlation: two similar stocks are effectively one bet (${lref("diversify")}).`, `Forgetting that similar stocks move together: two of them are really one bet (${lref("diversify")}).`]])}
      ${quiz(["expected excess return 5%, volatility 25%. What are full Kelly and half Kelly?", "the average gain above cash is 5%, and it swings 25% a year. What is full Kelly, and half of it?"], ["0.05 / 0.25² = 0.05 / 0.0625 = 80%; half Kelly = 40%, which a prudent cap would reduce to 10–15%.", "0.05 / 0.25² = 0.05 / 0.0625 = 80% of your money; half of it = 40%. A sensible limit per holding would cut that to 10–15%."])}`;
  } });
  CALCS.kelly = (v) => {
    const f = (v.m / 100) / Math.pow(v.s / 100, 2);
    return `${L("Full Kelly", "The full Kelly number")} = ${num(v.m / 100, 3)} / ${num(v.s / 100, 2)}² = <b>${pct(f, 0)}</b>; ${L(`at ${v.f}% of Kelly`, `using ${v.f}% of it`)}: <b>${pct(f * v.f / 100, 1)}</b> ${L("of capital", "of your money")}${f * v.f / 100 > 0.15 ? L(" (above a prudent cap of 10–15% per holding)", " (more than a sensible limit of 10–15% in one thing)") : ""}.`;
  };

  LESSONS.push({ id: "diversify", part: 4, eqs: [68], title: ["The mathematics of diversification (Markowitz)", "Why it helps to own several things (Markowitz)"], body(r) {
    const vol = ((r.forecast || {}).volatility || {}).sigma_1y, rs = r.risk_split || {}, rho = isNum(rs.market_only) ? Math.sqrt(rs.market_only) : 0.5, mv = 0.18;
    const p50 = isNum(vol) ? Math.sqrt(0.25 * vol * vol + 0.25 * mv * mv + 2 * 0.25 * rho * vol * mv) : null;
    const half = `σ_p = √(0.5² × ${num(vol, 2)}² + 0.5² × ${num(mv, 2)}² + 2 × 0.5 × 0.5 × ${num(rho, 2)} × ${num(vol, 2)} × ${num(mv, 2)}) = <b>${pct(p50, 1)}</b>`;
    const nst = isNum(vol) ? [5, 10, 30].map((n) => pct(vol * Math.sqrt(0.3 + 0.7 / n), 0)) : [];
    return `${question("why does diversification reduce risk, and by how much?", "why does owning several things make your money swing less, and by how much?")}
      ${formula("σ²_p = w₁²σ₁² + w₂²σ₂² + 2·w₁·w₂·ρ·σ₁·σ₂          n holdings, average correlation ρ:   σ²_p ≈ σ² × (ρ + (1 − ρ) / n)",
        [["w", "portfolio weight of each holding", "the part of your money in each one"], ["σ", "volatility of each holding", "how much each one swings in a year"], ["ρ (rho)", "correlation: 1 = perfect co-movement, 0 = uncorrelated", "correlation: 1 = they always move together, 0 = they have nothing to do with each other"], ["n", "number of holdings", "how many you own"], ["σ_p", "portfolio volatility", "how much everything together swings in a year"]])}
      ${example(r)}
      ${isNum(vol) ? steps([
        [`${esc(r.symbol)} alone: volatility ${Q(r).p("vol.year")}. A broad market fund: about ${pct(mv, 0)}. Estimated correlation: about <b>${num(rho, 2)}</b>.`, `${esc(r.symbol)} alone swings ${Q(r).n("vol.year")}. A fund that owns the whole market: about ${pct(mv, 0)}. How much they move together (correlation): about <b>${num(rho, 2)}</b>.`],
        [`Equal weights: ${half}, below the average of the two volatilities because the correlation is below 1.`, `Half of your money in each: ${half}. That is less than the average of the two, because they don't always move together.`],
        [`With many similar stocks (correlation of about 0.3, each with volatility of ${Q(r).p("vol.year")}): 1 stock ${Q(r).x("vol.year")}, 5 stocks ${nst[0]}, 10 stocks ${nst[1]}, 30 stocks ${nst[2]}. Risk converges to √0.3 × ${Q(r).x("vol.year")} = ${pct(vol * Math.sqrt(0.3), 0)} and no lower: that floor is market risk.`, `Now many stocks like it (correlation about 0.3, each swings ${Q(r).n("vol.year")}): 1 stock ${Q(r).x("vol.year")}, 5 stocks ${nst[0]}, 10 stocks ${nst[1]}, 30 stocks ${nst[2]}. The swing shrinks toward √0.3 × ${Q(r).x("vol.year")} = ${pct(vol * Math.sqrt(0.3), 0)}, but never below it. What is left is the risk of the whole market, and you can't spread that away.`],
      ]) : missing("Volatility is", "its swings")}
      ${calc("div", ["volatility of n similar holdings", "how much do n similar things swing together?"], [["s", ["Volatility of each (%)", "Swing of each in a year (%)"], isNum(vol) ? Math.round(vol * 100) : 30, 1, isNum(vol) ? Q(r).from("vol.year") : null], ["rho", ["Average correlation (0 to 1)", "How much they move together (0 to 1)"], 0.3, 0.05], ["n", ["Number of holdings", "How many you own"], 10, 1]])}
      ${who("Harry Markowitz (1952, Nobel Prize 1990) founded modern portfolio construction; mean-variance optimization (Eq 68) is the starting point at every asset manager.", "Harry Markowitz (1952, Nobel Prize 1990) started the modern way of putting a portfolio together. Weighing average gain against swings (Eq 68) is where every firm that manages money begins.")}
      ${mistakes([["Holding many stocks from one industry: high correlation provides little diversification.", "Owning many stocks from one industry: they move together, so it hardly helps."], ["Assuming diversification protects against a market-wide decline: it removes company-specific risk, not market risk.", "Thinking it protects you when the whole market crashes: it removes the risk of single companies, not of the market."]])}
      ${quiz(["10 stocks, each with 30% volatility, average correlation 0.3. What is the portfolio volatility?", "you own 10 stocks. Each swings 30% a year, and the average correlation is 0.3. How much do they swing together?"], "30% × √(0.3 + 0.7/10) = 30% × √0.37 ≈ 18%.")}`;
  } });
  CALCS.div = (v) => `${L("Portfolio volatility", "Together they swing")} ≈ ${v.s}% × √(${v.rho} + (1 − ${v.rho}) / ${v.n}) = <b>${num(v.s * Math.sqrt(v.rho + (1 - v.rho) / Math.max(v.n, 1)), 1)}%</b> (${L("single holding", "one alone")}: ${v.s}%).`;

  LESSONS.push({ id: "portfolio", part: 4, eqs: [67, 68, 69, 70, 71], title: ["Portfolio construction as practiced by fund managers", "Putting a portfolio together like a fund manager"], body(r, ctx) {
    const pf = ctx.pf || {}, uni = (pf.universes || {})[r.is_etf ? "etfs" : "stocks"] || {}, hz = (uni.horizons || {})["21"] || (pf.horizons || {})["21"] || {}, b = (hz.profiles || {}).balanced || {}, st = b.stats || {};
    const pos = (b.positions || []).slice().sort((x, y) => y.weight - x.weight), me = pos.find((x) => x.id === r.id), c = pf.currency || r.currency;
    const caps = `${pct(b.max_weight, 0)} per holding, ${pct(b.sector_cap, 0)}`;
    return `${question("given many candidates, how do professionals determine the weight of each?", "there are many candidates. How do professionals decide how much of each to hold?")}
      ${formula("Ledoit-Wolf:  Σ̂ = δ·F + (1 − δ)·S          choose w to maximize  w'μ − (1 / 2c)·w'Σ̂w   with caps          risk share  RCᵢ = wᵢ·(Σ̂w)ᵢ / w'Σ̂w          effective bets = 1 / Σ RCᵢ²          HHI = Σ wᵢ²",
        [["S", "sample correlation matrix estimated from past returns (noisy for many stocks)", "a table of how much every pair moved together in the past (with many stocks it is full of chance results)"], ["F", "shrinkage target (constant average correlation for all pairs)", "a very simple table, in which every pair has the average number"], ["δ", "shrinkage intensity toward F, determined analytically", "how far we pull S toward the simple table F; a formula chooses it"], ["w, μ", "portfolio weights and expected returns", "the part of your money in each holding, and its average gain"], ["c", "risk tolerance (a fraction of Kelly)", "how much risk you accept (a part of the Kelly amount)"], ["RC", "risk contribution: each holding's share of total portfolio risk", "how much of the total risk comes from each holding"], ["HHI", "Herfindahl index of concentration; 1/HHI = effective number of holdings", "a number for how lopsided the portfolio is (the Herfindahl index); 1/HHI = as if you had that many equal holdings"]])}
      <p class="small"><b>${L(`Worked example: the site's balanced 1-month portfolio, ${esc(r.market)} market (caps: ${caps} per sector)`, `Worked example: this site's balanced 1-month portfolio for the ${esc(r.market)} market (at most ${caps} per sector)`)}</b></p>
      ${pos.length ? `<div style="overflow:auto"><table class="small"><thead><tr><th>Holding</th><th class="num">${L("Weight", "Part of the money")}</th><th class="num">${L("Risk contribution", "Part of the risk")}</th></tr></thead><tbody>${pos.slice(0, 8).map((x) => `<tr><td>${esc(x.symbol)} <span class="muted">${esc(x.name !== x.symbol ? x.name : "")}</span></td><td class="num">${pct(x.weight, 1)}</td><td class="num">${pct(x.risk_share, 0)}</td></tr>`).join("")}${pos.length > 8 ? `<tr><td class="muted">… ${pos.length - 8} more</td><td></td><td></td></tr>` : ""}</tbody></table></div>
        ${steps([
          [`Invested ${pct(b.invested, 0)}, cash ${pct(b.cash, 0)}: the optimizer holds cash when expected returns do not compensate for the risk.`, `Invested: ${pct(b.invested, 0)}, cash: ${pct(b.cash, 0)}. The program keeps cash when the gains it expects don't pay for the risk.`],
          [`1-month portfolio volatility (Eq 70: 20,000 correlated fat-tailed paths) ≈ <b>${pct(b.portfolio_sigma, 1)}</b>; probability of a gain ${pct(st.prob_gain, 0)}; 95% VaR over the month ${pct(st.var_95, 1)}.`, `Over a month everything together moves about <b>${pct(b.portfolio_sigma, 1)}</b> (Eq 70: 20,000 possible months are played out, with stocks moving together and extreme days). Chance of a gain: ${pct(st.prob_gain, 0)}. In a bad month (1 in 20) it loses ${pct(st.var_95, 1)} or more.`],
          [`Effective number of bets (Eq 69) = <b>${num(b.enb, 1)}</b>: risk is diversified as if across ${num(b.enb, 0)} equal, independent positions.`, `Number of truly separate bets (Eq 69) = <b>${num(b.enb, 1)}</b>: the risk is spread as if you owned ${num(b.enb, 0)} equal things that have nothing to do with each other.`],
          isNum(b.hhi) ? [`Sector concentration (Eq 71): HHI = ${num(b.hhi, 2)} (1 = entirely in one sector).`, `Is it all in one industry? (Eq 71) HHI = ${num(b.hhi, 2)}, where 1 means everything is in one sector.`] : "",
          me ? [`${esc(r.symbol)} is included: <b>${pct(me.weight, 1)}</b> of capital, ${pct(me.risk_share, 0)} of the risk.`, `${esc(r.symbol)} is in it, with <b>${pct(me.weight, 1)}</b> of the money and ${pct(me.risk_share, 0)} of the risk.`] : [`${esc(r.symbol)} is not included (its expected return does not justify a position after risk and costs).`, `${esc(r.symbol)} is not in it (its expected gain wasn't good enough after risk and costs).`],
        ])}` : L.p("The portfolio for this market loads with the market data; see the Invest page.", "The portfolio for this market loads together with the market's data; see the Invest page.", "small muted")}
      ${calc("rc", ["risk contributions in a two-asset portfolio", "who carries the risk when you own two things?"], [["w", ["Weight of asset 1 (%)", "Money in thing 1 (%)"], 50, 5], ["s1", ["Volatility 1 (%)", "Swing of thing 1 (%)"], 30, 1], ["s2", ["Volatility 2 (%)", "Swing of thing 2 (%)"], 15, 1], ["rho", ["Correlation (−1 to 1)", "How much they move together (−1 to 1)"], 0.3, 0.05]])}
      ${who("Ledoit & Wolf's shrinkage (2004) is standard in quant portfolio construction; risk contributions and risk budgets are how banks' asset-management arms and risk-parity funds such as Bridgewater's All Weather allocate risk; the HHI is the concentration index used by competition regulators.", "computer-driven funds clean up their tables with the method of Ledoit & Wolf (2004); the parts of banks that manage money, and funds such as Bridgewater's All Weather, share out risk instead of money; the offices that check whether companies are getting too powerful use the HHI.")}
      ${mistakes([["Equal capital is not equal risk: in a 50/50 portfolio of a volatile and a stable asset, most of the risk comes from the volatile one (see the calculator).", "Equal money isn't equal risk: if you put 50/50 into a wild thing and a calm thing, most of the risk comes from the wild one (try the calculator)."], ["Relying on an unadjusted correlation matrix of hundreds of stocks: it is mostly noise until shrunk.", "Trusting the raw table for hundreds of stocks: most of it is chance, until you clean it up."]])}
      ${quiz(["weights of 50%, 30% and 20%. What are the HHI and the effective number of holdings?", "you put 50%, 30% and 20% of your money into three things. What is the HHI, and how many equal holdings is that like?"], "0.25 + 0.09 + 0.04 = 0.38; 1 / 0.38 ≈ 2.6.")}`;
  } });
  CALCS.rc = (v) => {
    const w1 = v.w / 100, w2 = 1 - w1, s1 = v.s1 / 100, s2 = v.s2 / 100, cov = v.rho * s1 * s2;
    const var_ = w1 * w1 * s1 * s1 + w2 * w2 * s2 * s2 + 2 * w1 * w2 * cov, rc1 = w1 * (w1 * s1 * s1 + w2 * cov) / var_;
    return L(`Portfolio volatility <b>${pct(Math.sqrt(var_), 1)}</b>. Asset 1: ${pct(w1, 0)} of capital, <b>${pct(rc1, 0)}</b> of the risk; asset 2: ${pct(1 - rc1, 0)} of the risk.`, `Together they swing <b>${pct(Math.sqrt(var_), 1)}</b> a year. Thing 1 has ${pct(w1, 0)} of the money and <b>${pct(rc1, 0)}</b> of the risk; thing 2 has ${pct(1 - rc1, 0)} of the risk.`);
  };

  LESSONS.push({ id: "costs", part: 4, eqs: [34, 63], title: ["Transaction costs: the main obstacle to short-term trading", "Trading costs: the hidden enemy of short-term trading"], body(r) {
    const st = r.short_term || {}, d63 = D(r, 63), rt = V(r, 63), am = V(r, 34), h1 = (st.horizons || {})["1"], h21 = (st.horizons || {})["21"];
    const less = h21 && isNum(h21.expected_gross) && h21.expected_gross > 0 ? num(h21.expected_gross / Math.max(h1 && h1.expected_gross > 0 ? h1.expected_gross : 1e-9, 1e-9), 0) + " times less" : "less";
    return `${question("every trade incurs costs. How large are they, and when do they eliminate the expected return?", "every trade costs money. How much, and when does it eat up the profit?")}
      ${formula("Corwin-Schultz spread:  S = 2(e^α − 1) / (1 + e^α),  α from two days' highs and lows          round trip = spread + 2 × (fees + stamp duty where charged)          Amihud = average( |daily return| / money traded )",
        [["spread", "bid-ask spread: the difference between the prices buyers pay and sellers receive; estimated from daily highs and lows because free data contain no quotes", "the gap between the price you pay when buying and the price you get when selling. Free data don't show it, so we estimate it from each day's highest and lowest price"], ["round trip", "total cost of a purchase and the subsequent sale", "the cost of buying and later selling"], ["stamp duty", "Hong Kong levies 0.1% on each side for most shares (ETFs and REITs are exempt)", "a tax: Hong Kong takes 0.1% when you buy and again when you sell most shares (not for ETFs and property funds, called REITs)"], ["Amihud", "illiquidity measure: price impact per unit of money traded", "how much the price moves for each unit of money traded (high = thinly traded)"]])}
      ${example(r)}
      ${isNum(rt) ? steps([
        [`Estimated spread: <b>${pct(d63.spread, 3)}</b>; fees per side: ${pct(d63.fees_per_side, 3)}${st.stamp_duty === false ? " (no stamp duty)" : ""}.`, `Our estimate of the gap between buying and selling price: <b>${pct(d63.spread, 3)}</b>. Fees each time you buy or sell: ${pct(d63.fees_per_side, 3)}${st.stamp_duty === false ? " (no stamp duty)" : ""}.`],
        [`Round trip = ${pct(d63.spread, 3)} + 2 × ${pct(d63.fees_per_side, 3)} = ${Q(r).p("cost.trip")}, or ${money(10000 * rt, r.currency)} on ${money(10000, r.currency, 0)}.`, `Buying and selling once = ${pct(d63.spread, 3)} + 2 × ${pct(d63.fees_per_side, 3)} = ${Q(r).n("cost.trip")}. If you trade ${money(10000, r.currency, 0)}, that is ${money(10000 * rt, r.currency)}.`],
        h1 && isNum(h1.expected_gross) ? [`Expected return: ${Q(r).p("return.day")}. ${h1.expected_gross > 0 && isNum(h1.cost_to_expected_gain) ? `Costs consume <b>${pct(h1.cost_to_expected_gain, 0)}</b> of it.` : "After costs the expected return is negative."}`, `The average gain: ${Q(r).n("return.day")}. ${h1.expected_gross > 0 && isNum(h1.cost_to_expected_gain) ? `Costs eat <b>${pct(h1.cost_to_expected_gain, 0)}</b> of it${h1.cost_to_expected_gain > 1 ? ", more than all of it" : ""}.` : "After costs, you lose money on average."}`] : "",
        h21 && isNum(h21.expected_gross) ? [`Over one month the expected return is ${Q(r).p("return.month")}, so the same cost matters ${less}. Trading less frequently is the simplest way to retain more of the return.`, `Over a month the average gain is ${Q(r).n("return.month")}, so the same cost matters ${less}. Trading less often is the easiest way to keep more of what you earn.`] : "",
        isNum(am) ? [`Amihud illiquidity (Eq 34): an average price move of ${pct(am, 4)} per ${r.currency} 1 million traded. ${am > 1e-4 ? "Thinly traded: large orders move the price." : "Liquid: orders of ordinary size do not move the price."}`, `How easily does trading push the price? (Eq 34) For each ${r.currency} 1 million traded, the price moved ${pct(am, 4)} on average. ${am > 1e-4 ? "Few people trade it, so a large order moves the price." : "Many people trade it, so a normal order doesn't move the price."}`] : "",
      ]) : missing("The trading-cost estimate is", "the trading costs")}
      ${calc("cost", ["annual cost of frequent trading", "what trading often costs in a year"], [["c", ["Round-trip cost (%)", "Cost to buy and sell once (%)"], isNum(rt) ? +(rt * 100).toFixed(3) : 0.3, 0.01], ["n", ["Round trips per year", "How often a year you buy and sell"], 50, 5], ["g", ["Expected annual return before costs (%)", "Average yearly gain before costs (%)"], 8, 1]])}
      ${who("every bank trading desk runs transaction-cost analysis (TCA); the Corwin-Schultz high-low estimator (2012) and Amihud's measure (2002) are standard in research when quotes are not available; Hong Kong stamp duty is set by the HK government (0.1% per side since November 2023).", "every trading team at a bank checks what its trades cost; researchers use the two estimates above (Corwin-Schultz 2012, Amihud 2002) when they can't see the buying and selling prices; the Hong Kong government sets the stamp duty (0.1% each way since November 2023).")}
      ${mistakes([["Trading small amounts frequently: fixed fees and the spread consume the return.", "Trading small amounts often: fixed fees and the price gap eat the profit."], ["Using market orders in illiquid stocks: a limit order caps the price paid.", "Buying \"at any price\" (a market order) in a stock that few people trade: with a limit order you decide the highest price you pay."]])}
      ${quiz(["round-trip cost of 0.3%, 50 round trips a year. How much return is lost to costs?", "buying and selling once costs 0.3%, and you do it 50 times a year. How much do you lose to costs?"], ["50 × 0.3% = 15% a year: more than most stocks' expected return.", "50 × 0.3% = 15% a year: more than most stocks earn on average."])}`;
  } });
  CALCS.cost = (v) => {
    const y = v.c * v.n;
    return `Costs = ${v.c}% × ${v.n} = <b>${num(y, 2)}% a year</b>; ${y >= v.g ? `<span class="flag">${L("above the expected return: trading at this frequency loses money on average", "more than the average gain: if you trade this often, you lose money on average")}</span>` : L(`${num(v.g - y, 2)}% a year remains of the expected ${v.g}%`, `${num(v.g - y, 2)}% a year is left of the ${v.g}% you expected`)}.`;
  };

  LESSONS.push({ id: "leverage", part: 4, eqs: [79, 80], title: ["The mathematics of leverage", "What really happens when you borrow to invest (leverage)"], body(r) {
    const st = r.short_term || {}, m21 = (st.horizons || {})["21"], m = st.maintenance_default || 0.25, mc = V(r, 79), d79 = D(r, 79), dec = V(r, 80), d80 = D(r, 80);
    return `${question("how does borrowing affect the return on the investor's own capital?", "what really happens to my money when I borrow to invest?")}
      ${formula("return on your money = L × R − (L − 1) × borrowing rate          margin call when 1 + R ≤ (L − 1) / (L × (1 − m))          leveraged fund drag ≈ (L² − L)/2 × σ²",
        [["L", "leverage: position size ÷ own capital (2 = half borrowed)", "leverage: what you hold ÷ your own money. Example: you have 1,000 and borrow 1,000 to hold 2,000: leverage 2"], ["R", "return of the investment", "how much the investment rises or falls"], ["m", "maintenance margin: the minimum share of the position that must be the investor's own capital", "maintenance margin: the smallest part of what you hold that must be your own money"], ["margin call", "the broker's demand for additional capital; without it, positions are liquidated", "the broker tells you to add money at once; if you don't, it sells your shares"], ["σ²", "annual variance of the index", "the index's swing in a year, squared"]])}
      ${example(r)}
      ${m21 ? steps([
        [`At 2× leverage with a ${pct(m, 0)} maintenance margin, a margin call is triggered by a decline of ${pct(1 - 1 / (2 * (1 - m)), 1)}: (2 − 1) / (2 × (1 − ${num(m, 2)})) = ${num(1 / (2 * (1 - m)), 3)}. At that point ${pct(1 - m / (1 - m), 0)} of the investor's own capital is lost.`, `You hold 2× your own money, and at least ${pct(m, 0)} of it must stay yours. Then a margin call comes when the price has fallen ${pct(1 - 1 / (2 * (1 - m)), 1)}: (2 − 1) / (2 × (1 − ${num(m, 2)})) = ${num(1 / (2 * (1 - m)), 3)}. By then you have lost ${pct(1 - m / (1 - m), 0)} of your own money.`],
        isNum(mc) ? [`Probability of that margin call within one month (Eq 79): ${pct(d79.closed_form_normal, 2)} from the closed-form barrier formula under a normal distribution; <b>${pct(mc, 2)}</b> from the simulation with this ${kind(r)}'s own fat-tailed shocks, monitoring each path's minimum.`, `The chance of that margin call within a month (Eq 79): the simple bell-curve formula says ${pct(d79.closed_form_normal, 2)}. The simulation, which replays how this ${kind(r)} really moved and watches the lowest point on the way, says <b>${pct(mc, 2)}</b>.`] : "",
        [`Typical move of this ${kind(r)}: about ±${Q(r).p("vol.month")}. At 2× leverage, own capital moves about ±${pct(2 * m21.sigma, 1)}.`, `This ${kind(r)} usually moves about ±${Q(r).n("vol.month")}. At 2×, your own money moves about ±${pct(2 * m21.sigma, 1)}.`],
        [`Expected 1-month return at 2× = 2 × ${Q(r).p("return.monthnet")} − 1 × ${pct(0.08 * 21 / 252, 2)} interest = <b>${pct(2 * m21.expected_net - 0.08 * 21 / 252, 2, true)}</b>, while risk doubles. This is why the Kelly check usually indicates that borrowing does not pay.`, `The average month at 2×: 2 × ${Q(r).n("return.monthnet")} − 1 × ${pct(0.08 * 21 / 252, 2)} interest = <b>${pct(2 * m21.expected_net - 0.08 * 21 / 252, 2, true)}</b>, while the risk doubles. That is why the Kelly check usually says that borrowing isn't worth it.`],
        isNum(dec) ? [`This is a ${num(d80.leverage, 0)}× daily fund (Eq 80): with volatility of ${d80.volatility_1y === sigma(r) ? Q(r).p("vol.year") : pct(d80.volatility_1y, 1)}, daily resetting alone costs about <b>${pct(dec, 0)}</b> a year (${pct(d80.per_month, 1)} a month) if the index ends unchanged. Such funds are suited to holding periods of days, not months.`, `This fund moves ${num(d80.leverage, 0)}× the index each day and starts again every morning (Eq 80). The fund swings ${d80.volatility_1y === sigma(r) ? Q(r).n("vol.year") : pct(d80.volatility_1y, 1)}, so the daily restart alone costs about <b>${pct(dec, 0)}</b> a year (${pct(d80.per_month, 1)} a month), even if the index ends where it started. Hold such funds for days, not months.`] : "",
      ]) : missing("The short-term simulation is", "the short-term numbers")}
      ${calc("lev", ["leverage", "borrowing to invest"], [["L", ["Leverage", "Leverage (what you hold ÷ your money)"], 2, 0.5], ["m", ["Maintenance margin (%)", "Part that must stay yours (%)"], Math.round(m * 100), 5], ["R", ["Price change (%)", "Price change (%)"], -10, 5], ["b", ["Interest rate (% a year)", "Interest you pay (% a year)"], 8, 0.5]])}
      ${who("brokers' margin systems and bank structuring desks use this barrier mathematics; the leveraged-fund decay formula comes from Cheng & Madhavan (2009), written at Barclays Global Investors (now part of BlackRock).", "brokers use this math to decide when to ask for more money, and so do the teams at banks that build complicated products. The formula for funds that restart every day is from Cheng & Madhavan (2009), written at Barclays Global Investors (now part of BlackRock).")}
      ${mistakes([["Assuming that 2× leverage doubles the average return: interest and larger swings reduce it.", "Thinking 2× leverage means 2× the average gain: the interest and the bigger swings eat into it."], ["Holding leveraged ETFs for months: daily resetting erodes their value.", "Keeping leveraged ETFs for months: the daily restart eats away their value."]])}
      ${quiz(["3× leverage, maintenance margin 25%. What decline triggers a margin call?", "you hold 3× your own money, and 25% must stay yours. How big a fall brings a margin call?"], "(3 − 1) / (3 × 0.75) = 0.889, so a fall of 11.1%.")}`;
  } });
  CALCS.lev = (v) => {
    const now = v.L > 1 && 1 / v.L <= v.m / 100 + 1e-9;      // the own part is already below what the broker asks for
    const own = v.L * v.R / 100 - (v.L - 1) * v.b / 100 / 12, call = v.L > 1 ? (v.L - 1) / (v.L * (1 - v.m / 100)) - 1 : null;
    return L(`A ${v.R}% price change over one month at ${v.L}× leverage changes own capital by <b>${pct(own, 1, true)}</b>. ${now ? `Own capital is only ${pct(1 / v.L, 0)} of the position, at or below the ${v.m}% maintenance margin: <b>the limit is already passed</b>, so the margin call comes at once; own capital is wiped out at a decline of ${pct(1 / v.L, 0)}.` : call !== null ? `Margin call at a decline of <b>${pct(-call, 1)}</b>; own capital is wiped out at a decline of ${pct(1 / v.L, 0)}.` : "No borrowing, no margin call."}`,
      `If the price moves ${v.R}% in a month and you hold ${v.L}× your own money, your money changes by <b>${pct(own, 1, true)}</b>. ${now ? `Your own part is only ${pct(1 / v.L, 0)} of what you hold, not more than the ${v.m}% that must stay yours. So <b>the limit is already passed</b>: the margin call comes at once. All your money is gone when the price has fallen ${pct(1 / v.L, 0)}.` : call !== null ? `A margin call comes when the price has fallen <b>${pct(-call, 1)}</b>; all your money is gone when it has fallen ${pct(1 / v.L, 0)}.` : "Without borrowing there is no margin call."}`);
  };

  // ============================== Part 6: testing
  LESSONS.push({ id: "testing", part: 5, eqs: [57, 78, 33, 87], title: ["Model validation: out-of-sample testing and backtest bias", "How do we know if a model works? Honest testing"], body(r, ctx) {
    const rc = ((r.short_term || {}).range_check || {})["1"], mk = ctx.mk || {}, ra = (mk.range_accuracy || {})[r.is_etf ? "etfs" : "stocks"] || {}, ra1 = ra["1"];
    return `${question("a model can appear excellent on the data from which it was built. How do we establish that it works on new data?", "a model can look brilliant on the past it was built from. How do we know it works on the future?")}
      ${formula("walk forward: fit on data up to year Y, forecast year Y + 1, move on a year, repeat          Kupiec:  LR = −2 ln[(1−p)^(n−x)·pˣ] + 2 ln[(1−x/n)^(n−x)·(x/n)ˣ]  ~ χ²(1)          calibration:  range shown = c × model range,  c = 1 + n/(n + 125) × (P₈₀(s) − 1), between 0.8 and 1.6",
        [["in-sample", "the data used to estimate the model (performance there is always flattering)", "the data the model learned from (it always looks good there)"], ["out-of-sample", "data not used in estimation: the only valid test", "data the model never saw: the only honest test"], ["n, x, p", "number of days tested, number of exceptions (breaches) and nominal breach rate", "how many days were tested, how many times it missed, and how often it said it would miss. Example: n = 250 days, x = 6 misses, p = 1%"], ["s, P₈₀(s)", "for each past test window, the factor by which the range had to be widened to contain the move (n = number of windows here); P₈₀ is the 80th percentile of these factors", "for each past test, how many times wider the range had to be to catch the move (n = the number of these tests here); P₈₀ is the number that is enough in 80% of them"]])}
      ${example(r)}
      ${rc && rc.ok ? steps([
        [`The volatility models were estimated on earlier prices, then produced 80% intervals for ${rc.n} out-of-sample days.`, `The models of how much it swings first learned from older prices. Then they gave an "8 in 10" range for each of ${rc.n} days they had never seen.`],
        [`The realized move fell within the interval on <b>${pct(rc.inside_rate, 0)}</b> of those days (nominal coverage: 80%).`, `The real move landed inside the range on <b>${pct(rc.inside_rate, 0)}</b> of those days (the promise: 80%).`],
        isNum(rc.breach_05_rate) ? [`Losses exceeded the 1-in-20 level (95% VaR) on <b>${pct(rc.breach_05_rate, 1)}</b> of days (nominal: 5%).`, `It fell past the 1-in-20 loss level on <b>${pct(rc.breach_05_rate, 1)}</b> of the days (the promise: 5%).`] : "",
        ra1 ? [`Across all ${num(ra1.n_securities, 0)} ${r.is_etf ? "funds" : "stocks"} in this market: coverage of ${pct(ra1.inside_rate, 1)} over ${num(ra1.n, 0)} security-days, breaches of the 1-in-20 loss level on ${pct(ra1.breach_05_rate, 1)} and of the 1-in-100 level on ${pct(ra1.breach_01_rate, 2)}.`, `For all ${num(ra1.n_securities, 0)} ${r.is_etf ? "funds" : "stocks"} in this market together: inside the range on ${pct(ra1.inside_rate, 1)} of ${num(ra1.n, 0)} days, beyond the 1-in-20 loss on ${pct(ra1.breach_05_rate, 1)}, beyond the 1-in-100 loss on ${pct(ra1.breach_01_rate, 2)}.`] : "",
        isNum(V(r, 87)) ? (() => { const d = D(r, 87), w = (i) => (V(r, 87) < 0.995 ? ["narrower than the model's", "a little narrower than the model says"] : V(r, 87) > 1.005 ? ["wider than the model's", "a little wider than the model says"] : ["practically unchanged", "almost unchanged"])[i];
          return [`Calibrated price ranges (Eq 87): the next-day range on this site is c = <b>${num(V(r, 87), 3)}</b> times the model range, so ${w(0)}${isNum(d.factor_1w) ? `; the one-week range ${num(d.factor_1w, 3)} times` : ""}. c comes only from ${num(d.test_windows, 0)} past test windows of this ${kind(r)}.${isNum(d.later_half_inside_raw) ? ` Check: with c learned from the first half, ${pct(d.later_half_inside_calibrated, 0)} of the moves in the later half fell inside, against ${pct(d.later_half_inside_raw, 0)} without it (nominal: 80%).` : ""}`,
            `Our price ranges correct themselves (calibrated ranges, Eq 87): the range you see for the next day is c = <b>${num(V(r, 87), 3)}</b> times the model's range, so ${w(1)}${isNum(d.factor_1w) ? `; for one week it is ${num(d.factor_1w, 3)} times` : ""}. We learned c only from ${num(d.test_windows, 0)} past tests of this ${kind(r)}.${isNum(d.later_half_inside_raw) ? ` Does it help? We learned c from the first half of the tests: in the later half ${pct(d.later_half_inside_calibrated, 0)} of the moves then fell inside, against ${pct(d.later_half_inside_raw, 0)} without it (the promise: 80%).` : ""}`]; })() : "",
        [`Regulators assess banks' risk models with the same exception count: the Basel "traffic light" (Kupiec, Eq 57) counts breaches of the 99% VaR over 250 days: 0–4 green, 5–9 yellow, 10 or more red (higher capital requirement).`, `Those who supervise banks check their risk models with the same counting test, the Basel "traffic light" (Kupiec, Eq 57). Over 250 days, how often did the bank lose more than its 99% VaR, a loss that should be passed on only 1 day in 100? 0–4 times is green, 5–9 yellow, 10 or more red (then the bank must keep more money aside).`],
      ]) : missing("The out-of-sample interval test is", "this test of its ranges")}
      ${L.p("<b>Survivorship bias, the principal flaw of free-data backtests:</b> the 1-year stock-ranking test follows today's constituents back in time. Companies that shrank, were acquired or failed are missing, so the sample consists of survivors and any test on it is overstated. Institutional investors avoid this with point-in-time databases (for example CRSP, which retains delisted shares). Here, company size and trading volume (the signals it distorts most) are disabled, and every other signal may be used only in the direction supported by published research. The 1-year test results should still be read as an upper bound.",
        "<b>The trap in every free test of the past (survivorship bias):</b> our 1-year stock-ranking test follows today's companies back in time. Companies that shrank, were bought or went bust are missing. So the list is full of winners, and any test on it looks too good. <span class=\"eg\">Example: 100 companies started and 20 went bust. If you study only the 80 that are left, the past looks better than it was.</span> Professional funds pay for data that also keep the companies that disappeared (for example CRSP). Here we switched off the two signals this distorts most, company size and trading volume, and every other signal may only be used in the direction that published research found. Still, read the 1-year test results as the best case.", "small")}
      ${L.p("Directional accuracy of the short-term models is only about 50–54%, so they receive little weight. The Track record page reports every test at market level.", "Will the price rise or fall? The short-term models are right only about 50–54% of the time, so they get little say. The Track record page shows every test for the whole market.", "small")}
      ${calc("kupiec", ["the Basel traffic-light test", "the Basel \"traffic light\""], [["n", ["Days tested", "Days tested"], 250, 10], ["x", ["Exceptions (days on which the loss exceeded VaR)", "Days the loss was bigger than the limit (VaR)"], 6, 1], ["p", ["Nominal breach rate (%)", "How often it said it would miss (%)"], 1, 0.5]])}
      ${who("the Basel traffic-light test (1996, built on Kupiec 1995) is applied to banks' VaR models; walk-forward testing is standard at quant funds; CRSP's survivorship-free data are the academic and industry standard.", "those who supervise banks use the Basel traffic light (1996, built on Kupiec 1995) to check the banks' own loss limits (VaR); computer-driven funds always test on later data, as we do; universities and funds use the CRSP data, which keep the companies that disappeared.")}
      ${mistakes([["Relying on a backtest that was tuned on the same data.", "Believing a test of the past that was adjusted until it looked good on that same past."], ["Testing a strategy only on companies that exist today.", "Testing a plan only on companies that still exist today."], ["Trusting any website (this one included) that publishes no out-of-sample test.", "Trusting any website (this one included) that shows no test on data its model had never seen."]])}
      ${quiz(["a 99% VaR model is backtested over 250 days with 11 exceptions. Which traffic-light zone applies?", "a model names a loss that should be passed on only 1 day in 100 (a 99% VaR). In 250 days, it was passed on 11 days. Which color of the traffic light is that?"], ["Red (10 or more exceptions): the model materially underestimates risk.", "Red (10 or more misses): the model makes the risk look much smaller than it is."])}`;
  } });
  CALCS.kupiec = (v) => {
    if (v.x > v.n) return `<span class="flag">${L("More exceptions than days tested: check the two numbers.", "There can't be more misses than days tested: check the two numbers.")}</span>`;
    const n = Math.max(Math.round(v.n), 1), x = Math.min(Math.max(Math.round(v.x), 0), n), p = Math.min(Math.max(v.p / 100, 1e-6), 0.5);
    const ll0 = (n - x) * Math.log(1 - p) + x * Math.log(p), ph = x / n;
    const ll1 = (x > 0 ? x * Math.log(ph) : 0) + (n - x > 0 ? (n - x) * Math.log(1 - ph) : 0);
    const lr = Math.max(-2 * (ll0 - ll1), 0), pv = 2 * (1 - Phi(Math.sqrt(lr)));
    const zone = n === 250 && Math.abs(p - 0.01) < 1e-9 ? (x <= 4 ? "🟢 green" : x <= 9 ? "🟡 yellow" : "🔴 red") : null;
    const z = zone ? ` ${L("Basel zone", "Traffic light")}: <b>${zone}</b>.` : "";
    return `${L(`Expected exceptions ${num(n * p, 1)}, observed ${x}. LR = <b>${num(lr, 2)}</b>, p-value <b>${num(pv, 3)}</b>: ${pv < 0.05 ? "the model is rejected (exceptions inconsistent with the nominal rate)" : "consistent with the nominal rate"}.`,
      `It should miss about ${num(n * p, 1)} times; it missed ${x}. Test number LR = <b>${num(lr, 2)}</b>. If it kept its promise, a result this far off would come up with a chance of <b>${num(pv, 3)}</b> (the p-value; 1 = always). ${pv < 0.05 ? "So it fails: the misses don't fit its promise" : "So the misses fit its promise"}.`)}${z}`;
  };

  LESSONS.push({ id: "performance", part: 5, eqs: [30, 59, 58, 60], title: ["Performance evaluation: Sharpe ratios, the deflated Sharpe ratio and forecast scoring", "Skill or luck? Fair scores for returns and forecasts"], body(r, ctx) {
    const sh = V(r, 30), d30 = D(r, 30), ev = ((ctx.mk || {}).evaluation || {}), ls = ev.long_short || {}, ds = ls.deflated_sharpe || {}, pb = ev.pinball || {}, ic = ev.ic || {};
    const pbt = (w) => Object.entries(pb).map(([k, x]) => `${pct(+k, 0)} ${w} ${num(x, 3)}`).join(", ");
    return `${question("returns look strong. Do they reflect skill, or luck that will not persist?", "the returns look good. Was it skill, or luck that will run out?")}
      ${formula("Sharpe = (R − r_f) / σ          Sortino = (R − r_f) / σ_down          DSR = Φ[ (SR − SR₀)·√(T − 1) / √(1 − γ₃·SR + (γ₄ − 1)/4·SR²) ]          pinball loss = τ·(y − q) if y ≥ q, else (1 − τ)·(q − y)",
        [["Sharpe", "return in excess of cash per unit of volatility", "how much more than cash you earned, for each unit of swing. Example: 8% more than cash with swings of 16% a year = 0.5"], ["σ_down", "downside volatility (losing periods only)", "how much it swings, counting only the losing periods"], ["SR₀", "the maximum Sharpe ratio expected by chance after N strategy trials", "the best Sharpe you would expect from luck alone after trying N plans. Example: if 20 people each toss a coin 10 times, one of them will probably get 8 or more heads, by luck"], ["T", "number of periods", "how many periods there are (here: months)"], ["γ₃, γ₄", "skewness and kurtosis of the returns (fat tails reduce the precision of a Sharpe ratio)", "two numbers for the shape of the returns: how lopsided they are, and how many extreme months there are. Extreme months make a Sharpe ratio less certain"], ["q, τ", "a forecast quantile (e.g. the 10th percentile) and its level", "one line of a forecast range and its level. Example: for the 10% line, the result should end below it 1 time in 10"]])}
      ${example(r)}
      ${steps([
        isNum(sh) ? [`Over the last 3 years (monthly returns, Eq 30): Sharpe <b>${num(sh, 2)}</b>, Sortino ${num(d30.sortino, 2)}, maximum drawdown ${pct(d30.max_drawdown_3y, 0)}. Above 1 is very good for a single stock over 3 years, but 3 years is a short sample.`, `Over the last 3 years (month by month, Eq 30): Sharpe <b>${num(sh, 2)}</b>; Sortino ${num(d30.sortino, 2)} (the same, but only bad swings count); worst fall from a high ${pct(d30.max_drawdown_3y, 0)}. Above 1 is very good for a single stock over 3 years, but 3 years is short.`] : "",
        isNum(ls.sharpe_annual) && (ic.n || 0) >= 24 ? [`The stock-ranking model's long-short (top-minus-bottom) portfolio in the ${esc(r.market)} market: Sharpe ${num(ls.sharpe_annual, 2)} over ${ls.months} months. Adjusted for the ${ds.n_trials} model variants tried, fat tails and sample length, the deflated Sharpe ratio (Eq 59) gives a <b>${pct(ds.dsr, 0)}</b> probability that the true Sharpe exceeds zero. (Survivorship bias still inflates it: ${lref("testing")}.)`, `Suppose you had bought the stocks our ranking model liked most and bet against those it liked least (${esc(r.market)} market): Sharpe ${num(ls.sharpe_annual, 2)} over ${ls.months} months. But we tried ${ds.n_trials} versions of the model, some months were extreme, and the test was only so long. With all that counted (the deflated Sharpe ratio, Eq 59), the chance that the true Sharpe is above zero is <b>${pct(ds.dsr, 0)}</b>. (It still looks better than it should, because companies that failed are missing: ${lref("testing")}.)`] : "",
        isNum(pb["0.1"]) ? [`The 1-year intervals are scored with the pinball loss (Eq 58): ${pbt("quantile")}. Lower is better; it rewards intervals that are both calibrated and narrow.`, `The 1-year ranges get penalty points (the pinball loss, Eq 58): ${pbt("line")}. Fewer is better: a range must be honest and narrow at the same time.`] : "",
        isNum(ic.t_nw) ? [`Returns over overlapping 12-month windows are not independent, so t-statistics use Newey-West standard errors (Eq 60), which are wider and more conservative: IC t = ${num(ic.t_nw, 1)}.`, `Results over 12 months overlap, so they are not separate pieces of evidence. <span class="eg">Example: the year that starts in January and the year that starts in February share 11 months.</span> We therefore use a stricter test (Newey-West, Eq 60): for the order given by our ranking model (IC) it gives t = ${num(ic.t_nw, 1)}; the higher, the less it looks like luck.`] : "",
      ])}
      ${calc("dsr", ["the deflated Sharpe ratio", "skill or luck? (the deflated Sharpe ratio)"], [["sr", ["Sharpe ratio (annual)", "Sharpe ratio (yearly)"], 1, 0.1], ["y", ["Years of monthly returns", "Years of monthly results"], 3, 1], ["n", ["Strategies tried", "How many plans were tried"], 20, 1]])}
      ${who("funds are evaluated on the Sharpe ratio (Sharpe 1966, Nobel Prize 1990); the deflated Sharpe ratio (Bailey & López de Prado 2014) guards against backtest overfitting at quant funds; the pinball loss scores forecast ranges in forecasting competitions (M4, M5); Newey-West standard errors (1987) are standard in finance research.", "every fund is judged on its Sharpe ratio (Sharpe 1966, Nobel Prize 1990); computer-driven funds use the stricter, deflated one (Bailey & López de Prado 2014), so that lucky tests don't fool them; forecasting competitions (M4, M5) score ranges with the pinball loss; researchers use Newey-West (1987) when results overlap.")}
      ${mistakes([["Comparing a strategy's Sharpe ratio without asking how many strategies were tried.", "Being impressed by a Sharpe ratio without asking how many plans were tried."], ["Judging skill on 2–3 years of returns.", "Judging skill on 2–3 years of results."]])}
      ${quiz(["a fund tested 50 strategies and presents the best one, with a Sharpe of 1 over 3 years. Is this convincing?", "a fund tried 50 plans and shows you the best one, with a Sharpe of 1 over 3 years. Impressive?"], ["Not particularly: the best of 50 random strategies often looks that good by chance (see the calculator).", "Not really: the best of 50 random plans often looks that good by luck. Try it in the calculator."])}`;
  } });
  CALCS.dsr = (v) => {
    const T = Math.max(Math.round(v.y * 12), 2), sr = v.sr / Math.sqrt(12), N = Math.max(Math.round(v.n), 1), g = 0.5772156649;
    const sr0 = N > 1 ? Math.sqrt(1 / T) * ((1 - g) * PhiInv(1 - 1 / N) + g * PhiInv(1 - 1 / (N * Math.E))) : 0;
    const z = (sr - sr0) * Math.sqrt(T - 1) / Math.sqrt(1 + 0.5 * sr * sr);
    const tail = `<b>${pct(Phi(z), 0)}</b>${Phi(z) < 0.95 ? " (below 95%: not convincing)" : ""}`;
    return L(`Chance alone would produce a maximum monthly Sharpe of about ${num(sr0, 3)} (${num(sr0 * Math.sqrt(12), 2)} a year). Probability that the true Sharpe exceeds zero: ${tail}.`, `With luck alone, the best of these plans would show a Sharpe of about ${num(sr0, 3)} a month (${num(sr0 * Math.sqrt(12), 2)} a year). The chance that this one is really above zero: ${tail}.`);
  };

  // ============================== Part 7: putting it together
  // the limit that decides how much to buy, as [professional, plain]
  const LIMIT = { kelly: ["the Kelly fraction", "the Kelly formula"], concentration_cap: ["the concentration cap", "the most allowed in one thing"], expected_shortfall_cap: ["the expected-shortfall budget", "the limit for a very bad year"], liquidity_cap: ["the liquidity cap", "how little of it is traded"],
    rating_not_buy: ["the rating, which precludes a purchase", "the rating, which says not to buy"], expected_return_below_cash: ["an expected return below cash", "an average gain below what cash pays"] };
  LESSONS.push({ id: "workflow", part: 6, eqs: [89], title: ["Integrated case study: the investment-bank analyst's workflow in 8 steps", "Put it all together: study it like an analyst at a big bank, in 8 steps"], body(r, ctx) {
    const c = r.currency, fc = r.forecast || {}, sc = r.scorecard || {}, st = r.short_term || {}, fv = r.fair_value || {}, fin = r.financials || {};
    const S = r.stress || [], worst = S.length ? S.reduce((a, b) => (b.this < a.this ? b : a)) : null, ex = ((sc.sizing || {}).example_100k_balanced) || {};
    const flags = [], zone = D(r, 12).zone || "", ZN = { safe: ["safe zone", "safe zone"], gray: ["gray zone", "gray zone, unclear"], distress: ["distress zone", "danger zone"] }[zone] || [esc(zone), esc(zone)];
    if (!r.is_etf) {
      if (isNum(V(r, 11))) flags.push([`${V(r, 11) >= 7 ? "✅" : V(r, 11) <= 3 ? "⚠️" : "➖"} Piotroski `, `${V(r, 11)}/9`, "", " health tests passed"]);
      if (EQ(r, 12).status === "used") flags.push([`${zone === "safe" ? "✅" : zone === "distress" ? "⚠️" : "➖"} `, `Altman Z ${num(V(r, 12), 2)}`, ` (${ZN[0]})`, ` (bankruptcy test: ${ZN[1]})`]);
      if (isNum(V(r, 83))) flags.push([`${V(r, 83) > 3 ? "✅" : V(r, 83) < 1.5 ? "⚠️" : "➖"} distance to default `, num(V(r, 83), 1), "", " (yearly swings away from failing to pay its debts)"]);
      if (isNum(V(r, 13))) flags.push([V(r, 13) > -1.78 ? "⚠️ Beneish flag" : "✅ no Beneish flag", ` (M = ${num(V(r, 13), 2)})`, "", V(r, 13) > -1.78 ? ": a warning that profits may be dressed up" : ": no sign of dressed-up profits"]);
      if (isNum(V(r, 42))) flags.push([`${V(r, 42) > 0.05 ? "⚠️" : "✅"} accruals `, pct(V(r, 42), 1), " of assets", " (profit that isn't cash yet, compared with everything it owns)"]);
    }
    const yrs = (fin.years || []).filter((y) => isNum(y.revenue));
    const ly = yrs[yrs.length - 1], fx = fin.fx_to_trading || 1;
    const dn = (r.errors || []).slice(0, 2).map((x) => (window.WORDS ? window.WORDS.tr(x) : [x, x])), dnotes = (i) => dn.map((x) => esc(x[i]).replace(/\.$/, "")).join("; ");
    const roe = (i) => (lastRoe(r).below ? (i === "p" ? "not meaningful, because shareholders' equity is negative" : "a number without meaning here, because it owes more than it owns") : !isNum(ly.roe) ? "not known" : ly.roe === roeAvg(r) ? Q(r)[i]("roe.avg") : `${pct(ly.roe, 1)} (average equity, ${esc(String(ly.year).slice(0, 4))})`);
    const cagr = isNum(fin.revenue_cagr), LM = LIMIT[ex.binding_constraint] || [esc(String(ex.binding_constraint || "").replace(/_/g, " ")), esc(String(ex.binding_constraint || "").replace(/_/g, " "))];
    const h3 = (pro, plain) => `<h3>${L(pro, plain)}</h3>`, lots = r.board_lot && r.board_lot > 1;
    const WS = worst ? (window.WORDS ? window.WORDS.scenario(worst.scenario) : [worst.scenario, worst.scenario]) : ["", ""];
    return `${L.p(`Professional analysts follow the same sequence of steps each time, document each finding, and only then reach a conclusion. That sequence is applied below to <b>${esc(r.name)}</b> with this site's figures. Each step links to the relevant lesson.`, `Professional analysts don't jump to a conclusion. They go through the same steps every time, write down each answer, and only then decide. Here are those steps for <b>${esc(r.name)}</b>, with this site's numbers. Each step links to the lesson that explains it.`)}
      ${h3("Step 1. Verify the data and review the business", "Step 1. Check the data and understand the business")}
      ${steps([
        [`Price ${money(r.price, c)} on ${esc(window.METRICS.day(r.price_date))}${r.market_cap ? `; market capitalization ${big(r.market_cap, c)}` : ""}; sector: ${esc(r.sector || "–")}.`, `Price ${money(r.price, c)} on ${esc(window.METRICS.day(r.price_date))}${r.market_cap ? `; all its shares together cost ${big(r.market_cap, c)}` : ""}; type of business (sector): ${esc(r.sector || "–")}.`],
        ly ? [`Latest full year (${esc(String(ly.year).slice(0, 4))}): revenue ${big(ly.revenue * fx, c)}, net margin ${pct(ly.net_margin, 1)}, return on equity ${roe("p")}${cagr ? `; revenue growth ${Q(r).p("growth.years")}` : ""}.`, `Latest full year (${esc(String(ly.year).slice(0, 4))}): sales of ${big(ly.revenue * fx, c)}; profit was ${pct(ly.net_margin, 1)} of sales, and the return on equity (profit compared with what belongs to its shareholders) was ${roe("n")}${cagr ? `; sales changed by ${Q(r).n("growth.years")}` : ""}.`]
          : r.is_etf ? ["A fund has no company accounts; it is analyzed from prices, risk and costs.", "This is a fund. It has no company accounts, so we look at its price, its risk and its costs."] : ["Financial statements for this security are incomplete.", "We don't have all of its company accounts."],
        dn.length ? [`Data notes: ${dnotes(0)}.`, `Notes about the data: ${dnotes(1)}.`] : ["No data problems were identified.", "We found no problems in the data."],
      ])}
      ${h3(`Step 2. Apply several valuation methods and draw a "football field" (${lref("dcf", "DCF")}, ${lref("comps", "comps")}, ${lref("othervalue", "other models")})`, `Step 2. Work out the value in several ways and draw a "football field" (${lref("dcf", "future cash")}, ${lref("comps", "similar companies")}, ${lref("othervalue", "other ways")})`)}
      ${L.p("Investment banks do not rely on a single valuation. Each method is shown as a range (obtained by varying its key assumptions) on one chart, with today's price as a reference line. The position of most bars relative to that line is the main message.", "Big banks never trust just one way of working out the value. They draw each way as a bar, from a low to a high guess, and today's price as a line. Are most bars to the right of the line? Then most methods say it is worth more than it costs. Are they to the left? Then it is worth less.", "small")}
      <div class="ff" data-ff="1"></div>
      ${fv.value ? L.p(`The methods applicable to this company are combined into a fair value of <b>${money(fv.value, c)}</b>, ${pct(fv.value / r.price - 1, 0, true)} relative to today's price${isNum(fv.upside_vs_market) ? ` (${pct(fv.upside_vs_market, 0, true)} after adjusting for the median gap of stocks in this market)` : ""}.${window.METRICS.notBelieved(r) ? ` ${window.METRICS.wildWhy(r)[0]}.` : ""}`, `Our estimate mixes the methods that fit this company: we think it is worth <b>${money(fv.value, c)}</b> per share (its fair value), ${pct(fv.value / r.price - 1, 0, true)} compared with today's price${isNum(fv.upside_vs_market) ? ` (${pct(fv.upside_vs_market, 0, true)} if you allow for the gap that most stocks in this market show)` : ""}.${window.METRICS.notBelieved(r) ? ` ${window.METRICS.wildWhy(r)[1]}.` : ""}`, "small") : ""}
      ${(() => { const u = sc.uncertainty, p = (u || {}).parts || {}, st5 = r.is_etf ? null : window.SIMPLE.stars(r);
        if (!u || !isNum(u.value)) return "";
        if (r.is_etf) return L.p(`Uncertainty rating (Eq 89): <b>${esc(u.level)}</b>. A fund has no fair value here, so its rating is its volatility: ${Q(r).p("vol.year")}.`, `How unsure are we? (uncertainty rating, Eq 89) <b>${esc(u.level)}</b>. We make no value estimate for a fund, so this looks only at how much its price swings: ${Q(r).n("vol.year")}.`, "small");
        if (![p.models, p.market, p.price].every(isNum)) return L.p(`Uncertainty rating (Eq 89): U = <b>${num(u.value, 3)}</b>: <b>${esc(u.level)}</b>.`, `How unsure are we? (uncertainty rating, Eq 89) U = <b>${num(u.value, 3)}</b>: <b>${esc(u.level)}</b>.`, "small");
        const f = `U = √(${num(p.models, 3)}² + ${num(p.market, 3)}² + ${num(p.price, 3)}²) = <b>${num(u.value, 3)}</b>: <b>${esc(u.level)}</b>`;
        return L.p(`Uncertainty rating (Eq 89): ${f}. The three parts: dispersion between the valuation models, half the log distance between price and fair value, and half the volatility (${Q(r).p("vol.year")}).${st5 ? ` This level asks for a margin of safety of <b>${pct(st5.D, 0)}</b>: for 5 stars the price must be that far below value${st5.usual === null ? "" : ", after allowing for the median gap of this market"}.` : ""}`,
          `How unsure are we about this value? (uncertainty rating, Eq 89) ${f}. It has three parts: how much the methods disagree, how far the price is from our value, and half of how much the price swings (${Q(r).n("vol.year")}).${st5 ? ` The less sure we are, the bigger the discount we ask for: here <b>${pct(st5.D, 0)}</b> below our value for 5 stars${st5.usual === null ? "" : ", after allowing for the gap that most stocks in this market show"} (the margin of safety).` : ""}`, "small"); })()}
      ${h3(`Step 3. Assess financial health and earnings quality (${lref("health", "health")}, ${lref("quality", "red flags")})`, `Step 3. Is the company healthy, and are its profits real? (${lref("health", "health")}, ${lref("quality", "warning signs")})`)}
      ${flags.length ? L.p(flags.map((x) => x[0] + x[1] + x[2]).join(" · "), flags.map((x) => x[0] + x[1] + x[3]).join(" · "), "small") : r.is_etf ? L.p("Not applicable to a fund.", "A fund has no company accounts to check.", "small muted") : L.p("Insufficient accounting data.", "We don't have enough of its accounts.", "small muted")}
      ${h3(`Step 4. Measure the risk (${lref("volatility", "volatility")}, ${lref("var", "VaR")}, ${lref("stress", "stress tests")})`, `Step 4. How much could you lose? (${lref("volatility", "swings")}, ${lref("var", "bad days")}, ${lref("stress", "past crises")})`)}
      ${steps([
        [`Volatility: ${Q(r).p("vol.year")}; typical daily move ±${Q(r).p("vol.day")}.`, `How much it swings: ${Q(r).n("vol.year")}; on a usual day it moves ±${Q(r).n("vol.day")}.`],
        dayAndYear(r),
        isNum((st.frtb || {}).es975_10d) ? [`Basel 10-day Expected Shortfall (97.5%): ${pct(st.frtb.es975_10d, 1)}.`, `The loss that bank rules (Basel) look at: ${pct(st.frtb.es975_10d, 1)} over 10 trading days. That is the average of the very bad cases, the ones worse than 97.5% of all (called Expected Shortfall).`] : "",
        worst ? [`Worst historical crisis: ${esc(WS[0])}, <b>${pct(worst.this, 0)}</b>${worst.kind === "actual" ? "" : " (estimated)"}.`, `Its worst past crisis: ${esc(WS[1])}, <b>${pct(worst.this, 0)}</b>${worst.kind === "actual" ? "" : " (our estimate, because it wasn't listed yet)"}.`] : "",
        isNum(fc.es_99) ? [`1-in-100 adverse year: ${pct(-fc.es_99, 0)} on average (99% Expected Shortfall).`, `A very bad year (1 in 100): ${pct(-fc.es_99, 0)} on average.`] : "",
      ])}
      ${h3(`Step 5. Estimate the expected return (${lref("capm", "CAPM")}, ${lref("ml", "ranking model")}, ${lref("bl", "Black-Litterman")}, ${lref("montecarlo", "Monte Carlo")})`, `Step 5. What can you expect to earn? (${lref("capm", "the fair return")}, ${lref("ml", "the ranking model")}, ${lref("bl", "mixing opinions")}, ${lref("montecarlo", "20,000 futures")})`)}
      ${steps([
        [`Prior: ${Q(r).p("rate.equity")}; after combining the validated views: expected total return ${Q(r).p("return.year")}.`, `The fair return for its risk: ${Q(r).n("rate.equity")}. After mixing in the opinions, each counted by its test results, we expect ${Q(r).n("return.year")}.`],
        [`Probability of a higher price in one year: ${pct(fc.prob_price_up, 0)}; probability of outperforming cash: ${pct(fc.prob_beat_cash, 0)}; 80% interval ${money((fc.price_quantiles || {})["0.1"], c)} to ${money((fc.price_quantiles || {})["0.9"], c)}.`, `Chance that the price is higher in a year: ${pct(fc.prob_price_up, 0)}; chance of doing better than cash: ${pct(fc.prob_beat_cash, 0)}; 8 in 10 outcomes land between ${money((fc.price_quantiles || {})["0.1"], c)} and ${money((fc.price_quantiles || {})["0.9"], c)}.`],
      ])}
      ${h3("Step 6. Compare with the alternatives", "Step 6. Compare it with the others")}
      ${L.p(`Score <b>${num(sc.score, 0)}/100</b>, rated <b>${esc(sc.rating || "–")}</b> (confidence ${esc(sc.confidence || "–")}). The score sums fixed points for value, quality, risk, momentum and the forecast under identical rules for every ${kind(r)}, which allows them to be ranked against each other.`, `Score <b>${num(sc.score, 0)}/100</b>, rated <b>${esc(sc.rating || "–")}</b> (how sure we are: ${esc(sc.confidence || "–")}). The score adds up fixed points for its price, its health, its risk, its trend and our forecast. The rules are the same for every ${kind(r)}, so you can compare them.`, "small")}
      ${h3(`Step 7. Determine the position size (${lref("kelly", "Kelly")}, ${lref("diversify", "diversification")}, ${lref("portfolio", "portfolio")})`, `Step 7. Decide how much to buy (${lref("kelly", "Kelly")}, ${lref("diversify", "owning several things")}, ${lref("portfolio", "the whole portfolio")})`)}
      ${isNum(ex.weight_target) ? L.p(`For a ${money(100000, c, 0)} balanced portfolio: full Kelly indicates ${pct(ex.full_kelly, 0)}; the binding constraint is <b>${LM[0]}</b>, giving a weight of <b>${pct(ex.weight_target, 1)}</b> (${money(ex.amount, c, 0)}, ${num(ex.shares, 0)} share${ex.shares === 1 ? "" : "s"}${lots ? `, in board lots of ${r.board_lot}` : ""}).`, `If you have ${money(100000, c, 0)} and choose the balanced profile: the full Kelly formula says ${pct(ex.full_kelly, 0)}. What decides in the end is <b>${LM[1]}</b>: <b>${pct(ex.weight_target, 1)}</b> of your money (${money(ex.amount, c, 0)}, ${num(ex.shares, 0)} share${ex.shares === 1 ? "" : "s"}${lots ? `; you can only buy them in packs of ${r.board_lot}, called board lots` : ""}).`, "small") : (sc.sizing || {}).allowed === false ? L.p("The rating precludes a purchase, so the position is zero.", "The rating says not to buy, so the amount is zero.", "small") : L.p("Sizing inputs are not available.", "We don't have the numbers to work out an amount.", "small")}
      ${h3(`Step 8. Plan the trade and the exit (${lref("costs", "costs")}, ${lref("leverage", "leverage")})`, `Step 8. Plan how you buy and when you sell (${lref("costs", "costs")}, ${lref("leverage", "borrowing")})`)}
      ${steps([
        [`Round-trip cost: about ${Q(r).p("cost.trip")}. Use a limit order, and avoid trading so frequently that costs consume the return.`, `Trading costs about ${Q(r).n("cost.trip")}. Use a limit order (you set the highest price you will pay), and don't trade so often that costs eat your gain.`],
        st.next_results_date ? [`Next results expected around ${esc(window.METRICS.day(st.next_results_date))}: volatility is typically elevated then. Decide in advance whether to hold through the announcement.`, `It should report its next results around ${esc(window.METRICS.day(st.next_results_date))}: the price moves more than usual then. Decide beforehand if you want to hold it through that day.`] : "",
        [`Document what would invalidate the thesis: the price rising well above the fair-value range, the health indicators deteriorating, or the market moving into its stressed regime (${lref("regimes", "regimes")}). Review after every results announcement.`, `Write down what would change your mind: the price climbing far above what we think it is worth, the health checks turning red, or the market getting nervous (${lref("regimes", "calm and nervous times")}). Look again every time it reports results.`],
        [`Leverage: assess the probability of a margin call first (${lref("leverage", "leverage")}); for most investors, no leverage is the right answer.`, `Thinking of borrowing? First look at the chance of a margin call (${lref("leverage", "borrowing")}): the broker can sell your shares at the worst moment. For most people the right answer is: don't borrow.`],
      ])}
      ${L.p("This illustrates how the figures are derived and how professionals use them. It is educational material, not personal advice: only you know your objectives, time horizon and capacity for loss.", "This shows how the numbers are made and how professionals use them. It is for learning, not personal advice: only you know your goals, how long you can wait and how much you can bear to lose.", "small muted")}`;
  } });

  // The numbers are those of the published row and the words come from site/quickgrade.js, as on the Quick trade card: the two can't disagree
  LESSONS.push({ id: "score", part: 6, eqs: [90], title: ["From signals to one score: the Quick-trade score, and which score answers which question", "From many signals to one score, and which score answers which question"], body(r, ctx) {
    const G = window.QUICKGRADE, all = ctx.quick || {}, row = (all.rows || {})[r.id], max = all.parts || G.PARTS, cap = all.caps || { gate: G.CAP_GATE, news: G.CAP_NEWS, hard: G.CAP_HARD };
    const sc = r.scorecard || {}, st5 = window.SIMPLE.stars(r), rank = V(r, 90), name = (k) => L.split(G.NAMES[k]), word = (s) => G.label(s, (row || {}).no), tests = ((all.history || {}).markets || {})[r.market], w = G.warning(tests, r.market === "HK" ? "Hong Kong" : "US");
    const here = [` In this market now: Buy is ${word(G.BUY) === "Buy" ? "earned" : `not earned, so scores stop at ${cap.gate}`}${tests && w ? `; the warning beside Watch reads "${esc(w[0])}"` : ""}.`];
    const sum = row ? Object.keys(max).reduce((a, k) => a + row.pts[k], 0) : 0, step = row ? (row.ev.st || []).find((x) => /^rank/.test(x[0]) && Math.abs(x[1]) >= 5e-6) : null;
    const why = row ? (row.cap === cap.hard ? row.hard : row.cap === cap.news ? row.danger : row.gates) || [] : [], nk = ["not known", "not known"], two2 = (x) => L(...x);
    const day = row && window.SIMPLE.longDay ? window.SIMPLE.longDay(row.d) : "";
    const map = [[["Quick-trade score", "Quick-trade score"], ["Is now a good moment for a trade of up to 5 trading days?", "Is now a good moment to buy it for up to a week?"], row ? [`${row.g} of 100: ${word(row.g)}`, `${row.g} of 100: ${word(row.g)}`] : nk],
      [["1-year score and rating", "1-year score and rating"], ["Is it worth holding for a year, given its value, quality, risk and trend?", "Is it good to own for a year: price, health, risk and trend?"], isNum(sc.score) ? [`${num(sc.score, 0)} of 100: ${esc(sc.rating || "–")}`, `${num(sc.score, 0)} of 100: ${esc(sc.rating || "–")}`] : nk],
      [["Short-term model rank (Eq 90)", "Short-term model rank (Eq 90)"], ["Where do four models place it in its market for the next days? An input, not a rating.", "Where do four computer models place it among the others for the next days? It feeds another score; it is no advice."], isNum(rank) ? [`${num(rank, 0)} (50 = average)`, `${num(rank, 0)} (50 = average)`] : nk],
      [["Value stars", "Value stars"], ["Is the price far enough below the fair value?", "Is the price far enough below what we think it is worth?"], st5 ? [`${st5.n} of 5`, `${st5.n} of 5`] : r.is_etf ? ["none for a fund", "none for a fund"] : window.METRICS.notBelieved(r) ? ["none: a value more than 3 times the price is not counted as undervalued", "none: we don't count a value of more than 3 times the price as cheap"] : nk],
      [["Uncertainty (Eq 89)", "How unsure we are (Eq 89)"], [`How wide is the range of plausible values? (${lref("workflow")})`, `How wide is the range of sensible values? (${lref("workflow")})`], sc.uncertainty ? [esc(sc.uncertainty.level), esc(sc.uncertainty.level)] : nk]];
    return `${question("the site computes dozens of signals. How do they become one Quick-trade score, and which score answers which question?", "this site works out dozens of signals. How do they become one Quick-trade score? And which score answers which question?")}
      <div style="overflow:auto"><table class="small"><thead><tr><th>${L("Score", "Score")}</th><th>${L("Question it answers", "The question it answers")}</th><th>${esc(r.symbol)}</th></tr></thead><tbody>${map.map((m) => `<tr><td><b>${two2(m[0])}</b></td><td>${two2(m[1])}</td><td>${two2(m[2])}</td></tr>`).join("")}</tbody></table></div>
      ${L.p("The short answer at the top of a stock page and its Quick trade card show the same Quick-trade score.", "The short answer at the top of a stock page and the Quick trade card further down show the same number: the Quick-trade score.", "small")}
      ${formula("Quick-trade score = timing + strength + odds + news + protection, rounded, but never above a limit that applies", Object.keys(max).map((k) => [`0–${max[k]}`, name(k)[0], name(k)[1]]))}
      ${row ? `<p class="small"><b>${L(`Worked example: ${esc(r.symbol)}`, `Worked example with ${esc(r.symbol)}'s own numbers`)}</b>${day ? ` <span class="muted">(${L(`nightly update, close of ${day}`, `from the nightly update, closing prices of ${day}`)})</span>` : ""}</p>
        ${steps([
          [`Sum of the five parts: ${Object.keys(max).map((k) => `${num(row.pts[k], 2)} of ${max[k]}`).join(" + ")} = ${num(sum, 2)}, rounded <b>${num(row.raw, 0)}</b>.`, `Add up the five parts, in the order of the list above: ${Object.keys(max).map((k) => `${num(row.pts[k], 2)} of ${max[k]}`).join(" + ")} = ${num(sum, 2)}, rounded <b>${num(row.raw, 0)}</b>.`],
          isNum(row.cap) ? [`A limit applies: <b>${row.cap}</b> at most. Reason: ${esc(L.split(why[0])[0])}.`, `A limit applies: <b>${row.cap}</b> at most. Why: ${esc(L.split(why[0])[1])}.`] : ["No limit reduces it.", "No limit pulls it down."],
          [`Score <b>${row.g}</b>, label <b>${word(row.g)}</b>.`, `So its score is <b>${row.g}</b>, and the label is <b>${word(row.g)}</b>.`],
          !isNum(rank) ? "" : step ? [`The short-term model rank of ${num(rank, 0)} (Eq 90) enters only here: it changed the expected 5-day result by ${pct(step[1], 3, true)}, one input of the odds part.`, `The short-term model rank of ${num(rank, 0)} (Eq 90) counts only here: it changed the average result we expect over 5 days by ${pct(step[1], 3, true)}, one input of the part about the size of the gain.`]
            : [`The short-term model rank of ${num(rank, 0)} (Eq 90) does not change this score.`, `The short-term model rank of ${num(rank, 0)} (Eq 90) doesn't change this score.`],
        ])}` : missing("The published Quick-trade score is", "its Quick-trade score")}
      ${L.p("<b>Three limits:</b>", "<b>Three limits:</b>", "small")}<ul class="small">
        ${L.li(`${cap.gate} at most, so never a Buy: a condition for a Buy is missing, e.g. an average result after costs that is not reliably above zero, results due within the week, or a kind of trade without a tested record.`, `${cap.gate} at most, so never a Buy: something needed for a Buy is missing. For example, past trades like it did not reliably make money after costs, or the company reports results within the week.`)}
        ${L.li(`${cap.news} at most: bad company news that the price confirms.`, `${cap.news} at most: there is bad news about the company, and the price fell with it.`)}
        ${L.li(`${cap.hard} at most: not sensibly tradable, e.g. too thinly traded.`, `${cap.hard} at most: you can't trade it in a sensible way, for example because too few people trade it.`)}</ul>
      ${L.p(`<b>The label:</b> Buy from ${G.BUY}, Watch from ${G.WATCH}, Avoid below. Buy must be earned in each market's own test: it is shown only while past trades in that score range made money after costs, reliably, in years kept out of the score's averages (the rules were chosen later). Watch is used in every market, with a warning where past trades with ${G.WATCH} to ${G.BUY - 1} points made no money after costs. The test is repeated, so this can change, and there can be days without any Buy.${row ? here[0] : ""}`,
        `<b>The label:</b> Buy from ${G.BUY}, Watch from ${G.WATCH}, Avoid below that. But Buy must be earned in each market's own test. We show it only while past trades with such scores reliably made money after costs, in years kept out of the score's averages (the rules were chosen later). Watch is used in every market, with a warning where past trades with ${G.WATCH} to ${G.BUY - 1} points made no money after costs. We repeat the test, so this can change, and some days have no Buy at all.${row ? here[0] : ""}`, "small")}
      ${L.p("<b>Eq 90, the short-term model rank:</b> each night four models (two linear regressions, boosted trees and a neural network; the last two are machine learning) rank every stock from 0 to 100 for the next days. In tests on past prices it added little, so it only nudges the odds part, and only for some stocks.", "<b>Eq 90, the short-term model rank:</b> each night four models rank every stock from 0 to 100 for the next days. Two fit straight lines; the other two, boosted trees and a neural network, are machine learning: they find patterns by themselves. In tests on past prices it helped only a little. So it only nudges the part about the size of the gain, and only for some stocks.", "small")}
      ${L.p("<b>The 1-year rating is a different question.</b> It has its own score and words: Strong Buy from 75, Buy from 60, Hold from 45, Reduce from 30, Avoid below. A share can be a good company to own for a year and a poor trade for this week, or the reverse, so the two labels may differ.", "<b>The 1-year rating answers a different question.</b> It has its own score and its own words: Strong Buy from 75, Buy from 60, Hold from 45, Reduce from 30, Avoid below that. A share can be good to own for a year and bad to buy for this week, or the other way round. So the two labels may differ.", "small")}
      ${mistakes([["Reading the short-term model rank as a rating: it is one small input.", "Reading the short-term model rank as advice: it is only one small ingredient."], ["Using the 1-year rating to time a trade of a few days.", "Using the 1-year rating to choose the day for a quick trade."]])}
      ${quiz([`the five parts add up to 74, and one condition for a Buy is missing. What is the score?`, `the five parts add up to 74, but one thing needed for a Buy is missing. What is the score?`], [`${cap.gate}: the limit applies, so the label is not Buy.`, `${cap.gate}: the limit pulls it down, so it is no Buy.`])}`;
  } });

  // ------------------------------------------------------------------ football field chart
  // One row per valuation method: a range bar (key assumption changed both ways) with a dot at the base value,
  // and today's price as a vertical line. Ranges come from re-running each model with different inputs.
  function footballRows(r) {
    const rows = [], s = r.dcf_steps, d10 = D(r, 10), d8 = D(r, 8), d7 = D(r, 7), fc = r.forecast || {}, q = fc.price_quantiles || {};
    if (s) {
      const lo = dcfValue(s, s.wacc + 0.01, s.growth_terminal - 0.005), hi = dcfValue(s, s.wacc - 0.01, s.growth_terminal + 0.005);
      if (isNum(lo) && isNum(hi)) rows.push({ name: ["Discounted cash flow", "Future cash (DCF)"], note: ["WACC ±1 point, long-run growth ±0.5 point", "the yearly return needed ±1 point, the long-run growth ±0.5 point"], lo: Math.min(lo, hi), base: s.per_share, hi: Math.max(lo, hi) });
    }
    const cv = ["pe", "ev_ebitda", "pb"].map((k) => d10[k]).filter((x) => isNum(x) && x > 0);
    if (cv.length && isNum(V(r, 10))) rows.push({ name: ["Comparable companies", "Similar companies"], note: ["lowest and highest of the peer multiples", "the lowest and the highest value that similar companies suggest"], lo: Math.min(...cv), base: V(r, 10), hi: Math.max(...cv) });
    if (isNum(V(r, 8)) && isNum(d8.book_per_share)) {
      const lo = riValue(d8, d8.cost_equity + 0.01), hi = riValue(d8, d8.cost_equity - 0.01);
      if (isNum(lo) && isNum(hi)) rows.push({ name: ["Residual income", "Book value + extra profit"], note: ["required return ±1 point", "the yearly return needed ±1 point"], lo: Math.min(lo, hi), base: V(r, 8), hi: Math.max(lo, hi) });
    }
    if (isNum(V(r, 7)) && isNum(d7.dividend_per_share)) {
      const g = d7.growth, d1 = d7.dividend_per_share * (1 + g), f = (re) => (re - g > 0.01 ? d1 / (re - g) : null);
      const lo = f(d7.cost_equity + 0.01), hi = f(d7.cost_equity - 0.01);
      if (isNum(lo) && isNum(hi)) rows.push({ name: ["Dividend discount", "Dividends"], note: ["required return ±1 point", "the yearly return needed ±1 point"], lo, base: V(r, 7), hi });
    }
    if (isNum(q["0.1"]) && isNum(q["0.9"])) rows.push({ name: ["Price in 1 year (simulated)", "Price in 1 year (simulated)"], note: ["80% of outcomes; the dot is the median", "8 in 10 outcomes; the dot is the middle one"], lo: q["0.1"], base: q["0.5"], hi: q["0.9"] });
    return rows;
  }
  // from the business's value to the shareholders': minus net debt, then (holding companies) only the company's own share
  const ownShare = (s) => (isNum(s.parent_share) ? s.parent_share : 1);
  const bridge = (s, c) => ownShare(s) < 1
    ? [`Less net debt (debt − cash) of ${big(s.net_debt, c)}, multiplied by the parent's share of the group, <b>${pct(ownShare(s), 0)}</b> (minority shareholders of its subsidiaries hold the rest; measured as net profit ÷ profit after tax)`,
      `Take off what it owes after using its cash (debt − cash): ${big(s.net_debt, c)}. Its own shareholders get <b>${pct(ownShare(s), 0)}</b> of the group; other people own the rest of its smaller companies (measured as net profit ÷ profit after tax)`]
    : [`Less net debt (debt − cash) of ${big(s.net_debt, c)}`, `Take off what it owes after using its cash (debt − cash): ${big(s.net_debt, c)}`];
  function dcfValue(s, w, gT) {
    const g1 = s.growth_start, N = s.years.length;
    if (w - gT <= 0.01) return null;
    if (s.model === "value_driver") {       // same fade as the engine: growth and return on new capital move linearly
      let nopat = s.nopat0, pvv = 0;
      for (let t = 1; t <= N; t++) {
        const g = g1 + (gT - g1) * (t - 1) / Math.max(N - 1, 1), ronic = s.roic0 + (s.ronic_terminal - s.roic0) * t / N;
        nopat *= 1 + g; pvv += nopat * (1 - Math.min(Math.max(g / ronic, 0), 0.9)) / Math.pow(1 + w, t);
      }
      const tv = nopat * (1 + gT) * (1 - Math.min(Math.max(gT / s.ronic_terminal, 0), 0.9)) / (w - gT);
      return (pvv + tv / Math.pow(1 + w, N) - s.net_debt) * ownShare(s) / s.shares;
    }
    let cf = s.fcff0, pv = 0;
    for (let t = 1; t <= N; t++) { const g = g1 + (gT - g1) * (t - 1) / Math.max(N - 1, 1); cf *= 1 + g; pv += cf / Math.pow(1 + w, t); }
    return (pv + cf * (1 + gT) / (w - gT) / Math.pow(1 + w, N) - s.net_debt) * ownShare(s) / s.shares;
  }
  function riValue(d8, rr) {
    if (!(rr > 0.005)) return null;
    let b = d8.book_per_share, v = b, ri = 0;
    const rho = d8.fade || 0.62;
    for (let t = 1; t <= 12; t++) {
      const roe = d8.roe_long_run + Math.pow(rho, t) * (d8.roe_now - d8.roe_long_run);
      ri = (roe - rr) * b;
      v += ri / Math.pow(1 + rr, t);
      b += roe * b * (1 - d8.payout);
    }
    return v + ri * rho / (1 + rr - rho) / Math.pow(1 + rr, 12);
  }
  function niceTicks(lo, hi, n) {
    const span = hi - lo, raw = span / Math.max(n, 1), mag = Math.pow(10, Math.floor(Math.log10(raw))), f = raw / mag;
    const step = (f < 1.5 ? 1 : f < 2.25 ? 2 : f < 3.5 ? 2.5 : f < 7.5 ? 5 : 10) * mag, out = [];
    for (let x = Math.ceil(lo / step) * step; x <= hi + 1e-9; x += step) out.push(+x.toPrecision(12));
    return out;
  }
  function footballField(el, r) {
    const rows = footballRows(r), c = r.currency, price = r.price;
    if (r.is_etf || rows.length < 2) {
      el.innerHTML = `<p class="small muted">${r.is_etf ? L("A fund is worth its net asset value, so no football field is drawn for it.", "A fund is worth what its holdings are worth (its net asset value), so bankers don't draw a football field for it.") : L("Fewer than two valuation methods apply to this company, so no football field is drawn.", "Fewer than two ways of working out the value fit this company, so there is no football field to draw.")}</p>`;
      return;
    }
    // domain: all ranges and today's price, clipped to 0–3× price so one extreme model can't squash the rest
    let lo = Math.min(price, ...rows.map((x) => x.lo)), hi = Math.max(price, ...rows.map((x) => x.hi));
    lo = Math.max(0, Math.max(lo, price / 3)); hi = Math.min(hi, price * 3);
    const pad = (hi - lo) * 0.06; lo = Math.max(0, lo - pad); hi += pad;
    // drawn at the container's own width so text stays at page size; on phones the labels sit above the bars
    const W = Math.round(Math.max(Math.min(el.clientWidth || 720, 1000), 300)), narrow = W < 560;
    const left = narrow ? 8 : 190, right = 24, top = 30, rowH = narrow ? 50 : 40, H = top + rows.length * rowH + 34, X = (v) => left + (Math.min(Math.max(v, lo), hi) - lo) / (hi - lo) * (W - left - right);
    const ticks = niceTicks(lo, hi, 5), fmt = (v) => money(v, "", v < 100 ? 2 : 0);
    const bars = rows.map((x, i) => {
      const y = top + i * rowH + rowH / 2 + (narrow ? 8 : 0), x1 = X(x.lo), x2 = Math.max(X(x.hi), x1 + 6), cut = x.hi > hi || x.lo < lo;
      return `<g class="ff-row" tabindex="0" data-i="${i}"${L.attr("aria-label", `${x.name[0]}: ${fmt(x.lo)} to ${fmt(x.hi)}, base ${fmt(x.base)}`, `${x.name[1]}: ${fmt(x.lo)} to ${fmt(x.hi)}, normal guess ${fmt(x.base)}`)}>
        <rect x="0" y="${y - rowH / 2}" width="${W}" height="${rowH}" fill="transparent"></rect>
        ${narrow ? `<text x="${left}" y="${y - 14}" font-size="12" fill="var(--text-primary)">${L.svg(esc(x.name[0]), esc(x.name[1]))}</text>` : `<text x="${left - 10}" y="${y + 4}" text-anchor="end" font-size="13" fill="var(--text-primary)">${L.svg(esc(x.name[0]), esc(x.name[1]))}</text>`}
        <rect class="ff-bar" x="${x1}" y="${y - 8}" width="${x2 - x1}" height="16" rx="4" fill="var(--bar)"></rect>
        ${isNum(x.base) ? `<circle cx="${X(x.base)}" cy="${y}" r="5" fill="var(--median)" stroke="var(--surface-1)" stroke-width="2"></circle>` : ""}
        ${cut ? `<text x="${x.hi > hi ? W - right + 4 : left - 4}" y="${y + 4}" font-size="12" fill="var(--text-secondary)" text-anchor="${x.hi > hi ? "start" : "end"}">${x.hi > hi ? "›" : ""}</text>` : ""}
      </g>`;
    }).join("");
    const px = X(price);
    el.innerHTML = `<div class="chart-wrap"><svg viewBox="0 0 ${W} ${H}" width="${W}" height="${H}" style="max-width:100%;height:auto" role="img"${L.attr("aria-label", "Valuation football field: value ranges by method against today's price", "Football field: what the share is worth by each method, against today's price")}>
        ${ticks.map((t) => `<line x1="${X(t)}" x2="${X(t)}" y1="${top - 6}" y2="${H - 30}" stroke="var(--border)" stroke-width="1"></line><text x="${X(t)}" y="${H - 12}" text-anchor="middle" font-size="12" fill="var(--text-secondary)" style="font-variant-numeric: tabular-nums">${fmt(t)}</text>`).join("")}
        ${bars}
        <line x1="${px}" x2="${px}" y1="${top - 10}" y2="${H - 30}" stroke="var(--text-primary)" stroke-width="2"></line>
        <text x="${px}" y="${top - 14}" text-anchor="middle" font-size="12" font-weight="600" fill="var(--text-primary)">Today ${esc(money(price, c))}</text>
      </svg><div class="tooltip"></div></div>
      <p class="small muted">${L("Bars: each method's range; dots: its base value; line: today's price.", "Bars: from each method's low guess to its high guess; dots: its normal guess; line: today's price.")}${rows.some((x) => x.hi > hi || x.lo < lo) ? L(" › = the range extends beyond the chart (see the table).", " › = the bar goes on beyond the chart (see the table).") : ""}</p>
      <details><summary class="small">Show as a table</summary><div style="overflow:auto"><table class="small"><thead><tr><th>Method</th><th>${L("Range derived from", "What we changed to get low and high")}</th><th class="num">Low</th><th class="num">${L("Base", "Normal guess")}</th><th class="num">High</th><th class="num">${L("Base vs price", "Normal guess vs price")}</th></tr></thead><tbody>
        ${rows.map((x) => `<tr><td>${L(esc(x.name[0]), esc(x.name[1]))}</td><td class="small muted">${L(esc(x.note[0]), esc(x.note[1]))}</td><td class="num">${money(x.lo, c)}</td><td class="num">${money(x.base, c)}</td><td class="num">${money(x.hi, c)}</td><td class="num">${pct(x.base / price - 1, 0, true)}</td></tr>`).join("")}
      </tbody></table></div></details>`;
    const svg = el.querySelector("svg"), tip = el.querySelector(".tooltip");
    const show = (g, ev) => {
      const x = rows[+g.dataset.i], box = el.querySelector(".chart-wrap").getBoundingClientRect(), gb = g.querySelector(".ff-bar").getBoundingClientRect();
      tip.textContent = "";
      const v = document.createElement("b"); v.textContent = `${money(x.lo, c)} – ${money(x.hi, c)}`;
      const vs = `${money(x.base, c)} (${pct(x.base / price - 1, 0, true)} vs today)`;
      const n = document.createElement("div"); L.text(n, `${x.name[0]}: base ${vs}`, `${x.name[1]}: normal guess ${vs}`);
      const s2 = document.createElement("div"); s2.className = "muted"; L.text(s2, x.note[0], x.note[1]);
      tip.append(v, n, s2);
      tip.style.display = "block";
      tip.style.left = Math.min(Math.max((ev && ev.clientX ? ev.clientX : gb.left + gb.width / 2) - box.left + 12, 0), box.width - 240) + "px";
      const h = tip.offsetHeight, above = gb.top - box.top - h - 8;
      tip.style.top = (above > 0 ? above : gb.top - box.top + gb.height + 8) + "px";
      g.classList.add("hover");
    };
    const hide = (g) => { tip.style.display = "none"; g.classList.remove("hover"); };
    svg.querySelectorAll(".ff-row").forEach((g) => {
      g.addEventListener("pointermove", (ev) => show(g, ev));
      g.addEventListener("pointerleave", () => hide(g));
      g.addEventListener("focus", () => show(g, null));
      g.addEventListener("blur", () => hide(g));
    });
  }

  // ------------------------------------------------------------------ page
  const EQ_LESSON = {};
  LESSONS.forEach((l) => l.eqs.forEach((n) => { if (!EQ_LESSON[n]) EQ_LESSON[n] = l.id; }));
  let index = null;
  const market = {}, port = {};
  let grades = null;                                      // the published quick-trade scores, for the lesson about the scores
  async function getJSON(url) { try { const x = await fetch(url, { cache: "no-cache" }); return x.ok ? await x.json() : null; } catch (e) { return null; } }

  // the example company by code or by name: { go } when it is clear, else { found, list }: the ones that match, or that look like it
  function find(list, text) {
    const C = window.PAGECORE, hits = C.search(list, text, 6), code = C.normalize(text);
    if (hits.length && (hits.length === 1 || hits[0].s.toUpperCase() === code)) return { go: hits[0], found: true, list: hits };
    return hits.length ? { go: null, found: true, list: hits } : { go: null, found: false, list: String(text || "").trim() ? C.near(list, text, 3) : [] };
  }
  async function page(app, arg) {
    if (!index) index = (await getJSON("data/index.json")) || [];
    const parts = String(arg || "").split("/"), lessonId = parts[1] || null;
    const pick = parts[0] || (index.find((x) => x.s === "AAPL") || index[0] || {}).id;
    let r = await getJSON("data/stocks/" + String(pick).replace(":", "_") + ".json");
    if (!r) { app.innerHTML = `<div class="card"><p class="muted">Data not available yet.</p></div>`; return; }
    r = window.METRICS.honest(r);                    // the same facts as on the stock's own page: nothing worked out with a value nobody can trust
    if (!(r.market in market)) {
      const [mk, pf, qg] = await Promise.all([getJSON(`data/markets/${r.market}.json`), getJSON(`data/portfolios/${r.market}.json`), grades || getJSON("data/quick_grades.json")]);
      market[r.market] = mk; port[r.market] = pf; grades = qg;
    }
    const ctx = { mk: market[r.market], pf: port[r.market], quick: grades };
    const open = lessonId && LESSONS.some((l) => l.id === lessonId) ? lessonId : LESSONS[0].id;
    const names = {}, title = (l) => { const t = titleOf(l, r); return L(esc(t[0]), esc(t[1])); }, part = (l) => L(esc(PARTS[l.part][0]), esc(PARTS[l.part][1]));
    (window.EQUATIONS || []).forEach((e) => { names[e.n] = [e.name, e.np || e.name]; });
    // the equations with a lesson, and the few without one, counted from the lists themselves
    const nEq = (window.EQUATIONS || []).length || Object.keys(EQ_LESSON).length, none = (window.EQUATIONS || []).filter((e) => !EQ_LESSON[e.n]), cov = Object.keys(EQ_LESSON).length;
    const rest = none.length ? [` The other ${none.length} (${none.map((e) => `Eq ${e.n}, ${esc(e.name)}`).join("; ")}) have no lesson; their formulas are on the Score tab of every stock.`, ` The other ${none.length} (${none.map((e) => `Eq ${e.n}, ${esc(e.np || e.name)}`).join("; ")}) have no lesson; you find their formulas on the Score tab of every stock.`] : ["", ""];
    app.innerHTML = `<div class="card plain"><h2>${L("The mathematics behind the site, step by step", "Learn the math, step by step")}</h2>
        ${L.p(`${LESSONS.length} lessons cover ${cov} of the ${nEq} equations used on the site.${rest[0]} Each lesson poses one question, defines the formula symbol by symbol, works it through with actual data for the security you select, provides a calculator, names the institutions that use the method, lists common errors and closes with a test question. The lessons are sequential, starting with lesson 1. The last two combine them: an investment-bank analyst's workflow, and how signals become the site's scores.`, `${LESSONS.length} lessons explain ${cov} of the site's ${nEq} equations.${rest[1]} Each lesson asks one question, explains the formula piece by piece, works it out with the real numbers of the stock or fund you choose, gives you a calculator to try it, tells you which banks and funds use it, shows common mistakes, and ends with a question to check yourself. Start with lesson 1: each lesson builds on the ones before. The last two put everything together: the way an analyst at a big bank works, and how signals become the scores of this site.`)}
        <div class="controls"><label>${L("Security used in the examples", "Use the numbers of")}<input id="sch-q" list="sch-list"${L.attr("placeholder", "ticker or name, e.g. AAPL, 0700, Tencent", "type a code or a name, e.g. AAPL, 0700, Tencent")} value="${esc(r.symbol)}"></label></div>
        <p class="small" id="sch-msg" role="status" hidden></p>
        <datalist id="sch-list">${index.slice(0, 2000).map((x) => `<option value="${esc(x.s)}">${esc(x.n)}</option>`).join("")}</datalist>
        <p class="small muted">${L("Current security:", "Now using")} <b>${esc(r.name)}</b> (${esc(r.symbol)}, ${esc(r.market)}), price ${money(r.price, r.currency)} on ${esc(window.METRICS.day(r.price_date))}. <a href="#/stock/${encodeURIComponent(r.id)}">Open its page</a>.</p>
        <details><summary class="small"><b>Contents</b></summary><ol class="small toc">${LESSONS.map((l, i) => `<li value="${i + 1}">${l.part !== (LESSONS[i - 1] || {}).part ? `<span class="muted">${part(l)}: </span>` : ""}${lref(l.id, title(l))}</li>`).join("")}</ol></details>
        <details><summary class="small"><b>Find an equation</b> (the ${cov} with a lesson)</summary><p class="small eq-index">${Object.keys(EQ_LESSON).map(Number).sort((a, b) => a - b).map((n) => `<a href="#" class="lref" data-l="${EQ_LESSON[n]}"${names[n] ? L.attr("title", names[n][0], names[n][1]) : ""}>${n}</a>`).join(" ")}</p></details></div>
      ${LESSONS.map((l, i) => `${l.part !== (LESSONS[i - 1] || {}).part ? `<h2 class="part-title">Part ${l.part + 1}. ${part(l)}</h2>` : ""}<div class="card lesson" id="lesson-${l.id}"><details ${l.id === open ? "open" : ""}><summary class="lesson-title">Lesson ${i + 1}. ${title(l)}${l.eqs.length ? ` <span class="muted small">Eq ${l.eqs.join(", ")}</span>` : ""}</summary>${safeBody(l, r, ctx)}</details></div>`).join("")}
      <div class="card small muted">${L("These lessons document how the site's figures are derived. They are educational material, not personal advice.", "These lessons explain how the site's numbers are made. They are for learning, not personal advice.")}</div>`;
    const q = document.getElementById("sch-q");
    q.onchange = () => {
      const f = find(index, q.value), msg = document.getElementById("sch-msg");
      msg.hidden = true;
      if (f.go) { location.hash = "#/math/" + encodeURIComponent(f.go.id); return; }
      if (!q.value.trim()) return;
      const names = f.list.map((x) => `<a class="pick" href="#/math/${encodeURIComponent(x.id)}"><b>${esc(x.s)}</b> ${esc(x.n)}</a>`).join("");
      msg.innerHTML = `${f.found ? L("Several match. Select one:", "There is more than one. Which one do you mean?") : L(`No covered stock or ETF matches “${esc(q.value.trim())}”.${f.list.length ? " Similar:" : ""} The examples still use ${esc(r.symbol)}.`, `We found no stock or fund for “${esc(q.value.trim())}”.${f.list.length ? " Did you mean one of these?" : ""} The examples still use ${esc(r.symbol)}.`)}${names}`;
      msg.hidden = false;
    };
    app.querySelectorAll(".lref").forEach((a) => a.addEventListener("click", (ev) => { ev.preventDefault(); goLesson(r, a.dataset.l); }));
    wire(app, r);
    app.querySelectorAll(".ff").forEach((el) => {
      footballField(el, r);
      const d = el.closest("details");  // drawn while hidden it falls back to a default width; redraw when opened
      if (d) d.addEventListener("toggle", () => { if (d.open) footballField(el, r); });
    });
    if (lessonId) goLesson(r, open, true);
  }
  function safeBody(l, r, ctx) {
    try { return l.body(r, ctx); } catch (e) { return `<p class="small flag">${L(`This lesson could not be populated with data for ${esc(r.symbol)} (${esc(e.message)}). Select another security above.`, `This lesson could not be filled with ${esc(r.symbol)}'s numbers (${esc(e.message)}). Pick another stock or fund above.`)}</p>`; }
  }
  function goLesson(r, id, noHash) {
    const card = document.getElementById("lesson-" + id);
    if (!card) return;
    const d = card.querySelector("details");
    if (d) d.open = true;
    card.scrollIntoView({ behavior: noHash ? "auto" : "smooth", block: "start" });
    if (!noHash) history.replaceState(null, "", "#/math/" + encodeURIComponent(r.id) + "/" + id);
  }

  function wire(app, r) {
    app.querySelectorAll(".calc").forEach((box) => {
      const id = box.dataset.calc, out = box.querySelector(".calc-out");
      const good = {};      // the last number of each box that made sense
      box.querySelectorAll("input").forEach((i) => { good[i.dataset.k] = parseFloat(i.defaultValue); });
      const run = (e) => {
        const v = {};
        box.querySelectorAll("input").forEach((i) => {
          const k = i.dataset.k, c = window.SIMPLE.check(i.value, Object.assign({ keep: String(good[k]) }, (LIM[id] || {})[k] || ANY), !!(i.validity && i.validity.badInput));
          if (c.ok) { good[k] = c.v; window.SIMPLE.note(i, null); } else if (e && e.target === i && (e.type === "change" || i.value !== "")) window.SIMPLE.note(i, c.say, true);      // an empty box: not while typing
          v[k] = good[k];
        });
        try {
          if (id === "dcfsens") out.innerHTML = dcfSens(r, v);
          else if (CALCS[id]) out.innerHTML = CALCS[id](v, box);
        } catch (e) { out.innerHTML = L("Invalid input: check the values entered.", "Something isn't right: check the numbers you typed."); }
      };
      box.querySelectorAll("input, textarea").forEach((i) => { i.oninput = run; i.onchange = run; });
      run();
    });
  }
  // DCF again with a different WACC / long-run growth (same cash flows and fade)
  function dcfSens(r, v) {
    const s = r.dcf_steps;
    if (!s) return "";
    const w = s.wacc + v.dw / 100, gT = s.growth_terminal + v.dg / 100, per = dcfValue(s, w, gT);
    if (!isNum(per)) return `<span class="flag">${L("The discount rate must exceed long-run growth (the formula divides by WACC − g).", "The yearly return needed (WACC) must stay above the long-run growth: the formula divides by WACC − g.")}</span>`;
    const chg = pct(per / s.per_share - 1, 0, true), base = money(s.per_share, r.currency);
    return L(`With a WACC of ${pct(w, 2)} and long-run growth of ${pct(gT, 2)}: value per share <b>${money(per, r.currency)}</b> (${chg} relative to the base case of ${base}).`, `If investors need ${pct(w, 2)} a year (WACC) and it grows ${pct(gT, 2)} a year in the long run, one share is worth <b>${money(per, r.currency)}</b> (${chg} compared with the normal guess of ${base}).`);
  }

  window.SCHOOL = { page, Phi, find, CALCS, LIM, lessonFor: (n) => EQ_LESSON[n] || null, lessonCount: () => LESSONS.length,
    lessons: (r) => LESSONS.map((l) => ({ id: l.id, part: l.part, eqs: l.eqs, title: titleOf(l, r) })), SCOPE, dupont, render: (id, r, ctx) => LESSONS.find((l) => l.id === id).body(r, ctx || {}) };      // the lessons without a page, for the tests
})();
