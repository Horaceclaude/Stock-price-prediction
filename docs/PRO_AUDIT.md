# Where the site falls short of professional standards, measured, and what was upgraded

December 2026. Every number below comes from the site's own out-of-sample tests and from the 1,144 securities
analyzed by the nightly run of December 12, 2026, before tonight's upgrades. "Out of sample" means scored on days or
years the models had not seen.

## First, an honest limit: what "100 times more accurate" can and cannot mean

- **Direction and returns cannot become 100 times more accurate, here or anywhere.** On this site the next-day,
  3-day and 1-week direction is right 51% of the time, and the 1-year return model's out-of-sample R² is 0.0001 in
  the US. The best quantitative funds work with forecast-to-return correlations of about 0.02 to 0.05. Anyone who
  claims much more for public stocks is overfitting or selling something.
- **What can improve by large factors:** errors in the data, ranges that hold as often as they claim, fair values
  that make sense next to the market, labels that carry information, and being honest about uncertainty. Tonight's
  upgrades target exactly those. For example, the confidence label went from 1 distinct value for all 1,144
  securities to a per-security rating with five levels.

## Function by function

| Function | Measured now | Why not professional or accurate enough | What professionals do | Done tonight | Next / not possible with free data |
|---|---|---|---|---|---|
| **Price data** | 49 of 1,144 securities carry a data warning (one-day doublings, removed bad prints, data breaks); 12 Hong Kong securities had no 5-minute bars | Free Yahoo data, no second source checked automatically; not dividend-adjusted on charts | Licensed consolidated feeds, two-source checks, corporate-action teams | Chart total-return mode (adjusted-close method, tested to 1e-12); per-day UTC offsets for 5-minute bars (daylight-saving weeks) | Cross-check closes against a second free source (Stooq) nightly. Real-time data needs exchange licenses |
| **Financial statements** | 997 of 1,000 stocks have statements (SEC or Yahoo), 2 parsed from HKEX announcements, 1 missing | Book value included preference shares and perpetual bonds (large at Chinese banks, e.g. CEB, Minsheng) and US banks' preferred stock | Common equity only for book value and ROE | Yahoo common equity and SEC equity minus preferred stock | Analysts' consensus estimates (FactSet, LSEG) are not free; they are the main thing missing from the US valuations |
| **Short-term ranges (1 day to 1 month)** | 80% ranges caught the move 78.9% (US stocks), 80.9% (HK stocks), 81.3% (US ETFs) and **76.6% (HK ETFs)** of the time; HK ETFs' 1-in-20 loss level was broken 6.6% of the time (should be 5%), mostly foreign- and mainland-market ETFs (semiconductors, ChiNext, STAR 50, gold, Taiwan, Nasdaq) | One model setting per security, never corrected by its own misses | Backtest ranges and recalibrate (banks' VaR backtesting; conformal prediction) | **Eq 87** split-conformal calibration per security. Tested on 276 real price histories, learned on earlier windows and scored on later ones: overall coverage stays at 80.0%, the average miss per security falls from 4.85 to 4.27 percentage points (the noise floor for that many windows is about 2.9) | Intraday realized volatility (HAR-RV from 5-minute bars) once enough nightly bars are archived. Option-implied volatility for every stock needs a paid options feed |
| **Direction / Quick trades** | Direction right 51% of the time; the Quick trades list did not beat holding the same stocks in a 2016-2026 backtest (US: market-like return with 2.2x the market's swings; HK: costs ate about 13 points a year) | The ranking is mostly a risk ranking when no tested signal exists | Show expected results after costs and the measured hit rate, or no ranking | Unchanged; the backtest report and warning stay | No free data makes short-term direction reliably predictable |
| **1-year forecast** | US: R² out of sample 0.0001, correlation 0.021 (t 2.3), no better than a naive forecast (Diebold-Mariano p 0.92); HK: correlation -0.03. 80% ranges miss 21.1% (US) and 17.7% (HK) of the time | The panel follows today's companies back in time (survivorship bias), which distorts signal tests | Point-in-time data that includes delisted firms (CRSP, Compustat) | The forecast already falls back to the required return when the model has no measured skill (calibration slope near 0) | Survivorship-free history is not free |
| **Fair value** | Median gap to the price: **US -32%, HK +23%**; 37% of US and 56% of HK stocks are more than 50% from their price; **20% of HK stocks show a fair value more than double the price** (mostly mainland banks and state-owned builders); the fair-value gap had no predictive power in 2012-2025 (correlation -0.012) | Accounts taken at face value: weak banks' profitability assumed to recover to the peer average, book values including perpetual bonds, peer medians that ignore profitability; no consensus growth in the US | Sector-specific valuation (banks on price-to-book versus return on equity), uncertainty-based margins of safety (Morningstar) | Common equity fix; **Eq 88** warranted price-to-book from return on equity for banks and insurers (Theil-Sen fit; HK R² 0.27, US 0.15), used only inside the range it was fitted on. Measured after the run: it barely moves the big Hong Kong bank gaps (see below) | Market-implied cost of equity with a mainland-bank sub-group (the main cause of the Hong Kong bank gaps); REIT and insurer models need data that is not free (funds from operations, embedded value) |
| **Score, rating, confidence** | Confidence was **"Medium" for all 1,144 securities**; no "Strong Buy" anywhere | Confidence depended only on market-wide tests | Per-stock uncertainty that sets how much margin of safety to require | **Eq 89** uncertainty rating (model disagreement, gap to the market, volatility): on December 12 data 9% Low, 26% Medium, 35% High, 23% Very high, 7% Extreme; it now sets the confidence (about 9% High, 61% Medium, 30% Low), the position-size multiplier, and the margin of safety: the score's value points and the value stars both need a discount of 20% (Low), 30% (Medium), 40% (High), 50% (Very high) or 75% (Extreme) for full marks. Before, the stars judged uncertainty from price swings alone, so they could contradict the new Uncertainty badge | No measured edge yet for the value score itself (its 1-year information coefficient is about zero), so this makes the labels consistent, not the forecasts sharper |
| **Position size, Invest my money, leverage check** | Sized with fractional Kelly, an expected-shortfall budget and liquidity, rounded to board lots | Used the same confidence multiplier for everyone | Risk budgets scaled by conviction and uncertainty | Now scaled by each security's own confidence | |
| **Bank-standard risk (stress tests, expected shortfall, default distance)** | Standard formulas, unit-tested | Inputs inherit the data limits above | Same models with licensed data | Ranges feeding them are now calibrated | |
| **YouTube & news** | Exact quotes, accuracy per source with a Beta(10,10) prior | Small samples: most sources have few scored calls | Track records over years | | Accumulates by itself every day |
| **Price chart** | Every range, style and indicator checked on real data; 1-day to 5-day changes equal the official closes | No real-time data, no drawing tools or alerts | TradingView-class charting | Total-return mode; Measure tool; 3-day range; Heikin Ashi, baseline, Stochastic, ATR, OBV | Real-time data and saved drawings need paid feeds and accounts |
| **Price simulator** | Matches the engine's simulators within 0.035 standard deviations; touch chances match the reflection principle | Spread came from the uncalibrated model | Calibrated risk models; implied volatility where available | Uses the calibrated variance (Eq 87) | Implied volatility for every stock needs a paid feed |
| **Track record** | Live scoring starts one year after the first archived forecasts (December 4, 2026) | Too young to judge | Multi-year audited records | Range calibration is now tested and reported every night | Fills in automatically from December 2027 |

## How the upgrades were checked

- **Eq 87**: `tests/test_pro_upgrades.py` (a model 20% too calm is detected and corrected on later windows) and the
  276-history replay above; the nightly run now reports raw and calibrated coverage on held-back windows for every
  market.
- **Eq 88**: the Theil-Sen fit recovers a known line despite banks priced for distress (`tests/test_pro_upgrades.py`).
- **Eq 89**: rating rises with model disagreement and with the gap to the market; ETFs use volatility only
  (`tests/test_pro_upgrades.py`); tooltip on every stock page shows the three parts.
- **Total return**: equal to the adjusted-close method to 1e-12 (`tests/test_site_js.py`); on real data HSBC's 5-year
  change is +173% on price and +271% with dividends reinvested.
- Full test suite: 157 tests passed (154 before the nightly run, plus 1 for the volatility archive and 2 for the margin
  of safety; the fixes below were added as checks inside existing tests).

## Measured after the first nightly run with the upgrades (December 14, 2026)

The run finished in 2 h 55 min (the first one re-downloads every company's accounts, because the equity field is new);
1,144 securities analyzed, none failed. What worked, and what did not:

- **Confidence now varies**: 18% High, 54% Medium, 27% Low (it was "Medium" for all 1,144). Uncertainty: 18% Low,
  24% Medium, 31% High, 21% Very high, 6% Extreme.
- **Eq 87 on held-back later windows** (80% range, raw model -> calibrated): Hong Kong ETFs next day 77.1% -> 78.0%
  (1-in-100 loss level broken 2.08% -> 1.74% of the time, should be 1%); US stocks 79.0% -> 79.3%; Hong Kong stocks
  81.8% -> 81.3%; US ETFs 81.6% -> 81.3%. One cell got slightly worse: Hong Kong ETFs over a week 76.0% -> 75.4% (only
  840 windows). Small steps, mostly the right way, as the replay predicted: the pooled ranges were close already, and
  the gain is in each security's own coverage. Calibration factors: median 1.00, 10% of securities below 0.91 and 10%
  above 1.08.
- **Common equity**: US companies with preferred shares now show ordinary shareholders' book value: US banks 8-14%
  lower (Goldman Sachs -12%, Citigroup -9%, Bank of America -9%), Public Storage -47%. No Hong Kong company moved by
  more than 2%: the free data does not separate the perpetual bonds some mainland banks count as equity.
- **Eq 88 fell short, and caused one problem, now fixed.** It barely moved the big Hong Kong bank gaps (China Bohai
  Bank +955% -> +913%), and extending its Hong Kong line (log P/B = -1.68 + 11.77 x ROE) to insurers with a one-off
  26-35% ROE gave price-to-books of 4 to 10 against 0.5 to 0.9 paid (New China Life went from +50% to +241%). The line
  is now used only inside the range of ROEs and price-to-books it was fitted on (5th-95th percentile). Replayed on this
  night's figures: New China Life +76%, China Life +42%, US financials above +100%: 2 -> 0. A 3-year average ROE was
  tested as well and not adopted: it fitted Hong Kong better (R² 0.23 -> 0.38) but ranked banks worse (rank correlation
  0.74 -> 0.64) and was worse on both counts in the US.
- **Why Hong Kong bank values stay high**: the residual-income model (two thirds of a bank's value) discounts at the
  CAPM cost of equity, 7.2-7.7% for mainland banks with betas of 0.5-0.6, and lets their ROE drift to the peer median
  of 8.7%, so it values them above book. The market pays 8-60% of book for them: it asks for far higher returns,
  mostly because it doubts their reported bad loans. Hong Kong financials' median gap is +73%. A market-implied cost
  of equity is the professional fix, but Hong Kong's "financials" group mixes mainland banks with HSBC, AIA and HKEX,
  and one rate for all of them would overvalue one kind and undervalue the other (HSBC would move from -26% to
  roughly -45%), so it needs a mainland-bank sub-group and its own test first. Until then these banks show Extreme or Very
  high uncertainty, Low confidence, a 50-75% margin of safety, and a warning next to their value stars.
- **ETF uncertainty fixed**: half of an ETF's volatility (its share in a stock's three-part rating) made leveraged
  funds look calm, e.g. a 3x S&P 500 fund (59% volatility) "Low uncertainty, High confidence". An ETF has no value
  estimate, so its uncertainty is now its whole volatility. Replayed on this night's figures: SPY, QQQ, gold and long
  Treasuries stay Low; 3x S&P 500 funds High; 3x Nasdaq Very high; single-stock 2x funds Extreme. ETF confidence goes
  from 121 High / 16 Medium / 7 Low to 81 / 42 / 21. ETFs and stocks without a fair value now also get their Eq 89
  line on the method list (179 of them had none).
- **Margin of safety**: replayed on this night's figures, it changes 23 of 965 stock ratings at the next run (15 Buy ->
  Hold, 4 Hold -> Reduce, 2 Hold -> Buy, 2 Reduce -> Hold; two of them only by rounding at 60 points); the median score
  change is 0 (range -4.3 to +2.1).
- **Website on real data**: every chart range, type and indicator, the Measure tool and all five simulator horizons
  passed on desktop and mobile for NVDA, AAPL, Tencent, HSBC, SPY and the Tracker Fund; the Uncertainty badge and
  the value stars name the same level on every page checked.

