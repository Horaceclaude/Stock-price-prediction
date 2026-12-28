/* Think like a pro: what professional investors and the financial media actually talk about (counted from the
   YouTube & news archive), what research says about relying on them, and the professionals' own checks applied to
   every stock with this site's numbers (the "How a pro would check it" card on each stock page). */
(function () {
  "use strict";
  const L = window.L;      // both wordings of every text (site/lang.js): L(professional, plain)
  const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const isNum = (x) => typeof x === "number" && isFinite(x);
  const pct = (x, d = 1, sign = false) => window.METRICS.pct(x, d, sign);      // the site's one rule for percentages (site/metrics.js)
  const num = (x, d = 2) => isNum(x) ? x.toLocaleString(undefined, { minimumFractionDigits: d, maximumFractionDigits: d }) : "–";
  const money = (x, c, d = 2) => isNum(x) ? (c ? c + " " : "") + num(x, d) : "–";
  const MARK = { pass: ["✅", "passes", "passes"], fail: ["❌", "fails", "fails"], mid: ["➖", "intermediate", "in between"], na: ["", "insufficient data", "not enough data"], nu: ["", "not applicable", "doesn't apply"], info: ["ℹ️", "for information", "just for information"] };
  // a missing figure is never a pass: it gets a neutral badge in words, and the check is left out of the count
  const mark = (m) => m === "na" ? `<span class="pill pill-na"${L.attr("title", "The primary metric for this check is unavailable, so it is excluded from the count", "The main number for this check is missing, so we don't count it")}>${L("Insufficient data", "Not enough data")}</span>`
    : m === "nu" ? `<span class="pill pill-na"${L.attr("title", "This metric is not valid for this type of company, so it is excluded from the count", "This formula doesn't fit this kind of company, so we don't count it")}>${L("Not applicable", "Doesn't apply")}</span>`
    : `<span${L.attr("title", MARK[m][1], MARK[m][2])}>${MARK[m][0]}</span>`;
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
  // each check: q = the question in everyday words (also its key in the tests), pq = its professional name,
  // m = the result, v = the figures and why = the reason, both already in the two wordings
  const RPT = { "full year": "full-year", interim: "part-year (interim)" };                // the kind of report, in everyday words
  function checks(r, raw) {
    const fin = r.financials || {}, lc = fin.latest_change || {}, fv = r.fair_value || {};
    const det = ((((raw || r).fair_value || {}).details || {}).dcf) || {};          // the cautious method's DCF details
    const eq = r.equations || {}, sig = r.signals || {}, fc = r.forecast || {}, st = r.short_term || {};
    const yrs = (fin.years || []).filter((y) => isNum(y.revenue)).length;
    const M = window.METRICS, noValue = M.valueUnknown(r), zeroDebt = M.debtAsZero(r);      // facts that may be missing (site/metrics.js)
    // sums that need the debt can't be checked without it: no tick, no cross, and not counted (a bank's value hardly uses it)
    const noDebtFig = !r.financial && M.debtKnown(r) === false, cant = M.say(M.DEBT.check);
    const out = [];
    // 1. growth
    {
      const g = lc.rev_growth, cagr = fin.revenue_cagr;
      const rpt = lc.period_end ? L(`${esc(lc.type || "latest")} report to ${esc(window.METRICS.day(lc.period_end))}`, `${esc(RPT[lc.type] || lc.type || "latest")} report up to ${esc(window.METRICS.day(lc.period_end))}`) : L("latest report", "latest report");
      const ctx = isNum(cagr) && yrs >= 3 ? L(`${pct(cagr, 0, true)} compound annual growth over the last ${yrs - 1} years`, `${pct(cagr, 0, true)} a year over the last ${yrs - 1} years`) : "";
      out.push({ q: "Is the business growing?", pq: "Revenue growth", m: !isNum(g) ? "na" : g >= 0.05 ? "pass" : g < 0 ? "fail" : "mid",
        v: isNum(g) ? `${L(`Revenue ${pct(g, 1, true)} year on year`, `Sales ${pct(g, 1, true)} compared with a year earlier`)} (${rpt})${ctx ? `; ${ctx}` : ""}`
          : `${L("No year-on-year revenue figure for the", "We have no sales figure to compare with a year earlier for the")} ${rpt}${ctx ? `. ${L("For reference only:", "Just for information:")} ${ctx}` : ""}`,
        why: L("Valuation models start from a revenue forecast: future earnings, and therefore value, are driven by growth. ✅ at 5% a year or more, ❌ when revenue is declining.", "When analysts work out what a company is worth, they start with its future sales: growth brings future profits, and profits make the value. ✅ when sales grow 5% a year or more, ❌ when sales are shrinking.") });
    }
    // 2. profits follow
    {
      const eg = lc.earn_growth, mc = lc.margin_change, ch = M.profitChange(r), top = (x) => x[0].toUpperCase() + x.slice(1);
      const rp = lc.period_end ? L(`${esc(lc.type || "latest")} report to ${esc(window.METRICS.day(lc.period_end))}`, `${esc(RPT[lc.type] || lc.type || "latest")} report up to ${esc(window.METRICS.day(lc.period_end))}`) : L(`${esc(lc.type || "latest")} report`, `${esc(RPT[lc.type] || lc.type || "latest")} report`);
      const mg = isNum(mc) ? (Math.abs(mc) * 100).toFixed(1) : null;
      out.push({ q: "Are profits growing with it?", pq: "Earnings growth and margin trend", m: !ch ? "na" : eg > 0 && !(mc < 0) && ch.loss === false ? "pass" : eg < 0 && mc < 0 ? "fail" : "mid",      // a company that makes a loss has no growing profit
        v: ch ? `${M.say(ch.say.map(top))} (${rp})${mg ? `; ${L(`net margin ${mc >= 0 ? "up" : "down"} ${mg} percentage points`, `out of every 100 of sales it keeps ${mg} ${mc >= 0 ? "more" : "less"} as profit than a year ago`)}` : ""}`
          : `${L("No year-on-year earnings figure for the", "We have no profit figure to compare with a year earlier for the")} ${lc.period_end ? rp : L("latest report", "latest report")}`,
        why: L(`Growth creates value only if earnings follow; contracting margins often precede disappointments. More profitable companies have delivered higher returns (${cite("nm")}).`, `Growing sales only help if profit grows too. When a company keeps less and less of its sales as profit, bad news often comes next. Shares of more profitable companies have earned more (${cite("nm")}).`) });
    }
    // 3. return on capital vs its cost
    {
      const roic = det.roic, w = (r.dcf_steps || {}).wacc;
      out.push({ q: "Does it earn more on its money than that money costs?", pq: "Return on invested capital (ROIC) vs cost of capital (WACC)", m: r.financial ? "nu" : noDebtFig || !(isNum(roic) && isNum(w)) ? "na" : roic >= w + 0.02 ? "pass" : roic < w ? "fail" : "mid",
        v: r.financial ? L("Not used for banks and insurers (capital is their raw material)", "Not used for banks and insurers (money is what they work with, so this sum doesn't fit them)") : noDebtFig && !noValue ? cant : isNum(roic) && isNum(w) ? L(`Return on invested capital ${pct(roic, 0)} vs cost of capital ${pct(w, 1)}.`, `It earns ${pct(roic, 0)} a year on the money put into the business; that money costs ${pct(w, 1)} a year.`)
          : noValue ? M.say(M.SHORT)
          : det.model === "value driver" ? L("Not meaningful here: invested capital is zero or negative (for example after large buybacks)", "Can't be measured here: on paper there is no money left in the business, or less than none (for example because it bought back many of its own shares)")
          : (r.dcf_steps || {}).model ? L("Not available (no operating profit on file)", "Not available (we don't have its operating profit)") : L("Available after the next nightly update", "Appears after the next nightly update"),
        why: L("The core test applied by Buffett and in McKinsey's valuation handbook: a company creates value only when its return on capital exceeds the cost of that capital. ✅ when at least 2 percentage points above.", "The main test used by Warren Buffett and in McKinsey's well-known book on valuing companies: a company makes its owners richer only when it earns more on its money than that money costs (what lenders and shareholders ask for). ✅ when it earns at least 2 points more. Example: it earns 12% a year and the money costs 9%: 3 points more, so ✅.") });
    }
    // 4. what the price assumes (reverse DCF), judged against the typical stock like the value itself
    {
      const gd = (((r.fair_value || {}).details || {}).dcf) || {};
      const useG = growthOn() && gd.years_held === 5 && isNum(gd.implied_growth);    // the growth method's own reverse DCF
      const src = useG ? gd : det;
      const ig = src.implied_growth, b = src.implied_growth_bound, med = src.implied_excess_market_median;
      const ref = isNum(fin.revenue_cagr) ? fin.revenue_cagr : lc.rev_growth;
      const held = useG ? ["a year for 5 years, then fading", "a year for 5 years, then more slowly"] : ["next year, fading each year", "next year, then more slowly each year"];
      const pts = (x) => `${Math.abs(x * 100).toFixed(0)} point${Math.abs(x * 100).toFixed(0) === "1" ? "" : "s"}`;
      const dm = (r.dcf_steps || {}).model;
      let m = "na", v = r.financial ? L("Not used for banks and insurers", "Not used for banks and insurers")
        : noValue ? M.say(M.SHORT)
        : det.model === "value driver" ? L("Cannot be derived for this company (for example, net cash exceeds its market value)", "Can't be worked out for this company (for example, because it holds more cash, after its debts, than all its shares cost)")
        : dm === "fcff" ? L("Not derived for this company: no operating profit on file, so the simpler free-cash-flow model is used", "Not worked out for this company: we don't have its operating profit, so a simpler cash-flow method is used")
        : dm ? L("Not available", "Not available") : L("Available after the next nightly update", "Appears after the next nightly update");
      if (noDebtFig && !noValue) v = cant;
      else if (isNum(ig)) {
        const gap = isNum(ref) ? ig - ref : NaN, rel = isNum(gap) && isNum(med) ? gap - med : gap;
        m = b === "below" ? "pass" : b === "above" ? "fail" : !isNum(rel) ? "info" : rel < -0.02 ? "pass" : rel > 0.05 ? "fail" : "mid";
        v = b === "below" ? L("Even if operating profit halved every year, the model value would exceed the current price", "Even if its operating profit halved every year, our formula would still say it is worth more than today's price")
          : b === "above" ? L("No growth rate the model allows (up to 150% a year) justifies the current price", "Even the fastest growth our formula allows (150% a year) can't explain today's price")
          : L(`The last close implies operating-profit growth of about <b>${pct(ig, 0)}</b> ${held[0]} to ${pct(src.growth_terminal, 0)} by year 10${isNum(ref) ? `; recent revenue growth ${pct(ref, 0)} a year` : ""}.`,
              `The last closing price only makes sense if operating profit grows about <b>${pct(ig, 0)}</b> ${held[1]}, down to ${pct(src.growth_terminal, 0)} by year 10${isNum(ref) ? `. Its sales have recently grown ${pct(ref, 0)} a year` : ""}.`)
            + (isNum(gap) && isNum(med) ? ` ${L(`For the median stock, implied growth is ${pts(med)} ${med >= 0 ? "above" : "below"} recent growth (current interest rates make most prices demanding); this one is ${pts(rel)} ${rel >= 0 ? "more" : "less"} demanding than that.`,
              `For the typical stock, the price asks for growth ${pts(med)} ${med >= 0 ? "higher" : "lower"} than it had lately (today's interest rates make most prices ask for a lot). This one asks for ${pts(rel)} ${rel >= 0 ? "more" : "less"} than the typical stock.`)}` : "");
      }
      out.push({ q: "What growth does the price already assume?", pq: "Growth implied by the price (reverse DCF)", m: r.financial ? "nu" : m, v,
        why: L("Professionals ask “what's priced in?” before “is it a good company?” (Rappaport &amp; Mauboussin, <i>Expectations Investing</i>, 2001): the same valuation model is solved backwards from the price. A great company is a poor investment if the price already discounts more than it can deliver. ✅ when the excess growth required is at least 2 points below the median stock's, ❌ when it is 5 points above.",
          "Pros ask \"what does the price already expect?\" before \"is it a good company?\" (Rappaport &amp; Mauboussin, <i>Expectations Investing</i>, 2001). We run the same value formula backwards: start from the price, and see how fast the company must grow to deserve it. Even a great company is a bad buy if the price expects more than it can do. ✅ when the price asks for at least 2 points less extra growth than the typical stock's price does, ❌ when it asks for 5 points more.") });
    }
    // 5. cheap or dear (relative to the market, as the score does)
    {
      const uv = fv.upside_vs_market;
      // a value more than 3 times the price is not a bargain signal, so it is never counted as a pass (site/metrics.js). Counted without its
      // debt, a value can only look too high: a pass proves nothing then, but a price above even that value stays a fail
      const wild = M.notBelieved(r), expensive = uv < -0.10, unsure = zeroDebt && isNum(uv) && !expensive;
      out.push({ q: "Is it cheap or expensive?", m: !isNum(uv) || unsure ? "na" : wild ? "mid" : uv > 0.10 ? "pass" : expensive ? "fail" : "mid",
        wild,
        v: isNum(fv.value) ? (() => { const val = `${r.currency ? r.currency + " " : ""}${window.METRICS ? window.METRICS.price(r, fv.value) : num(fv.value)}`, up = pct(fv.upside, 0, true), med = pct(Math.expm1(fv.market_median_gap), 0, true), rl = pct(uv, 0, true);
          return L(`Fair value per share ${val} (${up} vs the price; median stock ${med} on the same models, so ${rl} relative)${wild ? `. ${M.wildWhy(r)[0]}` : ""}`,
            `We think one share is worth ${val} (${up} compared with the price; the typical stock is at ${med} by the same formulas, so ${rl} compared with it)${wild ? `. ${M.wildWhy(r)[1]}` : ""}`) + (zeroDebt ? `. <span class="muted">${M.say(M.DEBT.value)}</span>` : "") + (unsure ? L(" So this can't be checked: debt not known.", " So this can't be checked: debt not known.") : ""); })() : noValue ? M.valueWhy(r) : L("No fair-value estimate (insufficient data)", "We have no value for it (not enough figures)"),
        pq: "Valuation relative to fair value",
        why: L(`Buying below intrinsic value provides a margin of safety (Graham). Undervalued stocks have outperformed expensive ones over long periods (${cite("ff")}), though not every year. Measured relative to the median stock, because current interest rates make most shares appear expensive on these models.`,
          `Paying less than the business is worth leaves room for mistakes: the "margin of safety" of the famous investor Benjamin Graham. Cheap stocks have done better than expensive ones over long periods (${cite("ff")}), though not every year. We compare with the typical stock, because today's interest rates make almost every share look expensive by these formulas.`) });
    }
    // 6. balance sheet
    {
      const lease = r.business_model === LEASING;
      // the Altman Z-score was built on manufacturers: never for banks, insurers or leasing businesses
      const az = lease ? undefined : (((eq["12"] || {}).detail) || {}).zone, dd = eq["83"] || {}, pd = ((dd.detail || {}).default_probability_1y);
      const noDebt = dd.status === "not applicable" && /no debt/i.test(dd.note || "") && M.debtKnown(r) !== false;      // no figure is not "no debt"
      const ddOk = isNum(dd.value) && dd.status === "used";
      const m = r.financial ? "nu" : az === "distress" || (isNum(pd) && pd > 0.01) ? "fail" : noDebtFig ? "na" : az === "safe" || noDebt || (ddOk && dd.value >= 3) ? (az === "gray" ? "mid" : "pass") : az === "gray" || ddOk ? "mid" : "na";
      out.push({ q: "Could it survive a bad year?", m,
        pq: "Solvency and default risk",
        v: r.financial ? L("Bank and insurer balance sheets require regulatory capital data (not used)", "To judge a bank or insurer you need special safety figures that they report to their regulators; we don't use those")
          : `${lease ? L("Altman Z-score: not used (leasing or financing business; the formula is calibrated on manufacturers)", "Bankruptcy test (Altman Z-score): not used (it rents things out or lends money; the test was made for factories)") : L(`Altman Z-score: ${esc(az || "–")} zone`, `Bankruptcy test (Altman Z-score): ${esc({ safe: "safe zone", gray: "gray zone (unclear)", distress: "danger zone" }[az] || "–")}`)}; ${noDebt ? L("almost no debt", "almost no debt")
            : ddOk ? L(`distance to default ${num(dd.value, 1)} (1-year default probability ${pct(pd, 2)})`, `safety distance from failing to pay its debts: ${num(dd.value, 1)}, higher is safer (chance that it fails to pay within a year: ${pct(pd, 2)})`)
            : noDebtFig ? (m === "fail" ? L("debt: ", "debt: ") + M.say(M.DEBT.unknown) : L(...M.DEBT.check.map((x) => x[0].toLowerCase() + x.slice(1)))) : noValue ? L("distance to default: not available, because the company's value is not known", "safety distance from failing to pay its debts: can't be worked out, because we don't know what the whole company costs") : L("distance to default –", "safety distance from failing to pay its debts: –")}`,
        why: L(`Leverage turns a setback into a disaster. The Altman Z-score (1968) and the Merton model (1974, used by Moody's KMV) measure how far a company is from distress; distressed stocks have performed poorly (${cite("chs")}).`, `Debt can turn a bad year into a disaster. Two well-known tests measure how far a company is from trouble: the Altman Z-score (1968) and the Merton model (1974, used by Moody's KMV). Shares of companies in trouble have done badly (${cite("chs")}).`) });
    }
    // 7. accounts
    {
      const h = M.healthTests(r), f = h.share, bNA = (eq["13"] || {}).status === "not applicable" || r.business_model === LEASING || r.financial;
      const flag = bNA ? null : (((eq["13"] || {}).detail) || {}).flagged;
      out.push({ q: "Do the accounts look trustworthy?", m: !isNum(f) && flag == null ? "na" : flag === 1 || (isNum(f) && f <= 3 / 9) ? "fail" : isNum(f) && f >= 6 / 9 && flag !== 1 ? "pass" : "mid",      // 6 and 3 of 9, or the same share of the tests that could be run
        pq: "Accounting quality",
        v: `${L("Piotroski F-score:", "Simple health tests (Piotroski F-score):")} ${h.passed === null ? "" : L("passes ", "it passes ")}${M.say(h.say)}; ${L("Beneish M-score", "test for dressed-up profits (Beneish M-score):")} ${bNA ? L("not used (calibrated on manufacturers and retailers)", "not used (made for factories and shops)") : flag === 1 ? L("<b>flags possible earnings manipulation</b>", "<b>warning, profits may have been dressed up</b>") : flag === 0 ? L("no flag", "no warning") : "–"}`,
        why: L(`Forensic checks: earnings inflated by accounting choices tend to disappoint later (${cite("ben")}); the nine tests of the F-score separate improving from deteriorating companies (${cite("pio")}).`, `Detective work on the accounts: profits that were pushed up by accounting choices tend to disappoint later (${cite("ben")}); the 9 tests of the F-score separate companies that are getting better from those that are getting worse (${cite("pio")}).`) });
    }
    // 8. shareholders
    {
      const iss = lc.net_issuance, dv = M.dividends(r), dn = dv.note.map((x) => (x ? ` (${x})` : ""));
      const ds = isNum(iss) ? pct(Math.abs(Math.expm1(iss)), 1) : null;
      out.push({ q: "Is your slice of the company getting smaller?", pq: "Share issuance (dilution) and dividend yield", m: !isNum(iss) ? "na" : iss <= 0 ? "pass" : iss > 0.03 ? "fail" : "mid",
        v: `${isNum(iss) ? L(`Shares outstanding ${iss <= 0 ? "down" : "up"} ${ds} in a year`, `The number of shares went ${iss <= 0 ? "down" : "up"} ${ds} in a year`) : L("Shares outstanding –", "Number of shares –")}; ${dv.yield ? L(`dividend yield ${pct(dv.yield, 1)}`, `dividends a year: ${pct(dv.yield, 1)} of the price`) : L(`dividends: ${dv.say[0]}${dn[0]}`, `dividends: ${dv.say[1]}${dn[1]}`)}`,
        why: L(`Companies with heavy share issuance have tended to underperform, those repurchasing shares to outperform (${cite("pw")}). ✅ when the share count is not rising, ❌ when it rises more than 3% a year.`, `When a company makes many new shares, each old share owns a smaller slice. Such companies have tended to do worse, and those that buy back their own shares better (${cite("pw")}). ✅ when the number of shares isn't rising, ❌ when it rises more than 3% a year. Example: you own 1 of 100 shares; if 25 new ones are made, you own 1 of 125.`) });
    }
    // 9. trend
    {
      const v200 = sig.vs_ma200, mom = sig.momentum_12_1;
      const m = isNum(v200) && isNum(mom) ? (v200 > 0 && mom > 0 ? "pass" : v200 < 0 && mom < 0 ? "fail" : "mid") : isNum(mom) ? (mom > 0 ? "pass" : "fail") : "na";
      const p200 = pct(v200, 0, true), p50 = pct(sig.vs_ma50, 0, true), pm = pct(mom, 0, true), ph = pct(sig.vs_high_52w, 0, true);
      out.push({ q: "Is the price trend going its way?", pq: "Price trend and momentum", m,
        v: L(`${isNum(v200) ? `Price ${p200} vs its 200-day moving average${isNum(sig.vs_ma50) ? `, ${p50} vs its 50-day` : ""}` : "Moving averages available after the next nightly update"}; 12-month momentum ${pm} (excluding the latest month)${isNum(sig.vs_high_52w) ? `; ${ph} from its 52-week high` : ""}`,
          `${isNum(v200) ? `The price is ${p200} compared with its average of the last 200 trading days${isNum(sig.vs_ma50) ? `, and ${p50} compared with its average of the last 50` : ""}` : "Its average prices appear after the next nightly update"}; it moved ${pm} over the last year (the latest month left out)${isNum(sig.vs_high_52w) ? `; it is ${ph} from its highest price of the last 52 weeks` : ""}`),
        why: L(`Momentum effect: stocks that rose over the past year have tended to continue rising for several months (${cite("jt")}), and many professionals use the 200-day average as a simple trend filter.`, `Traders say "don't fight the trend": stocks that rose over the past year tended to keep rising for some months (${cite("jt")}). Many professionals check whether the price is above its average of the last 200 days, as a simple test of the trend.`) });
    }
    // 10. next big event (information)
    {
      const d = st.next_results_date && window.METRICS.day(st.next_results_date), n = window.QUICKGRADE ? window.QUICKGRADE.toResults(r) : null;
      const x = isNum(st.results_day_variance_ratio) ? num(Math.sqrt(st.results_day_variance_ratio), 1) + "×" : "–";      // of the move, not of its variance: the same number as on the Trade tab
      out.push({ q: "When is the next big event?", pq: "Next catalyst (results date)", m: "info",
        v: d ? L(`Results expected around ${esc(d)}${isNum(n) ? ` (in about ${n} trading days)` : ""}; results days move it about ${x} as much as a normal 2-day window`, `The company should report its results around ${esc(d)}${isNum(n) ? ` (in about ${n} trading days)` : ""}; on days it reports results, it moves about ${x} as much as in a normal 2-day stretch`) : L("No results date on file", "We don't have a date for its next results"),
        why: L(`Results days produce the largest price moves, and prices keep drifting after large surprises (${cite("bt")}). Professionals size positions around them rather than being surprised.`, `Prices move most on days when companies report results, and keep drifting for a while after big surprises (${cite("bt")}). Pros plan how much they hold around those days instead of being caught by surprise.`) });
    }
    // 11. risk (information)
    {
      const v = fc.var_95, dd = fc.max_drawdown_median;
      const lv = !isNum(v) ? "–" : v < 0.30 ? "low" : v > 0.55 ? "high" : "medium";
      out.push({ q: "How much could you lose?", pq: "Downside risk", m: "info",
        v: L(`1-year 95% VaR: ${pct(v, 0)}; median maximum drawdown: ${pct(dd, 0)}; risk level <b>${lv}</b>`, `In a bad year (1 in 20) you would lose ${pct(v, 0)} or more; the usual worst drop along the way: ${pct(dd, 0)}; risk level <b>${lv}</b>`),
        why: L("Professionals determine position size from potential loss, not from hoped-for gain (risk budgeting). The “Position size” box below converts this into a position.", "Professionals decide how much to buy from how much they could lose, not from how much they hope to make. The \"How much to buy?\" box below turns this into an amount for you.") });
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
    const s = t.available === 1 ? "" : "s";
    return L(`<b>${t.passed} of ${t.available} available check${s} passed</b>${t.failed ? `, ${t.failed} failed` : ""}${t.na ? `; ${t.na} with insufficient data (not counted)` : ""}${t.nu ? `; ${t.nu} not applicable to this type of company` : ""}.`,
      `<b>It passes ${t.passed} of the ${t.available} check${s} we could do</b>${t.failed ? ` and fails ${t.failed}` : ""}${t.na ? `; for ${t.na} we don't have enough data (not counted)` : ""}${t.nu ? `; ${t.nu} ${t.nu === 1 ? "doesn't" : "don't"} fit this kind of company` : ""}.`);
  }

  function scenarioBox(r, raw) {
    const fc = r.forecast || {}, q = fc.price_quantiles || {}, c = r.currency, p = r.price;
    if (!isNum(q["0.5"])) return "";
    const M = window.METRICS, P = (x) => (isNum(x) ? (c ? c + " " : "") + (M ? M.price(r, x) : num(x)) : "–");
    const PRICE = `<span class="pill pill-price">Price only</span>`, TOTAL = `<span class="pill pill-total">${L("Total return (incl. dividends)", "Price and dividends together")}</span>`;
    const VALUE = `<span class="pill pill-value">${L("Intrinsic value (multi-year)", "Worth (over many years)")}</span>`;
    const row = (name, x, badge, note) => `<tr><td><b>${name}</b></td><td>${badge}</td><td class="num">${P(x)}</td><td class="num">${pct(x / p - 1, 0, true)}</td><td class="small muted">${note}</td></tr>`;
    const f1 = ((raw || r).fair_value || {}).value, f2 = ((raw || r).fair_value_growth || {}).value;
    const dy = fc.dividend_yield, etr = fc.expected_total_return, np = num(fc.n_paths || 20000, 0), dv = isNum(dy) && dy > 0 ? pct(dy, 1) : null, silent = M.dividends(r).status === "unknown", ep = pct(fc.expected_price_return, 0, true);
    return `<h3>${L("Bear, base and bull scenarios (12 months)", "Bad, middle and good case in a year")}</h3>
      <div style="overflow:auto"><table class="small stack"><thead><tr><th>${L("Scenario", "Case")}</th><th>${L("Basis", "What it counts")}</th><th>Price</th><th>${L("vs last close", "Compared with the last closing price")}</th><th>${L("Definition", "What it means")}</th></tr></thead><tbody>
      ${row(`🐻 ${L("Bear", "Bad (bear)")}`, q["0.1"], PRICE, L("10th percentile: 10% probability of a lower price", "1 in 10 chance of ending lower than this"))}
      ${row(`📍 ${L("Base", "Middle (base)")}`, q["0.5"], PRICE, L("median: 50% probability of a higher and of a lower price", "half the time it ends higher, half the time lower (50% each)"))}
      ${row(`🐂 ${L("Bull", "Good (bull)")}`, q["0.9"], PRICE, L("90th percentile: 10% probability of a higher price", "1 in 10 chance of ending higher than this"))}
      ${isNum(etr) ? `<tr><td><b>${L("Expected total return", "Average result")}</b></td><td>${TOTAL}</td><td class="num">–</td><td class="num">${pct(etr, 0, true)}</td><td class="small muted">${L(`mean of all simulated paths: price ${ep}${dv ? ` plus dividends of about ${dv}` : silent ? "; its dividends are not known, so none are counted" : ""}`, `the average of all the possible futures we simulated: price ${ep}${dv ? `, plus dividends of about ${dv}` : silent ? "; we don't know its dividends, so we count none" : ""}`)}</td></tr>` : ""}
      ${isNum(f1) ? row(L("Fair value (Cautious)", "Worth (Cautious method)"), f1, VALUE, L("intrinsic value on conservative assumptions", "what one share of the business is worth if we are careful")) : ""}
      ${isNum(f2) && f2 !== f1 ? row(L("Fair value (Growth-friendly)", "Worth (Growth-friendly method)"), f2, VALUE, L("intrinsic value if recent growth persists for 5 years", "what it is worth if its recent growth lasts 5 years")) : ""}
      </tbody></table></div>
      ${isNum(f1) || isNum(f2) ? L.p(`<b>Why fair value and the 1-year scenarios can diverge:</b> fair value estimates what the business is worth from its cash flows over many years; the bear, base and bull rows show where the price may stand in 12 months, from ${np} simulated paths of this stock's own price behavior. Prices can remain far below (or above) fair value for years, so a large gap says little about the next 12 months.${isNum(dy) && dy > 0.01 ? ` The 1-year scenarios exclude dividends (about ${dv} a year here), which is why the expected total return${isNum(etr) ? ` (${pct(etr, 0, true)})` : ""} can be positive while the base case is below the last close.` : ""}`,
        `<b>Why the "worth" rows and the 1-year cases can disagree:</b> the "worth" rows estimate what the business is worth from the cash it can make over many years. The bad, middle and good rows show where the price may be in 12 months: a computer played out ${np} possible futures from how this stock's price has behaved. A price can stay far below (or above) what the business is worth for years, so a big gap says little about the next 12 months.${isNum(dy) && dy > 0.01 ? ` The 1-year cases are the price alone. Dividends (about ${dv} a year here) come on top, which is why the average result${isNum(etr) ? ` (${pct(etr, 0, true)})` : ""} can be a gain while the middle case is below the last closing price.` : ""}`, "small") : ""}
      ${L.p("Professionals set out bear, base and bull cases before investing; here the probabilities are measured from simulations, not guessed.", "Pros write down a bad, a middle and a good case before they buy; here the chances are measured with simulations, not guessed.", "small muted")}`;
  }

  function triggers(r, raw) {
    const st = r.short_term || {}, h21 = ((st.horizons || {})["21"] || {}).price_quantiles || {}, c = r.currency;
    const f1 = ((raw || r).fair_value || {}).value, f2 = ((raw || r).fair_value_growth || {}).value;
    const lc = (r.financials || {}).latest_change || {};
    const t = [], M = window.METRICS;
    const money = (x, cc) => (isNum(x) ? (cc ? cc + " " : "") + (M ? M.price(r, x) : num(x)) : "–");   // this stock's price decimals
    const sym = esc(r.symbol), px = money(r.price, c);
    if (isNum(h21["0.05"])) { const x = money(h21["0.05"], c); t.push(L(`A close below <b>${x}</b> within a month would be a 1-in-20 decline for ${sym}, suggesting that new information has emerged. Reassess the thesis before adding.`, `If it closes below <b>${x}</b> within a month, that would be a 1-in-20 fall for ${sym}: a sign that something new is happening. Check again why you own it before you buy more.`)); }
    if (st.next_results_date) { const dt = esc(window.METRICS.day(st.next_results_date)), g = pct(lc.rev_growth, 0, true); t.push(L(`Results around <b>${dt}</b>: ${isNum(lc.rev_growth) ? `latest reported revenue growth was ${g} year on year` : "the latest report had no year-on-year revenue figure on file"}. A clear deceleration would weaken the growth case; a clear acceleration would strengthen it.`, `Results around <b>${dt}</b>: ${isNum(lc.rev_growth) ? `last time, sales were ${g} compared with a year earlier` : "we have no sales figure from the last report to compare with a year earlier"}. If growth clearly slows down, the reason to own it for growth gets weaker; if it clearly speeds up, stronger.`)); }
    const lo = [f1, f2].filter(isNum), hi = lo.length ? Math.max(...lo) : NaN, low = lo.length ? Math.min(...lo) : NaN;
    if (isNum(hi) && r.price > hi) t.push(L(`The price (${px}) is above even the highest fair-value estimate (${money(hi, c)}): a purchase needs a rationale that the figures do not yet show.`, `The price (${px}) is above even our friendliest estimate of what a share is worth (${money(hi, c)}): to buy it, you need a reason that the numbers don't show yet.`));
    // a value of more than 3 times the price leaves no margin of safety: it is not believed (site/metrics.js)
    const wild = isNum(low) && M.notBelieved({ price: r.price, fair_value: { value: low } });
    if (wild) t.push(L(`The price (${px}) is below even the most conservative fair-value estimate (${money(low, c)}). ${M.wildWhy(r)[0]}.`, `The price (${px}) is below even our most careful estimate of what a share is worth (${money(low, c)}). ${M.wildWhy(r)[1]}.`));
    else if (isNum(low) && r.price < low) t.push(L(`The price (${px}) is below even the most conservative fair-value estimate (${money(low, c)}): if the fundamentals are intact, that is a margin of safety.`, `The price (${px}) is below even our most careful estimate of what a share is worth (${money(low, c)}): if nothing is broken in the business, that leaves room for mistakes (a margin of safety).`));
    if (!t.length) return "";
    return `<h3>What would change the view</h3><ul class="small">${t.map((x) => `<li>${x}</li>`).join("")}</ul>
      ${L.p("Professionals define in advance what would invalidate their thesis, so that a falling price does not turn into hope.", "Professionals write down in advance what would prove them wrong, so a falling price doesn't turn into hoping.", "small muted")}`;
  }

  async function stockCard(el, r, raw) {
    if (!el || !r) return;
    if (r.is_etf) { el.innerHTML = `<div class="card"><h2>🧑‍💼 ${L("Professional review", "How a pro would check it")}</h2>${scenarioBox(r, raw)}${triggers(r, raw)}<p class="small muted">${L("The company-level checks (growth, earnings, leverage, accounting) do not apply to a fund.", "The company checks (growth, profits, debt, accounts) don't fit a fund.")} <a href="#/pro">${L("Think like a pro →", "How professionals think →")}</a></p></div>`; return; }
    const cs = checks(r, raw), t = tally(cs);
    el.innerHTML = `<div class="card"><h2>🧑‍💼 ${L(`Professional checklist: ${esc(r.symbol)}`, `How a pro would check ${esc(r.symbol)}`)}</h2>
      <p class="small">${L("The questions asked by professional analysts and fund managers, answered with this site's data.", "The questions that professional analysts and fund managers ask, answered with this site's numbers.")} ${tallyText(t)}</p>
      ${r.business_model === LEASING ? `<p class="small"><span class="pill pill-warn">${L("Leasing/financing business", "Rents things out or lends money")}</span> ${L("Its assets are mostly ships, aircraft or lease receivables financed with debt. Formulas calibrated on manufacturers (Altman Z, Beneish M) misinterpret that structure and are not used here.", "It mostly owns ships, planes or rent that others still owe it, bought with borrowed money. Tests made for factories (Altman Z, Beneish M) misread that, so we don't use them here.")}</p>` : ""}
      <div style="overflow:auto"><table class="small pro-table"><thead><tr><th></th><th>${L("Check", "Question")}</th><th>${esc(r.symbol)}</th></tr></thead><tbody>
      ${cs.map((x) => `<tr><td>${mark(x.m)}</td><td><b>${L(x.pq, x.q)}</b><details><summary class="muted">${L("rationale", "why pros ask this")}</summary><div class="muted">${x.why}</div></details></td><td>${x.v}</td></tr>`).join("")}
      <tr id="pro-experts-row"><td>${mark("info")}</td><td><b>${L("Expert calls, weighted by track record", "What do the experts say, and how often have they been right?")}</b></td><td class="muted">Loading…</td></tr>
      </tbody></table></div>
      ${scenarioBox(r, raw)}${triggers(r, raw)}
      <p class="small muted">${L("The checklist uses the same data as the score and does not change the rating. ✅ passes, ❌ fails, ➖ intermediate, ℹ️ for information. “Insufficient data” and “Not applicable” are never counted as passes.", "The checklist uses the same numbers as the score; it doesn't change the rating. ✅ passes, ❌ fails, ➖ in between, ℹ️ just for information. \"Not enough data\" and \"Doesn't apply\" are never counted as passes.")} <a href="#/pro">${L("Rationale for these checks, and evidence on following experts →", "Why these questions, and should you follow the experts? →")}</a></p></div>`;
    const d = window.EXPERTS && window.EXPERTS.load ? await window.EXPERTS.load() : null;
    const s = ((d || {}).securities || {})[r.id], c = (s || {}).consensus || {}, rowEl = document.getElementById("pro-experts-row");
    if (!rowEl) return;
    const cell = rowEl.children[2], days = (d || {}).recent_days || 30;
    cell.classList.remove("muted");
    if (!s) { cell.innerHTML = L(`No mentions in the tracked YouTube channels or newsrooms in the last ${days} days`, `None of the YouTube channels or newsrooms we follow mentioned it in the last ${days} days`); return; }
    if (!c.n_calls) { const fs = (k) => s.factors.map((f) => factorName(f, k)).join(", "), nv = `${s.n_videos} time${s.n_videos === 1 ? "" : "s"}`, has = (s.factors || []).length;
      cell.innerHTML = L(`Mentioned ${nv} in the last ${days} days, without a buy or sell call${has ? `; topics: ${fs(0)}` : ""}`, `Mentioned ${nv} in the last ${days} days, but nobody said to buy or sell it${has ? `; they talked about ${fs(1)}` : ""}`); return; }
    const up = (c.calls || []).filter((x) => x.tone === "positive").length, down = (c.calls || []).filter((x) => x.tone === "negative").length;
    const ns = `${c.n_calls} source${c.n_calls === 1 ? "" : "s"}`, ps = `${c.proven_sources} source${c.proven_sources === 1 ? "" : "s"}`;
    cell.innerHTML = `${L(`${ns} with a call (${up} 👍, ${down} 👎; only each source's latest call is counted).`, `${ns} said to buy or sell (${up} 👍, ${down} 👎; we count only the latest call of each source).`)} ${c.proven_sources
      ? L(`Weighted by each source's measured accuracy: <b>${pct(c.p_beat_market, 0)}</b> probability of outperforming the market over the next month (${ps} with 10 or more evaluated calls).`, `Counting more the sources that were right more often: a <b>${pct(c.p_beat_market, 0)}</b> chance that it does better than the market over the next month (${ps} with 10 or more calls we could check).`)
      : L("None of these sources has 20 evaluated calls yet, so their calls do not move the probability from 50%: <b>unproven</b>.", "None of these sources has 20 calls that we could check yet, so their calls don't move the odds away from 50%: <b>not proven yet</b>.")} <a href="#/experts">Details</a>`;
  }

  // ------------------------------------------------------------------------------------------ the page
  // the topics counted in the archive (labels: engine, experts.json), with an everyday version
  const FACTOR_NAMES = { results: "Results, earnings & guidance", growth: "Growth & demand", valuation: "Valuation & price targets", profitability: "Profit margins & cash flow", theme: "Big themes (AI, chips, EVs, crypto…)", macro: "Economy, interest rates & policy", competition: "Competition & moat", management: "Management & strategy", capital_return: "Dividends & buybacks", balance_sheet: "Debt & balance sheet", price_action: "Price moves & charts", analyst_calls: "Analyst ratings & targets", risk: "Risks, regulation & lawsuits", deals: "Deals, takeovers & listings", sentiment: "Investor mood & bubbles" };
  const FACTOR_PLAIN = { theme: "Big themes (AI, chips, electric cars, crypto…)", management: "Its managers and their plans", price_action: "Price moves and charts", results: "Results, profits and the company's own forecasts", deals: "Deals, takeovers and new listings",
    macro: "The economy, interest rates and government policy", risk: "Risks, rules and lawsuits", growth: "Growth and demand", analyst_calls: "Analysts' ratings and target prices", valuation: "Whether it is cheap or expensive, and target prices",
    competition: "Competitors, and how well it is protected from them", sentiment: "Investors' mood, and bubbles", capital_return: "Dividends and buying back its own shares", balance_sheet: "Debt, and what it owns and owes", profitability: "How much of its sales it keeps as profit and cash" };
  const factorName = (k, plain) => { const x = plain ? FACTOR_PLAIN[k] || FACTOR_NAMES[k] || k : FACTOR_NAMES[k] || k; return esc(x.charAt(0).toLowerCase() + x.slice(1)); };
  // key, the two names, what research found and where this site checks it (each as [professional, plain])
  const RESEARCH = [
    ["results", ["Earnings surprises", "Surprising results"], [`Post-earnings announcement drift: prices continue to drift for weeks after a large earnings surprise (${cite("bt")}).`, `When results are much better or worse than expected, the price keeps moving the same way for weeks (${cite("bt")}).`],
      ["Earnings-surprise signal in the short-term models; results dates and results-day risk on every stock page.", "The short-term forecasts use how surprising the latest results were; every stock page shows the results date and the risk on that day."]],
    ["valuation", ["Valuation", "Whether it is cheap or expensive"], [`Undervalued stocks (by book value or earnings) have outperformed expensive ones over long periods (${cite("ff")}), with extended periods of underperformance.`, `Cheap stocks (compared with what the company owns or earns) have done better than expensive ones over long periods (${cite("ff")}), with long stretches in between when they did worse.`],
      ["Two value methods, five models, measured relative to the median stock; growth implied by the price.", "Two ways to value a company, five formulas, compared with the typical stock; and how much growth the price already expects."]],
    ["profitability", ["Profitability and quality", "Good profits and a healthy business"], [`More profitable companies have delivered higher returns (${cite("nm")}); improving fundamentals outperform deteriorating ones (${cite("pio")}).`, `Shares of more profitable companies have earned more (${cite("nm")}); companies that are getting better beat those getting worse (${cite("pio")}).`],
      ["Quality component of the score; ROIC vs cost of capital; Piotroski F-score.", "The financial-health part of the score; what it earns on its money compared with what that money costs; the 9 health tests (Piotroski F-score)."]],
    ["price_action", ["Momentum (price trend)", "Momentum (the price trend)"], [`Past-year winners tended to continue outperforming for 3 to 12 months (${cite("jt")}). Short-term moves (days) tend to reverse partially.`, `Stocks that rose most over the last year tended to keep doing better for 3 to 12 months (${cite("jt")}). Moves over a few days tend to be partly undone.`],
      ["Momentum and trend in the score; the 50- and 200-day moving averages; reversal signals in the short-term models.", "The trend part of the score; average prices of the last 50 and 200 days; signs in the short-term forecasts that a move will be undone."]],
    ["balance_sheet", ["Leverage and distress", "Debt and money trouble"], [`Companies close to distress have earned poor returns (${cite("chs")}).`, `Shares of companies close to money trouble have done badly (${cite("chs")}).`],
      ["Altman Z-score, Merton distance to default and red flags.", "Two tests of how close it is to failing (Altman Z-score, Merton distance to default), and the red flags."]],
    ["capital_return", ["Share issuance and buybacks", "Making new shares, or buying them back"], [`Heavy share issuers have underperformed, companies repurchasing shares have outperformed (${cite("pw")}).`, `Companies that make many new shares have done worse, those that buy back their own shares better (${cite("pw")}).`],
      ["Net share issuance signal; the checklist's dilution check.", "How much its number of shares changed; the checklist's question about your slice of the company."]],
    ["theme", ["Popular themes and attention", "Hot themes that everybody talks about"], [`Individual investors buy attention-grabbing stocks heavily and subsequently earn less on them (${cite("glitter")}).`, `Ordinary investors rush into stocks that catch their eye, and then earn less on them (${cite("glitter")}).`],
      ["No score contribution from media attention; the YouTube &amp; news page shows whether the data agree.", "A stock gets no points for being talked about; the YouTube &amp; news page shows whether the numbers agree."]],
    ["analyst_calls", ["Analyst rating changes", "Analysts changing their rating"], [`Rating changes move prices; post-downgrade drift lasts for months (${cite("womack")}), but TV calls are priced in within a minute (${cite("busse")}).`, `Prices move when analysts change a rating, and keep falling for months after a cut (${cite("womack")}). But a tip on TV is already in the price within a minute (${cite("busse")}).`],
      ["Calls archived verbatim and evaluated against the market after 1 and 3 months.", "We save every call in its exact words and check it against the market after 1 and 3 months."]],
  ];

  function factorTable(t, d) {
    const rows = (t || {}).factors || [];
    if (!rows.length) return `<p class="small muted">${L("No mentions archived yet.", "No mentions saved yet.")}</p>`;
    const max = Math.max(...rows.map((x) => x.share));
    const E = window.EXPERTS || {};
    return `<div style="overflow:auto"><table class="small"><thead><tr><th>${L("Topic", "What they talk about")}</th><th>${L("Share of videos and articles", "Part of all videos and articles")}</th><th>Stocks</th><th>${L("Latest example (verbatim)", "Latest example (exact words)")}</th></tr></thead><tbody>
      ${rows.map((x) => {
        const e = (x.examples || [])[0];
        const v = e ? { evidence: e.quote || e.title, words: e.words, kind: e.kind, url: e.url, title: e.title } : null;
        return `<tr><td><b>${L(esc(x.label), esc(FACTOR_PLAIN[x.key] || x.label))}</b></td><td><div class="bar"><span style="width:${(100 * x.share / max).toFixed(0)}%"></span></div>${pct(x.share, 0)} <span class="muted">(${x.n_items})</span></td><td class="num">${x.n_securities}</td>
          <td>${v ? `${E.srcIcon ? E.srcIcon(v) : ""} <b>${esc(e.channel)}</b>, ${esc(window.METRICS.day(e.published))}: ${E.vlink ? E.vlink(v) : esc(e.title)}${E.exactQuote ? E.exactQuote(v) : ""}` : ""}</td></tr>`;
      }).join("")}</tbody></table></div>`;
  }

  async function page(app) {
    const d = window.EXPERTS && window.EXPERTS.load ? await window.EXPERTS.load() : {};
    const f = (d || {}).factors || {}, rec = (f.recent || {}), all = (f.all || {});
    (rec.factors || []).concat(all.factors || []).forEach((x) => { FACTOR_NAMES[x.key] = x.label; });
    const share = (k, t) => ((t.factors || []).find((x) => x.key === k) || {}).share || 0;
    const T = all.n_items ? all : rec;
    const grp = T.groups || {}, attention = grp.attention, evidence = grp.research;
    const top = (T.factors || []).slice(0, 4).map((x) => x.key), names = (k) => top.map((x) => factorName(x, k)).join(k ? "; " : ", ");
    const days = (d || {}).recent_days || 30, nCh = ((d || {}).channels || []).length || "tracked", ev = pct(evidence, 0), at = pct(attention, 0);
    const li = (pro, plain) => L.li(pro, plain);
    app.innerHTML = `
      <div class="card">
        ${L.p(`What do professional investors and the financial media actually focus on? Should their views be followed? And how can their methods be applied? This page answers with data: the topics covered by the ${nCh} YouTube channels and newsrooms on the <a href="#/experts">YouTube &amp; news</a> page, published research on relying on expert opinion, and the professional checklist applied on every stock page with this site's data.`,
          `What do professional investors and the financial news actually look at? Should you follow them? And how can you use their skills yourself? This page answers with data: what the ${nCh} YouTube channels and newsrooms on the <a href="#/experts">YouTube &amp; news</a> page talk about, what published research says about relying on them, and the professionals' own checklist, which every stock page fills in with this site's numbers.`)}
        <div class="plain small"><b>${L("Summary", "The short answers")}.</b>
        <ol>
          ${li(`<b>Topics covered:</b> ${top.length ? `mostly ${names(0)}` : "the tally starts with the first archived mentions"}.${isNum(evidence) && isNum(attention) ? ` Valuation, profit margins, leverage and share buybacks, the factors with the strongest research evidence, appear in only ${ev} of the videos and articles, against ${at} for popular themes, management interviews, price moves, sentiment or deals.` : ""}`,
            `<b>What they talk about:</b> ${top.length ? `mostly ${names(1)}` : "the count starts with the first saved mentions"}.${isNum(evidence) && isNum(attention) ? ` The things that research says matter most (whether a stock is cheap, how much profit it keeps, its debt, buying back its own shares) come up in only ${ev} of the videos and articles. Big themes, interviews with managers, price moves, mood or deals come up in ${at}.` : ""}`)}
          ${li("<b>Should they be relied on?</b> For information and ideas, yes. As trading signals, no: by the time a call reaches television or the news, it is priced in within minutes; analysts' price targets are met at the end of the year only about 38% of the time; most active funds underperform their index; most finfluencers show no skill. Rating <i>changes</i>, especially downgrades, do carry information.",
            "<b>Should you rely on them?</b> For information and ideas, yes. To decide when to buy or sell, no: once a tip is on TV or in the news, the price has already moved within minutes; analysts' target prices are reached at the end of the year only about 38% of the time; most funds run by professionals do worse than a simple index fund; most people who give money tips on social media have no skill. When analysts <i>change</i> a rating, especially when they lower it, that does tell you something.")}
          ${li("<b>What distinguishes professionals</b> is their process, not their predictions: they read the filings, value a business by several methods, ask what the price already assumes, set out bear and bull cases, size positions by risk and keep score. That process is applied on every stock page here, identically for every stock.",
            "<b>What makes pros good</b> is the way they work, not their predictions: they read the reports, work out what a business is worth in several ways, ask what the price already expects, write down a bad and a good case, decide how much to buy from how much they could lose, and keep score. You find those steps on every stock page here, done the same way for every stock.")}
        </ol></div></div>

      <div class="card"><h2>${L("What professionals discuss", "What the pros talk about")}</h2>
        ${L.p("Counted from the verbatim text archived with every stock mention (video titles and descriptions, news headlines and summaries) using fixed keyword lists in English and Chinese, not AI. Each video or article counts once per topic and can cover several topics.", "We count topics in the exact words saved with every mention of a stock (video titles and descriptions, news headlines and summaries), with fixed word lists in English and Chinese, not AI. Each video or article counts once for a topic; it can be about several topics.", "small")}
        <h3>${L(`Last ${days} days (${rec.n_items || 0} videos and articles)`, `Last ${days} days (${rec.n_items || 0} videos and articles)`)}</h3>${factorTable(rec, d)}
        ${all.n_items ? `<details><summary class="small">${L(`Since the start of the archive (${all.n_items} videos and articles, since ${esc(window.METRICS.day((d || {}).archive_since) || "–")})`, `Since we started saving them (${all.n_items} videos and articles, since ${esc(window.METRICS.day((d || {}).archive_since) || "–")})`)}</summary>${factorTable(all, d)}</details>` : ""}
        ${L.p("This measures media coverage, not importance: media select what attracts attention. The next table shows which factors research has found to predict returns.", "Read it as \"what gets talked about\", not \"what matters\": the media pick what catches people's attention. The next table shows what research found really helps to predict returns.", "small muted")}</div>

      <div class="card"><h2>What actually predicts returns</h2>
        <div style="overflow:auto"><table class="small stack"><thead><tr><th>${L("Factor", "What to look at")}</th><th>${L("Frequency of professional mentions", "How often the pros mention it")}</th><th>${L("Research evidence", "What research found")}</th><th>${L("Implementation on this site", "Where this site checks it")}</th></tr></thead><tbody>
        ${RESEARCH.map(([k, name, found, site]) => `<tr><td><b>${L(...name)}</b></td><td class="num">${T.n_items ? pct(share(k, T), 0) : "–"}</td><td>${L(...found)}</td><td>${L(...site)}</td></tr>`).join("")}
        </tbody></table></div>
        ${L.p("All of these effects are averages across thousands of stocks and many years. They are real but small for any single stock, and some have weakened since publication.", "All of these are averages over thousands of stocks and many years. They are real, but small for any single stock, and some have become weaker since they were published.", "small muted")}</div>

      <div class="card"><h2>${L("Reliability of expert opinion", "Should you rely on the experts?")}</h2>
        <h3>${L("Evidence in favor", "What helps")}</h3><ul class="small">
          ${li(`<b>Rating changes carry information.</b> After analyst upgrades, stocks outperformed the market by about 2.4% over one month; after downgrades to sell, they underperformed by about 9% over six months (${cite("womack")}).`, `<b>A changed rating tells you something.</b> After analysts raised their rating of a stock, it did about 2.4% better than the market over a month; after they cut it to "sell", it did about 9% worse over six months (${cite("womack")}).`)}
          ${li(`<b>Crowds of informed contributors</b> on Seeking Alpha predicted returns and earnings surprises, mainly through the negative tone of their articles (${cite("sa")}).`, `<b>Many informed writers together</b>, on the website Seeking Alpha, predicted returns and surprising results, mainly through their negative words (${cite("sa")}).`)}
          ${li("<b>Experts provide context.</b> Interviews and research videos are an inexpensive way to understand a business, its competitors and its risks. That is why this site archives them verbatim.", "<b>Experts explain things.</b> Interviews and research videos are the cheapest way to understand a business, its competitors and its risks. That's why this site saves them with their exact words.")}</ul>
        <h3>${L("Evidence against", "What doesn't")}</h3><ul class="small">
          ${li(`<b>Information is priced in before publication reaches the public.</b> Stocks recommended on CNBC moved within seconds and fully within a minute (${cite("busse")}); Jim Cramer's picks jumped overnight and then reversed the gain over the following weeks (${cite("cramer")}).`, `<b>The price moves before you can act.</b> Stocks recommended on the TV channel CNBC moved within seconds, and fully within a minute (${cite("busse")}); the picks of TV host Jim Cramer jumped overnight and then lost that gain over the following weeks (${cite("cramer")}).`)}
          ${li(`<b>Following ratings does not cover its costs.</b> Buying the most highly recommended stocks earned more than 4% a year before costs, but no reliable excess return after transaction costs (${cite("barber01")}).`, `<b>Following ratings doesn't pay for its costs.</b> Buying the stocks that analysts liked most earned more than 4% a year extra before trading costs, but nothing you could count on after those costs (${cite("barber01")}).`)}
          ${li(`<b>Price targets are optimistic.</b> 12-month targets were met at the end of the year only 38% of the time (64% at some point during it), and implied returns 15 percentage points higher than realized (${cite("bbh")}).`, `<b>Target prices are too hopeful.</b> The price analysts expected after 12 months was reached at the end of the year only 38% of the time (64% at some point during the year), and the targets promised returns 15 points higher than what really happened (${cite("bbh")}).`)}
          ${li(`<b>Analysts favor glamour stocks</b> (high growth, strong momentum) (${cite("jkkl")}), and their ratings are positively biased, especially when their bank has a business relationship with the company; small investors take them at face value and lose as a result (${cite("malm")}).`, `<b>Analysts like fashionable stocks</b> (fast growth, a rising price) (${cite("jkkl")}). Their ratings also lean positive, especially when their bank does business with the company; small investors take the ratings literally and lose by it (${cite("malm")}).`)}
          ${li(`<b>Most finfluencers show no skill.</b> On StockTwits, about 28% showed skill, 16% none and 56% performed worse than chance, and the unskilled had more followers (${cite("finfl")}).`, `<b>Most people who give money tips on social media have no skill.</b> On the website StockTwits, about 28% had skill, 16% had none, and 56% did worse than guessing. The ones without skill had more followers (${cite("finfl")}).`)}
          ${li(`<b>Professional fund managers mostly underperform the index.</b> In 2025, 79% of US large-cap funds lagged the S&amp;P 500 (${cite("spiva")}); over the 15 years to 2024, there was no fund category in which most managers beat their index.`, `<b>Professional fund managers mostly do worse than a simple index.</b> In 2025, 79% of US funds that pick large companies did worse than the S&amp;P 500, the index of about 500 big US companies (${cite("spiva")}). Over the 15 years to 2024, there was no type of fund where most managers beat their index.`)}
          ${li(`<b>Day trading is rarely profitable.</b> Fewer than 1% of Taiwan's day traders earned reliable profits after fees (${cite("blo")}); 97% of Brazilian individuals who day-traded futures for more than 300 days lost money (${cite("brazil")}).`, `<b>Buying and selling within the same day rarely works.</b> Fewer than 1% of Taiwan's day traders made steady profits after fees (${cite("blo")}); 97% of the Brazilians who day-traded futures (contracts on a later price) for more than 300 days lost money (${cite("brazil")}).`)}</ul>
        ${L.p("<b>Conclusion:</b> use experts for information and ideas, test every idea against the data, and give additional weight only to sources with a proven record. This site does the last part automatically: every buy or sell call is archived and evaluated against the market after 1 and 3 months, and on each stock page the calls are combined, weighted by each source's measured accuracy (sources start at 50%, equivalent to 20 prior calls with half correct, so a few lucky calls carry little weight).",
          "<b>So:</b> use experts for information and ideas, check every idea against the numbers, and trust a source more only when it has proved itself. This site does the last part for you: it saves every buy or sell call and checks it against the market after 1 and 3 months. On each stock page the calls are put together, and sources that were right more often count more. Every source starts at 50%, as if it had made 20 calls and got half right, so a few lucky calls don't count for much.", "small")}</div>

      <div class="card"><h2>${L("Professional strengths and common errors", "Why pros are good, and where they slip")}</h2>
        <div class="grid g2"><div><h3>${L("Strengths", "Their skills")}</h3><ol class="small">
          ${li("<b>They read primary sources</b> (annual reports, results, regulatory filings), not summaries.", "<b>They read the company's own documents</b> (yearly reports, results, official filings), not summaries.")}
          ${li("<b>They value a business by several methods</b> (cash flow, earnings power, peers) and distrust any single figure.", "<b>They work out what a business is worth in several ways</b> (from its cash, from its profits, from similar companies) and don't trust any single number.")}
          ${li("<b>They ask what is priced in</b>: the growth the price already assumes.", "<b>They ask what the price already expects</b>: how much growth you are already paying for.")}
          ${li("<b>They think in scenarios</b>: bear, base and bull cases with approximate probabilities.", "<b>They think in several possible futures</b>: a bad, a middle and a good case, with rough chances.")}
          ${li("<b>They use checklists</b>, so that a compelling narrative cannot bypass a step.", "<b>They use checklists</b>, so a good story can't make them skip a step.")}
          ${li("<b>They plan around events</b> such as results dates.", "<b>They plan around events</b>, such as the day a company reports its results.")}
          ${li("<b>They size positions by risk</b>, and define in advance what would invalidate the thesis.", "<b>They decide how much to buy from how much they could lose</b>, and decide in advance what would prove them wrong.")}
          ${li("<b>They keep score</b> and discard methods and sources that do not work.", "<b>They keep score</b>, and drop methods and sources that don't work.")}</ol></div>
        <div><h3>${L("Common errors", "Where they slip")}</h3><ol class="small">
          ${li("<b>Incentives:</b> banks seek deals and trading volume; television and YouTube seek viewers.", "<b>What they are paid for:</b> banks want deals and trading; TV and YouTube want viewers.")}
          ${li("<b>Herding:</b> being wrong with the consensus carries less career risk than being wrong alone.", "<b>Following the crowd:</b> being wrong together with everyone is safer for a career than being wrong alone.")}
          ${li("<b>Optimism and overconfidence:</b> targets too high, ranges too narrow.", "<b>Too hopeful and too sure:</b> their targets are too high and their ranges too narrow.")}
          ${li("<b>Narratives over base rates:</b> an exciting theme obscures how often such stories disappoint.", "<b>Good stories instead of past odds:</b> an exciting theme makes people forget how often such stories disappoint.")}
          ${li("<b>Speed:</b> by the time a view is published, the market has usually acted on it.", "<b>Speed:</b> once you hear a view, the market has usually already acted on it.")}
          ${li("<b>Costs:</b> transaction costs often exceed the value of short-term views.", "<b>Costs:</b> trading often costs more than most short-term views are worth.")}</ol></div></div></div>

      <div class="card"><h2>${L("How this site applies and extends professional practice", "How this site copies the pros, and tries to do better")}</h2>
        <div style="overflow:auto"><table class="small stack"><thead><tr><th>Skill</th><th>${L("Implementation", "What this site does")}</th><th>${L("Intended improvement on professional practice", "Where it tries to do better than the pros")}</th></tr></thead><tbody>
          ${[[["Read primary sources", "Read the company's own documents"], ["Processes SEC and HKEX filings nightly", "Reads the official company filings in the US (SEC) and Hong Kong (HKEX) every night"], ["Every company, every night, by the same rules; gaps are shown and never filled with guesses", "Every company, every night, with the same rules; when something is missing we show the gap and never guess"]],
            [["Value by several methods", "Work out the worth in several ways"], ["Cash flow (DCF), residual income, peer multiples and dividends; two value methods", "From its future cash (DCF), from its profits above what investors require (residual income), from the prices of similar companies, and from its dividends; two value methods"], ["Implausible models excluded by rule; measured relative to the median stock, so that current interest rates do not make everything appear expensive", "Results that can't be right are left out by a fixed rule; compared with the typical stock, so today's interest rates don't make everything look expensive"]],
            [["Ask what is priced in", "Ask what the price already expects"], ["“Growth implied by the price” (reverse DCF) on each stock page", "The question \"What growth does the price already assume?\" (reverse DCF) on each stock page"], ["The same model is run forwards and backwards, so the two figures are directly comparable", "The same formula is run forwards and backwards, so you can compare the two numbers directly"]],
            [["Think in scenarios", "Think in several possible futures"], ["Bear, base and bull cases from 20,000 simulated paths", "A bad, a middle and a good case from 20,000 futures played out by a computer"], ["Probabilities measured from the stock's own behavior, with ranges tested against realized outcomes", "The chances are measured from how the stock really behaved, and the ranges are checked against what happened"]],
            [["Use a checklist", "Use a checklist"], ["“Professional checklist” on every stock page", "\"How a pro would check it\" on every stock page"], ["Applied identically to every stock, without favorites", "Every stock gets the same questions, with no favorites"]],
            [["Plan around events", "Plan around events"], ["Next results date and typical results-day move", "The date of the next results, and how much the stock moves on such days"], ["Measured from the stock's own past results days", "Measured from the stock's own past results days"]],
            [["Size by risk; define exit conditions", "Buy by how much you could lose; know when you're wrong"], ["“Position size”, the Invest page and “What would change the view”", "\"How much to buy?\", the Invest page and \"What would change the view\""], ["Position sizes from measured tail losses (expected shortfall), net of costs", "The amounts come from measured worst cases (the average loss in very bad years, called expected shortfall), after costs"]],
            [["Keep score", "Keep score"], ["Track record page; expert calls evaluated after 1 and 3 months", "The Track record page; we check the experts' calls after 1 and 3 months"], ["Every model tested on years it had not seen; sources weighted by measured accuracy", "Every model is tested on years it had not seen; sources that were right more often count more"]],
          ].map((r3) => `<tr>${r3.map((x) => `<td>${L(...x)}</td>`).join("")}</tr>`).join("")}
        </tbody></table></div>
        ${L.p("Any stock page shows the checklist with that company's figures. This is an educational model, not investment advice.", "Open any stock page to see the checklist with that company's numbers. This is a model for learning, not investment advice.", "small muted")}</div>`;
  }

  window.PRO = { page, stockCard, checks, tally, tallyText };
})();
