/* Glossary, summaries and the beginner's guide, each text in two wordings (site/lang.js): Pro and Plain. */
(function () {
  "use strict";
  const L = window.L;
  const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const isNum = (x) => typeof x === "number" && isFinite(x);
  const pct0 = (x) => window.METRICS.pct(x, 0);      // the site's one rule for percentages (site/metrics.js)
  const money = (x, c) => isNum(x) ? c + " " + x.toLocaleString(undefined, { minimumFractionDigits: x < 1000 ? 2 : 0, maximumFractionDigits: x < 1000 ? 2 : 0 }) : "–";
  const eg = (t) => ` <span class="eg">Example: ${t}</span>`;

  // key: [Pro name, Pro definition, Plain name, Plain definition]
  const GLOSSARY = {
    share: ["Share (common stock)", "A unit of ownership in a company: a residual claim on its assets and earnings, repriced on every trading day by supply and demand.",
      "Share (stock)", "A small piece of ownership in a company. Its price goes up and down every trading day as people buy and sell."],
    dividend: ["Dividend", "A cash distribution of profit to shareholders, usually paid one to four times a year.",
      "Dividend", "Cash a company pays its shareholders out of profit, usually one to four times a year."],
    total_return: ["Total return", "The holding-period return including income: price change plus dividends received.",
      "Total return", "Everything you gain from holding a share: the change in its price plus the dividends you receive."],
    expected_return: ["Expected return", "The mean of the simulated return distribution (thousands of simulated years). Any single realized year will differ from it, in either direction.",
      "Expected return", "The average result across thousands of simulated years. Any single real year will be higher or lower."],
    median_price: ["Median target price", "The 50th percentile of the simulated price distribution: half of the simulated paths end above it, half below.",
      "Middle price", "The middle outcome: half of the simulated futures end above this price and half below."],
    range: ["Prediction interval", "A range of the simulated 1-year price distribution that contains the stated share of outcomes: the 80% interval contains 80% of simulated paths.",
      "Likely range", "Where the price is likely to be in a year. '80% likely' means 8 out of 10 simulated futures end inside it."],
    cash: ["Risk-free rate (cash)", "The yield on short-dated government bills or insured deposits; the benchmark for excess return.",
      "Cash (risk-free rate)", "What a safe deposit or short government bill pays. Beating cash means earning more than this safe interest."],
    volatility: ["Volatility", "The annualized standard deviation of returns. 25% means a typical (one-standard-deviation) yearly move of about ±25% of the price.",
      "Volatility", "How much the price typically swings in a year. 25% means a typical year's move is about a quarter of the price, up or down."],
    fair_value: ["Fair value (intrinsic value)", "The model's estimate of intrinsic value per share, derived from the company's profits, cash and assets.",
      "Fair value", "The model's estimate of what one share is really worth, based on the company's profits, cash and assets."],
    es: ["Expected shortfall at 99% (1-in-100 average loss)", "The mean loss in the worst 1% of simulated years (the tail average beyond the 99% value at risk).",
      "1-in-100 average loss (expected shortfall)", "The average loss in the worst 1% of simulated years: a measure of how bad a really bad year could be." + " Example: if it says 50%, then in the worst 1 year out of 100, 100 dollars would shrink to about 50 on average."],
    var: ["Value at risk at 95% (1-in-20 loss)", "The loss exceeded with only 5% probability over the period, i.e. in about 1 year out of 20.",
      "1-in-20 loss (value at risk)", "A loss that should only be exceeded in about 1 year out of 20. Example: if it says 30%, about 19 years out of 20 lose less than 30 of every 100 dollars, or gain."],
    score: ["Score", "The weighted total of all scorecard criteria, 0–100. Above 60 is favorable; below 45 is weak.",
      "Score", "A 0-100 summary of all the checks on the page. Above 60 is good; below 45 is weak."],
    rating: ["Rating", "The recommendation implied by the 1-year score alone: Strong Buy 75–100, Buy 60–74, Hold 45–59, Reduce 30–44, Avoid 0–29.",
      "Rating", "What the score for keeping it a year says: Strong Buy 75–100, Buy 60–74, Hold 45–59, Reduce 30–44, Avoid 0–29."],
    confidence: ["Confidence", "How reliable this page's estimates are, given the uncertainty rating of this security and data completeness.",
      "Confidence", "How much to trust this page. It depends on how wide the range of sensible values is (the uncertainty) and on how much data was available."],
    coverage: ["Data coverage", "The fraction of the equations with sufficient data for this security. Missing inputs are excluded, never imputed.",
      "Data coverage", "The share of the equations that had enough data for this stock. Missing ones are left out, never guessed."],
    beta: ["Beta", "The sensitivity of the security's return to the market's return (systematic risk): 1 moves with the market, 2 twice as much, 0.5 half as much.",
      "Beta", "How strongly the stock follows the whole market: 1 moves with the market, 2 moves twice as much, 0.5 half as much. Example: with a beta of 2, if the market falls 5%, the stock tends to fall about 10%."],
    pe: ["P/E ratio", "Price-to-earnings: share price ÷ earnings per share for one year. A P/E of 15 means the price equals 15 years of current earnings.",
      "P/E ratio", "Share price divided by one year's profit per share. A P/E of 15 means paying 15 years of today's profit."],
    book_value: ["Book value", "Shareholders' equity: assets minus liabilities as stated in the accounts.",
      "Book value", "What the company owns minus what it owes, according to its accounts."],
    board_lot: ["Board lot", "The standard trading unit of a Hong Kong listing, for example 100 or 400 shares; orders are placed in whole lots.",
      "Board lot", "In Hong Kong, shares are traded in fixed bundles called board lots, for example 100 or 400 shares."],
    portfolio: ["Portfolio", "The full set of positions held.",
      "Portfolio", "All the investments you hold together."],
    diversification: ["Diversification", "Allocating capital across imperfectly correlated investments, which limits the impact of any single loss.",
      "Diversification", "Spreading money across many different investments, so one bad one cannot hurt you too much."],
    kelly: ["Kelly criterion", "The position size implied by an investment's expected excess return and variance. The site applies only a fraction of it, as a safety margin.",
      "Kelly formula", "A formula for how much to put into one investment, given its expected gain and its risk. The site uses only a fraction of it, to be safe."],
    monte_carlo: ["Monte Carlo simulation", "Drawing thousands of random price paths for the next year to estimate the full distribution of outcomes.",
      "Simulation (Monte Carlo)", "Running thousands of random 'what if' versions of the next year to see the whole range of outcomes."],
    risk_profile: ["Risk profile", "The investor's risk tolerance, which sets the position limits: conservative gives small positions, aggressive larger ones.",
      "Risk profile", "How much up and down you can live with. Conservative means small positions, aggressive means larger ones."],
    market_cap: ["Market capitalization", "Share price × shares outstanding: the market value of the company's equity.",
      "Market value (market cap)", "The total value of all the company's shares: share price times number of shares."],
    alpha: ["Alpha", "The model's expected return in excess of what a typical stock of similar risk would earn.",
      "Alpha", "The extra return the model expects compared with a typical stock that has similar risk."],
    percentile: ["Percentile", "Cross-sectional rank among all stocks of the same market: the 90th percentile exceeds 90% of them.",
      "Percentile", "Rank among all stocks in the same market. 90th percentile means better than 90% of them."],
    liquidity: ["Liquidity", "How readily a position can be traded without market impact.",
      "Liquidity", "How easily you can buy or sell without moving the price."],
    short_selling: ["Short selling", "Selling borrowed shares with the intention of buying them back later; it profits if the price falls.",
      "Short selling", "Borrowing shares to sell now and buy back later; it makes money if the price falls."],
    insider: ["Insiders", "Directors and senior managers of the company itself; their own reported trades are treated as informative.",
      "Insiders", "The people who run the company: its directors and top managers. They know it best, so what they buy or sell with their own money is a clue."],
    sector: ["Sector", "The company's industry classification, for example banks, technology, property or utilities.",
      "Sector", "The kind of business a company is in, for example banks, technology, property or utilities."],
    trading_cost: ["Transaction cost", "The round-trip cost of a position: bid-ask spread, brokerage and exchange fees, plus 0.1% stamp duty per side on Hong Kong shares (ETFs and REITs are exempt).",
      "Trading cost", "What you pay to buy and later sell: the gap between buying and selling prices, broker and exchange fees, and for Hong Kong shares 0.1% stamp duty each way (ETFs and REITs are exempt)."],
    spread: ["Bid-ask spread", "The difference between the best bid (buyers' price) and the best ask (sellers' price). A round trip costs about one spread.",
      "Bid-ask spread", "The gap between the price buyers offer and the price sellers ask. You lose about this much on every round trip."],
    stamp_duty: ["Stamp duty", "A Hong Kong government tax of 0.1% of consideration on each purchase and each sale of shares. ETFs and REITs are exempt.",
      "Stamp duty", "A Hong Kong government tax of 0.1% of the value on every share purchase and every sale. ETFs and REITs don't pay it."],
    etf: ["ETF (exchange-traded fund)", "A listed fund traded like a share. One unit represents a basket, for example the 500 constituents of the S&P 500, gold or government bonds, so it is diversified by construction.",
      "ETF (exchange-traded fund)", "A fund you buy and sell like a share. One unit holds a whole basket, for example all 500 companies of the S&P 500, gold, or government bonds, so it spreads your money for you."],
    leveraged_etf: ["Leveraged ETF", "A fund targeting 2× or 3× an index's DAILY return. Because leverage resets every day, compounding can produce a loss over weeks or months even if the index ends unchanged.",
      "Leveraged ETF", "A fund that tries to move 2 or 3 times as much as an index, but only for ONE day. Because it resets every day, over weeks or months it can lose money even if the index ends where it started."],
    inverse_etf: ["Inverse ETF", "A fund targeting the NEGATIVE of an index's daily return (it gains when the index falls). Like leveraged funds, it resets daily and decays in volatile markets.",
      "Inverse ETF", "A fund that tries to move the OPPOSITE way to an index for one day (it gains when the index falls). Like leveraged funds, it resets daily and slowly loses value in choppy markets."],
    volatility_decay: ["Volatility decay", "The compounding loss of leveraged and inverse funds caused by daily resets: after a decline a larger gain is required to recover, so realized variance erodes value.",
      "Volatility decay", "The slow loss that leveraged and inverse funds suffer from resetting every day: after a fall the fund needs a bigger rise to get back, so ups and downs eat into it. Example: a 10% fall needs an 11% rise to get back to the start."],
    leverage: ["Leverage", "Investing with borrowed capital. At 2× the position is twice the investor's own capital, so every gain AND every loss is doubled, and margin interest is due.",
      "Leverage", "Investing with borrowed money. With 2x leverage you buy twice what your own money could buy, so every gain AND every loss is doubled, and you pay interest on the loan."],
    margin_call: ["Margin call", "The broker's demand for additional equity when a leveraged position falls. If it is not met, the broker liquidates the holdings at the prevailing (low) price, crystallizing the loss.",
      "Margin call", "When borrowed-money investments fall, your broker demands more money. If you can't pay, it sells your holdings at the low price, locking in the loss."],
    maintenance_margin: ["Maintenance margin", "The minimum equity, as a share of position value, that must be kept. Falling below it (often 25–30%) triggers a margin call.",
      "Maintenance margin", "The smallest share of the position's value that must be your own money. If falls push it below this (often 25-30%), the broker makes a margin call."],
    margin_interest: ["Margin interest", "The financing cost on borrowed capital, accrued every day held, regardless of the result.",
      "Margin interest", "The interest your broker charges on the money it lends you. It is paid every day you hold, win or lose."],
    overnight_gap: ["Overnight gap", "The jump between one session's close and the next session's open, often on news. No trading is possible while the market is closed, so stop-losses and margin calls can't protect against it.",
      "Overnight gap", "A jump between one day's closing price and the next day's opening price, often after news. Nobody can trade while the market is closed, so stop-losses and margin calls can't protect you from it."],
    uncertainty: ["Uncertainty (Eq 89)", "The reliability of the value estimate: higher when valuation models diverge, when price deviates far from the estimate (the market may price a risk the accounts don't show) and when volatility is high. Levels: Low, Medium, High, Very high, Extreme; the higher it is, the larger the margin of safety required before a share looks cheap (20%, 30%, 40%, 50% or 75%).",
      "Uncertainty", "How sure we can be about the value estimate (Eq 89): it is higher when our value models disagree, when the price is far from the estimate (the market may know of a risk the accounts don't show) and when the price swings a lot. Low, Medium, High, Very high or Extreme; the higher it is, the bigger the discount needed before a share looks cheap (20%, 30%, 40%, 50% or 75%)."],
    margin_of_safety: ["Margin of safety", "Buying only at a substantial discount to estimated value, so that an overestimate is still unlikely to mean overpaying. The concept is Benjamin Graham's, Warren Buffett's teacher.",
      "Margin of safety", "Buying only well below your estimate of value, so that if the estimate is too optimistic you are still unlikely to overpay. The idea comes from Benjamin Graham, Warren Buffett's teacher. Example: if you think a share is worth 100 and you pay 70, you still don't overpay if it is really worth 80."],
    limit_order: ["Limit order", "An order executable only at the specified price or better, which caps the purchase price (or sets a floor on the sale price).",
      "Limit order", "An order to buy (or sell) only at your chosen price or better, so you never pay more than you meant to."],
    stop_loss: ["Stop-loss (stop)", "A price below the entry at which the position is closed to limit the loss. In a gap the sale can happen at a worse price.",
      "Stop (stop-loss)", "The price below which you give up and sell, so that a loss stays small. If the price jumps past it overnight, you get less than the stop price."],
    target_price: ["Target", "The price at which a trade is closed with a gain. On the Trade tab: one and two typical days' ranges (ATR) above the entry.",
      "Target", "The price at which you sell and take the gain. On the Trade tab there are two: one and two typical days' moves above the price you buy at."],
    support: ["Support and resistance", "Support is an earlier low where declines stopped; resistance is an earlier high where advances stopped. Neither has to hold again.",
      "Support and resistance", "Support: an earlier low price where a fall stopped. Resistance: an earlier high price where a rise stopped. It doesn't have to happen again."],
    rsi: ["RSI", "Relative strength index: average gains against average losses over 14 days, from 0 to 100. Below 30 is called oversold, above 70 overbought.",
      "RSI", "A gauge from 0 to 100 that compares recent rises with recent falls. Under 30 means it fell a lot lately, over 70 that it rose a lot lately."],
    golden_cross: ["Golden cross, death cross", "A shorter moving average crossing above (golden) or below (death) a longer one, such as 50 and 200 days. Its predictive value is weak.",
      "Golden cross, death cross", "The average price of recent days rises above (golden) or falls below (death) the average of a longer time. It says little about what comes next."],
    index_fund: ["Index fund", "A fund that replicates a market index (for example the S&P 500) at very low cost. Most professionally managed funds underperform such funds over 15 years.",
      "Index fund", "A fund that simply holds all the companies in a market index (for example the S&P 500), at very low cost. Most professional funds fail to beat these over 15 years."],
    range_test: ["Accuracy test (calibration)", "Models are estimated on earlier data, then forecast days they have not seen; the test measures how often the realized move fell inside the predicted ranges.",
      "Accuracy test", "The models were fitted on older data, then asked to forecast days they had not seen. The test counts how often the real move landed inside the ranges they drew."],
    correlation: ["Correlation", "The degree to which two stocks' returns move together. Highly correlated holdings offer little protection to each other in a decline.",
      "Correlation", "How much two stocks tend to move together. Stocks that move together don't protect each other in a fall."],
    holding_period: ["Holding period (horizon)", "The intended time between purchase and sale.",
      "Holding period", "How long you plan to keep an investment before selling."],
  };

  // a word with its explanation on hover or tap; the label may differ between the two wordings
  function term(key, pro, plain) {
    const g = GLOSSARY[key];
    const a = pro === undefined ? (g ? g[0] : key) : pro, b = plain === undefined ? (pro === undefined && g ? g[2] : a) : plain;
    const lab = L(esc(a), esc(b));
    if (!g) return lab;
    return `<span class="term" tabindex="0" data-lp-tip="${esc(g[1])}" data-ln-tip="${esc(g[3])}">${lab}</span>`;
  }

  // the meaning alone, for places that show it without a bubble
  const meaning = (key) => { const g = GLOSSARY[key]; return g ? L(esc(g[1]), esc(g[3])) : ""; };

  // scorecard section: [Pro question, Plain question]
  const SECTION_PLAIN = {
    "A. Valuation": ["Is the stock cheap or expensive relative to its earnings and assets?", "Is the share cheap or expensive compared with what the business earns and owns?"],
    "B. Quality & safety": ["Is the company financially sound, and are its accounts reliable?", "Is the company financially healthy, and can its accounts be trusted?"],
    "C. Profitability & growth": ["Does it earn attractive returns, and can it grow?", "Does it earn good returns, and can it grow?"],
    "D. Momentum & market signals": ["What do price momentum, insider dealings and other investors' positioning signal?", "What are the price trend, the company's insiders and other investors telling us?"],
    "E. Risk": ["How volatile, and how exposed to severe losses, is a position in it?", "How bumpy, and how dangerous, is holding it?"],
    "F. 1-year forecast": ["What does the combined model forecast for the next year?", "What does the full model expect over the next year?"],
    "A. Trend": ["Has the fund's price trended up, and is it near its recent high?", "Has the fund's price been rising, and is it near its recent high?"],
    "B. Risk": ["How volatile, and how exposed to severe losses, is a position in it?", "How bumpy, and how dangerous, is holding it?"],
    "C. Cost & structure": ["Is it cheap to trade, and is it an unleveraged fund rather than one with daily-reset leverage?", "Is it cheap to trade, and is it a plain fund rather than a daily-reset leveraged one?"],
    "D. 1-year forecast": ["What does the model forecast for the next year?", "What does the model expect over the next year?"],
  };

  // criterion -> [Pro name, Plain question, Pro strong, Plain strong, Pro weak, Plain weak]
  const CRITERIA = {
    fair_value_upside: ["Upside to fair value", "Is it cheap compared with what the business seems worth?", "Trades below estimated intrinsic value", "Looks cheap compared with our estimate of what the business is worth", "Trades above estimated intrinsic value", "Looks expensive compared with our estimate of what the business is worth"],
    icc_spread: ["Implied cost of capital vs cost of equity", "At today's price, does the business offer a good built-in return?", "Implied return at the current price exceeds the cost of equity", "At today's price the business offers a higher return than investors normally require", "Implied return at the current price is below the cost of equity", "At today's price the business offers a lower return than investors normally require"],
    earnings_yield: ["Earnings yield (earnings ÷ price)", "How much profit do you get for the price?", "High earnings yield relative to other stocks", "Earns a lot of profit for its price compared with other stocks", "Low earnings yield relative to other stocks", "Earns little profit for its price compared with other stocks"],
    piotroski: ["Piotroski F-score (9 tests of financial strength)", "Are the company's finances getting stronger?", "Improving fundamentals (passes most of the Piotroski tests that could be run)", "Its finances have been getting stronger (passes most of the health checks we could do)", "Deteriorating fundamentals (fails many of the Piotroski tests that could be run)", "Its finances have been weakening (fails many of the health checks we could do)"],
    altman: ["Altman Z-score (bankruptcy risk)", "Is there a risk of bankruptcy?", "Low bankruptcy risk", "Low bankruptcy risk", "Shows signs of financial distress", "Shows signs of financial distress"],
    beneish: ["Beneish M-score (earnings manipulation)", "Are there signs that profits are dressed up?", "No earnings-manipulation signal", "No sign of profits being dressed up", "Accounting patterns associated with earnings manipulation", "Accounting patterns that sometimes come with dressed-up profits"],
    accruals: ["Accruals (cash backing of profit)", "Is the profit backed by real cash?", "Low accruals: profits are backed by operating cash flow", "Profits are backed by real cash", "High accruals: profits are poorly backed by cash flow", "Profits are not well backed by cash"],
    gross_profitability: ["Gross profitability (gross profit ÷ total assets)", "How profitable is it for its size?", "High gross profitability relative to assets", "Very profitable for its size", "Low gross profitability relative to assets", "Not very profitable for its size"],
    roe_vs_cost: ["ROE vs cost of equity", "Does it earn more on shareholders' money than they require?", "Return on equity above the cost of equity", "Earns more on shareholders' money than investors require", "Return on equity below the cost of equity", "Earns less on shareholders' money than investors require"],
    sustainable_growth: ["Sustainable growth rate", "Can it fund growth from its own profit?", "Strong self-funded growth capacity", "Can fund solid growth from its own profits", "Little self-funded growth capacity", "Has little room to grow from its own profits"],
    earnings_surprise: ["Standardized earnings surprise", "Were the latest results better than a year earlier?", "Latest earnings well above the same period last year", "Latest results clearly beat the same period last year", "Latest earnings below the same period last year", "Latest results disappointed compared with last year"],
    momentum: ["12-month price momentum (excluding the last month)", "Has the price been rising over the past year?", "Strong price momentum over the past year", "The price has risen strongly over the past year", "Weak price momentum over the past year", "The price has been weak over the past year"],
    insiders: ["Net insider buying", "Are company insiders buying or selling?", "Insiders have been net buyers", "Company insiders have been buying shares", "Insiders have been net sellers", "Company insiders have been selling shares"],
    short_pressure: ["Short interest", "Are many investors betting against it?", "Low short interest", "Few investors are betting against it", "High short interest", "Many investors are betting the price will fall"],
    report_tone: ["Tone of the latest report", "Does the latest report sound positive?", "Unusually positive report tone", "Its latest report sounds unusually positive", "Unusually negative report tone", "Its latest report sounds unusually negative"],
    report_stability: ["Year-over-year report similarity", "Did the annual report change little since last year?", "Report text changed little since last year", "Its report changed little since last year", "Report text changed substantially since last year", "Its report changed a lot since last year"],
    volatility: ["Volatility relative to peers", "Does the price swing less than other stocks?", "Lower volatility than most stocks", "Its price swings less than most stocks", "Higher volatility than most stocks", "Its price swings more than most stocks"],
    tail_risk: ["Tail risk (1-year expected shortfall)", "How much could it lose in a very bad year?", "Limited losses in the tail of the distribution", "Relatively small losses even in very bad years", "Large losses in the tail of the distribution", "Could lose a lot in a very bad year"],
    beta: ["Downside beta", "How much does it fall when the whole market falls?", "Falls less than the market in market declines", "Falls less than the market in market-wide drops", "Falls more than the market in market declines", "Falls more than the market in market-wide drops"],
    liquidity: ["Liquidity", "Is it easy to buy and sell?", "High liquidity: easy to trade", "Easy to buy and sell", "Low liquidity: may be hard to trade at a good price", "Thinly traded: can be hard to buy or sell at a good price"],
    regime: ["Volatility regime", "Is it in a calm phase right now?", "Currently in a low-volatility regime", "Currently in a calm phase", "Currently in a stressed, high-volatility regime", "Currently in a stressed, nervous phase"],
    expected_excess_return: ["Expected excess return over cash", "Does the model expect it to beat cash?", "Positive expected excess return over the risk-free rate", "The model expects it to beat cash over the next year", "Little expected excess return over the risk-free rate", "The model does not expect it to beat cash by much"],
    prob_beat_cash: ["Probability of beating cash", "What are the odds it beats cash?", "Probability above 50% of beating cash", "Better-than-even chance of beating cash", "Probability below 50% of beating cash", "Less than an even chance of beating cash"],
    tsmom: ["12-month excess return over cash (time-series momentum)", "Has it beaten cash over the past year?", "Positive 12-month excess return over cash (uptrend)", "It has clearly beaten cash over the past year (an upward trend)", "Negative 12-month excess return over cash (downtrend)", "It has done worse than cash over the past year (a downward trend)"],
    high_52w: ["Distance from the 52-week high", "Is the price near its high of the past year?", "Trading near its 52-week high", "Trading near its high of the past year", "Trading well below its 52-week high", "Trading well below its high of the past year"],
    volatility_abs: ["Volatility", "How much does the price swing?", "Low volatility", "Its price swings little", "High volatility", "Its price swings a lot"],
    liquidity_abs: ["Turnover", "Is it heavily traded?", "High turnover: easy to trade", "Heavily traded: easy to buy and sell", "Low turnover: may be hard to trade at a good price", "Thinly traded: can be hard to buy or sell at a good price"],
    trading_cost: ["Round-trip trading cost", "Is it cheap to buy and sell?", "Low round-trip trading cost", "Cheap to buy and sell", "High round-trip trading cost", "Expensive to buy and sell"],
    structure: ["Fund structure", "Is it a plain fund?", "Unleveraged fund (no daily-reset leverage)", "A plain fund (no daily-reset leverage)", "Leveraged or inverse fund with daily resets and volatility decay", "A leveraged or inverse fund that resets daily and decays over time"],
  };

  // rating -> [Pro, Plain]
  const RATING_PLAIN = {
    "Strong Buy": ["high scores on most criteria and an expected return above cash at favorable odds.", "it scores well on most checks and the model expects it to beat cash with good odds."],
    "Buy": ["positives outweigh negatives, and the model's expected return exceeds cash.", "there are more positives than negatives, and the model expects it to beat cash."],
    "Hold": ["positives and negatives roughly offset. Acceptable in a diversified portfolio at half the standard size, but not a standout buy.", "the positives and negatives roughly balance. It can be part of a spread-out portfolio (at half the usual size), but it is not a standout buy."],
    "Reduce": ["negatives outweigh positives. If held, the model would hold less.", "there are more negatives than positives. If you own it, the model would hold less."],
    "Avoid": ["multiple warning signals. The model would not hold it.", "there are many warning signs. The model would stay away."],
  };
  const CONFIDENCE_PLAIN = {
    High: ["the range of plausible outcomes is narrow and at least 80% of the inputs were available.", "the range of sensible results is narrow, and at least 80% of the data was there."],
    Medium: ["the range of plausible outcomes is fairly wide, or some inputs were missing; treat the figures as estimates.", "the range of sensible results is fairly wide, or some data was missing, so treat the numbers as estimates."],
    Low: ["the range of plausible outcomes is very wide (the valuation methods disagree or the price swings are large), or over 40% of the inputs were missing; treat the figures as indicative.", "the range of sensible results is very wide (the value methods disagree, or the price swings a lot), or over 40% of the data was missing. Treat the numbers as rough."],
  };
  const both = (x, f = esc) => (x ? L(f(x[0]), f(x[1])) : "");

  // points that rest on a figure without a meaning are neither a strength nor a weakness: a ROE without shareholders' money on the books, or
  // a company value that isn't known or a value too high to be believed (site/metrics.js)
  function strengthsWeaknesses(sc, r) {
    const items = [], M = window.METRICS;
    const out = r && M ? [...(M.roe(r).ok ? [] : M.ROE_POINTS), ...(M.valueUnknown(r) || M.notBelieved(r) ? M.VALUE_POINTS : [])] : [];
    sc.sections.forEach((s) => s.criteria.forEach((c) => {
      if (!isNum(c.points) || !CRITERIA[c.criterion] || out.includes(c.criterion)) return;
      const frac = c.points / c.max;
      items.push({ key: c.criterion, frac, weight: c.max * Math.abs(frac - 0.5) });
    }));
    const strong = items.filter((x) => x.frac >= 0.7).sort((a, b) => b.weight - a.weight).slice(0, 3);
    const weak = items.filter((x) => x.frac <= 0.3).sort((a, b) => b.weight - a.weight).slice(0, 3);
    return { strong: strong.map((x) => [CRITERIA[x.key][2], CRITERIA[x.key][3]]), weak: weak.map((x) => [CRITERIA[x.key][4], CRITERIA[x.key][5]]) };
  }

  function shortSummary(r) {
    const st = r.short_term, c = r.currency;
    if (!st || !st.horizons || !st.horizons["1"]) return "";
    const d = st.horizons["1"], w = st.horizons["5"], amt = r.market === "HK" ? 10000 : 1000;
    const rc = (st.range_check || {})["1"];
    const s1 = (d.sigma * 100).toFixed(1), s5 = (w.sigma * 100).toFixed(1), v1 = money(amt * d.var_95, c), v5 = money(amt * w.var_95, c), a = money(amt, c);
    return L.p(`<b>Short horizons:</b> one-standard-deviation moves are about <b>±${s1}%</b> over 1 day and <b>±${s5}%</b> over 1 week.
        On ${a}, the 95% value at risk (1-in-20 loss) is about <b>${v1}</b> for 1 day and <b>${v5}</b> for 1 week.
        ${rc && rc.ok && rc.method ? `Out of sample on ${rc.n} past days, the realized move fell inside the 80% (8 in 10) interval <b>${pct0(rc.inside_rate)}</b> of the time.` : ""}
        Expected returns over a few days are negligible relative to volatility, so short-horizon results are dominated by noise.`,
      `<b>Next few days:</b> the price typically moves about <b>±${s1}%</b> in a day and <b>±${s5}%</b> in a week.
        On ${a}, a bad day (1 in 20) loses about <b>${v1}</b>; a bad week about <b>${v5}</b>.
        ${rc && rc.ok && rc.method ? `In an honest test on ${rc.n} past days the models had not seen, the real move landed inside the "8 in 10" (80%) range <b>${pct0(rc.inside_rate)}</b> of the time.` : ""}
        The expected gain over a few days is tiny compared with these swings, so short-term results are mostly luck.`);
  }

  function etfIntro(r) {
    const e = r.etf || {}, nm = esc(r.name), cat = e.category ? esc(e.category) : "";
    let t = e.leveraged_inverse
      ? L.p(`<b>${nm}</b> is an ${term("etf", "ETF")} tracking <b>${cat || "an index"}</b> with borrowed money or derivatives and a daily reset. It has no company accounts, so this page assesses its price behavior, risk and costs.`,
            `<b>${nm}</b> is an ${term("etf", "ETF")} traded like a share. It tracks <b>${cat || "an index"}</b>, using borrowed money or special contracts (derivatives) and starting fresh every day. It has no company reports of its own, so the checks on this page look at its price behavior, risk and costs.`)
      : L.p(`<b>${nm}</b> is an ${term("etf", "ETF")} holding <b>${cat || "a basket of investments"}</b>: one purchase gives diversified exposure to everything in it. It has no company accounts, so this page assesses its price behavior, risk and costs.`,
            `<b>${nm}</b> is an ${term("etf", "ETF")}: a fund traded like a share. It holds <b>${cat || "a basket of investments"}</b>, so one purchase spreads your money across everything in it. It has no company reports of its own, so the checks on this page look at its price behavior, risk and costs.`);
    if (e.leveraged_inverse) {
      const lv = e.leverage, inv = lv && lv < 0, mult = isNum(lv) ? `${lv > 0 ? "+" : ""}${lv}x` : "";
      const dec = isNum(e.decay_1y) ? [pct0(e.decay_1y), window.METRICS.pct(e.decay_1m)] : null;
      t += L.p(`⚠ This is a ${term(inv ? "inverse_etf" : "leveraged_etf", inv ? "inverse fund" : "leveraged fund")}${mult ? ` (target ${mult} the index's daily return, for one day at a time)` : ""}, designed for holding periods of about one day.
          ${dec ? `From daily resetting alone, if the index ends a year unchanged at its usual volatility, the fund would lose about <b>${dec[0]}</b> (about ${dec[1]} a month): ${term("volatility_decay", "volatility decay")}.` : ""}`,
        `⚠ This is a ${term(inv ? "inverse_etf" : "leveraged_etf", inv ? "inverse fund" : "leveraged fund")}${mult ? ` (${mult} the index, for one day at a time)` : ""}. It is built for trades of a day or so.
          ${dec ? `From daily resetting alone, if the index ends a year where it started with its usual ups and downs, this fund would be down about <b>${dec[0]}</b> (about ${dec[1]} in a month). That's ${term("volatility_decay", "volatility decay")}.` : ""}`, "flag");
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
    const volPro = !isNum(vp) ? "" : vp > 0.66 ? ", in the top third of the market" : vp < 0.33 ? ", in the bottom third of the market" : ", near the market median";
    const volWord = !isNum(vp) ? "" : vp > 0.66 ? ", which is more than most stocks (the top third)" : vp < 0.33 ? ", which is less than most stocks (the lowest third)" : ", about the same as a typical stock";
    const sw = strengthsWeaknesses(sc, r);
    const list = (xs) => xs.length ? "<ul>" + xs.map((x) => `<li>${both(x)}</li>`).join("") + "</ul>" : `<p class="muted small">${L("No notable items.", "Nothing stands out.")}</p>`;
    const vol = pct0(window.METRICS ? window.METRICS.volYear(r) : fc.volatility.sigma_1y);
    const fund = r.is_etf ? "fund" : "stock";
    const more = (x) => `<details class="more-words"><summary>${L("Read more", "Read more")}</summary>${x}</details>`;
    return `${r.is_etf ? etfIntro(r) : ""}
      ${L.p(`Score <b>${Math.round(sc.score)} out of 100</b>, rated <b>${esc(sc.rating)}</b>: ${esc((RATING_PLAIN[sc.rating] || [""])[0])}`,
        `It scores <b>${Math.round(sc.score)} out of 100</b>, rated <b>${esc(sc.rating)}</b>: ${esc((RATING_PLAIN[sc.rating] || ["", ""])[1])}`)}
      ${L.p(`<b>1-year outlook:</b> the model's mean total return on ${money(invest, c)} invested in ${esc(r.name)} today is <b>${money(after, c)}</b> after one year including dividends (${gain >= 0 ? "+" : "−"}${pct0(Math.abs(gain))}).
          That is a mean, not a forecast of any single year: the 80% (8 in 10) interval of the simulated price (excluding dividends) runs from <b>${pm(q["0.1"])}</b> to <b>${pm(q["0.9"])}</b>
          (now ${pm(r.price)}), and the probability of a higher price in one year is ${pct0(fc.prob_price_up)}.`,
        `Over a year: if you put <b>${money(invest, c)}</b> into ${esc(r.name)} today, the model's average expectation is that it would be worth about
          <b>${money(after, c)}</b> in a year, including dividends (${gain >= 0 ? "a gain" : "a loss"} of ${pct0(Math.abs(gain))}).
          That is only an average: in 8 out of 10 (80%) simulated futures the share price alone (dividends not included) ends between <b>${pm(q["0.1"])}</b> and <b>${pm(q["0.9"])}</b>
          (today ${pm(r.price)}), and there is a ${pct0(fc.prob_price_up)} chance the price ends higher than today.`)}
      ${more(`${shortSummary(r)}
      ${L.p(`Annualized volatility is about <b>${vol}</b>${volPro} (total volatility from the 1-year forecast; shorter horizons can be higher or lower). The 1-year expected shortfall at 99% (the average of the worst 1 in 100 years) is about <b>${pct0(fc.es_99)}</b>.`,
        `Its price swings about <b>${vol}</b> in a typical year${volWord} (total volatility: every price move counted, the 1-year forecast; shorter periods can be calmer or wilder). In a very bad year (1 in 100), the average loss would be about <b>${pct0(fc.es_99)}</b>.`)}
      <div class="grid g2" style="gap:10px"><div><b class="pos">${L("Strengths", "What looks good")}</b>${list(sw.strong)}</div><div><b class="neg">${L("Weaknesses", "What to watch out for")}</b>${list(sw.weak)}</div></div>
      <p class="small">${L("Confidence", "Confidence")}: <b>${esc(sc.confidence)}</b>: ${both(CONFIDENCE_PLAIN[sc.confidence])}</p>
      ${L.p(`A statistical estimate from public data, not a guarantee and not personal advice. Do not allocate capital to a single ${fund} that you cannot afford to lose${r.is_etf ? "" : ", and do not use leverage you cannot afford to lose twice over"}.`,
        `This is a statistical estimate from public data, not a promise and not personal advice. Never put money into one ${fund} that you can't afford to lose${r.is_etf ? "" : ", and never borrow to buy what you can't afford to lose twice over"}.`, "small muted")}`)}`;
  }

  // minutes to read the guide and its glossary, at 200 words a minute (tests/test_reading.py counts the words)
  const MINUTES = { guide: 14, glossary: 7 };
  function guide(extra = "") {
    const g = Object.values(GLOSSARY);
    const sorted = (k) => g.slice().sort((a, b) => a[k].localeCompare(b[k]));
    const rows = (k) => sorted(k).map((x) => `<tr class="${k ? "ln" : "lp"}"><td style="width:220px"><b>${esc(x[k])}</b></td><td>${esc(x[k + 1])}</td></tr>`).join("");
    return `
      <div class="card"><h2>${L("What this site does", "What this site does")}</h2>
        ${L.p(`This site covers large US and Hong Kong equities and the most actively traded ETFs. Every night it estimates the distribution of returns over the next day, week, month and year for each, using 90 methods taught in university finance courses and used in research and by banks. You don't need to know them to use the site: every page explains its numbers.`,
          `This site looks at large US and Hong Kong companies and the most traded ETFs every night and, for each one, estimates what might happen to its price over the next day, week, month and year. It uses 90 methods taught in university finance courses and research and used by banks, but you don't need to understand them to use it. Each page explains its numbers in plain words.`)}
        ${L.p(`Reading time: about ${MINUTES.guide} minutes at 200 words a minute. The glossary at the end (another ${MINUTES.glossary} minutes) is for reference.`,
          `Reading this page takes about ${MINUTES.guide} minutes (200 words a minute). The glossary at the end would take another ${MINUTES.glossary}: use it to look up a word when you need it.`, "small muted")}</div>
      <div class="card"><h2>${L("A security's page, tab by tab", "The page of a stock, tab by tab")}</h2>
        ${L.p(`Search a ticker or a name, or select any name in a list. The header shows the latest price and two scores: one for a horizon of about 1 year, one for a quick trade of up to 1 week. The star ☆ keeps the security on your <a href="#/watch">Watchlist</a>, in this browser. Below are six tabs:`,
          `Type a code or a name in the search box, or tap any name in a list. The top of the page shows the latest price and two scores: one for keeping it about 1 year, one for a quick trade of up to 1 week. The star ☆ saves it on your <a href="#/watch">Watchlist</a>, in this browser only. Below are six tabs:`)}<ul>
        ${L.li("<b>Overview</b>: the price chart, the <b>Trading Signals Brief</b> (trend, momentum, volume, key levels and the latest filing, one line each), key numbers and a summary.", "<b>Overview</b>: the price chart, the <b>Trading Signals Brief</b> (one line each on what the price trend, the trading and the latest news point to), the key numbers and a summary in plain words.")}
        ${L.li("<b>Trade</b>: horizons from 1 day to 1 month. The quick-trade check, exit rules, a price simulator and a leverage check.", "<b>Trade</b>: for holding from 1 day to 1 month. Is now a good moment, when to sell, a price simulator, and what borrowed money would do.")}
        ${L.li("<b>1 year</b>: expected return with its intervals, and a position size that limits the impact of a single holding. In the fan chart, darker bands contain the more probable paths.", "<b>1 year</b>: how high or low the price could be after a year, and how much to buy so that one stock can't hurt you too much. In the fan chart, a darker band means a more likely price.")}
        ${L.li("<b>News</b>: headlines and videos of the last 30 days, and what experts said.", "<b>News</b>: headlines and videos of the last 30 days, and what experts said.")}
        ${L.li("<b>Company</b> (<b>Fund</b> for an ETF): financial reports, fair value and a professional's checklist.", "<b>Company</b> (<b>Fund</b> for an ETF): its yearly reports, what the shares may be worth, and the questions a professional asks.")}
        ${L.li("<b>Score</b>: the 1-year score out of 100, group by group, and every method with its formula.", "<b>Score</b>: how the 1-year score out of 100 was added up, and every method behind it in plain words.")}</ul>
        ${L.p("Start with the Overview tab; the others are there when a decision needs them.", "New here? The Overview tab is enough to start with. Open the others when you want to know more.")}</div>
      <div class="card"><h2>${L("Core concepts", "The basics in five points")}</h2><ol>
        ${L.li("<b>A share is an ownership interest in a company.</b> Over the long run, share prices tend to follow earnings growth.", "<b>A share is a small piece of a company.</b> If the company makes more money over time, its shares usually become worth more.")}
        ${L.li("<b>Prices change every day</b> with news, interest rates and risk appetite. Exact prices can't be forecast, so the site reports <i>intervals</i> and <i>probabilities</i>, not a single promised target.", "<b>Prices move every day</b> with news, interest rates and investors' moods. Nobody can predict exactly where a price will go, so the site gives <i>ranges</i> and <i>odds</i>, not a single promise.")}
        ${L.li("<b>Total return = price change + dividends.</b> Some companies distribute part of their profit to shareholders in cash.", "<b>Your return = price change + dividends.</b> Some companies pay part of their profit to shareholders in cash." + eg("the price rises from 100 to 105 and you get 2 in dividends, so your return is 7%."))}
        ${L.li("<b>Higher expected return usually comes with higher risk.</b> A stock that could double can usually also halve.", "<b>Higher expected return usually means higher risk.</b> A stock that could double can usually also halve.")}
        ${L.li("<b>Longer horizons help.</b> Over one year almost any outcome is possible; over many years, a diversified portfolio of good companies has historically outperformed cash.", "<b>Time helps.</b> Over one year almost anything can happen; over many years, a spread of good companies has historically beaten cash.")}</ol></div>
      <div class="card"><h2>${L("Short vs long horizons", "Short term or long term?")}</h2>
        ${L.p(`A typical large-cap stock moves about ±1.5–2% (one standard deviation) in a day, while its mean daily return is only about 0.01–0.06%: 30 to 100 times smaller than the noise. A round trip costs about 0.05% in the US and about 0.3% in Hong Kong (stamp duty). A 1-day trade is therefore mostly noise, and costs usually exceed the expected gain.`,
          `Over one day, a typical large stock moves about 1.5–2% up or down, while its average expected gain is only about 0.01–0.06%. That's 30 to 100 times smaller than the noise. Buying and selling once costs about 0.05% in the US and about 0.3% in Hong Kong (because of stamp duty). So a one-day trade is mostly luck, and costs usually eat the expected gain.`)}
        ${L.p(`Over one year the expected return is much larger relative to volatility, and the round-trip cost is incurred once. The site therefore reports short-horizon figures as they are, but its recommendations usually favor holding periods of months to years.`,
          `Over a year, the expected gain is much larger compared with the noise and the cost is paid only once. That's why the site gives short-term numbers honestly, but its suggestions usually favor holding for months or years.`)}</div>
      <div class="card"><h2>${L("Single stocks or ETFs", "Stocks or ETFs?")}</h2>
        ${L.p(`A <b>stock</b> is exposure to one company. An ${term("etf", "ETF")} holds many securities, for example the 500 largest US companies (SPY, VOO) or the largest Hong Kong companies (2800 Tracker Fund). For a beginner, a broad, low-cost ETF is often the simplest diversified core. Hong Kong ETFs are exempt from stamp duty, so they cost less to trade than Hong Kong shares.`,
          `A <b>stock</b> is one company. An ${term("etf", "ETF")} is a fund that holds many investments at once, for example the 500 largest US companies (SPY, VOO) or Hong Kong's biggest companies (2800 Tracker Fund). For a beginner, a broad, cheap ETF is often the simplest way to spread money. Hong Kong ETFs also pay no stamp duty, so they cost less to trade than Hong Kong shares.`)}
        ${L.p(`<b>Leveraged and inverse ETFs</b> (names with 2x, 3x, "UltraPro", "Bear", "Short"; in Hong Kong, codes starting with 7) reset daily and decay in volatile markets. The site analyzes them but never recommends them for a portfolio.`,
          `<b>Leveraged and inverse ETFs</b> (names with 2x, 3x, "UltraPro", "Bear", "Short", and in Hong Kong codes starting with 7) are different: they reset every day and lose value over time in choppy markets. The site analyzes them but never suggests them for a portfolio.`)}
        ${L.p(`<b>Covered-call ETFs</b> (in Hong Kong, names ending in "CC", such as 3419) sell call options on their holdings: they pay high income and keep most of a decline, but forgo most of a large rally. They are not equivalent to a plain index fund such as 2800, so the site labels them and doesn't recommend them either.`,
          `<b>Covered-call ETFs</b> (in Hong Kong, names ending in "CC", such as 3419) sell options on what they hold: they pay a high income, keep most of a fall, but give away most of a big rise. They are not the same as a plain index fund such as 2800, so the site labels them and doesn't suggest them either.`)}</div>
      <div class="card"><h2>${L("Leverage", "Borrowing to invest (leverage)")}</h2>
        ${L.p(`With ${term("leverage", "leverage")} (a margin account), the broker finances part of the position. At 2x, a 10% decline costs 20% of equity, and a large enough decline triggers a ${term("margin_call", "margin call")}: add equity or be liquidated at the low. At 2x with a 25% ${term("maintenance_margin", "maintenance margin")} that happens after a 33% decline, by which point two thirds of the equity is gone.`,
          `With ${term("leverage", "leverage")} (a "margin account") the broker lends you money to buy more. At 2x, a 10% fall costs you 20%. Worse, if prices fall far enough the broker makes a ${term("margin_call", "margin call")}: pay in more money or it sells for you at the low. At 2x with a 25% ${term("maintenance_margin", "maintenance margin")} that happens after a 33% fall, and by then you have lost two thirds of your own money.${eg("you put in 100 and borrow 100 to buy 200 of a share. If it falls 33% to 134, you owe 100, so only 34 of your 100 is left.")}`)}
        ${L.p(`The site's short-horizon forecasts are most reliable about <b>volatility</b> (the ranges) and least reliable about <b>direction</b>, which is close to random from day to day. Every stock page therefore includes a <b>leverage check</b>: for a chosen leverage ratio it reports the probability of a margin call and of total loss over 1 day, 1 week and 1 month, the interest cost, and the largest overnight gaps, against which no margin call can protect.`,
          `The short-term forecasts on this site are most reliable about <b>how much prices swing</b> (the ranges), and least reliable about <b>which way</b> they go: day-to-day direction is close to a coin flip. So every stock page has a <b>leverage check</b>: for the leverage you choose, it shows the chance of a margin call and of losing everything over a day, a week and a month, the interest cost, and the biggest overnight price jumps, which no margin call can protect you from.`)}</div>
      <div class="card"><h2>${L("Principles", "Golden rules")}</h2><ul>
        ${L.li("<b>Diversify.</b> Hold no more than about 5–10% in any single stock, and diversify across sectors (banks, technology, utilities...) and both markets.", "<b>Spread your money (diversify).</b> Don't put more than about 5-10% in any one stock, and spread across different kinds of business (banks, technology, utilities...) and both markets.")}
        ${L.li("<b>Invest only capital you won't need for several years.</b> Equities can fall 30–50% in a bad year.", "<b>Only invest money you won't need for several years.</b> Shares can fall 30-50% in a bad year.")}
        ${L.li("<b>Expect some losing years.</b> Even a good forecast is often wrong; what matters is the odds over many decisions.", "<b>Expect some losing years.</b> Even a good forecast is wrong often; it is about the odds over many decisions.")}
        ${L.li("<b>Control costs.</b> Brokerage, stamp duty (Hong Kong) and currency conversion all reduce returns.", "<b>Watch costs.</b> Broker fees, stamp duty (Hong Kong) and currency conversion all eat into returns.")}
        ${L.li("<b>Not personal advice.</b> The site doesn't know your situation, taxes or objectives. If in doubt, consult a licensed adviser.", "<b>This is not personal advice.</b> It does not know your situation, taxes or goals. When in doubt, ask a licensed adviser.")}</ul></div>
      ${extra}
      <div class="card"><h2>${L("Glossary", "Glossary: every word explained")}</h2><table class="small stack"><tbody>${rows(0)}${rows(2)}</tbody></table></div>`;
  }

  // one tooltip element, positioned inside the window (hover on desktop, tap on phones)
  const tip = document.createElement("div");
  tip.id = "termtip";
  tip.setAttribute("role", "tooltip");
  document.addEventListener("DOMContentLoaded", () => document.body.appendChild(tip));
  function show(el) {
    if (!tip.isConnected) document.body.appendChild(tip);
    tip.textContent = el.getAttribute(L.mode() === "pro" ? "data-lp-tip" : "data-ln-tip");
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

  // Financial report analysis card (five years of reports)
  function financialCard(r) {
    const F = r.financials;
    if (!F || !F.years || !F.years.length) return "";
    const ys = F.years, last = ys[ys.length - 1], first = ys[0], c = F.currency || "";
    const big = (x) => isNum(x) ? (Math.abs(x) >= 1e9 ? (x / 1e9).toFixed(1) + "B" : Math.abs(x) >= 1e6 ? (x / 1e6).toFixed(0) + "M" : x.toFixed(0)) : "–";
    const p1 = (x) => window.METRICS.pct(x);
    const TYPE = { "full year": ["full-year", "full-year"], "interim": ["interim", "part-year (interim)"] };      // the two kinds the engine writes; an interim report covers 3, 6 or 9 months
    const notes = [];
    if (isNum(F.revenue_cagr)) notes.push(L(`Revenue CAGR over the last ${ys.length - 1} years: <b>${F.revenue_cagr >= 0 ? "+" : "−"}${p1(Math.abs(F.revenue_cagr))}</b> a year.`,
      `Sales ${F.revenue_cagr >= 0 ? "grew" : "shrank"} about <b>${p1(Math.abs(F.revenue_cagr))} a year</b> over the last ${ys.length - 1} years.`));
    const lc = F.latest_change || {}, M = window.METRICS, ch = M.profitChange(r);
    if (isNum(lc.rev_growth) || ch) {
      const ty = TYPE[lc.type] || [esc(lc.type || ""), esc(lc.type || "")];
      notes.push(L(`Latest ${ty[0]} results (period ending ${esc(window.METRICS.day(lc.period_end))}): ${isNum(lc.rev_growth) ? `revenue <b>${lc.rev_growth >= 0 ? "+" : "−"}${p1(Math.abs(lc.rev_growth))}</b> year over year` : "revenue growth not known"}; ${ch ? ch.say[0] : "earnings growth not known"}.`,
        `In the latest ${ty[1]} results (to ${esc(window.METRICS.day(lc.period_end))}), ${isNum(lc.rev_growth) ? `sales were <b>${lc.rev_growth >= 0 ? "up" : "down"} ${p1(Math.abs(lc.rev_growth))}</b> compared with a year earlier` : "we don't know how its sales changed"}; ${ch ? ch.say[1] : "we don't know how its profit changed"}.`));
    }
    // no newer accounts for over 16 months (a yearly report comes 12 months later, at most about 4 months after the year's end)
    const age = lc.period_end && r.price_date ? Math.round((Date.parse(r.price_date) - Date.parse(lc.period_end)) / 86400000 / 30.44) : 0;
    if (age > 16) notes.push(L(`<b>Old accounts:</b> these figures end ${age} months before the last price; our source has no later report. Later results have probably been published: check the company's website.`,
      `<b>These numbers are old:</b> they end ${age} months before the last price, and our source has nothing newer. Newer results have probably come out since, so look on the company's own website.`));
    if (isNum(last.net_margin)) {
      const cmp = isNum(first.net_margin) && ys.length > 1 ? (last.net_margin > first.net_margin + 0.01 ? ["up from", "up from"] : last.net_margin < first.net_margin - 0.01 ? ["down from", "down from"] : ["roughly unchanged from", "about the same as"]) : null;
      notes.push(L(`Net profit margin: <b>${p1(last.net_margin)}</b>${cmp ? ` (${cmp[0]} ${p1(first.net_margin)} in ${esc(first.year.slice(0, 4))})` : ""}.`,
        `It keeps <b>${p1(last.net_margin)}</b> of its sales as profit${cmp ? ` (${cmp[1]} ${p1(first.net_margin)} in ${esc(first.year.slice(0, 4))})` : ""}.`));
    }
    const q = M.roe(r, last), debt = M.debtKnown(r);
    if (isNum(last.roe) && !q.ok) notes.push(L(`Return on equity (ROE) is ${q.say[0]}.`, `Return on shareholders' money (ROE) is ${q.say[1]}.`));
    else if (isNum(last.roe)) notes.push(L(`Return on equity (ROE): <b>${p1(last.roe)}</b>${last.roe > 0.15 ? " (strong)" : last.roe < 0.05 ? " (weak)" : ""}.`,
      `Return on shareholders' money (ROE) is <b>${p1(last.roe)}</b>${last.roe > 0.15 ? ", which is strong" : last.roe < 0.05 ? ", which is weak" : ""}.`));
    if (last.debt_to_equity < 0) notes.push(L("Debt-to-equity: not meaningful, because shareholders' equity is below zero.", "Debt compared with shareholders' money: not meaningful, because on paper it owes more than it owns."));
    else if (debt === false && !r.financial) notes.push(L("Debt: not known (no figure on file).", "Debt: not known. Our data has no figure for it."));
    else if (isNum(last.debt_to_equity)) {
      const w = last.debt_to_equity > 2 ? ["high; normal for banks and insurers, a risk factor for others", "high; normal for banks and insurers, risky for others"] : last.debt_to_equity < 0.5 ? ["low", "low"] : null;
      notes.push(L(`Debt-to-equity: <b>${last.debt_to_equity.toFixed(2)}×</b>${w ? ` (${w[0]})` : ""}.`, `It owes <b>${last.debt_to_equity.toFixed(2)}×</b> as much as its shareholders have in the company (its equity)${w ? ` (${w[1]})` : ""}.`));
    }
    // cash compared with profit says nothing about a loss, and a bank's cash flow follows its loans and deposits, not its profit
    if (isNum(last.cash_conversion) && last.net_income > 0 && !r.financial) notes.push(last.cash_conversion < 0 ? L("Operating cash flow was negative although it reported a profit: monitor earnings quality.", "It reported a profit, but more cash left the business than came in, so check how solid that profit is.")
      : last.cash_conversion >= 0.9 ? L("Earnings are backed by operating cash flow (cash conversion of 0.9 or more).", "Profits are backed by real cash coming in (at least 90% of profit).")
      : L(`Only ${p1(last.cash_conversion)} of profit was converted into operating cash flow: monitor earnings quality.`, `Only ${p1(last.cash_conversion)} of its profit came in as real cash from the business, so check how solid that profit is.`));
    if (isNum(lc.net_issuance) && Math.abs(lc.net_issuance) > 0.01) notes.push(lc.net_issuance > 0
      ? L(`Share count increased about <b>${p1(Math.exp(lc.net_issuance) - 1)}</b> year over year (dilution).`, `It issued about <b>${p1(Math.exp(lc.net_issuance) - 1)}</b> more shares in a year (dilution: each existing share owns a smaller slice).`)
      : L(`Share count reduced about <b>${p1(1 - Math.exp(lc.net_issuance))}</b> year over year (buybacks).`, `It has about <b>${p1(1 - Math.exp(lc.net_issuance))}</b> fewer shares than a year ago (buybacks: it bought back its own shares, so each one left owns a bigger slice).`));
    const tn = F.report_tone || {};
    if (isNum(tn.tone)) {
      const w = tn.tone > 0.1 ? "positive" : tn.tone < -0.1 ? "negative" : "neutral";
      const chg = isNum(tn.previous) ? (tn.tone > tn.previous + 0.05 ? "more positive than" : tn.tone < tn.previous - 0.05 ? "more negative than" : "similar to") : null;
      notes.push(L(`Text sentiment of the latest report: ${w}${chg ? ` (${chg} the previous report)` : ""}.`, `The latest report's wording is ${w}${chg ? ` (${chg} the previous one)` : ""}.`));
    }
    const row = (pro, plain, f, fmt) => `<tr><td>${L(pro, plain)}</td>${ys.map((y) => `<td class="num">${fmt(y[f], y)}</td>`).join("")}</tr>`;
    const roeCell = (x, y) => { const z = M.roe(r, y); return !isNum(x) || z.ok ? p1(x) : `<span class="muted"${L.attr("title", z.say[0], z.say[1])}>${L("n.m.", "no meaning")}</span>`; };
    const ccCell = (x, y) => (isNum(x) && r.financial ? `<span class="muted"${L.attr("title", "Not meaningful for banks and insurers: their cash flow follows loans and deposits, not profit", "This says nothing about banks and insurers: their cash flow follows loans and deposits, not profit")}>${L("n.m.", "no meaning")}</span>`
      : isNum(x) && y.net_income <= 0 ? `<span class="muted"${L.attr("title", "Not meaningful: a net loss that year", "No meaning: it made a loss that year")}>${L("n.m.", "no meaning")}</span>` : x2(x));
    const x2 = (x) => isNum(x) ? x.toFixed(2) : "–", cur = "(" + esc(c) + ")";
    return `<div class="card"><h2>${L("Financial statement analysis", "Financial report analysis")}</h2>
      <ul class="small">${notes.map((n) => `<li>${n}</li>`).join("")}</ul>
      <div style="overflow:auto"><table class="small"><thead><tr><th>${L("Fiscal year ending", "Year ending")}</th>${ys.map((y) => `<th class="num">${esc(window.METRICS.day(y.year))}</th>`).join("")}</tr></thead><tbody>
        ${row(`Revenue ${cur}`, `Sales ${cur}`, "revenue", big)}${row(`Net income ${cur}`, `Profit after all costs, interest and tax ${cur}`, "net_income", big)}
        ${row("Gross margin", "Share of sales left after making the product (gross margin)", "gross_margin", p1)}${row("Operating margin", "Share of sales left after all running costs, before interest and tax (operating margin)", "operating_margin", p1)}${row("Net margin", "Share of sales kept as profit (net margin)", "net_margin", p1)}
        ${row("Return on equity (ROE)", "Profit for each 100 of shareholders' money (ROE)", "roe", roeCell)}${row("Return on assets (ROA)", "Profit for each 100 of everything it owns (ROA)", "roa", p1)}
        ${row("Debt / equity", "Debt for each 1 of shareholders' money (debt / equity)", "debt_to_equity", x2)}${row("Current ratio", "What it can turn into cash within a year, for each 1 it must pay within a year (current ratio)", "current_ratio", x2)}
        ${row("Cash conversion (operating cash flow / net income)", "Cash in for each 1 of profit (cash conversion)", "cash_conversion", ccCell)}${row(`Free cash flow ${cur}`, `Cash left after running and investing in the business ${cur}`, "free_cash_flow", big)}
        ${row("Dividend payout ratio", "Share of profit paid out as dividends (payout)", "payout", p1)}
      </tbody></table></div>
      ${L.p(`Source: ${esc(F.source || "company reports")}${F.last_results ? `; latest results published ${esc(window.METRICS.day(F.last_results))}` : ""}. Figures in the reporting currency (${esc(c)}).`,
        `From ${esc(F.source || "company reports")}${F.last_results ? `; latest results ${esc(window.METRICS.day(F.last_results))}` : ""}. Amounts in the reporting currency (${esc(c)}).`, "small muted")}</div>`;
  }

  window.PLAIN = { meaning, term, summary, guide, MINUTES, financialCard, etfIntro, strengthsWeaknesses, both, SECTION_PLAIN, CRITERIA, RATING_PLAIN, CONFIDENCE_PLAIN, GLOSSARY };
})();
