"""Volatility models.

Eq 20 GARCH(1,1)                         (Bollerslev 1986)
Eq 21 GJR-GARCH leverage effect          (Glosten, Jagannathan & Runkle 1993)
Eq 22 EWMA / RiskMetrics, lambda = 0.94
Eq 44 Student-t innovations for GARCH
Eq 45 Extreme value theory: generalised Pareto tail (McNeil & Frey 2000)
Eq 47 Yang-Zhang range-based volatility  (Yang & Zhang 2000)
Eq 48 HAR model of realised variance      (Corsi 2009)
Eq 78 QLIKE loss (Patton 2011) to test every volatility model on days it has not seen, and forecast
      combination weights = the chance that each model is really as good as the best one
"""
from __future__ import annotations

import warnings

import numpy as np
import pandas as pd
from scipy import stats

from ..keep import kept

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
@kept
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
@kept
def fit_garch(returns, kind: str = "gjr", dist: str = "t", horizon: int = TRADING_DAYS) -> dict:
    """Fit GARCH(1,1) (kind='garch') or GJR-GARCH(1,1) (kind='gjr') with normal or Student-t shocks.

    sigma^2_t = omega + (alpha + gamma I[e<0]) e^2_{t-1} + beta sigma^2_{t-1}
    Returns parameters in decimal daily units and the summed variance forecast over `horizon` days.
    """
    from arch import arch_model

    r_all = pd.Series(returns, dtype=float).dropna()
    if len(r_all) < 500:
        return {"ok": False, "reason": "need >= 500 daily returns", "too_short": True}
    # Fit on the last ~10 years; if that fit is unusable (e.g. a structural break makes volatility look
    # permanent), try the last 5, 3 and 2 years before giving up.
    last = {"ok": False, "reason": "fit failed"}
    for window in (2520, 1260, 750, 500):
        if window > len(r_all) and window != 2520:
            continue
        out = _fit_garch_window(r_all.iloc[-window:], kind, dist, horizon)
        if out.get("ok"):
            out["window_days"] = int(min(window, len(r_all)))
            return out
        last = out
    return last


# starting points of the search: how strongly yesterday's shock, a fall and yesterday's variance count, and the t shocks' degrees of freedom
STARTS = ((.05, .0, .0, 4.), (.04, .06, .91, 7.), (.10, .10, .78, 5.), (.02, .02, .965, 5.), (.25, .05, .70, 4.))


def _best_fit(model, r, gjr: bool, t: bool):
    """The most likely parameters. One search can stop at a poor answer (10 of 405 fits on 21 December 2026, mostly cash funds and
    shares that hardly trade; which ones changed with the computer), so a second search starts far away from the first. When the two
    agree, that is the answer; otherwise more are tried, and the best counts."""
    v, mu = float(np.var(r.values)), float(np.mean(r.values))

    def search(at=None):
        kw = {}
        if at:
            a, g, b, nu = at
            kw["starting_values"] = np.array([mu, v * max(1 - a - b - (g / 2 if gjr else 0), .005), a] + ([g] if gjr else []) + [b] + ([nu] if t else []))
        try:
            res = model.fit(disp="off", options={"maxiter": 500}, **kw)
            return res if np.isfinite(res.loglikelihood) and np.all(np.isfinite(res.params.values)) else None
        except Exception:  # noqa: BLE001 - this search failed; the others may not
            return None
    fits = [search(), search(STARTS[0])]
    if None in fits or abs(fits[0].loglikelihood - fits[1].loglikelihood) > .05:
        fits += [search(at) for at in STARTS[1:]]
    fits = [f for f in fits if f is not None]
    return max(fits, key=lambda f: f.loglikelihood - (0 if f is fits[0] else .05)) if fits else None


def _fit_garch_window(r, kind: str, dist: str, horizon: int) -> dict:
    from arch import arch_model

    # In percent for numerical stability. A cash-like fund (Treasury bills) moves less than 0.1% a day: its returns are
    # scaled up further, to a standard deviation of 1, or the optimiser stops at meaningless parameters.
    sd = float(np.std(r.values))
    k = 100.0 if not (0 < sd < 0.001) else 1.0 / sd
    r = r * k
    model = arch_model(r, mean="Constant", vol="GARCH", p=1, o=1 if kind == "gjr" else 0, q=1,
                       dist="t" if dist == "t" else "normal", rescale=False)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        res = _best_fit(model, r, kind == "gjr", dist == "t")
    if res is None:
        return {"ok": False, "reason": "fit failed"}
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
    path = fc.variance.values[-1] / k**2
    # a fit that says the price will move over 5 times as much as it ever did on average is broken, not a forecast
    if not np.all(np.isfinite(path)) or path.min() < 0 or path.mean() > 25 * sd**2 * max(1.0, 63 / horizon):
        return {"ok": False, "reason": "unusable forecast (far above the price's own movement)"}
    std_resid = (res.resid / res.conditional_volatility).dropna().values
    return {
        "ok": True,
        "kind": kind,
        "dist": dist,
        "mu_daily": float(p.get("mu", 0.0) / k),
        "omega": float(omega / k**2),
        "alpha": float(alpha),
        "gamma": float(gamma),
        "beta": float(beta),
        "nu": float(nu) if np.isfinite(nu) else None,
        "persistence": float(persistence),
        "long_run_vol_annual": float(np.sqrt(omega / k**2 / (1 - persistence) * TRADING_DAYS)),
        "current_var_daily": float((res.conditional_volatility.iloc[-1] / k) ** 2),
        "next_var_daily": float(path[0]),
        "var_h": float(path.sum()),
        "var_path": [float(v) for v in path],
        "loglik": float(res.loglikelihood),
        "aic": float(res.aic),
        "std_resid": std_resid,
    }


