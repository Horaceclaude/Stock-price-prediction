"""Scorecard (0-100), rating, confidence and suggested position size.

The rubric weights are a transparent judgment call, written down here and shown on every page.
The forecast numbers that feed section F are the statistically tested part of the system.
"""
from __future__ import annotations

import math

import numpy as np

from ..equations import sizing

RUBRIC = [
    # section, max points, [(criterion, points, description)]
    ("A. Valuation", 20, [
        ("fair_value_upside", 10, "Price vs fair value, relative to this market's typical gap: full marks when the price is below "
                                  "the value by the margin of safety for its uncertainty (Low 20%, Medium 30%, High 40%, "
                                  "Very high 50%, Extreme 75%), none when it is that far above; a value above "
                                  "2 times the price counts less and less, and above 3 times not at all (Eq 4-10, 89)"),
        ("icc_spread", 5, "Implied cost of capital minus required return: -3% = 0, +5% = full (Eq 39)"),
        ("earnings_yield", 5, "Earnings yield, percentile within the market"),
    ]),
    ("B. Quality & safety", 20, [
        ("piotroski", 8, "Piotroski F-score: share of the 9 tests passed (Eq 11)"),
        ("altman", 4, "Altman Z zone: safe = 4, gray = 2, distress = 0 (Eq 12)"),
        ("beneish", 3, "Beneish M-score: no manipulation flag = 3 (Eq 13)"),
        ("accruals", 2.5, "Low accruals, percentile within the market (Eq 42)"),
        ("gross_profitability", 2.5, "Gross profitability, percentile within the market (Eq 43)"),
    ]),
    ("C. Profitability & growth", 10, [
        ("roe_vs_cost", 4, "ROE minus cost of equity: -5% = 0, +10% = full (Eq 9, 16)"),
        ("sustainable_growth", 3, "Sustainable growth: 0% = 0, 12% = full (Eq 9)"),
        ("earnings_surprise", 3, "SUE: -2 = 0, +2 = full (Eq 14)"),
    ]),
    ("D. Momentum & market signals", 15, [
        ("momentum", 6, "12-1 month momentum, percentile within the market (Eq 18)"),
        ("insiders", 3, "Insider net purchases: all selling = 0, all buying = 3 (Eq 51)"),
        ("short_pressure", 3, "Low short-selling pressure, percentile within the market (Eq 52)"),
        ("report_tone", 1.5, "Report tone, percentile within the market (Eq 49)"),
        ("report_stability", 1.5, "Report similarity to last year, percentile (Eq 50)"),
    ]),
    ("E. Risk", 15, [
        ("volatility", 4, "Low volatility, percentile within the market (Eq 47)"),
        ("tail_risk", 4, "1-year 99% expected shortfall: 80% loss = 0, 0% = full (Eq 29)"),
        ("beta", 2, "Beta: 2.0 or more = 0, 0.5 or less = full (Eq 15)"),
        ("liquidity", 3, "Liquidity (low Amihud illiquidity), percentile (Eq 34)"),
        ("regime", 2, "Probability of NOT being in a stressed regime (Eq 46)"),
    ]),
    ("F. 1-year forecast", 20, [
        ("expected_excess_return", 10, "Expected return minus cash: -10% = 0, +20% = full (Eq 28, 31)"),
        ("prob_beat_cash", 10, "Probability of beating cash: 35% = 0, 70% = full (Eq 28)"),
    ]),
]


# ETFs have no company accounts, so they get their own rubric (same 0-100 scale and rating rules).
ETF_RUBRIC = [
    ("A. Trend", 20, [
        ("tsmom", 12, "Last 12 months' return minus cash: -20% = 0, +20% = full (time-series momentum, Eq 81)"),
        ("high_52w", 8, "Price vs its 52-week high: 70% or less = 0, at the high = full (Eq 65)"),
    ]),
    ("B. Risk", 25, [
        ("volatility_abs", 8, "Volatility: 60% a year or more = 0, 10% or less = full (Eq 47)"),
        ("tail_risk", 8, "1-year 99% expected shortfall: 80% loss = 0, 0% = full (Eq 29)"),
        ("regime", 4, "Probability of NOT being in a stressed regime (Eq 46)"),
        ("liquidity_abs", 5, "Average daily traded value: under US$1 million = 0, US$100 million or more = full"),
    ]),
    ("C. Cost & structure", 15, [
        ("trading_cost", 7.5, "Round-trip trading cost: 1% or more = 0, 0.05% or less = full (Eq 63)"),
        ("structure", 7.5, "Plain fund = full; leveraged or inverse fund (resets daily, loses value in choppy markets, Eq 80) = 0"),
    ]),
    ("D. 1-year forecast", 40, [
        ("expected_excess_return", 20, "Expected return minus cash: -10% = 0, +20% = full (Eq 28, 31)"),
        ("prob_beat_cash", 20, "Probability of beating cash: 35% = 0, 70% = full (Eq 28)"),
    ]),
]


