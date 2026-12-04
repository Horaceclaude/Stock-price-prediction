"""Risk and expected-return factor models.

Eq 15 Beta = Cov(R_i, R_m)/Var(R_m), Blume adjustment 0.67 beta + 0.33
Eq 16 CAPM  E[R_i] = R_f + beta (E[R_m] - R_f)
Eq 17 Fama-French five factors + momentum (Carhart)
Eq 36 Idiosyncratic volatility (Ang, Hodrick, Xing & Zhang 2006)
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def beta_blume(stock_returns, market_returns) -> dict:
    df = pd.concat([pd.Series(stock_returns), pd.Series(market_returns)], axis=1, sort=True).dropna()
    if len(df) < 60:
        return {"beta_raw": np.nan, "beta_adj": np.nan, "n": len(df)}
    x = df.iloc[:, 1].values
    y = df.iloc[:, 0].values
    b = np.cov(y, x, ddof=1)[0, 1] / np.var(x, ddof=1)
    return {"beta_raw": float(b), "beta_adj": float(0.67 * b + 0.33), "n": int(len(df)),
            "corr": float(np.corrcoef(x, y)[0, 1])}


def capm(rf, beta, erp):
    """Eq 16."""
    return rf + beta * erp


def factor_regression(excess_returns: pd.Series, factors: pd.DataFrame, periods_per_year: int) -> dict:
    """Eq 17: R_i - R_f = a + b MKT + s SMB + h HML + r RMW + c CMA + m WML + e.
    Also returns Eq 36 IVOL = std(e) annualised, and OLS t-statistics."""
    df = pd.concat([excess_returns.rename("y"), factors], axis=1).dropna()
    k = factors.shape[1]
    if len(df) < max(36, 3 * (k + 1)):
        return {"ok": False}
    X = np.column_stack([np.ones(len(df)), df[factors.columns].values])
    y = df["y"].values
    coef, *_ = np.linalg.lstsq(X, y, rcond=None)
    resid = y - X @ coef
    dof = len(y) - X.shape[1]
    s2 = resid @ resid / dof
    cov = s2 * np.linalg.inv(X.T @ X)
    tstats = coef / np.sqrt(np.diag(cov))
    r2 = 1 - resid.var() / y.var()
    names = ["alpha"] + list(factors.columns)
    return {
        "ok": True,
        "loadings": {n: float(c) for n, c in zip(names, coef)},
        "tstats": {n: float(t) for n, t in zip(names, tstats)},
        "r2": float(r2),
        "ivol_annual": float(np.sqrt(s2 * periods_per_year)),
        "n": int(len(y)),
    }


def factor_expected_excess(loadings: dict, premia: dict) -> float:
    """Expected annual excess return implied by factor loadings x long-run factor premia (alpha excluded)."""
    total = 0.0
    for f, p in premia.items():
        if f in loadings and np.isfinite(p):
            total += loadings[f] * p
    return float(total)


def idiosyncratic_vol(stock_returns, market_returns, periods_per_year: int = 252) -> float:
    """Eq 36 with the market model (used in the monthly panel where full factor data is not available daily)."""
    df = pd.concat([pd.Series(stock_returns), pd.Series(market_returns)], axis=1, sort=True).dropna()
    if len(df) < 40:
        return np.nan
    x = df.iloc[:, 1].values
    y = df.iloc[:, 0].values
    b = np.cov(y, x, ddof=1)[0, 1] / np.var(x, ddof=1)
    a = y.mean() - b * x.mean()
    e = y - a - b * x
    return float(e.std(ddof=2) * np.sqrt(periods_per_year))