# ---------------------------------------------------------------- Eq 45 EVT
def ewma_filtered(returns, lam: float = 0.94) -> dict:
    """Returns divided by their EWMA volatility forecast from the day before (Hull & White 1998): the
    filter used for the tail fit and for filtered historical simulation when no GARCH model can be fitted."""
    r = np.asarray(returns, float)
    r = r[np.isfinite(r)]
    if len(r) < 250:
        return {"ok": False}
    s2 = float(np.var(r[:30]))
    var = np.empty(len(r))
    for i, x in enumerate(r):
        var[i] = s2
        s2 = lam * s2 + (1 - lam) * x * x
    z = r / np.sqrt(np.maximum(var, 1e-12))
    return {"ok": True, "kind": "ewma", "std_resid": z[30:], "next_var_daily": float(s2)}


@kept
def evt_tail(std_resid, threshold_q: float = 0.95, levels=(0.99, 0.995)) -> dict:
    """Peaks-over-threshold on standardised losses: G(x) = 1 - (1 + xi x / b)^(-1/xi).

    VaR_a = u + (b/xi) [((n/N_u)(1-a))^(-xi) - 1] ;  ES_a = VaR_a/(1-xi) + (b - xi u)/(1-xi)
    Values are in units of the conditional standard deviation (multiply by sigma_t).
    """
    z = np.asarray(std_resid, float)
    z = z[np.isfinite(z)]
    losses = -z
    n = len(losses)
    if n < 250:
        return {"ok": False}
    if n < 500:
        threshold_q = min(threshold_q, 0.90)   # keep about 25 tail points with a shorter history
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


# ---------------------------------------------------------------- Eq 78 out-of-sample test and combination
def qlike(var_fc, r2):
    """Patton (2011) QLIKE loss up to a constant: r^2 / sigma^2 + ln sigma^2. It ranks variance forecasts
    correctly even though the squared return is a very noisy measure of the true variance."""
    v = np.maximum(np.asarray(var_fc, float), 1e-12)
    return np.asarray(r2, float) / v + np.log(v)


def garch_filter(m: dict, r, start_var: float) -> np.ndarray:
    """One-step-ahead variances over r with FIXED parameters: out[t] uses data up to day t-1 only."""
    om, a, g, b, mu = m["omega"], m["alpha"], m.get("gamma", 0.0), m["beta"], m.get("mu_daily", 0.0)
    out = np.empty(len(r))
    h = start_var
    for t, x in enumerate(np.asarray(r, float)):
        out[t] = h
        e = x - mu
        h = om + (a + g * (e < 0)) * e * e + b * h
    return out


def har_fit(rv):
    rv = pd.Series(rv, dtype=float).dropna()
    rv = rv[rv > 0]
    if len(rv) < 300:
        return None
    df = pd.DataFrame({"y": rv.shift(-1), "d": rv, "w": rv.rolling(5).mean(), "m": rv.rolling(22).mean()}).dropna()
    X = np.column_stack([np.ones(len(df)), df[["d", "w", "m"]].values])
    beta, *_ = np.linalg.lstsq(X, df["y"].values, rcond=None)
    if beta[1:].sum() >= 0.999:
        return None
    return beta, float(rv.quantile(0.01))


def har_filter(fit, rv, start: int) -> np.ndarray:
    beta, floor = fit
    x = pd.Series(rv, dtype=float).where(lambda v: v > 0).ffill().bfill().values
    out = np.empty(len(x) - start)
    for k, i in enumerate(range(start, len(x))):
        out[k] = max(beta[0] + beta[1] * x[i - 1] + beta[2] * x[i - 5:i].mean() + beta[3] * x[i - 22:i].mean(), floor)
    return out


