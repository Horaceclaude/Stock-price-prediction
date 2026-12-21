/* Plain-language layer for readers who are new to investing. */
(function () {
  "use strict";
  const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const isNum = (x) => typeof x === "number" && isFinite(x);
  const pct0 = (x) => isNum(x) ? Math.round(x * 100) + "%" : "–";
  const money = (x, c) => isNum(x) ? c + " " + x.toLocaleString(undefined, { minimumFractionDigits: x < 1000 ? 2 : 0, maximumFractionDigits: x < 1000 ? 2 : 0 }) : "–";

  const GLOSSARY = {
    share: ["Share (stock)", "A small piece of ownership in a company. Its price goes up and down every trading day as people buy and sell."],
    dividend: ["Dividend", "Cash a company pays its shareholders out of profit, usually once or twice a year."],
    total_return: ["Total return", "Everything you gain from holding a share: the change in its price plus the dividends you receive."],
    expected_return: ["Expected return", "The average result across thousands of simulated years. Any single real year will be higher or lower."],
    median_price: ["Median target price", "The middle outcome: half of the simulated futures end above this price and half below."],
    range: ["Likely range", "Where the price is likely to be in a year. '80% likely' means 8 out of 10 simulated futures end inside it."],
    cash: ["Cash (risk-free rate)", "What a safe deposit or short government bill pays. Beating cash means earning more than this safe interest."],
    volatility: ["Volatility", "How much the price typically swings in a year. 25% means a typical year's move is about a quarter of the price, up or down."],
    fair_value: ["Fair value", "The model's estimate of what one share is really worth, based on the company's profits, cash and assets."],
    es: ["1-in-100 average loss (expected shortfall)", "The average loss in the worst 1% of simulated years: a measure of how bad a really bad year could be."],
    var: ["1-in-20 loss (value at risk)", "A loss that should only be exceeded in about 1 year out of 20."],
    score: ["Score", "A 0-100 summary of all the checks on the page. Above 60 is good; below 45 is weak."],
    rating: ["Rating", "What the score and the forecast suggest: Strong Buy, Buy, Hold, Reduce or Avoid."],
    confidence: ["Confidence", "How much to trust this page. It depends on how much data was available and how well the model did in its own past tests."],
    coverage: ["Data coverage", "The share of the equations that had enough data for this stock. Missing ones are left out, never guessed."],
    beta: ["Beta", "How strongly the stock follows the whole market: 1 moves with the market, 2 moves twice as much, 0.5 half as much."],
    pe: ["P/E ratio", "Share price divided by one year's profit per share. A P/E of 15 means paying 15 years of today's profit."],
    book_value: ["Book value", "What the company owns minus what it owes, according to its accounts."],
    board_lot: ["Board lot", "In Hong Kong, shares are traded in fixed bundles called board lots, for example 100 or 400 shares."],
    portfolio: ["Portfolio", "All the investments you hold together."],
    diversification: ["Diversification", "Spreading money across many different investments, so one bad one cannot hurt you too much."],
    kelly: ["Kelly formula", "A formula for how much to put into one investment, given its expected gain and its risk. The site uses only a fraction of it, to be safe."],
    monte_carlo: ["Simulation (Monte Carlo)", "Running thousands of random 'what if' versions of the next year to see the whole range of outcomes."],
    risk_profile: ["Risk profile", "How much up and down you can live with. Conservative means small positions, aggressive means larger ones."],
    market_cap: ["Market value (market cap)", "The total value of all the company's shares: share price times number of shares."],
    alpha: ["Alpha", "The extra return the model expects compared with a typical stock that has similar risk."],
    percentile: ["Percentile", "Rank among all stocks in the same market. 90th percentile means better than 90% of them."],
    liquidity: ["Liquidity", "How easily you can buy or sell without moving the price."],
    short_selling: ["Short selling", "Borrowing shares to sell now and buy back later; it makes money if the price falls."],
    insider: ["Insiders", "Directors and senior managers of the company itself."],
    sector: ["Sector", "The kind of business a company is in, for example banks, technology, property or utilities."],
    trading_cost: ["Trading cost", "What you pay to buy and later sell: the gap between buying and selling prices, broker and exchange fees, and for Hong Kong shares 0.1% stamp duty each way (ETFs and REITs are exempt)."],
    spread: ["Bid-ask spread", "The gap between the price buyers offer and the price sellers ask. You lose about this much on every round trip."],
    stamp_duty: ["Stamp duty", "A Hong Kong government tax of 0.1% of the value on every share purchase and every sale. ETFs and REITs don't pay it."],
    etf: ["ETF (exchange-traded fund)", "A fund you buy and sell like a share. One unit holds a whole basket, for example all 500 companies of the S&P 500, gold, or government bonds, so it spreads your money for you."],
    leveraged_etf: ["Leveraged ETF", "A fund that tries to move 2 or 3 times as much as an index, but only for ONE day. Because it resets every day, over weeks or months it can lose money even if the index ends where it started."],
    inverse_etf: ["Inverse ETF", "A fund that tries to move the OPPOSITE way to an index for one day (it gains when the index falls). Like leveraged funds, it resets daily and slowly loses value in choppy markets."],
    volatility_decay: ["Volatility decay", "The slow loss that leveraged and inverse funds suffer from resetting every day: after a fall the fund needs a bigger rise to get back, so ups and downs eat into it."],
    leverage: ["Leverage", "Investing with borrowed money. With 2x leverage you buy twice what your own money could buy, so every gain AND every loss is doubled, and you pay interest on the loan."],
    margin_call: ["Margin call", "When borrowed-money investments fall, your broker demands more money. If you can't pay, it sells your holdings at the low price, locking in the loss."],
    maintenance_margin: ["Maintenance margin", "The smallest share of the position's value that must be your own money. If falls push it below this (often 25-30%), the broker makes a margin call."],
    margin_interest: ["Margin interest", "The interest your broker charges on the money it lends you. It is paid every day you hold, win or lose."],
    overnight_gap: ["Overnight gap", "A jump between one day's closing price and the next day's opening price, often after news. Nobody can trade while the market is closed, so stop-losses and margin calls can't protect you from it."],
    uncertainty: ["Uncertainty", "How sure we can be about the value estimate (Eq 89): it is higher when our value models disagree, when the price is far from the estimate (the market may know of a risk the accounts don't show) and when the price swings a lot. Low, Medium, High, Very high or Extreme; the higher it is, the bigger the discount needed before a share looks cheap (20%, 30%, 40%, 50% or 75%)."],
    margin_of_safety: ["Margin of safety", "Buying only well below your estimate of value, so that if the estimate is too optimistic you are still unlikely to overpay. The idea comes from Benjamin Graham, Warren Buffett's teacher."],
    limit_order: ["Limit order", "An order to buy (or sell) only at your chosen price or better, so you never pay more than you meant to."],
    index_fund: ["Index fund", "A fund that simply holds all the companies in a market index (for example the S&P 500), at very low cost. Most professional funds fail to beat these over 15 years."],
    range_test: ["Accuracy test", "The models were fitted on older data, then asked to forecast days they had not seen. The test counts how often the real move landed inside the ranges they drew."],
    correlation: ["Correlation", "How much two stocks tend to move together. Stocks that move together don't protect each other in a fall."],
    holding_period: ["Holding period", "How long you plan to keep an investment before selling."],
  };

  function term(key, label) {
    const g = GLOSSARY[key];
    if (!g) return esc(label);
    return `<span class="term" tabindex="0" data-tip="${esc(g[1])}">${esc(label || g[0])}</span>`;
  }

  const SECTION_PLAIN = {
    "A. Valuation": "Is the share cheap or expensive compared with what the business earns and owns?",
    "B. Quality & safety": "Is the company financially healthy, and can its accounts be trusted?",
    "C. Profitability & growth": "Does it earn good returns, and can it grow?",
    "D. Momentum & market signals": "What are the price trend, the company's insiders and other investors telling us?",
    "E. Risk": "How bumpy, and how dangerous, is holding it?",
    "F. 1-year forecast": "What does the full model expect over the next year?",
    "A. Trend": "Has the fund's price been rising, and is it near its recent high?",
    "B. Risk": "How bumpy, and how dangerous, is holding it?",
    "C. Cost & structure": "Is it cheap to trade, and is it a plain fund rather than a daily-reset leveraged one?",
    "D. 1-year forecast": "What does the model expect over the next year?",
  };

  // criterion -> [plain question, wording when strong, wording when weak]
  const CRITERIA = {
    fair_value_upside: ["Is it cheap compared with what the business seems worth?", "Looks cheap compared with our estimate of what the business is worth", "Looks expensive compared with our estimate of what the business is worth"],
    icc_spread: ["At today's price, does the business offer a good built-in return?", "At today's price the business offers a higher return than investors normally require", "At today's price the business offers a lower return than investors normally require"],
    earnings_yield: ["How much profit do you get for the price?", "Earns a lot of profit for its price compared with other stocks", "Earns little profit for its price compared with other stocks"],
    piotroski: ["Are the company's finances getting stronger?", "Its finances have been getting stronger (passes most of 9 health checks)", "Its finances have been weakening (fails many of 9 health checks)"],
    altman: ["Is there a risk of bankruptcy?", "Low bankruptcy risk", "Shows signs of financial distress"],
    beneish: ["Are there signs that profits are dressed up?", "No sign of profits being dressed up", "Accounting patterns that sometimes come with dressed-up profits"],
    accruals: ["Is the profit backed by real cash?", "Profits are backed by real cash", "Profits are not well backed by cash"],
    gross_profitability: ["How profitable is it for its size?", "Very profitable for its size", "Not very profitable for its size"],
    roe_vs_cost: ["Does it earn more on shareholders' money than they require?", "Earns more on shareholders' money than investors require", "Earns less on shareholders' money than investors require"],
    sustainable_growth: ["Can it fund growth from its own profit?", "Can fund solid growth from its own profits", "Has little room to grow from its own profits"],
    earnings_surprise: ["Were the latest results better than a year earlier?", "Latest results clearly beat the same period last year", "Latest results disappointed compared with last year"],
    momentum: ["Has the price been rising over the past year?", "The price has risen strongly over the past year", "The price has been weak over the past year"],
    insiders: ["Are company insiders buying or selling?", "Company insiders have been buying shares", "Company insiders have been selling shares"],
    short_pressure: ["Are many investors betting against it?", "Few investors are betting against it", "Many investors are betting the price will fall"],
    report_tone: ["Does the latest report sound positive?", "Its latest report sounds unusually positive", "Its latest report sounds unusually negative"],
    report_stability: ["Did the annual report change little since last year?", "Its report changed little since last year", "Its report changed a lot since last year"],
    volatility: ["Does the price swing less than other stocks?", "Its price swings less than most stocks", "Its price swings more than most stocks"],
    tail_risk: ["How much could it lose in a very bad year?", "Relatively small losses even in very bad years", "Could lose a lot in a very bad year"],
    beta: ["How much does it fall when the whole market falls?", "Falls less than the market in market-wide drops", "Falls more than the market in market-wide drops"],
    liquidity: ["Is it easy to buy and sell?", "Easy to buy and sell", "Thinly traded: can be hard to buy or sell at a good price"],
    regime: ["Is it in a calm phase right now?", "Currently in a calm phase", "Currently in a stressed, nervous phase"],
    expected_excess_return: ["Does the model expect it to beat cash?", "The model expects it to beat cash over the next year", "The model does not expect it to beat cash by much"],
    prob_beat_cash: ["What are the odds it beats cash?", "Better-than-even chance of beating cash", "Less than an even chance of beating cash"],
    tsmom: ["Has it beaten cash over the past year?", "It has clearly beaten cash over the past year (an upward trend)", "It has done worse than cash over the past year (a downward trend)"],
    high_52w: ["Is the price near its high of the past year?", "Trading near its high of the past year", "Trading well below its high of the past year"],
    volatility_abs: ["How much does the price swing?", "Its price swings little", "Its price swings a lot"],
    liquidity_abs: ["Is it heavily traded?", "Heavily traded: easy to buy and sell", "Thinly traded: can be hard to buy or sell at a good price"],
    trading_cost: ["Is it cheap to buy and sell?", "Cheap to buy and sell", "Expensive to buy and sell"],
    structure: ["Is it a plain fund?", "A plain fund (no daily-reset leverage)", "A leveraged or inverse fund that resets daily and decays over time"],
  };

  const RATING_PLAIN = {
    "Strong Buy": "it scores well on most checks and the model expects it to beat cash with good odds.",
    "Buy": "there are more positives than negatives, and the model expects it to beat cash.",
    "Hold": "the positives and negatives roughly balance. It can be part of a spread-out portfolio (at half the usual size), but it is not a standout buy.",
    "Reduce": "there are more negatives than positives. If you own it, the model would hold less.",
    "Avoid": "there are many warning signs. The model would stay away.",
  };
  const CONFIDENCE_PLAIN = {
    High: "most of the data was available and the model passed its own accuracy tests in this market.",
    Medium: "some data was missing or the model's past accuracy tests were mixed, so treat the numbers as estimates.",
    Low: "a lot of data was missing, so treat the numbers as rough.",
  };

  function strengthsWeaknesses(sc) {
    const items = [];
    sc.sections.forEach((s) => s.criteria.forEach((c) => {
      if (c.points === null || !CRITERIA[c.criterion]) return;
      const frac = c.points / c.max;
      items.push({ key: c.criterion, frac, weight: c.max * Math.abs(frac - 0.5) });
    }));
    const strong = items.filter((x) => x.frac >= 0.7).sort((a, b) => b.weight - a.weight).slice(0, 3);
    const weak = items.filter((x) => x.frac <= 0.3).sort((a, b) => b.weight - a.weight).slice(0, 3);
    return { strong: strong.map((x) => CRITERIA[x.key][1]), weak: weak.map((x) => CRITERIA[x.key][2]) };
  }

  function shortSummary(r) {
    const st = r.short_term, c = r.currency;
    if (!st || !st.horizons || !st.horizons["1"]) return "";
    const d = st.horizons["1"], w = st.horizons["5"], amt = r.market === "HK" ? 10000 : 1000;
    const rc = (st.range_check || {})["1"];
    return `<p><b>Next few days:</b> the price typically moves about <b>±${(d.sigma * 100).toFixed(1)}%</b> in a day and <b>±${(w.sigma * 100).toFixed(1)}%</b> in a week.
      On ${money(amt, c)}, a bad day (1 in 20) loses about <b>${money(amt * d.var_95, c)}</b>; a bad week about <b>${money(amt * w.var_95, c)}</b>.
      ${rc && rc.ok && rc.method ? `In an honest test on ${rc.n} past days the models had not seen, the real move landed inside the "8 in 10" range <b>${pct0(rc.inside_rate)}</b> of the time.` : ""}
      The expected gain over a few days is tiny compared with these swings, so short-term results are mostly luck.</p>`;
  }

  function etfIntro(r) {
    const e = r.etf || {};
    let t = e.leveraged_inverse
      ? `<p><b>${esc(r.name)}</b> is an ${term("etf", "ETF")} traded like a share. It tracks <b>${esc(e.category || "an index")}</b>, using borrowed money or derivatives and resetting every day. It has no company reports of its own, so the checks on this page look at its price behaviour, risk and costs.</p>`
      : `<p><b>${esc(r.name)}</b> is an ${term("etf", "ETF")}: a fund traded like a share. It holds <b>${esc(e.category || "a basket of investments")}</b>, so one purchase spreads your money across everything in it. It has no company reports of its own, so the checks on this page look at its price behaviour, risk and costs.</p>`;
    if (e.leveraged_inverse) {
      const lv = e.leverage;
      t += `<p class="flag">⚠ This is a ${term(lv && lv < 0 ? "inverse_etf" : "leveraged_etf", lv && lv < 0 ? "inverse fund" : "leveraged fund")}${isNum(lv) ? ` (${lv > 0 ? "+" : ""}${lv}x the index, for one day at a time)` : ""}. It is built for trades of a day or so.
        ${isNum(e.decay_1y) ? `From daily resetting alone, if the index ends a year where it started with its usual ups and downs, this fund would be down about <b>${pct0(e.decay_1y)}</b> (about ${(e.decay_1m * 100).toFixed(1)}% in a month). That's ${term("volatility_decay", "volatility decay")}.` : ""}</p>`;
    }
    return t;
  }

  function summary(r) {
    const fc = r.forecast, sc = r.scorecard, c = r.currency, q = fc.price_quantiles;
    const pm = (x) => (window.METRICS && isNum(x) ? (c ? c + " " : "") + window.METRICS.price(r, x) : money(x, c));   // the stock's own price decimals
    const invest = r.market === "HK" ? 10000 : 1000;
    const after = invest * (1 + fc.expected_total_return);
    const gain = fc.expected_total_return;
    const vp = ((r.signals || {}).percentiles || {}).vol_yz_3m;
    const volWord = !isNum(vp) ? "" : vp > 0.66 ? ", which is more than most stocks" : vp < 0.33 ? ", which is less than most stocks" : ", about the same as a typical stock";
    const sw = strengthsWeaknesses(sc);
    const list = (xs) => xs.length ? "<ul>" + xs.map((x) => `<li>${esc(x)}</li>`).join("") + "</ul>" : "<p class='muted small'>Nothing stands out.</p>";
    return `${r.is_etf ? etfIntro(r) : ""}${shortSummary(r)}
      <p>Over a year: if you put <b>${money(invest, c)}</b> into ${esc(r.name)} today, the model's average expectation is that it would be worth about
        <b>${money(after, c)}</b> in a year, including dividends (${gain >= 0 ? "a gain" : "a loss"} of ${pct0(Math.abs(gain))}).
        That is only an average: in 8 out of 10 simulated futures the share price alone (dividends not included) ends between <b>${pm(q["0.1"])}</b> and <b>${pm(q["0.9"])}</b>
        (today ${pm(r.price)}), and there is a ${pct0(fc.prob_price_up)} chance the price ends higher than today.</p>
      <p>It scores <b>${Math.round(sc.score)} out of 100</b>, rated <b>${esc(sc.rating)}</b>: ${esc(RATING_PLAIN[sc.rating] || "")}</p>
      <p>Its price swings about <b>${pct0(window.METRICS ? window.METRICS.volYear(r) : fc.volatility.sigma_1y)}</b> in a typical year${volWord} (total volatility: every price move counted, the 1-year forecast; shorter periods can be calmer or wilder). In a very bad year (1 in 100), the average loss would be about <b>${pct0(fc.es_99)}</b>.</p>
      <div class="grid g2" style="gap:10px"><div><b class="pos">What looks good</b>${list(sw.strong)}</div><div><b class="neg">What to watch out for</b>${list(sw.weak)}</div></div>
      <p class="small">Confidence: <b>${esc(sc.confidence)}</b>: ${esc(CONFIDENCE_PLAIN[sc.confidence] || "")}</p>
      <p class="small muted">This is a statistical estimate from public data, not a promise and not personal advice. Never put money into one ${r.is_etf ? "fund" : "stock"} that you can't afford to lose${r.is_etf ? "" : ", and never borrow to buy what you can't afford to lose twice over"}.</p>`;
  }

  function guide(extra = "") {
    const g = Object.values(GLOSSARY).sort((a, b) => a[0].localeCompare(b[0]));
    return `
      <div class="card"><h2>Beginner's guide</h2>
        <p>This site looks at large US and Hong Kong companies and the most traded ETFs every night and, for each one, estimates what might happen to its price over the next day, week, month and year. It uses 90 methods taught in university finance courses and research and used by banks, but you don't need to understand them to use it. Each page explains its numbers in plain words.</p></div>
      <div class="card"><h2>The basics in five points</h2><ol>
        <li><b>A share is a small piece of a company.</b> If the company makes more money over time, its shares usually become worth more.</li>
        <li><b>Prices move every day</b> with news, interest rates and investors' moods. Nobody can predict exactly where a price will go, so the site gives <i>ranges</i> and <i>odds</i>, not a single promise.</li>
        <li><b>Your return = price change + dividends.</b> Some companies pay part of their profit to shareholders in cash.</li>
        <li><b>Higher expected return usually means higher risk.</b> A stock that could double can usually also halve.</li>
        <li><b>Time helps.</b> Over one year almost anything can happen; over many years, a spread of good companies has historically beaten cash.</li></ol></div>
      <div class="card"><h2>Short term or long term?</h2>
        <p>Over one day, a typical large stock moves about 1.5–2% up or down, while its average expected gain is only about 0.01–0.06%. That's 30 to 100 times smaller than the noise. Buying and selling once costs about 0.05% in the US and about 0.3% in Hong Kong (because of stamp duty). So a one-day trade is mostly luck, and costs usually eat the expected gain.</p>
        <p>Over a year, the expected gain is much larger compared with the noise and the cost is paid only once. That's why the site gives short-term numbers honestly, but its suggestions usually favour holding for months or years.</p></div>
      <div class="card"><h2>Stocks or ETFs?</h2>
        <p>A <b>stock</b> is one company. An ${term("etf", "ETF")} is a fund that holds many investments at once, for example the 500 largest US companies (SPY, VOO) or Hong Kong's biggest companies (2800 Tracker Fund). For a beginner, a broad, cheap ETF is often the simplest way to spread money. Hong Kong ETFs also pay no stamp duty, so they cost less to trade than Hong Kong shares.</p>
        <p><b>Leveraged and inverse ETFs</b> (names with 2x, 3x, "UltraPro", "Bear", "Short", and in Hong Kong codes starting with 7) are different: they reset every day and lose value over time in choppy markets. The site analyses them but never suggests them for a portfolio.</p>
        <p><b>Covered-call ETFs</b> (in Hong Kong, names ending in "CC", such as 3419) sell options on what they hold: they pay a high income, keep most of a fall, but give away most of a big rise. They are not the same as a plain index fund such as 2800, so the site labels them and doesn't suggest them either.</p></div>
      <div class="card"><h2>Borrowing to invest (leverage)</h2>
        <p>With ${term("leverage", "leverage")} (a "margin account") the broker lends you money to buy more. At 2x, a 10% fall costs you 20%. Worse, if prices fall far enough the broker makes a ${term("margin_call", "margin call")}: pay in more money or it sells for you at the low. At 2x with a 25% ${term("maintenance_margin", "maintenance margin")} that happens after a 33% fall, and by then you have lost two thirds of your own money.</p>
        <p>The short-term forecasts on this site are most reliable about <b>how much prices swing</b> (the ranges), and least reliable about <b>which way</b> they go: day-to-day direction is close to a coin flip. So every stock page has a <b>leverage check</b>: for the leverage you choose, it shows the chance of a margin call and of losing everything over a day, a week and a month, the interest cost, and the biggest overnight price jumps, which no margin call can protect you from.</p></div>
      <div class="card"><h2>How to read a stock page</h2><ul>
        <li><b>In plain words</b>: a summary of everything below, in everyday language.</li>
        <li><b>1-year forecast</b>: the average expected return, the middle ("median") price, and ranges such as "80% likely".</li>
        <li><b>How much to buy?</b>: enter how much money you invest in total. It suggests a position size that limits how much this one stock could hurt you.</li>
        <li><b>Fan chart</b>: the darker the band, the more likely the price path. The wide light band shows the less likely but possible extremes.</li>
        <li><b>Scorecard</b>: six groups of checks (valuation, quality, profitability, momentum, risk and forecast) adding up to 100.</li>
        <li><b>All equations</b>: every method, explained in one sentence, with the maths hidden behind "show the maths".</li></ul></div>
      <div class="card"><h2>Golden rules</h2><ul>
        <li><b>Spread your money (diversify).</b> Don't put more than about 5-10% in any one stock, and spread across different kinds of business (banks, technology, utilities...) and both markets.</li>
        <li><b>Only invest money you won't need for several years.</b> Shares can fall 30-50% in a bad year.</li>
        <li><b>Expect some losing years.</b> Even a good forecast is wrong often; it is about the odds over many decisions.</li>
        <li><b>Watch costs.</b> Broker fees, stamp duty (Hong Kong) and currency conversion all eat into returns.</li>
        <li><b>This is not personal advice.</b> It does not know your situation, taxes or goals. When in doubt, ask a licensed adviser.</li></ul></div>
      ${extra}
      <div class="card"><h2>Glossary</h2><table class="small"><tbody>${g.map((x) => `<tr><td style="width:220px"><b>${esc(x[0])}</b></td><td>${esc(x[1])}</td></tr>`).join("")}</tbody></table></div>`;
  }

  // one tooltip element, positioned inside the window (hover on desktop, tap on phones)
  const tip = document.createElement("div");
  tip.id = "termtip";
  tip.setAttribute("role", "tooltip");
  document.addEventListener("DOMContentLoaded", () => document.body.appendChild(tip));
  function show(el) {
    if (!tip.isConnected) document.body.appendChild(tip);
    tip.textContent = el.getAttribute("data-tip");
    tip.style.display = "block";
    const r = el.getBoundingClientRect(), w = tip.offsetWidth, h = tip.offsetHeight;
    let left = Math.min(Math.max(8, r.left), window.innerWidth - w - 8);
    let top = r.bottom + 6;
    if (top + h > window.innerHeight - 8) top = r.top - h - 6;
    tip.style.left = left + "px";
    tip.style.top = top + "px";
  }
  const hide = () => { tip.style.display = "none"; };
  document.addEventListener("mouseover", (e) => { const t = e.target.closest && e.target.closest(".term"); if (t) show(t); });
  document.addEventListener("mouseout", (e) => { if (e.target.closest && e.target.closest(".term")) hide(); });
  document.addEventListener("focusin", (e) => { if (e.target.classList && e.target.classList.contains("term")) show(e.target); });
  document.addEventListener("focusout", hide);
  document.addEventListener("click", (e) => { const t = e.target.closest && e.target.closest(".term"); if (t) show(t); else hide(); });
  window.addEventListener("scroll", hide, { passive: true });

  // Financial report analysis card (five years of reports, in plain words)
  function financialCard(r) {
    const F = r.financials;
    if (!F || !F.years || !F.years.length) return "";
    const ys = F.years, last = ys[ys.length - 1], first = ys[0], c = F.currency || "";
    const big = (x) => isNum(x) ? (Math.abs(x) >= 1e9 ? (x / 1e9).toFixed(1) + "B" : Math.abs(x) >= 1e6 ? (x / 1e6).toFixed(0) + "M" : x.toFixed(0)) : "–";
    const p1 = (x) => isNum(x) ? (x * 100).toFixed(1) + "%" : "–";
    const notes = [];
    if (isNum(F.revenue_cagr)) notes.push(`Sales ${F.revenue_cagr >= 0 ? "grew" : "shrank"} about <b>${p1(Math.abs(F.revenue_cagr))} a year</b> over the last ${ys.length - 1} years.`);
    const lc = F.latest_change || {};
    if (isNum(lc.rev_growth)) notes.push(`In the latest ${esc(lc.type || "")} results (to ${esc(lc.period_end)}), sales were <b>${lc.rev_growth >= 0 ? "up" : "down"} ${p1(Math.abs(lc.rev_growth))}</b>${isNum(lc.earn_growth) ? ` and profit was <b>${lc.earn_growth >= 0 ? "up" : "down"} ${p1(Math.abs(lc.earn_growth))}</b>` : ""} compared with a year earlier.`);
    if (isNum(last.net_margin)) notes.push(`It keeps <b>${p1(last.net_margin)}</b> of its sales as profit${isNum(first.net_margin) && ys.length > 1 ? ` (${last.net_margin > first.net_margin + 0.01 ? "up from" : last.net_margin < first.net_margin - 0.01 ? "down from" : "about the same as"} ${p1(first.net_margin)} in ${esc(first.year.slice(0, 4))})` : ""}.`);
    if (isNum(last.roe)) notes.push(`Return on shareholders' money (ROE) is <b>${p1(last.roe)}</b>${last.roe > 0.15 ? ", which is strong" : last.roe < 0.05 ? ", which is weak" : ""}.`);
    if (isNum(last.debt_to_equity)) notes.push(`Debt is <b>${last.debt_to_equity.toFixed(2)}×</b> its equity${last.debt_to_equity > 2 ? " (high; normal for banks and insurers, risky for others)" : last.debt_to_equity < 0.5 ? " (low)" : ""}.`);
    if (isNum(last.cash_conversion)) notes.push(last.cash_conversion >= 0.9 ? "Profits are backed by real cash coming in." : `Only ${p1(last.cash_conversion)} of profit came in as operating cash, so watch the quality of earnings.`);
    if (isNum(lc.net_issuance) && Math.abs(lc.net_issuance) > 0.01) notes.push(lc.net_issuance > 0 ? `It issued about <b>${p1(Math.exp(lc.net_issuance) - 1)}</b> more shares in a year (dilution).` : `It reduced its share count by about <b>${p1(1 - Math.exp(lc.net_issuance))}</b> (buybacks).`);
    const tn = F.report_tone || {};
    if (isNum(tn.tone)) notes.push(`The latest report's wording is ${tn.tone > 0.1 ? "positive" : tn.tone < -0.1 ? "negative" : "neutral"}${isNum(tn.previous) ? ` (${tn.tone > tn.previous + 0.05 ? "more positive than" : tn.tone < tn.previous - 0.05 ? "more negative than" : "similar to"} the previous one)` : ""}.`);
    const row = (lab, f, fmt) => `<tr><td>${lab}</td>${ys.map((y) => `<td class="num">${fmt(y[f])}</td>`).join("")}</tr>`;
    return `<div class="card"><h2>Financial report analysis</h2>
      <ul class="small">${notes.map((n) => `<li>${n}</li>`).join("")}</ul>
      <div style="overflow:auto"><table class="small"><thead><tr><th>Year ending</th>${ys.map((y) => `<th class="num">${esc(y.year)}</th>`).join("")}</tr></thead><tbody>
        ${row("Revenue (" + esc(c) + ")", "revenue", big)}${row("Net profit (" + esc(c) + ")", "net_income", big)}
        ${row("Gross margin", "gross_margin", p1)}${row("Operating margin", "operating_margin", p1)}${row("Net margin", "net_margin", p1)}
        ${row("Return on equity", "roe", p1)}${row("Return on assets", "roa", p1)}
        ${row("Debt / equity", "debt_to_equity", (x) => isNum(x) ? x.toFixed(2) : "–")}${row("Current ratio", "current_ratio", (x) => isNum(x) ? x.toFixed(2) : "–")}
        ${row("Cash conversion (cash / profit)", "cash_conversion", (x) => isNum(x) ? x.toFixed(2) : "–")}${row("Free cash flow (" + esc(c) + ")", "free_cash_flow", big)}
        ${row("Dividend payout", "payout", p1)}
      </tbody></table></div>
      <p class="small muted">From ${esc(F.source || "company reports")}${F.last_results ? `; latest results ${esc(F.last_results)}` : ""}. Amounts in the reporting currency (${esc(c)}).</p></div>`;
  }

  window.PLAIN = { term, summary, guide, financialCard, etfIntro, strengthsWeaknesses, SECTION_PLAIN, CRITERIA, RATING_PLAIN, CONFIDENCE_PLAIN, GLOSSARY };
})();