RATING_FACTOR = {"Strong Buy": 1.0, "Buy": 1.0, "Hold": 0.5, "Reduce": 0.0, "Avoid": 0.0}
# margin of safety asked for at each uncertainty level (Eq 89): the more uncertain the value, the further the price
# must be below it before it counts as cheap (the idea behind Morningstar's star bands). The site's value stars use the
# same table (site/simple.js), so the stars and the score's value points always agree.
MARGIN_OF_SAFETY = {"Low": 0.20, "Medium": 0.30, "High": 0.40, "Very high": 0.50, "Extreme": 0.75}


# A value of more than 3 times the price is no bargain: the formulas are then missing something the market sees (for a bank, doubts
# about its loans). The site doesn't count it as cheap (site/metrics.js has the same limit), so it earns no value points either.
MAX_VALUE_TO_PRICE = 3.0
# The way there is a slope, not a step (December 30, 2026): from 2 times the price on, the value points above the neutral half shrink in a
# straight line, until at 3 times nothing is left of them. As a step, a tiny change of the value could move the score by 10 points: Fiserv's
# value fell from 3.14 to 2.86 times its price and its rating rose from Hold to Buy.
FULL_VALUE_TO_PRICE = 2.0


def value_believed(value, price) -> bool:
    """False when the fair value is too far above the price to be taken as cheap. No value at all is "unknown", not "not believed"."""
    return not (value and price and price > 0 and value > MAX_VALUE_TO_PRICE * price)


def value_belief(value, price) -> float:
    """How much of the value points above the neutral half counts: all of it (1) up to 2 times the price, none (0) from 3 times on, a straight
    line in between. No value at all is "unknown", not "not believed"."""
    if not (value and price and price > 0):
        return 1.0
    return _clip01((MAX_VALUE_TO_PRICE - value / price) / (MAX_VALUE_TO_PRICE - FULL_VALUE_TO_PRICE))


def _clip01(x):
    return float(min(1.0, max(0.0, x)))


def _eqv(res, n, key="value"):
    e = res["equations"].get(str(n), {})
    if key == "value":
        return e.get("value")
    return (e.get("detail") or {}).get(key)


def value_points(upside: float, level: str | None) -> float:
    """Share of the fair-value points: 1 when the price is at least D below the value, 0 when at least D above it,
    straight line in price/value in between (D = the margin of safety for this uncertainty level). The value stars
    use the same cut-offs: 5 stars at price <= (1-D) x value, 1 star above (1+D) x value."""
    d = MARGIN_OF_SAFETY.get(level or "", 0.30)
    if not math.isfinite(upside) or upside <= -1:
        return 0.0
    p = 1.0 / (1.0 + upside)   # price as a share of value
    return _clip01(((1.0 + d) - p) / (2.0 * d))