@kept
def oos_variance_forecasts(r, rv=None, test: int = 500, lam: float = 0.94, extra: dict | None = None) -> dict:
    """Daily variance forecasts for the last `test` days from GJR-GARCH-t, GARCH-t, HAR and EWMA, with every
    parameter estimated only on the days BEFORE the test window, so the test is honest (no look-ahead)."""
    r = np.asarray(r, float)
    n = len(r)
    if n < test + 750 and n >= 250 + 500:
        test = 250        # shorter history: hold back one year instead of two
    if n < test + 500 or not np.all(np.isfinite(r[-test:])):
        return {"ok": False}
    train, te = r[: n - test], r[n - test:]
    fc, models = {}, {}
    for name, kind in (("gjr_t", "gjr"), ("garch_t", "garch")):
        m = fit_garch(train, kind, "t", horizon=1)
        if m.get("ok"):
            fc[name] = garch_filter(m, te, m["next_var_daily"])
            models[name] = m
    s2 = float(np.var(r[:60]))
    ew = np.empty(n)
    for i, x in enumerate(r):
        ew[i] = s2
        s2 = lam * s2 + (1 - lam) * x * x
    fc["ewma"] = ew[n - test:]
    if rv is not None and len(rv) == n:
        hf = har_fit(np.asarray(rv, float)[: n - test])
        if hf is not None:
            fc["har"] = har_filter(hf, rv, n - test)
    # forecasts made without fitted parameters elsewhere (e.g. option-implied), already one-step-ahead
    for k, v in (extra or {}).items():
        v = np.asarray(v, float)
        if len(v) == n:
            fc[k] = v[n - test:]
    fc = {k: v for k, v in fc.items() if np.all(np.isfinite(v)) and np.all(v > 0)}
    # the training-window fit (parameters and standardised shocks) lets the range SHAPE be tested honestly too
    return {"ok": bool(fc), "forecasts": fc, "returns": te, "train_model": models.get("gjr_t") or models.get("garch_t")}


def combination_weights(losses: dict, lags: int = 5) -> dict:
    """Weight of each model = chance that it is at least as good as the best model, judged by a one-sided
    test on the daily loss differences (Newey-West standard error). Models that are indistinguishable
    get equal weight; a model that is clearly worse gets almost none."""
    from scipy.stats import norm

    from .evaluation import newey_west_var_of_mean

    L = {k: np.asarray(v, float) for k, v in losses.items() if len(v)}
    if not L:
        return {}
    best = min(L, key=lambda k: np.nanmean(L[k]))
    raw = {}
    for k, v in L.items():
        if k == best:
            raw[k] = 0.5
            continue
        d = v - L[best]
        se = np.sqrt(newey_west_var_of_mean(d, lags))
        raw[k] = float(norm.sf(np.nanmean(d) / se)) if np.isfinite(se) and se > 0 else 0.0
    tot = sum(raw.values())
    return {k: v / tot for k, v in raw.items()}


# ---------------------------------------------------------------- Eq 27 (market-implied, per stock)
@kept
def implied_beta_variance(r: pd.Series, m: pd.Series, implied: pd.Series, window: int = 252, lam: float = 0.94) -> dict:
    """Forward-looking daily variance of one stock from the options market's forecast for the whole market:
        sigma^2_t = (beta_t x IV_market,t-1)^2 / 252 + own_t
    beta_t from the previous `window` days, own_t = EWMA of the stock's non-market moves. Every value for day t
    uses only information up to day t-1 (no fitted parameters), so it can be scored out of sample (Eq 78).
    `implied` = the market's implied volatility as a decimal (VIX / 100), indexed by date."""
    if implied is None or len(implied) < 250:
        return {"ok": False}
    r = pd.Series(r, dtype=float)
    df = pd.DataFrame({"r": r})
    df["m"] = pd.Series(m, dtype=float).reindex(df.index).fillna(0.0)
    iv = pd.Series(implied, dtype=float).sort_index()
    df["iv"] = iv.reindex(df.index.union(iv.index)).ffill().reindex(df.index)
    if df["iv"].iloc[-60:].isna().any() or len(df) < window:
        return {"ok": False}
    beta = df["r"].rolling(window, min_periods=120).cov(df["m"]) / df["m"].rolling(window, min_periods=120).var()
    beta_prev = beta.shift(1)
    resid = (df["r"] - beta_prev * df["m"]).values
    s2 = float(np.nanvar(resid[~np.isnan(resid)][:60])) if np.isfinite(resid).sum() >= 60 else np.nan
    own = np.full(len(resid), np.nan)
    for i, e in enumerate(resid):
        own[i] = s2
        if np.isfinite(e) and np.isfinite(s2):
            s2 = lam * s2 + (1 - lam) * e * e
    series = beta_prev.values ** 2 * df["iv"].shift(1).values ** 2 / 252 + own
    b_now, iv_now = float(beta.iloc[-1]), float(df["iv"].iloc[-1])
    if not (np.isfinite(b_now) and np.isfinite(iv_now) and np.isfinite(s2)):
        return {"ok": False}
    var_now = b_now ** 2 * iv_now ** 2 / 252 + s2
    return {"ok": True, "series": series, "var_daily_now": float(var_now), "vol_annual": float(np.sqrt(var_now * 252)),
            "beta": b_now, "index_level": iv_now * 100, "idio_vol_annual": float(np.sqrt(s2 * 252)),
            "index_name": str(getattr(implied, "name", None) or "VIX")}
