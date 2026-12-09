"""Eq 84 Historical stress tests (scenario analysis), the way bank regulators' stress tests (e.g. the Federal
Reserve's annual CCAR / DFAST exercises) ask "what would happen to this position in a repeat of a real crisis?".

For each named crisis the window runs from the market's peak to its low. If the stock or fund was already listed,
its actual return over the window is shown; otherwise its return is estimated as beta x the market's fall.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

SCENARIOS = {
    "US": [("2000-02 dot-com bust", "2000-03-24", "2002-10-09"),
           ("2008-09 global financial crisis", "2007-10-09", "2009-03-09"),
           ("2020 COVID crash", "2020-02-19", "2020-03-23"),
           ("2022 inflation and rate shock", "2022-01-03", "2022-10-12")],
    "HK": [("2008 global financial crisis", "2007-10-30", "2008-10-27"),
           ("2015-16 China stock-market crash", "2015-04-27", "2016-02-12"),
           ("2020 COVID crash", "2020-01-20", "2020-03-23"),
           ("2021-22 China tech and property slump", "2021-02-17", "2022-10-31")],
}


def _window_return(series: pd.Series, start: str, end: str, is_log_returns: bool) -> float | None:
    s, e = pd.Timestamp(start), pd.Timestamp(end)
    if is_log_returns:
        w = series[(series.index > s) & (series.index <= e)]
        if len(w) < 5 or series.index.min() > s + pd.Timedelta(days=7):
            return None
        return float(np.expm1(w.sum()))
    p = series.dropna()
    if len(p) == 0 or p.index.min() > s + pd.Timedelta(days=7) or p.index.max() < e:
        return None
    return float(p.asof(e) / p.asof(s) - 1) if np.isfinite(p.asof(s)) and p.asof(s) > 0 else None


def stress_tests(adj: pd.Series, index_log_returns: pd.Series, beta: float, market: str) -> list[dict]:
    out = []
    for name, start, end in SCENARIOS.get(market, []):
        mkt = _window_return(index_log_returns, start, end, True)
        if mkt is None:
            continue
        own = _window_return(adj, start, end, False)
        if own is not None:
            out.append({"scenario": name, "start": start, "end": end, "market": mkt, "this": own, "kind": "actual"})
        elif beta is not None and np.isfinite(beta):
            out.append({"scenario": name, "start": start, "end": end, "market": mkt,
                        "this": float(max(-0.99, beta * mkt)), "kind": "estimated from its beta (listed later)"})
    return out
