/* One source for numbers several cards on a stock page show, so each is worked out once and shown the same way:
   - price steps (tick sizes) and how many decimals a price needs (summary, chart, simulator, sell tool);
   - volatility: total (all price moves) for each period, the 1-year figure the summaries quote, and the stock's own
     share of it (beyond the market);
   - liquidity (daily turnover, 5-minute slots without trades, estimated spread);
   - the short-term model rank's old gate and rank words (kept for the track-record tests; no longer shown as a rating);
   - the small-sample rule for win rates (fewer than 20 results: no percentage);
   - facts that may be missing: debt, the company's value, the change of the profit, ROE, the financial-health tests and dividends. What
     isn't known is said in words, never shown as 0, "none" or a tick;
   - the one rule for writing a percentage.
   Pure functions; the tests load this file too (module.exports). */
(function (root) {
  "use strict";
  const isNum = (x) => typeof x === "number" && isFinite(x);

  // ------------------------------------------------------------------ percentages
  // How every percentage of the site is written: d decimals, "+" before a gain when asked for (sign).
  // What is not zero never looks like zero: it gets the decimals its first digit needs (a cost of 0.005% is not "0.00%", a fall of 0.004% is
  // not "-0.00%"), and a chance or cost too small for that is "less than 0.0001%". A true zero is "0.00%" without a sign. So is a change
  // below 0.00002%: prices come as 4-byte numbers, which are only exact to that point.
  function pct(x, d = 1, sign = false) {
    if (!isNum(x)) return "–";
    const v = x * 100, a = Math.abs(v), t = v.toFixed(d), change = sign || x < 0, most = Math.max(4, d + 2);
    if (+t !== 0) return (sign && x > 0 ? "+" : "") + t + "%";
    if (a < (change ? 2e-5 : 1e-9)) return (0).toFixed(d) + "%";
    let k = d + 1;
    while (+a.toFixed(k) === 0) k++;
    if (k > most && !change) return `less than ${Math.pow(10, -most).toFixed(most)}%`;
    return (x < 0 ? "-" : sign ? "+" : "") + a.toFixed(k) + "%";
  }

  // ------------------------------------------------------------------ where the volatility of Eq 27 comes from
  // kind "options": read from the stock's own option prices; "vix": only an estimate (the VIX times the stock's beta, plus its own swings),
  // because we have no option prices for it; null: neither
  function optionVol(r) {
    const e = ((r || {}).equations || {})["27"] || {}, d = e.detail || {}, note = String(e.note || "");
    const m = note.match(/: ([A-Za-z]+) ([\d.]+) \([^)]*\) x this stock's beta (-?[\d.]+), plus its own [a-z-]+ volatility (\d+)%/);
    if (!isNum(e.value)) return { kind: null };
    if (isNum(d.bsm_atm_call) || isNum(d.iv_reinverted) || (!m && /implied volatility/.test(note))) return { kind: "options", value: e.value };
    const level = m ? m[2] / 100 : null, beta = m ? +m[3] : null, said = m ? m[4] / 100 : null, own = m ? Math.sqrt(Math.max(e.value * e.value - Math.pow(beta * level, 2), 0)) : null;
    return { kind: "vix", value: e.value, index: m ? m[1] : "VIX", level, beta, own: m && Math.abs(own - said) > 0.0051 ? said : own };      // the note gives whole percents; where the beta's two decimals are too few to be finer, the note counts
  }

  // ------------------------------------------------------------------ price steps
  // Hong Kong shares and REITs after HKEX's minimum-spread reduction (phase 1: Aug 4, 2025; phase 2: Aug 3, 2026:
  // HK$0.50-10 in 0.005 steps); exchange traded products have their own finer table. US: one cent, 0.01 cent below $1.
  // The same tables as engine/equations/microstructure.py.
  const HK_TICKS = [[0.25, 0.001], [0.5, 0.005], [10, 0.005], [20, 0.01], [50, 0.02], [100, 0.05], [200, 0.1], [500, 0.2],
                    [1000, 0.5], [2000, 1], [5000, 2], [Infinity, 5]];
  const HK_ETP_TICKS = [[1, 0.001], [5, 0.002], [10, 0.005], [20, 0.01], [100, 0.02], [200, 0.05], [500, 0.1], [1000, 0.2],
                        [2000, 0.5], [Infinity, 1]];
  function tableTick(market, price, etf) {
    if (!isNum(price) || price <= 0) return market === "HK" ? 0.001 : 0.01;
    if (market !== "HK") return price < 1 ? 0.0001 : 0.01;
    for (const [up, t] of (etf ? HK_ETP_TICKS : HK_TICKS)) if (price < up) return t;
    return 5;
  }
  // the step a price is shown in, the smallest one that can be ordered. US prices of one dollar and more: whole cents (the price source also
  // sends half cents and finer, made between buyers and sellers; nobody can order at those). Elsewhere the engine's price_step, from the
  // prices of the last 40 days, never coarser than the exchange's table at today's price; without it, the table alone
  function step(r) {
    const s = r && r.price_step, t = tableTick(r && r.market, r && r.price, r && r.is_etf);
    return isNum(s) && s > 0 && !(r.market === "US" && r.price >= 1) ? Math.min(s, t) : t;
  }
  function decimalsOf(x) {
    let d = 0;
    while (d < 6 && Math.abs(x * Math.pow(10, d) - Math.round(x * Math.pow(10, d))) > 1e-9) d++;
    return d;
  }
  const decimals = (st) => Math.max(2, decimalsOf(st));           // at least cents; more when the step needs them
  const snap = (x, st) => (isNum(x) && isNum(st) && st > 0 ? +(Math.round(x / st) * st).toFixed(decimalsOf(st) + 1) : x);
  function fmt(x, dec) {
    return isNum(x) ? x.toLocaleString(undefined, { minimumFractionDigits: dec, maximumFractionDigits: dec }) : "–";
  }
  // a price of this stock, with the decimals its step needs (2.205, not 2.21 or 2.20)
  function price(r, x, opt) {
    const st = step(r), d = decimals(st);
    return fmt((opt || {}).snap ? snap(x, st) : x, d);
  }
  // a price on a list page (home, Quick trades): rows carry m (market), p (price), t ("ETF" for funds)
  const listPrice = (x, v) => price({ market: x.m, price: x.p, is_etf: x.t === "ETF", price_step: x.ps }, isNum(v) ? v : x.p);
  // a level such as a target or a stop, put on a price the market can actually trade at
  const roundToStep = (r, x, dir) => {
    const st = step(r);
    if (!isNum(x)) return x;
    const k = dir > 0 ? Math.ceil(x / st - 1e-9) : dir < 0 ? Math.floor(x / st + 1e-9) : Math.round(x / st);
    return +(k * st).toFixed(decimalsOf(st));
  };
  // more than one step apart (with room for rounding noise)
  const apart = (r, a, b) => isNum(a) && isNum(b) && Math.abs(a - b) > step(r) * 1.001;

  // ------------------------------------------------------------------ volatility
  const DAYS = { "1": 1, "3": 3, "5": 5, "10": 10, "21": 21, "63": 63, "126": 126, "252": 252, year: 252 };
  const PERIOD = { "1": "the next trading day", "3": "the next 3 trading days", "5": "the next week", "10": "the next 2 weeks",
                   "21": "the next month", "252": "the next year", year: "the next year" };
  // total volatility (all price moves) for a whole year: the figure the summaries, the bear/base/bull cases and the
  // 1-year simulator use
  function volYear(r) {
    const v = (((r || {}).forecast || {}).volatility || {}).sigma_1y;
    if (isNum(v)) return v;
    const y = ((((r || {}).short_term || {}).sim || {}).year || {}).var;
    return isNum(y) && y > 0 ? Math.sqrt(y) : null;
  }
  // total volatility forecast for one period, as a yearly rate (the Short-term outlook's typical move and the
  // simulator's default for that period come from this)
  function volFor(r, key) {
    if (key === "year" || key === "252") return volYear(r);
    const days = DAYS[key];
    const h = ((((r || {}).short_term || {}).sim || {}).h || {})[key];
    if (h && isNum(h.var) && h.var > 0 && days) return Math.sqrt(h.var * 252 / days);
    const hz = (((r || {}).short_term || {}).horizons || {})[key];
    return hz && isNum(hz.sigma) && days ? hz.sigma * Math.sqrt(252 / days) : null;
  }
  // the stock's own swings, beyond the market's (idiosyncratic), over a year: total x the square root of the
  // stock-specific share of its variance (risk split)
  function volOwn(r) {
    const s = volYear(r), sp = ((r || {}).risk_split || {}).specific;
    return isNum(s) && isNum(sp) && sp >= 0 && sp <= 1 ? s * Math.sqrt(sp) : null;
  }
  const volPeriod = (key) => PERIOD[key] || "this period";

  // ------------------------------------------------------------------ liquidity
  // the middle value; with an even count, the average of the two middle values (the textbook definition)
  function median(xs) {
    const s = xs.filter(isNum).slice().sort((a, b) => a - b), n = s.length;
    if (!n) return null;
    return n % 2 ? s[(n - 1) / 2] : (s[n / 2 - 1] + s[n / 2]) / 2;
  }
  const SESSION_BARS = { HK: 66, US: 78 };              // 5-minute slots in a regular session
  const HALF_BARS = { HK: 30, US: 42 };                 // and on a half day (Hong Kong 09:30-12:00, New York 09:30-13:00)
  const LOW_TURNOVER = { HK: 5e6, US: 1e6 };            // median daily value traded (local currency)
  // d: daily bars {c, v}; I: intraday bars {t, v, x}; returns the measures and whether trading is thin
  // the first bar of the past year (365 days up to `end`, a day number; the last bar's day without one), or -1 when the prices don't
  // reach back that far.
  // One window for the key numbers and the signals card, so both name the same 52-week high and low
  function yearFrom(t, end) {
    const last = end || t[t.length - 1]; let i = t.length;
    while (i > 0 && t[i - 1] > last - 365) i--;
    return i < t.length && t[i] <= last - 355 ? i : -1;
  }
  function liquidity(r, d, I) {
    const out = { turnover: null, empty: null, spread: (((r || {}).short_term) || {}).spread, low: false, why: [] };
    if (d && d.c && d.v) {
      const n = d.c.length, tv = [];
      for (let i = Math.max(0, n - 20); i < n; i++) if (isNum(d.c[i]) && isNum(d.v[i])) tv.push(d.c[i] * d.v[i]);
      if (tv.length >= 5) out.turnover = median(tv);
    }
    if (I && I.t && I.t.length) {
      // the last complete session: regular-session bars of the last day with bars (pre/after-hours left out)
      const day = (t) => Math.floor(t / 86400), last = day(I.t[I.t.length - 1]);
      const inSession = (t) => { const m = (t % 86400) / 60; return (r || {}).market === "HK" ? (m >= 570 && m < 720) || (m >= 780 && m < 960) : m >= 570 && m < 960; };
      let bars = 0, unknown = 0;                          // a bar whose volume the source did not send says nothing: its slot isn't counted
      for (let i = 0; i < I.t.length; i++) if (day(I.t[i]) === last && !(I.x && I.x[i]) && inSession(I.t[i])) { if (!isNum(I.v[i])) unknown++; else if (I.v[i] > 0) bars++; }
      // a half day (Christmas Eve, for example) has fewer slots, so they are counted from the exchange's own hours of that day
      const C = typeof window !== "undefined" && window.CALENDAR ? window.CALENDAR : typeof require === "function" ? require("./calendar.js") : null, mk = (r || {}).market;
      const half = C && (mk === "HK" || mk === "US") && C.half(new Date(last * 86400000).toISOString().slice(0, 10), mk), slots = half ? HALF_BARS[mk] : SESSION_BARS[mk] || 78;
      if (bars > 0) out.empty = Math.max(0, Math.min(1, 1 - bars / Math.max(bars, slots - unknown)));
    }
    const m = (r || {}).market, low = LOW_TURNOVER[m] || 1e6;
    if (isNum(out.turnover) && out.turnover < low) out.why.push("turnover");
    if (isNum(out.empty) && out.empty >= 0.2) out.why.push("empty");
    if (isNum(out.spread) && out.spread >= 0.005) out.why.push("spread");
    out.low = out.why.length > 0;
    return out;
  }

  // ------------------------------------------------------------------ Quick score: rank in words, and its gate
  function rankText(score) {
    if (!isNum(score)) return "";
    return score >= 50 ? `Top ${Math.max(1, 100 - Math.round(score))}% vs peers today` : `Bottom ${Math.max(1, Math.round(score))}% vs peers today`;
  }
  // net: expected return after costs for the Quick score's periods (1, 3, 5 days), with the costs the reader set.
  // The ring is muted, and a warning shown, when none of them is above zero, or when the confidence is low / the
  // uncertainty extreme.
  const GATE_TEXT = { negative: "Negative expected return after fees — not a short-term buy signal", lowconf: "Low confidence — insufficient edge" };
  function quickGate(r, net) {
    const sc = (r || {}).scorecard || {}, vals = Object.values(net || {}).filter(isNum);
    const best = vals.length ? Math.max(...vals) : null;
    const lowConf = sc.confidence === "Low" || ((sc.uncertainty || {}).level === "Extreme");
    const reasons = [];
    if (isNum(best) && best <= 0) reasons.push("negative");
    if (lowConf) reasons.push("lowconf");
    return { muted: reasons.length > 0, reason: reasons[0] || null, reasons, best, text: reasons.length ? GATE_TEXT[reasons[0]] : "",
             texts: reasons.map((k) => GATE_TEXT[k]) };
  }
  // the next day's expected gain against its typical move ("1/41": the random swing is 41 times bigger)
  function signalToNoise(r) {
    const d1 = ((((r || {}).short_term || {}).horizons) || {})["1"];
    if (!d1 || !isNum(d1.sigma) || !isNum(d1.expected_gross)) return null;
    if (d1.expected_gross <= 0) return { ratio: null, text: "1-day expected gain is zero or below before costs — the daily move is all noise" };
    const k = Math.round(d1.sigma / d1.expected_gross);
    return { ratio: k, text: `1-day signal ≈ 1/${k} of a typical daily move — mostly random noise` };
  }

  // ------------------------------------------------------------------ small samples
  const MIN_N = 20;
  // a win rate only from 20 results or more; below that the count, said plainly
  function rate(p, n, d) {
    if (!isNum(n) || n < MIN_N) return `n = ${isNum(n) ? n : 0} (insufficient sample)`;
    return isNum(p) ? (p * 100).toFixed(d == null ? 0 : d) + "%" : "–";
  }

  // the same, in both wordings, for the page (rate() stays the Pro one)
  function rateHTML(p, n, d) {
    const W = typeof window !== "undefined" && window.L ? window.L : (a) => a, k = isNum(n) ? n : 0;
    if (k < MIN_N) return W(rate(p, n, d), `only ${k} result${k === 1 ? "" : "s"} so far (too few to judge)`);
    return rate(p, n, d);
  }


  // ------------------------------------------------------------------ facts that may be missing
  // every text here is a pair [Pro, Plain]; say() makes the page's text of it
  const say = (x) => (root && root.L ? root.L(x[0], x[1]) : x[0]);
  const lastYear = (r) => (((r || {}).financials || {}).years || []).slice(-1)[0] || {};
  const eqOf = (r, n) => (((r || {}).equations || {})[n]) || {};
  const pc = pct;

  // Is there a debt figure? null for a fund or without accounts. Files from before December 2026 don't say (debt_known): there it shows in
  // the figures that need one
  function debtKnown(r) {
    if (!r || r.is_etf) return null;
    if (typeof r.debt_known === "boolean") return r.debt_known;
    const kmv = eqOf(r, 83).detail || {}, w = eqOf(r, 5).detail || {}, y = lastYear(r);
    return isNum(kmv.debt) || w.debt_to_value > 0 || isNum(y.debt_to_equity) ? true : isNum(y.net_income) || isNum(y.revenue) ? false : null;
  }
  // the value methods count an unknown debt as zero (a bank's don't use it, except for the comparison on cash profit)
  const debtAsZero = (r) => debtKnown(r) === false && (!r.financial || isNum((eqOf(r, 10).detail || {}).ev_ebitda));
  const NO_DEBT = "no debt figure on file for this company, so this can't be worked out";          // the engine's note at Eq 83
  const DEBT = {
    unknown: ["no debt figure on file, so this can't be worked out", "our data has no debt figure for this company, so this can't be worked out"],
    value: ["Debt is not known and counted as zero here, so the value may be too high.", "Our data has no figure for its debt. We count it as zero here, so the value may be too high."],
    check: ["Can't be checked: debt not known (no debt figure on file).", "Can't be checked: debt not known. Our data has no figure for it, and this check needs one."],
  };

  // The company's value (price x number of shares): why it isn't known, or null when it is. The engine decides it (engine/pipeline/facts.py)
  // and publishes the reason as value_unknown; files from before that rule go through the same tests here
  const MAX_VALUE = { USD: 10e12, HKD: 78e12 }, MAX_PE = 1000, MAX_PB = 100, MAX_PER_ASSETS = 100, HUGE_PE = 200, HUGE_PER_ASSETS = 60;       // the engine's limits, with the reasons there
  const NO_VALUE = {
    receipt: "company value not known: how many ordinary shares one US-traded share (receipt, ADS) stands for is not known",
    order: "company value not known: the share count on file doesn't fit the company's place in the SEC's list of companies by size, so it is wrong or only a part",
    absurd: "company value not known: the share count on file gives an impossible company value, so it must be wrong",
    change: "company value not known: a rights issue, bonus issue or split has changed the price of one share, and the share count on file is still the old one",
    shares: "market value unavailable (shares outstanding missing)",
  };
  // a foreign company listed in the US: it files 20-F, 40-F or 6-K forms, or its accounts are in another currency than its price
  const foreign = (r) => r.market === "US" && ((r.reporting_currency || r.currency) !== r.currency || /^foreign company listed in the US/.test(eqOf(r, 77).note || ""));
  function impossible(r) {
    const v = r.market_cap, y = lastYear(r), F = r.financials || {}, fx = isNum(F.fx_to_trading) ? F.fx_to_trading : isNum(r.fx_reporting_to_trading) ? r.fx_reporting_to_trading : 1;
    const ni = isNum(y.net_income) ? y.net_income * fx : null, over = (x, k) => isNum(x) && x > 0 && v > k * x, fits = (x, k) => isNum(x) && x > 0 && v <= k * x;
    return (v > (MAX_VALUE[r.currency] || MAX_VALUE.USD) && !(fits(ni, HUGE_PE) && y.roa > 0 && fits(ni / y.roa, HUGE_PER_ASSETS))) || (over(ni, MAX_PE) && y.roe > 0 && over(ni / y.roe, MAX_PB)) || (y.roa > 0 && over(ni / y.roa, MAX_PER_ASSETS));
  }
  function valueUnknown(r) {
    if (!r || r.is_etf) return null;
    if (r.value_unknown) return NO_VALUE[r.value_unknown] ? r.value_unknown : "shares";
    if (!isNum(r.market_cap)) return "shares";
    if (r.value_unknown === undefined && !isNum(r.shares_per_receipt) && foreign(r)) return "receipt";
    return impossible(r) ? "absurd" : null;
  }
  // the reason in words (site/words.js has the wording, because the methods' notes say the same)
  function valueWhy(r) {
    const n = NO_VALUE[valueUnknown(r)], w = root && root.WORDS;
    return n ? (w ? w.show(n) : n) : "";
  }
  const SHORT = ["Not available: the company's value is not known", "Can't be worked out: we don't know what the whole company costs"];
  // A stock file whose company value can't be trusted, without everything that was worked out with it, and with "almost no debt" only where
  // a debt figure says so: just as the engine writes it now. For the files made before those rules; every other file comes back as it is
  function honest(r) {
    const z = eqOf(r, 12);
    if ((z.detail || {}).zone === "grey") r = Object.assign({}, r, { equations: Object.assign({}, r.equations, { 12: Object.assign({}, z, { detail: Object.assign({}, z.detail, { zone: "gray" }) }) }) });      // us-ok
    if (debtKnown(r) === false && /^almost no debt/.test(eqOf(r, 83).note || "")) r = Object.assign({}, r, { equations: Object.assign({}, r.equations, { 83: { status: "not available", value: null, note: NO_DEBT } }) });
    const why = valueUnknown(r);
    if (!why || r.value_unknown) return r;
    const note = NO_VALUE[why], eq = Object.assign({}, r.equations);
    for (const n of ["5", "6", "7", "8", "10", "12", "38", "39", "83"]) {
      const e = eq[n];
      // a method that doesn't fit the company at all keeps its own reason; so do the Altman formula without the market's price and unknown debt
      if (!e || (n === "12" && !/^Z \(/.test(e.note || "")) || (n === "83" && debtKnown(r) === false)) continue;
      if (e.status === "used" || (n === "83" && /no debt/.test(e.note || ""))) eq[n] = { status: "not available", value: null, note };
    }
    const out = Object.assign({}, r, { market_cap: null, value_unknown: why, equations: eq, fair_value: null, dcf_steps: null, old_score: isNum(r.market_cap) });
    if ("fair_value_growth" in r) out.fair_value_growth = null;
    return out;
  }
  // points that were worked out with a company value nobody should trust (only until the next update of the data)
  const VALUE_POINTS = ["fair_value_upside", "icc_spread", "earnings_yield"], ROE_POINTS = ["roe_vs_cost", "sustainable_growth"];

  // A value of more than 3 times the price is no bargain (engine/pipeline/score.py has the same limit, with the reason): it is not counted as
  // cheap, so it gets no stars, no margin of safety and no points of its own
  const MAX_VALUE_TO_PRICE = 3;
  const notBelieved = (r) => { const v = ((r || {}).fair_value || {}).value; return isNum(v) && r.price > 0 && v > MAX_VALUE_TO_PRICE * r.price; };
  const wildWhy = (r) => [`<b>Not counted as undervalued:</b> a value more than 3 times the price usually indicates that the models omit something the market sees${r.financial ? " (for a bank, doubts about asset quality and hence book value)" : ""}`,
    `<b>We don't count this as cheap:</b> when our value is more than 3 times the price, the formulas usually miss something the market sees${r.financial ? " (for a bank, doubts about its loans, and so about what it really owns)" : ""}`];
  // From 2 times the price on, the points for being cheap shrink step by step (value_belief in engine/pipeline/score.py). s: that section of
  // the score, with its points before the rule
  const softWhy = (r, s) => { const x = (r.fair_value.value / r.price).toFixed(1), n = (v) => Number(v).toFixed(1);
    return [`Our fair value is ${x} times the price. From 2 times on, the valuation points above the neutral half (${n(s.max / 2)}) phase out linearly to zero at 3 times, because gaps this wide usually mean that the models omit something: ${n(s.before)} → ${n(s.score)} points.`,
      `Our value is ${x} times the price. A gap this big often means the formulas miss something, so we count only part of the extra points for being cheap: ${n(s.score)} points instead of ${n(s.before)}. (From 2 times the price on, fewer and fewer count. From 3 times on, none.)`]; };
  // a score from a file made before one of these rules still holds points it shouldn't: says so, or null
  function oldScore(r) {
    if (r.old_score) return ["This score still contains points worked out with a company value that may be wrong. The next update of the data works it out again without that value.", "Some points in this score come from a company value that may be wrong. The next update of the data works the score out again without it."];
    const has = (((r.scorecard || {}).sections) || []).some((s) => (s.criteria || []).some((c) => VALUE_POINTS.includes(c.criterion) && isNum(c.points)));
    return has && notBelieved(r) ? ["This score still contains valuation points from a fair value more than 3 times the price, which is not counted as undervalued. The next update of the data works it out again without them.", "Some points in this score, and its grade for cheapness, still come from a value of more than 3 times the price, which we don't count as cheap. The next update of the data works the score out again without them."] : null;
  }

  // Profit against a year earlier. A percentage only makes sense when the earlier figure was a profit; the engine cuts it at 300%.
  // Returns null when it isn't known, else { up: did it get better, loss: is it a loss now (null: not known), say: [Pro, Plain] }. Without the two profits themselves (files from
  // before December 2026) the last yearly accounts have to do, and where they can't tell, the text says so
  function profitChange(r) {
    const F = (r || {}).financials || {}, lc = F.latest_change || {}, ys = F.years || [], g = lc.earn_growth;
    let now = lc.earn_now, was = lc.earn_before;
    if (!isNum(g)) return null;
    if (!isNum(now) || !isNum(was)) {
      const [b, a] = [ys[ys.length - 2] || {}, ys[ys.length - 1] || {}], fy = lc.type === "full year" && a.year === lc.period_end;
      now = fy ? a.net_income : null; was = fy ? b.net_income : null;
      if (!isNum(now) || !isNum(was)) {
        if (g < -1) return { up: false, loss: true, say: ["net loss, and a worse result than a year earlier", "it made a loss, and did worse than a year earlier"] };
        if (g >= 3) return { up: true, loss: false, say: ["net profit either up more than 300% year on year or back from a loss", "its profit either grew more than 300% compared with a year earlier, or came back from a loss"] };
        if (!(b.net_income > 0 && a.net_income > 0)) return { up: g > 0, loss: null, say: g === 0 ? ["net result unchanged year on year", "its result was the same as a year earlier"]
          : g > 0 ? ["net result better than a year earlier (no percentage: the earlier figure may be a loss)", "its result was better than a year earlier (no percentage here, because the earlier number may be a loss)"]
          : ["net result worse than a year earlier (no percentage: the earlier figure may be a loss)", "its result was worse than a year earlier (no percentage here, because the earlier number may be a loss)"] };
        was = 1; now = 1 + g;                                         // both years had a profit: the percentage stands
      }
    }
    if (was === 0) return null;
    const x = was > 0 ? now / was - 1 : null;
    if (was > 0 && now < 0) return { up: false, loss: true, say: ["from a net profit to a net loss year on year", "it went from a profit to a loss compared with a year earlier"] };
    if (was < 0 && now >= 0) return { up: true, loss: false, say: ["from a net loss to a net profit year on year", "it went from a loss to a profit compared with a year earlier"] };
    if (was < 0) return now === was ? { up: false, loss: true, say: ["net loss unchanged year on year", "its loss was as big as a year earlier"] }
      : now > was ? { up: true, loss: true, say: ["net loss smaller than a year earlier", "it still made a loss, but a smaller one than a year earlier"] }
      : { up: false, loss: true, say: ["net loss larger than a year earlier", "it made a bigger loss than a year earlier"] };
    if (x >= 3) return { up: true, loss: false, say: ["net profit up more than 300% year on year (over 4 times the earlier figure)", "its profit grew more than 300% compared with a year earlier (it is over 4 times as big)"] };
    return { up: x > 0, loss: false, say: [`net profit ${x > 0 ? "+" : x < 0 ? "−" : ""}${pc(Math.abs(x))} year on year`, x === 0 ? `its profit was the same as a year earlier (${pc(0)})` : `its profit ${x > 0 ? "rose" : "fell"} ${pc(Math.abs(x))} compared with a year earlier`] };
  }

  // Return on equity of one year (a row of financials.years). It has no meaning when the shareholders' money on the books is below zero or
  // almost zero: under 5% of everything the company owns, the ROE is more than 20 times what it earns on that. Banks and insurers work with
  // little money of their own (3% to 10%), so for them the limit is 2%. Returns { ok, share, say: why not [Pro, Plain] }
  const MIN_EQUITY = 0.05, MIN_EQUITY_BANK = 0.02;
  function roe(r, y) {
    y = y || lastYear(r);
    const share = isNum(y.equity_to_assets) ? y.equity_to_assets : isNum(y.roe) && isNum(y.roa) && y.roe !== 0 && y.roa !== 0 ? y.roa / y.roe : null;
    if (!isNum(y.roe)) return { ok: false, share, value: null, say: ["not known", "not known"] };
    if (isNum(share) && share < 0) return { ok: false, share, value: y.roe, say: ["not meaningful: shareholders' equity is below zero", "not meaningful: on paper it owes more than it owns, so the owners' money is below zero"] };
    if (isNum(share) && share < ((r || {}).financial ? MIN_EQUITY_BANK : MIN_EQUITY)) return { ok: false, share, value: y.roe,
      say: ["not meaningful: shareholders' equity on the books is almost zero", "not meaningful: the owners' money on the books is almost zero"] };
    return { ok: true, share, value: y.roe, say: [pc(y.roe), pc(y.roe)] };
  }

  // The Piotroski tests: only those whose figures are there can be run, so the base is that number, not 9. share: for a verdict, and only
  // from 5 tests on (as in the score)
  function healthTests(r) {
    const e = eqOf(r, 11), run = Object.values(e.detail || {}).filter(isNum).length, of = 9, out = of - run;
    if (!isNum(e.value) || !run) return { passed: null, run: 0, of, share: null, say: ["could not be run (figures are missing)", "could not be done (figures are missing)"] };
    const p = `${e.value} of ${run}`, few = out ? [` tests that could be run (${out} could not, because figures are missing)`, ` tests that could be run (${out} could not, because figures are missing)`] : [" tests", " tests"];
    return { passed: e.value, run, of, share: run >= 5 ? e.value / run : null, say: [p + few[0], p + few[1]] };
  }

  // Dividends of the last 12 months. status (engine/pipeline/facts.py): paid; none: no payment in the data at all; stopped: some, but none
  // lately; unknown: the price source has gone silent. p: the price file, for the last payment when the stock file doesn't have it
  const MONTH = (d) => new Date(d + "T00:00:00Z").toLocaleDateString("en-US", { month: "long", year: "numeric", timeZone: "UTC" });
  function dividends(r, p) {
    const y = ((r || {}).forecast || {}).dividend_yield, D = (r || {}).dividends || {}, a = lastYear(r), old = !D.status;
    const lp = ((p || {}).div || []).slice(-1)[0], last = D.last || (lp ? new Date(lp[0] * 86400000).toISOString().slice(0, 10) : null);
    const m = last ? MONTH(last) : "";
    // an older file and a source that has gone silent (the rule of engine/pipeline/facts.py, without the accounts): regular payments, then none for 400 to 730 days
    const now = Date.parse(r && r.price_date) / 86400000, gone = lp ? now - lp[0] : NaN, quiet = old && gone >= 400 && gone <= 730 && p.div.filter((q) => q[1] > 0 && lp[0] - q[0] <= 400).length >= 3;
    if (y > 0) return { status: "paid", yield: y, say: [pc(y), pc(y)], note: ["of the price", "of the price"] };
    // an older file says 0 when the source sent nothing: the accounts may know better
    if (!isNum(y) || D.status === "unknown" || quiet || (old && a.payout > 0 && a.net_income > 0 && !(lp && Date.now() / 86400000 - lp[0] > 730))) return { status: "unknown", yield: null, say: ["not known", "not known"],
      note: D.status === "unknown" || quiet ? [`our source stopped reporting its dividends${m ? ` (last one on file: ${m})` : ""}`, `our source stopped reporting its dividends${m ? ` (the last one we have: ${m})` : ""}`] : ["our source reports no dividends for the last 12 months, but the accounts show that it pays them", "our source shows no dividends for the last 12 months, but its accounts say that it pays them"].map((x) => (isNum(y) ? x : "")) };
    return { status: D.status || "none", yield: 0, say: last || old ? ["none in 12 months", "none in 12 months"] : ["none", "none"],
      note: m ? [`last payment in our data: ${m}`, `last payment in our data: ${m}`] : old ? ["", ""] : ["no payment in our data", "no payment in our data"] };
  }

  // "Feb 24, 2027" for 2027-02-24; anything that is no day stays as it is
  const day = (iso) => (isFinite(Date.parse(iso + "T12:00:00Z")) ? window.L.date(iso, { year: 1 }) : String(iso || ""));

  const API = { pct, day, optionVol, tableTick, step, decimals, decimalsOf, snap, fmt, price, listPrice, roundToStep, apart, volYear, volFor, volOwn, volPeriod,
                liquidity, yearFrom, median, rankText, quickGate, signalToNoise, rate, rateHTML, MIN_N, DAYS,
                say, debtKnown, debtAsZero, DEBT, NO_VALUE, valueUnknown, valueWhy, SHORT, NO_DEBT, honest, VALUE_POINTS, ROE_POINTS, notBelieved, wildWhy, softWhy, oldScore, profitChange, roe, healthTests, dividends };
  if (typeof module !== "undefined" && module.exports) module.exports = API;
  if (root) root.METRICS = API;
})(typeof window !== "undefined" ? window : null);