def criterion_scores(res: dict, fv_key: str = "fair_value", level: str | None = None) -> dict:
    """Return each criterion's fraction of full marks (0..1) or None when its data is missing.
    fv_key picks the value method: "fair_value" (cautious) or "fair_value_growth" (growth-friendly).
    level is the security's uncertainty level (Eq 89); it sets the margin of safety for the value points."""
    pct = (res.get("signals") or {}).get("percentiles", {}) or {}
    fc = res["forecast"]
    rf = fc["risk_free"]
    s: dict = {}
    fvd = res.get(fv_key) or res.get("fair_value") or {}
    fv = fvd.get("upside_vs_market", fvd.get("upside"))
    if level is None:
        level = uncertainty(res, fv_key)["level"]
    s["fair_value_upside"] = value_points(fv, level) if fv is not None else None
    icc = _eqv(res, 39)
    re_ = _eqv(res, 16)
    s["icc_spread"] = _clip01((icc - re_ + 0.03) / 0.08) if icc is not None and re_ is not None else None
    s["earnings_yield"] = pct.get("ep")
    if not value_believed(fvd.get("value"), res.get("price")):
        # the same as for a company whose value isn't known: all three compare the price with those accounts, so half of the points
        s["fair_value_upside"] = s["icc_spread"] = s["earnings_yield"] = None
    f = res["equations"].get("11", {})
    nt = sum(1 for k in (f.get("detail") or {}))
    s["piotroski"] = (f["value"] / nt) if f.get("value") is not None and nt >= 5 else None
    zone = _eqv(res, 12, "zone")
    s["altman"] = {"safe": 1.0, "gray": 0.5, "distress": 0.0}.get(zone)
    flag = _eqv(res, 13, "flagged")
    s["beneish"] = None if flag is None else (0.0 if flag else 1.0)
    s["accruals"] = (1 - pct["accruals"]) if pct.get("accruals") is not None else None
    s["gross_profitability"] = pct.get("gp_a")
    roe = _eqv(res, 9, "roe_avg_equity")
    s["roe_vs_cost"] = _clip01((roe - re_ + 0.05) / 0.15) if roe is not None and re_ is not None else None
    g = _eqv(res, 9)
    s["sustainable_growth"] = _clip01(g / 0.12) if g is not None else None
    sue = _eqv(res, 14)
    s["earnings_surprise"] = _clip01((sue + 2) / 4) if sue is not None else None
    s["momentum"] = pct.get("mom_12_1")
    npr = _eqv(res, 51)
    s["insiders"] = _clip01((npr + 1) / 2) if npr is not None else None
    s["short_pressure"] = (1 - pct["short_ratio"]) if pct.get("short_ratio") is not None else None
    s["report_tone"] = pct.get("tone")
    s["report_stability"] = pct.get("similarity")
    s["volatility"] = (1 - pct["vol_yz_3m"]) if pct.get("vol_yz_3m") is not None else None
    s["tail_risk"] = _clip01(1 - fc["es_99"] / 0.8) if fc.get("es_99") is not None else None
    beta = (res.get("signals") or {}).get("beta")
    s["beta"] = _clip01((2.0 - beta) / 1.5) if beta is not None else None
    s["liquidity"] = (1 - pct["amihud_3m"]) if pct.get("amihud_3m") is not None else None
    pst = _eqv(res, 46)
    s["regime"] = (1 - pst) if pst is not None else None
    s["expected_excess_return"] = _clip01((fc["expected_total_return"] - rf + 0.10) / 0.30)
    s["prob_beat_cash"] = _clip01((fc["prob_beat_cash"] - 0.35) / 0.35)
    return s


def etf_criterion_scores(res: dict) -> dict:
    fc = res["forecast"]
    rf = fc["risk_free"]
    s: dict = {}
    ts = _eqv(res, 81)
    s["tsmom"] = _clip01((ts + 0.2) / 0.4) if ts is not None else None
    h52 = _eqv(res, 65)
    s["high_52w"] = _clip01((h52 - 0.7) / 0.3) if h52 is not None else None
    vol = (fc.get("volatility") or {}).get("sigma_1y")
    s["volatility_abs"] = _clip01((0.60 - vol) / 0.50) if vol is not None else None
    s["tail_risk"] = _clip01(1 - fc["es_99"] / 0.8) if fc.get("es_99") is not None else None
    pst = _eqv(res, 46)
    s["regime"] = (1 - pst) if pst is not None else None
    adv = (res.get("sizing_inputs") or {}).get("adv_value")
    if adv and res.get("market") == "HK":
        adv = adv / 7.8   # the thresholds are in US dollars (HKD is pegged at about 7.8 per USD)
    s["liquidity_abs"] = _clip01((math.log10(adv) - 6) / 2) if adv and adv > 0 else None
    cost = fc.get("round_trip_cost")
    s["trading_cost"] = _clip01((0.01 - cost) / 0.0095) if cost is not None else None
    s["structure"] = 0.0 if (res.get("etf") or {}).get("leveraged_inverse") else 1.0
    s["expected_excess_return"] = _clip01((fc["expected_total_return"] - rf + 0.10) / 0.30)
    s["prob_beat_cash"] = _clip01((fc["prob_beat_cash"] - 0.35) / 0.35)
    return s


UNCERTAINTY_LEVELS = ((0.30, "Low"), (0.45, "Medium"), (0.65, "High"), (1.00, "Very high"), (float("inf"), "Extreme"))


