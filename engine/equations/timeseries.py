"""Time-series models.

Eq 19 ARIMA(p,d,q) (Box-Jenkins) - benchmark forecast of returns
Eq 23 Kalman filter - time-varying alpha and beta
Eq 24 Ornstein-Uhlenbeck mean reversion (speed of price -> fair value convergence)
Eq 46 Hamilton (1989) Markov regime switching
"""
from __future__ import annotations

import inspect
import warnings

import numpy as np
import pandas as pd
from scipy import optimize

from ..keep import kept


# ---------------------------------------------------------------- Eq 19 ARIMA
@kept
def arima_forecast(returns, horizon: int = 12,
                   orders=((0, 0, 0), (1, 0, 0), (0, 0, 1), (1, 0, 1), (2, 0, 0))) -> dict:
    """phi(L)(1-L)^d y_t = c + theta(L) e_t. Returns are already stationary (d = 0, see ADF).

    Picks the order with the lowest AIC and returns the cumulative `horizon`-step mean forecast.
    """
    from statsmodels.tsa.arima.model import ARIMA

    y = pd.Series(returns, dtype=float).dropna().reset_index(drop=True)
    if len(y) < 36:
        return {"ok": False}
    best = None
    for order in orders:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            try:
                res = ARIMA(y, order=order, trend="c").fit()
            except Exception:
                continue
        if best is None or res.aic < best[1].aic:
            best = (order, res)
    if best is None:
        return {"ok": False}
    order, res = best
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        fc = res.get_forecast(horizon)
    mean = fc.predicted_mean.values
    return {"ok": True, "order": list(order), "aic": float(res.aic),
            "mean_h": float(mean.sum()), "uncond_mean_h": float(y.mean() * horizon)}


# ---------------------------------------------------------------- Eq 23 Kalman beta
def _kalman_run(y, x, q_alpha, q_beta, r_obs):
    """Scalar implementation of the 2-state filter (a, b) with F = I, on plain Python floats (numpy's own scalars are several times
    slower); the likelihood is added up at the end, in the same order."""
    y, x = np.asarray(y, float).tolist(), np.asarray(x, float).tolist()
    q_alpha, q_beta, r_obs = float(q_alpha), float(q_beta), float(r_obs)
    a, b = 0.0, 1.0
    p00, p01, p11 = 1.0, 0.0, 1.0
    alphas, betas, inn, var = [], [], [], []
    for yt, xt in zip(y, x):
        p00 += q_alpha
        p11 += q_beta
        # H = [1, x_t];  S = H P H' + R
        ph0 = p00 + p01 * xt
        ph1 = p01 + p11 * xt
        S = ph0 + ph1 * xt + r_obs
        k0, k1 = ph0 / S, ph1 / S
        innov = yt - (a + b * xt)
        a += k0 * innov
        b += k1 * innov
        # P = (I - K H) P
        p00, p01, p11 = p00 - k0 * ph0, p01 - k0 * ph1, p11 - k1 * ph1
        alphas.append(a)
        betas.append(b)
        inn.append(innov)
        var.append(S)
    v, S = np.array(inn), np.array(var)
    loglik = np.cumsum(-0.5 * (np.log(2 * np.pi * S) + v * v / S))[-1] if len(S) else 0.0
    return np.array(alphas), np.array(betas), loglik


@kept
def kalman_beta(stock_returns, market_returns) -> dict:
    """State x_t = [alpha_t, beta_t] follows a random walk; observation y_t = alpha_t + beta_t m_t + v_t.

    K_t = P H' (H P H' + R)^-1 ; x_t|t = x_t|t-1 + K_t (y_t - H x_t|t-1). Noise variances by MLE.
    """
    df = pd.concat([pd.Series(stock_returns), pd.Series(market_returns)], axis=1, sort=True).dropna()
    if len(df) < 120:
        return {"ok": False}
    df = df.iloc[-756:]
    y, x = df.iloc[:, 0].values, df.iloc[:, 1].values
    var_y = np.var(y)

    def nll(theta):
        qa, qb, r = np.exp(theta)
        return -_kalman_run(y, x, qa, qb, r)[2]

    theta0 = np.log([var_y * 1e-4, 1e-4, var_y * 0.5])
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        sol = optimize.minimize(nll, theta0, method="Nelder-Mead", options={"maxiter": 200, "xatol": 1e-3, "fatol": 1e-3})
    qa, qb, r = np.exp(sol.x)
    alphas, betas, ll = _kalman_run(y, x, qa, qb, r)
    return {"ok": True, "beta_now": float(betas[-1]), "alpha_daily_now": float(alphas[-1]),
            "beta_1y_ago": float(betas[-252]) if len(betas) > 252 else None,
            "beta_path": pd.Series(betas, index=df.index), "q_beta": float(qb), "loglik": float(ll)}


