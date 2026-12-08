"""Volatility models.

Eq 20 GARCH(1,1)                         (Bollerslev 1986)
Eq 21 GJR-GARCH leverage effect          (Glosten, Jagannathan & Runkle 1993)
Eq 22 EWMA / RiskMetrics, lambda = 0.94
Eq 44 Student-t innovations for GARCH
Eq 45 Extreme value theory: generalised Pareto tail (McNeil & Frey 2000)
Eq 47 Yang-Zhang range-based volatility  (Yang & Zhang 2000)
Eq 48 HAR model of realised variance      (Corsi 2009)
"""
from __future__ import annotations

import warnings

import numpy as np
import pandas as pd
from scipy import stats

TRADING_DAYS = 252


# ---------------------------------------------------------------- Eq 47 Yang-Zhang
def yang_zhang(open_, high, low, close, annualise: bool = True) -> float:
    """sigma^2_YZ = sigma^2_overnight + k sigma^2_open->close + (1-k) sigma^2_RS."""
    o = np.asarray(open_, float)
    h = np.asarray(high, float)
    lo = np.asarray(low, float)
    c = np.asarray(close, float)
    ok = (o > 0) & (h > 0) & (lo > 0) & (c > 0)
    o, h, lo, c = o[ok], h[ok], lo[ok], c[ok]
    n = len(c) - 1
    if n < 10:
        return np.nan
    overnight = np.log(o[1:] / c[:-1])
    open_close = np.log(c[1:] / o[1:])
    rs = np.log(h[1:] / c[1:]) * np.log(h[1:] / o[1:]) + np.log(lo[1:] / c[1:]) * np.log(lo[1:] / o[1:])
    k = 0.34 / (1.34 + (n + 1) / (n - 1))
    var = overnight.var(ddof=1) + k * open_close.var(ddof=1) + (1 - k) * rs.mean()
    var = max(var, 0.0)
    return float(np.sqrt(var * (TRADING_DAYS if annualise else 1)))


def daily_variance_proxy(open_, high, low, close) -> np.ndarray:
    """Daily realised-variance proxy from OHLC: overnight^2 + Rogers-Satchell (used by HAR)."""
    o = np.asarray(open_, float)
    h = np.asarray(high, float)
    lo = np.asarray(low, float)
    c = np.asarray(close, float)
    overnight = np.log(o[1:] / c[:-1])
    rs = np.log(h[1:] / c[1:]) * np.log(h[1:] / o[1:]) + np.log(lo[1:] / c[1:]) * np.log(lo[1:] / o[1:])
    v = overnight**2 + np.maximum(rs, 0.0)
    v[~np.isfinite(v)] = np.nan
    return v


# ---------------------------------------------------------------- Eq 48 HAR
def har_forecast(rv, horizon: int = TRADING_DAYS) -> dict:
    """RV_{t+1} = b0 + bd RV_t + bw RV_t^(week) + bm RV_t^(month) + e ; iterated to the horizon.

    Returns the forecast total variance over the horizon (decimal, not annualised again).
    """
    rv = pd.Series(rv, dtype=float).dropna()
    rv = rv[rv > 0]
    if len(rv) < 300:
        return {"var_h": np.nan}
    w = rv.rolling(5).mean()
    m = rv.rolling(22).mean()
    df = pd.DataFrame({"y": rv.shift(-1), "d": rv, "w": w, "m": m}).dropna()
    X = np.column_stack([np.ones(len(df)), df[["d", "w", "m"]].values])
    beta, *_ = np.linalg.lstsq(X, df["y"].values, rcond=None)
    if beta[1:].sum() >= 0.999:  # non-stationary fit: fall back to the long-run mean
        return {"var_h": float(rv.mean() * horizon), "var_path": [float(rv.mean())] * horizon,
                "coef": beta.tolist(), "stationary": False}
    hist = list(rv.values[-22:])
    floor = rv.quantile(0.01)
    path = []
    for _ in range(horizon):
        d = hist[-1]
        wk = np.mean(hist[-5:])
        mo = np.mean(hist[-22:])
        nxt = max(beta[0] + beta[1] * d + beta[2] * wk + beta[3] * mo, floor)
        path.append(float(nxt))
        hist.append(nxt)
    return {"var_h": float(sum(path)), "var_path": path, "coef": [float(b) for b in beta], "stationary": True}


# ---------------------------------------------------------------- Eq 22 EWMA
def ewma_variance(returns, lam: float = 0.94) -> float:
    """sigma^2_t = lam sigma^2_{t-1} + (1 - lam) r^2_{t-1}; returns the latest daily variance."""
    r = np.asarray(returns, float)
    r = r[np.isfinite(r)]
    if len(r) < 30:
        return np.nan
    s2 = np.var(r[:30])
    for x in r[30:]:
        s2 = lam * s2 + (1 - lam) * x * x
    return float(s2)


