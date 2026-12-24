"""Short-horizon signals and trading costs.

Eq 63 Corwin-Schultz (2012) bid-ask spread from daily highs and lows, plus the round-trip cost model
       (spread + broker/exchange fees + Hong Kong stamp duty)
Eq 64 MAX effect: largest daily return in the last month (Bali, Cakici & Whitelaw 2011)
Eq 65 52-week-high ratio (George & Hwang 2004)
"""
from __future__ import annotations

import numpy as np
import pandas as pd

# Per-side fees as a fraction of trade value (approximate published schedules; shown on the site).
# HK: stamp duty 0.10%, SFC levy 0.0027%, AFRC levy 0.00015%, HKEX trading fee 0.00565%,
#     CCASS settlement 0.0042% (since June 2025, HKEX news of Feb 21, 2025), typical online brokerage 0.03%. ETFs and REITs pay no stamp duty
#     (HKEX's securities list says, per security, whether stamp duty applies).
# US: most online brokers charge no commission; SEC fee $20.60 per million of sales since April 4, 2026 (0.00103% per side).
HK_STAMP_DUTY = 0.0010
FEES_PER_SIDE = {"HK": HK_STAMP_DUTY + 0.000027 + 0.0000015 + 0.0000565 + 0.000042 + 0.0003, "US": 0.0000103}


def cost_flags(meta: dict) -> tuple[bool, bool]:
    """(is an exchange traded product, pays Hong Kong stamp duty) for one security."""
    etp = bool(meta.get("is_etf"))
    sd = meta.get("stamp_duty")
    stamp = (not etp) if sd is None else bool(sd)
    return etp, stamp


def fees_per_side(market: str, stamp_duty: bool = True) -> float:
    f = FEES_PER_SIDE[market]
    return f - HK_STAMP_DUTY if market == "HK" and not stamp_duty else f


def corwin_schultz(high, low, close) -> pd.Series:
    """Daily spread estimates S = 2(e^a - 1)/(1 + e^a), a = (sqrt(2b) - sqrt(b))/(3 - 2 sqrt 2) - sqrt(g/(3 - 2 sqrt 2)),
    b = sum of squared log high/low ranges over two days, g = squared log range of the two-day high/low.
    Includes the authors' adjustment for overnight price gaps; negative estimates are set to 0."""
    h = pd.Series(high, dtype=float).copy()
    lo = pd.Series(low, dtype=float).copy()
    c = pd.Series(close, dtype=float)
    prev_c = c.shift(1)
    up = lo > prev_c          # gap up: shift today's range down
    dn = h < prev_c           # gap down: shift today's range up
    shift = np.where(up, lo - prev_c, np.where(dn, h - prev_c, 0.0))
    h, lo = h - shift, lo - shift
    k = 3 - 2 * np.sqrt(2)
    beta = np.log(h / lo) ** 2 + np.log(h.shift(1) / lo.shift(1)) ** 2
    gamma = np.log(np.maximum(h, h.shift(1)) / np.minimum(lo, lo.shift(1))) ** 2
    alpha = (np.sqrt(2 * beta) - np.sqrt(beta)) / k - np.sqrt(gamma / k)
    s = 2 * (np.exp(alpha) - 1) / (1 + np.exp(alpha))
    return s.clip(lower=0.0)


# Hong Kong minimum price steps for shares and REITs after HKEX's minimum-spread reduction
# (phase 1, Aug 4, 2025: HK$10-20 0.02 -> 0.01 and HK$20-50 0.05 -> 0.02; phase 2, Aug 3, 2026:
# HK$0.50-10 0.01 -> 0.005). Exchange traded products have their own, finer table (since June 1, 2020).
# US shares and ETFs trade in $0.01 steps.
HK_TICKS = [(0.25, 0.001), (0.50, 0.005), (10, 0.005), (20, 0.01), (50, 0.02), (100, 0.05), (200, 0.10), (500, 0.20),
            (1000, 0.50), (2000, 1.00), (5000, 2.00), (1e12, 5.00)]
HK_ETP_TICKS = [(1, 0.001), (5, 0.002), (10, 0.005), (20, 0.01), (100, 0.02), (200, 0.05), (500, 0.10),
                (1000, 0.20), (2000, 0.50), (1e12, 1.00)]


def tick_size(market: str, price: float, etp: bool = False) -> float:
    if market == "US":
        return 0.01
    for upper, tick in (HK_ETP_TICKS if etp else HK_TICKS):
        if price < upper:
            return tick
    return 5.0


_STEPS = [5.0, 2.0, 1.0, 0.5, 0.2, 0.1, 0.05, 0.02, 0.01, 0.005, 0.002, 0.001, 0.0005, 0.0001]


