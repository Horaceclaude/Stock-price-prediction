/* "Learn the maths": step-by-step lessons covering every equation the site uses. Each lesson states the question,
   explains the formula symbol by symbol, works it through with the real numbers of the stock or fund the reader picks,
   offers a calculator, names who uses the method (banks, regulators, funds), lists common mistakes and ends with a
   check-yourself question. The last lesson puts everything together the way an investment-bank analyst would. */
(function () {
  "use strict";
  const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const isNum = (x) => typeof x === "number" && isFinite(x);
  const pct = (x, d = 1, sign = false) => isNum(x) ? (sign && x > 0 ? "+" : "") + (x * 100).toFixed(d) + "%" : "–";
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

  // ------------------------------------------------------------------ maths helpers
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
  // Student-t CDF through the regularised incomplete beta function (Numerical Recipes)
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
  const steps = (items) => `<ol class="worked">${items.filter(Boolean).map((x) => `<li>${x}</li>`).join("")}</ol>`;
  // several formulas in one string are separated by 3+ spaces; each gets its own line
  const formula = (f, legend) => `<div class="formula mono">${f.split(/\s{3,}/).map((x) => `<div>${x}</div>`).join("")}</div>${legend ? `<ul class="symbols small">${legend.map(([sym, txt]) => `<li><span class="mono">${sym}</span> = ${txt}</li>`).join("")}</ul>` : ""}`;
  const question = (q) => `<p><b>The question:</b> ${q}</p>`;
  const example = (r) => `<p class="small"><b>Worked example with ${esc(r.symbol)}:</b></p>`;
  const who = (txt) => `<p class="small used-by"><b>🏦 Who uses it:</b> ${txt}</p>`;
  const mistakes = (xs) => `<p class="small"><b>Common mistakes:</b></p><ul class="small">${xs.map((x) => `<li>${x}</li>`).join("")}</ul>`;
  const quiz = (q, a) => `<details class="quiz small"><summary><b>Check yourself:</b> ${q}</summary><p>${a}</p></details>`;
  const missing = (what) => `<p class="small flag">${what} isn't available for this security. Pick another one above to see this step with real numbers.</p>`;
  const calc = (id, title, inputs) => `<div class="calc" data-calc="${id}"><b>Try it yourself: ${title}</b><div class="controls">
    ${inputs.map(([k, label, v, step]) => `<label>${label}<input type="number" data-k="${k}" value="${v}" step="${step || "any"}"></label>`).join("")}</div><div class="calc-out small"></div></div>`;
  const CALCS = {};

  // ------------------------------------------------------------------ lessons
  const PARTS = ["Foundations", "Risk, the way banks measure it", "Value, the way investment banks value companies",
    "Expected return and signals, the way quant funds work", "From forecast to portfolio", "Testing honestly", "Putting it all together"];
  const L = [];
  // cross-reference to another lesson (opened and scrolled to without reloading the page)
  const lref = (id, text) => {
    const i = L.findIndex((l) => l.id === id);
    return i < 0 ? esc(text || "") : `<a href="#" class="lref" data-l="${id}">${text || "lesson " + (i + 1)}</a>`;
  };

  // ============================== Part 1: foundations
  L.push({ id: "returns", part: 0, eqs: [1], title: "Returns and compounding: the language of all the maths", body(r) {
    const c = r.currency, v = V(r, 1), p = r.price, p0 = isNum(v) ? p / Math.exp(v) : null;
    return `${question("how do we measure a gain or a loss, and how do gains grow over many years?")}
      ${formula("simple return  R = P₁ / P₀ − 1          log return  r = ln(P₁ / P₀)          growth  Pₙ = P₀ × (1 + R)ⁿ",
        [["P₀", "the starting price"], ["P₁", "the price later"], ["ln", "the natural logarithm (a calculator button)"], ["n", "the number of years"]])}
      <p class="small">Professionals use <b>log returns</b> because they add up: the log return over a year is simply the sum of the 252 daily log returns. Simple returns don't add (+10% then −10% is not 0%, it is −1%).</p>
      ${example(r)}
      ${isNum(v) ? steps([
        `Today's price: P₁ = ${money(p, c)}.`,
        `Its log return over the last year (Eq 1) was r = ${num(v, 4)}.`,
        `So the price a year ago was P₀ = P₁ / eʳ = ${money(p, c)} / e^${num(v, 4)} = <b>${money(p0, c)}</b>.`,
        `The simple return is R = eʳ − 1 = e^${num(v, 4)} − 1 = <b>${pct(Math.expm1(v), 1, true)}</b>.`,
        `If it kept growing at that pace for 5 years: ${money(1000, c, 0)} × (1 ${Math.expm1(v) >= 0 ? "+" : "−"} ${num(Math.abs(Math.expm1(v)), 4)})⁵ = <b>${money(1000 * Math.exp(5 * v), c, 0)}</b>. (A big if: one year says little about the next.)`,
      ]) : missing("The 1-year return")}
      <p class="small"><b>The cruel maths of losses:</b> after a fall of L you need a gain of L / (1 − L) to get back: −20% needs +25%, −50% needs +100%, −80% needs +400%. That is why risk control comes first.</p>
      ${calc("compound", "how money grows", [["a", "Amount", 1000, 100], ["r", "Return per year (%)", 7, 0.5], ["n", "Years", 10, 1], ["l", "A loss of (%)", 30, 5]])}
      ${who("every bank and fund measures returns this way; compounding is the first chapter of the CFA curriculum.")}
      ${mistakes(["Adding percentages: +50% then −50% leaves you at 75%, not 100%.", "Comparing a 3-year return with a 1-year return without converting to 'per year'."])}
      ${quiz("a stock falls 40%. What gain gets it back to where it started?", "0.40 / (1 − 0.40) = 0.667, so +66.7%.")}`;
  } });
  CALCS.compound = (v) => {
    const fv = v.a * Math.pow(1 + v.r / 100, v.n), need = v.l / (100 - v.l);
    return `${money(v.a, "", 0)} growing ${v.r}% a year for ${v.n} years becomes <b>${money(fv, "", 0)}</b> (×${num(fv / v.a, 2)}). After a ${v.l}% loss you need a <b>${pct(need, 1)}</b> gain to get back.`;
  };

  L.push({ id: "volatility", part: 0, eqs: [1, 47], title: "Volatility: how bumpy is the ride?", body(r) {
    const c = r.currency, vol = D(r, 1).vol_annual, day = isNum(vol) ? vol / Math.sqrt(252) : null, yz = V(r, 47), yz3 = D(r, 47).last_3_months;
    return `${question("how much does the price typically move?")}
      ${formula("σ_daily = standard deviation of daily log returns          σ_year = σ_daily × √252",
        [["σ (sigma)", "volatility: the typical size of a move, up or down"], ["252", "trading days in a year"], ["√", "square root: variances add up over days, so volatility grows with the square root of time"]])}
      <p class="small"><b>The bell-curve rule of thumb:</b> about 2 days in 3 move less than one σ, 19 in 20 less than 2σ. Real markets have more extreme days than the bell curve (fat tails), which ${lref("tails")} handles.</p>
      ${example(r)}
      ${isNum(vol) ? steps([
        `The standard deviation of its daily returns over its history, annualised, is σ_year = <b>${pct(vol, 1)}</b> (Eq 1).`,
        `Per day: σ_daily = ${pct(vol, 1)} / √252 = ${pct(vol, 1)} / 15.87 = <b>${pct(day, 2)}</b>. On ${money(10000, c, 0)} that is about ±${money(10000 * day, c, 0)} on a typical day.`,
        `Per week (5 days): ${pct(day, 2)} × √5 = <b>${pct(day * Math.sqrt(5), 2)}</b>. Per month (21 days): ${pct(day, 2)} × √21 = <b>${pct(day * Math.sqrt(21), 1)}</b>.`,
        isNum(yz) ? `A sharper estimate uses each day's open, high, low and close, not just the close (Yang-Zhang, Eq 47). It needs about 7 times fewer days for the same precision. Last year: <b>${pct(yz, 1)}</b>; last 3 months: <b>${pct(yz3, 1)}</b>${isNum(yz3) && yz3 > yz * 1.15 ? ", so it has been bumpier lately" : isNum(yz3) && yz3 < yz * 0.85 ? ", so it has been calmer lately" : ""}.` : "",
      ]) : missing("Volatility")}
      ${calc("vol", "from yearly volatility to daily moves", [["v", "Yearly volatility (%)", isNum(vol) ? Math.round(vol * 100) : 25, 1], ["a", "Amount", 10000, 1000]])}
      ${who("J.P. Morgan's RiskMetrics made daily volatility the basis of bank risk management in 1994; the √time rule is in every risk textbook; options traders use range-based estimators such as Yang-Zhang.")}
      ${mistakes(["Thinking 25% volatility means the price will move 25%: it is a typical size, not a forecast of direction.", "Multiplying daily volatility by 252 instead of √252."])}
      ${quiz("daily volatility is 2%. What is the typical move over 4 weeks (20 trading days)?", "2% × √20 ≈ 2% × 4.47 ≈ 8.9%.")}`;
  } });
  CALCS.vol = (v) => {
    const d = v.v / 100 / Math.sqrt(252);
    return `Typical day ±${pct(d, 2)} (±${money(v.a * d, "", 0)}), week ±${pct(d * Math.sqrt(5), 2)}, month ±${pct(d * Math.sqrt(21), 1)} (±${money(v.a * d * Math.sqrt(21), "", 0)}).`;
  };

  // ============================== Part 2: risk
  L.push({ id: "garch", part: 1, eqs: [20, 21, 22, 48, 78], title: "Forecasting volatility like a bank: EWMA (J.P. Morgan RiskMetrics), GARCH and HAR", body(r) {
    const ew = V(r, 22), g = D(r, 21), g20 = D(r, 20), w = D(r, 78), har = V(r, 48);
    const dEw = isNum(ew) ? ew / Math.sqrt(252) : null, shock = 0.02;
    const newEw = isNum(dEw) ? Math.sqrt(0.94 * dEw * dEw + 0.06 * shock * shock) : null;
    const gg = isNum(g.alpha) ? g : g20;
    const pers = gg.persistence, half = isNum(pers) && pers < 1 ? Math.log(0.5) / Math.log(pers) : null;
    const NAMES = { gjr_t: "GJR-GARCH", garch_t: "GARCH", ewma: "EWMA", har: "HAR", vix_beta: "VIX × beta", implied: "option-implied" };
    const weights = Object.entries(w).filter(([k]) => k.startsWith("weight_")).sort((a, b) => b[1] - a[1]).map(([k, x]) => `${NAMES[k.slice(7)] || k.slice(7)} ${pct(x, 0)}`);
    return `${question("volatility changes. Calm weeks follow calm weeks, stormy weeks follow stormy ones. How do we forecast tomorrow's?")}
      ${formula("EWMA:  σ²ₜ = λ·σ²ₜ₋₁ + (1 − λ)·r²ₜ₋₁        GARCH:  σ²ₜ = ω + α·ε²ₜ₋₁ + β·σ²ₜ₋₁  (GJR adds γ·ε²ₜ₋₁ when ε < 0)        HAR:  RVₜ₊₁ = c + b_d·RV_day + b_w·RV_week + b_m·RV_month",
        [["σ²ₜ", "today's variance forecast (volatility squared)"], ["λ = 0.94", "RiskMetrics' weight on yesterday's forecast"], ["r, ε", "yesterday's surprise move"], ["ω, α, β, γ", "numbers fitted to up to 10 years of this security's prices"], ["α + β + γ/2", "persistence: how slowly a shock fades"], ["RV", "realised variance over the last day, week and month (HAR mixes short- and long-memory traders)"]])}
      ${example(r)}
      ${(() => {
        const items = [
          isNum(dEw) ? `EWMA volatility today (Eq 22): ${pct(ew, 1)} a year = ${pct(dEw, 2)} a day. If tomorrow the price moves 2%, the new forecast is √(0.94 × ${num(dEw, 4)}² + 0.06 × 0.02²) = <b>${pct(newEw, 2)} a day</b>, so one big day lifts the forecast at once.` : "",
          isNum(gg.alpha) ? `GARCH numbers fitted for this ${kind(r)}: α = ${num(gg.alpha, 3)}, β = ${num(gg.beta, 3)}${isNum(gg.gamma) ? `, γ = ${num(gg.gamma, 3)}` : ""}. Persistence = <b>${num(pers, 4)}</b>.${isNum(gg.gamma) && gg.gamma > 0.02 ? ` γ > 0 means falls raise volatility more than rises (the "leverage effect").` : ""}` : "",
          isNum(half) ? `A shock fades by half in ln(0.5) / ln(${num(pers, 4)}) = <b>${num(half, 0)} trading days</b>.` : "",
          isNum(gg.long_run_vol) ? `Long-run volatility = √(ω / (1 − persistence) × 252) = <b>${pct(gg.long_run_vol, 1)}</b>; today it is ${pct(gg.current_vol, 1)}, so the forecast drifts from today's level toward the long-run level.` : "",
          isNum(har) ? `HAR (Eq 48), built from daily, weekly and monthly realised variance, forecasts <b>${pct(har, 1)}</b> a year.` : "",
          weights.length ? `Which model forecast best? Each was fitted on older prices and tested on the last years it had not seen, scored with the QLIKE loss (Eq 78), and the forecasts are blended with the weights they earned: <b>${esc(weights.join(", "))}</b>.` : "",
        ].filter(Boolean);
        return items.length ? steps(items) : missing("The volatility models");
      })()}
      ${calc("ewma", "the RiskMetrics update", [["s", "Today's daily volatility (%)", isNum(dEw) ? +(dEw * 100).toFixed(2) : 1.5, 0.1], ["m", "Tomorrow's move (%)", 3, 0.5]])}
      ${who("EWMA with λ = 0.94 is J.P. Morgan's RiskMetrics (1994). GARCH earned Robert Engle the 2003 Nobel Prize and runs in bank risk systems and on options desks. HAR (Corsi 2009) is used by volatility traders. QLIKE (Patton 2011) is the standard way to score volatility forecasts.")}
      ${mistakes(["Using last year's volatility as tomorrow's: after a shock, volatility is higher for weeks.", "Trusting one model: here several are tested on unseen days and the results decide their weights."])}
      ${quiz("today's daily volatility is 1% and tomorrow the price moves 5%. What is the new EWMA forecast?", "√(0.94 × 0.01² + 0.06 × 0.05²) = √(0.000094 + 0.00015) = √0.000244 ≈ 1.56% a day.")}`;
  } });
  CALCS.ewma = (v) => {
    const s = v.s / 100, m = v.m / 100, n = Math.sqrt(0.94 * s * s + 0.06 * m * m);
    return `New daily volatility = √(0.94 × ${num(s, 4)}² + 0.06 × ${num(m, 4)}²) = <b>${pct(n, 2)}</b> (${pct(n * Math.sqrt(252), 1)} a year).`;
  };

  L.push({ id: "tails", part: 1, eqs: [44, 45, 82, 26], title: "Fat tails: why crashes happen far more often than the bell curve says", body(r) {
    const nu = V(r, 44), d44 = D(r, 44), es99 = V(r, 45), d45 = D(r, 45), d26 = D(r, 26), lam = V(r, 26), nShocks = V(r, 82);
    const h1 = ((r.short_term || {}).horizons || {})["1"], sig = h1 ? h1.sigma : null;
    const pN = Phi(-4), pT = isNum(nu) && nu > 2 ? tCdf(-4 * Math.sqrt(nu / (nu - 2)), nu) : null;
    return `${question("how often do really bad days happen? The bell curve says a fall of 4 standard deviations comes once in about 125 years. Real stocks have several per decade.")}
      ${formula("Student-t:  f(x) ∝ (1 + x²/ν)^(−(ν+1)/2)        extreme values:  P(L > u + y | L > u) = (1 + ξ·y/β)^(−1/ξ)        filtered history:  rₜ₊₁ = σₜ₊₁ × zₛ,  zₛ = rₛ / σₛ",
        [["ν (nu)", "degrees of freedom: lower = fatter tails (above 30 it is almost the bell curve)"], ["u", "a high loss threshold (the worst 5–10% of days)"], ["ξ (xi)", "tail index: 0 = tails fade fast, above 0.2 = very heavy tails"], ["β", "scale of losses beyond the threshold"], ["zₛ", "a past day's move divided by that day's volatility forecast (a 'standardised shock')"]])}
      ${example(r)}
      ${isNum(nu) ? steps([
        `Fitting daily shocks with a Student-t gives ν = <b>${num(nu, 2)}</b>. It fits much better than the bell curve: AIC ${num(d44.aic_t, 0)} against ${num(d44.aic_normal, 0)} (lower is better; a gap above 10 is decisive).`,
        `How often does a fall of 4 typical days${isNum(sig) ? ` (4 × ${pct(sig, 2)} = ${pct(4 * sig, 1)} in one day)` : ""} happen? Bell curve: P(Z < −4) = ${num(pN * 1e6, 1)} in a million days, about once in <b>${years(1 / (pN * 252))}</b>. Student-t with ν = ${num(nu, 2)}: P = ${isNum(pT) ? num(pT * 1e6, 0) : "–"} in a million, about once in <b>${years(isNum(pT) ? 1 / (pT * 252) : null)}</b>${isNum(pT) ? `, ${num(pT / pN, 0)} times more often` : ""}.`,
        isNum(es99) ? `Extreme value theory (Eq 45) fits only the worst days: tail index ξ = <b>${num(d45.xi, 3)}</b>. It puts the 1-in-100 daily loss (VaR₉₉) at <b>${pct(d45.var_99_1d, 2)}</b>, and the average loss on those worst days (ES₉₉) at <b>${pct(es99, 2)}</b>.` : "",
        isNum(lam) ? `Moves beyond 3.5 standard deviations are treated as jumps (Merton, Eq 26): about <b>${num(lam, 1)} a year</b>, averaging ${pct(d26.mean_jump, 1, true)} with a spread of ±${pct(d26.jump_sd, 1)}. The 1-year simulation includes them.` : "",
        isNum(nShocks) ? `For the short-term ranges the site re-uses this ${kind(r)}'s own <b>${num(nShocks, 0)}</b> standardised past shocks (filtered historical simulation, Eq 82), rescaled by today's volatility. The tails then have the security's real shape instead of an assumed curve.` : "",
      ]) : missing("The fat-tail fit")}
      ${calc("tails", "how rare is a k-sigma day?", [["k", "Size of the fall (in standard deviations)", 4, 0.5], ["nu", "Degrees of freedom ν", isNum(nu) ? +nu.toFixed(1) : 4, 0.5]])}
      ${who("Student-t GARCH (Bollerslev 1987) is standard in bank volatility models; extreme value theory (McNeil & Frey 2000) is used in bank and insurance capital models; filtered historical simulation is used in bank VaR systems and by clearing houses such as Eurex (its Prisma margin model).")}
      ${mistakes(["Believing a 'six-sigma' day is a once-in-a-million-years event: in markets it is not.", "Sizing positions or leverage with bell-curve risk numbers."])}
      ${quiz("why can't we just use the bell curve for risk?", "Because real returns have fat tails: big moves happen tens of times more often than the bell curve predicts, so bell-curve risk numbers understate the losses that matter most.")}`;
  } });
  CALCS.tails = (v) => {
    const pn = Phi(-v.k), nu = Math.max(v.nu, 2.1), pt = tCdf(-v.k * Math.sqrt(nu / (nu - 2)), nu);
    return `Bell curve: once in <b>${years(1 / (pn * 252))}</b>. Student-t (ν = ${num(nu, 1)}): once in <b>${years(1 / (pt * 252))}</b>, ${num(pt / pn, 0)} times more often.`;
  };

  L.push({ id: "var", part: 1, eqs: [29, 85], title: "Value at Risk and Expected Shortfall: how bad is a bad day? (Basel rules)", body(r) {
    const c = r.currency, H = (r.short_term || {}).horizons || {}, h1 = H["1"], fr = (r.short_term || {}).frtb || {}, fc = r.forecast || {};
    return `${question("on a bad day, a bad two weeks or a bad year, how much could I lose?")}
      ${formula("VaR₉₅ ≈ 1.645 × σ  (bell curve)          ES_α = average loss on the days worse than VaR_α",
        [["VaR₉₅", "a loss exceeded only 1 day in 20"], ["ES", "Expected Shortfall: how bad those worst days are on average"], ["97.5%, 10 days", "the Basel trading-book standard banks hold capital against"]])}
      <p class="small"><b>Worked example with ${esc(r.symbol)} (on ${money(10000, c, 0)}):</b></p>
      ${h1 ? steps([
        `Tomorrow's volatility forecast (${lref("garch")}): σ = <b>${pct(h1.sigma, 2)}</b>.`,
        `Bell-curve VaR₉₅ = 1.645 × ${pct(h1.sigma, 2)} = <b>${pct(1.645 * h1.sigma, 2)}</b> (${money(10000 * 1.645 * h1.sigma, c, 0)}).`,
        `The site's simulation uses this ${kind(r)}'s own history of shocks (fat tails included) and trading costs: VaR₉₅ = <b>${pct(h1.var_95, 2)}</b> (${money(10000 * h1.var_95, c, 0)}).`,
        isNum(fr.es975_1d) ? `Expected Shortfall at 97.5%, 1 day: on the worst 2.5% of days the average loss is <b>${pct(fr.es975_1d, 2)}</b> (${money(10000 * fr.es975_1d, c, 0)}).` : "",
        isNum(fr.es975_10d) ? `The Basel standard, 97.5% over 10 trading days (Eq 85): <b>${pct(fr.es975_10d, 1)}</b>, or ${money(10000 * fr.es975_10d, c, 0)}. A bank holding this position would set capital aside for roughly this loss.` : "",
        isNum(fc.es_99) ? `Over a whole year (Eq 29): VaR₉₉ = ${pct(fc.var_99, 0)}, and the average of the worst 1% of simulated years is ES₉₉ = <b>${pct(fc.es_99, 0)}</b>.` : "",
      ]) : missing("The short-term risk simulation")}
      <p class="small">Why two measures? VaR says how often a bad loss happens; Expected Shortfall says how bad it is when it does. After 2008 the Basel Committee moved banks from 99% VaR to 97.5% Expected Shortfall because VaR ignored the size of the worst losses.</p>
      ${calc("var", "bell-curve VaR and ES", [["s", "Daily volatility (%)", h1 ? +(h1.sigma * 100).toFixed(2) : 1.5, 0.1], ["a", "Amount", 10000, 1000], ["d", "Days", 10, 1]])}
      ${who("J.P. Morgan RiskMetrics (VaR, 1994); the Basel Committee's market-risk rules (VaR from 1996, 97.5% Expected Shortfall under FRTB, 2019).")}
      ${mistakes(["Reading VaR as the worst case: it is exceeded 5% of the time, by definition.", "Using a bell curve for single stocks: real bad days are worse, which is why the simulation is used."])}
      ${quiz("VaR₉₅ is 3%. On how many of 100 trading days would you expect to lose more than 3%?", "About 5 days. VaR₉₅ is the loss exceeded 1 day in 20.")}`;
  } });
  CALCS.var = (v) => {
    const s = v.s / 100 * Math.sqrt(Math.max(v.d, 1)), var95 = 1.645 * s, es975 = s * Math.exp(-1.96 * 1.96 / 2) / Math.sqrt(2 * Math.PI) / 0.025;
    return `Over ${v.d} day(s): σ = ${pct(s, 2)}; VaR₉₅ = 1.645σ = <b>${pct(var95, 2)}</b> (${money(v.a * var95, "", 0)}); bell-curve ES₉₇.₅ = σ × φ(1.96) / 0.025 = <b>${pct(es975, 2)}</b> (${money(v.a * es975, "", 0)}). Fat tails make the real numbers larger.`;
  };

  L.push({ id: "stress", part: 1, eqs: [84], title: "Stress tests: what if a past crisis happened again? (Federal Reserve style)", body(r) {
    const c = r.currency, S = r.stress || [];
    return `${question("averages and ranges come from normal times. What happens in a real crisis?")}
      ${formula("loss in a scenario = P(crisis low) / P(pre-crisis peak) − 1          if not listed yet:  β × market loss",
        [["β (beta)", `how strongly it moves with the market (${lref("capm")})`]])}
      ${S.length ? `<table class="small"><thead><tr><th>Crisis</th><th>Dates</th><th class="num">Market</th><th class="num">${esc(r.symbol)}</th><th class="num">${money(10000, c, 0)} becomes</th></tr></thead><tbody>
        ${S.map((x) => `<tr><td>${esc(x.scenario)}</td><td class="small">${esc(x.start)} → ${esc(x.end)}</td><td class="num neg">${pct(x.market, 0)}</td><td class="num ${x.this < 0 ? "neg" : "pos"}">${pct(x.this, 0)}${x.kind === "actual" ? "" : " *"}</td><td class="num">${money(10000 * (1 + x.this), c, 0)}</td></tr>`).join("")}</tbody></table>
        <p class="small muted">* estimated as beta × the market's fall, because it was not listed then.</p>` : missing("Stress-test history")}
      <p class="small">A stress test shows the money you could actually see at the bottom of a crisis. Prices recovered after each of these crises, but only for people who did not have to sell at the bottom (no borrowed money, no urgent need for the cash).</p>
      ${who("the Federal Reserve's annual CCAR/DFAST tests and the European Banking Authority's stress tests ask banks this question with crisis scenarios.")}
      ${mistakes(["Assuming the next crisis will look like the last one.", "Investing money you may need during a crisis."])}
      ${quiz("a stock has beta 1.5 and the market falls 40%. What does the simple beta stress test predict?", "1.5 × −40% = −60%.")}`;
  } });

  L.push({ id: "regimes", part: 1, eqs: [2, 3, 19, 23, 24, 46], title: "Market moods, random walks and changing betas", body(r, ctx) {
    const reg = D(r, 46), pS = V(r, 46), kal = V(r, 23), d23 = D(r, 23), adf = V(r, 2), vr = V(r, 3), d3 = D(r, 3), ar = V(r, 19);
    const ou = (ctx.mk || {}).ou || {}, w = (r.forecast || {}).view_weights || {};
    return `${question("do markets have moods? And do past prices say anything about the next move?")}
      ${formula("random-walk test (ADF):  Δpₜ = a + b·t + γ·pₜ₋₁ + … ,  H₀: γ = 0          variance ratio:  VR(q) = Var(q-day return) / (q × Var(1-day return))          regimes:  rₜ | state ~ N(μₛ, σₛ²),  average stay = 1 / (1 − p_stay)          Kalman beta:  βₜ = βₜ₋₁ + K·(rₜ − βₜ₋₁·mₜ)          mean reversion:  dX = κ(θ − X)dt + σdW,  half-life = ln 2 / κ",
        [["p", "the log price"], ["VR", "1 for a random walk; above 1 trending; below 1 bouncing back"], ["state", "calm or stressed; each has its own volatility"], ["K", "Kalman gain: how much today's surprise moves the beta estimate"], ["m", "the market's return"], ["κ (kappa)", "speed at which a gap closes; θ is where it closes to"]])}
      ${example(r)}
      ${steps([
        isNum(adf) ? `Random-walk test (Eq 2): p-value = <b>${num(adf, 2)}</b>. ${adf > 0.05 ? "Above 0.05, so the price wanders like a random walk; that is why every model here studies returns, not price levels." : "Below 0.05: some sign of a pull back toward a trend line, but the models still study returns."}` : "",
        isNum(vr) ? `Variance ratios (Eq 3): VR(5) = ${num(d3.vr5, 2)}, VR(21) = <b>${num(vr, 2)}</b>, VR(63) = ${num(d3.vr63, 2)}. ${isNum(d3.p21) ? `The test's p-value for 21 days is ${num(d3.p21, 2)}: ${d3.p21 > 0.05 ? "not distinguishable from a random walk" : "a real departure from a random walk"}.` : ""}` : "",
        isNum(pS) ? `Two moods (Hamilton regimes, Eq 46): calm weeks move about ±${pct(reg.calm_vol_weekly, 2)} (${pct(reg.calm_vol_weekly * Math.sqrt(52), 0)} a year), stressed weeks ±${pct(reg.stress_vol_weekly, 2)} (${pct(reg.stress_vol_weekly * Math.sqrt(52), 0)} a year). A stressed spell lasts about ${num(reg.stress_duration_weeks, 1)} weeks. Probability it is in the stressed mood now: <b>${pct(pS, 0)}</b>.` : "",
        isNum(kal) ? `Beta tracked day by day with a Kalman filter (Eq 23): <b>${num(kal, 2)}</b> today against ${num(d23.beta_1y_ago, 2)} a year ago. Betas move, which is why hedge ratios are re-estimated all the time.` : "",
        ou.ok ? `Across the whole market (Eq 24), the gap between price and the model's fair value closes by about <b>${pct(ou.closure_1y, 0)}</b> a year (half-life ${num(ou.half_life, 1)} years). Value gaps close slowly.` : "",
        isNum(ar) ? `ARIMA, the classic time-series forecast (Eq 19), predicts a 12-month log return of ${pct(ar, 1, true)}. Such forecasts barely beat "average", so Black-Litterman gives it only <b>${pct(w["ARIMA time series"], 1)}</b> of the weight (${lref("bl")}).` : "",
      ])}
      ${calc("regime", "how long do moods last?", [["pc", "Chance a calm week is followed by a calm week (%)", 98, 0.5], ["ps", "Chance a stressed week is followed by a stressed week (%)", 90, 0.5]])}
      ${who("Hamilton's regime-switching model (1989) is used by central banks and macro research teams; the Kalman filter by quant desks to track changing betas and hedge ratios; the Dickey-Fuller and variance-ratio tests (Lo & MacKinlay 1988) are standard checks before modelling a price series.")}
      ${mistakes(["Seeing patterns in price charts that pass no statistical test.", "Assuming today's beta is the same as last year's."])}
      ${quiz("a stressed week is followed by another stressed week 90% of the time. How long does a stressed spell last on average?", "1 / (1 − 0.90) = 10 weeks.")}`;
  } });
  CALCS.regime = (v) => {
    const pc = Math.min(v.pc, 99.9) / 100, ps = Math.min(v.ps, 99.9) / 100, share = (1 - pc) / ((1 - pc) + (1 - ps));
    return `Calm spells last <b>${num(1 / (1 - pc), 1)} weeks</b> on average, stressed spells <b>${num(1 / (1 - ps), 1)} weeks</b>; in the long run the market spends <b>${pct(share, 0)}</b> of the time stressed.`;
  };

  // ============================== Part 3: value
  L.push({ id: "capm", part: 2, eqs: [15, 16, 40, 41], title: "Beta and CAPM: what return should you demand?", body(r) {
    const b = V(r, 15), d15 = D(r, 15), d16 = D(r, 16), re = V(r, 16), d41 = D(r, 41);
    return `${question(`how much extra return is fair for taking this ${kind(r)}'s risk?`)}
      ${formula("β = Cov(rᵢ, r_m) / Var(r_m)          adjusted β = 0.67 × β + 0.33          E[R] = r_f + β × ERP (+ country premium)",
        [["β", "how much it moves when the market moves (the slope of a line through its daily returns against the market's)"], ["r_f", "the risk-free rate (a government bill)"], ["ERP", "equity risk premium: how much the whole market is expected to beat r_f"]])}
      ${example(r)}
      ${isNum(b) && isNum(re) ? steps([
        `Over 2 years of daily returns, the slope against the market is β = <b>${num(b, 2)}</b>: a 10% market move came with about ${num(10 * b, 1)}% for ${esc(r.symbol)}.`,
        r.is_etf ? `For funds the raw beta is used (a 3× fund really has a beta near 3).` : `Betas drift toward 1 over time, so the adjusted beta is 0.67 × ${num(b, 2)} + 0.33 = <b>${num(d15.beta_adjusted, 2)}</b>.`,
        `Risk-free rate r_f = ${pct(d16.rf, 2)}; equity risk premium ERP = ${pct(d16.erp, 2)} (Eq 40: the return that makes today's index level equal to the value of its expected cash payouts).`,
        isNum(d41.crp_country) ? `Country risk (Eq 41): ${esc(d16.country || "")} carries a premium of ${pct(d41.crp_country, 2)}; relative to this market's home country the extra is ${pct(d16.crp_adjustment || 0, 2)}.` : "",
        `E[R] = ${pct(d16.rf, 2)} + ${num(d16.beta_used, 2)} × ${pct(d16.erp, 2)}${isNum(d16.crp_adjustment) && d16.crp_adjustment > 0 ? ` + ${pct(d16.crp_adjustment, 2)}` : ""} = <b>${pct(re, 2)} a year</b>.`,
        `This is the starting point (the "prior") of the 1-year forecast. Other models can move it, but only as far as their tested accuracy allows (${lref("bl")}).`,
      ]) : missing("Beta")}
      ${calc("capm", "CAPM", [["rf", "Risk-free rate (%)", isNum(d16.rf) ? +(d16.rf * 100).toFixed(2) : 4, 0.25], ["b", "Beta", isNum(d16.beta_used) ? +d16.beta_used.toFixed(2) : 1, 0.1], ["e", "Equity risk premium (%)", isNum(d16.erp) ? +(d16.erp * 100).toFixed(2) : 5, 0.25]])}
      ${who("CAPM (Sharpe 1964, Nobel Prize 1990) sets the cost of equity at banks and companies worldwide. Bloomberg's 'adjusted beta' uses exactly 0.67 × raw + 0.33. Damodaran's implied equity and country risk premiums are used by valuation teams worldwide.")}
      ${mistakes(["Thinking a high beta means a better stock: it means bigger swings with the market, which deserve a higher return but bring bigger falls.", "Using beta for things the market doesn't drive (company-specific news)."])}
      ${quiz("risk-free 4%, beta 1.2, equity risk premium 5%. What return does CAPM require?", "4% + 1.2 × 5% = 10% a year.")}`;
  } });
  CALCS.capm = (v) => `E[R] = ${v.rf}% + ${v.b} × ${v.e}% = <b>${num(v.rf + v.b * v.e, 2)}% a year</b>.`;

  L.push({ id: "dcf", part: 2, eqs: [4, 5, 6], title: "Valuing a company with discounted cash flow (the investment-bank way)", body(r) {
    const c = r.currency, s = r.dcf_steps, d5 = D(r, 5);
    if (r.is_etf) return `<p class="small">A fund owns many companies, so it is valued by adding up its holdings (its net asset value), not with its own cash flows. Pick a company above to see a full DCF.</p>`;
    if (!s) return `${missing("A discounted-cash-flow value")}<p class="small muted">DCF is skipped for banks and insurers (their debt is raw material, not financing) and for companies with negative free cash flow. ${lref("othervalue", "The residual income lesson")} covers banks.</p>`;
    const N = s.years.length, last = s.years[N - 1];
    if (s.model === "value_driver") {
      const rowsV = s.years.map((y) => `<tr><td>${y.year}</td><td class="num">${pct(y.growth, 1)}</td><td class="num">${big(y.nopat, c)}</td><td class="num">${pct(y.return_on_new_capital, 0)}</td><td class="num">${pct(y.reinvestment_rate, 0)}</td><td class="num">${big(y.fcff, c)}</td><td class="num">${num(y.discount_factor, 3)}</td><td class="num">${big(y.pv, c)}</td></tr>`).join("");
      return `${question("what is the whole business worth today, based on the cash it will produce?")}
      ${formula("FCFFₜ = NOPATₜ × (1 − gₜ / RONICₜ)          Value = Σₜ FCFFₜ / (1 + WACC)ᵗ + TV / (1 + WACC)ᴺ          TV = NOPAT_N × (1 + g) × (1 − g / RONIC) / (WACC − g)",
        [["NOPAT", "operating profit after tax: what the business earns before paying lenders"], ["RONIC", "return on new invested capital: how much each new dollar invested earns"], ["g / RONIC", "the share of profit that must be reinvested to grow by g"], ["WACC", `the yearly return lenders and shareholders need (${lref("capm")} gives the shareholders' part)`], ["TV", "terminal value: everything after year N"]])}
      ${example(r)}
      <p class="small">This is the “value driver” form of a discounted-cash-flow valuation, used in McKinsey's <i>Valuation</i> and by Professor Damodaran: a company only has to reinvest what its growth needs, so a year of heavy investment does not make a fast-growing, high-return company look worthless.</p>
      ${steps([
        `Operating profit after tax (NOPAT): <b>${big(s.nopat0, c)}</b> a year (halfway between the latest year and the middle of the last 3, so a peak year counts only half).`,
        `Return on invested capital (ROIC) = NOPAT ÷ (shareholders' equity + debt − cash): <b>${pct(s.roic0, 0)}</b> (kept between the discount rate and 100%). It fades to <b>${pct(s.ronic_terminal, 0)}</b> in the long run: strong companies keep about half of their edge over the discount rate (at most 30%).`,
        isNum(d5.cost_equity) ? `WACC (Eq 5) = E/V × cost of equity + D/V × cost of debt × (1 − tax) = ${pct(1 - d5.debt_to_value, 0)} × ${pct(d5.cost_equity, 2)} + ${pct(d5.debt_to_value, 0)} × ${pct(d5.cost_debt, 2)} × (1 − ${pct(d5.tax_rate, 0)}) = <b>${pct(s.wacc, 2)}</b>.` : `WACC = <b>${pct(s.wacc, 2)}</b>.`,
        `Growth starts at ${pct(s.growth_start, 1)} and fades to ${pct(s.growth_terminal, 1)} over ${N} years. Each year: NOPAT grows, the reinvestment rate is growth ÷ return on new capital, free cash flow is what is left, and it is discounted by 1 / (1 + ${pct(s.wacc, 2)})ᵗ:`,
        `<div style="overflow:auto"><table class="small"><thead><tr><th>Year</th><th class="num">Growth</th><th class="num">NOPAT</th><th class="num">Return on new capital</th><th class="num">Reinvested</th><th class="num">FCFF</th><th class="num">Discount factor</th><th class="num">Value today</th></tr></thead><tbody>${rowsV}</tbody></table></div>`,
        `Sum of the ${N} years: <b>${big(s.pv_explicit, c)}</b>.`,
        `Terminal value at year ${N}: ${big(last.nopat, c)} × (1 + ${pct(s.growth_terminal, 1)}) × (1 − ${pct(s.terminal_reinvestment_rate, 0)} reinvested) / (${pct(s.wacc, 2)} − ${pct(s.growth_terminal, 1)}) = ${big(s.terminal_value, c)}; in today's money × ${num(last.discount_factor, 3)} = <b>${big(s.pv_terminal, c)}</b> (${pct(s.pv_terminal / s.ev, 0)} of the total, which is why the long-run assumptions matter so much).`,
        `Enterprise value = ${big(s.pv_explicit, c)} + ${big(s.pv_terminal, c)} = <b>${big(s.ev, c)}</b>.`,
        `${bridge(s, c)}, divided by ${big(s.shares)} shares = <b>${money(s.per_share, c)} per share</b>, against today's price of ${money(r.price, c)} (${pct(s.per_share / r.price - 1, 0, true)}).`,
      ])}
      <div class="calc" data-calc="dcfsens"><b>Try it yourself: how sensitive is the value?</b><div class="controls"><label>Change WACC by (points)<input type="number" data-k="dw" value="1" step="0.25"></label><label>Change long-run growth by (points)<input type="number" data-k="dg" value="0" step="0.25"></label></div><div class="calc-out small"></div></div>
      ${who("DCF is the main intrinsic-value method in investment-bank equity research, M&A fairness opinions and the CFA curriculum; the value-driver form is the one taught in McKinsey's Valuation (Koller, Goedhart & Wessels) and by Aswath Damodaran.")}
      ${mistakes(["Forgetting that most of the value sits in the terminal value: small changes to WACC or growth move it a lot (try the calculator).", "Letting growth be free: growing needs investment, and the less a company earns on new capital, the more it must reinvest.", "Using a growth rate above the economy's forever.", "Treating the result as precise: banks show it as a range (see the football field in the last lesson)."])}
      ${quiz("NOPAT next year is 100, growth forever 3%, return on new capital 15%, WACC 9%. What is the business worth?", "Reinvest 3% / 15% = 20%, so free cash flow is 80; 80 / (0.09 − 0.03) = 1,333.")}`;
    }
    const rows = s.years.map((y) => `<tr><td>${y.year}</td><td class="num">${pct(y.growth, 1)}</td><td class="num">${big(y.fcff, c)}</td><td class="num">${num(y.discount_factor, 3)}</td><td class="num">${big(y.pv, c)}</td></tr>`).join("");
    return `${question("what is the whole business worth today, based on the cash it will produce?")}
      ${formula("Value = Σₜ FCFFₜ / (1 + WACC)ᵗ + TV / (1 + WACC)ᴺ          TV = FCFF_N × (1 + g) / (WACC − g)          per share = (Value − net debt) / shares",
        [["FCFF", "free cash flow to the firm: cash after running costs, taxes and investment"], ["WACC", `the yearly return lenders and shareholders need (${lref("capm")} gives the shareholders' part)`], ["TV", "terminal value: everything after year N, assuming steady growth g forever"], ["g", "long-run growth, kept below the economy's growth"]])}
      ${example(r)}
      ${steps([
        `Free cash flow (Eq 4) = operating profit × (1 − tax) + depreciation − investment − increase in working capital. Median of the last 3 years: FCFF₀ = <b>${big(s.fcff0, c)}</b> a year.`,
        isNum(d5.cost_equity) ? `WACC (Eq 5) = E/V × cost of equity + D/V × cost of debt × (1 − tax) = ${pct(1 - d5.debt_to_value, 0)} × ${pct(d5.cost_equity, 2)} + ${pct(d5.debt_to_value, 0)} × ${pct(d5.cost_debt, 2)} × (1 − ${pct(d5.tax_rate, 0)}) = <b>${pct(s.wacc, 2)}</b>.` : `WACC = <b>${pct(s.wacc, 2)}</b>.`,
        `Growth starts at ${pct(s.growth_start, 1)} and fades to ${pct(s.growth_terminal, 1)} over ${N} years. Each year's cash is multiplied by a discount factor 1 / (1 + ${pct(s.wacc, 2)})ᵗ:`,
        `<table class="small"><thead><tr><th>Year</th><th class="num">Growth</th><th class="num">FCFF</th><th class="num">Discount factor</th><th class="num">Value today</th></tr></thead><tbody>${rows}</tbody></table>`,
        `Sum of the ${N} years: <b>${big(s.pv_explicit, c)}</b>.`,
        `Terminal value at year ${N}: ${big(last.fcff, c)} × (1 + ${pct(s.growth_terminal, 1)}) / (${pct(s.wacc, 2)} − ${pct(s.growth_terminal, 1)}) = ${big(s.terminal_value, c)}; in today's money × ${num(last.discount_factor, 3)} = <b>${big(s.pv_terminal, c)}</b> (${pct(s.pv_terminal / s.ev, 0)} of the total, which is why the long-run assumptions matter so much).`,
        `Enterprise value = ${big(s.pv_explicit, c)} + ${big(s.pv_terminal, c)} = <b>${big(s.ev, c)}</b>.`,
        `${bridge(s, c)}, divided by ${big(s.shares)} shares = <b>${money(s.per_share, c)} per share</b>, against today's price of ${money(r.price, c)} (${pct(s.per_share / r.price - 1, 0, true)}).`,
      ])}
      <div class="calc" data-calc="dcfsens"><b>Try it yourself: how sensitive is the value?</b><div class="controls"><label>Change WACC by (points)<input type="number" data-k="dw" value="1" step="0.25"></label><label>Change long-run growth by (points)<input type="number" data-k="dg" value="0" step="0.25"></label></div><div class="calc-out small"></div></div>
      ${who("DCF is the main intrinsic-value method in investment-bank equity research, M&A fairness opinions and the CFA curriculum (see Rosenbaum & Pearl, Investment Banking: Valuation; McKinsey, Valuation).")}
      ${mistakes(["Forgetting that most of the value sits in the terminal value: small changes to WACC or growth move it a lot (try the calculator).", "Using a growth rate above the economy's forever.", "Treating the result as precise: banks show it as a range (see the football field in the last lesson)."])}
      ${quiz("next year's cash flow is 100, WACC 9%, growth forever 3%. What is the business worth?", "100 / (0.09 − 0.03) = 1,667.")}`;
  } });

  L.push({ id: "comps", part: 2, eqs: [10], title: "Comparable companies (investment banking 'comps')", body(r) {
    const c = r.currency, d = D(r, 10);
    if (r.is_etf) return `<p class="small">Comps compare one company with similar companies, so they don't apply to a fund. Pick a company above.</p>`;
    return `${question("what would the shares be worth if the market priced this company like its peers?")}
      ${formula("value per share = EPS × peer P/E          or   (EBITDA × peer EV/EBITDA − net debt) / shares          banks:  book value per share × peer P/B",
        [["EPS", "earnings (profit) per share"], ["P/E", "price ÷ earnings per share; 'peer' = the median of similar companies"], ["EBITDA", "profit before interest, tax, depreciation and amortisation (cash-like operating profit)"], ["EV", "enterprise value = market value of the shares + net debt"]])}
      ${example(r)}
      ${isNum(d.peer_pe) || isNum(d.peer_ev_ebitda) ? steps([
        isNum(d.peer_pe) ? `Similar companies trade at a median P/E of <b>${num(d.peer_pe, 1)}</b>${isNum(d.pe) ? `, which values ${esc(r.symbol)} at <b>${money(d.pe, c)}</b> per share` : ""}.` : "",
        isNum(d.peer_ev_ebitda) ? `They trade at a median EV/EBITDA of <b>${num(d.peer_ev_ebitda, 1)}</b>${isNum(d.ev_ebitda) ? `, which gives <b>${money(d.ev_ebitda, c)}</b> per share` : ""}.` : "",
        isNum(d.peer_pb) && isNum(d.pb) ? `Price-to-book (used for banks): peers at ${num(d.peer_pb, 2)}× book gives ${money(d.pb, c)} per share.` : "",
        isNum(V(r, 10)) ? `The median of these, <b>${money(V(r, 10), c)}</b>, is the comps value, against today's ${money(r.price, c)}.` : "",
      ]) : missing("Peer multiples")}
      ${calc("comps", "a P/E valuation", [["e", "Earnings per share", 5, 0.1], ["pe", "Peer P/E", 18, 0.5], ["p", "Today's price", 80, 1]])}
      ${who("'trading comparables' are used by investment banks to price IPOs, advise on mergers and set targets in equity research.")}
      ${mistakes(["Comparing with companies that aren't really similar.", "If the whole sector is overpriced, comps say 'fair' when everything is expensive. That's why DCF is used as well."])}
      ${quiz("EPS is 4 and peers trade at 15 times earnings. What is the comps value?", "4 × 15 = 60 per share.")}`;
  } });
  CALCS.comps = (v) => { const val = v.e * v.pe; return `Value = ${v.e} × ${v.pe} = <b>${num(val, 2)}</b> per share, ${pct(val / v.p - 1, 0, true)} against the price of ${v.p}.`; };

  L.push({ id: "othervalue", part: 2, eqs: [7, 8, 9, 37, 38, 39], title: "More ways to value: dividends, book value, profit fade, and what the price implies", body(r) {
    const c = r.currency, d7 = D(r, 7), v7 = V(r, 7), d8 = D(r, 8), v8 = V(r, 8), d9 = D(r, 9), d37 = D(r, 37), v37 = V(r, 37), icc = V(r, 39), d39 = D(r, 39), e38 = V(r, 38), re = V(r, 16);
    if (r.is_etf) return `<p class="small">These models read a company's dividends, book value and profits, so they don't apply to a fund. Pick a company above.</p>`;
    // residual income, recomputed step by step from the stored inputs (same maths as the engine)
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
      riRows = `<table class="small"><thead><tr><th>Year</th><th class="num">Book value at start</th><th class="num">ROE</th><th class="num">Residual income</th><th class="num">Value today</th></tr></thead><tbody>${rows.join("")}</tbody></table>`;
    }
    return `${question("DCF isn't the only way. What do dividends, book value and today's price itself tell us?")}
      ${formula("dividend model:  P₀ = D₁ / (r − g)          residual income:  V₀ = B₀ + Σ (ROEₜ − r)·Bₜ₋₁ / (1 + r)ᵗ          profit fade:  ROEₜ = ROE* + 0.62ᵗ·(ROE₀ − ROE*)          DuPont:  ROE = margin × turnover × leverage          implied cost of capital:  the r that makes V₀(r) = price",
        [["D₁", "next year's dividend per share"], ["r", `the cost of equity from CAPM (${lref("capm")})`], ["g", "dividend growth forever"], ["B", "book value per share (what shareholders put in plus kept profits)"], ["ROE", "return on equity = profit ÷ book value"], ["ROE*", "the long-run ROE of similar companies; high profitability attracts competitors, so ROE fades toward it"]])}
      ${example(r)}
      ${steps([
        isNum(d9.dupont_roe) ? `DuPont (Eq 9): net margin ${pct(d9.dupont_net_margin, 1)} × asset turnover ${num(d9.dupont_asset_turnover, 2)} × equity multiplier ${num(d9.dupont_equity_multiplier, 2)} = ROE <b>${pct(d9.dupont_roe, 1)}</b>. ${d9.dupont_equity_multiplier > 8 ? "A high equity multiplier means a lot of borrowed money, normal for banks." : d9.dupont_net_margin > 0.2 ? "Most of it comes from a high profit margin." : ""} Sustainable growth = ROE × (1 − payout) = ${pct(d9.roe_avg_equity, 1)} × (1 − ${pct(d9.payout, 0)}) = <b>${pct(V(r, 9), 1)}</b> a year from kept profits alone.` : "",
        isNum(v37) && isNum(d37.roe_now) ? `Profit fade (Eq 37): ROE today ${pct(d37.roe_now, 1)}, peers' long-run ROE* = ${pct(v37, 1)}. In 5 years: ${pct(v37, 1)} + 0.62⁵ × (${pct(d37.roe_now, 1)} − ${pct(v37, 1)}) = <b>${pct(d37.roe_in_5y, 1)}</b>.` : "",
        isNum(v7) && isNum(d7.dividend_per_share) ? `Dividend model (Eq 7): this year's dividend ${money(d7.dividend_per_share, c)}, growing ${pct(d7.growth, 1)} → D₁ = ${money(d7.dividend_per_share * (1 + d7.growth), c)}. Value = ${money(d7.dividend_per_share * (1 + d7.growth), c)} / (${pct(d7.cost_equity, 2)} − ${pct(d7.growth, 2)}) = <b>${money(v7, c)}</b>.` : `Dividend model (Eq 7): ${esc(EQ(r, 7).note || "not used")}.`,
        isNum(v8) && riCheck ? `Residual income (Eq 8): start from book value B₀ = ${money(d8.book_per_share, c)}. Each year add the profit above what shareholders require, (ROE − ${pct(d8.cost_equity, 2)}) × B, with ROE fading from ${pct(d8.roe_now, 1)} toward ${pct(d8.roe_long_run, 1)}, and keep ${pct(1 - d8.payout, 0)} of profits in the company:${riRows}Years 1–12 add <b>${money(riCheck.pv, c)}</b>; what remains after year 12 adds ${money(riCheck.term, c)}. Value = ${money(d8.book_per_share, c)} + ${money(riCheck.pv, c)} + ${money(riCheck.term, c)} = <b>${money(v8, c)}</b> per share, against today's ${money(r.price, c)}.` : `Residual income (Eq 8): ${esc(EQ(r, 8).note || "not used")}.`,
        isNum(e38) ? `Next year's profit, forecast from patterns across all companies (size, dividends, past profits; Eq 38): <b>${big(e38, c)}</b>.` : "",
        isNum(icc) && isNum(re) ? `Turn it around (Eq 39): which yearly return makes the residual-income value equal today's price? <b>${pct(icc, 2)}</b>, against the ${pct(re, 2)} CAPM requires. ${d39.spread_vs_cost_of_equity < -0.01 ? "Buyers today accept less than CAPM asks, so the stock looks expensive (or the market expects higher profits than the model)." : d39.spread_vs_cost_of_equity > 0.01 ? "Buyers today are paid more than CAPM asks, so the stock looks cheap (or the market expects profits to fall)." : "About what CAPM asks: fairly priced on this measure."}` : "",
      ])}
      ${calc("gordon", "the dividend model", [["d", "Dividend this year", isNum(d7.dividend_per_share) ? +d7.dividend_per_share.toFixed(2) : 2, 0.1], ["r", "Required return (%)", isNum(re) ? +(re * 100).toFixed(1) : 8, 0.25], ["g", "Growth forever (%)", isNum(d7.growth) ? +(d7.growth * 100).toFixed(1) : 3, 0.25]])}
      ${who("residual income is how sell-side analysts value banks and insurers; the dividend model is used for utilities and REITs; profit fade rates are central to UBS's HOLT framework and McKinsey's valuation work; implied cost of capital (Gebhardt, Lee & Swaminathan 2001) is used by strategists to gauge expected returns.")}
      ${mistakes(["Using the dividend model for a company that pays little of its profit out.", "Letting growth reach the required return in P = D₁ / (r − g): the value explodes."])}
      ${quiz("book value 50 per share, ROE 15% forever, required return 10%, no growth in book value. What is the residual-income value?", "50 + (0.15 − 0.10) × 50 / 0.10 = 50 + 25 = 75.")}`;
  } });
  CALCS.gordon = (v) => {
    const r = v.r / 100, g = v.g / 100;
    if (r - g <= 0.005) return `<span class="flag">The required return must stay above growth: the formula divides by r − g.</span>`;
    const d1 = v.d * (1 + g), val = d1 / (r - g), val2 = d1 / (r - g + 0.01);
    return `D₁ = ${num(v.d, 2)} × (1 + ${num(g, 3)}) = ${num(d1, 2)}; value = ${num(d1, 2)} / (${num(r, 3)} − ${num(g, 3)}) = <b>${num(val, 2)}</b>. One point less growth gives ${num(val2, 2)} (${pct(val2 / val - 1, 0, true)}).`;
  };

  L.push({ id: "health", part: 2, eqs: [11, 12, 83], title: "Is the company healthy? Piotroski, Altman Z and Moody's KMV", body(r) {
    if (r.is_etf) return `<p class="small">These checks read a company's accounts, so they don't apply to a fund. Pick a company above.</p>`;
    const p = D(r, 11), z = EQ(r, 12), k = D(r, 83), dd = V(r, 83), c = r.currency;
    const TEST = { roa_positive: "made a profit (return on assets > 0)", cfo_positive: "cash from operations > 0", roa_improving: "return on assets improved", cfo_exceeds_net_income: "cash flow above profit (quality earnings)", leverage_falling: "debt ratio fell", current_ratio_rising: "short-term liquidity improved", no_new_shares: "no new shares issued", gross_margin_rising: "gross margin improved", asset_turnover_rising: "asset turnover improved" };
    return `${question("could this company get into financial trouble?")}
      <p class="small"><b>Piotroski F-score (Eq 11):</b> 9 yes/no tests on the latest accounts against the year before.</p>
      ${Object.keys(p).length ? `<ul class="small">${Object.entries(p).map(([key, x]) => `<li>${x ? "✅" : x === false || x === 0 ? "❌" : "–"} ${esc(TEST[key] || key.replace(/_/g, " "))}</li>`).join("")}</ul><p class="small">Score: <b>${V(r, 11)}</b> of 9 passed (8–9 strong, 0–2 weak).</p>` : missing("The Piotroski tests")}
      ${formula("Altman Z″ = 6.56·X₁ + 3.26·X₂ + 6.72·X₃ + 1.05·X₄",
        [["X₁", "working capital ÷ assets"], ["X₂", "retained earnings ÷ assets"], ["X₃", "operating profit ÷ assets"], ["X₄", "book equity ÷ liabilities"], ["zones", "above 2.6 safe, 1.1–2.6 grey, below 1.1 distress"]])}
      <p class="small">${z.status === "used" ? `${esc(r.symbol)}: Z = <b>${num(z.value, 2)}</b>, ${esc((z.detail || {}).zone || "")} zone (Eq 12).` : esc(z.note || "Not available.")}</p>
      ${formula("E = V·N(d₁) − F·e^(−rT)·N(d₂)      σ_E·E = N(d₁)·σ_V·V      DD = [ln(V/F) + (r − σ_V²/2)T] / (σ_V·√T)      PD = N(−DD)",
        [["E", "market value of the shares"], ["V", "value of the whole company's assets (unknown, solved for)"], ["F", "debt"], ["σ_E, σ_V", "volatility of the shares and of the assets"], ["N()", "the bell-curve probability"], ["DD", "distance to default, in standard deviations"]])}
      ${isNum(dd) ? steps([
        `Shareholders own the company only after the debt is paid. That is like owning an option on the assets with strike price F (Merton 1974).`,
        `Inputs: E = ${big(k.equity_value, c)}, σ_E = ${pct(k.equity_volatility, 1)}, F = ${big(k.debt, c)}, r = the risk-free rate, T = 1 year.`,
        `Solving the two equations gives V = <b>${big(k.asset_value, c)}</b> and σ_V = <b>${pct(k.asset_volatility, 1)}</b>.`,
        `DD = <b>${num(dd, 2)}</b>: the assets would have to fall ${num(dd, 1)} standard deviations to be worth less than the debt.`,
        `PD = N(−${num(dd, 2)}) = <b>${k.default_probability_1y < 0.0001 ? "under 0.01%" : pct(k.default_probability_1y, 2)}</b> chance of default within a year (Eq 83; a risk-neutral, rough figure; Moody's calibrates it to real default histories).`,
      ]) : `<p class="small">${esc(EQ(r, 83).note || "Distance to default is not available for this stock.")}</p>`}
      ${who("Piotroski's score is a popular screen at asset managers; banks and credit analysts have used Altman's Z since 1968; Moody's KMV Expected Default Frequency is built on the Merton model.")}
      ${mistakes(["Using Altman or KMV for banks and insurers: they don't fit, which is why the site marks them 'not applicable'.", "Ignoring a distress signal because the share price looks cheap: cheap and distressed often go together."])}
      ${quiz("a distance to default of 3 means what, roughly?", "The asset value would have to fall 3 standard deviations to drop below the debt; on a bell curve that is about a 0.13% chance in a year.")}`;
  } });

  L.push({ id: "quality", part: 2, eqs: [13, 14, 42, 43, 75, 76], title: "Are the profits real? Accounting red flags professionals check", body(r) {
    if (r.is_etf) return `<p class="small">These checks read a company's accounts, so they don't apply to a fund. Pick a company above.</p>`;
    const m = V(r, 13), comps = D(r, 13).components || {}, acc = V(r, 42), gpa = V(r, 43), sue = V(r, 14), iss = V(r, 75), gr = V(r, 76), d76 = D(r, 76);
    const B = [["DSRI", 0.92, "money owed by customers growing faster than sales"], ["GMI", 0.528, "gross margin getting worse"], ["AQI", 0.404, "more 'soft' assets that are hard to check"], ["SGI", 0.892, "sales growth (fast growers are under pressure)"], ["DEPI", 0.115, "slower depreciation (flatters profit)"], ["SGAI", -0.172, "overheads against sales"], ["TATA", 4.679, "profit not backed by cash"], ["LVGI", -0.327, "more debt"]];
    const rows = B.map(([k, w, t]) => isNum(comps[k]) ? `<tr><td>${k}</td><td class="small">${t}</td><td class="num">${num(comps[k], 3)}</td><td class="num">${num(w, 3)}</td><td class="num">${num(w * comps[k], 3)}</td></tr>` : "").join("");
    return `${question("are the reported profits backed by real cash, and are they improving honestly?")}
      ${formula("Beneish M = −4.84 + 0.92·DSRI + 0.528·GMI + 0.404·AQI + 0.892·SGI + 0.115·DEPI − 0.172·SGAI + 4.679·TATA − 0.327·LVGI   (flag if M > −1.78)          accruals = (profit − operating cash flow) / assets          gross profitability = gross profit / assets          net issuance = ln(shares now / shares a year ago)",
        [["each index", "this year's ratio ÷ last year's (1 = no change)"], ["accruals", "the part of profit that isn't cash yet; high accruals often reverse"], ["SUE", "standardised unexpected earnings: (EPS − EPS a year earlier − usual change) / usual variation"]])}
      ${example(r)}
      ${isNum(m) && rows ? `<table class="small"><thead><tr><th>Index</th><th>What it checks</th><th class="num">Value</th><th class="num">Weight</th><th class="num">Weight × value</th></tr></thead><tbody>${rows}</tbody></table>
        <p class="small">M = −4.84 + sum of the last column = <b>${num(m, 2)}</b> (Eq 13). ${m > -1.78 ? "Above −1.78: <b>flagged</b>. A reason to read the accounts carefully, not proof of wrongdoing." : "Below −1.78: no manipulation flag."}</p>` : `<p class="small">Beneish M-score: ${esc(EQ(r, 13).note || "not available")}.</p>`}
      ${steps([
        isNum(acc) ? `Accruals (Eq 42) = <b>${pct(acc, 1)}</b> of assets. ${acc < 0 ? "Cash flow is above reported profit: a good sign." : acc > 0.05 ? "Profit runs well ahead of cash: a warning sign (such profits tend to fall back)." : "Profit and cash roughly match."}` : "",
        isNum(gpa) ? `Gross profitability (Eq 43) = gross profit / assets = <b>${pct(gpa, 1)}</b>. Higher is better; it is one of the most reliable quality measures in research.` : "",
        isNum(sue) ? `Earnings surprise (Eq 14): <b>${num(sue, 2)}</b> standard deviations. ${sue > 1 ? "A clearly positive surprise; prices often keep drifting up for weeks after one." : sue < -1 ? "A clearly negative surprise; prices often keep drifting down." : "No big surprise."}` : `Earnings surprise (Eq 14): ${esc(EQ(r, 14).note || "not available")}.`,
        isNum(iss) ? `Net share issuance (Eq 75) = <b>${pct(iss, 1, true)}</b>. ${iss < -0.005 ? "The company bought back shares, which usually signals confidence." : iss > 0.02 ? "New shares were issued; issuers have historically done worse." : "Little change in the number of shares."}` : "",
        isNum(gr) ? `Growth against the same period a year earlier (Eq 76): revenue <b>${pct(gr, 1, true)}</b>${isNum(d76.earnings_growth) ? `, earnings ${pct(d76.earnings_growth, 1, true)}` : ""}${isNum(d76.margin_change) ? `, margin ${pct(d76.margin_change, 1, true)} points` : ""}.` : "",
      ])}
      ${calc("accruals", "the accruals check", [["ni", "Profit", 100, 10], ["cfo", "Operating cash flow", 120, 10], ["ta", "Total assets", 1000, 50]])}
      ${who("the Beneish model is used by forensic accountants and short sellers (Cornell students flagged Enron with it in 1998); accruals (Sloan 1996), gross profitability (Novy-Marx 2013) and issuance (Pontiff & Woodgate 2008) are quality factors used by quant managers; earnings surprises drive 'post-earnings drift' strategies (Bernard & Thomas 1989).")}
      ${mistakes(["Treating a red flag as proof. It is a reason to read the accounts carefully.", "Celebrating profit growth that isn't matched by cash."])}
      ${quiz("profit is 100 and operating cash flow is 40, with assets of 1,000. What are the accruals?", "(100 − 40) / 1,000 = 6% of assets: profit runs well ahead of cash, a warning sign.")}`;
  } });
  CALCS.accruals = (v) => {
    const a = (v.ni - v.cfo) / Math.max(v.ta, 1);
    return `Accruals = (${v.ni} − ${v.cfo}) / ${v.ta} = <b>${pct(a, 1)}</b>: ${a < 0 ? "cash above profit, a good sign" : a > 0.05 ? "profit well ahead of cash, a warning sign" : "profit and cash roughly match"}.`;
  };

  // ============================== Part 4: expected return and signals
  L.push({ id: "factors", part: 3, eqs: [17, 36, 86], title: "Factor models and the risk split (Fama-French, MSCI Barra)", body(r) {
    const d17 = D(r, 17), lo = d17.loadings || {}, rs = r.risk_split || {}, iv = V(r, 36);
    const NAMES = { MKT: "the whole market", SMB: "small companies", HML: "cheap (value) companies", RMW: "profitable companies", CMA: "companies that invest conservatively", WML: "recent winners (momentum)", Mom: "recent winners (momentum)" };
    return `${question(`which broad "styles" drive this ${kind(r)}, and how much of its risk can be removed by spreading money?`)}
      ${formula("Rᵢ − r_f = α + b·MKT + s·SMB + h·HML + r·RMW + c·CMA + m·WML + ε          specific risk share = 1 − R²",
        [["MKT, SMB, …", "the returns of six well-known investing styles"], ["b, s, h, …", "loadings: how much it behaves like each style"], ["ε", "what is left: news specific to this company"], ["R²", "the share of its ups and downs the styles explain"]])}
      ${example(r)}
      ${Object.keys(lo).length ? steps(Object.entries(lo).filter(([k]) => k !== "alpha").map(([k, x]) => `${esc(k)} loading <b>${num(x, 2)}</b>: it behaves ${Math.abs(x) < 0.1 ? "little like" : x > 0 ? "like" : "unlike (opposite to)"} ${esc(NAMES[k] || k)}${k === "MKT" ? ` (a 10% market move: about ${num(10 * x, 1)}%)` : ""}.`)) : missing("Factor loadings")}
      ${isNum(rs.systematic) ? steps([
        `The market${rs.model === "factor model" ? " and these styles" : ""} explain R² = <b>${pct(rs.systematic, 0)}</b> of its ups and downs (Eq 86): that part you can't diversify away.`,
        `The other <b>${pct(rs.specific, 0)}</b> is specific to ${esc(r.symbol)}${isNum(iv) ? `; as a volatility that is ${pct(iv, 1)} a year (Eq 36)` : ""}. In a portfolio of 20–30 different holdings, most of this part cancels out (${lref("diversify")}).`,
      ]) : ""}
      ${who("Fama-French factors (Eugene Fama, Nobel Prize 2013) are the basis of factor investing at Dimensional Fund Advisors and AQR. MSCI Barra's risk models, used across the asset-management industry, split risk into factor and specific parts the same way.")}
      ${mistakes(["Thinking 5 technology stocks are diversified: they share the same style risk.", "Chasing a style after it has done well for a year."])}
      ${quiz("R² is 30%. How much of the stock's ups and downs could diversification remove?", "Up to the specific 70% (in variance terms); the 30% market and style part stays.")}`;
  } });

  const SIG_NAMES = { mom_12_1: "12-month momentum", rev_1m: "last month reversed", vol_yz_3m: "volatility", ivol_3m: "company-specific volatility", beta_1y: "beta", amihud_3m: "illiquidity", log_mcap: "company size", bm: "book-to-market (value)", ep: "earnings yield", fv_gap: "gap to fair value", icc_spread: "implied cost of capital", gp_a: "gross profitability", accruals: "accruals", fscore: "Piotroski score", zscore: "Altman Z", mscore: "Beneish M", roe: "return on equity", asset_growth: "asset growth", sue: "earnings surprise", tone: "report tone", similarity: "report similarity", insider_npr: "insider buying", short_ratio: "short selling", rev_growth: "revenue growth", earn_growth: "earnings growth", margin_chg: "margin change", net_issuance: "share issuance", tone_chg: "change in report tone" };
  L.push({ id: "signals", part: 3, eqs: [18, 35, 64, 65, 72, 73, 74, 81], title: "Momentum, trend and short-term patterns: what survives honest testing?", body(r, ctx) {
    const P = (r.signals || {}).percentiles || {}, mk = ctx.mk || {}, it = mk.ic_table || {}, sel = mk.selected || [];
    const tsm = D(r, 81), ts = V(r, 81);
    const rowsIC = Object.entries(it).filter(([, s]) => isNum(s.mean_ic) && s.mean_ic !== 0).sort((a, b) => Math.abs(b[1].t_nw || 0) - Math.abs(a[1].t_nw || 0)).slice(0, 12)
      .map(([k, s]) => `<tr><td>${esc(SIG_NAMES[k] || k)}</td><td class="num">${num(s.mean_ic, 3)}</td><td class="num">${num(s.t_nw, 1)}</td><td>${sel.includes(k) ? "✅ used" : s.excluded === "survivorship" ? "off: survivorship bias" : s.excluded === "wrong sign" ? "off: opposite to research" : (s.n || 0) < 36 ? `too little history (${s.n || 0} months, 36 needed)` : Math.abs(s.t_nw || 0) > 3 ? "not picked in the latest training years" : "too weak (|t| ≤ 3)"}</td></tr>`).join("");
    return `${question("do recent price moves predict future ones? Which patterns survive an honest test?")}
      ${formula("momentum = P(1 month ago) / P(12 months ago) − 1          reversal = −(last month's return)          MAX = largest daily gain last month          52-week ratio = P / 52-week high          trend: position = sign(r₁₂ − r_f) × min(40% / σ, 2)          overnight = Σ ln(open / previous close)",
        [["momentum", "winners of the past year tend to keep winning for a while (skipping the last month)"], ["reversal", "last month's losers often bounce, winners give back a little"], ["MAX", "'lottery' stocks with huge single-day jumps tend to do worse later"], ["trend", "time-series momentum: own past return decides long or short, scaled to a 40% volatility target"]])}
      ${example(r)}
      ${steps([
        isNum(V(r, 18)) ? `12-1 momentum (Eq 18): <b>${pct(V(r, 18), 1, true)}</b>${isNum(P.mom_12_1) ? `, higher than ${pct(P.mom_12_1, 0)} of the market` : ""}.` : "",
        isNum(V(r, 35)) ? `Reversal (Eq 35): <b>${pct(V(r, 35), 1, true)}</b> (minus last month's return).` : "",
        isNum(V(r, 64)) ? `Largest daily gain last month (Eq 64): <b>${pct(V(r, 64), 1)}</b>. Price / 52-week high (Eq 65): <b>${pct(V(r, 65), 0)}</b>.` : "",
        isNum(ts) ? `Trend (Eq 81): 12-month return minus cash = <b>${pct(ts, 1, true)}</b>, so the trend signal is <b>${tsm.signal > 0 ? "up (long)" : "down (short)"}</b>; a trend follower would hold ${num(tsm.vol_scaled_position, 2)}× of its money in it to target 40% volatility.` : "",
        isNum(V(r, 72)) ? `Last month's overnight moves added up to ${pct(V(r, 72), 1, true)}, the daytime moves to ${pct(D(r, 72).daytime, 1, true)} (Eq 72).` : "",
        isNum(V(r, 74)) ? `Seasonality (Eq 74): in this calendar month it has averaged <b>${pct(V(r, 74), 1, true)}</b> over past years.` : "",
      ])}
      ${rowsIC ? `<p class="small"><b>How well each signal ranked stocks' next-12-month returns in the ${esc(r.market)} market</b> (information coefficient = rank correlation between the signal and the later return; t above 3 needed; sector momentum, Eq 73, and the short-horizon tests are on the Track record page):</p>
        <table class="small"><thead><tr><th>Signal</th><th class="num">IC</th><th class="num">t</th><th>Used?</th></tr></thead><tbody>${rowsIC}</tbody></table>
        <p class="small muted">An IC of 0.05 sounds tiny, but across hundreds of stocks every month it can be worth a few percent a year. Most patterns fail the test, which is the honest result.</p>` : ""}
      ${calc("tsmom", "the trend-following rule", [["r", "Return over the last 12 months (%)", isNum(ts) ? +(((ts) + ((r.forecast || {}).risk_free || 0.04)) * 100).toFixed(1) : 15, 1], ["c", "Cash rate (%)", +(((r.forecast || {}).risk_free || 0.04) * 100).toFixed(2), 0.25], ["s", "Volatility (%)", +((((r.forecast || {}).volatility || {}).sigma_1y || 0.25) * 100).toFixed(0), 1]])}
      ${who("AQR ('Value and Momentum Everywhere', Asness, Moskowitz & Pedersen 2013) and Man AHL run momentum and trend strategies; MSCI publishes momentum indexes; trend following is the core of managed-futures funds (Moskowitz, Ooi & Pedersen 2012).")}
      ${mistakes(["Buying a stock only because it went up: momentum works on average across hundreds of stocks, not reliably for one.", "Believing a chart pattern that was never tested on data it hadn't seen."])}
      ${quiz("a stock rose 30% last year, cash pays 4% and its volatility is 50%. What does the trend rule hold?", "Signal up (30% > 4%); size = 40% / 50% = 0.8 of the money.")}`;
  } });
  CALCS.tsmom = (v) => {
    const up = v.r > v.c, size = Math.min(40 / Math.max(v.s, 1), 2);
    return `Signal: <b>${up ? "up (hold)" : "down (avoid or sell short)"}</b>; size = min(40% / ${v.s}%, 2) = <b>${num(size, 2)}×</b> of the money${size > 1 ? " (above 1 means borrowing: the rule was designed for futures)" : ""}.`;
  };

  L.push({ id: "options", part: 3, eqs: [25, 27, 77], title: "What the options market expects: Black-Scholes and implied volatility", body(r) {
    const c = r.currency, iv = V(r, 27), d27 = D(r, 27), note27 = EQ(r, 27).note || "", ev = V(r, 77), h1 = ((r.short_term || {}).horizons || {})["1"];
    const gbm = V(r, 25), q = (r.forecast || {}).price_quantiles || {}, rf = (r.forecast || {}).risk_free || 0.04;
    const month = isNum(iv) ? r.price * iv * Math.sqrt(21 / 252) : null;
    return `${question("option prices reveal how much the market expects a price to move. How do we read them?")}
      ${formula("C = S·N(d₁) − K·e^(−rT)·N(d₂)      d₁ = [ln(S/K) + (r + σ²/2)·T] / (σ√T)      d₂ = d₁ − σ√T          implied volatility = the σ that makes C equal the market price          expected move ≈ S × σ × √(days / 252)",
        [["C", "price of a call option (the right to buy at K)"], ["S", "today's price"], ["K", "strike price"], ["T", "time to expiry in years"], ["N()", "the bell-curve probability"], ["σ", "volatility; the only input nobody knows, so the market price reveals it"]])}
      ${example(r)}
      ${steps([
        isNum(d27.bsm_atm_call) ? `On HKEX, an at-the-money call option on ${esc(r.symbol)} costs about ${money(d27.bsm_atm_call, c)}. Solving Black-Scholes for σ gives implied volatility <b>${pct(d27.iv_reinverted || iv, 1)}</b> (Eq 27).` : "",
        !isNum(d27.bsm_atm_call) && isNum(iv) ? `${esc(note27.split(";")[0])}: implied volatility about <b>${pct(iv, 1)}</b> a year (Eq 27).` : "",
        isNum(month) ? `The options market's expected move over a month: ${money(r.price, c)} × ${pct(iv, 1)} × √(21/252) = <b>±${money(month, c)}</b> (about ±${pct(iv * Math.sqrt(21 / 252), 1)}), roughly 2 times in 3.` : "",
        isNum(d27.weight_in_short_term) ? `How much the short-term forecast trusts it: it earned <b>${pct(d27.weight_in_short_term, 0)}</b> of the weight in the honest volatility test (${lref("garch")}).` : "",
        isNum(ev) && h1 ? `Results days (Eq 77): this company's results days moved ${num(ev, 1)}× the normal variance, so a normal day's ±${pct(h1.sigma, 2)} becomes about ±${pct(h1.sigma * Math.sqrt(ev), 2)} on a results day.` : "",
        isNum(gbm) && isNum(q["0.5"]) ? `The textbook Black-Scholes world (constant volatility, no jumps, Eq 25) puts the middle price in a year at ${money(gbm, c)}; the site's full simulation, with fat tails, jumps and changing volatility, at ${money(q["0.5"], c)}.` : "",
      ])}
      ${calc("bsm", "price an option with Black-Scholes", [["S", "Price", +num(r.price, 2).replace(/,/g, ""), 1], ["K", "Strike", +num(r.price, 2).replace(/,/g, ""), 1], ["days", "Days to expiry", 30, 1], ["sig", "Volatility (%)", isNum(iv) ? Math.round(iv * 100) : 25, 1], ["r", "Interest rate (%)", +(rf * 100).toFixed(2), 0.25]])}
      ${who("Black-Scholes-Merton (Nobel Prize 1997) prices options on every derivatives desk; Cboe computes the VIX from S&P 500 options; options traders price the 'earnings move' around results.")}
      ${mistakes(["Thinking implied volatility predicts direction: it only says how big moves may be.", "Forgetting that options get expensive just before results and cheap right after."])}
      ${quiz("price 100, implied volatility 32%. What move does the options market expect over the next 63 trading days (3 months)?", "100 × 0.32 × √(63/252) = 100 × 0.32 × 0.5 = ±16.")}`;
  } });
  CALCS.bsm = (v) => {
    const T = Math.max(v.days, 1) / 365, o = bsm(v.S, v.K, T, v.r / 100, Math.max(v.sig, 0.1) / 100);
    return `d₁ = ${num(o.d1, 3)}, d₂ = ${num(o.d2, 3)}. Call = <b>${num(o.call, 2)}</b>, put = <b>${num(o.put, 2)}</b>. Expected move to expiry ≈ ±${num(v.S * v.sig / 100 * Math.sqrt(T), 2)}.`;
  };

  // mini word lists for the text calculator (the engine uses a much larger Loughran-McDonald-style lexicon)
  const POS = new Set("achieve achieved benefit benefits best better boost confident excellent exceed exceeded gain gains good great grew grow growth improve improved improvement increase increased innovative leading opportunity opportunities outperform positive profit profitable progress record recovery robust solid strong stronger success successful upgrade".split(" "));
  const NEG = new Set("adverse bad challenging claims closure concern concerns decline declined decrease decreased default delay difficult down downgrade fail failed failure fall fell impairment investigation lawsuit litigation loss losses negative penalty problem problems restructuring risk risks shortfall slowdown uncertain uncertainty volatile weak weakness worse".split(" "));
  L.push({ id: "text", part: 3, eqs: [49, 50, 51, 52], title: "Reading reports, insiders and short sellers", body(r) {
    const tone = V(r, 49), d49 = D(r, 49), sim = V(r, 50), npr = V(r, 51), sh = V(r, 52), shNote = EQ(r, 52).note || "";
    return `${question("can the words in company reports, insiders' trades and short sellers' bets warn us early?")}
      ${formula("tone = (positive words − negative words) / (positive + negative)          similarity = cos θ = (A·B) / (|A|·|B|)          insider ratio = (buys − sells) / (buys + sells)          days to cover = shares sold short / average daily volume",
        [["A, B", "word counts of this report and the previous one"], ["cos θ", "1 = identical wording, 0 = nothing in common"]])}
      ${example(r)}
      ${steps([
        isNum(tone) ? `Report tone (Eq 49): <b>${num(tone, 2)}</b> over ${num(d49.words, 0)} words (${esc((EQ(r, 49).note || "").split(";").slice(-1)[0].trim())}). Finance reports are usually negative in tone (risk disclosures), so the change matters more than the level.` : `Report tone (Eq 49): ${esc(EQ(r, 49).note || "not available")}.`,
        isNum(sim) ? `Similarity with the previous report (Eq 50): <b>${num(sim, 3)}</b>. ${sim > 0.9 ? "Little changed. Research found companies that change their reports a lot later do worse ('Lazy Prices')." : "A lot changed: worth reading what was rewritten."}` : `Report similarity (Eq 50): ${esc(EQ(r, 50).note || "not available")}.`,
        isNum(npr) ? `Insiders (Eq 51): net purchase ratio <b>${num(npr, 2)}</b> over 6 months (+1 = only buying, −1 = only selling).` : `Insiders (Eq 51): ${esc(EQ(r, 51).note || "not available")}.`,
        isNum(sh) ? `Short selling (Eq 52): <b>${shNote.includes("days to cover") ? num(sh, 1) + " days to cover" : pct(sh, 0) + " of reported volume"}</b>. ${shNote.includes("FINRA") ? "Around 40–50% is normal in the US, because market makers sell short to fill buy orders; only unusual changes matter." : shNote.includes("days to cover") ? "It would take this many days of normal trading for short sellers to buy back; above 5–10 days is high." : ""}` : "",
      ])}
      <div class="calc" data-calc="text"><b>Try it yourself: tone and similarity of two short texts</b><div class="controls" style="display:block">
        <label style="display:block">Last year's text<textarea data-k="a" rows="2" style="width:100%">Revenue grew strongly and profit reached a record. We see good opportunities.</textarea></label>
        <label style="display:block">This year's text<textarea data-k="b" rows="2" style="width:100%">Revenue declined and we recorded an impairment. Litigation risk and uncertainty remain.</textarea></label></div><div class="calc-out small"></div></div>
      ${who("Loughran & McDonald's finance word lists are used by text-analysis teams at banks and quant funds; 'Lazy Prices' (Cohen, Malloy & Nguyen 2020) is a published quant signal; insider trades (Seyhun 1986) and short interest are followed by hedge funds and prime brokers.")}
      ${mistakes(["Reading one insider sale as bad news: insiders sell for many reasons (taxes, a house). Buying is the stronger signal.", "Judging tone with everyday words: 'liability' or 'tax' are not negative in finance, which is why finance-specific word lists exist."])}
      ${quiz("a report has 30 positive and 70 negative finance words. What is its tone?", "(30 − 70) / (30 + 70) = −0.40.")}`;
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
    return `Last year: ${ta1.p} positive, ${ta1.n} negative → tone <b>${num(ta1.t, 2)}</b>. This year: ${tb.p} positive, ${tb.n} negative → tone <b>${num(tb.t, 2)}</b>. Similarity cos θ = <b>${num(simv, 2)}</b>.`;
  };

  L.push({ id: "ml", part: 3, eqs: [32, 53, 54, 55, 56, 66, 33], title: "Machine learning: how the stock-ranking model is built, and how good it really is", body(r, ctx) {
    const mk = ctx.mk || {}, ev = mk.evaluation || {}, ic = ev.ic || {}, bg = ev.bates_granger_weights || {}, mse = ev.model_mse || {}, dm = ev.diebold_mariano || {};
    const alpha = V(r, 55), wcs = ((r.forecast || {}).view_weights || {})["cross-sectional model"], n = mk.n_stocks_now;
    const MN = { fm: "Fama-MacBeth (linear)", enet: "elastic net", gbt: "boosted trees", mlp: "neural network" };
    return `${question("how does a machine-learning model rank hundreds of stocks, and how do we know if it works?")}
      ${steps([
        "Every month, each signal (momentum, value, profitability, …) is turned into a rank between −0.5 and +0.5 across all stocks, so no single number can dominate.",
        "The target: each stock's return over the next 12 months minus the market average.",
        `A signal is allowed in only if its information coefficient has t > 3 in the training years and points the way published research found. Company size and trading volume are never used, because with free data they mostly measure survivorship bias (${lref("testing")}).`,
        "Four models learn from the allowed signals: Fama-MacBeth (average of monthly regressions, Eq 54), elastic net (a regression that shrinks weak signals to zero, Eq 32), gradient-boosted trees (hundreds of small decision trees, each correcting the last, Eq 55) and a three-layer neural network (Eq 66).",
        "Walk forward: train on years before Y, predict every month of year Y, move one year on, repeat. The model never sees the answers it is tested on.",
        "Blend the four with Bates-Granger weights (Eq 56): each model's weight is proportional to 1 / its error on unseen data.",
        "Score it: information coefficient (Eq 53), its t-statistic with Newey-West errors (Eq 60), out-of-sample R² and the Diebold-Mariano test against 'no skill' (Eq 33).",
      ])}
      ${formula("IC = rank correlation(forecast, later return)          IR ≈ IC × √breadth  (Grinold-Kahn)          R²_OS = 1 − Σ(r − r̂)² / Σ(r − r̄)²          wᵢ = (1/MSEᵢ) / Σⱼ(1/MSEⱼ)          elastic net: min Σ(r − z'b)² + λ[α·|b|₁ + (1 − α)·|b|²₂]",
        [["breadth", "the number of independent bets (stocks × rebalances)"], ["r̂", "the model's forecast; r̄ = the no-skill forecast (zero excess return)"], ["λ, α", "how strongly the elastic net shrinks the weights"]])}
      <p class="small"><b>The real test results for the ${esc(r.market)} market:</b></p>
      ${isNum(ic.mean_ic) ? steps([
        `Test years ${esc(ev.test_years || "–")}, ${(ev.n_predictions || 0).toLocaleString()} stock-month forecasts it had not seen.`,
        `Average IC <b>${num(ic.mean_ic, 3)}</b> (t = ${num(ic.t_nw, 1)}); the IC was positive in ${pct(ic.hit_rate, 0)} of months.`,
        isNum(n) ? `Fundamental law: IR ≈ ${num(ic.mean_ic, 3)} × √${n} ≈ ${num(ic.mean_ic * Math.sqrt(n), 2)} (an upper bound: stocks are not independent bets).` : "",
        `Out-of-sample R² = <b>${pct(ev.r2_oos, 2)}</b>. Even good models explain only a few percent of stock returns; the best published neural networks explain under 1% a month.`,
        isNum(dm.pvalue) ? `Diebold-Mariano p-value = ${num(dm.pvalue, 3)} (${dm.pvalue < 0.05 ? "better than no skill, beyond luck" : "not clearly better than no skill"}).` : "",
        Object.keys(bg).length ? `Blend weights: ${Object.entries(bg).map(([k, x]) => `${MN[k] || k} ${pct(x, 0)}`).join(", ")} (errors ${Object.entries(mse).map(([k, x]) => num(x, 4)).join(" / ")}: almost equal, so almost equal weights).` : "",
        `Signals used now: <b>${(mk.selected || []).length ? esc(mk.selected.map((k) => SIG_NAMES[k] || k).join(", ")) : "none passed"}</b>.`,
      ]) : `<p class="small muted">The market-level test results load with the market data; see the Track record page.</p>`}
      ${isNum(alpha) ? `<p class="small">For ${esc(r.symbol)}: the blended model's 12-month view is <b>${pct(alpha, 1, true)}</b> against the market${isNum(wcs) ? `, and Black-Litterman gives that view ${pct(wcs, 0)} of the weight (${lref("bl")})` : ""}.</p>` : ""}
      <p class="small flag"><b>Survivorship bias:</b> the test follows today's companies back in time; companies that shrank or failed are missing. That flatters every number above. Read them as an upper bound.</p>
      ${calc("law", "the fundamental law of active management", [["ic", "Information coefficient", 0.05, 0.01], ["b", "Independent bets per year", 100, 10]])}
      ${who("Gu, Kelly & Xiu (2020, 'Empirical Asset Pricing via Machine Learning') compared exactly these model families; Bryan Kelly leads machine-learning research at AQR. The fundamental law (Grinold & Kahn, written at Barra) is how quant managers judge signals. Bates-Granger combination is standard in central-bank forecasting.")}
      ${mistakes(["Trusting accuracy measured on the data the model was trained on.", "Believing a website's '90% accuracy' with no dated, out-of-sample record (this site's records are on the Track record page)."])}
      ${quiz("a model has IC 0.04 and makes 400 independent bets a year. What information ratio does the fundamental law suggest?", "0.04 × √400 = 0.04 × 20 = 0.8.")}`;
  } });
  CALCS.law = (v) => `IR ≈ ${v.ic} × √${v.b} = <b>${num(v.ic * Math.sqrt(Math.max(v.b, 0)), 2)}</b> (above 0.5 is good for a professional fund; real bets are correlated, so the true figure is lower).`;

  L.push({ id: "bl", part: 3, eqs: [31], title: "Combining opinions: Black-Litterman (Goldman Sachs)", body(r) {
    const fc = r.forecast || {}, w = fc.view_weights || {}, prior = fc.prior_expected_return, post = fc.posterior_log_mean, d31 = D(r, 31);
    const pl = d31.prior, alpha = fc.alpha_cross_sectional, ar = V(r, 19);
    const views = { prior: pl, "cross-sectional model": isNum(pl) && isNum(alpha) ? pl + alpha : null, "ARIMA time series": ar };
    const parts = Object.entries(w).filter(([k, x]) => isNum(x) && isNum(views[k]));
    const sum = parts.reduce((s, [k, x]) => s + x * views[k], 0), ok = parts.length === Object.keys(w).length && isNum(post) && Math.abs(sum - post) < 0.003;
    return `${question("several models have opinions. How much should each move the forecast?")}
      ${formula("posterior = (prior / τΣ + Σᵢ viewᵢ / Ωᵢ) / (1 / τΣ + Σᵢ 1 / Ωᵢ)          i.e. a weighted average with weights ∝ 1 / uncertainty",
        [["prior", `the fair return from CAPM (${lref("capm")})`], ["viewᵢ", "an opinion, e.g. the stock-ranking model or a time-series forecast"], ["Ωᵢ", "how uncertain that opinion is; set from how well that kind of opinion predicted returns on data it had not seen"], ["τΣ", "how uncertain the prior is"]])}
      <p class="small">In words: each opinion's weight depends on how reliable it has proven to be. An unreliable opinion gets almost no weight.</p>
      ${example(r)}
      ${steps([
        `Prior (CAPM): <b>${pct(prior, 2)}</b> a year${isNum(pl) ? `, or ${pct(pl, 2)} as a log return after dividends and the volatility adjustment` : ""}.`,
        ...Object.entries(w).map(([k, x]) => `"${esc(k)}"${isNum(views[k]) ? ` says ${pct(views[k], 2, true)}` : ""}; weight earned: <b>${pct(x, 1)}</b>.`),
        ok ? `Weighted average: ${parts.map(([k, x]) => `${num(x, 3)} × ${pct(views[k], 2)}`).join(" + ")} = <b>${pct(post, 2, true)}</b>.` : `Result (as a yearly log return): <b>${pct(post, 2, true)}</b>.`,
        `Turned back into a simple return with the volatility allowed for: expected total return <b>${pct(fc.expected_total_return, 1, true)}</b>. This is the centre of the Monte Carlo simulation (${lref("montecarlo")}).`,
      ])}
      ${calc("bl", "blend two opinions", [["p", "Prior (%)", 8, 0.5], ["sp", "Its uncertainty (± %)", 3, 0.5], ["v", "A model's view (%)", 14, 0.5], ["sv", "Its uncertainty (± %)", 6, 0.5]])}
      ${who("developed at Goldman Sachs by Fischer Black and Robert Litterman (1990–92); widely used by asset managers to blend forecasts with market equilibrium.")}
      ${mistakes(["Trusting a model's opinion because it sounds clever: here every opinion must earn its weight in testing."])}
      ${quiz("prior 8% (± 2%) and a view of 12% (± 4%). What is the blend?", "Weights ∝ 1/variance: 1/4 and 1/16 → 80% and 20%. Blend = 0.8 × 8% + 0.2 × 12% = 8.8%.")}`;
  } });
  CALCS.bl = (v) => {
    const a = 1 / Math.pow(Math.max(v.sp, 0.01), 2), b = 1 / Math.pow(Math.max(v.sv, 0.01), 2), wa = a / (a + b);
    return `Weights ∝ 1 / uncertainty²: prior <b>${pct(wa, 0)}</b>, view <b>${pct(1 - wa, 0)}</b>. Blend = ${num(wa, 2)} × ${v.p}% + ${num(1 - wa, 2)} × ${v.v}% = <b>${num(wa * v.p + (1 - wa) * v.v, 2)}%</b>, uncertainty ± ${num(1 / Math.sqrt(a + b), 2)}%.`;
  };

  L.push({ id: "montecarlo", part: 3, eqs: [28, 25], title: "Simulating 20,000 futures: Monte Carlo", body(r) {
    const c = r.currency, fc = r.forecast || {}, q = fc.price_quantiles || {};
    return `${question("instead of one guess, what is the whole range of possible prices in a year?")}
      ${formula("Sₜ₊₁ = Sₜ × exp( (μ − σ²/2)·Δt + σ·√Δt·Z )      repeated 252 times per path, for 20,000 paths",
        [["S", "the price"], ["μ", `expected return per year (from ${lref("bl")})`], ["σ", "volatility per year (here it changes day to day, as in GARCH)"], ["Δt", "one day = 1/252 year"], ["Z", "a random draw with fat tails, plus jumps and calm/stressed regimes"]])}
      ${example(r)}
      ${steps([
        `Today: S₀ = ${money(r.price, c)}; expected total return ${pct(fc.expected_total_return, 1, true)}; volatility ${pct((fc.volatility || {}).sigma_1y, 0)}.`,
        `After simulating 20,000 years: half end below <b>${money(q["0.5"], c)}</b> (the median), 8 in 10 between <b>${money(q["0.1"], c)}</b> and <b>${money(q["0.9"], c)}</b>, 19 in 20 between ${money(q["0.025"], c)} and ${money(q["0.975"], c)}.`,
        `In ${pct(fc.prob_price_up, 0)} of them the price ends higher than today; in ${pct(fc.prob_beat_cash, 0)} it beats keeping the money in cash.`,
        isNum(V(r, 25)) ? `For comparison, the plain textbook model (geometric Brownian motion, Eq 25) puts the median at ${money(V(r, 25), c)}.` : "",
      ])}
      <div class="calc" data-calc="mc"><b>Try it yourself: run 2,000 simulated years in your browser</b><div class="controls"><label>Expected return (%)<input type="number" data-k="mu" value="${num((fc.expected_total_return || 0.07) * 100, 1)}" step="0.5"></label><label>Volatility (%)<input type="number" data-k="sig" value="${num(((fc.volatility || {}).sigma_1y || 0.25) * 100, 0)}" step="1"></label><label>Start price<input type="number" data-k="s0" value="${num(r.price, 2).replace(/,/g, "")}" step="any"></label></div><div class="calc-out small"></div></div>
      ${who("Monte Carlo simulation (Boyle 1977) is the engine of bank risk systems and derivatives pricing.")}
      ${mistakes(["Reading the middle path as the forecast: the whole range is the forecast.", "Forgetting the range is wide: one year of a stock is very uncertain."])}
      ${quiz("in 20,000 simulated years, 12,400 end higher than today. What is the probability of a gain?", "12,400 / 20,000 = 62%.")}`;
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
    return `Of 2,000 simulated years: median <b>${num(q(0.5), 2)}</b>; 8 in 10 between <b>${num(q(0.1), 2)}</b> and <b>${num(q(0.9), 2)}</b>; ${pct(out.filter((x) => x > v.s0).length / out.length, 0)} end higher.`;
  };

  // ============================== Part 5: from forecast to portfolio
  L.push({ id: "kelly", part: 4, eqs: [61, 62], title: "How much to buy: the Kelly formula and risk budgets", body(r) {
    const si = r.sizing_inputs || {}, sc = r.scorecard || {}, prof = ((sc.sizing || {}).profiles || {}).balanced || { kelly_fraction: 0.5, max_weight: 0.1, es_budget: 0.04 };
    const full = isNum(si.mu_excess) && isNum(si.sigma2) ? si.mu_excess / (si.sigma2 + Math.max(si.param_var || 0, 0)) : null;
    return `${question("what share of my money should go into this one holding?")}
      ${formula("f* = (μ − r_f) / (σ² + Var(μ̂))          then f = fraction × f*, capped by the risk budget  B / ES₉₉  and a maximum weight",
        [["μ − r_f", "expected return above cash, after trading costs"], ["σ²", "variance of the return"], ["Var(μ̂)", "uncertainty about μ itself, which shrinks the bet"], ["fraction", "25% / 50% / 75% for conservative / balanced / aggressive"], ["ES₉₉", "average loss in the worst 1% of years"]])}
      <p class="small"><b>Worked example with ${esc(r.symbol)} (balanced profile):</b></p>
      ${isNum(full) ? steps([
        `Expected return above cash after costs: μ − r_f = <b>${pct(si.mu_excess, 2)}</b>; variance σ² = ${num(si.sigma2, 4)}; uncertainty Var(μ̂) = ${num(si.param_var, 4)}.`,
        `Full Kelly (Eq 61): f* = ${num(si.mu_excess, 4)} / (${num(si.sigma2, 4)} + ${num(si.param_var, 4)}) = <b>${pct(full, 1)}</b> of your money.`,
        `Professionals use a fraction because the inputs are uncertain: × ${num(prof.kelly_fraction, 2)} = <b>${pct(full * prof.kelly_fraction, 1)}</b>.`,
        `Risk budget (Eq 62): a 1-in-100 bad year (ES₉₉ = ${pct(si.es99, 0)}) may cost at most ${pct(prof.es_budget, 0)} of your money, so f ≤ ${pct(prof.es_budget, 0)} / ${pct(si.es99, 0)} = <b>${pct(prof.es_budget / si.es99, 1)}</b>.`,
        `Maximum weight per holding: ${pct(prof.max_weight, 0)}. The final size is the smallest of these${sc.rating === "Hold" ? ", halved because it is rated Hold" : ""}${!(sc.sizing || {}).allowed ? ", but here the rating says not to buy at all" : ""}.`,
      ]) : missing("The sizing inputs")}
      ${calc("kelly", "the Kelly fraction", [["m", "Expected return above cash (%)", isNum(si.mu_excess) ? +(si.mu_excess * 100).toFixed(1) : 4, 0.5], ["s", "Volatility (%)", isNum(si.sigma2) ? +(Math.sqrt(si.sigma2) * 100).toFixed(0) : 25, 1], ["f", "Fraction of Kelly (%)", 50, 25]])}
      ${who("Ed Thorp's bet-sizing rule (Kelly 1956), used by quant traders; banks and funds cap positions with risk budgets in the same way.")}
      ${mistakes(["Betting full Kelly: if the inputs are a little optimistic, full Kelly loses badly.", `Ignoring correlation: two similar stocks are really one bet (${lref("diversify")}).`])}
      ${quiz("expected return above cash 5%, volatility 25%. What is full Kelly, and half Kelly?", "0.05 / 0.25² = 0.05 / 0.0625 = 80%; half Kelly = 40%, which a sensible cap would cut to 10–15%.")}`;
  } });
  CALCS.kelly = (v) => {
    const f = (v.m / 100) / Math.pow(v.s / 100, 2);
    return `Full Kelly = ${num(v.m / 100, 3)} / ${num(v.s / 100, 2)}² = <b>${pct(f, 0)}</b>; at ${v.f}% of Kelly: <b>${pct(f * v.f / 100, 1)}</b> of your money${f * v.f / 100 > 0.15 ? " (above a sensible 10–15% cap per holding)" : ""}.`;
  };

  L.push({ id: "diversify", part: 4, eqs: [68], title: "The maths of diversification (Markowitz)", body(r) {
    const vol = ((r.forecast || {}).volatility || {}).sigma_1y, rs = r.risk_split || {}, rho = isNum(rs.market_only) ? Math.sqrt(rs.market_only) : 0.5, mv = 0.18;
    const p50 = isNum(vol) ? Math.sqrt(0.25 * vol * vol + 0.25 * mv * mv + 2 * 0.25 * rho * vol * mv) : null;
    return `${question("why does owning several things reduce risk, and by how much?")}
      ${formula("σ²_p = w₁²σ₁² + w₂²σ₂² + 2·w₁·w₂·ρ·σ₁·σ₂          n holdings, average correlation ρ:   σ²_p ≈ σ² × (ρ + (1 − ρ) / n)",
        [["w", "share of money in each"], ["σ", "volatility of each"], ["ρ (rho)", "correlation: 1 = always move together, 0 = unrelated"], ["n", "number of holdings"]])}
      ${example(r)}
      ${isNum(vol) ? steps([
        `${esc(r.symbol)} alone: volatility <b>${pct(vol, 0)}</b>. A broad market fund: about ${pct(mv, 0)}. Their correlation is about <b>${num(rho, 2)}</b>.`,
        `Half in each: σ_p = √(0.5² × ${num(vol, 2)}² + 0.5² × ${num(mv, 2)}² + 2 × 0.5 × 0.5 × ${num(rho, 2)} × ${num(vol, 2)} × ${num(mv, 2)}) = <b>${pct(p50, 1)}</b>, less than the average of the two because they don't always move together.`,
        `With many stocks like it (correlation about 0.3, volatility ${pct(vol, 0)}): 1 stock ${pct(vol, 0)}, 5 stocks ${pct(vol * Math.sqrt(0.3 + 0.7 / 5), 0)}, 10 stocks ${pct(vol * Math.sqrt(0.3 + 0.7 / 10), 0)}, 30 stocks ${pct(vol * Math.sqrt(0.3 + 0.7 / 30), 0)}. The risk shrinks toward √0.3 × ${pct(vol, 0)} = ${pct(vol * Math.sqrt(0.3), 0)} and no further: that floor is market risk.`,
      ]) : missing("Volatility")}
      ${calc("div", "risk of n similar holdings", [["s", "Volatility of each (%)", isNum(vol) ? Math.round(vol * 100) : 30, 1], ["rho", "Average correlation", 0.3, 0.05], ["n", "Number of holdings", 10, 1]])}
      ${who("Harry Markowitz (1952, Nobel Prize 1990) founded modern portfolio construction; mean-variance optimisation (Eq 68) is the starting point at every asset manager.")}
      ${mistakes(["Owning many stocks from one industry: high correlation, little diversification.", "Thinking diversification protects against a market-wide crash: it removes company risk, not market risk."])}
      ${quiz("10 stocks, each 30% volatility, average correlation 0.3. Portfolio volatility?", "30% × √(0.3 + 0.7/10) = 30% × √0.37 ≈ 18%.")}`;
  } });
  CALCS.div = (v) => `Portfolio volatility ≈ ${v.s}% × √(${v.rho} + (1 − ${v.rho}) / ${v.n}) = <b>${num(v.s * Math.sqrt(v.rho + (1 - v.rho) / Math.max(v.n, 1)), 1)}%</b> (one holding: ${v.s}%).`;

  L.push({ id: "portfolio", part: 4, eqs: [67, 68, 69, 70, 71], title: "Building a portfolio like a fund manager", body(r, ctx) {
    const pf = ctx.pf || {}, uni = (pf.universes || {})[r.is_etf ? "etfs" : "stocks"] || {}, hz = (uni.horizons || {})["21"] || (pf.horizons || {})["21"] || {}, b = (hz.profiles || {}).balanced || {}, st = b.stats || {};
    const pos = (b.positions || []).slice().sort((x, y) => y.weight - x.weight), me = pos.find((x) => x.id === r.id), c = pf.currency || r.currency;
    return `${question("given many candidates, how do professionals decide how much of each to hold?")}
      ${formula("Ledoit-Wolf:  Σ̂ = δ·F + (1 − δ)·S          choose w to maximise  w'μ − (1 / 2c)·w'Σ̂w   with caps          risk share  RCᵢ = wᵢ·(Σ̂w)ᵢ / w'Σ̂w          effective bets = 1 / Σ RCᵢ²          HHI = Σ wᵢ²",
        [["S", "the correlation matrix measured from past returns (noisy with many stocks)"], ["F", "a simple target (every pair has the average correlation)"], ["δ", "how far to shrink S toward F, chosen by a formula"], ["c", "how much risk is accepted (a fraction of Kelly)"], ["RC", "each holding's share of the portfolio's total risk"], ["HHI", "Herfindahl index of concentration; 1/HHI = the effective number of holdings"]])}
      <p class="small"><b>The worked example: the site's balanced 1-month portfolio for the ${esc(r.market)} market</b> (caps: ${pct(b.max_weight, 0)} per holding, ${pct(b.sector_cap, 0)} per sector):</p>
      ${pos.length ? `<table class="small"><thead><tr><th>Holding</th><th class="num">Weight</th><th class="num">Share of risk</th></tr></thead><tbody>${pos.slice(0, 8).map((x) => `<tr><td>${esc(x.symbol)} <span class="muted">${esc(x.name !== x.symbol ? x.name : "")}</span></td><td class="num">${pct(x.weight, 1)}</td><td class="num">${pct(x.risk_share, 0)}</td></tr>`).join("")}${pos.length > 8 ? `<tr><td class="muted">… ${pos.length - 8} more</td><td></td><td></td></tr>` : ""}</tbody></table>
        ${steps([
          `Invested ${pct(b.invested, 0)}, cash ${pct(b.cash, 0)}: the optimiser keeps cash when the expected gains don't pay for the risk.`,
          `Portfolio volatility over a month (Eq 70: 20,000 correlated paths with fat tails) ≈ <b>${pct(b.portfolio_sigma, 1)}</b>; chance of a gain ${pct(st.prob_gain, 0)}; 1-in-20 monthly loss ${pct(st.var_95, 1)}.`,
          `Effective number of bets (Eq 69) = <b>${num(b.enb, 1)}</b>: the risk is spread as if over ${num(b.enb, 0)} equal, independent holdings.`,
          isNum(b.hhi) ? `Sector concentration (Eq 71): HHI = ${num(b.hhi, 2)} (1 = all in one sector).` : "",
          me ? `${esc(r.symbol)} is in it: <b>${pct(me.weight, 1)}</b> of the money, ${pct(me.risk_share, 0)} of the risk.` : `${esc(r.symbol)} is not in this portfolio (its expected gain didn't earn a place after risk and costs).`,
        ])}` : `<p class="small muted">The portfolio for this market loads with the market data; see the Invest page.</p>`}
      ${calc("rc", "who carries the risk in a two-asset mix?", [["w", "Weight in asset 1 (%)", 50, 5], ["s1", "Volatility 1 (%)", 30, 1], ["s2", "Volatility 2 (%)", 15, 1], ["rho", "Correlation", 0.3, 0.05]])}
      ${who("Ledoit & Wolf's shrinkage (2004) is standard in quant portfolio construction; risk contributions and risk budgets are how banks' asset-management arms and risk-parity funds such as Bridgewater's All Weather allocate risk; the HHI is the concentration index competition regulators use.")}
      ${mistakes(["Equal money is not equal risk: a 50/50 mix of a wild and a calm asset is mostly the wild one's risk (try the calculator).", "Trusting a raw correlation matrix of hundreds of stocks: it is mostly noise until shrunk."])}
      ${quiz("weights of 50%, 30% and 20%. What is the HHI and the effective number of holdings?", "0.25 + 0.09 + 0.04 = 0.38; 1 / 0.38 ≈ 2.6 holdings.")}`;
  } });
  CALCS.rc = (v) => {
    const w1 = v.w / 100, w2 = 1 - w1, s1 = v.s1 / 100, s2 = v.s2 / 100, cov = v.rho * s1 * s2;
    const var_ = w1 * w1 * s1 * s1 + w2 * w2 * s2 * s2 + 2 * w1 * w2 * cov, rc1 = w1 * (w1 * s1 * s1 + w2 * cov) / var_;
    return `Portfolio volatility <b>${pct(Math.sqrt(var_), 1)}</b>. Asset 1 holds ${pct(w1, 0)} of the money but carries <b>${pct(rc1, 0)}</b> of the risk; asset 2 carries ${pct(1 - rc1, 0)}.`;
  };

  L.push({ id: "costs", part: 4, eqs: [34, 63], title: "Trading costs: the hidden enemy of short-term trading", body(r) {
    const st = r.short_term || {}, d63 = D(r, 63), rt = V(r, 63), am = V(r, 34), h1 = (st.horizons || {})["1"], h21 = (st.horizons || {})["21"];
    return `${question("every trade costs money. How much, and when does it eat the profit?")}
      ${formula("Corwin-Schultz spread:  S = 2(e^α − 1) / (1 + e^α),  α from two days' highs and lows          round trip = spread + 2 × (fees + stamp duty where charged)          Amihud = average( |daily return| / money traded )",
        [["spread", "the gap between the price buyers pay and sellers get; estimated from daily highs and lows because free data has no quotes"], ["round trip", "the cost of buying and later selling"], ["stamp duty", "Hong Kong charges 0.1% on each side for most shares (ETFs and REITs are exempt)"]])}
      ${example(r)}
      ${isNum(rt) ? steps([
        `Estimated spread: <b>${pct(d63.spread, 3)}</b>; fees per side: ${pct(d63.fees_per_side, 3)}${st.stamp_duty === false ? " (no stamp duty)" : ""}.`,
        `Round trip = ${pct(d63.spread, 3)} + 2 × ${pct(d63.fees_per_side, 3)} = <b>${pct(rt, 3)}</b>. On ${money(10000, r.currency, 0)}: ${money(10000 * rt, r.currency)}.`,
        h1 && isNum(h1.expected_gross) ? `Tomorrow's expected gain before costs: ${pct(h1.expected_gross, 3)}. ${h1.expected_gross > 0 && isNum(h1.cost_to_expected_gain) ? `Costs eat <b>${pct(h1.cost_to_expected_gain, 0)}</b> of it.` : "Costs make the trade a loss on average."}` : "",
        h21 && isNum(h21.expected_gross) ? `Over a month the expected gain is ${pct(h21.expected_gross, 2)}, so the same cost matters ${h21.expected_gross > 0 ? num(h21.expected_gross / Math.max(h1 && h1.expected_gross > 0 ? h1.expected_gross : 1e-9, 1e-9), 0) + " times less" : "less"}. Trading less often is the simplest way to keep more of the return.` : "",
        isNum(am) ? `Amihud illiquidity (Eq 34): each ${r.currency} 1 million traded went with an average price move of ${pct(am, 4)}. ${am > 1e-4 ? "Thinly traded: large orders move the price." : "Deep market: normal orders don't move the price."}` : "",
      ]) : missing("The trading-cost estimate")}
      ${calc("cost", "what trading often costs a year", [["c", "Round-trip cost (%)", isNum(rt) ? +(rt * 100).toFixed(3) : 0.3, 0.01], ["n", "Round trips per year", 50, 5], ["g", "Expected return per year before costs (%)", 8, 1]])}
      ${who("every bank trading desk runs transaction-cost analysis (TCA); the Corwin-Schultz high-low estimator (2012) and Amihud's measure (2002) are standard in research when quotes aren't available; Hong Kong stamp duty is set by the HK government (0.1% per side since November 2023).")}
      ${mistakes(["Trading small amounts often: fixed fees and the spread eat the profit.", "Using market orders in thin stocks: a limit order caps the price you pay."])}
      ${quiz("round trip 0.3%, 50 round trips a year. How much return is lost to costs?", "50 × 0.3% = 15% a year: more than most stocks' expected return.")}`;
  } });
  CALCS.cost = (v) => {
    const y = v.c * v.n;
    return `Costs = ${v.c}% × ${v.n} = <b>${num(y, 2)}% a year</b>; ${y >= v.g ? "<span class=\"flag\">more than the expected return: trading this often loses money on average</span>" : `${num(v.g - y, 2)}% a year left of the ${v.g}% expected`}.`;
  };

  L.push({ id: "leverage", part: 4, eqs: [79, 80], title: "The maths of borrowing to invest (leverage)", body(r) {
    const st = r.short_term || {}, m21 = (st.horizons || {})["21"], m = st.maintenance_default || 0.25, mc = V(r, 79), d79 = D(r, 79), dec = V(r, 80), d80 = D(r, 80);
    return `${question("what really happens to my money when I borrow to invest?")}
      ${formula("return on your money = L × R − (L − 1) × borrowing rate          margin call when 1 + R ≤ (L − 1) / (L × (1 − m))          leveraged fund drag ≈ (L² − L)/2 × σ²",
        [["L", "leverage: position ÷ your own money (2 = half borrowed)"], ["R", "the investment's return"], ["m", "maintenance margin: the minimum share of the position that must be your own money"], ["σ²", "the index's variance per year"]])}
      ${example(r)}
      ${m21 ? steps([
        `At 2× with ${pct(m, 0)} maintenance, a margin call comes when the price falls ${pct(1 - 1 / (2 * (1 - m)), 1)}: (2 − 1) / (2 × (1 − ${num(m, 2)})) = ${num(1 / (2 * (1 - m)), 3)}. By then you have lost ${pct(1 - m / (1 - m), 0)} of your own money.`,
        isNum(mc) ? `Chance of that margin call within a month (Eq 79): the bell-curve barrier formula says ${pct(d79.closed_form_normal, 2)}; the simulation with this ${kind(r)}'s real fat-tailed shocks, watching each path's lowest point, says <b>${pct(mc, 2)}</b>.` : "",
        `This ${kind(r)} moves about ±${pct(m21.sigma, 1)} in a typical month. At 2× your money moves about ±${pct(2 * m21.sigma, 1)}.`,
        `Expected month at 2× = 2 × ${pct(m21.expected_net, 2, true)} − 1 × ${pct(0.08 * 21 / 252, 2)} interest = <b>${pct(2 * m21.expected_net - 0.08 * 21 / 252, 2, true)}</b>, while the risk doubles. That is why the Kelly check usually says borrowing doesn't pay.`,
        isNum(dec) ? `This is a ${num(d80.leverage, 0)}× daily fund (Eq 80): with ${pct(d80.volatility_1y, 0)} volatility, daily resetting alone costs about <b>${pct(dec, 0)}</b> a year (${pct(d80.per_month, 1)} a month) if the index ends flat. Hold such funds for days, not months.` : "",
      ]) : missing("The short-term simulation")}
      ${calc("lev", "leverage", [["L", "Leverage", 2, 0.5], ["m", "Maintenance margin (%)", Math.round(m * 100), 5], ["R", "Price change (%)", -10, 5], ["b", "Interest rate (% a year)", 8, 0.5]])}
      ${who("brokers' margin systems and bank structuring desks use this barrier maths; the leveraged-fund decay formula comes from Cheng & Madhavan (2009), written at Barclays Global Investors (now part of BlackRock).")}
      ${mistakes(["Thinking 2× leverage means 2× the average return: the interest and the bigger swings eat into it.", "Holding leveraged ETFs for months: daily resetting decays them."])}
      ${quiz("3× leverage, maintenance margin 25%. What fall triggers a margin call?", "(3 − 1) / (3 × 0.75) = 0.889, so a fall of 11.1%.")}`;
  } });
  CALCS.lev = (v) => {
    const own = v.L * v.R / 100 - (v.L - 1) * v.b / 100 / 12, call = v.L > 1 ? (v.L - 1) / (v.L * (1 - v.m / 100)) - 1 : null;
    return `A ${v.R}% move with ${v.L}× leverage over a month changes your own money by <b>${pct(own, 1, true)}</b>. ${call !== null ? `A margin call comes at a fall of <b>${pct(-call, 1)}</b>; all your money is gone at a fall of ${pct(1 / v.L, 0)}.` : "No borrowing, no margin call."}`;
  };

  // ============================== Part 6: testing
  L.push({ id: "testing", part: 5, eqs: [57, 78, 33], title: "How do we know a model works? Honest testing", body(r, ctx) {
    const rc = ((r.short_term || {}).range_check || {})["1"], mk = ctx.mk || {}, ra = (mk.range_accuracy || {})[r.is_etf ? "etfs" : "stocks"] || {}, ra1 = ra["1"];
    return `${question("a model can look brilliant on the past it was built from. How do we know it works on the future?")}
      ${formula("walk forward: fit on data up to year Y, forecast year Y + 1, move on a year, repeat          Kupiec:  LR = −2 ln[(1−p)^(n−x)·pˣ] + 2 ln[(1−x/n)^(n−x)·(x/n)ˣ]  ~ χ²(1)",
        [["in-sample", "the data used to build the model (it always looks good there)"], ["out-of-sample", "data the model never saw: the only honest test"], ["n, x, p", "number of days tested, number of misses, promised miss rate"]])}
      ${example(r)}
      ${rc && rc.ok ? steps([
        `The volatility models were fitted on older prices, then drew "8 in 10" ranges for ${rc.n} days they had never seen.`,
        `The real move landed inside on <b>${pct(rc.inside_rate, 0)}</b> of those days (the promise: 80%).`,
        isNum(rc.breach_05_rate) ? `It fell past the 1-in-20 loss level on <b>${pct(rc.breach_05_rate, 1)}</b> of days (the promise: 5%).` : "",
        ra1 ? `Across all ${num(ra1.n_securities, 0)} ${r.is_etf ? "funds" : "stocks"} in this market: inside on ${pct(ra1.inside_rate, 1)} of ${num(ra1.n, 0)} days, beyond the 1-in-20 loss on ${pct(ra1.breach_05_rate, 1)}, beyond the 1-in-100 loss on ${pct(ra1.breach_01_rate, 2)}.` : "",
        `Regulators check banks' risk models with the same counting test: the Basel "traffic light" (Kupiec, Eq 57) counts misses of the 99% VaR over 250 days: 0–4 green, 5–9 yellow, 10 or more red (more capital).`,
      ]) : missing("The out-of-sample range test")}
      <p class="small"><b>Survivorship bias, the trap in every free backtest:</b> the 1-year stock-ranking test follows today's companies back in time. Companies that shrank, were taken over or went bust are missing, so the survivors look like a list of winners and any test on them looks too good. Professional funds avoid it with paid point-in-time databases (for example CRSP, which keeps delisted shares). Here, company size and trading volume (the signals it distorts most) are switched off, and every other signal may only be used in the direction published research found. The 1-year test results should still be read as an upper bound.</p>
      <p class="small">For direction (will it rise or fall?), the short-term models are right only about 50–54% of the time, so they get little weight. The Track record page shows every test for the whole market.</p>
      ${calc("kupiec", "the Basel traffic-light test", [["n", "Days tested", 250, 10], ["x", "Days the loss beat VaR", 6, 1], ["p", "Promised miss rate (%)", 1, 0.5]])}
      ${who("the Basel traffic-light test (1996, built on Kupiec 1995) checks banks' VaR models; walk-forward testing is standard at quant funds; CRSP's survivor-free data is the academic and industry standard.")}
      ${mistakes(["Believing a backtest that was tuned on the same data.", "Testing a strategy only on companies that exist today.", "Trusting any website (this one included) that shows no out-of-sample test."])}
      ${quiz("a 99% VaR model is tested on 250 days and the loss is worse than VaR on 11 days. Which traffic-light zone?", "Red (10 or more misses): the model badly underestimates risk.")}`;
  } });
  CALCS.kupiec = (v) => {
    const n = Math.max(Math.round(v.n), 1), x = Math.min(Math.max(Math.round(v.x), 0), n), p = Math.min(Math.max(v.p / 100, 1e-6), 0.5);
    const ll0 = (n - x) * Math.log(1 - p) + x * Math.log(p), ph = x / n;
    const ll1 = (x > 0 ? x * Math.log(ph) : 0) + (n - x > 0 ? (n - x) * Math.log(1 - ph) : 0);
    const lr = Math.max(-2 * (ll0 - ll1), 0), pv = 2 * (1 - Phi(Math.sqrt(lr)));
    const zone = n === 250 && Math.abs(p - 0.01) < 1e-9 ? (x <= 4 ? "🟢 green" : x <= 9 ? "🟡 yellow" : "🔴 red") : null;
    return `Expected misses ${num(n * p, 1)}, actual ${x}. LR = <b>${num(lr, 2)}</b>, p-value <b>${num(pv, 3)}</b>: ${pv < 0.05 ? "the model fails (misses are not consistent with its promise)" : "consistent with its promise"}.${zone ? ` Basel zone: <b>${zone}</b>.` : ""}`;
  };

  L.push({ id: "performance", part: 5, eqs: [30, 59, 58, 60], title: "Skill or luck? Sharpe ratios, the deflated Sharpe ratio and other scorecards", body(r, ctx) {
    const sh = V(r, 30), d30 = D(r, 30), ev = ((ctx.mk || {}).evaluation || {}), ls = ev.long_short || {}, ds = ls.deflated_sharpe || {}, pb = ev.pinball || {}, ic = ev.ic || {};
    return `${question("returns look good. Was it skill, or luck that will vanish?")}
      ${formula("Sharpe = (R − r_f) / σ          Sortino = (R − r_f) / σ_down          DSR = Φ[ (SR − SR₀)·√(T − 1) / √(1 − γ₃·SR + (γ₄ − 1)/4·SR²) ]          pinball loss = τ·(y − q) if y ≥ q, else (1 − τ)·(q − y)",
        [["σ_down", "volatility of the losing periods only"], ["SR₀", "the best Sharpe ratio you'd expect from luck alone after trying N strategies"], ["T", "number of periods"], ["γ₃, γ₄", "skewness and kurtosis of the returns (fat tails make a Sharpe ratio less certain)"], ["q, τ", "a forecast quantile (e.g. the 10% line) and its level"]])}
      ${example(r)}
      ${steps([
        isNum(sh) ? `Over the last 3 years (monthly returns, Eq 30): Sharpe <b>${num(sh, 2)}</b>, Sortino ${num(d30.sortino, 2)}, worst fall from a peak ${pct(d30.max_drawdown_3y, 0)}. Above 1 is very good for a single stock over 3 years, but 3 years is short.` : "",
        isNum(ls.sharpe_annual) && (ic.n || 0) >= 24 ? `The stock-ranking model's top-minus-bottom portfolio in the ${esc(r.market)} market: Sharpe ${num(ls.sharpe_annual, 2)} over ${ls.months} months. After allowing for the ${ds.n_trials} model variants tried, fat tails and the test length, the deflated Sharpe ratio (Eq 59) gives a <b>${pct(ds.dsr, 0)}</b> probability that the true Sharpe is above zero. (Survivorship bias still flatters it: ${lref("testing")}.)` : "",
        isNum(pb["0.1"]) ? `The 1-year ranges are scored with the pinball loss (Eq 58): ${Object.entries(pb).map(([k, x]) => `${pct(+k, 0)} line ${num(x, 3)}`).join(", ")}. Lower is better; it rewards ranges that are both honest and narrow.` : "",
        isNum(ic.t_nw) ? `Returns over overlapping 12-month windows are not independent, so t-statistics use Newey-West standard errors (Eq 60), which are wider and more honest: IC t = ${num(ic.t_nw, 1)}.` : "",
      ])}
      ${calc("dsr", "the deflated Sharpe ratio", [["sr", "Sharpe ratio (yearly)", 1, 0.1], ["y", "Years of monthly returns", 3, 1], ["n", "Strategies tried", 20, 1]])}
      ${who("every fund is judged on its Sharpe ratio (Sharpe 1966, Nobel Prize 1990); the deflated Sharpe ratio (Bailey & López de Prado 2014) guards against backtest overfitting at quant funds; pinball loss scores forecast ranges in forecasting competitions (M4, M5); Newey-West standard errors (1987) are standard in finance research.")}
      ${mistakes(["Comparing a strategy's Sharpe ratio without asking how many strategies were tried.", "Judging skill on 2–3 years of returns."])}
      ${quiz("a fund tried 50 strategies and shows the best one, with a Sharpe of 1 over 3 years. Impressive?", "Not really: the best of 50 random strategies often looks that good by luck. Try it in the calculator.")}`;
  } });
  CALCS.dsr = (v) => {
    const T = Math.max(Math.round(v.y * 12), 2), sr = v.sr / Math.sqrt(12), N = Math.max(Math.round(v.n), 1), g = 0.5772156649;
    const sr0 = N > 1 ? Math.sqrt(1 / T) * ((1 - g) * PhiInv(1 - 1 / N) + g * PhiInv(1 - 1 / (N * Math.E))) : 0;
    const z = (sr - sr0) * Math.sqrt(T - 1) / Math.sqrt(1 + 0.5 * sr * sr);
    return `Luck alone would produce a best monthly Sharpe of about ${num(sr0, 3)} (${num(sr0 * Math.sqrt(12), 2)} a year). Probability the true Sharpe is above zero: <b>${pct(Phi(z), 0)}</b>${Phi(z) < 0.95 ? " (below 95%: not convincing)" : ""}.`;
  };

  // ============================== Part 7: putting it together
  L.push({ id: "workflow", part: 6, eqs: [], title: "Put it all together: analyse it like an investment-bank analyst, in 8 steps", body(r, ctx) {
    const c = r.currency, fc = r.forecast || {}, sc = r.scorecard || {}, st = r.short_term || {}, fv = r.fair_value || {}, fin = r.financials || {};
    const S = r.stress || [], worst = S.length ? S.reduce((a, b) => (b.this < a.this ? b : a)) : null, ex = ((sc.sizing || {}).example_100k_balanced) || {};
    const flags = [];
    if (!r.is_etf) {
      if (isNum(V(r, 11))) flags.push(`${V(r, 11) >= 7 ? "✅" : V(r, 11) <= 3 ? "⚠️" : "➖"} Piotroski ${V(r, 11)}/9`);
      if (EQ(r, 12).status === "used") flags.push(`${(D(r, 12).zone || "") === "safe" ? "✅" : (D(r, 12).zone || "") === "distress" ? "⚠️" : "➖"} Altman Z ${num(V(r, 12), 2)} (${esc(D(r, 12).zone || "")})`);
      if (isNum(V(r, 83))) flags.push(`${V(r, 83) > 3 ? "✅" : V(r, 83) < 1.5 ? "⚠️" : "➖"} distance to default ${num(V(r, 83), 1)}`);
      if (isNum(V(r, 13))) flags.push(`${V(r, 13) > -1.78 ? "⚠️ Beneish flag" : "✅ no Beneish flag"} (M = ${num(V(r, 13), 2)})`);
      if (isNum(V(r, 42))) flags.push(`${V(r, 42) > 0.05 ? "⚠️" : "✅"} accruals ${pct(V(r, 42), 1)}`);
    }
    const yrs = (fin.years || []).filter((y) => isNum(y.revenue));
    const ly = yrs[yrs.length - 1];
    return `<p>Professional analysts don't jump to a conclusion. They work through the same steps every time, write each answer down, and only then decide. Here are those steps, done for <b>${esc(r.name)}</b> with this site's numbers. Each step links to the lesson that explains it.</p>
      <h3>Step 1. Check the data and understand the business</h3>
      ${steps([
        `Price ${money(r.price, c)} on ${esc(r.price_date)}${r.market_cap ? `; market value ${big(r.market_cap, c)}` : ""}; sector: ${esc(r.sector || "–")}.`,
        ly ? `Latest full year (${esc(String(ly.year).slice(0, 4))}): revenue ${big(ly.revenue * (fin.fx_to_trading || 1), c)}, profit margin ${pct(ly.net_margin, 1)}, return on equity ${pct(ly.roe, 1)}${isNum(fin.revenue_cagr) ? `; revenue growth ${pct(fin.revenue_cagr, 1, true)} a year over the period shown` : ""}.` : (r.is_etf ? "A fund: no company accounts; it is analysed from prices, risk and costs." : "Company accounts are incomplete for this security."),
        (r.errors || []).length ? `Data notes: ${esc((r.errors || []).slice(0, 2).join("; "))}.` : "No data problems were found.",
      ])}
      <h3>Step 2. Value it several ways and draw a "football field" (${lref("dcf", "DCF")}, ${lref("comps", "comps")}, ${lref("othervalue", "other models")})</h3>
      <p class="small">Investment banks never trust one valuation. They show each method as a range (from changing its key assumptions) on one chart, with today's price as a line. Where most bars sit relative to the line tells the story.</p>
      <div class="ff" data-ff="1"></div>
      ${fv.value ? `<p class="small">The site blends the methods it trusts for this company into a fair value of <b>${money(fv.value, c)}</b>, ${pct(fv.value / r.price - 1, 0, true)} against today's price${isNum(fv.upside_vs_market) ? ` (${pct(fv.upside_vs_market, 0, true)} after allowing for the gap most stocks in this market show)` : ""}.</p>` : ""}
      <h3>Step 3. Check health and the quality of the accounts (${lref("health", "health")}, ${lref("quality", "red flags")})</h3>
      ${flags.length ? `<p class="small">${flags.join(" · ")}</p>` : `<p class="small muted">${r.is_etf ? "Not applicable to a fund." : "Not enough accounting data."}</p>`}
      <h3>Step 4. Measure the risk (${lref("volatility", "volatility")}, ${lref("var", "VaR")}, ${lref("stress", "stress tests")})</h3>
      ${steps([
        `Volatility ${pct((fc.volatility || {}).sigma_1y, 0)} a year; a typical day ±${pct((((st.horizons || {})["1"]) || {}).sigma, 2)}.`,
        isNum((st.frtb || {}).es975_10d) ? `Basel 10-day Expected Shortfall (97.5%): ${pct(st.frtb.es975_10d, 1)}.` : "",
        worst ? `Worst past crisis: ${esc(worst.scenario)}, <b>${pct(worst.this, 0)}</b>${worst.kind === "actual" ? "" : " (estimated)"}.` : "",
        isNum(fc.es_99) ? `A 1-in-100 bad year averages ${pct(-fc.es_99, 0)}.` : "",
      ])}
      <h3>Step 5. Estimate the expected return (${lref("capm", "CAPM")}, ${lref("ml", "ranking model")}, ${lref("bl", "Black-Litterman")}, ${lref("montecarlo", "Monte Carlo")})</h3>
      ${steps([
        `Required return (CAPM prior): ${pct(fc.prior_expected_return, 1)}; after blending the tested opinions: expected total return <b>${pct(fc.expected_total_return, 1, true)}</b>.`,
        `Chance the price is higher in a year: ${pct(fc.prob_price_up, 0)}; chance of beating cash: ${pct(fc.prob_beat_cash, 0)}; 8 in 10 outcomes between ${money((fc.price_quantiles || {})["0.1"], c)} and ${money((fc.price_quantiles || {})["0.9"], c)}.`,
      ])}
      <h3>Step 6. Compare with the alternatives</h3>
      <p class="small">Score <b>${num(sc.score, 0)}/100</b>, rated <b>${esc(sc.rating || "–")}</b> (confidence ${esc(sc.confidence || "–")}). The score adds up fixed points for value, quality, risk, momentum and the forecast, the same rules for every ${kind(r)}, so they can be ranked against each other.</p>
      <h3>Step 7. Decide the size (${lref("kelly", "Kelly")}, ${lref("diversify", "diversification")}, ${lref("portfolio", "portfolio")})</h3>
      ${isNum(ex.weight_target) ? `<p class="small">For a ${money(100000, c, 0)} balanced portfolio: full Kelly says ${pct(ex.full_kelly, 0)}; the binding limit is the <b>${esc(String(ex.binding_constraint || "").replace(/_/g, " "))}</b>, giving <b>${pct(ex.weight_target, 1)}</b> (${money(ex.amount, c, 0)}, ${num(ex.shares, 0)} shares${r.board_lot && r.board_lot > 1 ? `, in board lots of ${r.board_lot}` : ""}).</p>` : `<p class="small">${(sc.sizing || {}).allowed === false ? "The rating says not to buy, so the size is zero." : "Sizing inputs are not available."}</p>`}
      <h3>Step 8. Plan the trade and the exit (${lref("costs", "costs")}, ${lref("leverage", "leverage")})</h3>
      ${steps([
        `Cost of buying and selling: about ${pct(st.round_trip_cost, 2)}. Use a limit order, and don't trade so often that costs eat the return.`,
        st.next_results_date ? `Next results expected around ${esc(st.next_results_date)}: prices move more than usual then. Decide in advance whether to hold through it.` : "",
        `Write down what would change your mind: the price rising well above the fair-value range, the health checks turning red, or the market switching to its stressed mood (${lref("regimes", "regimes")}). Review after every results announcement.`,
        `Borrowing? Check the margin-call chance first (${lref("leverage", "leverage")}); for most investors, no leverage is the right answer.`,
      ])}
      <p class="small muted">This is how the numbers are made and how professionals use them. It is education, not personal advice: only you know your goals, time frame and how much loss you can bear.</p>`;
  } });

  // ------------------------------------------------------------------ football field chart
  // One row per valuation method: a range bar (key assumption changed both ways) with a dot at the base value,
  // and today's price as a vertical line. Ranges come from re-running each model with different inputs.
  function footballRows(r) {
    const rows = [], s = r.dcf_steps, d10 = D(r, 10), d8 = D(r, 8), d7 = D(r, 7), fc = r.forecast || {}, q = fc.price_quantiles || {};
    if (s) {
      const lo = dcfValue(s, s.wacc + 0.01, s.growth_terminal - 0.005), hi = dcfValue(s, s.wacc - 0.01, s.growth_terminal + 0.005);
      if (isNum(lo) && isNum(hi)) rows.push({ name: "Discounted cash flow", note: "WACC ±1 point, long-run growth ±0.5 point", lo: Math.min(lo, hi), base: s.per_share, hi: Math.max(lo, hi) });
    }
    const cv = ["pe", "ev_ebitda", "pb"].map((k) => d10[k]).filter((x) => isNum(x) && x > 0);
    if (cv.length && isNum(V(r, 10))) rows.push({ name: "Comparable companies", note: "lowest and highest of the peer multiples", lo: Math.min(...cv), base: V(r, 10), hi: Math.max(...cv) });
    if (isNum(V(r, 8)) && isNum(d8.book_per_share)) {
      const lo = riValue(d8, d8.cost_equity + 0.01), hi = riValue(d8, d8.cost_equity - 0.01);
      if (isNum(lo) && isNum(hi)) rows.push({ name: "Residual income", note: "required return ±1 point", lo: Math.min(lo, hi), base: V(r, 8), hi: Math.max(lo, hi) });
    }
    if (isNum(V(r, 7)) && isNum(d7.dividend_per_share)) {
      const g = d7.growth, d1 = d7.dividend_per_share * (1 + g), f = (re) => (re - g > 0.01 ? d1 / (re - g) : null);
      const lo = f(d7.cost_equity + 0.01), hi = f(d7.cost_equity - 0.01);
      if (isNum(lo) && isNum(hi)) rows.push({ name: "Dividend discount", note: "required return ±1 point", lo, base: V(r, 7), hi });
    }
    if (isNum(q["0.1"]) && isNum(q["0.9"])) rows.push({ name: "Price in 1 year (simulated)", note: "8 in 10 outcomes; the dot is the median", lo: q["0.1"], base: q["0.5"], hi: q["0.9"] });
    return rows;
  }
  // from the business's value to the shareholders': minus net debt, then (holding companies) only the company's own share
  const ownShare = (s) => (isNum(s.parent_share) ? s.parent_share : 1);
  const bridge = (s, c) => ownShare(s) < 1
    ? `Minus net debt (debt − cash) ${big(s.net_debt, c)}, times the company's own share of the group, <b>${pct(ownShare(s), 0)}</b> (minority shareholders of its subsidiaries own the rest; measured as net profit ÷ profit after tax)`
    : `Minus net debt (debt − cash) ${big(s.net_debt, c)}`;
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
      el.innerHTML = `<p class="small muted">${r.is_etf ? "A fund is worth what its holdings are worth (its net asset value), so bankers don't draw a football field for it." : "Fewer than two valuation methods apply to this company, so there is no football field to draw."}</p>`;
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
      return `<g class="ff-row" tabindex="0" data-i="${i}" aria-label="${esc(x.name)}: ${fmt(x.lo)} to ${fmt(x.hi)}, base ${fmt(x.base)}">
        <rect x="0" y="${y - rowH / 2}" width="${W}" height="${rowH}" fill="transparent"></rect>
        ${narrow ? `<text x="${left}" y="${y - 14}" font-size="12" fill="var(--text-primary)">${esc(x.name)}</text>` : `<text x="${left - 10}" y="${y + 4}" text-anchor="end" font-size="13" fill="var(--text-primary)">${esc(x.name)}</text>`}
        <rect class="ff-bar" x="${x1}" y="${y - 8}" width="${x2 - x1}" height="16" rx="4" fill="var(--bar)"></rect>
        ${isNum(x.base) ? `<circle cx="${X(x.base)}" cy="${y}" r="5" fill="var(--median)" stroke="var(--surface-1)" stroke-width="2"></circle>` : ""}
        ${cut ? `<text x="${x.hi > hi ? W - right + 4 : left - 4}" y="${y + 4}" font-size="12" fill="var(--text-secondary)" text-anchor="${x.hi > hi ? "start" : "end"}">${x.hi > hi ? "›" : ""}</text>` : ""}
      </g>`;
    }).join("");
    const px = X(price);
    el.innerHTML = `<div class="chart-wrap"><svg viewBox="0 0 ${W} ${H}" width="${W}" height="${H}" style="max-width:100%;height:auto" role="img" aria-label="Valuation football field: value ranges by method against today's price">
        ${ticks.map((t) => `<line x1="${X(t)}" x2="${X(t)}" y1="${top - 6}" y2="${H - 30}" stroke="var(--border)" stroke-width="1"></line><text x="${X(t)}" y="${H - 12}" text-anchor="middle" font-size="12" fill="var(--text-secondary)" style="font-variant-numeric: tabular-nums">${fmt(t)}</text>`).join("")}
        ${bars}
        <line x1="${px}" x2="${px}" y1="${top - 10}" y2="${H - 30}" stroke="var(--text-primary)" stroke-width="2"></line>
        <text x="${px}" y="${top - 14}" text-anchor="middle" font-size="12" font-weight="600" fill="var(--text-primary)">Today ${esc(money(price, c))}</text>
      </svg><div class="tooltip"></div></div>
      <p class="small muted">Bars: each method's range; dots: its base value; line: today's price.${rows.some((x) => x.hi > hi || x.lo < lo) ? " › = the range goes beyond the chart (see the table)." : ""}</p>
      <details><summary class="small">Show as a table</summary><table class="small"><thead><tr><th>Method</th><th>Range from</th><th class="num">Low</th><th class="num">Base</th><th class="num">High</th><th class="num">Base vs price</th></tr></thead><tbody>
        ${rows.map((x) => `<tr><td>${esc(x.name)}</td><td class="small muted">${esc(x.note)}</td><td class="num">${money(x.lo, c)}</td><td class="num">${money(x.base, c)}</td><td class="num">${money(x.hi, c)}</td><td class="num">${pct(x.base / price - 1, 0, true)}</td></tr>`).join("")}
      </tbody></table></details>`;
    const svg = el.querySelector("svg"), tip = el.querySelector(".tooltip");
    const show = (g, ev) => {
      const x = rows[+g.dataset.i], box = el.querySelector(".chart-wrap").getBoundingClientRect(), gb = g.querySelector(".ff-bar").getBoundingClientRect();
      tip.textContent = "";
      const v = document.createElement("b"); v.textContent = `${money(x.lo, c)} – ${money(x.hi, c)}`;
      const n = document.createElement("div"); n.textContent = `${x.name}: base ${money(x.base, c)} (${pct(x.base / price - 1, 0, true)} vs today)`;
      const s2 = document.createElement("div"); s2.className = "muted"; s2.textContent = x.note;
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
  L.forEach((l) => l.eqs.forEach((n) => { if (!EQ_LESSON[n]) EQ_LESSON[n] = l.id; }));
  let index = null;
  const market = {}, port = {};
  async function getJSON(url) { try { const x = await fetch(url, { cache: "no-cache" }); return x.ok ? await x.json() : null; } catch (e) { return null; } }

  async function page(app, arg) {
    if (!index) index = (await getJSON("data/index.json")) || [];
    const parts = String(arg || "").split("/"), lessonId = parts[1] || null;
    const pick = parts[0] || (index.find((x) => x.s === "AAPL") || index[0] || {}).id;
    const r = await getJSON("data/stocks/" + String(pick).replace(":", "_") + ".json");
    if (!r) { app.innerHTML = `<div class="card"><p class="muted">Data not available yet.</p></div>`; return; }
    if (!(r.market in market)) {
      const [mk, pf] = await Promise.all([getJSON(`data/markets/${r.market}.json`), getJSON(`data/portfolios/${r.market}.json`)]);
      market[r.market] = mk; port[r.market] = pf;
    }
    const ctx = { mk: market[r.market], pf: port[r.market] };
    const open = lessonId && L.some((l) => l.id === lessonId) ? lessonId : L[0].id;
    const names = {};
    (window.EQUATIONS || []).forEach((e) => { names[e.n] = e.name; });
    app.innerHTML = `<div class="card plain"><h2>Learn the maths, step by step</h2>
        <p>${L.length} lessons explain every one of the site's ${(window.EQUATIONS || []).length || 86} equations. Each lesson asks one question, explains the formula symbol by symbol, works it through with the real numbers of the stock or fund you choose, gives you a calculator to try it, names the banks and funds that use it, and ends with a question to check yourself. Start with lesson 1; each builds on the earlier ones. The last lesson puts everything together the way an investment-bank analyst would.</p>
        <div class="controls"><label>Use the numbers of<input id="sch-q" list="sch-list" placeholder="type a code, e.g. AAPL, 0700, SPY" value="${esc(r.symbol)}"></label></div>
        <datalist id="sch-list">${index.slice(0, 2000).map((x) => `<option value="${esc(x.s)}">${esc(x.n)}</option>`).join("")}</datalist>
        <p class="small muted">Now using <b>${esc(r.name)}</b> (${esc(r.symbol)}, ${esc(r.market)}), price ${money(r.price, r.currency)} on ${esc(r.price_date)}. <a href="#/stock/${encodeURIComponent(r.id)}">Open its page</a>.</p>
        <details><summary class="small"><b>Contents</b></summary><ol class="small toc">${L.map((l) => `<li value="${L.indexOf(l) + 1}">${l.part !== (L[L.indexOf(l) - 1] || {}).part ? `<span class="muted">${esc(PARTS[l.part])}: </span>` : ""}${lref(l.id, esc(l.title))}</li>`).join("")}</ol></details>
        <details><summary class="small"><b>Find an equation</b> (all ${Object.keys(EQ_LESSON).length})</summary><p class="small eq-index">${Object.keys(EQ_LESSON).map(Number).sort((a, b) => a - b).map((n) => `<a href="#" class="lref" data-l="${EQ_LESSON[n]}" title="${esc(names[n] || "")}">${n}</a>`).join(" ")}</p></details></div>
      ${L.map((l, i) => `${l.part !== (L[i - 1] || {}).part ? `<h2 class="part-title">Part ${l.part + 1}. ${esc(PARTS[l.part])}</h2>` : ""}<div class="card lesson" id="lesson-${l.id}"><details ${l.id === open ? "open" : ""}><summary class="lesson-title">Lesson ${i + 1}. ${esc(l.title)}${l.eqs.length ? ` <span class="muted small">Eq ${l.eqs.join(", ")}</span>` : ""}</summary>${safeBody(l, r, ctx)}</details></div>`).join("")}
      <div class="card small muted">These lessons explain how the site's numbers are made. They are education, not personal advice.</div>`;
    const q = document.getElementById("sch-q");
    q.onchange = () => {
      const t = q.value.trim().toUpperCase().replace(/\.HK$/, "");
      const hit = index.find((x) => x.s.toUpperCase() === t || x.s.toUpperCase() === t.padStart(4, "0"));
      if (hit) location.hash = "#/maths/" + encodeURIComponent(hit.id);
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
    try { return l.body(r, ctx); } catch (e) { return `<p class="small flag">This lesson could not be filled with ${esc(r.symbol)}'s numbers (${esc(e.message)}). Pick another security above.</p>`; }
  }
  function goLesson(r, id, noHash) {
    const card = document.getElementById("lesson-" + id);
    if (!card) return;
    const d = card.querySelector("details");
    if (d) d.open = true;
    card.scrollIntoView({ behavior: noHash ? "auto" : "smooth", block: "start" });
    if (!noHash) history.replaceState(null, "", "#/maths/" + encodeURIComponent(r.id) + "/" + id);
  }

  function wire(app, r) {
    app.querySelectorAll(".calc").forEach((box) => {
      const id = box.dataset.calc, out = box.querySelector(".calc-out");
      const run = () => {
        const v = {};
        box.querySelectorAll("input").forEach((i) => { v[i.dataset.k] = parseFloat(i.value) || 0; });
        try {
          if (id === "dcfsens") out.innerHTML = dcfSens(r, v);
          else if (CALCS[id]) out.innerHTML = CALCS[id](v, box);
        } catch (e) { out.textContent = "Check the numbers entered."; }
      };
      box.querySelectorAll("input, textarea").forEach((i) => { i.oninput = run; });
      run();
    });
  }
  // DCF again with a different WACC / long-run growth (same cash flows and fade)
  function dcfSens(r, v) {
    const s = r.dcf_steps;
    if (!s) return "";
    const w = s.wacc + v.dw / 100, gT = s.growth_terminal + v.dg / 100, per = dcfValue(s, w, gT);
    if (!isNum(per)) return `<span class="flag">The discount rate must stay above long-run growth (the formula divides by WACC − g).</span>`;
    return `With WACC ${pct(w, 2)} and long-run growth ${pct(gT, 2)}: value per share <b>${money(per, r.currency)}</b> (${pct(per / s.per_share - 1, 0, true)} against the base case of ${money(s.per_share, r.currency)}).`;
  }

  window.SCHOOL = { page, Phi, lessonFor: (n) => EQ_LESSON[n] || null, lessonCount: () => L.length };
})();
