"""Return construction and data diagnostics.

Eq 1  log returns
Eq 2  Augmented Dickey-Fuller unit-root test
Eq 3  Lo-MacKinlay variance ratio (heteroskedasticity-robust)
Eq 18 12-1 momentum (Jegadeesh & Titman 1993)
Eq 30 Sharpe and Sortino ratios
Eq 34 Amihud (2002) illiquidity
Eq 35 1-month short-term reversal (Jegadeesh 1990)
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats

from ..keep import kept


def log_returns(prices) -> pd.Series:
    """Eq 1: r_t = ln(P_t / P_{t-1})."""
    p = pd.Series(prices, dtype=float)
    p = p[p > 0]
    return np.log(p / p.shift(1)).dropna()


@kept
def adf_test(log_prices, regression: str = "ct") -> dict:
    """Eq 2: dy_t = a + b t + g y_{t-1} + sum d_j dy_{t-j} + e_t ; H0: g = 0 (unit root)."""
    from statsmodels.tsa.stattools import adfuller

    x = pd.Series(log_prices, dtype=float).dropna()
    if len(x) < 30:
        return {"stat": None, "pvalue": None, "lags": None, "unit_root": None}
    try:
        res = adfuller(x.values, regression=regression, autolag="AIC", result_object=False)
    except TypeError:  # statsmodels versions without the result_object argument
        res = adfuller(x.values, regression=regression, autolag="AIC")
    stat, pvalue, lags = res[0], res[1], res[2]
    return {"stat": float(stat), "pvalue": float(pvalue), "lags": int(lags), "unit_root": bool(pvalue > 0.05)}


def variance_ratio(returns, q: int) -> dict:
    """Eq 3: VR(q) = Var(r_t + ... + r_{t-q+1}) / (q Var(r_t)), with the Lo-MacKinlay (1988) statistic that allows for changing
    volatility: z* = sqrt(n) (VR - 1) / sqrt(theta), theta = sum over j of [2(q - j)/q]^2 delta_j.

    VR > 1 means the series trends (momentum), VR < 1 means it mean-reverts.
    """
    r = np.asarray(returns, dtype=float)
    r = r[~np.isnan(r)]
    n = len(r)
    if n < 4 * q or q < 2:
        return {"q": q, "vr": None, "z": None, "pvalue": None}
    mu = r.mean()
    dev = r - mu
    var1 = np.sum(dev**2) / (n - 1)
    rq = np.convolve(r, np.ones(q), mode="valid")
    m = q * (n - q + 1) * (1 - q / n)
    varq = np.sum((rq - q * mu) ** 2) / m
    vr = varq / var1
    dev2 = dev**2
    denom = np.sum(dev2) ** 2
    theta = 0.0
    for j in range(1, q):
        delta = n * np.sum(dev2[j:] * dev2[:-j]) / denom
        theta += (2.0 * (q - j) / q) ** 2 * delta
    z = np.sqrt(n) * (vr - 1.0) / np.sqrt(theta) if theta > 0 else np.nan
    p = 2.0 * (1.0 - stats.norm.cdf(abs(z))) if np.isfinite(z) else np.nan
    return {"q": q, "vr": float(vr), "z": float(z), "pvalue": float(p)}


def momentum_12_1(prices: pd.Series, day_lag: int = 21, lookback: int = 252) -> float:
    """Eq 18: MOM = P_{t-1m} / P_{t-12m} - 1 (skip the most recent month)."""
    p = pd.Series(prices, dtype=float).dropna()
    if len(p) < lookback + 1:
        return np.nan
    return float(p.iloc[-1 - day_lag] / p.iloc[-1 - lookback] - 1.0)


def short_term_reversal(prices: pd.Series, days: int = 21) -> float:
    """Eq 35: REV = -r_{last month}."""
    p = pd.Series(prices, dtype=float).dropna()
    if len(p) < days + 1:
        return np.nan
    return float(-(p.iloc[-1] / p.iloc[-1 - days] - 1.0))


def amihud_illiquidity(returns, dollar_volume) -> float:
    """Eq 34: ILLIQ = mean(|r_d| / DollarVolume_d), scaled by 1e6."""
    r = np.abs(np.asarray(returns, dtype=float))
    dv = np.asarray(dollar_volume, dtype=float)
    ok = np.isfinite(r) & np.isfinite(dv) & (dv > 0)
    if ok.sum() < 10:
        return np.nan
    return float(np.mean(r[ok] / dv[ok]) * 1e6)


def sharpe_sortino(returns, rf_per_period=0.0, periods_per_year: int = 12) -> dict:
    """Eq 30: Sharpe = (E[R]-Rf)/sigma ; Sortino uses downside deviation only (annualized)."""
    r = np.asarray(returns, dtype=float)
    rf = np.asarray(rf_per_period, dtype=float)
    ex = r - rf
    ex = ex[np.isfinite(ex)]
    if len(ex) < 6:
        return {"sharpe": None, "sortino": None}
    sd = ex.std(ddof=1)
    down = np.sqrt(np.mean(np.minimum(ex, 0.0) ** 2))
    ann = np.sqrt(periods_per_year)
    return {
        "sharpe": float(ex.mean() / sd * ann) if sd > 0 else None,
        "sortino": float(ex.mean() / down * ann) if down > 0 else None,
    }


def max_drawdown(prices) -> float:
    p = np.asarray(prices, dtype=float)
    p = p[np.isfinite(p)]
    if len(p) < 2:
        return np.nan
    peak = np.maximum.accumulate(p)
    return float(np.min(p / peak - 1.0))
