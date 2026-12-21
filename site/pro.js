/* Think like a pro: what professional investors and the financial media actually talk about (counted from the
   YouTube & news archive), what research says about relying on them, and the professionals' own checks applied to
   every stock with this site's numbers (the "How a pro would check it" card on each stock page). */
(function () {
  "use strict";
  const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const isNum = (x) => typeof x === "number" && isFinite(x);
  const pct = (x, d = 1, sign = false) => isNum(x) ? (sign && x > 0 ? "+" : "") + (x * 100).toFixed(d) + "%" : "–";
  const num = (x, d = 2) => isNum(x) ? x.toLocaleString(undefined, { minimumFractionDigits: d, maximumFractionDigits: d }) : "–";
  const money = (x, c, d = 2) => isNum(x) ? (c ? c + " " : "") + num(x, d) : "–";
  const MARK = { pass: ["✅", "passes"], fail: ["❌", "fails"], mid: ["➖", "in between"], na: ["", "insufficient data"], nu: ["", "not applicable"], info: ["ℹ️", "for information"] };
  // a missing figure is never a pass: it gets a neutral badge in words, and the check is left out of the count
  const mark = (m) => m === "na" ? `<span class="pill pill-na" title="The main figure for this check is missing, so it is not counted">Insufficient data</span>`
    : m === "nu" ? `<span class="pill pill-na" title="This formula does not fit this kind of company, so it is not counted">Not applicable</span>`
    : `<span title="${esc(MARK[m][1])}">${MARK[m][0]}</span>`;
  const LEASING = "leasing/financing";
  const growthOn = () => !!(window.SITE && window.SITE.growthOn());
  // published research, linked to the publisher's or an official page
  const REF = {
    womack: ["Womack (1996), Journal of Finance", "https://ideas.repec.org/a/bla/jfinan/v51y1996i1p137-67.html"],
    barber01: ["Barber, Lehavy, McNichols & Trueman (2001), Journal of Finance", "https://doi.org/10.1111/0022-1082.00336"],
    bbh: ["Bradshaw, Brown & Huang (2013), Review of Accounting Studies", "https://doi.org/10.1007/s11142-012-9216-5"],
    busse: ["Busse & Green (2002), Journal of Financial Economics", "https://doi.org/10.1016/S0304-405X(02)00148-4"],
    cramer: ["Engelberg, Sasseville & Williams (2012), Management Science", "https://doi.org/10.1287/mnsc.1100.1290"],
    jkkl: ["Jegadeesh, Kim, Krische & Lee (2004), Journal of Finance", "https://www.econbiz.de/Record/analyzing-the-analysts-when-do-recommendations-add-value/10005302976"],
    malm: ["Malmendier & Shanthikumar (2007), Journal of Financial Economics", "https://ideas.repec.org/a/eee/jfinec/v85y2007i2p457-489.html"],
    finfl: ["Kakhbod, Kazempour, Livdan & Schürhoff, “Finfluencers” (Swiss Finance Institute working paper)", "https://ideas.repec.org/p/chf/rpseri/rp2330.html"],
    sa: ["Chen, De, Hu & Hwang (2014), Review of Financial Studies", "https://doi.org/10.1093/rfs/hhu001"],
    spiva: ["S&P Dow Jones Indices, SPIVA U.S. Scorecard", "https://www.spglobal.com/spdji/en/spiva/article/spiva-us-year-end-2025/"],
    blo: ["Barber, Lee, Liu & Odean (2014), Journal of Financial Markets", "https://ideas.repec.org/a/eee/finmar/v18y2014icp1-24.html"],
    brazil: ["Chague, De-Losso & Giovannetti, “Day Trading for a Living?” (working paper)", "https://ideas.repec.org/p/fgv/eesptd/525.html"],
    glitter: ["Barber & Odean (2008), Review of Financial Studies", "https://doi.org/10.1093/rfs/hhm079"],
    bt: ["Bernard & Thomas (1989), Journal of Accounting Research", "https://ideas.repec.org/a/bla/joares/v27y1989ip1-36.html"],
    ff: ["Fama & French (1992), Journal of Finance", "https://doi.org/10.1111/j.1540-6261.1992.tb04398.x"],
    nm: ["Novy-Marx (2013), Journal of Financial Economics", "https://doi.org/10.1016/j.jfineco.2013.01.003"],
    jt: ["Jegadeesh & Titman (1993), Journal of Finance", "https://doi.org/10.1111/j.1540-6261.1993.tb04702.x"],
    chs: ["Campbell, Hilscher & Szilagyi (2008), Journal of Finance", "https://doi.org/10.1111/j.1540-6261.2008.01416.x"],
    pw: ["Pontiff & Woodgate (2008), Journal of Finance", "https://doi.org/10.1111/j.1540-6261.2008.01335.x"],
    pio: ["Piotroski (2000), Journal of Accounting Research", "https://doi.org/10.2307/2672906"],
    ben: ["Beneish (1999), Financial Analysts Journal", "https://doi.org/10.2469/faj.v55.n5.2296"],
  };
  const cite = (k) => REF[k] ? `<a href="${esc(REF[k][1])}" target="_blank" rel="noopener noreferrer">${esc(REF[k][0])}</a>` : "";

  // ------------------------------------------------------------------------------------------ the checks for one stock
  function checks(r, raw) {
    const fin = r.financials || {}, lc = fin.latest_change || {}, fv = r.fair_value || {};
    const det = ((((raw || r).fair_value || {}).details || {}).dcf) || {};          // the cautious method's DCF details
    const eq = r.equations || {}, sig = r.signals || {}, fc = r.forecast || {}, st = r.short_term || {};
    const yrs = (fin.years || []).filter((y) => isNum(y.revenue)).length;
    const out = [];
    // 1. growth
    {
      const g = lc.rev_growth, cagr = fin.revenue_cagr;
      const rpt = lc.period_end ? `${esc(lc.type || "latest")} report to ${esc(lc.period_end)}` : "latest report";
      const ctx = isNum(cagr) && yrs >= 3 ? `${pct(cagr, 0, true)} a year over the last ${yrs - 1} years` : "";
      out.push({ q: "Is the business growing?", m: !isNum(g) ? "na" : g >= 0.05 ? "pass" : g < 0 ? "fail" : "mid",
        v: isNum(g) ? `Sales ${pct(g, 1, true)} vs a year earlier (${rpt})${ctx ? `; ${ctx}` : ""}`
          : `No year-on-year sales figure for the ${rpt}${ctx ? `. For reference only: ${ctx}` : ""}`,
        why: "Analysts' models start with a sales forecast: future profits, and so value, come from growth. ✅ at 5% a year or more, ❌ when sales are shrinking." });
    }
    // 2. profits follow
    {
      const eg = lc.earn_growth, mc = lc.margin_change;
      out.push({ q: "Are profits growing with it?", m: !isNum(eg) ? "na" : eg > 0 && !(mc < 0) ? "pass" : eg < 0 && mc < 0 ? "fail" : "mid",
        v: isNum(eg) ? `Profit for shareholders ${pct(eg, 1, true)} vs a year earlier (${esc(lc.type || "latest")} report${lc.period_end ? " to " + esc(lc.period_end) : ""})${isNum(mc) ? `; profit margin ${mc >= 0 ? "up " : "down "}${(Math.abs(mc) * 100).toFixed(1)} percentage points` : ""}`
          : `No year-on-year profit figure for the ${lc.period_end ? `${esc(lc.type || "latest")} report to ${esc(lc.period_end)}` : "latest report"}`,
        why: `Growth only helps if profit follows; shrinking margins often come before disappointments. More profitable companies have earned higher returns (${cite("nm")}).` });
    }
    // 3. return on capital vs its cost
    {
      const roic = det.roic, w = (r.dcf_steps || {}).wacc;
      out.push({ q: "Does it earn more than its capital costs?", m: r.financial ? "nu" : !(isNum(roic) && isNum(w)) ? "na" : roic >= w + 0.02 ? "pass" : roic < w ? "fail" : "mid",
        v: r.financial ? "Not used for banks and insurers (their capital is their raw material)" : isNum(roic) && isNum(w) ? `Return on invested capital ${pct(roic, 0)} vs cost of capital ${pct(w, 1)}`
          : det.model === "value driver" ? "Not meaningful here: the capital on its balance sheet is zero or negative (for example after large buybacks)"
          : (r.dcf_steps || {}).model ? "Not available (no operating profit on file)" : "Appears after the next nightly update",
        why: "The core test of Buffett and of McKinsey's valuation handbook: a company creates value only when it earns more on its capital than that capital costs. ✅ when at least 2 points above." });
    }
    // 4. what the price assumes (reverse DCF), judged against the typical stock like the value itself
    {
      const gd = (((r.fair_value || {}).details || {}).dcf) || {};
      const useG = growthOn() && gd.years_held === 5 && isNum(gd.implied_growth);    // the growth method's own reverse DCF
      const src = useG ? gd : det;
      const ig = src.implied_growth, b = src.implied_growth_bound, med = src.implied_excess_market_median;
      const ref = isNum(fin.revenue_cagr) ? fin.revenue_cagr : lc.rev_growth;
      const held = useG ? "a year for 5 years, then slows" : "next year, slowing each year";
      const pts = (x) => `${Math.abs(x * 100).toFixed(0)} point${Math.abs(x * 100).toFixed(0) === "1" ? "" : "s"}`;
      const dm = (r.dcf_steps || {}).model;
      let m = "na", v = r.financial ? "Not used for banks and insurers"
        : det.model === "value driver" ? "Can't be worked out for this company (for example, it holds more net cash than its market value)"
        : dm === "fcff" ? "Not worked out for this company: no operating profit on file, so the simpler cash-flow model is used"
        : dm ? "Not available" : "Appears after the next nightly update";
      if (isNum(ig)) {
        const gap = isNum(ref) ? ig - ref : NaN, rel = isNum(gap) && isNum(med) ? gap - med : gap;
        m = b === "below" ? "pass" : b === "above" ? "fail" : !isNum(rel) ? "info" : rel < -0.02 ? "pass" : rel > 0.05 ? "fail" : "mid";
        v = b === "below" ? "Even operating profit halving every year would be worth more than today's price"
          : b === "above" ? "No growth rate the model allows (up to 150% a year) justifies today's price"
          : `Today's price assumes operating profit grows about <b>${pct(ig, 0)}</b> ${held} to ${pct(src.growth_terminal, 0)} by year 10${isNum(ref) ? `; recent sales growth ${pct(ref, 0)} a year` : ""}.`
            + (isNum(gap) && isNum(med) ? ` For the typical stock the price assumes ${pts(med)} ${med >= 0 ? "more" : "less"} than its recent growth (today's interest rates make most prices look demanding); this one is ${pts(rel)} ${rel >= 0 ? "more" : "less"} demanding than that.` : "");
      }
      out.push({ q: "What growth does the price already assume?", m: r.financial ? "nu" : m, v,
        why: "Pros ask “what's priced in?” before “is it a good company?” (Rappaport &amp; Mauboussin, <i>Expectations Investing</i>, 2001): the same valuation model is run backwards from the price. A great company is a poor buy if the price already assumes more than it can deliver. ✅ when the price asks for at least 2 points less extra growth than the typical stock's price does, ❌ when it asks for 5 points more." });
    }
    // 5. cheap or dear (relative to the market, as the score does)
    {
      const uv = fv.upside_vs_market;
      // a value more than 3 times the price is not a bargain signal: the formulas are probably missing what the
      // market sees (for a bank, doubts about its loans and so its book value), so it is never counted as a pass
      const wild = isNum(fv.upside) && fv.upside > 2;
      out.push({ q: "Is it cheap or expensive?", m: !isNum(uv) ? "na" : wild ? "mid" : uv > 0.10 ? "pass" : uv < -0.10 ? "fail" : "mid",
        wild,
        v: isNum(fv.value) ? `Fair value ${r.currency ? r.currency + " " : ""}${window.METRICS ? window.METRICS.price(r, fv.value) : num(fv.value)} (${pct(fv.upside, 0, true)} vs the price; the typical stock is ${pct(Math.expm1(fv.market_median_gap), 0, true)} by the same formulas, so ${pct(uv, 0, true)} relative)${wild ? `. <b>Not counted as cheap:</b> a value more than 3 times the price usually means the formulas miss something the market sees${r.financial ? " (for a bank, doubts about its loans, so its book value)" : ""}` : ""}` : "No fair value (not enough figures)",
        why: `Buying below what the business is worth leaves a margin of safety (Graham). Cheap stocks have beaten expensive ones over long periods (${cite("ff")}), though not every year. Compared with the typical stock, because today's interest rates make every share look dear by the formulas.` });
    }
    // 6. balance sheet
    {
      const lease = r.business_model === LEASING;
      // the Altman Z-score was built on manufacturers: never for banks, insurers or leasing businesses
      const az = lease ? undefined : (((eq["12"] || {}).detail) || {}).zone, dd = eq["83"] || {}, pd = ((dd.detail || {}).default_probability_1y);
      const noDebt = dd.status === "not applicable" && /no debt/i.test(dd.note || "");
      const ddOk = isNum(dd.value) && dd.status === "used";
      const m = r.financial ? "nu" : az === "distress" || (isNum(pd) && pd > 0.01) ? "fail" : az === "safe" || noDebt || (ddOk && dd.value >= 3) ? (az === "grey" ? "mid" : "pass") : az === "grey" || ddOk ? "mid" : "na";
      out.push({ q: "Could it survive a bad year?", m,
        v: r.financial ? "Bank and insurer balance sheets need regulatory capital data (not used)" : `${lease ? "Altman Z: not used (a leasing/financing business; the formula is built for manufacturers)" : `Altman Z: ${esc(az || "–")} zone`}; ${noDebt ? "almost no debt" : ddOk ? `distance to default ${num(dd.value, 1)} (chance of default within a year ${pct(pd, 2)})` : "distance to default –"}`,
        why: `Debt turns a setback into a disaster. The Altman Z-score (1968) and the Merton model (1974, used by Moody's KMV) measure how far a company is from trouble; distressed stocks have done badly (${cite("chs")}).` });
    }
    // 7. accounts
    {
      const f = (eq["11"] || {}).value, bNA = (eq["13"] || {}).status === "not applicable" || r.business_model === LEASING || r.financial;
      const flag = bNA ? null : (((eq["13"] || {}).detail) || {}).flagged;
      out.push({ q: "Do the accounts look trustworthy?", m: !isNum(f) && flag == null ? "na" : flag === 1 || (isNum(f) && f <= 3) ? "fail" : isNum(f) && f >= 6 && flag !== 1 ? "pass" : "mid",
        v: `Piotroski F-score ${isNum(f) ? num(f, 0) + " of 9" : "–"}; Beneish M-score ${bNA ? "not used (built for manufacturers and retailers)" : flag === 1 ? "<b>flags possible earnings manipulation</b>" : flag === 0 ? "no flag" : "–"}`,
        why: `Forensic checks: profits pushed up by accounting choices tend to disappoint later (${cite("ben")}); the F-score's 9 tests separate improving from weakening companies (${cite("pio")}).` });
    }
    // 8. shareholders
    {
      const iss = lc.net_issuance, dy = fc.dividend_yield;
      out.push({ q: "Is it shrinking or diluting your share?", m: !isNum(iss) ? "na" : iss <= 0 ? "pass" : iss > 0.03 ? "fail" : "mid",
        v: `${isNum(iss) ? `Shares in issue ${iss <= 0 ? "down" : "up"} ${pct(Math.abs(Math.expm1(iss)), 1)} in a year` : "Share count –"}; dividend yield ${pct(dy, 1)}`,
        why: `Companies that issue many new shares have tended to do worse, those buying back shares better (${cite("pw")}). ✅ when the share count is not rising, ❌ when it rises more than 3% a year.` });
    }
    // 9. trend
    {
      const v200 = sig.vs_ma200, mom = sig.momentum_12_1;
      const m = isNum(v200) && isNum(mom) ? (v200 > 0 && mom > 0 ? "pass" : v200 < 0 && mom < 0 ? "fail" : "mid") : isNum(mom) ? (mom > 0 ? "pass" : "fail") : "na";
      out.push({ q: "Is the trend on its side?", m,
        v: `${isNum(v200) ? `Price ${pct(v200, 0, true)} vs its 200-day average${isNum(sig.vs_ma50) ? `, ${pct(sig.vs_ma50, 0, true)} vs its 50-day` : ""}` : "Moving averages appear after the next nightly update"}; ${pct(mom, 0, true)} over the last year (skipping the latest month)${isNum(sig.vs_high_52w) ? `; ${pct(sig.vs_high_52w, 0, true)} from its 52-week high` : ""}`,
        why: `Traders don't fight the trend: stocks that rose over the past year tended to keep rising for some months (${cite("jt")}), and many professionals use the 200-day average as a simple trend filter.` });
    }
    // 10. next big event (information)
    {
      const d = st.next_results_date, n = st.results_in_trading_days;
      out.push({ q: "When is the next big event?", m: "info",
        v: d ? `Results expected around ${esc(d)}${isNum(n) ? ` (in about ${n} trading days)` : ""}; results days move it about ${isNum(st.results_day_variance_ratio) ? num(st.results_day_variance_ratio, 1) + "×" : "–"} as much as a normal day` : "No results date on file",
        why: `Results days move prices most, and prices keep drifting after big surprises (${cite("bt")}). Pros size positions around them instead of being surprised.` });
    }
    // 11. risk (information)
    {
      const v = fc.var_95, dd = fc.max_drawdown_median;
      out.push({ q: "How much could you lose?", m: "info",
        v: `1-in-20 loss over a year: ${pct(v, 0)}; typical worst drop along the way: ${pct(dd, 0)}; risk level <b>${!isNum(v) ? "–" : v < 0.30 ? "low" : v > 0.55 ? "high" : "medium"}</b>`,
        why: "Professionals decide how much to buy from how much they could lose, not from how much they hope to make (risk budgets). The “How much to buy?” box below turns this into a position size." });
    }
    return out;
  }

  // how many checks could be answered, and how they came out (missing figures are not counted at all)
  function tally(cs) {
    const by = (m) => cs.filter((x) => x.m === m).length;
    const t = { passed: by("pass"), failed: by("fail"), mid: by("mid"), na: by("na"), nu: by("nu") };
    t.available = t.passed + t.failed + t.mid;
    return t;
  }
  function tallyText(t) {
    return `<b>${t.passed} of ${t.available} available check${t.available === 1 ? "" : "s"} pass</b>${t.failed ? `, ${t.failed} fail` : ""}`
      + `${t.na ? `; ${t.na} with insufficient data (not counted)` : ""}${t.nu ? `; ${t.nu} not applicable to this kind of company` : ""}.`;
  }

  function scenarioBox(r, raw) {
    const fc = r.forecast || {}, q = fc.price_quantiles || {}, c = r.currency, p = r.price;
    if (!isNum(q["0.5"])) return "";
    const M = window.METRICS, P = (x) => (isNum(x) ? (c ? c + " " : "") + (M ? M.price(r, x) : num(x)) : "–");
    const PRICE = '<span class="pill pill-price">Price only</span>', TOTAL = '<span class="pill pill-total">Total return (incl. dividends)</span>';
    const VALUE = '<span class="pill pill-value">Value (many years)</span>';
    const row = (name, x, badge, note) => `<tr><td><b>${name}</b></td><td>${badge}</td><td class="num">${P(x)}</td><td class="num">${pct(x / p - 1, 0, true)}</td><td class="small muted">${note}</td></tr>`;
    const f1 = ((raw || r).fair_value || {}).value, f2 = ((raw || r).fair_value_growth || {}).value;
    const dy = fc.dividend_yield, etr = fc.expected_total_return;
    return `<h3>Bear, base and bull case in a year</h3>
      <div style="overflow:auto"><table class="small"><thead><tr><th>Case</th><th>Basis</th><th>Price</th><th>vs today</th><th>What it means</th></tr></thead><tbody>
      ${row("🐻 Bear", q["0.1"], PRICE, "1 in 10 chance of ending lower than this")}
      ${row("📍 Base", q["0.5"], PRICE, "half the time higher, half the time lower")}
      ${row("🐂 Bull", q["0.9"], PRICE, "1 in 10 chance of ending higher than this")}
      ${isNum(etr) ? `<tr><td><b>Expected result</b></td><td>${TOTAL}</td><td class="num">–</td><td class="num">${pct(etr, 0, true)}</td><td class="small muted">the average over all paths: price ${pct(fc.expected_price_return, 0, true)}${isNum(dy) && dy > 0 ? ` plus dividends of about ${pct(dy, 1)}` : ""}</td></tr>` : ""}
      ${isNum(f1) ? row("Value (cautious)", f1, VALUE, "what the business is worth on careful assumptions") : ""}
      ${isNum(f2) && f2 !== f1 ? row("Value (growth-friendly)", f2, VALUE, "what it is worth if recent growth lasts 5 years") : ""}
      </tbody></table></div>
      <p class="small"><b>Why value and the 1-year cases can disagree:</b> the value rows estimate what the business is worth from its cash flows over many years; the bear, base and bull rows are where the price may stand in 12 months, from ${num(fc.n_paths || 20000, 0)} simulated paths of this stock's own price behaviour. A price can stay far below (or above) value for years, so a big gap to value says little about the next 12 months.${isNum(dy) && dy > 0.01 ? ` The 1-year cases are the price alone: dividends (about ${pct(dy, 1)} a year here) come on top, which is why the expected total return${isNum(etr) ? ` (${pct(etr, 0, true)})` : ""} can be positive while the base case is below today's price.` : ""}</p>
      <p class="small muted">Pros write down a bear, base and bull case before buying; here the odds are measured, not guessed.</p>`;
  }

  function triggers(r, raw) {
    const st = r.short_term || {}, h21 = ((st.horizons || {})["21"] || {}).price_quantiles || {}, c = r.currency;
    const f1 = ((raw || r).fair_value || {}).value, f2 = ((raw || r).fair_value_growth || {}).value;
    const lc = (r.financials || {}).latest_change || {};
    const t = [], M = window.METRICS;
    const money = (x, cc) => (isNum(x) ? (cc ? cc + " " : "") + (M ? M.price(r, x) : num(x)) : "–");   // this stock's price decimals
    if (isNum(h21["0.05"])) t.push(`A close below <b>${money(h21["0.05"], c)}</b> within a month would be a 1-in-20 fall for ${esc(r.symbol)}: a sign that something new is happening. Re-check the story before buying more.`);
    if (st.next_results_date) t.push(`Results around <b>${esc(st.next_results_date)}</b>: ${isNum(lc.rev_growth) ? `last time sales were ${pct(lc.rev_growth, 0, true)} vs a year earlier` : "the latest report had no year-on-year sales figure on file"}. A clear slowdown would weaken the growth case; a clear speed-up would strengthen it.`);
    const lo = [f1, f2].filter(isNum), hi = lo.length ? Math.max(...lo) : NaN, low = lo.length ? Math.min(...lo) : NaN;
    if (isNum(hi) && r.price > hi) t.push(`The price (${money(r.price, c)}) is above even the friendliest value (${money(hi, c)}): buying needs a reason the numbers don't show yet.`);
    if (isNum(low) && r.price < low) t.push(`The price (${money(r.price, c)}) is below even the cautious value (${money(low, c)}): if nothing is broken, that's a margin of safety.`);
    if (!t.length) return "";
    return `<h3>What would change the view</h3><ul class="small">${t.map((x) => `<li>${x}</li>`).join("")}</ul>
      <p class="small muted">Professionals write their “I was wrong” signals down in advance, so a falling price doesn't turn into hoping.</p>`;
  }

  async function stockCard(el, r, raw) {
    if (!el || !r) return;
    if (r.is_etf) { el.innerHTML = `<div class="card"><h2>🧑‍💼 How a pro would check it</h2>${scenarioBox(r, raw)}${triggers(r, raw)}<p class="small muted">The company checks (growth, profits, debt, accounts) don't apply to a fund. <a href="#/pro">How professionals think →</a></p></div>`; return; }
    const cs = checks(r, raw), t = tally(cs);
    el.innerHTML = `<div class="card"><h2>🧑‍💼 How a pro would check ${esc(r.symbol)}</h2>
      <p class="small">The questions professional analysts and fund managers ask, answered with this site's numbers. ${tallyText(t)}</p>
      ${r.business_model === LEASING ? `<p class="small"><span class="pill pill-warn">Leasing/financing business</span> Its assets are mostly ships, aircraft or lease receivables bought with borrowed money. Formulas built for manufacturers (Altman Z, Beneish M) misread that, so they are not used here.</p>` : ""}
      <div style="overflow:auto"><table class="small pro-table"><thead><tr><th></th><th>Question</th><th>${esc(r.symbol)}</th></tr></thead><tbody>
      ${cs.map((x) => `<tr><td>${mark(x.m)}</td><td><b>${x.q}</b><details><summary class="muted">why pros ask</summary><div class="muted">${x.why}</div></details></td><td>${x.v}</td></tr>`).join("")}
      <tr id="pro-experts-row"><td>${mark("info")}</td><td><b>What do the experts say, weighted by their record?</b></td><td class="muted">Loading…</td></tr>
      </tbody></table></div>
      ${scenarioBox(r, raw)}${triggers(r, raw)}
      <p class="small muted">The checklist uses the same numbers as the score; it does not change the rating. ✅ passes, ❌ fails, ➖ in between, ℹ️ for information. “Insufficient data” and “Not applicable” are never counted as passes. <a href="#/pro">Why these questions, and should you follow the experts? →</a></p></div>`;
    const d = window.EXPERTS && window.EXPERTS.load ? await window.EXPERTS.load() : null;
    const s = ((d || {}).securities || {})[r.id], c = (s || {}).consensus || {}, rowEl = document.getElementById("pro-experts-row");
    if (!rowEl) return;
    const cell = rowEl.children[2];
    cell.classList.remove("muted");
    if (!s) { cell.innerHTML = `Not mentioned by the tracked YouTube channels or newsrooms in the last ${(d || {}).recent_days || 30} days`; return; }
    if (!c.n_calls) { cell.innerHTML = `Mentioned ${s.n_videos} time${s.n_videos === 1 ? "" : "s"} in the last ${(d || {}).recent_days || 30} days, but no buy or sell call${(s.factors || []).length ? `; they talked about ${s.factors.map(factorName).join(", ")}` : ""}`; return; }
    const up = (c.calls || []).filter((x) => x.tone === "positive").length, down = (c.calls || []).filter((x) => x.tone === "negative").length;
    cell.innerHTML = `${c.n_calls} source${c.n_calls === 1 ? "" : "s"} with a call (${up} 👍, ${down} 👎; each source's latest call counts once). ${c.proven_sources ? `Weighted by each source's measured record: <b>${pct(c.p_beat_market, 0)}</b> chance it beats the market over the next month (${c.proven_sources} source${c.proven_sources === 1 ? "" : "s"} with 10 or more checked calls).` : "None of these sources has 10 checked calls yet, so their calls don't move the odds from 50%: <b>unproven</b>."} <a href="#/experts">Details</a>`;
  }

  // ------------------------------------------------------------------------------------------ the page
  const FACTOR_NAMES = {};
  const factorName = (k) => esc((FACTOR_NAMES[k] || k).toLowerCase());
  const RESEARCH = [
    ["results", "Results surprises", `Prices keep drifting for weeks after a big earnings surprise (${cite("bt")}).`, "Earnings-surprise signal in the short-term models; results dates and results-day risk on every stock page."],
    ["valuation", "Valuation", `Cheap stocks (by book value or earnings) have beaten expensive ones over long periods (${cite("ff")}), with long dry spells.`, "Two value methods, five models, compared with the typical stock; “what the price assumes”."],
    ["profitability", "Profitability and quality", `More profitable companies have earned higher returns (${cite("nm")}); improving fundamentals beat weakening ones (${cite("pio")}).`, "Quality part of the score; ROIC vs cost of capital; Piotroski F-score."],
    ["price_action", "Momentum (the trend)", `Last year's winners tended to keep winning for 3 to 12 months (${cite("jt")}). Short-term moves (days) tend to partly reverse.`, "Momentum and trend in the score; moving averages; reversal signals in the short-term models."],
    ["balance_sheet", "Debt and distress", `Companies close to distress have earned poor returns (${cite("chs")}).`, "Altman Z-score, Merton distance to default and red flags."],
    ["capital_return", "Share issuance and buybacks", `Heavy share issuers have done worse, buyers-back better (${cite("pw")}).`, "Net share issuance signal; the checklist's dilution check."],
    ["theme", "Hot themes and attention", `Individual investors pile into attention-grabbing stocks and then earn less on them (${cite("glitter")}).`, "No points for being talked about; the YouTube & news page shows whether the numbers agree."],
    ["analyst_calls", "Analyst rating changes", `Changes move prices; drift after downgrades lasts months (${cite("womack")}), but TV calls are priced in within a minute (${cite("busse")}).`, "Calls archived with exact words and checked against the market after 1 and 3 months."],
  ];

  function factorTable(t, d) {
    const rows = (t || {}).factors || [];
    if (!rows.length) return `<p class="small muted">No mentions archived yet.</p>`;
    const max = Math.max(...rows.map((x) => x.share));
    const E = window.EXPERTS || {};
    return `<div style="overflow:auto"><table class="small"><thead><tr><th>What they talk about</th><th>Share of videos and articles</th><th>Stocks</th><th>Latest example (exact words)</th></tr></thead><tbody>
      ${rows.map((x) => {
        const e = (x.examples || [])[0];
        const v = e ? { evidence: e.quote || e.title, words: e.words, kind: e.kind, url: e.url, title: e.title } : null;
        return `<tr><td><b>${esc(x.label)}</b></td><td><div class="bar"><span style="width:${(100 * x.share / max).toFixed(0)}%"></span></div>${pct(x.share, 0)} <span class="muted">(${x.n_items})</span></td><td class="num">${x.n_securities}</td>
          <td>${v ? `${E.srcIcon ? E.srcIcon(v) : ""} <b>${esc(e.channel)}</b>, ${esc(e.published)}: ${E.vlink ? E.vlink(v) : esc(e.title)}${E.exactQuote ? E.exactQuote(v) : ""}` : ""}</td></tr>`;
      }).join("")}</tbody></table></div>`;
  }

  async function page(app) {
    const d = window.EXPERTS && window.EXPERTS.load ? await window.EXPERTS.load() : {};
    const f = (d || {}).factors || {}, rec = (f.recent || {}), all = (f.all || {});
    (rec.factors || []).concat(all.factors || []).forEach((x) => { FACTOR_NAMES[x.key] = x.label; });
    const share = (k, t) => ((t.factors || []).find((x) => x.key === k) || {}).share || 0;
    const T = all.n_items ? all : rec;
    const grp = T.groups || {}, attention = grp.attention, evidence = grp.research;
    const lower1 = (x) => x.charAt(0).toLowerCase() + x.slice(1);
    const top = (T.factors || []).slice(0, 4).map((x) => esc(lower1(x.label)));
    app.innerHTML = `
      <div class="card"><h1>🧑‍💼 Think like a pro</h1>
        <p>What do professional investors and the financial news actually look at? Should you follow them? And how can you use their skills yourself? This page answers with data: what the ${((d || {}).channels || []).length || "tracked"} YouTube channels and newsrooms on the <a href="#/experts">YouTube &amp; news</a> page talk about, what published research says about relying on them, and the professionals' own checklist, which every stock page now applies with this site's numbers.</p>
        <div class="plain small"><b>The short answers.</b>
        <ol>
          <li><b>What they talk about:</b> ${top.length ? `mostly ${top.join(", ")}` : "the tally starts with the first archived mentions"}.${isNum(evidence) && isNum(attention) ? ` Valuation, profit margins, debt or share buybacks, the factors with the strongest research record, come up in only ${pct(evidence, 0)} of the videos and articles, against ${pct(attention, 0)} for big themes, management interviews, price moves, mood or deals.` : ""}</li>
          <li><b>Should you rely on them?</b> For information and ideas, yes. As buy and sell signals, no: by the time a call reaches TV or the news, it is priced in within minutes; analysts' price targets are met at the end of the year only about 38% of the time; most active funds trail the index; most finfluencers have no skill. Rating <i>changes</i>, especially downgrades, do carry information.</li>
          <li><b>What makes pros good</b> is their process, not their predictions: they read the reports, value a business several ways, ask what the price already assumes, write down bear and bull cases, size positions by risk and keep score. That process is on every stock page here, applied to every stock the same way.</li>
        </ol></div></div>

      <div class="card"><h2>What the pros talk about</h2>
        <p class="small">Counted from the exact words archived next to every stock mention (video titles and descriptions, news headlines and summaries) with fixed word lists in English and Chinese, not AI. Each video or article counts once per topic; it can touch several topics.</p>
        <h3>Last ${(d || {}).recent_days || 30} days (${rec.n_items || 0} videos and articles)</h3>${factorTable(rec, d)}
        ${all.n_items ? `<details><summary class="small">Since the archive began (${all.n_items} videos and articles, since ${esc((d || {}).archive_since || "–")})</summary>${factorTable(all, d)}</details>` : ""}
        <p class="small muted">Read it as “what gets airtime”, not “what matters”: media pick what grabs attention. The next table shows what research found actually predicts returns.</p></div>

      <div class="card"><h2>What actually predicts returns</h2>
        <div style="overflow:auto"><table class="small"><thead><tr><th>Factor</th><th>How often the pros mention it</th><th>What research found</th><th>Where this site checks it</th></tr></thead><tbody>
        ${RESEARCH.map(([k, name, found, site]) => `<tr><td><b>${name}</b></td><td class="num">${T.n_items ? pct(share(k, T), 0) : "–"}</td><td>${found}</td><td>${site}</td></tr>`).join("")}
        </tbody></table></div>
        <p class="small muted">All of these effects are averages over thousands of stocks and many years. They are real but small for any single stock, and some have weakened since they were published.</p></div>

      <div class="card"><h2>Should you rely on the experts?</h2>
        <h3>What helps</h3><ul class="small">
          <li><b>Rating changes carry information.</b> After analysts upgrade a stock, it beat the market by about 2.4% over a month; after a downgrade to sell, it lagged by about 9% over six months (${cite("womack")}).</li>
          <li><b>Crowds of informed writers</b> on Seeking Alpha predicted returns and earnings surprises, mainly through their negative words (${cite("sa")}).</li>
          <li><b>Experts explain things.</b> Interviews and research videos are the cheapest way to understand a business, its competitors and its risks. That's why this site archives them with their exact words.</li></ul>
        <h3>What doesn't</h3><ul class="small">
          <li><b>It's priced in before you hear it.</b> Stocks recommended on CNBC moved within seconds and fully within a minute (${cite("busse")}); Jim Cramer's picks jumped overnight and then gave the gain back over the following weeks (${cite("cramer")}).</li>
          <li><b>Following ratings doesn't beat costs.</b> Buying the most recommended stocks earned more than 4% a year before costs, but nothing reliable after trading costs (${cite("barber01")}).</li>
          <li><b>Price targets are optimistic.</b> 12-month targets were met at the end of the year only 38% of the time (64% at some point during it), and implied returns 15 points higher than what happened (${cite("bbh")}).</li>
          <li><b>Analysts favour glamour stocks</b> (high growth, strong momentum) (${cite("jkkl")}), and their ratings lean positive, especially when their bank works for the company; small investors take them at face value and lose by it (${cite("malm")}).</li>
          <li><b>Most finfluencers have no skill.</b> On StockTwits, about 28% showed skill, 16% none and 56% did worse than chance, and the unskilled had more followers (${cite("finfl")}).</li>
          <li><b>Professional fund managers mostly trail the index.</b> In 2025, 79% of US large-company funds lagged the S&amp;P 500 (${cite("spiva")}); over the 15 years to 2024, in no fund category did most managers beat their index.</li>
          <li><b>Day trading rarely works.</b> Fewer than 1% of Taiwan's day traders earned reliable profits after fees (${cite("blo")}); 97% of Brazilians who day-traded futures for more than 300 days lost money (${cite("brazil")}).</li></ul>
        <p class="small"><b>So:</b> use experts for information and ideas, check every idea against the numbers, and give extra weight only to sources with a proven record. This site does the last part for you: every buy or sell call is archived and checked against the market after 1 and 3 months, and on each stock page the calls are combined, weighted by each source's measured accuracy (sources start at 50%, as if they had made 20 calls with half right, so a lucky few calls don't count for much).</p></div>

      <div class="card"><h2>Why pros are good, and where they slip</h2>
        <div class="grid g2"><div><h3>Their skills</h3><ol class="small">
          <li><b>They read the source documents</b> (annual reports, results, filings), not summaries.</li>
          <li><b>They value a business several ways</b> (cash flow, earnings power, peers) and distrust any single number.</li>
          <li><b>They ask what's priced in</b>: the growth the price already assumes.</li>
          <li><b>They think in scenarios</b>: a bear, base and bull case with rough odds.</li>
          <li><b>They use checklists</b> so a good story can't skip a step.</li>
          <li><b>They plan around events</b> such as results dates.</li>
          <li><b>They size positions by risk</b>, and decide in advance what would prove them wrong.</li>
          <li><b>They keep score</b> and drop methods and sources that don't work.</li></ol></div>
        <div><h3>Where they slip</h3><ol class="small">
          <li><b>Incentives:</b> banks want deals and trading; TV and YouTube want viewers.</li>
          <li><b>Herding:</b> being wrong with everyone is safer for a career than being wrong alone.</li>
          <li><b>Optimism and overconfidence:</b> targets too high, ranges too narrow.</li>
          <li><b>Stories over base rates:</b> an exciting theme makes people forget how often such stories disappoint.</li>
          <li><b>Speed:</b> once you hear a view, the market has usually acted on it.</li>
          <li><b>Costs:</b> trading often costs more than most short-term views are worth.</li></ol></div></div></div>

      <div class="card"><h2>How this site copies the pros, and tries to do better</h2>
        <div style="overflow:auto"><table class="small"><thead><tr><th>Skill</th><th>What this site does</th><th>Where it tries to improve on the pros</th></tr></thead><tbody>
          <tr><td>Read the source documents</td><td>Reads SEC and HKEX filings every night</td><td>Every company, every night, same rules; gaps shown, never filled with guesses</td></tr>
          <tr><td>Value it several ways</td><td>Cash-flow (DCF), residual income, peer multiples and dividends; two value methods</td><td>Implausible models left out by rule; compared with the typical stock, so today's interest rates don't make everything look dear</td></tr>
          <tr><td>Ask what's priced in</td><td>“What growth does the price already assume?” (reverse DCF) on each stock page</td><td>The same model run forwards and backwards, so the two numbers can be compared directly</td></tr>
          <tr><td>Think in scenarios</td><td>Bear, base and bull case from 20,000 simulated paths</td><td>Odds measured from the stock's own behaviour, and its ranges tested against what happened</td></tr>
          <tr><td>Use a checklist</td><td>“How a pro would check it” on every stock page</td><td>Applied to every stock the same way, with no favourite stories</td></tr>
          <tr><td>Plan around events</td><td>Next results date and how much results days move the stock</td><td>Measured from the stock's own past results days</td></tr>
          <tr><td>Size by risk; know when you're wrong</td><td>“How much to buy?”, the Invest page and “What would change the view”</td><td>Position sizes from measured worst cases (expected shortfall), after costs</td></tr>
          <tr><td>Keep score</td><td>Track record page; experts' calls checked after 1 and 3 months</td><td>Every model tested on years it had not seen; sources weighted by their measured accuracy</td></tr>
        </tbody></table></div>
        <p class="small muted">Open any stock page to see the checklist with that company's numbers. This is an educational model, not investment advice.</p></div>`;
  }

  window.PRO = { page, stockCard, checks, tally, tallyText };
})();