def uncertainty(res: dict, fv_key: str = "fair_value") -> dict:
    """Eq 89: how uncertain this security's value and outlook are, from three measurable parts, in the spirit of
    Morningstar's Uncertainty Rating (the width of the range of plausible fair values):
      models   how much the value models disagree (standard deviation of their logs; 0.35 when only one model works)
      market   half the gap between the blended fair value and the price, in logs: a market that strongly disagrees
               usually knows of risks the accounts don't show (bad loans, debts, governance)
      price    half the stock's yearly volatility
    combined as sqrt(models^2 + market^2 + price^2) and banded Low < 0.30 <= Medium < 0.45 <= High < 0.65 <= Very high
    < 1.00 <= Extreme (on December 2026 data: about 9%, 26%, 35%, 23% and 7% of stocks). An ETF has no value estimate,
    so its uncertainty is its whole yearly volatility (half of it made a 3x leveraged S&P 500 fund look "Low"):
    broad index funds come out Low, leveraged and single-stock funds High to Extreme."""
    price = res.get("price")
    sig = ((res.get("forecast") or {}).get("volatility") or {}).get("sigma_1y")
    s_price = 0.5 * float(sig) if sig is not None and math.isfinite(sig) else 0.2
    s_models = s_market = None
    fv = res.get(fv_key) or {}
    if not res.get("is_etf") and price and price > 0:
        vals = [v for k, v in (fv.get("models") or {}).items() if k in (fv.get("weights") or {}) and v and v > 0]
        if len(vals) >= 2:
            s_models = float(np_std_log(vals))
        elif len(vals) == 1:
            s_models = 0.35
        if fv.get("value") and fv["value"] > 0:
            s_market = 0.5 * abs(math.log(fv["value"] / price))
    if res.get("is_etf"):
        s_price = 2.0 * s_price          # the whole yearly volatility
        total = s_price
    else:
        total = math.sqrt((s_models if s_models is not None else 0.45) ** 2 + (s_market if s_market is not None else 0.45) ** 2
                          + s_price ** 2)
    level = next(name for cut, name in UNCERTAINTY_LEVELS if total < cut)
    return {"level": level, "value": round(total, 3), "parts": {"models": s_models, "market": s_market, "price": round(s_price, 3)}}


def np_std_log(vals) -> float:
    lv = [math.log(v) for v in vals]
    m = sum(lv) / len(lv)
    return math.sqrt(sum((x - m) ** 2 for x in lv) / len(lv))


LABELS = ((75, "Strong Buy"), (60, "Buy"), (45, "Hold"), (30, "Reduce"), (0, "Avoid"))
THIN_DAYS, DEAD_DAYS = 30, 6          # of the last 60 trading days


def label(score: float) -> str:
    """The label comes from the score alone, as the whole number the website shows (a half goes up), so a higher score never has a worse label."""
    whole = math.floor(score + 0.5)
    return next(name for low, name in LABELS if whole >= low)


def score_limits(res: dict, excess: float, flags: list[str]) -> list[dict]:
    """What the points can't show: each of these is a highest possible score, with its reason [Pro, Plain]. The lowest one counts."""
    out, days, etf = [], res.get("traded_60"), res.get("etf") or {}

    def at_most(v: int, pro: str, plain: str):
        out.append({"at_most": v, "why": [pro, plain]})
    if sum("Altman" in f or "Beneish" in f for f in flags) == 2:
        at_most(29, "both the distress (Altman Z) and the manipulation (Beneish M) flags are raised", "both warnings are on: risk of bankruptcy and signs of dressed-up profits")
    if days is not None and days < THIN_DAYS:
        if not days:
            at_most(29, "no trade in the last 60 trading days: the price is not a market price and the points can't be relied on", "nobody has bought or sold it in the last 60 trading days, so its price says nothing and you could hardly sell it again")
        elif days < DEAD_DAYS:
            at_most(29, f"it traded on only {days} of the last 60 trading days: the price is hardly a market price and the points can't be relied on", f"it was bought or sold on only {days} of the last 60 trading days, so its price says little and you could hardly sell it again")
        else:
            at_most(59, f"it traded on only {days} of the last 60 trading days", f"it was bought or sold on only {days} of the last 60 trading days, so it is hard to sell again")
    if etf.get("leveraged_inverse"):
        at_most(59, "a leveraged or inverse fund is a short-term trading tool by its issuer's own description", "a fund with built-in borrowing, or one that bets on falls, is made for days, not for a year")
    if not excess > 0:
        at_most(59, "the expected return over a year does not exceed cash", "a safe deposit is expected to earn as much or more in a year")
    odds = res["forecast"].get("prob_beat_cash")
    if not (odds is not None and odds >= 0.55):
        at_most(74, "the probability of outperforming cash is below 55%", "the chance of beating a safe deposit is below 55%")
    if flags:
        at_most(74, "at least one red flag is raised", "it has at least one warning")
    return out


