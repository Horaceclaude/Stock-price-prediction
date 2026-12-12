# Price charts and price simulation: what 100+ platforms do, one by one

Checked in December 2026 for the stock pages of this site: the **Price chart** card and the **Price simulator** card.
Part 1 lists 120 platforms for charts, Part 2 lists 118 for simulation and probabilities, each one on its own row with
what it does. Part 3 says which ideas this site took, where they are, how they are checked, and which ideas it left out
and why.

## How this study was done, and its limits

- Sources: the platforms' own product pages, help centres and feature lists, plus reviews and comparison articles
  (listed at the end). No paid subscriptions, logins or hands-on tests of paid software were used.
- Each row says what those public pages describe, at the level of detail that could be confirmed. Where a detail could
  not be confirmed, it is left out rather than guessed. Example: no evidence was found of a built-in Monte Carlo tool
  in TrendSpider (only a competitor's review saying it has none), so TrendSpider appears only in Part 1.
- Products change often (names, owners, plans). A row describes the product as its public pages described it in
  December 2026; it is not an endorsement or a review.
- Some platforms appear in both parts, because they do both jobs (thinkorswim draws charts and calculates
  probabilities). They are counted once in each part.

---------------------------------------------------------------------------------------------------------------------

## Part 1 — Price charts: 120 platforms

### 1.1 Charting platforms and trading terminals (40)

| # | Platform | What its charts do |
|---|---|---|
| 1 | TradingView | Web, desktop and phone charts used by many brokers. Candles, hollow candles, bars, line, area, baseline, Heikin Ashi, Renko, Kagi, point and figure, line break and range bars; over 100 built-in indicators plus a very large library of community scripts (Pine Script); drawing tools; multi-chart layouts on paid plans; compare symbols; log and percentage scales; bar replay; alerts; paper trading; earnings, dividends and splits on the chart. |
| 2 | thinkorswim (Charles Schwab) | Desktop, web and phone. Hundreds of studies and custom thinkScript studies, drawing tools, flexible grids of charts, earnings and dividend markers, OnDemand replay of past trading days, volume profile and Monkey Bars, Active Trader ladder; options tools in Part 2. |
| 3 | TradeStation | Desktop and web. EasyLanguage indicators and strategies, backtesting and optimisation, many bar types (tick, volume, range, Renko, Kagi, point and figure), RadarScreen and Matrix, OptionStation Pro. |
| 4 | NinjaTrader | Desktop, futures first. NinjaScript indicators, chart trading, volumetric (order flow) bars and volume profile, Market Replay, Strategy Analyzer with optimisation and Monte Carlo (Part 2). |
| 5 | MetaTrader 4 (MetaQuotes) | 9 timeframes, about 30 built-in indicators, drawing objects, Expert Advisors and custom indicators in MQL4, strategy tester. |
| 6 | MetaTrader 5 (MetaQuotes) | 21 timeframes, 38 built-in indicators and 44 analytical objects, depth of market, economic calendar, MQL5 and a multi-threaded strategy tester. |
| 7 | cTrader (Spotware) | Charts with dozens of indicators and drawing tools, several chart modes, detachable charts, cBots and custom indicators in C#, backtesting. |
| 8 | MultiCharts | PowerLanguage (EasyLanguage-compatible) and .NET scripting, Heikin Ashi, Renko, Kagi, point and figure, volume profile, DOM trading, Portfolio Trader backtests, genetic optimisation. |
| 9 | Sierra Chart | Very configurable charts: number bars (footprint), market depth history, many bar types, replay, custom studies in C++ (ACSIL). |
| 10 | MotiveWave | Elliott wave, Fibonacci, Gann and harmonic pattern tools, strategy backtesting and optimisation, Java SDK. |
| 11 | eSignal | Real-time charts, EFS scripting, backtesting, many studies; the Advanced GET edition adds Elliott wave studies. |
| 12 | Optuma | Gann and Fibonacci tools, relative rotation graphs, point and figure, scripting and signal testing. |
| 13 | Investor/RT (Linn Software) | Charts, RTL scripting, scans, backtesting, market profile. |
| 14 | WealthLab | Strategy design in C# or building blocks, portfolio backtests, charts with indicators; Monte Carlo Lab extension (Part 2). |
| 15 | AmiBroker | AFL formula language for indicators, fast backtesting and optimisation, walk-forward testing, Monte Carlo (Part 2). |
| 16 | ProRealTime | Web and desktop charts down to tick level, ProBuilder indicators, ProBacktest, ProScreener, volume by price. |
| 17 | Bookmap | Order-book heatmap (where resting orders sat over time), traded-volume dots, order flow, replay. |
| 18 | Jigsaw Trading | Order-flow DOM, reconstructed tape, replay for practising. |
| 19 | ATAS | Footprint (cluster) charts, volume profile, DOM, market replay. |
| 20 | Quantower | Multi-broker platform: footprint, VWAP and volume profile tools, DOM Surface, C# plug-ins. |
| 21 | TrendSpider | Automatic trendline and pattern detection, multi-timeframe analysis, Raindrop charts, seasonality, heatmaps, no-code strategy tester, alerts. |
| 22 | StockCharts | SharpCharts and the Advanced Charting Platform, point and figure, CandleGlance, relative rotation graphs, PerfCharts (performance comparison), seasonality charts, scans. |
| 23 | TC2000 | Charts with drawing and condition formulas, EasyScan scanning, flexible layouts, option trading from the chart. |
| 24 | Finviz | Screener with snapshot charts, automatic trendlines, channels and patterns on charts, market heat maps; interactive charts and backtests on the paid plan. |
| 25 | MarketSurge (Investor's Business Daily, formerly MarketSmith) | Daily and weekly charts with the relative-strength line, IBD ratings, base-pattern recognition (cup with handle, flat base) and fundamentals beside the chart. |
| 26 | ChartMill | Technical rating and setup rating, pattern detection, screener with charts. |
| 27 | Barchart | Interactive charts with many studies and templates, spread charts, Barchart Opinion signals; options pages in Part 2. |
| 28 | Koyfin | Price and fundamental charts over time, comparisons, custom formulas, dashboards, technical indicators. |
| 29 | YCharts | Fundamental charts (valuation and financial ratios over time), comparison charts, scatter plots; Scenarios in Part 2. |
| 30 | Stock Rover | Charts of price and fundamental metrics over time, comparisons with peers and indexes, research reports. |
| 31 | Seeking Alpha | Price charts with comparisons and key events, quant ratings beside the chart. |
| 32 | Morningstar | Total-return and price charts, comparisons, Morningstar's fair value estimate shown against the price. |
| 33 | GuruFocus | Interactive charts with the GF Value line, historical valuation ranges, insider trades on the chart. |
| 34 | Simply Wall St | Price history with events, fair-value (DCF) bar and the "snowflake" score picture. |
| 35 | WallStreetZen | Price chart with analysts' price-target range (low, average, high) as a forecast cone, Zen score. |
| 36 | Zacks | Price, consensus estimate and earnings-surprise chart, Zacks Rank. |
| 37 | Trade Ideas | Real-time scanners, AI trade ideas, charts with signal markers, OddsMaker backtests of alert strategies. |
| 38 | Tickeron | AI pattern search on charts with a confidence level for each pattern, AI trading robots. |
| 39 | Bloomberg Terminal | GP (price graph) and GIP (intraday) with technical studies and event markers, custom graphs, comparisons of total return, BTST backtesting. |
| 40 | LSEG Workspace (formerly Refinitiv Eikon) | Charting app with technical studies, comparisons and event overlays, Excel add-in. |

### 1.2 Data and quote websites and apps (20)

| # | Platform | What its charts do |
|---|---|---|
| 41 | Yahoo Finance | Ranges 1D, 5D, 1M, 6M, YTD, 1Y, 5Y and All; full-screen interactive chart with chart types, comparisons, technical indicators and dividend, split and earnings markers. |
| 42 | Google Finance | Simple line chart with ranges 1D, 5D, 1M, 6M, YTD, 1Y, 5Y and Max, the previous close as a dashed line on the 1-day chart, comparisons with other stocks and indexes. |
| 43 | Apple Stocks (iPhone, iPad, Mac) | Line chart with ranges from 1 day to all history, the previous close line, touch to read a price, and touch with two fingers to measure the change between two dates. |
| 44 | Microsoft Start Money (MSN Money) | Quote charts with ranges, comparisons and watchlists. |
| 45 | Investing.com | Interactive charts with many indicators, a technical summary (buy/sell from moving averages and oscillators), pivot points, economic calendar. |
| 46 | MarketWatch | Quote charts with ranges, comparisons and indicators. |
| 47 | CNBC | Quote charts with ranges and comparisons, extended-hours prices. |
| 48 | FactSet Workstation | Price, estimates and fundamentals on one chart, events and comparisons. |
| 49 | S&P Capital IQ Pro | Charts of price and financials, comparisons, corporate events. |
| 50 | Macrotrends | Long-history line charts of price and of financial ratios (decades). |
| 51 | Stockanalysis.com | Price charts with ranges and comparisons beside financial statements. |
| 52 | Sharesight | Portfolio-tracker charts: portfolio value and performance against a benchmark, dividends received. |
| 53 | Nasdaq.com | Quote charts with ranges, comparisons, after-hours and pre-market charts. |
| 54 | Reuters (LSEG) quote pages | Quote charts with ranges for listed companies. |
| 55 | Financial Times markets data | Interactive charts with comparisons and events for global stocks and indexes. |
| 56 | The Wall Street Journal markets data | Quote charts with ranges and comparisons. |
| 57 | Hong Kong Exchanges (HKEX) website | Stock pages with price charts over several ranges and turnover. |
| 58 | Sina Finance (新浪财经) | K-line (candle) charts with red for up and green for down, intraday "time-sharing" chart, MA, MACD, KDJ and other indicators. |
| 59 | East Money (东方财富) | K-line charts with indicators (MA, MACD, KDJ, BOLL, RSI), capital-flow charts, Choice terminal for professionals. |
| 60 | Xueqiu / Snowball (雪球) | K-line charts with indicators and community posts beside the chart. |

### 1.3 Brokers' platforms and apps (35)

| # | Platform | What its charts do |
|---|---|---|
| 61 | Interactive Brokers Trader Workstation | Charts with many studies and bar types, ChartTrader (trading from the chart), option analytics; Probability Lab in Part 2. |
| 62 | IBKR Mobile and Client Portal | Phone and web charts with studies and drawing tools. |
| 63 | Fidelity Active Trader Pro | Charts with technical indicators, pattern recognition, event markers; Probability Calculator in Part 2. |
| 64 | Power E*TRADE (Morgan Stanley) | Charts with many studies, drawing tools, pattern recognition, options risk graphs. |
| 65 | Merrill Edge MarketPro | Charts with studies and drawing tools, streaming quotes. |
| 66 | Vanguard | Basic price charts with ranges. |
| 67 | Robinhood (app and Robinhood Legend) | App: line or candle charts with ranges and extended hours. Legend (desktop): multi-chart layouts with many indicators. |
| 68 | Webull | Candles with many indicators, drawing tools, multi-chart layouts, extended hours, Level 2; options probability tools in Part 2. |
| 69 | moomoo / Futu NiuNiu (富途牛牛) | Dozens of indicators and drawing tools, capital-flow charts, broker queue for Hong Kong stocks, a choice of red-up/green-down or green-up/red-down colours. |
| 70 | Tiger Brokers (Tiger Trade) | Charts for US, Hong Kong and Singapore stocks with indicators and drawing tools. |
| 71 | tastytrade | Charts with studies inside an options-first platform; probability tools in Part 2. |
| 72 | Firstrade | Charts with studies; OptionsPlay ideas in Part 2. |
| 73 | Public.com | Simple price charts with ranges beside fundamentals. |
| 74 | SoFi Invest | Simple price charts with ranges. |
| 75 | eToro | ProCharts (several instruments on one screen) and charts with indicators and drawing tools. |
| 76 | Saxo (SaxoTraderGO and SaxoTraderPRO) | Charts with indicators and drawing tools, trading from the chart, multi-screen layouts on PRO. |
| 77 | IG | Web platform charts with indicators, also ProRealTime and MetaTrader. |
| 78 | CMC Markets (Next Generation) | Charts with many indicators, drawing tools and a pattern-recognition scanner. |
| 79 | Plus500 | Charts with indicators and drawing tools. |
| 80 | Trading 212 | Charts with indicators and drawing tools. |
| 81 | DEGIRO | Basic price charts. |
| 82 | Lightspeed | Lightspeed Trader charts, hot keys, direct order routing. |
| 83 | Cobra Trading (DAS Trader Pro) | Charts with studies, hot keys, Level 2. |
| 84 | TradeZero (ZeroPro) | Charts with studies, Level 2, hot keys. |
| 85 | Zerodha Kite | Two chart engines to choose from (ChartIQ and TradingView), indicators and drawings. |
| 86 | Upstox | ChartIQ and TradingView charts. |
| 87 | Bright Smart Securities (耀才證券) | Hong Kong trading app with price charts and indicators. |
| 88 | Phillip Securities (POEMS) | Charts with indicators in POEMS platforms. |
| 89 | uSMART | Hong Kong/US trading app with price charts and indicators. |
| 90 | HSBC Hong Kong (HSBC HK app) | Stock pages with price charts over several ranges. |
| 91 | Hang Seng Bank (Hang Seng Invest Express) | Stock price charts over several ranges. |
| 92 | Bank of China (Hong Kong) mobile banking | Stock price charts over several ranges. |
| 93 | Tencent self-selected stocks (腾讯自选股) | K-line charts with indicators and red-up colours. |
| 94 | Tonghuashun (同花顺) | K-line charts with indicators (including KDJ), capital-flow charts, iFinD terminal. |
| 95 | AAStocks (阿斯達克) | Hong Kong quotes with intraday and historical technical charts (moving averages, Bollinger, RSI, MACD and more). |

### 1.4 Hong Kong information sites (5)

| # | Platform | What its charts do |
|---|---|---|
| 96 | etnet (經濟通) | Hong Kong quotes with intraday and technical charts and indicators. |
| 97 | Quamnet (華富財經) | Hong Kong quotes and charts. |
| 98 | Yahoo Finance Hong Kong (Chinese edition) | Hong Kong quotes with the interactive Yahoo chart (ranges, indicators, comparisons). |
| 99 | Investing.com Hong Kong edition | Chinese-language interactive charts and technical summaries for Hong Kong stocks. |
| 100 | Hong Kong Economic Journal (信報) market pages | Quote pages with price charts. |

### 1.5 Charting libraries: the engines behind many of the above (20)

| # | Library | What it draws |
|---|---|---|
| 101 | TradingView Lightweight Charts (used on this site) | Open source (Apache-2.0), small. Candlestick, bar, line, area, baseline and histogram series, several panes (version 5), normal, log, percentage and indexed price scales, markers, price lines, crosshair, time scale. |
| 102 | TradingView Advanced Charts (Charting Library) | The full TradingView chart for websites (licence on request): 100+ indicators, drawing tools, many chart types; the site supplies the data feed. |
| 103 | ChartIQ | Commercial HTML5 library used by many brokers and quote sites: studies, drawings, many chart types, comparison, add-ons for options and term structures. |
| 104 | Highcharts Stock | Range-selector buttons (1m, 3m, 6m, YTD, 1y, All), navigator, flags for events, compare mode in percent, automatic data grouping, technical-indicator module, stock-tools toolbar. |
| 105 | amCharts 5 Stock Chart | Stock toolbar with indicators, drawing tools, period selector, comparison, series-type switcher. |
| 106 | AnyChart AnyStock | Technical indicators, drawing tools, data grouping, scroller. |
| 107 | SciChart | Very fast WebGL/WebAssembly charts (also WPF, iOS, Android) for large financial data sets. |
| 108 | LightningChart JS Trader | Trading chart library with built-in indicators and drawing tools. |
| 109 | Plotly | Open source candlestick and OHLC traces, range slider and range-selector buttons. |
| 110 | Apache ECharts | Open source candlestick (K-line) series, data zoom, mark points and lines; K-line examples with moving averages. |
| 111 | Chart.js with chartjs-chart-financial | Open source candlestick and OHLC chart types for Chart.js. |
| 112 | ApexCharts | Open source candlestick and box-plot charts with annotations. |
| 113 | KLineChart | Open source K-line library: MA, EMA, BOLL, MACD, KDJ, RSI and more, drawing overlays. |
| 114 | D3fc and react-financial-charts | D3-based open source building blocks for financial charts. |
| 115 | Syncfusion Stock Chart | Indicators, trendlines, period selector, range navigator. |
| 116 | Telerik Kendo UI StockChart | OHLC and candlestick with a navigator. |
| 117 | FusionCharts FusionTime | Time-series charts with candlesticks and event markers. |
| 118 | Google Charts | Candlestick chart type. |
| 119 | mplfinance (Python) | Candles, OHLC, Renko and point and figure, moving averages and volume from matplotlib. |
| 120 | Bokeh (Python) | Interactive web charts; candlesticks built from bars and segments. |

### 1.6 What the 120 have in common, and what the chart on this site took

Almost every platform above offers the same core. That core is what this site's chart now does:

| Common feature | Seen in (examples) | On this site |
|---|---|---|
| Range buttons from one day to all history | Yahoo Finance, Google Finance, Apple Stocks, Highcharts Stock | 1D, 3D, 5D (5-minute bars), 1M, 3M, 6M, YTD, 1Y, 3Y (daily), 5Y, MAX (weekly) |
| Candles, bars, line, area | nearly all | yes |
| Baseline (above/below a starting price) | TradingView, Lightweight Charts | yes: green above, red below the range's starting price |
| Heikin Ashi | TradingView, thinkorswim, MultiCharts, Webull | yes, computed over the whole history; the scale shows the real last price |
| Volume under the price | nearly all | yes (up/down coloured) |
| Moving averages (SMA, EMA) | nearly all | SMA 20, 50, 200 and EMA 20 |
| Bollinger bands, RSI, MACD, Stochastic, ATR, OBV, VWAP | the indicator menus of TradingView, thinkorswim, StockCharts, MetaTrader, Webull, moomoo, Chinese apps (KDJ is a stochastic variant) | all seven, with the textbook settings, tested against independent code |
| Compare with an index, in percent | Yahoo, Google, TradingView, Highcharts, StockCharts PerfCharts | yes, S&P 500 or Hang Seng Index, both measured from the same starting close |
| Log scale | TradingView, thinkorswim, StockCharts | yes |
| Dividend and results markers | Yahoo, thinkorswim, Bloomberg | yes (D and R markers) |
| Previous close line on the 1-day chart | Google Finance, Apple Stocks | yes, the official previous close |
| Crosshair read-out (open, high, low, close, change, volume, indicator values) | nearly all | yes |
| Red for up (Hong Kong and mainland style) | Futu/moomoo, Sina, East Money, Tonghuashun | option in the menu |
| Range statistics (change, high, low, 52-week range) | Yahoo, Google, broker apps | yes |
| Measure the change between two points | Apple Stocks (two-finger touch), TradingView (measure tool) | 📏 Measure: two clicks give the change, the number of bars and calendar days, and the high and low in between |

Left out on purpose, and why:

- **Real-time streaming prices.** Licensed real-time data costs money and the site updates once a night; the 1D to 5D
  charts say "as of the nightly update (not live)".
- **Drawing tools, alerts, multi-chart layouts, scripting languages.** They need accounts and servers to store work and
  send alerts; this site is free and static.
- **Hundreds of indicators and automatic pattern recognition.** More indicators mostly add ways to see patterns that
  are not there; the seven kept are the most widely used and the patterns detected by software are unreliable signals.
- **Renko, Kagi, point and figure, footprint and order-book heatmaps.** Niche, and order-flow charts need tick data.
- **Bar replay.** Needs long intraday history, which free data does not provide.

---------------------------------------------------------------------------------------------------------------------

## Part 2 — Price simulation, probabilities and Monte Carlo: 118 platforms

"Simulation" means different things on different platforms. They are grouped by what they simulate: the chance that a
price ends or touches a level (brokers and options sites), the spread of a trading strategy's results (backtesting
tools), a portfolio or retirement plan (planners), a bank's risk (institutional systems), anything you build yourself
(spreadsheet and code tools), and practice trading (paper trading and replay).

### 2.1 Brokers' probability calculators (14)

| # | Platform | What it simulates or calculates |
|---|---|---|
| 1 | thinkorswim Probability Analysis (Charles Schwab) | On the Analyze tab: a probability cone for a stock, the chance of finishing above, below or between price levels by a date and of touching them before then, with the volatility and date chosen by the user. Option chains also show probability of expiring in the money and of touching. |
| 2 | thinkorswim Market Maker Move | The size of the move the options market prices in around an event such as earnings. |
| 3 | Interactive Brokers Probability Lab | Shows the probability distribution implied by option prices as bars; the user drags the bars to draw their own view, and the tool lists option strategies that fit that view. |
| 4 | Schwab Trade & Probability Calculator (StreetSmart Edge help pages) | Black-Scholes calculations: the chance a stock is above, below or between prices on a date, theoretical option values; the help pages warn not to decide on these values alone. |
| 5 | Fidelity Probability Calculator | The chance a stock or index trades above, below or between target prices by a date, from implied volatility (option analytics by Hanweck). |
| 6 | Ally Invest Probability Calculator | Uses implied volatility to estimate how likely a price target is to be reached; Ally's managed portfolios use Monte Carlo goal projections (published methodology). |
| 7 | Robinhood options chain | "Chance of profit" for long and short positions (the theoretical chance of making at least $0.01 if held to expiration) and "probability ITM"; Options Strategy Builder. |
| 8 | Webull | Options "probability of profit" (a normal-distribution calculation from the breakeven and implied volatility, at expiration) and a probability analysis for a move around earnings or another catalyst. |
| 9 | tastytrade | Probability of profit on every options order, the expected move on the option chain, IV rank. |
| 10 | Power E*TRADE | Strategy Optimizer that ranks options strategies for a price outlook, profit-and-loss risk graphs. |
| 11 | TradeStation OptionStation Pro | Options analysis with risk graphs, position search and theoretical values. |
| 12 | moomoo / Futu | Options strategy builder with a profit-and-loss chart over prices. |
| 13 | Firstrade with OptionsPlay | OptionsPlay strategy ideas with risk and reward charts. |
| 14 | Options Industry Council (OptionsEducation.org) | Free calculators, including a probability calculator powered by IVolatility (delayed data). |

### 2.2 Options and volatility websites (14)

| # | Platform | What it simulates or calculates |
|---|---|---|
| 15 | IVolatility Probability Calculator | Chance of finishing above, below or between two prices and of touching them, using implied or historical volatility (at-the-money implied volatility by default); a Price Band Calculator gives the price range for a chosen probability. |
| 16 | Optionistics Probability Calculator | Splits the probability into below a lower bound, between two bounds and above an upper bound, from option prices; free. |
| 17 | McMillan's Probability Calculator (The Option Strategist) | Software that estimates the chance of a stock reaching a price at any time during a period (not only at the end), used in Lawrence McMillan's option strategy work. |
| 18 | OptionStrat | Strategy visualiser with profit-and-loss over price and time, chance of profit, and an Optimizer that suggests strategies for a target price and date. |
| 19 | Option Alpha | Probability-of-profit teaching, options backtester and automated trading bots. |
| 20 | Market Chameleon | Implied earnings moves compared with past earnings moves, implied volatility rankings, option volume. |
| 21 | OptionCharts | Expected move for each expiration, profit-and-loss charts for strategies, max pain. |
| 22 | Barchart options pages | Expected move (85% of the at-the-money straddle, or one standard deviation from at-the-money implied volatility), max pain chart, volatility term structure. |
| 23 | Option Samurai | Scanner of option strategies ranked by probability of profit, expected return and maximum loss. |
| 24 | OptionsProfitCalculator.com | Free profit-and-loss tables and charts of strategies over time and price. |
| 25 | ORATS | Historical options data, strategy backtester, implied earnings moves and volatility forecasts. |
| 26 | OptionNet Explorer | Options backtesting by replaying historical option prices day by day, risk graphs. |
| 27 | OptionVue | Options analysis with risk graphs, theoretical values and backtesting. |
| 28 | Hoadley Trading & Investment Tools | Excel add-ins: option pricing, Monte Carlo simulation of portfolios, value at risk. |

### 2.3 Backtesting tools that simulate a strategy's results (22)

| # | Platform | What it simulates |
|---|---|---|
| 29 | NinjaTrader Strategy Analyzer | Monte Carlo simulation: reshuffles a backtest's trades many times to show the spread of profits and drawdowns. |
| 30 | AmiBroker | Monte Carlo on backtest trades: distributions of final equity and of drawdowns, by percentile. |
| 31 | WealthLab Monte Carlo Lab | Trade scramble, equity-curve scramble and synthesised returns from the raw trades; probability of reaching profit targets; drawdown graph. |
| 32 | Build Alpha | Robustness tests: Monte Carlo reshuffle and resample, noise tests, out-of-sample tests, comparison with random strategies. |
| 33 | StrategyQuant X | Strategy generator with Monte Carlo robustness tests (very many runs) and walk-forward matrix. |
| 34 | QuantAnalyzer | Analysis of strategy portfolios with Monte Carlo and what-if tests. |
| 35 | Adaptrade Market System Analyzer | Monte Carlo analysis of position sizing on a list of trades. |
| 36 | Equity Monaco (TickQuest) | Free Monte Carlo simulator for trading-system trade lists. |
| 37 | Edge Engine | Free Monte Carlo simulator for traders of stocks, forex, futures and crypto. |
| 38 | TradeZella | Trading journal with a Monte Carlo equity-curve simulator. |
| 39 | Pineify | Browser Monte Carlo simulation tool for strategies and an equity-curve simulator. |
| 40 | TradingView community scripts | Open source Monte Carlo scripts, for example "Monte Carlo Simulation - Your Strategy" (normal-distribution and bootstrap methods), "Monte Carlo Simulation Builder", "Strategy Forecast Engine"; random-walk price scripts. |
| 41 | MetaTrader 5 Strategy Tester | Multi-threaded backtests, genetic optimisation, random execution delays, forward tests; Monte Carlo through MQL5 Market add-ons such as "Monte Carlo Equity Projection". |
| 42 | TradeStation Walk-Forward Optimizer and Portfolio Maestro | Walk-forward analysis and portfolio-level backtests. |
| 43 | MultiCharts Portfolio Trader | Portfolio-level backtests and optimisation. |
| 44 | QuantConnect | Cloud backtests with the open source LEAN engine and research notebooks where users code their own simulations. |
| 45 | Portfolio123 | Simulated strategies: backtests of ranking systems with rebalancing and costs. |
| 46 | Composer | No-code strategy backtests. |
| 47 | Trade Ideas OddsMaker | Backtests of alert-based strategies: win rate and profit of past signals. |
| 48 | TrendSpider strategy tester | No-code backtests of chart strategies (no built-in Monte Carlo found). |
| 49 | Tickeron AI robots | Backtested track records and confidence levels of AI signals. |
| 50 | Backtrader (Python) | Open source event-driven backtesting library for simulating strategies on historical prices. |

### 2.4 Portfolio and retirement planners (25)

| # | Platform | What it simulates |
|---|---|---|
| 51 | Portfolio Visualizer | Monte Carlo simulation of a portfolio from historical returns, statistical returns or a chosen model, with contributions, withdrawals and inflation; percentile paths and chance of success. |
| 52 | YCharts Scenarios | Monte Carlo with 1,000 projection paths per asset class, contributions and withdrawals, shown in client reports. |
| 53 | Nitrogen (formerly Riskalyze) | Risk Number and a six-month "95% historical range" of gains and losses, built from historical data (the company says it is not a forecast). |
| 54 | MoneyGuidePro (Envestnet) | Goals-based plans with a Monte Carlo probability of success. |
| 55 | eMoney Advisor | Monte Carlo projections in financial plans. |
| 56 | RightCapital | Retirement analysis with a Monte Carlo probability of success. |
| 57 | Orion Planning | Goal planning with Monte Carlo. |
| 58 | Money Tree Software | Financial-planning software with Monte Carlo analysis. |
| 59 | WealthTrace | Retirement planning with Monte Carlo simulation. |
| 60 | Boldin (formerly NewRetirement) | Monte Carlo chance of success for a retirement plan. |
| 61 | ProjectionLab | Life-plan projections with Monte Carlo simulations and historical backtesting. |
| 62 | Empower (formerly Personal Capital) Retirement Planner | Monte Carlo retirement projections. |
| 63 | Fidelity retirement planning | Simulation-based retirement analysis and score. |
| 64 | Vanguard Retirement Nest Egg Calculator | The chance savings last through retirement, from simulations based on historical returns. |
| 65 | T. Rowe Price Retirement Income Calculator | Retirement income from simulated market scenarios. |
| 66 | Ally Invest managed portfolios | Monte Carlo goal projections (published methodology). |
| 67 | Betterment | Goal projections with a range of outcomes from simulated markets. |
| 68 | Wealthfront Path | Financial-planning projections with Monte Carlo simulation. |
| 69 | cFIREsim | Retirement withdrawals tested over every historical starting year. |
| 70 | FIRECalc | Retirement withdrawals tested over historical sequences since 1871. |
| 71 | FI Calc (ficalc.app) | Historical simulations of retirement withdrawal strategies. |
| 72 | Portfolio Charts | Calculators using historical sequences: rolling returns, retirement spending, drawdowns. |
| 73 | Morningstar Direct and advisor tools | Asset-allocation and planning analytics, including simulated outcome ranges. |
| 74 | Flexible Retirement Planner | Free retirement planner built on Monte Carlo simulation. |
| 75 | Alteryx | Analytics platform with simulation-sampling tools; a published use case simulates stock prices with Monte Carlo. |

### 2.5 Institutional risk systems (10)

| # | Platform | What it simulates |
|---|---|---|
| 76 | MSCI RiskMetrics RiskManager | Value at risk by historical, Monte Carlo and parametric methods, stress tests and scenarios. |
| 77 | Bloomberg MARS | Multi-asset risk: valuation, value at risk, stress tests, scenario analysis. |
| 78 | Bloomberg PORT | Portfolio analytics: factor risk model, value at risk, scenarios, performance attribution. |
| 79 | FactSet portfolio risk | Risk models, value at risk and stress tests for multi-asset portfolios. |
| 80 | SimCorp Axioma Risk | Multi-asset risk with factor models and simulation-based value at risk. |
| 81 | Numerix | Monte Carlo pricing of derivatives and valuation adjustments. |
| 82 | Moody's Analytics Scenario Generator | Economic scenario generator: thousands of simulated paths for rates, equities and credit, used by insurers. |
| 83 | Conning GEMS | Economic scenario generator for insurers and pension funds. |
| 84 | SAS risk management | Simulation-based market and credit risk. |
| 85 | Murex MX.3 | Banks' trading and risk platform: value at risk, expected shortfall, simulations and stress tests. |

### 2.6 Spreadsheet, maths and programming tools (14)

| # | Platform | What it simulates |
|---|---|---|
| 86 | @RISK (Lumivero, formerly Palisade) | Excel add-in for Monte Carlo simulation with fitted distributions, correlations and tornado charts. |
| 87 | Oracle Crystal Ball | Excel add-in for Monte Carlo simulation and forecasting. |
| 88 | ModelRisk (Vose Software) | Excel add-in for Monte Carlo with copulas and time-series models such as geometric Brownian motion. |
| 89 | Analytic Solver (Frontline Systems) | Excel simulation and optimisation. |
| 90 | RiskAMP | Low-cost Excel add-in for Monte Carlo simulation. |
| 91 | Microsoft Excel | Monte Carlo with RAND, NORM.INV and data tables (Microsoft's own guide). |
| 92 | MATLAB Financial and Econometrics Toolboxes | Simulation of stochastic differential equations (geometric Brownian motion and others) and of GARCH models. |
| 93 | QuantLib | Open source library with Monte Carlo engines and path generators for option pricing. |
| 94 | Python arch package | GARCH estimation, simulation and bootstrap forecasts (filtered historical simulation), the method this site's short-horizon simulator follows. |
| 95 | R rugarch | GARCH simulation, path forecasts and bootstrap forecasts. |
| 96 | Wolfram Mathematica | Random processes such as geometric Brownian motion simulated with RandomFunction. |
| 97 | Lumina Analytica | Visual modelling software with Monte Carlo simulation. |
| 98 | Minitab | Monte Carlo simulation for forecasts and processes. |
| 99 | GoldSim | General Monte Carlo simulation software for systems that change over time. |

### 2.7 Paper trading and market replay (14)

| # | Platform | What it simulates |
|---|---|---|
| 100 | thinkorswim paperMoney | Virtual trading with live market data. |
| 101 | TradingView Paper Trading and Bar Replay | Virtual orders on charts; replaying past bars one by one. |
| 102 | NinjaTrader Market Replay | Replaying recorded market data with a simulated account. |
| 103 | Webull paper trading | Virtual money account in the app. |
| 104 | moomoo paper trading | Virtual money account in the app. |
| 105 | Investopedia Stock Simulator | Virtual trading games with rankings. |
| 106 | MarketWatch Virtual Stock Exchange | Virtual trading games. |
| 107 | Wall Street Survivor | Courses with a stock market simulator. |
| 108 | HowTheMarketWorks | Free stock market game for schools. |
| 109 | Tradingsim | Replay of historical trading days for practising day trading. |
| 110 | Forex Tester | Desktop trading simulator on historical data. |
| 111 | FX Replay | Browser replay of past markets for practice. |
| 112 | Soft4FX | Simulator plug-in for MetaTrader. |
| 113 | Interactive Brokers paper trading account | Simulated account with the same platform. |

### 2.8 More tools (5)

| # | Platform | What it simulates |
|---|---|---|
| 114 | MiniWebtool Monte Carlo stock simulator | Free browser simulation of stock price paths from a drift and volatility. |
| 115 | MATLAB File Exchange "Monte Carlo Stock Price Predictor" | Geometric Brownian motion simulation reporting mean price, chances of a rise or fall and extreme prices. |
| 116 | StockTrak | Virtual trading simulations used in university courses, across several asset classes. |
| 117 | eToro virtual portfolio | A practice account with virtual money on the same platform. |
| 118 | Interactive Brokers Risk Navigator | What-if scenarios and stress tests on a whole portfolio (moves in price, volatility and time). |

### 2.9 What they have in common, and what the simulator on this site took

| Common feature | Seen in (examples) | On this site |
|---|---|---|
| Chance of ending above / below / between prices by a date | Schwab, Fidelity, thinkorswim, IVolatility, Optionistics | yes: ends at or above the target, at or below the stop, between them (the three add up to 100%) |
| Chance of touching a price at any time, not only at the end | thinkorswim, IVolatility, McMillan | yes, with a Brownian-bridge correction between daily closes so a touch during the day is not missed |
| Which comes first, target or stop | trade-planning tools | yes |
| Probability of profit (at least one cent) at the end | Robinhood, Webull, tastytrade, OptionStrat | "You end with a gain after costs" (costs included, which most of them leave out) |
| Expected move (one standard deviation) | tastytrade, Barchart, OptionCharts, thinkorswim | yes, with the share of simulated paths that ended inside it |
| Price band for a probability | IVolatility Price Band Calculator, Nitrogen 95% range | 1 in 20, 1 in 4, middle, 1 in 4 best, 1 in 20 best |
| Fan of paths and percentile bands | Portfolio Visualizer, YCharts, retirement planners, thinkorswim cone | yes: 40 sample paths, 50% and 90% bands, recent history on the left |
| Drawdown along the way | AmiBroker, WealthLab, NinjaTrader | typical worst drop and the 1-in-20 worst drop |
| The user's own volatility | Schwab, IVolatility (implied or historical), thinkorswim | volatility box (the model's yearly figure by default) |
| Number of runs and "run again" | Monte Carlo tools generally | 1,000 / 5,000 / 20,000 paths, a "Run again" button and a margin for every chance |
| Result on an amount of money | planners, broker calculators | yes, after round-trip costs |

How the method compares: most broker and options calculators assume a lognormal price (Black-Scholes) with one
volatility. This site's simulator uses the same models as its forecasts instead: for 1 day to 1 month, the stock's own
past daily shocks (filtered historical simulation, as in the arch and rugarch packages) with volatility that rises after
falls (GJR-GARCH); for a year, Student-t shocks, sudden jumps and calm and stressed regimes. Both are scaled so their
spread equals the forecast's, and both are checked against the Python engine in the tests.

Left out on purpose, and why:

- **Implied volatility from option prices.** There is no free, reliable source of option prices for every stock here;
  the volatility box lets a user type a different volatility instead.
- **Drawing your own distribution (IBKR Probability Lab) and options strategies.** The site does not cover options.
- **Monte Carlo on a list of trades (NinjaTrader, AmiBroker, WealthLab).** The site has no user strategies to reshuffle;
  the separate Quick trades backtest report covers the site's own short-term ranking.
- **Retirement planning.** A different job; the Invest page sizes positions instead.

---------------------------------------------------------------------------------------------------------------------

## Part 3 — Where each idea lives, and how it is checked

| What | File | Checked by |
|---|---|---|
| Daily, weekly and 5-minute bars, dividends, results dates | `engine/pipeline/charts.py` (nightly) | `tests/test_charts.py`: weekly bars equal a pandas aggregation, the daily part starts on a new week, bad bars repaired, exchange-local times |
| Simulator inputs (GARCH parameters, 512 shock quantiles, mean and variance per horizon, one-year jumps and regimes) | `engine/pipeline/shortterm.py`, `engine/pipeline/analyze.py` | `tests/test_charts.py` |
| Chart card | `site/chart.js` (TradingView Lightweight Charts 5.4) | `tests/test_site_js.py`: weekly bars equal the engine's, range start dates equal pandas month offsets, 1-day change measured from the official previous close; browser check of every range, chart type and panel |
| Indicators: SMA, EMA, Bollinger, RSI, MACD, Stochastic, ATR, OBV, VWAP, Heikin Ashi | `site/indicators.js` | `tests/test_site_js.py`: equal to independent numpy/pandas code to 1e-9 or better |
| Simulator maths | `site/simcore.js` | `tests/test_site_js.py`: random numbers pass Kolmogorov-Smirnov tests; 1, 5 and 21-day results match the engine's simulator within 0.035 standard deviations; the one-year result matches the engine's Monte Carlo; touch chances match the reflection principle; above + below + between = 1 |
| Simulator card | `site/sim.js` | browser check of every horizon, target, stop and volatility setting |

Everything above runs by itself: the nightly GitHub Actions job writes the data, and the browser draws and simulates.

## Sources

Public pages read for this study (December 2026), in addition to each platform's own product pages:

- Robinhood, options chain metrics: https://robinhood.com/us/en/support/articles/options-chain-metrics
- Robinhood, Options Strategy Builder: https://robinhood.com/us/en/support/articles/about-the-options-strategy-builder
- Webull, Probability of Profit: https://www.webull.com/help/faq/11047-Probability-of-Profit
- Webull options: https://webull.com/options
- Interactive Brokers Probability Lab: https://investors.interactivebrokers.com/en/general/education/probability_lab.php
- Schwab StreetSmart Edge, Trade and Probability Calculator: https://help.streetsmart.schwab.com/edge/1.70/Content/Trade%20and%20Probability%20Calculator.htm
- Fidelity Probability Calculator: https://researchtools.fidelity.com/ftgw/mloptions/goto/probCalc
- IVolatility probability calculator guide: https://www.ivolatility.com/doc/probability_calculator_help_guide.pdf
- Options Industry Council calculators: https://www.optionseducation.org/toolsoptionquotes
- Optionistics Probability Calculator: https://www.optionistics.com/calculators/probability_calculator
- Ally Invest Monte Carlo methodology: https://www.ally.com/docs/invest/monte-carlo-methodology
- Barchart expected move (example page): https://www.barchart.com/stocks/quotes/BHC/expected-move
- OptionCharts profit and loss chart (example page): https://optioncharts.io/options/BULL/option-profit-loss-chart
- NinjaTrader Monte Carlo simulation help: https://ninjatrader.com/support/helpGuides/nt8/monte_carlo_simulation.htm
- WealthLab Monte Carlo Lab: https://wealth-lab.com/extension/detail/MonteCarloLab
- TradingView script "Monte Carlo Simulation - Your Strategy": https://in.tradingview.com/script/cvEVOXaH-Monte-Carlo-Simulation-Your-Strategy-Kioseff-Trading
- Pineify Monte Carlo tool: https://pineify.app/trading-strategy-monte-carlo-simulation-tool
- TradeZella on Monte Carlo: https://www.tradezella.com/blog/monte-carlo-simulation-for-trading-stress-test-any-strategy-before-you-risk-real-capital
- Edge Engine: https://www.producthunt.com/p/edge-engine
- MQL5 Market, Monte Carlo Equity Projection: https://www.mql5.com/it/market/product/186259
- YCharts Scenarios: https://get.ycharts.com/platform/tools/scenarios/ and https://go.ycharts.com/knowledge-base/how-does-the-scenario-tool-calculate-forward-looking-returns-when-using-monte-carlo
- Nitrogen, the 95% historical range: https://nitrogenwealth.com/blog/riskalyze-101-95-probability-range/
- Oracle Crystal Ball user guide: https://docs.oracle.com/cd/E52437_01/en/crystal_ball_users_guide/ch02s01s02.html
- Lumina Analytica: https://lumina.com/technology/monte-carlo-simulation-software
- Minitab blog: https://blog.minitab.com/en/blog/using-monte-carlo-simulation-for-scenario-analysis-of-your-forecast
- Alteryx use case: https://community.alteryx.com/t5/Alteryx-Use-Cases/Stock-Price-Simulation-Using-Monte-Carlo-Methods/ta-p/558265
- MATLAB File Exchange, Monte Carlo Stock Price Predictor: https://au.mathworks.com/matlabcentral/fileexchange/169301-monte-carlo-stock-price-predictor
- Trading 212 Learn: https://www.trading212.com/learn/investing-101/monte-carlo-simulation
- Kotak Securities: https://kotaksecurities.com/investing-guide/share-market/monte-carlo-stock-market-simulation
- Wikipedia: https://en.wikipedia.org/wiki/Monte_Carlo_methods_in_finance
- CFA Institute, Enterprising Investor: https://blogs.cfainstitute.org/investor/2024/01/29/monte-carlo-simulations-forecasting-folly
- TradingView Lightweight Charts: https://github.com/tradingview/lightweight-charts and https://tradingview.github.io/lightweight-charts/
- Comparison and review articles on charting platforms and brokers read earlier in this work: WallStreetZen, Koyfin,
  ChartingLens, Finder, TrendSpider, StockBrokers.com, Tradingsim, Liberated Stock Trader; product pages of Futu/moomoo,
  Webull, AAStocks and etnet; comparisons of Lightweight Charts, Highcharts, amCharts, ChartIQ and Plotly.