def observed_step(values, table_step: float, share: float = 0.99) -> float:
    """The price step a stock's recent prices actually use, so the website never rounds a real price away: the
    exchange's table step, unless more than 1% of the recent prices sit between its steps (US shares also trade at
    half cents, for example at the midpoint between buyers and sellers), then the largest finer step that holds at
    least 99% of them. Fewer than 20 prices: the table step."""
    v = [round(float(x), 6) for x in values if x is not None and np.isfinite(x) and x > 0]
    if len(v) < 20:
        return table_step
    def on(st):
        return float(np.mean([abs(x / st - round(x / st)) < 1e-6 * max(1.0, x / st) for x in v]))
    if on(table_step) >= share:
        return table_step
    for st in _STEPS:
        if st < table_step and on(st) >= share:
            return st
    return table_step


def spread_estimate(high, low, close, market: str = "US", window: int = 252, etp: bool = False) -> float:
    """Corwin-Schultz formula applied to the window averages of its two range terms (daily estimates are
    too noisy for liquid stocks), floored at one price tick: a quote can never be tighter than one step."""
    h = pd.Series(high, dtype=float).iloc[-window:]
    lo = pd.Series(low, dtype=float).iloc[-window:]
    c = pd.Series(close, dtype=float).iloc[-window:]
    if len(c) < 20:
        return np.nan
    k = 3 - 2 * np.sqrt(2)
    beta = (np.log(h / lo) ** 2 + np.log(h.shift(1) / lo.shift(1)) ** 2).mean()
    gamma = (np.log(np.maximum(h, h.shift(1)) / np.minimum(lo, lo.shift(1))) ** 2).mean()
    a = (np.sqrt(2 * beta) - np.sqrt(beta)) / k - np.sqrt(gamma / k)
    cs = max(0.0, 2 * (np.exp(a) - 1) / (1 + np.exp(a))) if np.isfinite(a) else 0.0
    floor = tick_size(market, float(c.iloc[-1]), etp) / float(c.iloc[-1])
    return float(min(max(cs, floor), 0.03))


def round_trip_cost(market: str, spread: float, stamp_duty: bool = True) -> float:
    """Buying and later selling once: pay the full quoted spread (half on each side) plus fees on both sides."""
    sp = spread if np.isfinite(spread) else (0.001 if market == "HK" else 0.0005)
    return float(sp + 2 * fees_per_side(market, stamp_duty))


def overnight_gaps(open_, close, years: int = 5) -> dict:
    """Moves between one day's close and the next day's open (log). With borrowed money these matter most:
    a margin call cannot be acted on while the market is closed, so a big gap can skip past it."""
    o = pd.Series(open_, dtype=float)
    c = pd.Series(close, dtype=float)
    g = np.log(o / c.shift(1)).replace([np.inf, -np.inf], np.nan).dropna().iloc[-252 * years:]
    if len(g) < 250:
        return {"ok": False}
    r = np.log(c / c.shift(1)).reindex(g.index)
    worst = g.idxmin()
    return {"ok": True, "n_days": int(len(g)), "p01": float(g.quantile(0.01)), "p99": float(g.quantile(0.99)),
            "worst": float(g.min()), "worst_date": str(pd.Timestamp(worst).date()), "best": float(g.max()),
            "down_5pct": int((g < np.log(0.95)).sum()), "down_10pct": int((g < np.log(0.90)).sum()),
            "share_of_variance": float(g.var() / r.var()) if r.var() > 0 else None}


def intraday_dip(low, close, window: int = 504) -> float:
    """Typical distance from the close down to the day's low on falling days (log, <= 0). Daily simulations
    only see closes; margin is checked on live prices, so path lows are shifted down by this much."""
    lo = pd.Series(low, dtype=float).iloc[-window:]
    c = pd.Series(close, dtype=float).iloc[-window:]
    down = c < c.shift(1)
    d = np.log(lo / c)[down].replace([np.inf, -np.inf], np.nan).dropna()
    return float(min(0.0, d.median())) if len(d) >= 30 else 0.0


def max_daily_return(returns, window: int = 21) -> float:
    """Eq 64: MAX = largest daily return in the last month."""
    r = pd.Series(returns, dtype=float).dropna()
    return float(r.iloc[-window:].max()) if len(r) >= window else np.nan


def high_52w_ratio(prices, window: int = 252) -> float:
    """Eq 65: P_t / max(P over the last 52 weeks)."""
    p = pd.Series(prices, dtype=float).dropna()
    if len(p) < window:
        return np.nan
    return float(p.iloc[-1] / p.iloc[-window:].max())