# ---------------------------------------------------------------- Eq 20/21/44 GARCH family
def fit_garch(returns, kind: str = "gjr", dist: str = "t", horizon: int = TRADING_DAYS) -> dict:
    """Fit GARCH(1,1) (kind='garch') or GJR-GARCH(1,1) (kind='gjr') with normal or Student-t shocks.

    sigma^2_t = omega + (alpha + gamma I[e<0]) e^2_{t-1} + beta sigma^2_{t-1}
    Returns parameters in decimal daily units and the summed variance forecast over `horizon` days.
    """
    from arch import arch_model

    r = pd.Series(returns, dtype=float).dropna()
    if len(r) < 500:
        return {"ok": False, "reason": "need >= 500 daily returns"}
    r = r.iloc[-2520:] * 100.0  # last ~10 years, in percent for numerical stability
    model = arch_model(r, mean="Constant", vol="GARCH", p=1, o=1 if kind == "gjr" else 0, q=1,
                       dist="t" if dist == "t" else "normal", rescale=False)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            res = model.fit(disp="off", options={"maxiter": 500})
        except Exception as exc:  # pragma: no cover - optimiser failure
            return {"ok": False, "reason": f"fit failed: {exc}"}
    p = res.params
    omega = p.get("omega", np.nan)
    alpha = p.get("alpha[1]", 0.0)
    gamma = p.get("gamma[1]", 0.0)
    beta = p.get("beta[1]", 0.0)
    nu = p.get("nu", np.inf)
    persistence = alpha + beta + 0.5 * gamma
    if not np.isfinite(omega) or persistence >= 0.999 or omega <= 0:
        return {"ok": False, "reason": f"non-stationary fit (persistence={persistence:.4f})"}
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        fc = res.forecast(horizon=horizon, reindex=False)
    path = fc.variance.values[-1] / 1e4
    std_resid = (res.resid / res.conditional_volatility).dropna().values
    return {
        "ok": True,
        "kind": kind,
        "dist": dist,
        "mu_daily": float(p.get("mu", 0.0) / 100.0),
        "omega": float(omega / 1e4),
        "alpha": float(alpha),
        "gamma": float(gamma),
        "beta": float(beta),
        "nu": float(nu) if np.isfinite(nu) else None,
        "persistence": float(persistence),
        "long_run_vol_annual": float(np.sqrt(omega / 1e4 / (1 - persistence) * TRADING_DAYS)),
        "current_var_daily": float((res.conditional_volatility.iloc[-1] / 100.0) ** 2),
        "next_var_daily": float(path[0]),
        "var_h": float(path.sum()),
        "var_path": [float(v) for v in path],
        "loglik": float(res.loglikelihood),
        "aic": float(res.aic),
        "std_resid": std_resid,
    }


# ---------------------------------------------------------------- Eq 45 EVT
def evt_tail(std_resid, threshold_q: float = 0.95, levels=(0.99, 0.995)) -> dict:
    """Peaks-over-threshold on standardised losses: G(x) = 1 - (1 + xi x / b)^(-1/xi).

    VaR_a = u + (b/xi) [((n/N_u)(1-a))^(-xi) - 1] ;  ES_a = VaR_a/(1-xi) + (b - xi u)/(1-xi)
    Values are in units of the conditional standard deviation (multiply by sigma_t).
    """
    z = np.asarray(std_resid, float)
    z = z[np.isfinite(z)]
    losses = -z
    n = len(losses)
    if n < 500:
        return {"ok": False}
    u = np.quantile(losses, threshold_q)
    exc = losses[losses > u] - u
    if len(exc) < 25:
        return {"ok": False}
    xi, _, b = stats.genpareto.fit(exc, floc=0.0)
    out = {"ok": True, "xi": float(xi), "beta": float(b), "u": float(u), "n_exceed": int(len(exc))}
    for a in levels:
        if abs(xi) < 1e-6:
            var = u + b * np.log(n / len(exc) * 1.0 / (1 - a))
        else:
            var = u + b / xi * (((n / len(exc)) * (1 - a)) ** (-xi) - 1)
        es = var / (1 - xi) + (b - xi * u) / (1 - xi) if xi < 1 else np.nan
        out[f"var_{a}"] = float(var)
        out[f"es_{a}"] = float(es)
    return out


def standardized_t_ppf(q, nu):
    """Quantile of a unit-variance Student-t."""
    return stats.t.ppf(q, nu) / np.sqrt(nu / (nu - 2))