# ---------------------------------------------------------------- Eq 24 OU
def ou_from_ar1(b: float, dt: float = 1.0) -> dict:
    """dX = kappa (theta - X) dt + sigma dW  <=>  X_{t+dt} = a + b X_t + e with b = exp(-kappa dt)."""
    if not (0 < b < 1):
        return {"kappa": None, "half_life": None, "closure_1y": None}
    kappa = -np.log(b) / dt
    return {"kappa": float(kappa), "half_life": float(np.log(2) / kappa),
            "closure_1y": float(1 - np.exp(-kappa * 1.0))}


def ou_fit_panel(df: pd.DataFrame, id_col: str, x_col: str, x_next_col: str) -> dict:
    """Pooled AR(1) with entity fixed effects on x = ln(price / fair value), annual horizon."""
    d = df[[id_col, x_col, x_next_col]].dropna()
    d = d[np.isfinite(d[x_col]) & np.isfinite(d[x_next_col])]
    if len(d) < 100:
        return {"ok": False}
    lo, hi = d[x_col].quantile([0.01, 0.99])
    d = d[(d[x_col] > lo) & (d[x_col] < hi)]
    xm = d[x_col] - d.groupby(id_col)[x_col].transform("mean")
    ym = d[x_next_col] - d.groupby(id_col)[x_next_col].transform("mean")
    b = float((xm * ym).sum() / (xm * xm).sum())
    out = ou_from_ar1(b, 1.0)
    out.update({"ok": out["kappa"] is not None, "b": b, "n": int(len(d))})
    return out


# ---------------------------------------------------------------- Eq 46 Hamilton
@kept
def hamilton_regimes(returns) -> dict:
    """r_t = mu_{s_t} + sigma_{s_t} e_t,  P(s_t = j | s_{t-1} = i) = p_ij  (two regimes)."""
    from statsmodels.tsa.regime_switching.markov_regression import MarkovRegression

    r_all = pd.Series(returns, dtype=float).dropna().reset_index(drop=True)
    if len(r_all) < 150:
        return {"ok": False, "too_short": True}
    # the likelihood has several peaks: if the fit fails, retry with more random starts and on the last 5 years
    res = None
    for window, reps in ((len(r_all), 5), (len(r_all), 20), (min(len(r_all), 260), 20)):
        r = r_all.iloc[-window:].reset_index(drop=True)
        scale = r.std()
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            # random starting points: a seeded generator (statsmodels 0.15+ takes `rng`; older versions draw from numpy's
            # global generator, which is seeded and put back), so the same prices always give the same regimes
            fit_kw = {"disp": False, "search_reps": reps}
            if "rng" in inspect.signature(MarkovRegression.fit).parameters:
                fit_kw["rng"] = np.random.default_rng(20240101 + reps)
            state = np.random.get_state()
            np.random.seed(20240101 + reps)
            try:
                res = MarkovRegression(r / scale, k_regimes=2, trend="c", switching_variance=True).fit(**fit_kw)
                if not np.all(np.isfinite(np.asarray(res.params))):
                    res = None
            except Exception:
                res = None
            finally:
                np.random.set_state(state)
        if res is not None:
            break
    if res is None:
        return {"ok": False}
    params = np.asarray(res.params)
    names = list(res.model.param_names)

    def get(name):
        return float(params[names.index(name)])

    mus = np.array([get("const[0]"), get("const[1]")]) * scale
    sig2 = np.array([get("sigma2[0]"), get("sigma2[1]")]) * scale**2
    p00, p10 = get("p[0->0]"), get("p[1->0]")
    P = np.array([[p00, 1 - p00], [p10, 1 - p10]])
    stress = int(np.argmax(sig2))
    calm = 1 - stress
    probs = res.smoothed_marginal_probabilities
    probs = probs.values if hasattr(probs, "values") else np.asarray(probs)
    p_now = probs[-1]
    stationary = np.array([P[1, 0], P[0, 1]]) / (P[0, 1] + P[1, 0])
    return {
        "ok": True,
        "mu": [float(mus[calm]), float(mus[stress])],
        "sigma": [float(np.sqrt(sig2[calm])), float(np.sqrt(sig2[stress]))],
        "transition": [[float(P[calm, calm]), float(P[calm, stress])],
                       [float(P[stress, calm]), float(P[stress, stress])]],
        "p_stress_now": float(p_now[stress]),
        "stationary_stress": float(stationary[stress]),
        "expected_duration_stress": float(1 / max(1e-6, 1 - P[stress, stress])),
    }