def scorecard(res: dict, market_model: dict, fv_key: str = "fair_value") -> dict:
    is_etf = bool(res.get("is_etf"))
    # Eq 89 first: it sets the margin of safety for the value points and, below, the confidence
    unc = uncertainty(res, fv_key)
    s = etf_criterion_scores(res) if is_etf else criterion_scores(res, fv_key, unc["level"])
    belief = 1.0 if is_etf else value_belief((res.get(fv_key) or res.get("fair_value") or {}).get("value"), res.get("price"))
    sections, total = [], 0.0
    for name, mx, items in (ETF_RUBRIC if is_etf else RUBRIC):
        rows, earned, avail = [], 0.0, 0.0
        for key, pts, desc in items:
            frac = s.get(key)
            if frac is not None and math.isfinite(frac):
                rows.append({"criterion": key, "description": desc, "max": pts, "points": round(frac * pts, 2)})
                earned += frac * pts
                avail += pts
            else:
                rows.append({"criterion": key, "description": desc, "max": pts, "points": None})
        sec = mx * earned / avail if avail > 0 else mx * 0.5  # missing section -> neutral half marks
        out = {"section": name, "max": mx, "score": round(sec, 2), "criteria": rows,
               "data_available": round(avail / sum(p for _, p, _ in items), 2)}
        if belief < 1 and name == RUBRIC[0][0] and sec > mx * 0.5:
            sec = mx * 0.5 + (sec - mx * 0.5) * belief
            if round(sec, 2) < out["score"]:                    # the page says how many points the rule took and why
                out.update(before=out["score"], belief=round(belief, 3), score=round(sec, 2))
        sections.append(out)
        total += sec
    eqs = res["equations"]
    applicable = [e for e in eqs.values() if e["status"] not in ("market level", "not applicable")]
    coverage = sum(1 for e in applicable if e["status"] == "used") / max(len(applicable), 1)
    fc = res["forecast"]
    excess = fc["expected_total_return"] - fc["risk_free"]
    flags = []
    if _eqv(res, 12, "zone") == "distress":
        flags.append("Altman Z in the distress zone")
    if _eqv(res, 13, "flagged"):
        flags.append("Beneish M-score flags possible earnings manipulation")
    if res.get("stale_days", 0) > 5:
        flags.append(f"price data is {res['stale_days']} days old")
    if coverage < 0.5:
        flags.append("less than half of the equations had data")
    etf = res.get("etf") or {}
    if etf.get("leveraged_inverse"):
        lv = etf.get("leverage")
        flags.append(("Leveraged/inverse fund ({:+g}x daily)".format(lv) if lv else "Leveraged/inverse fund")
                     + ": it resets every day, so held for longer it can lose money even when the index ends where it started")
    if etf.get("covered_call"):
        flags.append("Covered-call fund: it sells options on its holdings for income, so it keeps most of a fall but gives "
                     "away most of a big rise; the site's models assume ups and downs of similar size, so read its numbers "
                     "with caution. Not suggested by Invest my money")
    raw = round(total, 1)
    limits = [x for x in score_limits(res, excess, flags) if x["at_most"] < raw]
    score = float(min([raw] + [x["at_most"] for x in limits]))
    rating = label(score)
    # confidence comes from this security's own uncertainty (Eq 89) and data coverage; it used to depend only on
    # market-wide tests, which gave every security the same label
    if coverage < 0.6 or unc["level"] in ("Very high", "Extreme"):
        confidence = "Low"
    elif unc["level"] == "Low" and coverage >= 0.8:
        confidence = "High"
    else:
        confidence = "Medium"
    conf_mult = {"High": 1.0, "Medium": 0.75, "Low": 0.5}[confidence]
    si = res["sizing_inputs"]
    # one rule for both the single-stock calculator and the portfolio page:
    # Buy / Strong Buy at full size, Hold at half size (only as part of a spread-out portfolio), never Reduce / Avoid
    rating_factor = RATING_FACTOR.get(rating, 0.0)
    allowed = rating_factor > 0
    example = sizing.position_size(si["mu_excess"], si["sigma2"], si["param_var"], si["es99"], si["price"],
                                   si["lot_size"], 100_000.0, si["adv_value"], "balanced", conf_mult * rating_factor, allowed)
    return {"score": score, "points": raw, "limits": limits, "rating": rating, "confidence": confidence, "confidence_multiplier": conf_mult,
            "uncertainty": unc,
            "coverage": round(coverage, 2), "red_flags": flags, "sections": sections,
            "sizing": {"allowed": allowed, "rating_factor": rating_factor, "profiles": sizing.PROFILES,
                       "liquidity_share_of_adv": sizing.LIQUIDITY_SHARE_OF_ADV, "example_100k_balanced": example}}
