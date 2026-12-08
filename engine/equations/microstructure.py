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
#     CCASS settlement ~0.002%, typical online brokerage 0.03%.
# US: most online brokers charge no commission; SEC fee ~0.0028% on sales only (~0.0014% per side).
FEES_PER_SIDE = {"HK": 0.0010 + 0.000027 + 0.0000015 + 0.0000565 + 0.00002 + 0.0003, "US": 0.000014}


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


# Hong Kong minimum price steps (spread table "Part A"); US stocks trade in $0.01 steps.
HK_TICKS = [(0.25, 0.001), (0.50, 0.005), (10, 0.01), (20, 0.02), (100, 0.05), (200, 0.10), (500, 0.20),
            (1000, 0.50), (2000, 1.00), (5000, 2.00), (1e12, 5.00)]


def tick_size(market: str, price: float) -> float:
    if market == "US":
        return 0.01
    for upper, tick in HK_TICKS:
        if price < upper:
            return tick
    return 5.0


def spread_estimate(high, low, close, market: str = "US", window: int = 252) -> float:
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
    floor = tick_size(market, float(c.iloc[-1])) / float(c.iloc[-1])
    return float(min(max(cs, floor), 0.03))


def round_trip_cost(market: str, spread: float) -> float:
    """Buying and later selling once: pay the full quoted spread (half on each side) plus fees on both sides."""
    sp = spread if np.isfinite(spread) else (0.001 if market == "HK" else 0.0005)
    return float(sp + 2 * FEES_PER_SIDE[market])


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
